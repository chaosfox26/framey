"""Each part of the backend supervisor on its own, and Framey with any one of them broken."""

import asyncio
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
import fy_backend_events
import fy_backend_process
import fy_backend_requests
import fy_backend_rules
import fy_backend_start
import fy_store

PARTS = ("events", "kin", "places", "process", "requests", "room", "rules", "start", "talk")


class BrokenPartTests(unittest.IsolatedAsyncioTestCase):
    async def broken(self, name, *users):
        """A loader in which `name` cannot be imported; `users` are the modules built on it."""
        patcher = mock.patch.dict(sys.modules, {name: None})
        patcher.start()
        self.addCleanup(patcher.stop)
        for user in users:
            sys.modules.pop(user, None)
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        return loader, patcher

    async def test_framey_starts_and_says_so_without_any_one_part(self):
        for part in PARTS:
            with self.subTest(part=part):
                users = {"fy_supervisor", "fy_backend_process"} - {"fy_backend_" + part}
                loader, patcher = await self.broken("fy_backend_" + part, *users)
                loader.plugin("p", {"api": 1}, backend="def call(m, a): return a")
                loader.fy.load_backends()
                self.assertEqual([m["id"] for m in await loader.core("list")], ["p"])
                with self.assertRaisesRegex(RuntimeError, "fy_supervisor unavailable"):
                    await loader.fy.backend("p", "x", 1)
                self.assertIn("fy_backend_" + part, loader.errors.getvalue())
                self.assertEqual(await loader.core("uninstall", "p"), {"ok": True})
                patcher.stop()

    async def test_without_a_part_that_splits_programs_off_each_has_its_own(self):
        for part in ("fy_backend_split", "fy_backend_ready", "fy_backend_pack"):
            with self.subTest(part):
                loader, patcher = await self.broken(part, "fy_supervisor")
                loader.plugin("p", {"api": 1}, backend="def call(m, a): return a")
                loader.fy.load_backends()
                self.assertEqual(await loader.fy.backend("p", "x", 1), 1)
                self.assertIn(part, loader.errors.getvalue())
                patcher.stop()

    async def test_a_plugin_is_uninstalled_also_without_the_part_for_its_goodbye(self):
        damaged = types.SimpleNamespace(farewell=mock.Mock(side_effect=ValueError("made-up damage")))
        for kind, part in (("missing", None), ("damaged", damaged)):
            with self.subTest(kind):
                loader, patcher = await self.broken("fy_backend_farewell", "fy_supervisor")
                sys.modules["fy_backend_farewell"] = part
                loader.plugin("p", {"api": 1}, backend="def call(m, a): return a")
                loader.fy.load_backends()
                self.assertEqual(await loader.fy.backend("p", "x", 1), 1)
                left = await loader.fy.supervisor.uninstall("p")
                self.assertEqual((left["ok"], left["hook"]), (True, "failed"))
                self.assertIn("could not clean up", left["error"])
                self.assertEqual(loader.fy.supervisor.status()["p"]["state"], "stopped")
                self.assertIn("fy_backend_farewell", loader.errors.getvalue())
                patcher.stop()

    async def test_without_the_cleaner_nothing_uncleaned_is_shown(self):
        loader, _ = await self.broken("fy_redact", "fy_diag", "fy_report")
        for method in ("diag", "report_draft"):
            out = await loader.core(method, {})
            self.assertEqual(list(out), ["error"], out)


class EventTests(unittest.TestCase):
    def test_pending_counts_what_is_still_to_be_delivered(self):
        hub = fy_backend_events.EventHub(lambda: None)
        for n in range(3):
            hub.put("p", "tick", n)
        self.assertEqual(hub.pending(), 3)
        hub.take(1)
        self.assertEqual(hub.pending(), 2)
        hub.clear("p")
        self.assertEqual(hub.pending(), 0)


class RequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_every_answer_is_a_result_or_an_error(self):
        async def slow(pid, arg):
            await asyncio.sleep(30)

        calls = {
            "files": lambda pid, arg: [pid, arg],
            "log": lambda pid, arg: object(),
            "fetch": slow,
        }
        host = types.SimpleNamespace(hostcalls=calls)
        answer = fy_backend_requests.answer
        self.assertEqual(await answer(host, "p", "files", 1), (["p", 1], None))
        with mock.patch.object(fy_backend_requests, "HOST_TIMEOUT", 0.05):
            for op, code in (
                ("log", "bad_result"),
                ("resource", "unavailable"),
                ("fetch", "timeout"),
            ):
                result, error = await answer(host, "p", op, 1)
                self.assertEqual((result, error["code"]), (None, code))


