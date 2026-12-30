"""Framey's side of plugins with administrator rights, with a made-up door in place of the real part.

The whole way with the real part is in modules/administrator/tests/test_sealed_headset.py.
"""

import asyncio
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/fixtures/j")]
import fy_admin
import fy_admin_settings
import fy_backends
from fy_catalog import CatalogError
from over_kept import Case
from test_fy_decky_import_flow import ImportCase

MARKED = {"id": "decky-31", "decky_compat": {"administrator": "network", "sha256": "a" * 64}}


class Door(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        door = str(Path(temporary.name) / "door")
        swapped = mock.patch.object(fy_admin, "DOOR", door)
        swapped.start()
        self.addCleanup(swapped.stop)
        self.asked, self.kept, self.answers = [], {}, {}
        self.host = SimpleNamespace(
            log=lambda *_: None, CONF=Path(temporary.name) / "settings.json"
        )
        server = await asyncio.start_unix_server(self.answer, door)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)

    async def answer(self, reader, writer):
        asked = json.loads(await reader.readline())
        self.asked.append(asked["do"])
        plugins = {"ok": True, "plugins": self.kept}
        for line in self.answers.get(
            asked["do"], [plugins if asked["do"] == "list" else {"ok": True}]
        ):
            writer.write(json.dumps(line).encode() + b"\n")
        writer.close()

    async def test_it_says_how_far_it_is_and_wants_the_package_that_was_shown(self):
        far = []
        self.answers["fetch"] = [{"done": 1, "total": 2}, {"done": 2, "total": 2}, {"ok": True}]
        self.kept = {"decky-31": {"next": {"package": "a" * 64}}}
        await fy_admin.fetch(self.host, "decky-31", "a" * 64, lambda *x: far.append(x))
        self.assertEqual(far, [(1, 2), (2, 2)])
        with self.assertRaisesRegex(
            CatalogError, "only to the newest version.*Nothing was changed"
        ):
            await fy_admin.fetch(self.host, "decky-31", "b" * 64)

    async def test_a_no_and_a_silence_say_what_to_do(self):
        for answer, words in (
            ([{"error": "full"}], "not enough free space"),
            ([{"error": "something new"}], "could not do it"),
            ([], "Restart the headset"),
            ([["odd"]], "could not do it|Restart the headset"),
        ):
            self.answers["use"] = answer
            with self.assertRaisesRegex(CatalogError, words):
                await fy_admin.ask("use", id="decky-31")

    def has(self, meta):
        """What Framey has of the plugin now, in a made-up home."""
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (home / "plugins" / "decky-31").mkdir(parents=True)
        note = home / "plugins" / "decky-31" / "plugin.json"
        note.write_text(json.dumps(meta) if meta else "{")
        self.host = SimpleNamespace(
            log=lambda *_: None, HOME=home, PLUGINS=home / "plugins", ROOT=home, VERSION="1.1"
        )
        self.host.CONF = home / "settings.json"
        self.host.reload = mock.AsyncMock()

    async def test_when_frameys_half_fails_the_other_goes_back(self):
        self.has(MARKED)
        with self.assertRaises(ZeroDivisionError):
            async with fy_admin.swap(self.host, "decky-31", "network"):
                raise ZeroDivisionError
        self.assertEqual(self.asked, ["use", "undo"])
        self.host.reload.assert_awaited_once_with("decky-31")
        self.asked.clear()
        async with fy_admin.swap(self.host, "decky-31", "network"):
            pass
        self.assertEqual(self.asked, ["use", "keep"])

    def helper(self):
        """A made-up helper with one setting, behind a door of its own."""
        top = Path(self.enterContext(tempfile.TemporaryDirectory()))
        theirs = {x: str(top / "its" / x) for x in fy_admin_settings.PLACES}
        Path(theirs["config"]).mkdir(parents=True)
        (Path(theirs["config"]) / "kept").write_text("with the right")
        listening = socket.socket(socket.AF_UNIX)
        self.addCleanup(listening.close)
        listening.bind(str(top / "decky-31"))
        listening.listen()

        def answer():
            line, _ = listening.accept()
            with line, line.makefile("rwb", buffering=0) as raw:
                fy_admin_settings.greet(fy_admin_settings.Line(raw), theirs)

        threading.Thread(target=answer, daemon=True).start()
        self.enterContext(mock.patch.object(fy_admin, "HELPERS", str(top) + "/"))

    async def test_a_version_without_the_right_takes_it_away_and_others_ask_nothing(self):
        self.has(MARKED)
        self.helper()
        async with fy_admin.swap(self.host, "decky-31", ""):
            pass
        ours = Path(fy_admin._folders(self.host, "decky-31")["config"])
        self.assertEqual((ours / "kept").read_text(), "with the right")
        self.assertEqual(self.asked, ["remove", "forget"])
        self.asked.clear()
        self.has({"id": "decky-31"})
        async with fy_admin.swap(self.host, "decky-31", ""):
            pass
        self.assertEqual(self.asked, [])

    async def test_settings_that_did_not_come_over_are_never_deleted(self):
        self.enterContext(mock.patch.object(fy_admin, "HELPERS", "/no such folder/"))
        self.has(MARKED)
        self.kept = {"decky-31": {"now": {"package": "a" * 64}}}
        with self.assertRaisesRegex(CatalogError, "Restart the headset"):
            async with fy_admin.swap(self.host, "decky-31", ""):
                self.fail("the update went on without its settings")
        self.assertNotIn("forget", self.asked)
        self.asked.clear()
        self.kept = {}  # Its right was taken away before.
        async with fy_admin.swap(self.host, "decky-31", ""):
            pass
        self.assertNotIn("forget", self.asked)
        with mock.patch.object(fy_admin, "DOOR", "/no such door"):
            async with fy_admin.swap(self.host, "decky-31", ""):
                pass  # The part is gone. The plugin needs it no more.

    async def test_the_tidying_at_the_start_waits_for_an_install_and_not_the_other_way_round(self):
        self.has(None)
        self.kept = {"decky-99": {"now": {"package": "a" * 64}}}
        self.host.LOCK = asyncio.Lock()
        async with self.host.LOCK:
            tidying = asyncio.create_task(fy_admin.settle_at_start(self.host))
            await asyncio.sleep(0.2)
            self.assertNotIn("remove", self.asked)
        await tidying
        self.assertEqual(self.asked[-1], "remove")

    async def test_a_plugin_that_waits_in_an_older_copy_of_framey_keeps_its_right(self):
        self.has(None)
        self.host.ROOT = self.host.HOME / "framey"
        (self.host.HOME / "framey.bak/plugins/decky-99").mkdir(parents=True)
        self.kept = {"decky-99": {"now": {"package": "a" * 64}}}
        await fy_admin.settle(self.host)
        self.assertEqual(self.asked, ["list"])

    async def test_the_start_finishes_what_was_left_half_done(self):
        ours, other = {"package": "a" * 64}, {"package": "b" * 64}
        for meta, theirs, step in (
            (MARKED, {"now": ours}, []),
            (MARKED, {"now": ours, "undo": other}, ["keep"]),
            (MARKED, {"now": other, "undo": ours, "before": ours}, ["undo"]),
            (MARKED, {"now": other, "before": ours}, ["restore"]),
            ({"id": "decky-31"}, {"now": ours}, ["remove"]),
            # A power cut while it gained the right: what the helper has of its settings goes too.
            ({"id": "decky-31"}, {"now": ours, "undo": {"package": None}}, ["undo"]),
            (None, {"now": ours}, []),  # Its folder is there and cannot be read now.
        ):
            self.has(meta)
            self.asked.clear()
            self.kept = {"decky-31": theirs}
            await fy_admin.settle(self.host)
            self.assertEqual(self.asked, ["list", *step], theirs)
        self.has(None)
        self.asked.clear()
        self.kept = {"decky-99": {"now": ours}}
        await fy_admin.settle(self.host, "decky-31")
        self.assertEqual(self.asked, ["list"], "going back touches no other plugin")
        await fy_admin.settle(self.host)
        self.assertEqual(
            self.asked, ["list", "list", "remove"], "its card is gone, so its right goes"
        )

    async def test_settings_that_could_not_be_deleted_go_later_and_before_it_is_installed_again(
        self,
    ):
        self.has(None)
        self.addCleanup(fy_admin._coming.clear)  # Nothing takes the place of what is fetched here.
        for later in ("start", "install"):
            self.answers["forget"] = [{"error": "failed"}]
            with self.assertRaises(CatalogError):
                await fy_admin.removed(self.host, "decky-99", wipe=True)
            self.answers.clear()
            self.asked.clear()
            if later == "start":
                await fy_admin.settle(self.host)
            else:
                self.kept = {"decky-99": {"next": {"package": "a" * 64}}}
                await fy_admin.fetch(self.host, "decky-99", "a" * 64)
            self.assertEqual(self.asked[:3], ["list", "remove", "forget"], later)
            self.asked.clear()
            self.kept = {}
            await fy_admin.settle(self.host)
            self.assertEqual(self.asked, ["list"], "once is enough")

    async def noted(self, now=MARKED):
        """The part was busy at "Take back rights", so the plugin runs on with its right and its settings there."""
        self.has(now)
        self.addCleanup(fy_admin._coming.clear)
        self.answers["remove"] = [{"error": "busy"}]
        with self.assertRaises(CatalogError):
            await fy_admin.removed(self.host, "decky-31", wipe=True)
        self.answers.clear()
        self.asked.clear()

    async def test_settings_that_the_plugin_goes_on_using_are_never_deleted_later(self):
        ours, other = {"package": "a" * 64}, {"package": "b" * 64}
        for theirs in (
            {"now": ours},
            {"now": other, "undo": ours},  # An update is taken back at this start.
            {"now": other, "before": ours},
        ):
            for later in ("start", "way back", "update"):
                await self.noted()
                self.kept = {"decky-31": theirs}
                if later == "update":
                    self.kept = {"decky-31": {**theirs, "next": other}}
                    await fy_admin.fetch(self.host, "decky-31", "b" * 64)
                    fy_admin._coming.clear()
                else:
                    await fy_admin.settle(self.host, None if later == "start" else "decky-31")
                self.kept = {}
                await fy_admin.settle(self.host)
                self.assertNotIn("forget", self.asked, (later, theirs))
                self.assertNotIn("remove", self.asked, (later, theirs))

    async def test_an_update_that_dropped_the_right_and_a_way_back_keep_the_settings(self):
        await self.noted({"id": "decky-31"})
        folder = self.host.PLUGINS / "decky-31"
        (folder / "plugin.json").write_text(json.dumps(MARKED))  # "Restore previous version".
        self.kept = {"decky-31": {"now": {"package": "a" * 64}}}
        await fy_admin.settle(self.host)
        self.assertEqual(self.asked, ["list"])

    async def test_settings_that_the_person_keeps_at_remove_are_not_deleted_for_an_older_note(self):
        await self.noted()
        await fy_admin.removed(self.host, "decky-31", wipe=False)
        shutil.rmtree(self.host.PLUGINS / "decky-31")
        self.asked.clear()
        await fy_admin.settle(self.host)
        self.assertEqual(self.asked, ["list"])

    async def test_nothing_is_deleted_while_the_plugin_cannot_be_read(self):
        await self.noted(None)
        self.kept = {"decky-31": {"now": {"package": "a" * 64}}}
        await fy_admin.settle(self.host)
        self.assertEqual(self.asked, ["list"])
        self.asked.clear()
        self.host.ROOT = self.host.HOME / "framey"  # And while it waits in an older copy of Framey.
        folder = self.host.PLUGINS / "decky-31"
        shutil.copytree(folder, self.host.HOME / "framey.bak/plugins/decky-31")
        shutil.rmtree(folder)
        await fy_admin.settle(self.host)
        self.assertEqual(self.asked, ["list"])

    async def test_settings_go_only_when_the_person_asked_for_it(self):
        self.has(None)
        await fy_admin.removed(self.host, "decky-31", wipe=False)
        await fy_admin.removed(self.host, "decky-31", wipe=True)
        self.assertEqual(self.asked, ["remove", "remove", "forget"])


