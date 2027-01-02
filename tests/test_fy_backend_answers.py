"""A call to a plugin always ends: with the answer, or with an error that says why. Also when its memory is full."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from supervisor_fixture import LINUX, SupCase

import fy_proto
from fy_backend_rules import BackendError

FULL = """
import os
import resource

def used():
    with open("/proc/self/status") as f:
        return next(int(x.split()[1]) << 10 for x in f if x.startswith("VmData:"))

def limit(size):
    resource.setrlimit(resource.RLIMIT_DATA, (size, resource.getrlimit(resource.RLIMIT_DATA)[1]))

def full(spare):
    limit(used() + spare)

filled = []

def really_full(spare):
    # A limit holds only for new memory, so what the program has and does not use is filled first.
    now = used()
    limit(now)
    try:
        while True:
            filled.append(bytearray(100_000))
    except MemoryError:
        limit(now + spare)

def call(method, arg):
    if method == "answer":
        text = "x" * 700_000
        really_full(arg)
        return text
    if method == "fill":
        full(arg)
        return True
    if method == "end":
        os._exit(arg)
    return len(arg)
"""


@LINUX
class FullTests(SupCase):
    def plugin(self, pid):
        folder, _ = self.reg(pid, "ok", timeout=4)
        (folder / "backend.py").write_text(FULL)

    async def ends(self, pid, method, arg):
        """What came of it: the answer, or the error's code. It must not be time that ended it."""
        began = time.monotonic()
        try:
            return await self.sup.call(pid, method, arg)
        except BackendError as error:
            self.assertEqual(error.code, "memory", error.message)
            self.assertIn("memory", error.message)
            return "memory"
        finally:
            self.assertLess(time.monotonic() - began, 3)

    async def again(self, pid):
        """The plugin can be used. A program that ended because its memory was full says how soon it is back."""
        try:
            return await self.sup.call(pid, "length", "ab")
        except BackendError as error:
            self.assertEqual(error.code, "backoff", error.message)
            self.assertLessEqual(error.wait, 1)
            self.host.clock += error.wait
        return await self.sup.call(pid, "length", "ab")

    async def test_a_long_answer_for_which_there_is_no_memory(self):
        """There may be too little for writing it out, or only for the copies after that."""
        came = []
        for number, spare in enumerate((0, 200_000, 800_000, 1_500_000, 2_200_000, 8_000_000)):
            with self.subTest(spare=spare):
                pid = "p%d" % number
                self.plugin(pid)
                came.append(await self.ends(pid, "answer", spare))
                self.assertEqual(await self.again(pid), 2)
                await self.sup.stop(pid)
        self.assertEqual(came[0], "memory")
        self.assertEqual(came[-1], "x" * 700_000)

    async def test_a_long_question_for_which_there_is_no_memory(self):
        for number, spare in enumerate((0, 200_000, 800_000, 1_500_000)):
            with self.subTest(spare=spare):
                pid = "p%d" % number
                self.plugin(pid)
                await self.sup.call(pid, "fill", spare)
                self.assertIn(await self.ends(pid, "length", "x" * 700_000), ("memory", 700_000))
                self.assertEqual(await self.again(pid), 2)
                await self.sup.stop(pid)

    async def test_a_program_that_ends_for_want_of_memory_is_back_within_a_second(self):
        """Whether it ends, or answers that there was too little, depends on the computer. Both are right."""
        self.plugin("p")
        self.assertEqual(await self.again("p"), 2)
        self.assertEqual(await self.ends("p", "end", fy_proto.EXIT_MEMORY), "memory")
        self.assertEqual(await self.again("p"), 2)


if __name__ == "__main__":
    unittest.main()