class StartTests(unittest.IsolatedAsyncioTestCase):
    def start(self, state, replies):
        self.did = []

        def note(name):
            return lambda *a: self.did.append(name)

        host = types.SimpleNamespace(
            VERSION="1",
            API_GENERATION=1,
            PLATFORM="linux",
            log=note("log"),
            now=lambda: 5,
            module_state=lambda pid: state,
            set_module_state=note("saved"),
            snapshot_settings=note("copied"),
            restore_snapshot=note("restored"),
            drop_snapshot=note("dropped"),
        )

        async def ask(message, timeout):
            self.did.append(message["op"])
            return replies.pop(0)

        home = pathlib.Path("/nowhere")
        dirs = fy_store.dirs("p", home=home, runtime_base=home)
        meta = {"id": "p", "version": "2"}
        return fy_backend_start.Start(host, "p", home, meta, fy_backend_rules.limits({}), dirs, ask)

    async def test_an_update_copies_migrates_starts_saves_and_drops_the_copy(self):
        start = self.start({"ver": "1"}, [{"ok": True}, {"ok": True, "result": {"hooks": []}}])
        self.assertEqual(await start.run(), {"hooks": []})
        self.assertEqual(self.did, ["copied", "saved", "migrate", "startup", "saved", "dropped"])

    async def test_a_failed_startup_after_migrating_can_be_undone_once(self):
        start = self.start({"ver": "1"}, [{"ok": True}, {"ok": False, "error": {"message": "no"}}])
        with self.assertRaises(fy_backend_rules.BackendError) as ctx:
            await start.run()
        self.assertEqual((ctx.exception.stage, str(ctx.exception)), ("startup", "no"))
        await start.undo()
        self.assertEqual(
            self.did, ["copied", "saved", "migrate", "startup", "restored", "saved", "dropped"]
        )

    async def test_without_an_update_there_is_nothing_to_undo(self):
        start = self.start({"ver": "2"}, [{"ok": False}])
        with self.assertRaises(fy_backend_rules.BackendError):
            await start.run()
        await start.undo()
        self.assertEqual(self.did, ["startup"])


class ErrorOutputTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_plugin_that_prints_without_end_is_slowed_down(self):
        written = []

        class Endless:
            async def read(self, size):
                return b"x" * size

        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(
                fy_backend_process, "append_errors", lambda logs, chunk: written.append(len(chunk))
            ),
        ):
            log = fy_backend_process.ErrorLog(Endless(), folder)
            await asyncio.sleep(0.5)
            self.assertGreater(sum(written), 0)
            self.assertLessEqual(sum(written), fy_backend_process.ERR_RATE + 4096)
            before = sum(written)
            await asyncio.wait_for(log.finish(), 5)
            self.assertLessEqual(sum(written) - before, fy_backend_process.ERR_MAX)

    async def test_after_the_first_part_little_is_saved_and_the_log_says_so(self):
        for name, value in (("SAVE_FIRST", 40960), ("SAVE_LATER", 8192), ("SAVE_EVERY", 0.4)):
            patcher = mock.patch.object(fy_backend_process, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        written = []
        stream = asyncio.StreamReader()
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(
                fy_backend_process, "append_errors", lambda logs, chunk: written.append(chunk)
            ),
        ):
            log = fy_backend_process.ErrorLog(stream, folder)
            for _ in range(10):
                stream.feed_data(b"x" * 40960)
                await asyncio.sleep(0.1)
            saved = b"".join(written)
            self.assertGreaterEqual(len(saved), 40960)
            self.assertLess(len(saved), 40960 + 4 * 8192 + 2000)
            self.assertIn(b"left out", saved)
            self.assertIn(b"left out", saved[saved.index(b"left out") + 8 :])  # and later how much
            stream.feed_data(b"\nlast words\n")
            await asyncio.sleep(0.05)
            stream.feed_eof()
            await log.finish()
        self.assertTrue(b"".join(written).endswith(b"last words\n"))
        self.assertIn(b"last words", log.tail)

    async def test_a_plugin_that_prints_little_is_saved_whole_and_without_notes(self):
        stream = asyncio.StreamReader()
        with tempfile.TemporaryDirectory() as folder:
            log = fy_backend_process.ErrorLog(stream, pathlib.Path(folder))
            stream.feed_data(b"one\ntwo\n")
            await asyncio.sleep(0.05)
            stream.feed_eof()
            await log.finish()
            self.assertEqual((pathlib.Path(folder) / "worker.err").read_bytes(), b"one\ntwo\n")


if __name__ == "__main__":
    unittest.main()
