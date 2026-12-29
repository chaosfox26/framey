"""Checking the installed runtime must stay strict and cost next to nothing when repeated."""

import os
import sys
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fy_decky_rules as rules
import fy_decky_runtime as runtime
from optional_backend_fixture import install_runtime, unlock

SETTLED = 1.1  # A file changed less than a second ago is always read again.


class RepeatedChecks(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        big = b"X = 1\n" + b"#" * 3_000_000
        installed = install_runtime(
            Path(temporary.name),
            {"__init__.py": b"", "runtime.py": b"ABI = 1\n", "big.py": big, "also.py": big},
        )
        self.root, self.digest = Path(installed["root"]), installed["manifest_sha256"]
        self.addCleanup(unlock, self.root)

    def check(self):
        return runtime.verify_revision(self.root, self.digest)

    def reads(self):
        with mock.patch.object(rules, "read_file", wraps=rules.read_file) as read:
            self.assertEqual(self.check()["version"], "0.1.0")
        return read.call_count

    def test_unchanged_files_are_read_once(self):
        time.sleep(SETTLED)
        self.assertEqual(self.reads(), 5)
        self.assertEqual(self.reads(), 0)

    def test_a_file_changed_just_now_is_not_trusted_yet(self):
        self.assertEqual(self.reads(), 5)
        self.assertEqual(self.reads(), 5)

    def test_every_change_is_still_noticed(self):
        time.sleep(SETTLED)
        self.check()
        unlock(self.root)
        target = self.root / "runtime.py"
        before = target.stat()
        target.write_bytes(b"ABI = 2\n")  # Same size, and the old time put back.
        os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
        with self.assertRaisesRegex(runtime.RuntimeError, "damaged"):
            self.check()
        target.write_bytes(b"ABI = 1\n")
        self.check()
        extra = self.root / "extra.py"
        extra.write_bytes(b"")
        with self.assertRaises(runtime.RuntimeError):
            self.check()
        extra.unlink()
        target.unlink()
        with self.assertRaises(runtime.RuntimeError):
            self.check()
        target.symlink_to(self.root / "also.py")
        with self.assertRaises(runtime.RuntimeError):
            self.check()

    def test_another_digest_or_framey_version_is_checked_afresh(self):
        time.sleep(SETTLED)
        self.check()
        with self.assertRaises(runtime.RuntimeError):
            runtime.verify_revision(self.root, "0" * 64)
        with self.assertRaises(runtime.RuntimeError):
            runtime.verify_revision(self.root, self.digest, core_api=2)

    def test_the_package_is_never_held_in_memory_whole(self):
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.check()
        _, peak = tracemalloc.get_traced_memory()
        self.assertLess(peak, 4_000_000)  # One 3 MB file at a time, not both.


if __name__ == "__main__":
    unittest.main()
