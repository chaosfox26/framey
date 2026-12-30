"""Updating an installed Decky runtime, going back, and recovering from a bad one.

Everything here is synthetic: a pretend host, pretend releases and no network.
"""

import asyncio
import json
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fy_decky_manager
import fy_decky_rules as rules
from test_fy_decky_runtime import ENTRY, Host, payload, runtime

BROKEN = ENTRY.replace(
    'host.calls.append("entry-start")',
    'host.calls.append("bad-start"); raise ValueError("synthetic start failure")',
)


class RuntimeUpdate(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.host = Host(Path(self.temp.name))

    async def asyncTearDown(self):
        await runtime.shutdown(self.host)
        self.temp.cleanup()

    def publish(self, version, **options):
        self.host.archive, self.host.release = payload(version=version, **options)

    async def ask(self, action):
        return await runtime.update(self.host, {"action": action})

    def folders(self):
        return sorted(p.name for p in (runtime._get(self.host).base / "versions").iterdir())

    async def test_check_says_whether_a_newer_release_exists_and_installs_nothing(self):
        await runtime.set_enabled(self.host, True)
        same = await self.ask("check")
        self.assertIs(same["update_available"], False)
        self.publish("0.10.0")
        newer = await self.ask("check")
        self.assertIs(newer["update_available"], True)
        self.assertEqual((newer["version"], newer["latest_version"]), ("0.1.0", "0.10.0"))
        self.assertEqual(len(self.folders()), 1)
        self.assertEqual(self.host.calls.count("entry-start"), 1)

    async def test_update_replaces_the_running_runtime_and_keeps_the_last_one(self):
        await runtime.set_enabled(self.host, True)
        old = runtime.acquire(self.host)
        self.publish("0.2.0")
        state = await self.ask("install")
        self.assertIsNone(state["error"])
        self.assertTrue(state["enabled"])
        self.assertEqual((state["version"], state["previous_version"]), ("0.2.0", "0.1.0"))
        self.assertGreater(state["generation"], old.generation)
        self.assertFalse(runtime.current(self.host, old))
        self.assertEqual(runtime.frontend(self.host)["version"], "0.2.0")
        self.assertEqual(
            self.host.calls,
            ["entry-start", "core-start", "core-stop", "entry-stop", "entry-start", "core-start"],
        )
        self.publish("0.3.0")
        await self.ask("install")
        self.assertEqual(len(self.folders()), 2)

    async def test_the_old_runtime_keeps_working_while_the_new_one_downloads(self):
        await runtime.set_enabled(self.host, True)
        old = runtime.acquire(self.host)
        started, release = threading.Event(), threading.Event()

        def block(url):
            if url != runtime.METADATA_URL:
                started.set()
                release.wait(2)

        self.publish("0.2.0")
        self.host.before_fetch = block
        update = asyncio.create_task(self.ask("install"))
        self.assertTrue(await asyncio.to_thread(started.wait, 1))
        self.assertTrue(runtime.current(self.host, old))
        release.set()
        self.assertEqual((await update)["version"], "0.2.0")

    async def test_nothing_newer_leaves_the_running_runtime_alone(self):
        self.publish("0.2.0")
        await runtime.set_enabled(self.host, True)
        old = runtime.acquire(self.host)
        for version in ("0.2.0", "0.1.0"):
            self.publish(version, extra={"other.py": b"OTHER = 1\n"})
            state = await self.ask("install")
            self.assertIs(state["update_available"], False)
            self.assertTrue(runtime.current(self.host, old))

    async def test_a_damaged_download_leaves_the_running_runtime_alone(self):
        await runtime.set_enabled(self.host, True)
        old = runtime.acquire(self.host)
        self.publish("0.2.0")
        self.host.archive = self.host.archive[:-1] + b"?"
        state = await self.ask("install")
        self.assertTrue(state["enabled"])
        self.assertEqual(state["version"], "0.1.0")
        self.assertEqual(state["error"]["code"], "archive_digest")
        self.assertTrue(runtime.current(self.host, old))
        self.assertIsNone(runtime.status(self.host)["error"])

    async def test_a_new_runtime_that_will_not_start_is_swapped_back(self):
        await runtime.set_enabled(self.host, True)
        self.publish("0.2.0", entry=BROKEN)
        state = await self.ask("install")
        self.assertTrue(state["enabled"], state)
        self.assertEqual(state["version"], "0.1.0")
        self.assertIn("synthetic start failure", state["error"]["message"])
        self.assertEqual(runtime.frontend(self.host)["version"], "0.1.0")
        saved = json.loads(runtime._get(self.host).path.read_text())
        self.assertTrue(saved["enabled"])
        self.assertEqual(saved["installed"]["version"], "0.1.0")
        self.assertEqual(len(self.folders()), 1)

    async def test_going_back_returns_to_the_runtime_before_the_update(self):
        await runtime.set_enabled(self.host, True)
        nothing = await self.ask("back")
        self.assertEqual(nothing["error"]["code"], "no_previous")
        self.publish("0.2.0")
        await self.ask("install")
        downloads = len(self.host.downloads)
        state = await self.ask("back")
        self.assertTrue(state["enabled"])
        self.assertEqual((state["version"], state["previous_version"]), ("0.1.0", "0.2.0"))
        self.assertEqual(len(self.host.downloads), downloads)

    async def test_updating_while_switched_off_does_not_switch_it_on(self):
        await runtime.set_enabled(self.host, True)
        await runtime.set_enabled(self.host, False)
        self.host.calls.clear()
        self.publish("0.2.0")
        state = await self.ask("install")
        self.assertEqual((state["version"], state["enabled"]), ("0.2.0", False))
        self.assertFalse(state["requested_enabled"])
        self.assertEqual(self.host.calls, [])

    async def test_switching_off_during_an_update_wins(self):
        await runtime.set_enabled(self.host, True)
        started, release = threading.Event(), threading.Event()

        def block(url):
            if url != runtime.METADATA_URL:
                started.set()
                release.wait(2)

        self.publish("0.2.0")
        self.host.before_fetch = block
        update = asyncio.create_task(self.ask("install"))
        self.assertTrue(await asyncio.to_thread(started.wait, 1))
        off = asyncio.create_task(runtime.set_enabled(self.host, False))
        await asyncio.sleep(0)
        release.set()
        await asyncio.gather(update, off)
        state = runtime.status(self.host)
        self.assertFalse(state["enabled"])
        self.assertFalse(state["requested_enabled"])
        self.assertEqual(self.host.calls.count("entry-start"), 1)

    async def test_what_runs_inside_steam_goes_while_it_can_still_save(self):
        """Its helper answers nobody any more once Decky support is off, or another version takes over."""

        async def leave(host, pid=None, only=None):
            self.assertEqual(only, "decky", "one made for Framey stays")
            on = runtime.status(host)["enabled"]
            host.calls.append("left while on" if on else "left too late")
            host.inside = []
            await host.pause()

        rooms = types.SimpleNamespace(DECKY="decky", only_there=lambda host: host.inside, leave=leave)
        self.host.use = {"fy_rooms": rooms}.get
        self.host.pause = lambda: asyncio.sleep(0)
        self.publish("0.1.0")
        for name, work, last in (
            ("off", lambda: runtime.set_enabled(self.host, False), "entry-stop"),
            ("update", lambda: self.ask("install"), "core-start"),
            ("remove", lambda: runtime.remove(self.host), "entry-stop"),
        ):
            with self.subTest(name):
                await runtime.set_enabled(self.host, True)
                self.host.inside = ["clock"]
                self.host.calls.clear()
                if name == "update":
                    self.publish("0.2.0")
                await work()
                self.assertEqual(self.host.calls[:3], ["left while on", "core-stop", "entry-stop"])
                self.assertEqual(self.host.calls[-1], last)
        # Switched off while they leave for an update: off is the last word.
        self.publish("0.2.0")
        await runtime.set_enabled(self.host, True)
        self.publish("0.3.0")
        self.host.inside, offs = ["clock"], []

        async def pause():
            if not offs:
                offs.append(asyncio.create_task(runtime.set_enabled(self.host, False)))
                await asyncio.sleep(0.05)

        self.host.pause = pause
        await self.ask("install")
        await offs[0]
        state = runtime.status(self.host)
        self.assertEqual((state["enabled"], state["requested_enabled"]), (False, False))
        await runtime.set_enabled(self.host, True)
        self.assertTrue(runtime.status(self.host)["enabled"])

    async def test_an_unwritable_state_file_stops_the_update_and_closes_the_old_runtime(self):
        await runtime.set_enabled(self.host, True)
        self.publish("0.2.0")
        with mock.patch.object(
            fy_decky_manager.Manager, "save", side_effect=OSError("synthetic full disk")
        ):
            state = await self.ask("install")
        self.assertFalse(state["enabled"])
        self.assertEqual((state["phase"], state["version"]), ("error", "0.1.0"))
        self.assertIn("synthetic full disk", state["error"]["message"])
        self.assertEqual(self.host.calls[-2:], ["core-stop", "entry-stop"])
        self.assertTrue((await runtime.set_enabled(self.host, True))["enabled"])

    async def test_requests_are_checked(self):
        for arg in [None, {}, {"action": "other"}, {"action": "check", "url": "x"}, {"action": 1}]:
            reply = await runtime.update(self.host, arg)
            self.assertEqual(reply["code"], "bad_request")
        self.assertEqual((await self.ask("install"))["error"]["code"], "runtime_missing")
        self.assertEqual(self.host.downloads, [])

    async def test_a_missing_updater_does_not_stop_the_runtime(self):
        with mock.patch.dict(sys.modules, {"fy_decky_update": None}):
            await runtime.set_enabled(self.host, True)
            reply = await self.ask("check")
            self.assertTrue(reply["enabled"])
            self.assertEqual(reply["error"]["code"], "updater_unavailable")


class MissingParts(unittest.IsolatedAsyncioTestCase):
    setUp, asyncTearDown = RuntimeUpdate.setUp, RuntimeUpdate.asyncTearDown

    async def test_an_installed_runtime_starts_without_the_download_module(self):
        with mock.patch.dict(sys.modules, {"fy_decky_package": None}):
            refused = await runtime.set_enabled(self.host, True)
            self.assertEqual(refused["error"]["code"], "download_unavailable")
        await runtime.set_enabled(self.host, True)
        await runtime.shutdown(self.host)
        with mock.patch.dict(sys.modules, {"fy_decky_package": None}):
            self.assertTrue((await runtime.resume(self.host))["enabled"])

    async def test_framey_can_start_and_stop_without_the_manager_module(self):
        with mock.patch.dict(sys.modules, {"fy_decky_manager": None}):
            state = runtime.status(self.host)
            self.assertFalse(state["enabled"])
            self.assertIn("Repair Framey", state["error"]["message"])
            self.assertTrue(runtime.allowed(self.host, {"id": "native"}))
            for method, arg in (
                ("decky_runtime_status", {}),
                ("decky_runtime_enable", {"enabled": True}),
                ("decky_runtime_remove", {}),
                ("decky_runtime_frontend", {}),
                ("decky_code_issue", {"pid": "owned"}),
            ):
                reply = await runtime.METHODS[method](self.host, arg)
                self.assertTrue(reply["error"], method)
            self.assertTrue((await runtime.update(self.host, {"action": "check"}))["error"])
            await runtime.shutdown(self.host)


class Interrupted(unittest.IsolatedAsyncioTestCase):
    """Off, remove and stopping Framey never wait for the network."""

    setUp, asyncTearDown = RuntimeUpdate.setUp, RuntimeUpdate.asyncTearDown
    publish, ask, folders = RuntimeUpdate.publish, RuntimeUpdate.ask, RuntimeUpdate.folders

    def stall(self):
        """The next request hangs like a dead connection until the test is over."""
        started, release = threading.Event(), threading.Event()

        def block(url):
            started.set()
            release.wait(10)

        self.host.before_fetch = block
        self.addCleanup(release.set)
        return started

    async def at_once(self, operation):
        return await asyncio.wait_for(operation, 1)

    async def test_off_does_not_wait_for_a_check(self):
        await runtime.set_enabled(self.host, True)
        started = self.stall()
        check = asyncio.create_task(self.ask("check"))
        self.assertTrue(await asyncio.to_thread(started.wait, 1))
        state = await self.at_once(runtime.set_enabled(self.host, False))
        self.assertEqual((state["enabled"], state["phase"]), (False, "disabled"))
        self.assertEqual((await self.at_once(check))["error"]["code"], "stale_generation")

    async def test_off_and_remove_do_not_wait_for_the_first_download(self):
        for stop in (
            lambda: runtime.set_enabled(self.host, False),
            lambda: runtime.remove(self.host),
        ):
            started = self.stall()
            enable = asyncio.create_task(runtime.set_enabled(self.host, True))
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            state = await self.at_once(stop())
            self.assertEqual((state["enabled"], state["phase"]), (False, "absent"))
            await self.at_once(enable)
            self.assertFalse(runtime.status(self.host)["requested_enabled"])
            self.assertNotIn("entry-start", self.host.calls)

    async def test_stopping_framey_does_not_wait_for_a_download(self):
        await runtime.set_enabled(self.host, True)
        self.publish("0.2.0")
        started = self.stall()
        update = asyncio.create_task(self.ask("install"))
        self.assertTrue(await asyncio.to_thread(started.wait, 1))
        await self.at_once(runtime.shutdown(self.host))
        await self.at_once(update)
        self.assertEqual(self.host.calls[-2:], ["core-stop", "entry-stop"])
        saved = json.loads(runtime._get(self.host).path.read_text())
        self.assertTrue(saved["enabled"])  # Framey stopping is not switching Decky off.
        self.assertEqual(saved["installed"]["version"], "0.1.0")

    async def test_stopping_framey_does_not_wait_for_the_first_download(self):
        started = self.stall()
        enable = asyncio.create_task(runtime.set_enabled(self.host, True))
        self.assertTrue(await asyncio.to_thread(started.wait, 1))
        await self.at_once(runtime.shutdown(self.host))
        await self.at_once(enable)
        self.assertNotIn("entry-start", self.host.calls)

    async def test_an_abandoned_download_does_not_keep_framey_running(self):
        started = self.stall()
        enable = asyncio.create_task(runtime.set_enabled(self.host, True))
        self.assertTrue(await asyncio.to_thread(started.wait, 1))
        await self.at_once(runtime.set_enabled(self.host, False))
        await self.at_once(enable)
        mine = [t for t in threading.enumerate() if t.name == "decky-download"]
        self.assertEqual([t.daemon for t in mine], [True])

    async def test_off_while_the_new_version_fails_to_start_keeps_the_working_one(self):
        await runtime.set_enabled(self.host, True)
        self.host.starting, self.host.gate = asyncio.Event(), asyncio.Event()
        self.publish(
            "0.2.0",
            entry=ENTRY.replace(
                'host.calls.append("entry-start")',
                'host.starting.set(); await host.gate.wait(); raise ValueError("synthetic")',
            ),
        )
        update = asyncio.create_task(self.ask("install"))
        await self.at_once(self.host.starting.wait())
        off = asyncio.create_task(runtime.set_enabled(self.host, False))
        await asyncio.sleep(0)
        self.host.gate.set()
        await self.at_once(asyncio.gather(update, off))
        saved = json.loads(runtime._get(self.host).path.read_text())
        self.assertEqual((saved["installed"]["version"], saved["enabled"]), ("0.1.0", False))
        self.assertEqual(len(self.folders()), 1)
        self.assertEqual((await runtime.set_enabled(self.host, True))["version"], "0.1.0")

    async def test_files_left_by_a_power_cut_are_cleared(self):
        await runtime.set_enabled(self.host, True)
        left = runtime._get(self.host).base / ".stage-left"
        (left / "compat").mkdir(parents=True)
        (left / "compat" / "x.py").write_text("X = 1\n")
        (left / "compat").chmod(0o500)
        self.publish("0.2.0")
        await self.ask("install")
        self.assertFalse(left.exists())


class NotPublished(unittest.IsolatedAsyncioTestCase):
    setUp, asyncTearDown = RuntimeUpdate.setUp, RuntimeUpdate.asyncTearDown
    ask = RuntimeUpdate.ask

    def answer(self, status, only=None):
        def refuse(url):
            if only is None or url == only:
                raise urllib.error.HTTPError(url, status, "synthetic", {}, None)

        self.host.before_fetch = refuse

    async def test_a_missing_release_says_so_and_leaves_nothing_half_on(self):
        archive = self.host.release["archive"]["url"]
        for missing in (runtime.METADATA_URL, archive):
            self.answer(404, only=missing)
            state = await runtime.set_enabled(self.host, True)
            self.assertEqual(state["error"]["code"], "not_published")
            self.assertEqual(
                state["error"]["message"], "Decky support is not available for download yet."
            )
            self.assertEqual(
                (state["installed"], state["enabled"], state["requested_enabled"]),
                (False, False, False),
            )
        saved = json.loads(runtime._get(self.host).path.read_text())
        self.assertEqual((saved["enabled"], saved["installed"]), (False, None))
        self.assertFalse(runtime._get(self.host).base.exists())
        self.assertEqual(self.host.calls, [])
        await runtime.shutdown(self.host)
        self.assertFalse((await runtime.resume(self.host))["enabled"])
        self.host.before_fetch = None
        self.assertTrue((await runtime.set_enabled(self.host, True))["enabled"])

    async def test_a_check_with_no_release_leaves_decky_running(self):
        await runtime.set_enabled(self.host, True)
        self.answer(404)
        state = await self.ask("check")
        self.assertEqual((state["enabled"], state["error"]["code"]), (True, "not_published"))

    async def test_other_download_problems_are_told_in_words(self):
        for problem, words in (
            (urllib.error.HTTPError("u", 503, "synthetic", {}, None), "GitHub answered 503"),
            (urllib.error.URLError("no route"), "no route"),
            (TimeoutError("download too slow"), "download too slow"),
        ):
            self.host.before_fetch = mock.Mock(side_effect=problem)
            error = (await runtime.set_enabled(self.host, True))["error"]
            self.assertEqual(error["code"], "download_failed")
            self.assertRegex(error["message"], "^Decky support could not be downloaded: .*" + words)


class Versions(unittest.IsolatedAsyncioTestCase):
    setUp, asyncTearDown = RuntimeUpdate.setUp, RuntimeUpdate.asyncTearDown
    publish, ask = RuntimeUpdate.publish, RuntimeUpdate.ask

    async def test_a_newer_framey_number_replaces_the_old_runtime(self):
        await runtime.set_enabled(self.host, True)
        await runtime.shutdown(self.host)
        updated = Host(Path(tempfile.mkdtemp(dir=self.temp.name)))
        updated.HOME, updated.CONF, updated.API_GENERATION = self.host.HOME, self.host.CONF, 2
        self.host = updated
        self.publish("0.2.0", api=2)
        stopped = await runtime.resume(updated)
        self.assertEqual(stopped["error"]["code"], "core_abi")
        self.assertIn(" ", stopped["error"]["message"])
        state = await runtime.set_enabled(updated, True)
        self.assertTrue(state["enabled"], state)
        self.assertEqual(state["version"], "0.2.0")
        runtime.validate_worker_descriptor(
            runtime.worker_descriptor(updated), home=updated.HOME, platform=updated.PLATFORM
        )
        await runtime.shutdown(updated)
        self.assertTrue((await runtime.resume(updated))["enabled"])

    async def test_a_version_framey_cannot_compare_is_told_in_words(self):
        await runtime.set_enabled(self.host, True)
        self.publish("0.2.0-weird..x")
        for action in ("check", "install"):
            state = await self.ask(action)
            self.assertEqual(state["error"]["code"], "release_version")
            self.assertIn("version", state["error"]["message"])
            self.assertTrue(state["enabled"])

    async def test_no_problem_is_ever_shown_as_a_bare_code(self):
        for code in ("missing_file", "runtime_abi", "core_abi", "member_digest", "some_new_code"):
            message = str(runtime.RuntimeError(code))
            self.assertRegex(message, r"^[A-Z].* .*\.$")
            self.assertNotIn("off and on", message)
        self.assertIn("some_new_code", str(runtime.RuntimeError("some_new_code")))


class Recovery(unittest.IsolatedAsyncioTestCase):
    setUp, asyncTearDown = RuntimeUpdate.setUp, RuntimeUpdate.asyncTearDown
    publish = RuntimeUpdate.publish

    async def test_a_failed_start_with_framey_does_not_forget_the_switch(self):
        await runtime.set_enabled(self.host, True)
        await runtime.shutdown(self.host)
        with mock.patch.object(fy_decky_manager.Manager, "load", side_effect=OSError("synthetic")):
            state = await runtime.resume(self.host)
        self.assertFalse(state["enabled"])
        self.assertTrue(state["requested_enabled"])
        self.assertEqual(state["phase"], "error")
        self.assertTrue((await runtime.resume(self.host))["enabled"])

    async def test_switching_on_replaces_damaged_files(self):
        await runtime.set_enabled(self.host, True)
        damaged = runtime.acquire(self.host).root / "helper.py"
        await runtime.set_enabled(self.host, False)
        damaged.chmod(0o600)
        damaged.write_text('SOURCE="DAMAGED"')
        state = await runtime.set_enabled(self.host, True)
        self.assertTrue(state["enabled"], state)
        self.assertEqual(runtime.frontend(self.host)["source"], "export const ABI=1;")

    async def test_switching_on_reads_every_file_again_even_if_none_seems_changed(self):
        # A program that mapped a file into its memory can change it before Linux notes a new time.
        blind = mock.patch.object(rules, "_stamp", lambda meta: (meta.st_ino, meta.st_size, 0))
        with blind:
            await runtime.set_enabled(self.host, True)
            changed = runtime.acquire(self.host).root / "helper.py"
            await runtime.set_enabled(self.host, False)
            changed.chmod(0o600)
            changed.write_bytes(changed.read_bytes().swapcase())
            state = await runtime.set_enabled(self.host, True)
        self.assertTrue(state["enabled"], state)
        self.assertEqual(runtime.frontend(self.host)["source"], "export const ABI=1;")

    async def test_switching_on_fetches_a_runtime_made_for_this_framey(self):
        await runtime.set_enabled(self.host, True)
        await runtime.shutdown(self.host)
        real = runtime.verify_revision
        old = runtime._get(self.host).data["installed"]["manifest_sha256"]

        def verify(root, digest, **options):
            if digest == old:
                raise runtime.RuntimeError("core_abi")
            return real(root, digest, **options)

        self.publish("0.2.0")
        with mock.patch.object(rules, "verify_revision", verify):
            stopped = await runtime.resume(self.host)
            self.assertEqual(stopped["error"]["code"], "core_abi")
            self.assertNotEqual(stopped["error"]["message"], "core_abi")
            state = await runtime.set_enabled(self.host, True)
            self.assertTrue(state["enabled"], state)
            self.assertEqual(state["version"], "0.2.0")

    async def test_problems_are_told_in_words(self):
        self.host.release["archive"]["sha256"] = "0" * 64
        state = await runtime.set_enabled(self.host, True)
        self.assertEqual(state["error"]["code"], "archive_digest")
        self.assertIn(" ", state["error"]["message"])


if __name__ == "__main__":
    unittest.main()
