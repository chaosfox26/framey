"""The worker's operating system process: launch, limits, signals and clean-up."""

import asyncio
import os
import signal
import sys
import time
import unittest
from unittest import mock

from supervisor_fixture import LINUX, SupCase
import harness
import fy_proto
import fy_backend_rules
import fy_backend_process
import fy_supervisor
from fy_supervisor import BackendError, Supervisor


class ProcessPolicyTests(SupCase):
    async def test_environment_allowlist(self):
        self.reg("a", "ok")
        with mock.patch.dict(os.environ, {"FRAMEY_SECRET_TEST": "s3cret", "GITHUB_TOKEN": "t"}):
            env = await self.sup.call("a", "env", None)
        allowed = {k.upper() for k in fy_backend_process.ENV_KEEP} | {"FRAMEY_PLUGIN", "PYTHONDONTWRITEBYTECODE", "TMPDIR", "FRAMEY_RUN"}
        extra = {k for k in env if k.upper() not in allowed}
        self.assertEqual(extra - {"__PYVENV_LAUNCHER__", "PYTHONIOENCODING", "PYTHONUTF8", "LC_CTYPE"}, set())
        self.assertNotIn("FRAMEY_SECRET_TEST", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertEqual(env["FRAMEY_PLUGIN"], "a")
        self.assertEqual(env["TMPDIR"], str(self.host.HOME / ".local" / "state" / "framey" / "a" / "tmp"))
        self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")

    async def test_cwd_is_the_plugin_data_dir_and_stderr_goes_to_worker_err(self):
        self.reg("a", "noisy")
        logs = self.host.HOME / ".local" / "state" / "framey" / "a"
        logs.mkdir(parents=True)
        (logs / "worker.err").write_bytes(b"old\n" * 30000)
        await self.sup.call("a", "x", None)
        self.assertTrue(self.data_dir("a").is_dir())
        for _ in range(100):
            err = (logs / "worker.err").read_bytes()
            if b"import time noise" in err:
                break
            await asyncio.sleep(0.02)
        self.assertLessEqual(len(err), 65536)
        self.assertIn(b"import time noise", err)
        self.assertNotIn(b"old", err)

    async def test_an_oversized_worker_err_is_rotated_to_one_backup_and_a_small_one_is_appended(self):
        logs = self.root / "logs"
        logs.mkdir()
        err, backup = logs / "worker.err", logs / "worker.err.1"
        err.write_bytes(b"first\n" * 20000)
        backup.write_bytes(b"older backup\n")
        fy_backend_process.append_errors(logs, b"small\n")
        self.assertEqual((err.read_bytes(), backup.read_bytes()), (b"small\n", b"first\n" * 20000))
        fy_backend_process.append_errors(logs, b"more\n")
        self.assertEqual(err.read_bytes(), b"small\nmore\n")
        self.assertEqual(sorted(p.name for p in logs.iterdir()), ["worker.err", "worker.err.1"])
        for _ in range(20):
            fy_backend_process.append_errors(logs, b"x" * 4096)
        self.assertLessEqual(err.stat().st_size, fy_backend_process.ERR_MAX + 4096)
        self.assertLessEqual(backup.stat().st_size, fy_backend_process.ERR_MAX + 4096)
        self.assertEqual(sorted(p.name for p in logs.iterdir()), ["worker.err", "worker.err.1"])

    async def test_noise_does_not_corrupt_protocol(self):
        self.reg("a", "noisy")
        for _ in range(3):
            self.assertEqual(await self.sup.call("a", "x", None), {"ok": True})
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)

    async def test_manifest_limits_are_clamped_and_hostile_types_ignored(self):
        lim = fy_backend_rules.limits({"backend": {"timeout": True, "idle": "x", "concurrency": 99, "memory_mb": 1e9, "keepalive": "yes", "startup_timeout": float("nan")}})
        self.assertEqual((lim["timeout"], lim["idle"], lim["concurrency"], lim["memory_mb"], lim["keepalive"], lim["startup_timeout"]), (10, 120, 8, 64, False, 10))
        self.assertEqual(fy_backend_rules.limits({})["memory_mb"], 32)
        with mock.patch.dict(fy_backend_rules.LIMITS, {"timeout": (10, 1, 60), "idle": (120, 10, 3600), "startup_timeout": (10, 1, 60)}):
            lim = fy_backend_rules.limits({"timeout": 500, "backend": {"idle": 1, "memory_mb": 1, "concurrency": 0, "keepalive": True}})
            self.assertEqual((lim["timeout"], lim["idle"], lim["memory_mb"], lim["concurrency"], lim["keepalive"]), (60, 10, 16, 1, True))
            lim = fy_backend_rules.limits({"timeout": 5, "backend": {"timeout": 7}})
            self.assertEqual(lim["timeout"], 7)
            self.assertEqual(fy_backend_rules.limits({"timeout": 5, "backend": "x"})["timeout"], 5)
            self.assertEqual(fy_backend_rules.limits({})["timeout"], 10)

    async def test_status_shape(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        st = self.sup.status()["a"]
        self.assertEqual(set(st), {"state", "os_pid", "rss_kb", "calls", "crashes", "last_error", "note", "last_used", "limits_applied", "limits_warning"})
        self.assertEqual((st["calls"], st["crashes"], st["last_error"]), (1, 0, None))
        self.assertEqual(st["last_used"], self.host.clock)
        self.assertIsInstance(st["limits_applied"], bool)
        self.assertEqual(st["limits_warning"] is None, st["limits_applied"])
        if sys.platform.startswith("linux"):
            self.assertGreater(st["rss_kb"], 1000)
        else:
            self.assertIsNone(st["rss_kb"])


WEDGE = """
import sys, json, subprocess
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], stdin=subprocess.DEVNULL, stdout=sys.stdout, stderr=subprocess.DEVNULL)
while True:
    line = sys.stdin.buffer.readline()
    if not line:
        break
    m = json.loads(line)
    sys.stdout.write(json.dumps({"re": m["id"], "ok": True, "result": {"pid": child.pid}}) + chr(10))
    sys.stdout.flush()
    if m["op"] == "unload":
        break
"""


def kill_pid(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass


class LifecycleFixTests(SupCase):
    def gated(self):
        gate, procs = asyncio.Event(), []

        async def spawn(argv, env, cwd):
            await gate.wait()
            proc = await asyncio.create_subprocess_exec(sys.executable, "-c", "import time; time.sleep(30)", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=fy_proto.LINE_MAX + 2)
            procs.append(proc)
            return proc

        sup = Supervisor(self.host, spawn=spawn)
        d, m = harness.make_plugin(self.root, "r", "ok")
        sup.register("r", d, m)
        self.addAsyncCleanup(sup.shutdown, 1.0)
        self.addCleanup(lambda: [p.kill() for p in procs if p.returncode is None])
        return sup, d, m, gate, procs

    async def test_a_child_holding_the_pipe_does_not_wedge_the_module(self):
        async def spawn(argv, env, cwd):
            return await asyncio.create_subprocess_exec(sys.executable, "-c", WEDGE, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=fy_proto.LINE_MAX + 2)

        sup = Supervisor(self.host, spawn=spawn)
        d, m = harness.make_plugin(self.root, "r", "ok")
        sup.register("r", d, m)
        self.addAsyncCleanup(sup.shutdown, 1.0)
        child = (await sup.call("r", "x", None))["pid"]
        self.addCleanup(kill_pid, child)
        w = sup._ws["r"]
        started = time.monotonic()
        with mock.patch.object(fy_supervisor, "EXIT_WAIT", 0.4):
            await asyncio.wait_for(sup.stop("r"), 8)
            await self.until(lambda: w.proc is None, 5)
        self.assertEqual(w.state, "stopped")
        self.assertLess(time.monotonic() - started, 4)

    async def test_group_is_swept_after_a_normal_exit(self):
        calls = []
        with mock.patch.object(os, "killpg", lambda pg, sig: calls.append((pg, sig)), create=True), mock.patch.object(fy_backend_process.signal, "SIGKILL", 9, create=True):
            self.reg("a", "ok")
            await self.sup.call("a", "echo", 1)
            pid = self.sup.status()["a"]["os_pid"]
            await self.sup.stop("a")
            await self.until(lambda: (pid, 9) in calls)

    @LINUX
    async def test_grandchildren_die_on_a_normal_unload(self):
        self.reg("a", "forkbomb", timeout=5)
        child = await self.sup.call("a", "spawn", None)
        os.kill(child, 0)
        await self.sup.stop("a")

        def gone():
            try:
                os.kill(child, 0)
                with open("/proc/%d/stat" % child) as f:
                    return f.read().split(")")[1].split()[0] == "Z"
            except OSError:
                return True

        await self.until(gone, 5)

    async def test_reload_during_boot_kills_the_booting_worker_and_starts_no_second_one(self):
        sup, d, m, gate, procs = self.gated()
        old = sup._ws["r"]
        call = asyncio.ensure_future(sup.call("r", "x", None))
        await self.until(lambda: old.starting and old.state == "starting")
        sup.forget("r")
        sup.register("r", d, m)
        gate.set()
        with self.assertRaises(BackendError) as ctx:
            await call
        self.assertEqual(ctx.exception.code, "forgotten")
        await self.until(lambda: len(procs) == 1 and procs[0].returncode is not None)
        await self.until(lambda: old.state != "starting")
        self.assertEqual((old.proc, old.state), (None, "stopped"))
        self.assertIsNot(sup._ws["r"], old)
        self.assertIsNone(sup._ws["r"].proc)
        self.assertEqual(len(procs), 1)

    async def test_stop_during_boot_cancels_the_boot(self):
        sup, d, m, gate, procs = self.gated()
        w = sup._ws["r"]
        call = asyncio.ensure_future(sup.call("r", "x", None))
        await self.until(lambda: w.starting and w.state == "starting")
        await sup.stop("r", "disable")
        gate.set()
        with self.assertRaises(BackendError) as ctx:
            await call
        self.assertEqual(ctx.exception.code, "stopped")
        await self.until(lambda: len(procs) == 1 and procs[0].returncode is not None)
        await self.until(lambda: w.state != "starting")
        self.assertEqual((w.proc, w.state), (None, "stopped"))

    async def test_shutdown_kills_a_worker_that_is_still_booting(self):
        sup, d, m, gate, procs = self.gated()
        w = sup._ws["r"]
        call = asyncio.ensure_future(sup.call("r", "x", None))
        await self.until(lambda: w.starting and w.state == "starting")
        asyncio.get_running_loop().call_later(0.2, gate.set)
        await sup.shutdown(total=3.0)
        self.assertEqual(len(procs), 1)
        self.assertIsNotNone(procs[0].returncode)
        self.assertIsNone(w.proc)
        with self.assertRaises(BackendError) as ctx:
            await call
        self.assertEqual(ctx.exception.code, "shutdown")

    async def test_crashes_outside_the_window_are_pruned_when_counting(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        w = self.worker("a")
        w.crashes.extend([self.host.clock - 10, self.host.clock - 5])
        self.host.clock += 3600
        w.proc.kill()
        await self.until(lambda: w.proc is None, 5)
        self.assertEqual(self.state("a"), "crashed")
        self.assertEqual(len(w.crashes), 1)

    async def test_worker_writes_no_bytecode(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        await self.sup.stop("a")
        self.assertEqual(list(self.root.rglob("__pycache__")), [])

    async def test_uninstall_hook_sees_the_truthful_purge_flag_but_data_is_kept_without_do_purge(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        out = await self.sup.uninstall("a", purge=True, do_purge=False)
        self.assertIn("uninstall purge=True", self.hooks("a"))
        self.assertEqual(self.host.purged, [])
        self.assertEqual((out["ok"], out["purged"], out["hook"]), (True, False, "ran"))
        out = await self.sup.uninstall("a", purge=True)
        self.assertEqual((out["purged"], self.host.purged), (True, ["a"]))

    async def test_host_calls_are_attributed_to_the_process_never_to_the_payload(self):
        seen = []
        self.host.hostcalls["files"] = lambda pid, arg: seen.append((pid, arg)) or {"entries": []}
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        w = self.worker("a")
        await self.sup.requests._run(w, w.proc, "files", 77, {"pid": "victim", "root": "data"})
        self.assertEqual(seen, [("a", {"pid": "victim", "root": "data"})])


class FakeStdout:
    def __init__(self):
        self.eof = 0

    def feed_eof(self):
        self.eof += 1


class ExitedProc:
    def __init__(self):
        self.pid, self.returncode, self.stdout = 4242, 0, FakeStdout()

    async def wait(self):
        await asyncio.Event().wait()


class SweepTests(SupCase):
    async def test_reap_sweeps_and_finishes_when_wait_never_returns(self):
        calls, proc = [], ExitedProc()
        reader = asyncio.ensure_future(asyncio.Event().wait())
        async def exited(p):
            return None

        with mock.patch.object(os, "killpg", lambda pg, sig: calls.append((pg, sig)), create=True), mock.patch.object(fy_backend_process.signal, "SIGKILL", 9, create=True), mock.patch.object(fy_supervisor, "EXIT_WAIT", 0.01), mock.patch.object(self.sup.processes, "exited", exited):
            await asyncio.wait_for(self.sup._reap(fy_supervisor.Record("a"), proc, reader), 2)
        reader.cancel()
        self.assertEqual(calls, [(4242, 9)])
        self.assertEqual(proc.stdout.eof, 1)

    async def test_down_sweeps_the_group_of_an_exited_worker(self):
        calls, proc, w = [], ExitedProc(), fy_supervisor.Record("a")
        w.proc, w.stopping = proc, True
        with mock.patch.object(os, "killpg", lambda pg, sig: calls.append((pg, sig)), create=True), mock.patch.object(fy_backend_process.signal, "SIGKILL", 9, create=True):
            self.sup._down(w, proc)
        self.assertEqual(calls, [(4242, 9)])
        self.assertIsNone(w.proc)

    @LINUX
    async def test_exited_wakes_for_a_real_process(self):
        proc = await asyncio.create_subprocess_exec(sys.executable, "-c", "pass")
        await asyncio.wait_for(self.sup.processes.exited(proc), 5)
        self.assertEqual(await asyncio.wait_for(proc.wait(), 5), 0)


class LinuxProcessTests(SupCase):
    @LINUX
    async def test_worker_is_a_session_leader_with_no_new_privs_and_low_priority(self):
        self.reg("a", "ok")
        pid = await self.sup.call("a", "pid", None)
        self.assertEqual(os.getpgid(pid), pid)
        self.assertEqual(await self.sup.call("a", "nnp", None), "1")
        self.assertEqual(await self.sup.call("a", "nice", None), 19)

    @LINUX
    async def test_sudo_cannot_gain_privileges(self):
        self.reg("a", "sudo")
        out = await self.sup.call("a", "x", None)
        self.assertTrue(out.get("error") or out.get("code") != 0)

    @LINUX
    async def test_memory_cap_is_applied_and_reported(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        limits = await self.sup.call("a", "limits", None)
        st = self.sup.status()["a"]
        self.assertTrue(st["limits_applied"], st)
        self.assertIsNone(st["limits_warning"])
        self.assertGreater(limits["RLIMIT_DATA"][0], 32 << 20)


if __name__ == "__main__":
    unittest.main()
