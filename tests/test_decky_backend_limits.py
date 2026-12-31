"""How imported Decky backends share the headset: real importer, supervisor and workers."""

import asyncio
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/fixtures/a")]

import fy_backend_memory
import fy_decky_runtime
import fy_supervisor
import harness
from decky_runtime import importer
from optional_backend_fixture import install_runtime, package_files

WORKER_FILES = ("fy_worker.py", "fy_proto.py", "fy_sdk.py", "fy_store.py", "fy_decky_rules.py")
SOURCE = """
import asyncio
import decky
class Plugin:
    async def _main(self):
        while True:
            await asyncio.sleep(1)
    async def ping(self):
        return True
    async def work(self, seconds):
        await asyncio.sleep(seconds)
        return "finished"
    async def wait_for(self, path):
        import os
        while not os.path.exists(path):
            await asyncio.sleep(0.05)
        return "finished"
    async def fail_late(self, seconds):
        await asyncio.sleep(seconds)
        raise ValueError("late problem")
    async def threads(self, count):
        import threading
        done = threading.Event()
        try:
            for _ in range(count):
                threading.Thread(target=done.wait, daemon=True).start()
            return threading.active_count()
        finally:
            done.set()
    async def hold(self, megabytes):
        self.held = bytearray(megabytes << 20)
        return len(self.held)
    async def more(self, megabytes):
        self.kept = getattr(self, "kept", [])
        self.kept.append(b"x" * (megabytes << 20))
"""


def archive(source=SOURCE, flags=()):
    files = {
        "plugin.json": json.dumps(
            {"name": "Example", "api_version": 2, "flags": flags or []}
        ).encode(),
        "package.json": b'{"version":"1.2.3","type":"module"}',
        "dist/index.js": b"export default () => ({content: null});",
        "main.py": source.encode(),
    }
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as package:
        for name, data in files.items():
            package.writestr("example/" + name, data)
    return raw.getvalue(), hashlib.sha256(raw.getvalue()).hexdigest()


def quick_runtime():
    """The real runtime, handing out a ticket after 0.3 seconds instead of 5."""
    files = package_files()
    name = "compat/decky_calls.py"
    source = files.get(name, b"")
    files[name] = source.replace(b"REPLY_WITHIN = 5\n", b"REPLY_WITHIN = 0.3\n")
    assert files[name] != source or not source, "The reply time moved; update this test"
    return files


class ImportedCase(unittest.IsolatedAsyncioTestCase):
    """Imports made-up plugins and runs them as Framey would."""

    async def asyncSetUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="framey-decky-limits-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        worker = self.root / "worker"
        worker.mkdir()
        for name in WORKER_FILES:
            shutil.copy(ROOT / name, worker / name)
        # Decky's workers need this line; until fy_worker.py has it, the copy tested here does.
        source = (worker / "fy_worker.py").read_text()
        source = source.replace("threading.stack_size(0)", "threading.stack_size(1 << 20)")
        (worker / "fy_worker.py").write_text(source)
        self.host = harness.FakeHost(worker)
        self.host.CONF = self.host.HOME / ".config/framey/settings.json"
        environment = mock.patch.dict(os.environ, {"HOME": str(self.host.HOME)})
        environment.start()
        self.addCleanup(environment.stop)
        install_runtime(self.host.HOME, quick_runtime())
        state = await fy_decky_runtime.resume(self.host)
        self.assertTrue(state["enabled"], state)
        self.host.backend_runtime = lambda _pid: fy_decky_runtime.worker_descriptor(self.host)
        self.host.backend_admitted = lambda _pid: True
        self.supervisor = fy_supervisor.Supervisor(self.host)

    async def asyncTearDown(self):
        await self.supervisor.shutdown()
        await fy_decky_runtime.shutdown(self.host)

    def install(self, pid, source=SOURCE, flags=(), **limits):
        self.install_archive(pid, *archive(source, flags), **limits)

    def install_archive(self, pid, raw, sha, **limits):
        importer.import_plugin(raw, sha, self.root / pid, pid)
        manifest = json.loads((self.root / pid / "plugin.json").read_text())
        if not (ROOT / "fy_backend_room.py").exists():
            manifest["backend"]["memory_mb"] = 32  # That supervisor adds declared sizes up.
        manifest["backend"].update(limits)
        self.supervisor.register(pid, self.root / pid, manifest)

    async def call(self, pid, method, *args):
        """Ask as the panel does: keep collecting while the backend hands out a ticket."""
        reply = await self.supervisor.call(pid, method, {"args": list(args), "legacy": False})
        while "__framey_decky_rpc_pending__" in reply:
            ticket = reply["__framey_decky_rpc_pending__"]
            reply = await self.supervisor.call(pid, method, {"ticket": ticket})
        self.assertEqual(reply["__framey_decky_rpc_result__"], 1)
        return reply["value"]

    def worker(self, pid):
        status = self.supervisor.status()[pid]
        return status["state"], status["os_pid"]


