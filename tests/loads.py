"""Load every Python test file, each alone, and run none of their tests.

    python3 -I tests/loads.py [files]

Finds a file that needs what another test file happened to load or put in the path. In a
full run such a file is one failure among many lines, and its tests are missing. Each file
gets a copy of this process, which holds only Python's own modules: that takes seconds,
where starting Python for each file takes minutes.
"""

import os
import pathlib
import sys
import tempfile
import unittest

TESTS = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.dont_write_bytecode = True

import guard
import offline

sys.path.insert(0, str(TESTS.parent / "tools"))
from discover import test_files

del sys.path[0], sys.modules["discover"]  # A test file has to find it by itself.

# Loaded once here instead of once for each file. Nothing of Framey may be in this list.
for name in (
    "asyncio",
    "http.server",
    "json",
    "sqlite3",
    "subprocess",
    "unittest.mock",
    "urllib.request",
    "zipfile",
):
    __import__(name)


def fault(file):
    """Why this file cannot be loaded, or an empty text."""
    loader = unittest.TestLoader()
    found = loader.discover(str(file.parent), pattern=file.name)
    if loader.errors:
        return loader.errors[0].strip().splitlines()[-1]
    return "" if found.countTestCases() else "it holds no tests"


def load(file):
    """Load one file in a copy of this process, and say whether that worked."""
    sys.stdout.flush()
    child = os.fork()
    if not child:
        code = 1
        try:
            guard.install(tempfile.gettempdir())
            # Into the throwaway folder, where the next file reads it.
            sys.dont_write_bytecode = False
            why = fault(file)
            code = 1 if why else 0
        except BaseException as error:
            why = "%s: %s" % (type(error).__name__, error)
        finally:
            if code:
                print("FAIL: %s does not load alone: %s" % (file.name, why), flush=True)
            os._exit(code)
    return os.waitpid(child, 0)[1] == 0


def main(names):
    if not offline.inside():
        return offline.enter([sys.executable, "-I", __file__, *names])
    files = [pathlib.Path(name).resolve() for name in names] or list(
        map(TESTS.parent.joinpath, test_files(TESTS.parent, "python"))
    )
    os.chdir(TESTS.parent)
    with tempfile.TemporaryDirectory(prefix="fyt-") as box:
        os.environ["HOME"] = tempfile.tempdir = sys.pycache_prefix = box
        loaded = sum([load(file) for file in files])
    print("%d of %d Python test files load alone" % (loaded, len(files)))
    return 0 if files and loaded == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
