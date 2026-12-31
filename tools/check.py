"""Runs everything Framey needs to pass before a change is shared.

    python3 tools/check.py                     run it all
    python3 tools/check.py python js           run only some groups
    python3 tools/check.py -k 'updates|store'  run only checks whose name matches

Groups: structure, style, python, js, browser, weight (memory and processor time). One more runs
only when you name it: outside, the few tests that cannot run in the test room. Logs are kept in
test-results/check. One-time setup is described in docs/development.md.
"""

import argparse
import collections
import dataclasses
import importlib.util
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import time

import outside
from check_runner import HEADSET_CORES, Job, be_gentle, is_headset, run_jobs
from discover import KINDS, job_name, test_files

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOGS = ROOT / "test-results/check"
TIMES = LOGS / "times.json"
MODULES = ROOT / "node_modules"
GUARD = "./tests/js/guard.js"
MAPS = ROOT / "tools/maps.py"  # checks API_MAP.md and CODE_MAP.md against the code
WEIGHT = "weight"  # runs alone, because other checks would disturb what it measures
NPM_STYLE = ("lint", "format:check", "types:check", "javascript:types", "python:types")
WAITED_TOO_LONG = re.compile(
    r"^TIMED OUT: |\bdid not settle\b|\btimed out after\b|^Timeout \(\d|\btimeout of \d+ ?ms exceeded",
    re.M | re.I,
)
# Tests that cannot run on every computer. With --no-skips any other skip is a failure.
ALLOWED_SKIPS = {
    "off-Linux values": "Framey runs on Linux only",
    "Valve's fan controller is not on this machine": "it exists only on a headset",
    "the test guard keeps the real Steam's files closed": "python3 tools/check.py outside reads them",
    "slow: set FAN_BOX=1 on a Steam Frame": "python3 tools/check.py outside runs them there",
    "slow: set ADMIN_BOX=1 on a Steam Frame": "python3 tools/check.py outside runs them there",
    "the test room's sudo always refuses": "python3 tools/check.py outside runs it on GitHub",
    "in development, as README.md says": "a check of the release; it counts on main and with FRAMEY_RELEASE=1",
}
SKIPPED_TEST = re.compile(
    r"\.\.\. skipped ['\"](.*)['\"]$"  # unittest
    r"|^\s*(?:﹣|- +\d+) (.+)$",  # node:test and Playwright
    re.M,
)
FAILED_TEST = re.compile(r"^(?:(?:FAIL|ERROR|UNEXPECTED SUCCESS):? |✖ |\s+\d+\) )(.{1,150})", re.M)
SETUP = {
    "node": "Node.js: install the version named in docs/development.md",
    "npm": "development tools: npm ci --ignore-scripts",
    "ruff": "Python tools: python3 -m pip install -r requirements-dev.txt",
    "chromium": "browser: npx playwright install chromium",
}


def structure_jobs():
    return [
        Job("structure", (sys.executable, "-I", "tools/structure.py")),
        Job("structure/maps", (sys.executable, "-I", str(MAPS))),
        Job("structure/tests-load", (sys.executable, "-I", "tests/loads.py"), 400),
    ]


def style_jobs():
    python = {
        "ruff": ("ruff", "check", "--no-cache", "."),
        "format": ("ruff", "format", "--no-cache", "--check", "."),
        "mypy": ("mypy", "--cache-dir", os.devnull),
    }
    jobs = [
        Job("style/" + name, (sys.executable, "-I", "-m", *command), tidy=False)
        for name, command in python.items()
    ]
    return jobs + [
        Job("style/" + script, ("npm", "run", "--silent", script), tidy=False)
        for script in NPM_STYLE
    ]


def test_jobs(kind, command, **options):
    """One job for each test file of this kind, wherever it is in the repository."""
    return [Job(job_name(name), command(name), 400, **options) for name in test_files(ROOT, kind)]


def python_jobs():
    return test_jobs("python", lambda name: (sys.executable, "-I", "tests/run.py", name))


def js_jobs():
    return test_jobs("js", lambda name: ("node", "--require", GUARD, name))


def browser_jobs():
    def command(name):
        playwright = str(MODULES / ".bin/playwright")
        return (playwright, "test", "/" + name, "--output", "test-results/" + job_name(name))

    # Playwright replaces its own folder, so the one above it must be writable.
    return test_jobs("browser", command, tidy=False, writable=("test-results/browser",))


def weight_jobs():
    return [Job(WEIGHT, (sys.executable, "tools/baseline.py", "--check"), 600)]


GROUPS = {
    "structure": structure_jobs,
    "style": style_jobs,
    "python": python_jobs,
    "js": js_jobs,
    "browser": browser_jobs,
    WEIGHT: weight_jobs,
    "outside": lambda: outside.jobs(),
}
USUAL = tuple(group for group in GROUPS if group != "outside")
NEEDS = {
    "structure": (),
    WEIGHT: (),
    "outside": (),
    "style": ("node", "npm", "ruff"),
    "python": ("node", "npm"),
    "js": ("node", "npm"),
    "browser": ("node", "npm", "chromium"),
}


