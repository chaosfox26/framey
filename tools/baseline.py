"""Measures how heavy Framey is: at rest, when it starts, and as a download.

    python3 tools/baseline.py                  measure this copy
    python3 tools/baseline.py --check          also fail when it is too heavy
    python3 tools/baseline.py --against HEAD   compare with another commit

It builds the real package, unpacks it into a throwaway home and runs the service
there, with a stand-in for Steam. It never touches an installed Framey: it starts
itself again in the test room (tests/offline.py). The other
commit is measured at the same moment on the same computer, because numbers from
another computer, or from a hotter hour, cannot be compared.
"""

import argparse
import io
import json
import os
import pathlib
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time

import download
import resting
from pack_core import write_core_archive

ROOT = pathlib.Path(__file__).resolve().parents[1]
# The version people have now. Move this on after a release that is lighter.
REFERENCE = "142bd52d49c18cbd3723397f1b30b16de3e3ad8d"
SECONDS_AT_REST = 30
TIME = 900  # seconds for everything
# The owner's limits: the service at rest without plugins, and everything together with plugins.
MOST = {
    "rest_memory_bytes": 40_000_000,
    "rest_processor_percent": 0.3,
    "plugins_memory_bytes": 120_000_000,
}
# These repeat within 2% or so. The other numbers vary too much to fail on 10%.
WORSE = 1.1
# A number this small changes with one short job in the half minute, so it also has to grow by this much.
AT_LEAST = {"rest_processor_percent": 0.1}
STEADY = ("rest_memory_bytes", "rest_processor_percent", "each_plugin_memory_bytes")
SERVICE = """
import asyncio, json, os, signal, sys, time
sys.path.insert(0, sys.argv[1])
sys.dont_write_bytecode = True  # Python never caches the script it is started with.
import framey
sys.dont_write_bytecode = False

async def no_steam():
    if not started:
        started.extend((time.time(), time.process_time()))
        asyncio.get_running_loop().call_later(0.5, report)
    return []

def report():
    print(json.dumps({
        "started": started[0],
        "work": started[1],
        "window": len(framey.main_code()[0][0]),
    }), flush=True)
    os.kill(os.getpid(), signal.SIGTERM)

started = []
framey.tabs = no_steam
framey.main_entry()
"""
LABELS = {
    "rest_memory_bytes": "At rest: memory",
    "rest_processor_percent": "At rest: processor",
    "rest_wakes_per_second": "At rest: wake-ups",
    "plugins_memory_bytes": "With plugins: memory",
    "each_plugin_memory_bytes": "Each plugin: memory",
    "plugins_processor_percent": "With plugins: processor",
    "plugins_programs": "With plugins: programs",
    "first_start_seconds": "First start",
    "start_seconds": "Later starts",
    "start_work_seconds": "Start: processor time",
    "package_bytes": "Package download",
    "installed_bytes": "Installed size",
    "installed_files": "Installed files",
    "window_bytes": "Window script",
}


def source_of(commit, folder):
    try:
        packed = download.git(ROOT, "archive", "--format=tar", commit)
        # Some examples are not in what people download. Asked for by themselves, all of them come.
        examples = download.git(
            ROOT, "archive", "--format=tar", "--prefix=examples/", commit + ":examples"
        )
    except subprocess.CalledProcessError:
        raise SystemExit("Cannot find %s. Try: git fetch --unshallow" % commit) from None
    for part in (packed, examples):
        with tarfile.open(fileobj=io.BytesIO(part)) as archive:
            archive.extractall(folder, filter="data")
    return folder


def unpack(source, folder):
    """Install one version as the Framey App would. Return where, and its sizes."""
    folder.mkdir(parents=True)
    package = folder / "framey.tar.gz"
    write_core_archive(source, package, "0" * 40)
    with tarfile.open(package) as archive:
        archive.extractall(folder / "home", filter="data")
    installed = folder / "home/framey"
    (installed / "plugins").mkdir()
    files = [path for path in installed.rglob("*") if path.is_file()]
    return installed, {
        "package_bytes": package.stat().st_size,
        "installed_bytes": sum(path.stat().st_size for path in files),
        "installed_files": len(files),
    }


def add_examples(source, installed):
    for manifest in (source / "examples").glob("*/plugin.json"):
        plugin = json.loads(manifest.read_text())["id"]
        shutil.copytree(manifest.parent, installed / "plugins" / plugin)


