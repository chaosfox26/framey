"""A backend that crashes, hangs or breaks the protocol."""

import asyncio
import os
import sys
import time
import unittest

from supervisor_fixture import LINUX, SupCase
import harness
import fy_proto
import fy_backend_process
import fy_backend_talk
import fy_supervisor
from fy_supervisor import BackendError, Supervisor


class TimeoutTests(SupCase):
    async def test_slow_call_times_out_but_worker_answers_ping_and_survives(self):
        self.reg("a", "slow", timeout=0.3)
        await self.sup.call("a", "x", 0)
        pid = self.sup.status()["a"]["os_pid"]
        started = time.monotonic()
        with self.assertRaises(RuntimeError) as ctx:
            await self.sup.call("a", "x", 5)
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertEqual(str(ctx.exception), "backend call timed out after 0.3 s; module not responding")
        self.assertIsInstance(ctx.exception, BackendError)
        self.assertEqual(ctx.exception.code, "timeout")
        self.assertTrue(self.sup.stuck("a"))
        self.assertEqual(self.state("a"), "hung")
        await self.until(lambda: not self.sup.stuck("a"))
        self.assertEqual(self.state("a"), "ready")
        self.assertEqual(self.sup.status()["a"]["os_pid"], pid)
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)
        self.assertEqual(await self.sup.call("a", "x", 0), {"slept": 0})

    async def test_hung_sync_worker_is_killed_within_a_bound_and_counts_one_crash(self):
        self.reg("a", "hang_sync", timeout=0.3)
        self.assertEqual(await self.sup.call("a", "quick", None), "quick")
        old = self.sup.status()["a"]["os_pid"]
        started = time.monotonic()
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "hang", None)
        self.assertEqual(ctx.exception.code, "timeout")
        self.assertTrue(self.sup.stuck("a"))
        await self.until(lambda: self.state("a") == "crashed", 10)
        bound = fy_backend_talk.PING_GRACE + fy_backend_process.TERM_WAIT + fy_backend_process.KILL_WAIT + 2.5
        self.assertLess(time.monotonic() - started, 0.3 + bound)
        st = self.sup.status()["a"]
        self.assertEqual((st["crashes"], st["os_pid"]), (1, None))
        self.assertIn("stopped responding", st["last_error"]["message"])
        self.assertFalse(self.sup.stuck("a"))
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "quick", None)
        self.assertEqual(ctx.exception.code, "backoff")
        self.host.clock += 1.1
        self.assertEqual(await self.sup.call("a", "quick", None), "quick")
        self.assertNotEqual(self.sup.status()["a"]["os_pid"], old)

    async def test_queued_calls_fail_when_a_hung_worker_is_killed(self):
        self.reg("a", "hang_sync", timeout=0.3)
        await self.sup.call("a", "quick", None)
        first = asyncio.ensure_future(self.sup.call("a", "hang", None))
        await asyncio.sleep(0.05)
        second = asyncio.ensure_future(self.sup.call("a", "quick", None))
        with self.assertRaises(BackendError):
            await first
        with self.assertRaises(BackendError) as ctx:
            await asyncio.wait_for(second, 12)
        self.assertEqual(ctx.exception.code, "exit")

    @LINUX
    async def test_sigterm_ignored_escalates_to_sigkill_in_bounded_time(self):
        self.reg("a", "term_ignore", timeout=0.3)
        started = time.monotonic()
        with self.assertRaises(BackendError):
            await self.sup.call("a", "x", None)
        await self.until(lambda: self.state("a") == "crashed", 10)
        elapsed = time.monotonic() - started
        self.assertGreater(elapsed, 0.3 + fy_backend_talk.PING_GRACE + fy_backend_process.TERM_WAIT - 0.2)
        self.assertLess(elapsed, 0.3 + fy_backend_talk.PING_GRACE + fy_backend_process.TERM_WAIT + fy_backend_process.KILL_WAIT + 2.5)

    @LINUX
    async def test_children_die_with_the_worker_process_group(self):
        self.reg("a", "forkbomb", timeout=0.3)
        child = await self.sup.call("a", "spawn", None)
        os.kill(child, 0)
        with self.assertRaises(BackendError):
            await self.sup.call("a", "hang", None)
        await self.until(lambda: self.state("a") == "crashed", 10)

        def gone():
            try:
                os.kill(child, 0)
                with open("/proc/%d/stat" % child) as f:
                    return f.read().split(")")[1].split()[0] == "Z"
            except OSError:
                return True

        await self.until(gone, 5)


