"""A misbehaving plugin may only hurt itself: Framey and the plugin beside it keep working."""

import asyncio
import sys
import time
import unittest

from supervisor_fixture import LINUX, SupCase
import fy_proto
import fy_backend_events
import fy_backend_process
import fy_supervisor
from fy_supervisor import BackendError

BAD = """import asyncio
import ctypes
import os
import signal
import sys
import threading

import framey_api as fy

HELD = []


def spin():
    while True:
        pass


async def call(method, arg):
    if method == "exit":
        os._exit(3)
    if method == "segfault":
        os.kill(os.getpid(), signal.SIGSEGV)
    if method == "hang":
        spin()
    if method == "close_pipes":
        os.closerange(3, 256)
        await asyncio.sleep(60)
    if method == "deep":
        def down():
            return down()
        return down()
    if method == "allocate":
        return len(bytearray(arg))
    if method == "grow":
        while True:
            HELD.append(bytearray(1 << 20))
    if method == "threads":
        threading.stack_size(262144)
        for _ in range(4):
            threading.Thread(target=spin, daemon=True).start()
        return "started"
    if method == "stderr":
        for _ in range(arg):
            sys.stderr.write("x" * 4095 + chr(10))
        return "written"
    if method == "events":
        for i in range(arg):
            fy.events.emit("tick", i)
        return "sent"
    if method == "host_calls":
        done = await asyncio.gather(*(fy.fetch("https://example.test/") for _ in range(arg)), return_exceptions=True)
        return len(done)
    return method
"""


