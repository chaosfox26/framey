"""Run one Python test file, or several, in a throwaway home under the test guard.

    python3 -I tests/run.py tests/test_fy_net.py [more files]

A test also fails when it reaches outside its temporary folder (see guard.py) or
leaves the process changed for the tests after it. The run fails when files are
left behind, or when a file holds no tests. Tests that failed because they
waited too long are listed again as TIMED OUT.
"""

import faulthandler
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


def process_state():
    return {
        "Path.home": pathlib.Path.__dict__["home"],
        "the working folder": os.getcwd(),
        "os.environ": dict(os.environ),
    }


class GuardedResult(unittest.TextTestResult):
    made = {}  # Each new temporary file or folder, and the test that was running.
    outside = []  # What was refused between tests, such as while a file was imported.

    slow = []  # Tests that ended because they waited too long.

    def addError(self, test, err):
        super().addError(test, err)
        if issubclass(err[0], TimeoutError):
            self.slow.append(test.id())

    def startTest(self, test):
        super().startTest(test)
        self.outside += guard.take()
        self.before = process_state()

    def stopTest(self, test):
        for name in os.listdir(tempfile.gettempdir()):
            self.made.setdefault(name, test.id())
        after = process_state()
        problems = guard.take()
        problems += [
            "leave %s changed" % name for name in after if after[name] != self.before[name]
        ]
        if problems:
            message = guard.Refused("This test tried to " + "; ".join(sorted(set(problems))))
            self.addError(test, (guard.Refused, message, None))
        super().stopTest(test)


def run(files):
    suite = unittest.TestSuite()
    for file in files:
        found = unittest.defaultTestLoader.discover(str(file.parent), pattern=file.name)
        if not found.countTestCases():
            print("ERROR: no tests found in %s" % file)
            return False
        suite.addTest(found)
    result = unittest.TextTestRunner(verbosity=2, resultclass=GuardedResult).run(suite)
    problems = [
        "outside any single test, this file tried to " + what
        for what in result.outside + guard.take()
    ]
    for name in os.listdir(tempfile.gettempdir()):
        folder = pathlib.Path(tempfile.gettempdir(), name)
        holds = sorted(str(it.relative_to(folder)) for it in folder.rglob("*"))[:20]
        maker = result.made.get(name, "the test file")
        problems.append("%s was left behind by %s. It holds %s" % (name, maker, holds))
    for problem in problems:
        print("ERROR: " + problem)
    for test in result.slow:
        print("TIMED OUT: " + test)
    return result.wasSuccessful() and not problems


def run_and_watch(files, box):
    """Run the files in a program of their own, because Framey can end the one it is in."""
    finished, finish = os.pipe()
    child = os.fork()
    if not child:
        # Say where a stuck test is waiting, just before the room ends it.
        faulthandler.dump_traceback_later(float(os.environ["FRAMEY_TEST_LIMIT"]), exit=True)
        guard.install(box, os.environ["HOME"])
        passed = run(files)
        os.write(finish, b"finished")
        sys.stdout.flush()
        os._exit(0 if passed else 1)
    os.close(finish)
    code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
    os.set_blocking(finished, False)  # A program that a test left running may hold the other end.
    try:
        said = os.read(finished, 100)
    except BlockingIOError:
        said = b""
    if not said:
        print("ERROR: the program ended before its tests did, with code %d" % code)
    # The guard sees this program only. What a program that a test started left there is seen here.
    strays = sorted(os.listdir(os.environ["HOME"]))
    if strays:
        print("ERROR: a test needs a home of its own, and left in this one: " + ", ".join(strays))
    return code == 0 and bool(said) and not strays


def main(names):
    if not names:
        raise SystemExit("Name the test files to run")
    if not offline.inside():
        return offline.enter([sys.executable, "-I", __file__, *names])
    files = [pathlib.Path(name).resolve() for name in names]
    os.chdir(TESTS.parent)
    # A folder of its own, because a test of this file runs it again in the same room.
    with tempfile.TemporaryDirectory(prefix="fyt-") as box:
        for variable, name in (("HOME", "home"), ("TMPDIR", "tmp"), ("XDG_RUNTIME_DIR", "run")):
            folder = pathlib.Path(box, name)
            folder.mkdir(mode=0o700)
            os.environ[variable] = str(folder)
        tempfile.tempdir = None
        return 0 if run_and_watch(files, box) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