class CrashTests(SupCase):
    async def test_crash_exit_code_and_backoff_then_failed_after_three(self):
        self.reg("a", "crash")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "exit")
        self.assertIn("code 7", str(ctx.exception))
        self.assertEqual(self.state("a"), "crashed")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "backoff")
        self.host.clock += 0.9
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "backoff")
        self.host.clock += 0.3
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "exit")
        self.host.clock += 4.0
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "backoff")
        self.host.clock += 1.5
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "exit")
        self.assertEqual(self.state("a"), "failed")
        self.assertEqual(self.sup.status()["a"]["crashes"], 3)
        self.host.clock += 10000
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "failed")

    async def test_second_backoff_step_is_five_seconds(self):
        self.reg("a", "crash")
        w = self.worker("a")
        w.state = "crashed"
        w.crashes.extend([self.host.clock - 10, self.host.clock - 1])
        w.last_error = {"code": "crash", "message": "m", "stage": None}
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "backoff")
        self.assertIn("4 s", str(ctx.exception))

    async def test_old_crashes_leave_the_window(self):
        self.reg("a", "crash")
        for _ in range(4):
            with self.assertRaises(BackendError) as ctx:
                await self.sup.call("a", "x", None)
            self.assertEqual(ctx.exception.code, "exit")
            self.host.clock += fy_supervisor.CRASH_WINDOW + 1
        self.assertEqual(self.state("a"), "crashed")
        self.assertEqual(self.sup.status()["a"]["crashes"], 4)

    async def test_restart_clears_failed_and_backoff(self):
        self.reg("a", "crash")
        w = self.worker("a")
        w.state = "failed"
        w.crashes.extend([self.host.clock] * 3)
        w.last_error = {"code": "crash", "message": "m", "stage": None}
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "failed")
        await self.sup.restart("a")
        self.assertEqual(self.state("a"), "stopped")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "exit")

    async def test_sys_exit_in_call_is_not_a_crash(self):
        self.reg("a", "exit")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual((ctx.exception.code, str(ctx.exception)), ("exit", "backend called exit"))
        self.assertEqual(self.state("a"), "ready")
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)

    async def test_exception_in_call_is_not_a_failure(self):
        self.reg("a", "ok")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "raise", None)
        self.assertEqual((ctx.exception.code, str(ctx.exception)), ("exception", "bad thing"))
        self.assertIn("ValueError", ctx.exception.trace)
        self.assertEqual(self.state("a"), "ready")