def missing_tools(groups):
    browsers = (
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or pathlib.Path.home() / ".cache/ms-playwright"
    )
    present = {
        "node": shutil.which("node"),
        "npm": (MODULES / ".package-lock.json").is_file(),
        "ruff": all(importlib.util.find_spec(name) for name in ("ruff", "mypy")),
        "chromium": any(pathlib.Path(browsers).glob("chromium*")),
    }
    needed = dict.fromkeys(tool for group in groups for tool in NEEDS[group])
    return [SETUP[tool] for tool in needed if not present[tool]]


def source_state():
    """When each source file last changed, to notice a test that edits one."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True
    )
    state = {}
    for name in filter(None, os.fsdecode(listed.stdout).split("\0")):
        try:
            state[name] = (ROOT / name).stat().st_mtime_ns
        except OSError:
            state[name] = None
    return state


def longest_first(jobs):
    try:
        times = json.loads(TIMES.read_text())
    except (OSError, ValueError):
        times = {}
    # Without a recorded time, assume long: a late long check costs the most.
    return sorted(jobs, key=lambda job: -times.get(job.name, 1000)), times


def skips(result):
    """Why each skipped test was skipped, or its name when it gives no reason."""
    return [reason or name for reason, name in SKIPPED_TEST.findall(result.text)]


def failed_tests(result):
    return list(dict.fromkeys(name.strip() for name in FAILED_TEST.findall(result.text)))


def verdict(result):
    """TIMED OUT only when waiting too long explains every failure."""
    passed = re.compile(r"^(?:ok |✔ |.*\.\.\. ok$).*$", re.M)
    waits = WAITED_TOO_LONG.findall(passed.sub("", result.text))
    explained = 0 < len(failed_tests(result)) <= len(waits)
    return "TIMED OUT" if result.timed_out or explained else "FAILED"


def report_failure(result):
    what = "; ".join(result.problems)
    print("\n%s %s (%d s): %s" % (verdict(result), result.job.name, result.seconds, what))
    names = failed_tests(result)
    for line in names[:8] or result.text.strip().splitlines()[-6:]:
        print("    " + line)
    if len(names) > 8:
        print("    and %d more" % (len(names) - 8))
    if os.environ.get("GITHUB_ACTIONS"):
        report_to_github(result)
        print("::group::Full log\n%s\n::endgroup::" % result.text)
    else:
        print("    log: %s" % result.log.relative_to(ROOT))
    sys.stdout.flush()


def report_to_github(result):
    """Name the failing tests at the top of GitHub's page, not only deep inside a log."""
    title = "%s %s" % (verdict(result), result.job.name)
    what = "; ".join(result.problems)
    names = failed_tests(result)[:8]
    message = "\n".join([what, *names]).replace("%", "%25").replace("\n", "%0A")
    print("::error title=%s::%s" % (title, message))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write("- **%s**: %s\n" % (title, what))
            summary.writelines("  - `%s`\n" % name.replace("`", "'") for name in names)


def python_tests(result):
    """How many Python tests a file has, and how many of them were skipped."""
    found = sum(map(int, re.findall(r"^Ran (\d+) tests? in", result.text, re.M)))
    skipped = re.findall(r"^(?:OK|FAILED) \(.*\bskipped=(\d+)", result.text, re.M)
    return found, sum(map(int, skipped))


def nothing_ran(result):
    """Whether every test in the file was skipped, as unittest, node:test or Playwright tells it."""
    found, skipped = python_tests(result)
    node = dict(re.findall(r"^(?:ℹ|#) (tests|skipped) (\d+)$", result.text, re.M))
    playwright = re.findall(r"^ +\d+ (passed|skipped|flaky|failed)\b", result.text, re.M)
    return (
        0 < found == skipped
        or 0 < int(node.get("tests", 0)) == int(node.get("skipped", 0))
        or set(playwright) == {"skipped"}
    )


def outside_problems(result):
    """Someone asked for these by name, on a computer that can run them. So a skip is a failure."""
    found, skipped = python_tests(result)
    if result.problems or found and not skipped:
        return result.problems
    return ("%d of %d tests were skipped" % (skipped, found) if found else "no test ran",)


def count_tests(results):
    ran = collections.Counter()
    skipped = collections.Counter()
    for result in results:
        kind = result.job.name.split("/")[0]
        if kind in ("python", "outside"):
            found, left_out = python_tests(result)
            ran["Python"] += found - left_out
        elif kind == "browser":
            passed = re.findall(r"^\s+(\d+) passed \(", result.text, re.M)
            ran["browser"] += sum(map(int, passed))
        skipped.update(skips(result) if kind in KINDS else ())
    return ran, skipped


