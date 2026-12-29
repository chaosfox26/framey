"""Starting, stopping and removing one plugin's backend."""

import asyncio
import os
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from supervisor_fixture import SupCase
import harness
import fy_proto
import fy_backend_process
import fy_supervisor
from fy_supervisor import BackendError, Supervisor


class LazyStartTests(SupCase):
    async def test_register_costs_nothing(self):
        calls = []
        sup = Supervisor(self.host, spawn=lambda *a: calls.append(a))
        d, m = harness.make_plugin(self.root, "a", "ok")
        sup.register("a", d, m)
        self.assertEqual(calls, [])
        self.assertEqual(sup._tasks, set())
        w = sup._ws["a"]
        self.assertEqual((w.state, w.proc, w.timer, w.os_pid), ("stopped", None, None, None))
        self.assertEqual(sup.status()["a"]["state"], "stopped")
        self.assertFalse((self.root / "home").exists())

    async def test_first_call_starts_one_process_second_reuses_it(self):
        self.reg("a", "ok")
        self.assertIsNone(self.sup.status()["a"]["os_pid"])
        first = await self.sup.call("a", "pid", None)
        self.assertEqual(self.state("a"), "ready")
        self.assertEqual(await self.sup.call("a", "pid", None), first)
        self.assertEqual(self.sup.status()["a"]["os_pid"], first)
        self.assertNotEqual(first, os.getpid())

    async def test_unregistered_and_missing_backend(self):
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("nope", "x", None)
        self.assertEqual(ctx.exception.code, "no_backend")
        d, m = harness.make_plugin(self.root, "b", "ok")
        (d / "backend.py").unlink()
        self.sup.register("b", d, m)
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("b", "x", None)
        self.assertEqual(ctx.exception.code, "no_backend")
        self.assertEqual(self.state("b"), "stopped")

    async def test_bad_plugin_id_rejected(self):
        for bad in ("../x", "A", "", "x" * 33, None, 5):
            with self.assertRaises(ValueError):
                self.sup.register(bad, self.root, {})

    async def test_spawn_injection_receives_contract_arguments(self):
        seen = []

        def spawn(argv, env, cwd):
            seen.append((argv, env, cwd))
            raise OSError("no process for you")

        sup = Supervisor(self.host, spawn=spawn)
        d, m = harness.make_plugin(self.root, "a", "ok")
        sup.register("a", d, m)
        with self.assertRaises(BackendError) as ctx:
            await sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "spawn")
        argv, env, cwd = seen[0]
        self.assertEqual(argv, [sys.executable, "-I", "-B", str(self.root / "fy_worker.py")])
        self.assertEqual(env["FRAMEY_PLUGIN"], "a")
        self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")
        self.assertEqual(Path(cwd), self.data_dir("a"))
        self.assertEqual(sup.status()["a"]["state"], "crashed")
        with self.assertRaises(BackendError) as ctx:
            await sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "backoff")
        self.assertEqual(len(seen), 1)


class ResultCapTests(SupCase):
    async def test_oversize_result_and_unserialisable_result(self):
        self.reg("a", "bigresult")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "s", fy_proto.PAYLOAD_MAX)
        self.assertEqual(ctx.exception.code, "too_large")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "obj", None)
        self.assertEqual(ctx.exception.code, "bad_result")
        self.assertEqual(len(await self.sup.call("a", "s", 1000)), 1000)
        self.assertEqual(self.state("a"), "ready")

    async def test_oversize_argument_is_refused_before_any_process(self):
        self.reg("a", "bigresult")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "s", "x" * fy_proto.PAYLOAD_MAX)
        self.assertEqual(ctx.exception.code, "too_large")
        self.assertEqual(self.state("a"), "stopped")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "s", object())
        self.assertEqual(ctx.exception.code, "bad_arg")
        for method in ("", 5, "m" * 200):
            with self.assertRaises(BackendError) as ctx:
                await self.sup.call("a", method, None)
            self.assertEqual(ctx.exception.code, "bad_method")
        self.assertEqual(self.state("a"), "stopped")

    async def test_argument_just_under_the_cap_round_trips(self):
        self.reg("a", "ok")
        arg = "y" * (fy_proto.PAYLOAD_MAX - 200)
        self.assertEqual(await self.sup.call("a", "echo", arg), {"echo": arg})