class BadNeighbourTests(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.reg("good", "ok", timeout=30)
        await self.sup.call("good", "echo", 0)
        self.good_pid = self.sup.status()["good"]["os_pid"]

    def bad(self, **backend):
        d, _ = self.reg("bad", "ok", **backend)
        (d / "backend.py").write_text(BAD)

    async def beside(self, work):
        """Run `work` while Framey keeps ticking and the good plugin keeps answering."""
        worst, answers = 0.0, 0
        task = asyncio.ensure_future(work)
        while not task.done() or not answers:
            before = time.monotonic()
            await asyncio.sleep(0.01)
            worst = max(worst, time.monotonic() - before)
            self.assertEqual(await self.sup.call("good", "echo", answers), {"echo": answers})
            answers += 1
        self.assertLess(worst, 1.0, "Framey itself was held up")
        self.assertEqual(self.sup.status()["good"]["os_pid"], self.good_pid)
        self.assertEqual(self.sup.status()["good"]["crashes"], 0)
        return task

    async def failed(self, method, arg=None):
        task = await self.beside(self.sup.call("bad", method, arg))
        self.assertIsInstance(task.exception(), BackendError)
        return task.exception()

    async def test_a_crash(self):
        self.bad()
        self.assertEqual((await self.failed("exit")).code, "exit")
        self.host.clock += 2
        self.assertEqual((await self.failed("segfault")).code, "exit")
        self.host.clock += 10
        self.assertEqual(await self.sup.call("bad", "again", None), "again")

    async def test_a_hang(self):
        self.bad(timeout=0.5)
        self.assertEqual((await self.failed("hang")).code, "timeout")
        await self.beside(self.until(lambda: self.state("bad") == "crashed", 15))
        self.assertIsNone(self.sup.status()["bad"]["os_pid"])

    async def test_hanging_while_starting_and_while_stopping(self):
        self.reg("bad", "startup_hang", startup_timeout=0.5)
        self.assertEqual((await self.failed("x")).code, "timeout")
        self.reg("stuck", "unload_hang")
        await self.sup.call("stuck", "x", None)
        await self.beside(self.sup.stop("stuck"))
        self.assertIsNone(self.sup.status()["stuck"]["os_pid"])

    @LINUX
    async def test_asking_for_too_much_memory(self):
        self.bad(memory_mb=16, timeout=20)
        failed = await self.failed("allocate", 200 << 20)
        self.assertEqual((failed.code, "16 MB" in failed.message), ("memory", True))
        self.assertEqual(await self.sup.call("bad", "still here", None), "still here")

    @LINUX
    async def test_growing_without_end(self):
        self.bad(memory_mb=16, timeout=20)
        await self.failed("grow")
        rss = self.sup.status()["bad"]["rss_kb"]
        self.assertTrue(rss is None or rss < 80 << 10, rss)

    async def test_endless_recursion(self):
        self.bad(timeout=20)
        self.assertIn((await self.failed("deep")).code, ("exception", "exit"))

    async def test_closing_every_file_and_pipe(self):
        self.bad(timeout=20)
        self.assertEqual((await self.failed("close_pipes")).code, "exit")

    async def test_busy_threads(self):
        self.bad(timeout=20)
        await self.beside(self.sup.call("bad", "threads", None))
        await self.beside(self.sup.stop("bad"))
        self.assertIsNone(self.sup.status()["bad"]["os_pid"])

    async def test_flooding_the_error_output(self):
        self.bad(timeout=30)
        await self.beside(self.sup.call("bad", "stderr", 500))
        logs = self.host.HOME / ".local" / "state" / "framey" / "bad"
        size = sum(p.stat().st_size for p in logs.iterdir())
        self.assertLess(size, 2 * fy_backend_process.ERR_MAX + 8192)

    async def test_flooding_events(self):
        self.bad(timeout=30)
        await self.beside(self.sup.call("bad", "events", 20000))
        self.assertLessEqual(len(self.sup.events.take(1000)), fy_backend_events.EVENT_QUEUE)

    async def test_flooding_framey_with_requests(self):
        self.declared_sizes_only()  # all of its 64 MB: this is about requests, not memory
        self.host.hostcalls["fetch"] = lambda pid, arg: {"ok": True}
        self.bad(timeout=30, memory_mb=64)
        task = await self.beside(self.sup.call("bad", "host_calls", 20000))
        self.assertEqual(task.result(), 20000)

    @LINUX
    async def test_flooding_framey_until_its_own_memory_runs_out(self):
        self.host.hostcalls["fetch"] = lambda pid, arg: {"ok": True}
        self.bad(timeout=30, memory_mb=16)
        failed = await self.failed("host_calls", 20000)
        self.assertEqual((failed.code, "memory" in failed.message), ("memory", True))
        self.host.clock += 2
        self.assertEqual(await self.sup.call("bad", "again", None), "again")


FLOOD = """
line = b'{"re":999999}' + b"\\n"
block = line * 4000
while True:
    sys.stdout.buffer.write(block)
"""
DEAF = """
n = 0
while True:
    n += 1
    sys.stdout.write(json.dumps({"host": "fetch", "id": n, "arg": None}) + chr(10))
    sys.stdout.flush()
"""


class BrokenWorkerTests(SupCase):
    """The worker process itself has been taken over and ignores Framey's rules."""

    def rogue(self, body):
        code = "import sys, time, json\nsys.stdin.buffer.readline()\n" + body
        pipe = asyncio.subprocess.PIPE

        async def spawn(argv, env, cwd):
            return await asyncio.create_subprocess_exec(
                sys.executable, "-c", code, stdin=pipe, stdout=pipe, limit=fy_proto.LINE_MAX + 2
            )

        sup = fy_supervisor.Supervisor(self.host, spawn=spawn)
        d, m = self.reg("r", "ok")
        sup.register("r", d, m)
        self.addAsyncCleanup(sup.shutdown, 1.0)
        return sup

    async def test_an_endless_stream_of_messages_does_not_hold_up_framey(self):
        sup = self.rogue(FLOOD)
        sup._ws["r"].lim["startup_timeout"] = 2
        call = asyncio.ensure_future(sup.call("r", "x", None))
        worst = 0.0
        while not call.done():
            before = time.monotonic()
            await asyncio.sleep(0.01)
            worst = max(worst, time.monotonic() - before)
        self.assertIsInstance(call.exception(), BackendError)
        self.assertLess(worst, 0.5, "Framey itself was held up")

    async def test_a_worker_that_never_reads_its_replies_cannot_fill_frameys_memory(self):
        self.host.hostcalls["fetch"] = lambda pid, arg: "z" * 200000
        sup = self.rogue(DEAF)
        w = sup._ws["r"]
        w.lim["startup_timeout"] = 20
        call = asyncio.ensure_future(sup.call("r", "x", None))
        most = 0
        while not call.done():
            await asyncio.sleep(0.01)
            if w.proc is not None:
                most = max(most, w.proc.stdin.transport.get_write_buffer_size())
        self.assertLess(most, 16 << 20)
        self.assertEqual(call.exception().code, "exit")
        self.assertIn("stopped reading", str(call.exception()))


if __name__ == "__main__":
    unittest.main()
