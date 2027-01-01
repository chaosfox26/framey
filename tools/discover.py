"""Finds every test file in the repository, wherever it is, so that none can be forgotten.

A file is run because of its name: test_NAME.py, NAME.test.js or NAME.spec.mjs.
`strays` reports files that look like tests but have another name, and so would
never run. A file that must not run is listed in NOT_RUN with the reason.
"""

import os
import pathlib
import re
import subprocess

KINDS = {
    "python": re.compile(r"test_[^/]*\.py"),
    "js": re.compile(r"[^/]+\.test\.js"),
    "browser": re.compile(r"[^/]+\.spec\.mjs"),
}
NOT_RUN = {
    "fy_test_report.py": "writes the report of a person who tried a plugin, not a test",
    "tests/js/catalog-fixture-driver.test.js": "a helper for six other files, not a test",
    "tests/js/controls-screens.js": "controls.test.js and controls-more.test.js run its two halves",
    "modules/administrator/tests/as_framey.py": "what scenarios.py runs as Framey, not a test",
}
CODE = re.compile(r"\.(?:py|js|mjs|cjs|ts)$")
NAMED_LIKE_A_TEST = re.compile(r"(?:^|[._-])(?:tests?|specs?)(?:[._-]|$)", re.I)
HOLDS_TESTS = re.compile(
    r"^\s+(?:async )?def test_\w*\(self"  # unittest
    r"|^\s*(?:test|it|describe)\(\s*[\"'`]",  # node:test, Playwright and the hand-made loops
    re.M,
)


def source_files(root):
    """Every file that git tracks or would add."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "-co", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        check=True,
    )
    names = sorted(filter(None, os.fsdecode(listed.stdout).split("\0")))
    return [name for name in names if (root / name).is_file()]


def kind_of(name):
    base = name.rsplit("/", 1)[-1]
    return next((kind for kind, pattern in KINDS.items() if pattern.fullmatch(base)), None)


def test_files(root, kind):
    return [name for name in source_files(root) if kind_of(name) == kind and name not in NOT_RUN]


def _looks_like_a_test(root, name):
    if NAMED_LIKE_A_TEST.search(CODE.sub("", pathlib.PurePath(name).name)):
        return True
    return bool(HOLDS_TESTS.search((root / name).read_text(encoding="utf-8", errors="replace")))


def strays(root):
    """Code that looks like a test but that nothing would run."""
    code = [name for name in source_files(root) if CODE.search(name) and not kind_of(name)]
    return [name for name in code if name not in NOT_RUN and _looks_like_a_test(root, name)]


def job_name(name):
    """A short name for reports: tests/js/api.test.js is js/api, modules/fan/tests/x is fan/x."""
    short = re.sub(r"^(?:modules/)?(.*?)(?:^|/)tests/(?:js/|browser/)?", r"\1/", name).lstrip("/")
    return kind_of(name) + "/" + re.sub(r"(?:\.test\.js|\.spec\.mjs|\.py)$", "", short)