class Start(Case):
    async def test_the_start_does_not_wait_for_a_part_that_hangs(self):
        began, never = asyncio.Event(), asyncio.Event()

        async def hangs(do, *_, **__):
            began.set()
            await never.wait()

        door = self.root / "door"
        door.touch()
        with (
            mock.patch.object(fy_admin, "DOOR", str(door)),
            mock.patch.object(fy_admin, "ask", hangs),
        ):
            await asyncio.wait_for(self.fy.host.start_parts(), 20)
            await asyncio.wait_for(began.wait(), 5)
            self.assertFalse(self.fy.host.LOCK and self.fy.host.LOCK.locked())


class Missing(ImportCase):
    """Framey goes on without that part, and says what to do."""

    async def bring(self, use):
        self.host.use = use
        rights = {self.hashes["1.0.0"]: "network"}
        with mock.patch("decky_runtime.compat.decky_flags.rights", lambda: rights):
            said = [
                await self.invoke({**await self.selection(), **more})
                for more in ({}, {"administrator": "network"})
            ]
        self.assertEqual(
            (self.downloads, self.destination().exists()), ([], False), "nothing happens"
        )
        return [(x["code"], x["error"]) for x in said]

    async def test_without_its_yes_or_without_the_part_nothing_is_fetched(self):
        with mock.patch.object(fy_admin, "DOOR", str(self.root / "no door")):
            first, second = await self.bring(lambda name: fy_admin if name == "fy_admin" else None)
        self.assertEqual(first[0], "administrator_first")
        self.assertEqual(second[0], "administrator_missing")
        self.assertRegex(second[1], "Open the newest Framey App")
        self.assertEqual((await self.bring(lambda name: None))[1][0], "administrator_missing")

    def test_a_plugin_that_needs_the_right_never_starts_without_it(self):
        host = SimpleNamespace(
            ROOT=ROOT,
            HOME=self.root,
            PLUGINS=self.root,
            ok_id=lambda _: True,
            decky_managed=lambda _: True,
            manifest=lambda _: MARKED,
        )
        host.use = lambda name: fy_admin
        with self.assertRaisesRegex(OSError, "needs administrator rights and does not have them"):
            fy_backends.backend_before(host, "decky-31")
        (self.root / "decky-31").touch()
        self.enterContext(mock.patch.object(fy_admin, "HELPERS", str(self.root) + "/"))
        self.assertEqual(
            fy_backends.backend_before(host, "decky-31")[-4:-2],
            (str(ROOT / "fy_admin_line.py"), "decky-31"),
        )
        host.use = lambda name: None
        with self.assertRaisesRegex(OSError, "Open the Framey App"):
            fy_backends.backend_before(host, "decky-31")

    def test_saying_goodbye_to_a_part_that_is_not_there_is_no_mistake(self):
        words = [sys.executable, "-I", "-B", str(ROOT / "fy_admin.py"), "leave"]
        done = subprocess.run(words, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_the_line_ends_with_words_when_no_helper_answers(self):
        words = [
            sys.executable,
            "-I",
            "-S",
            "-B",
            str(ROOT / "fy_admin_line.py"),
            "decky-made-up",
            "/none",
            "/none",
        ]
        done = subprocess.run(words, input="", capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("does not answer", done.stderr)


if __name__ == "__main__":
    unittest.main()
