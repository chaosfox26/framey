"""Waiting for the Framey App, taking rights back and giving them again, with a made-up part and Store."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import fy_admin
import fy_admin_window as window
import fy_catalog
from fy_catalog import CatalogError

MISSING = {"error": "no part", "code": "administrator_missing"}
NOW = {"ok": True, "version": 1, "framey": "1.1", "plugins": {}}
ASKED = {"id": "net-sample", "name": "Net sample", "administrator": "network", "confirm": True}
META = {"id": "net-sample", "version": "1.0.0", "backend": {"administrator": "network"}}


class Host:
    def __init__(self, home):
        self.HOME, self.PLUGINS, self.CONF = home, home / "plugins", home / "conf/settings.json"
        (self.PLUGINS / "net-sample").mkdir(parents=True)
        (self.PLUGINS / "net-sample/plugin.json").write_text(json.dumps(META))
        self.CONF.parent.mkdir()
        self.VERSION = "1.1"
        self.asked, self.reply, self.reload = [], {"ok": "net-sample"}, mock.AsyncMock()

    def use(self, name):
        if name == "fy_catalog":
            return mock.Mock(METHODS={"catalog_install": self.install})
        return __import__(name)

    async def install(self, _, arg):
        self.asked.append(arg)
        return self.reply

    def ok_id(self, pid):
        return pid == "net-sample"

    def manifest(self, folder):
        return json.loads((folder / "plugin.json").read_text())

    def log(self, *_):
        pass


class Window(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.host = Host(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.part = self.enterContext(
            mock.patch.object(fy_admin, "ask", mock.AsyncMock(return_value=NOW))
        )

    def wait(self):
        return window.wait_for_app(self.host, "catalog_install", ASKED, MISSING)

    async def test_a_yes_waits_for_the_app_and_goes_on_by_itself(self):
        reply = self.wait()
        self.assertTrue(reply["waits"])
        self.assertIn("goes on by itself", reply["error"])
        self.part.side_effect = CatalogError("administrator_missing", "still no part")
        await window.go_on(self.host)
        self.assertEqual(self.host.asked, [])
        self.assertEqual(window.waiting(self.host)["name"], "Net sample")
        self.part.side_effect = None
        self.host.reply = {"error": "no internet", "code": "download_failed"}
        await window.go_on(self.host)
        self.assertEqual(window.waiting(self.host)["wrong"], "", "the internet may come back")
        self.host.reply = {"ok": "net-sample"}
        await window.go_on(self.host)
        self.assertEqual(self.host.asked, [ASKED, ASKED])
        self.assertIsNone(window.waiting(self.host))

    async def test_the_window_hears_what_it_is_that_waits(self):
        self.assertEqual((self.wait(), window.waiting(self.host)["kind"])[1], "update")
        shutil.rmtree(self.host.PLUGINS / "net-sample")
        self.assertEqual(window.waiting(self.host)["kind"], "install")
        window.wait_for_app(self.host, "admin_give", ASKED, MISSING)
        self.assertEqual(window.waiting(self.host)["kind"], "give")

    async def test_it_ends_with_its_reason_after_a_day_or_when_the_person_cancels(self):
        self.wait()
        self.host.reply = {"error": "The list changed", "code": "stale_catalog"}
        await window.go_on(self.host)
        self.assertEqual(window.waiting(self.host)["wrong"], "The list changed")
        await window.go_on(self.host)
        self.assertEqual(len(self.host.asked), 1, "never again by itself")
        self.wait()
        with mock.patch.object(window.time, "time", lambda: 9e9):
            self.assertIn("a day", window.waiting(self.host)["wrong"])
            await window.go_on(self.host)
        self.assertEqual(len(self.host.asked), 1)
        self.assertEqual(await window.cancel(self.host, None), {"ok": True})
        self.assertIsNone(window.waiting(self.host))

    async def test_the_app_finds_a_note_while_the_part_is_wanted_and_missing(self):
        note = self.host.CONF.parent / "administrator-wanted"
        for code in ("administrator_missing", "administrator_silent"):
            self.part.side_effect = CatalogError(code, "no part")
            with self.assertRaises(CatalogError):
                await fy_admin.ready(self.host)
            self.assertEqual(note.read_bytes(), b"")
            self.part.side_effect = None
            await fy_admin.ready(self.host)
            self.assertFalse(note.exists())
        note.touch()
        await window.cancel(self.host, None)
        self.assertFalse(note.exists())

    async def test_an_older_part_renews_itself_and_goes_on_as_it_is_when_that_fails(self):
        answers = {"version": {**NOW, "framey": "1.0.2"}, "look": {"renewed": True}}
        asked = []

        async def ask(do, *_, **__):
            asked.append(do)
            if isinstance(answers[do], Exception):
                raise answers[do]
            return answers[do]

        with mock.patch.object(fy_admin, "ask", ask):
            await fy_admin.ready(self.host)
            self.assertEqual(asked, ["version", "look"])
            answers["look"] = CatalogError("administrator_offline", "no internet")
            await fy_admin.ready(self.host)
            answers["version"] = {"version": 0}  # Too old for this Framey, and it could not renew.
            with self.assertRaisesRegex(CatalogError, "needs your password once"):
                await fy_admin.ready(self.host)
            asked.clear()
            answers["version"] = NOW
            await fy_admin.ready(self.host)
            self.assertEqual(asked, ["version"], "nothing is fetched while it is new enough")

    async def test_only_a_missing_app_makes_it_wait(self):
        other = {"error": "full", "code": "administrator_full"}
        self.assertEqual(window.wait_for_app(self.host, "catalog_install", ASKED, other), other)
        self.assertIsNone(window.waiting(self.host))
        with mock.patch.object(fy_catalog.Catalog, "install", mock.AsyncMock(return_value=MISSING)):
            reply = await fy_catalog.METHODS["catalog_install"](self.host, ASKED)
        self.assertTrue(reply["waits"])

    async def test_a_note_of_somebody_else_is_no_request(self):
        for odd in ("{", "[]", json.dumps({"method": "uninstall", "arg": {}, "until": 1})):
            (self.host.CONF.parent / window.FILE).write_text(odd)
            self.assertIsNone(window.waiting(self.host))

    async def test_rights_go_with_one_press_and_come_back_after_the_same_yes(self):
        self.assertEqual(
            await window.take_back(self.host, {"id": "net-sample"}), {"ok": "net-sample"}
        )
        self.assertEqual([x.args[0] for x in self.part.await_args_list][-1], "remove")
        self.host.reload.assert_awaited_with("net-sample")
        said = await window.give(self.host, {"id": "net-sample"})
        self.assertEqual(said["code"], "administrator_first")
        with mock.patch.object(fy_admin, "give", mock.AsyncMock()) as given:
            self.assertEqual(await window.give(self.host, ASKED), {"ok": "net-sample"})
        given.assert_awaited_once()

    async def test_the_right_goes_also_when_the_settings_do_not_come(self):
        broken = mock.AsyncMock(side_effect=CatalogError("administrator_settings", "too large"))
        with mock.patch.object(fy_admin, "_bring_settings", broken):
            await window.take_back(self.host, {"id": "net-sample"})
        self.assertEqual([x.args[0] for x in self.part.await_args_list], ["remove"])


if __name__ == "__main__":
    unittest.main()