def start(installed):
    resting.only_in_the_room()
    environment = {"PATH": os.environ["PATH"], "HOME": str(installed.parent)}
    before = time.time()
    run = subprocess.run(
        [sys.executable, "-I", "-c", SERVICE, str(installed)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if run.returncode or not run.stdout:
        raise SystemExit("Framey did not start:\n" + run.stderr)
    seen = json.loads(run.stdout.splitlines()[-1])
    return {**seen, "seconds": seen["started"] - before}


def measure_starts(installed, starts):
    first = start(installed)
    later = [start(installed) for _ in range(starts)]
    return {
        "window_bytes": first["window"],
        "first_start_seconds": round(first["seconds"], 3),
        "start_seconds": round(statistics.median(run["seconds"] for run in later), 3),
        "start_work_seconds": round(statistics.median(run["work"] for run in later), 3),
    }


def measure_rest(sources, folder, seconds):
    """Every version at the same moment, once alone and once with the example plugins in use."""
    copies = {}
    for name, source in sources.items():
        copies[name, "rest"], _ = unpack(source, folder / (name + "-rest"))
        copies[name, "plugins"], _ = unpack(source, folder / (name + "-plugins"))
        add_examples(source, copies[name, "plugins"])
    numbers = {name: {} for name in sources}
    for (name, state), seen in resting.measure(copies, seconds).items():
        numbers[name].update({"%s_%s" % (state, what): value for what, value in seen.items()})
    return numbers


def with_each_plugin(numbers):
    """Add what one running plugin costs. Versions may run a different number of them at once."""
    plugins = numbers["plugins_programs"] - 1  # The other program is Framey itself.
    if plugins < 1:
        raise SystemExit("No plugin was running, so their memory could not be measured")
    added = numbers["plugins_memory_bytes"] - numbers["rest_memory_bytes"]
    return {**numbers, "each_plugin_memory_bytes": added / plugins}


def too_heavy(now, before):
    """What breaks a limit. Return {name of the number: reason}."""
    now, before = with_each_plugin(now), with_each_plugin(before)
    worse = {
        name: "more than 10%% worse than before (%s)" % show(name, before[name])
        for name in STEADY
        if now[name] > max(before[name] * WORSE, before[name] + AT_LEAST.get(name, 0))
    }
    over = {
        name: "over the limit of %s" % show(name, most)
        for name, most in MOST.items()
        if now[name] > most
    }
    return {**worse, **over}


def show(name, value):
    if name.endswith("_bytes"):
        return "%.1f MB" % (value / 1e6) if value >= 1e7 else "%.1f KB" % (value / 1000)
    if name.endswith("_percent"):
        return "%.3f%% of a core" % value
    return "%.2f s" % value if name.endswith("_seconds") else str(value)


def report(now, before):
    for name, label in LABELS.items():
        change = 100 * (now[name] - before[name]) / before[name]
        numbers = show(name, now[name]), show(name, before[name]), change
        print("%-24s %16s   was %s (%+.1f%%)" % (label, *numbers))


def main(arguments):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--against", default=REFERENCE, metavar="COMMIT")
    parser.add_argument("--starts", type=int, default=5, help="starts to take the middle one of")
    args = parser.parse_args(arguments)
    if not resting.offline.inside():
        return resting.offline.enter([sys.executable, __file__, *arguments], limit=TIME)
    with tempfile.TemporaryDirectory(prefix="framey-baseline-") as box:
        folder = pathlib.Path(box)
        sources = {"now": ROOT, "before": source_of(args.against, folder / "source")}
        numbers = measure_rest(sources, folder / "first", SECONDS_AT_REST)
        heavy = too_heavy(numbers["now"], numbers["before"])
        if heavy:  # One odd measurement is not proof.
            again = measure_rest(sources, folder / "second", SECONDS_AT_REST)
            confirmed = too_heavy(again["now"], again["before"])
            heavy = {name: reason for name, reason in confirmed.items() if name in heavy}
        for name, source in sources.items():
            installed, sizes = unpack(source, folder / ("start-" + name))
            numbers[name].update(sizes, **measure_starts(installed, args.starts))
    report(*map(with_each_plugin, (numbers["now"], numbers["before"])))
    for name, reason in heavy.items():
        print("ERROR: %s is %s" % (LABELS[name], reason))
    return 1 if heavy and args.check else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