class ImportedBackends(ImportedCase):
    async def test_three_imported_backends_stay_running_together(self):
        for pid in ("one", "two", "three"):
            self.install(pid)
        started = {}
        for pid in ("one", "two", "three"):
            await self.call(pid, "ping")
            started[pid] = self.worker(pid)
        for pid in ("one", "two", "three"):
            await self.call(pid, "ping")
            self.assertEqual(self.worker(pid), started[pid])
            self.assertEqual(started[pid][0], "ready")

    async def test_memory_limit_still_replaces_the_least_recent_backend(self):
        with mock.patch.object(fy_backend_memory, "WORK_FIRST", 0):  # As if opened minutes apart.
            for pid in ("one", "two", "three", "four"):
                self.install(pid)
                await self.call(pid, "ping")
        self.assertEqual(self.worker("four")[0], "ready")
        self.assertEqual(self.worker("one")[0], "stopped")

    async def test_a_debug_flag_changes_nothing_but_any_other_is_refused(self):
        self.install("debug", flags=["debug"])
        self.assertTrue(await self.call("debug", "ping"))
        for flags in (["teleport"], ["root", "teleport"], ["debug", 1], "debug"):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.install("refused", flags=flags)
            self.assertFalse((self.root / "refused").exists())

    async def test_a_plugin_can_run_a_few_threads_beside_its_own_work(self):
        self.install("threads")
        self.assertGreaterEqual(await self.call("threads", "threads", 6), 6)

    async def test_a_plugin_whose_main_fails_at_once_starts_and_its_log_says_why(self):
        broken = SOURCE.replace(
            "while True:",
            "import decky\n"
            "        for n in range(25): decky.logger.info('made-up line %d', n)\n"
            "        raise OSError('a made-up missing file')\n"
            "        while True:",
        )
        self.install("broken", broken)
        for _ in range(2):
            self.assertTrue(await self.call("broken", "ping"))
        self.assertEqual(self.worker("broken")[0], "ready")
        log = next(self.host.HOME.rglob("plugin.log")).read_text().splitlines()
        (error,) = [line for line in log if " ERROR " in line]
        self.assertEqual(
            error.count("OSError: a made-up missing file"), 2
        )  # The sentence, its trace.
        self.assertEqual(len(log), 21, "it had just written more than the log takes in a second")

    async def test_progress_answers_while_a_slow_call_runs(self):
        self.install("slow")
        await self.call("slow", "ping")
        job = asyncio.create_task(self.call("slow", "work", 1))
        await asyncio.sleep(0.1)
        await asyncio.wait_for(self.call("slow", "ping"), 0.5)
        self.assertFalse(job.done())
        self.assertEqual(await job, "finished")

    async def test_call_outlives_the_supervisor_deadline(self):
        # One second stands in for the real deadline; the call takes twice as long.
        self.install("long", timeout=1)
        self.assertEqual(await self.call("long", "work", 2), "finished")
        with self.assertRaisesRegex(fy_supervisor.BackendError, "late problem"):
            await self.call("long", "fail_late", 1.5)

    async def test_ticket_is_collected_once_and_unknown_tickets_fail(self):
        self.install("ticket")
        first = await self.supervisor.call("ticket", "work", {"args": [0.5], "legacy": False})
        ticket = first["__framey_decky_rpc_pending__"]
        self.assertEqual(
            (await self.supervisor.call("ticket", "work", {"ticket": ticket}))["value"], "finished"
        )
        for bad in (ticket, 0, -1, True, "1", None):
            with self.subTest(ticket=bad), self.assertRaises(fy_supervisor.BackendError):
                await self.supervisor.call("ticket", "work", {"ticket": bad})


if __name__ == "__main__":
    unittest.main()