class TracebackTests(SupCase):
    """The author must be able to see which line broke, on the device only."""

    BACKEND = """def startup(ctx):
    if %r:
        raise LookupError("not at startup")


def call(method, arg):
    if method == "long":
        raise ValueError("x" * 500000)
    return arg["missing_key"]
"""

    def reg_text(self, pid, text):
        d, _ = self.reg(pid, "ok")
        (d / "backend.py").write_text(text)

    def errors(self, pid):
        path = self.host.HOME / ".local" / "state" / "framey" / pid / "worker.err"
        return path.read_text() if path.exists() else ""

    async def test_an_exception_in_a_call_names_the_file_line_and_type(self):
        self.reg_text("a", self.BACKEND % False)
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", {})
        self.assertEqual(str(ctx.exception), "'missing_key'")
        await self.until(lambda: "KeyError: 'missing_key'" in self.errors("a"))
        self.assertRegex(self.errors("a"), r'backend\.py", line 9, in call')

    async def test_failures_while_starting_and_importing_are_written_too(self):
        self.reg_text("a", self.BACKEND % True)
        self.reg_text("b", "import nothing_like_this")
        for pid in "ab":
            with self.assertRaises(BackendError):
                await self.sup.call(pid, "x", {})
        await self.until(lambda: "LookupError: not at startup" in self.errors("a"))
        self.assertRegex(self.errors("a"), r'backend\.py", line 3, in startup')
        await self.until(lambda: "No module named 'nothing_like_this'" in self.errors("b"))

    async def test_a_huge_message_cannot_flood_the_file(self):
        self.reg_text("a", self.BACKEND % False)
        with self.assertRaises(BackendError):
            await self.sup.call("a", "long", {})
        await self.until(lambda: self.errors("a").endswith(chr(10)))
        self.assertIn("in call", self.errors("a"))
        self.assertLess(len(self.errors("a")), 20000)


class RogueWorkerTests(SupCase):
    def rogue(self, body):
        code = "import sys, time, json" + chr(10) + "sys.stdin.buffer.readline()" + chr(10) + body

        async def spawn(argv, env, cwd):
            return await asyncio.create_subprocess_exec(sys.executable, "-c", code, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=fy_proto.LINE_MAX + 2)

        sup = Supervisor(self.host, spawn=spawn)
        d, m = harness.make_plugin(self.root, "r", "ok")
        sup.register("r", d, m)
        self.addAsyncCleanup(sup.shutdown, 1.0)
        return sup

    async def crashed_with(self, body, text):
        sup = self.rogue(body)
        w = sup._ws["r"]
        with self.assertRaises(BackendError):
            await sup.call("r", "x", None)
        await self.until(lambda: w.proc is None, 10)
        self.assertIn(text, w.last_error["message"])
        self.assertEqual((w.state, w.crash_total), ("crashed", 1))

    async def test_bad_json_line_is_a_crash(self):
        await self.crashed_with("sys.stdout.write('garbage' + chr(10)); sys.stdout.flush(); time.sleep(60)", "protocol violation")

    async def test_non_object_line_is_a_crash(self):
        await self.crashed_with("sys.stdout.write('[1]' + chr(10)); sys.stdout.flush(); time.sleep(60)", "protocol violation")

    async def test_oversize_line_from_worker_is_a_crash(self):
        await self.crashed_with("sys.stdout.write('x' * 1100000 + chr(10)); sys.stdout.flush(); time.sleep(60)", "oversize")

    async def test_unknown_message_is_a_crash(self):
        await self.crashed_with("sys.stdout.write(json.dumps({'zzz': 1}) + chr(10)); sys.stdout.flush(); time.sleep(60)", "unknown message")

    async def test_exit_during_startup_is_a_crash(self):
        await self.crashed_with("sys.exit(5)", "code 5")

    async def test_worker_reported_final_error_is_kept_as_the_reason(self):
        await self.crashed_with("sys.stdout.write(json.dumps({'re': 0, 'ok': False, 'error': {'code': 'too_large', 'message': 'line too large'}}) + chr(10)); sys.stdout.flush(); sys.exit(3)", "line too large")

    async def test_silent_worker_hits_the_outside_startup_timeout(self):
        sup = self.rogue("time.sleep(60)")
        w = sup._ws["r"]
        w.lim["startup_timeout"] = 0.4
        started = time.monotonic()
        with self.assertRaises(BackendError) as ctx:
            await sup.call("r", "x", None)
        self.assertEqual((ctx.exception.code, ctx.exception.stage), ("timeout", "startup"))
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(w.state, "failed")
        self.assertIsNone(w.proc)
        self.assertEqual(w.crash_total, 0)


if __name__ == "__main__":
    unittest.main()
