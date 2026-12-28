"""A made-up home folder and link checks for the storage tests."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_store

POSIX = os.name == "posix"
POSIX_ONLY = "file modes and ownership checks are POSIX only; run on Linux: python3 -I -m unittest discover -s tests -p 'test_fy_store*.py'"


def link_dir(target, link):
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        if os.name != "nt":
            raise
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)


def can(fn):
    d = tempfile.mkdtemp()
    try:
        fn(d)
        return True
    except (OSError, NotImplementedError, subprocess.CalledProcessError):
        return False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def probe_dir_link(d):
    os.mkdir(os.path.join(d, "t"))
    link_dir(os.path.join(d, "t"), os.path.join(d, "l"))


SYMLINKS = can(lambda d: os.symlink(d, os.path.join(d, "l")))
DIRLINKS = can(probe_dir_link)
SYMLINK_ONLY = "file symlinks need privilege on Windows (developer mode); run on Linux: python3 -I -m unittest discover -s tests -p 'test_fy_store*.py'"
DIRLINK_ONLY = "no directory link could be created here; run on Linux: python3 -I -m unittest discover -s tests -p 'test_fy_store*.py'"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fystore-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "home"
        self.run_base = self.tmp / "run"
        self.dirs = fy_store.dirs("demo", home=self.home, runtime_base=self.run_base)

    def names(self, d):
        return sorted(p.name for p in Path(d).iterdir())