def stop(*_):
    raise KeyboardInterrupt


def main():
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, stop)
    try:
        return check()
    except KeyboardInterrupt:
        print("\nStopped, with everything it had started.")
        return 130


def check():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("groups", nargs="*", metavar="GROUP", help="default: every group")
    parser.add_argument("-k", dest="match", default="", metavar="REGEX")
    parser.add_argument("-j", dest="workers", type=int, help="how many at once")
    parser.add_argument("--no-skips", action="store_true", help="fail when a test skips itself")
    parser.add_argument("--list", action="store_true", help="name the checks and stop")
    args = parser.parse_args()
    unknown = set(args.groups) - set(GROUPS)
    if unknown:
        parser.error("unknown group: " + ", ".join(sorted(unknown)))
    groups = args.groups or USUAL
    jobs = [job for group in groups for job in GROUPS[group]() if re.search(args.match, job.name)]
    if not jobs and args.groups == ["outside"] and outside.names(args.match):
        return 0  # It has said why they cannot run here.
    if not jobs:
        parser.error("no check matches")
    if args.list:
        print("\n".join(job.name for job in jobs))
        return 0
    missing = missing_tools({job.name.split("/")[0] for job in jobs})
    if missing:
        print("Nothing was checked. Set this up first:\n  " + "\n  ".join(missing))
        return 2

    if not args.workers and is_headset():
        be_gentle()
        args.workers = HEADSET_CORES
    workers = args.workers or len(os.sched_getaffinity(0))
    not_here = [job for job in jobs if job.name == "structure/maps" and not MAPS.is_file()]
    jobs = [job for job in jobs if job not in not_here]
    LOGS.mkdir(parents=True, exist_ok=True)
    os.environ["FRAMEY_TSC"] = str(MODULES / ".bin/tsc")
    os.environ.setdefault("FRAMEY_JSDOM", str(ROOT))  # Where tests find jsdom and React.
    shutil.rmtree(ROOT / "test-results/browser", ignore_errors=True)
    jobs, times = longest_first(jobs)
    before, started = source_state(), time.monotonic()
    failures = []

    def finished(result):
        unwanted = [skip for skip in skips(result) if skip not in ALLOWED_SKIPS]
        if args.no_skips and unwanted and result.job.name.split("/")[0] in KINDS:
            reason = "skipped tests: " + "; ".join(sorted(set(unwanted)))
            result = dataclasses.replace(result, problems=(*result.problems, reason))
        if not result.job.room:
            result = dataclasses.replace(result, problems=outside_problems(result))
        times[result.job.name] = round(result.seconds, 1)
        if result.problems:
            failures.append(result)
            report_failure(result)

    alone = [job for job in jobs if job.name == WEIGHT or not job.room]  # They measure time.
    results = run_jobs([job for job in jobs if job not in alone], ROOT, LOGS, workers, finished)
    results += run_jobs(alone, ROOT, LOGS, 1, finished)
    TIMES.write_text(json.dumps(times, indent=1, sort_keys=True))
    after = source_state()
    changed = sorted(
        name for name in before.keys() | after.keys() if before.get(name) != after.get(name)
    )
    if changed:
        print("\nFAILED: source files changed while the checks ran, so run them again:")
        print("    " + "\n    ".join(changed[:8]))

    for result in results:
        if result.job.name in ("structure", WEIGHT):
            told = result.text.strip().splitlines()
            print("\n" + "\n".join(told if result.job.name == WEIGHT else told[-1:]))
    ran, skipped = count_tests(results)
    not_run = [result.job.name for result in results if nothing_ran(result)]
    failed = {result.job.name for result in failures}
    passed = len(results) - len(failed.union(not_run))
    for name in not_run:
        print("NOT RUN %s: all of its tests were skipped" % name)
    for job in not_here:
        print("NOT RUN %s: %s is not here" % (job.name, MAPS.name))
    not_run += [job.name for job in not_here]
    for reason, times_seen in skipped.items():
        print("skipped %d: %s" % (times_seen, reason))
    if any(verdict(result) == "TIMED OUT" for result in failures):
        print("\nTIMED OUT means a check waited too long. On a busy computer, run it again alone:")
        print("    python3 tools/check.py -j 1 -k NAME")
    tests = ", ".join("%d %s tests" % (number, kind) for kind, number in ran.items())
    print(
        "\n%s: %d of %d checks passed%s in %d s%s"
        % (
            "FAILED" if failures or changed else "Passed" if passed else "Nothing ran",
            passed,
            len(results) + len(not_here),
            ", %d NOT RUN" % len(not_run) if not_run else "",
            time.monotonic() - started,
            " (%s)" % tests if tests else "",
        )
    )
    return 1 if failures or changed else 0


if __name__ == "__main__":
    raise SystemExit(main())