class StageTests(SupCase):
    async def test_startup_failure_marks_failed_with_stage_and_stops_process(self):
        self.reg("a", "startup_fail")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.stage, "startup")
        self.assertIn("startup boom", str(ctx.exception))
        st = self.sup.status()["a"]
        self.assertEqual((st["state"], st["os_pid"], st["crashes"]), ("failed", None, 0))
        self.assertEqual(st["last_error"]["stage"], "startup")
        self.assertEqual(self.host.states, {})
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual((ctx.exception.code, ctx.exception.stage), ("failed", "startup"))

    async def test_startup_timeout_is_enforced_and_fails_the_module(self):
        self.reg("a", "startup_hang", startup_timeout=0.5)
        started = time.monotonic()
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertLess(time.monotonic() - started, 6)
        self.assertEqual((ctx.exception.code, ctx.exception.stage), ("timeout", "startup"))
        self.assertEqual(self.state("a"), "failed")
        self.assertIsNone(self.sup.status()["a"]["os_pid"])

    async def test_import_failure_has_import_stage(self):
        self.reg("a", "import_fail")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.stage, "import")
        self.assertEqual(self.state("a"), "failed")

    async def test_fresh_install_has_no_migration_and_records_state(self):
        self.reg("a", "ok", )
        await self.sup.call("a", "echo", 1)
        self.assertEqual([l for l in self.hooks("a") if l.startswith("migrate")], [])
        self.assertEqual(self.host.snapshots, [])
        self.assertEqual(self.host.states["a"]["ver"], "1.0.0")
        self.assertIsNone(self.host.states["a"]["data_v"])

    async def test_migration_due_on_version_or_data_version_change(self):
        d, m = self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        await self.sup.stop("a")
        m.update(version="1.1.0", data_version=2)
        self.sup.register("a", d, m)
        await self.sup.call("a", "echo", 1)
        lines = self.hooks("a")
        mig = [i for i, l in enumerate(lines) if l.startswith("migrate")]
        self.assertEqual([lines[i] for i in mig], ["migrate 1.0.0 1.1.0 None 2"])
        self.assertTrue(lines[mig[0] + 1].startswith("startup"))
        self.assertEqual(self.host.snapshots, ["a"])
        self.assertEqual(self.host.dropped, ["a"])
        self.assertEqual((self.host.states["a"]["ver"], self.host.states["a"]["data_v"]), ("1.1.0", 2))
        await self.sup.stop("a")
        self.sup.register("a", d, m)
        await self.sup.call("a", "echo", 1)
        self.assertEqual(len([l for l in self.hooks("a") if l.startswith("migrate")]), 1)
        m.update(data_version=3)
        await self.sup.stop("a")
        self.sup.register("a", d, m)
        await self.sup.call("a", "echo", 1)
        self.assertIn("migrate 1.1.0 1.1.0 2 3", self.hooks("a"))

    async def test_migrate_failure_keeps_the_record_and_uses_up_the_snapshot(self):
        self.host.states["a"] = {"ver": "0.9.0", "data_v": 1}
        self.reg("a", "migrate_fail")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.stage, "migrate")
        self.assertIn("migrate boom", str(ctx.exception))
        self.assertEqual(self.host.states["a"], {"ver": "0.9.0", "data_v": 1})
        self.assertEqual(self.host.snapshots, ["a"])
        self.assertEqual(self.host.restored, ["a"])
        self.assertEqual(self.host.dropped, ["a"])
        st = self.sup.status()["a"]
        self.assertEqual((st["state"], st["os_pid"], st["last_error"]["stage"]), ("failed", None, "migrate"))

    async def test_failed_restore_is_logged_and_the_migrate_error_still_surfaces(self):
        self.host.states["a"] = {"ver": "0.9.0", "data_v": 1}
        self.host.restore_snapshot = mock.Mock(side_effect=OSError("read only"))
        self.reg("a", "migrate_fail")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.stage, "migrate")
        self.assertTrue(any("could not restore" in line for line in self.host.logged))
        self.assertEqual(self.host.dropped, [])

    async def test_startup_failure_without_a_migration_restores_nothing(self):
        self.reg("a", "startup_fail")
        with self.assertRaises(BackendError):
            await self.sup.call("a", "x", None)
        self.assertEqual((self.host.snapshots, self.host.restored), ([], []))

    async def test_snapshot_failure_blocks_the_migration(self):
        self.host.states["a"] = {"ver": "0.9.0"}
        self.host.snapshot_settings = mock.Mock(side_effect=OSError("disk full"))
        self.reg("a", "ok")
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "echo", 1)
        self.assertEqual(ctx.exception.stage, "migrate")
        self.assertEqual([l for l in self.hooks("a") if l.startswith("migrate")], [])
        self.assertEqual(self.host.restored, [])

    async def test_arity_hooks_legacy_unload_without_argument(self):
        self.reg("a", "legacy")
        self.assertEqual(await self.sup.call("a", "x", None), {"legacy": "x"})
        await self.sup.stop("a", "update")
        self.assertEqual(self.hooks("a"), ["startup noarg", "unload noarg"])


class StopTests(SupCase):
    async def test_stop_runs_unload_with_reason_and_leaves_registration(self):
        self.reg("a", "ok")
        self.reg("b", "ok")
        await self.sup.call("a", "echo", 1)
        keep = await self.sup.call("b", "pid", None)
        await self.sup.stop("a", "disable")
        self.assertIn("unload disable", self.hooks("a"))
        self.assertEqual((self.state("a"), self.sup.status()["a"]["os_pid"]), ("stopped", None))
        self.assertEqual(await self.sup.call("b", "pid", None), keep)
        self.assertEqual(await self.sup.call("a", "echo", 2), {"echo": 2})

    async def test_unknown_reason_becomes_reload(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        await self.sup.stop("a", "banana")
        self.assertIn("unload reload", self.hooks("a"))

    async def test_unload_hang_is_killed_in_bounded_time(self):
        self.reg("a", "unload_hang")
        await self.sup.call("a", "x", None)
        started = time.monotonic()
        await self.sup.stop("a")
        self.assertLess(time.monotonic() - started, fy_supervisor.UNLOAD_WAIT + fy_supervisor.EXIT_WAIT + fy_backend_process.TERM_WAIT + fy_backend_process.KILL_WAIT + 3)
        self.assertEqual((self.state("a"), self.sup.status()["a"]["os_pid"], self.sup.status()["a"]["crashes"]), ("stopped", None, 0))

    async def test_stop_of_hung_worker_kills_it(self):
        self.reg("a", "hang_sync", timeout=0.3)
        await self.sup.call("a", "quick", None)
        with self.assertRaises(BackendError):
            await self.sup.call("a", "hang", None)
        await self.sup.stop("a")
        self.assertEqual(self.state("a"), "stopped")
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)

    async def test_restart_rereads_manifest_and_keeps_others(self):
        d, m = self.reg("a", "slow", timeout=0.3)
        self.reg("b", "ok")
        keep = await self.sup.call("b", "pid", None)
        await self.sup.call("a", "x", 0)
        m["backend"] = {"timeout": 2}
        (d / "plugin.json").write_text(__import__("json").dumps(m))
        await self.sup.restart("a")
        self.assertEqual(self.worker("a").lim["timeout"], 2)
        self.assertEqual(self.state("a"), "stopped")
        self.assertEqual(await self.sup.call("b", "pid", None), keep)

    async def test_forget_removes_and_stops(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        w = self.worker("a")
        self.sup.forget("a", "uninstall")
        self.assertNotIn("a", self.sup.status())
        await asyncio.wait_for(w.exited, 8)
        self.assertIn("unload uninstall", self.hooks("a"))
        with self.assertRaises(BackendError):
            await self.sup.call("a", "x", None)


    async def test_forget_without_a_reason_never_claims_an_uninstall(self):
        for pid, reason in (("a", None), ("b", "disable")):
            self.reg(pid, "ok")
            await self.sup.call(pid, "echo", 1)
            if reason:
                await self.sup.stop(pid, reason)
                await self.sup.call(pid, "echo", 2)
            w = self.worker(pid)
            self.sup.forget(pid)
            await asyncio.wait_for(w.exited, 8)
            self.assertEqual(self.hooks(pid)[-1], "unload " + (reason or "reload"))


class UninstallTests(SupCase):
    async def test_hook_before_unload_and_purge_flag(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        out = await self.sup.uninstall("a", purge=True)
        self.assertTrue(out["ok"])
        self.assertTrue(out["purged"])
        self.assertEqual(out["hook"], "ran")
        lines = self.hooks("a")
        self.assertEqual(lines[-2:], ["uninstall purge=True", "unload uninstall"])
        self.assertEqual(self.host.purged, ["a"])
        self.assertEqual(self.state("a"), "stopped")

    async def test_no_purge_keeps_data(self):
        self.reg("a", "ok")
        await self.sup.call("a", "echo", 1)
        out = await self.sup.uninstall("a")
        self.assertEqual((out["ok"], out["purged"]), (True, False))
        self.assertEqual(self.host.purged, [])
        self.assertIn("uninstall purge=False", self.hooks("a"))

    async def test_uninstall_starts_a_stopped_worker_to_run_the_hook(self):
        self.reg("a", "ok")
        out = await self.sup.uninstall("a", purge=False)
        self.assertEqual(out["hook"], "ran")
        self.assertIn("uninstall purge=False", self.hooks("a"))

    async def test_broken_backend_does_not_block_removal(self):
        self.reg("a", "startup_fail")
        out = await self.sup.uninstall("a", purge=True)
        self.assertEqual((out["ok"], out["purged"], out["hook"]), (True, True, "skipped"))
        self.assertIn("startup boom", out["error"])

    async def test_unregistered_plugin_can_still_be_purged(self):
        out = await self.sup.uninstall("ghost", purge=True)
        self.assertEqual((out["ok"], out["purged"]), (True, True))
        self.assertEqual(self.host.purged, ["ghost"])

    async def test_purge_failure_is_reported_not_raised(self):
        self.host.purge = lambda pid: {"removed": [], "failed": ["data"]}
        out = await self.sup.uninstall("ghost", purge=True)
        self.assertFalse(out["purged"])


class FixTests(SupCase):
    async def test_missing_xdg_runtime_fails_closed_without_tmp_fallback(self):
        self.reg("a", "ok")
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(fy_supervisor.fy_store, "runtime_root", return_value=None):
            os.environ.pop("XDG_RUNTIME_DIR", None)
            with self.assertRaises(BackendError) as cm:
                await self.sup.call("a", "echo", 1)
            self.assertEqual(cm.exception.code, "runtime")
            with self.assertRaises(BackendError):
                await self.sup.call("a", "echo", 1)
        self.assertEqual(len([m for m in self.host.logged if "XDG_RUNTIME_DIR" in m]), 1)
        self.assertNotEqual(self.sup.status()["a"]["state"], "starting")

    async def test_crash_wakes_slot_waiters(self):
        fut = asyncio.get_running_loop().create_future()
        self.sup._freed.append(fut)
        self.sup._crashed(fy_supervisor.Record("a"), "could not start backend")
        self.assertTrue(fut.done())

    async def test_forgotten_live_worker_counts_toward_memory(self):
        w = fy_supervisor.Record("a")
        w.state, w.lim = "ready", {"memory_mb": 32}
        self.sup._old.add(w)
        self.assertEqual(sum(w.lim["memory_mb"] for w in self.sup._running()), 32)

    async def test_hard_kill_skipped_when_exit_landed_after_timeout(self):
        proc = types.SimpleNamespace(pid=1, returncode=None)

        async def wait():
            await asyncio.Event().wait()

        def soft(p, hard):
            if not hard:
                p.returncode = 0

        proc.wait = wait
        with mock.patch.object(fy_backend_process, "TERM_WAIT", 0.01), mock.patch.object(self.sup.processes, "signal", side_effect=soft) as sig:
            await self.sup.processes.kill(proc)
        self.assertEqual([c.args[1] for c in sig.call_args_list], [False])


if __name__ == "__main__":
    unittest.main()
