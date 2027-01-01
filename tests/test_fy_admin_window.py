"""The switch "Administrator rights" as the person left it, with a made-up part: on, off, waiting for the App, and wrong."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import fy_admin
import fy_admin_window as window
import fy_admin_wish as wish
from fy_catalog import CatalogError

PID = "clock"
COMMIT = "a" * 40
SERVICE = {"service": "root/night-clock.service", "does": {"en": "This one sets the clock."}}


class Host:
    ROOT, VERSION = ROOT, "1.1"

    def __init__(self, home):
        self.HOME, self.PLUGINS, self.CONF = home, home / "plugins", home / "conf/settings.json"
        self.SYSTEM = home / "steamos"
        self.CONF.parent.mkdir()
        self.off, self.reload, self.spawned = [], mock.AsyncMock(), []

    def plugin(self, pid, administrator=None, **meta):
        folder = self.PLUGINS / pid
        folder.mkdir(parents=True)
        (folder / "plugin.json").write_text(json.dumps({"id": pid, "version": "1.0.0", **meta}))
        if administrator:
            source = {
                "repository": "https://github.com/example/clock",
                "commit": COMMIT,
                "path": "",
            }
            receipt = {"v": 1, "id": pid, "source": source, "administrator": administrator}
            (folder / ".catalog.json").write_text(json.dumps(receipt))

    def decky(self, pid, which, right="backend", **source):
        """A Decky plugin from one of Decky's lists, which asks for rights."""
        self.plugin(pid, decky_compat={"administrator": right, "sha256": "b" * 64})
        receipt = {"v": 1, "id": pid, "format": "decky", "hash": "b" * 64}
        receipt["source"] = {"id": which, **source}
        (self.PLUGINS / pid / ".catalog.json").write_text(json.dumps(receipt))

    def settings(self):
        return {"disabled": self.off}

    def ok_id(self, pid):
        return isinstance(pid, str) and pid.isalnum()

    def manifest(self, folder):
        file = folder / "plugin.json"
        return json.loads(file.read_text()) if file.exists() else None

    def spawn(self, job):
        self.spawned.append(job)

    def log(self, *_):
        pass


class Window(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.host, self.asked, self.fails = Host(self.home), [], {}
        self.host.plugin(PID, SERVICE)
        self.door = self.home / "door"
        self.door.touch()
        for name, value in (
            ("ask", self.ask),
            ("DOOR", str(self.door)),
            ("KEPT", str(self.home / "part") + "/"),
        ):
            self.enterContext(mock.patch.object(fy_admin, name, value))

    async def ask(self, do, far=None, id=None):  # noqa: A002
        """The part: it keeps a note for each plugin that has a right, and puts its service in place."""
        self.asked.append(do)
        if not self.door.exists():
            raise fy_admin._failed("missing")
        if do in self.fails:
            raise fy_admin._failed(self.fails[do])
        now = self.home / "part" / str(id) / "now.json"
        unit = self.host.SYSTEM / window.SERVICES / "night-clock.service"
        if do == "use":
            now.parent.mkdir(parents=True, exist_ok=True)
            now.write_text('{"right": "service"}')
            unit.parent.mkdir(parents=True, exist_ok=True)
            unit.touch()
        if do in ("remove", "undo"):
            now.unlink(missing_ok=True)
            unit.unlink(missing_ok=True)
        next_one = {PID: {"next": {"package": COMMIT}}}
        return {"ok": True, "version": 1, "framey": "1.1", "plugins": next_one}

    def card(self):
        return window.card(self.host, PID)

    def state(self):
        card = self.card()
        return card["on"], card["has"], card["waits"], card["wrong"]

    async def test_a_decky_plugin_from_another_list_has_no_switch_but_the_reason(self):
        """The part takes Decky plugins from their ordinary list alone, so the switch would lead nowhere."""
        self.host.decky("ordinary", "decky_stable")
        self.host.decky("unfinished", "decky_testing")
        self.host.decky("theirs", "decky_custom", url="https://example.com/plugins")
        self.host.decky("modest", "decky_testing", right="")
        self.assertNotIn("refused", window.card(self.host, "ordinary"))
        self.assertEqual(window.card(self.host, "ordinary")["on"], False)
        self.assertIsNone(window.card(self.host, "modest"))
        for there in (True, False):
            if not there:
                self.door.unlink()
            for pid in ("unfinished", "theirs"):
                with self.subTest(pid=pid, there=there):
                    self.assertEqual(window.card(self.host, pid)["refused"], fy_admin.ONLY_ORDINARY)
                    said = await window.turn_on(self.host, pid)
                    self.assertEqual(said["error"], fy_admin.ONLY_ORDINARY)
                    self.assertFalse(wish.on(self.host, pid))
                    wish.turn(self.host, pid, True)  # As the version before left it.
                    self.assertEqual(window.pending(self.host), [])
                    wish.turn(self.host, pid, False)
        self.assertEqual(self.asked, [], "the part was not even asked")
        self.assertFalse((self.host.CONF.parent / "administrator-wanted").exists())

    async def test_one_that_has_them_already_keeps_its_switch(self):
        self.host.decky("unfinished", "decky_testing")
        now = self.home / "part/unfinished/now.json"
        now.parent.mkdir(parents=True)
        now.write_text('{"right": "backend"}')
        wish.turn(self.host, "unfinished", True)
        card = window.card(self.host, "unfinished")
        self.assertEqual((card["on"], card["has"], "refused" in card), (True, True, False))

    async def test_it_is_off_at_first_and_one_press_is_the_whole_yes(self):
        card = self.card()
        self.assertEqual((card["right"], card["does"]), ("service", SERVICE["does"]))
        self.assertEqual(self.state(), (False, False, "", ""))
        await window.go_on(self.host)
        self.assertEqual(self.asked, [], "nothing goes on by itself")
        self.assertEqual(await window.turn_on(self.host, PID), {"ok": PID})
        self.assertEqual(self.state(), (True, True, "", ""))
        self.assertEqual(self.asked, ["version", "fetch", "list", "use", "keep"])
        self.asked.clear()
        self.assertEqual(await window.turn_off(self.host, PID), {"ok": PID})
        self.assertEqual((self.state(), self.asked), ((False, False, "", ""), ["remove"]))

    async def test_with_framey_setup_on_the_headset_nobody_is_sent_to_a_computer(self):
        self.door.unlink()
        entry = self.home / ".local/share/applications/framey-setup.desktop"
        with mock.patch.object(fy_admin, "SETUP", str(entry)):
            await window.turn_on(self.host, PID)
            self.assertEqual(self.state()[2], "app")
            self.assertIn("On your computer", fy_admin._failed("missing").message)
            entry.parent.mkdir(parents=True)
            entry.touch()
            self.assertEqual(await window.turn_on(self.host, PID), {"ok": PID, "waits": "setup"})
            self.assertEqual(self.state(), (True, False, "setup", ""))
            for code in ("missing", "silent"):
                said = fy_admin._failed(code)
                self.assertEqual(said.code, "administrator_" + code)
                self.assertRegex(said.message, r"\+ on Steam's bar, then Framey setup")
                self.assertNotRegex(said.message, "computer|Framey App|Install / Update")
        self.assertTrue((self.host.CONF.parent / "administrator-wanted").exists())

    async def test_without_the_part_it_waits_for_the_app_as_long_as_that_takes(self):
        self.door.unlink()
        self.assertEqual(await window.turn_on(self.host, PID), {"ok": PID, "waits": "app"})
        self.assertEqual(self.state(), (True, False, "app", ""))
        note = self.host.CONF.parent / "administrator-wanted"
        self.assertTrue(note.exists(), "the App reads this")
        self.asked.clear()
        await window.go_on(self.host)
        self.assertEqual(self.asked, [])
        self.door.touch()
        await window.go_on(self.host)
        self.assertEqual((self.state(), note.exists()), ((True, True, "", ""), False))

    async def test_turning_it_off_while_it_waits_ends_the_waiting(self):
        self.door.unlink()
        await window.turn_on(self.host, PID)
        await window.turn_off(self.host, PID)
        self.assertEqual(self.state(), (False, False, "", ""))
        self.assertFalse((self.host.CONF.parent / "administrator-wanted").exists())

    async def test_a_failure_stays_on_the_card_and_only_a_passing_one_is_tried_again(self):
        for step, code, words, stays in (
            ("fetch", "offline", "Check the Wi-Fi", True),
            ("use", "not_started", "did not start", False),
            ("fetch", "fingerprint", "not the one the Store names", False),
        ):
            with self.subTest(code):
                self.fails = {step: code}
                said = await window.turn_on(self.host, PID)
                self.assertRegex(said["error"], words)
                on, has, waits, wrong = self.state()
                self.assertEqual((on, has, waits, wrong), (stays, False, "", said["error"]))
                self.fails = {}
                await window.go_on(self.host)
                self.assertEqual(self.card()["has"], stays)
                await window.turn_off(self.host, PID)
                self.assertEqual(self.state(), (False, False, "", ""))

    async def test_a_new_version_that_does_not_start_is_undone(self):
        self.fails = {"keep": "failed"}
        await window.turn_on(self.host, PID)
        self.assertEqual(self.asked[-1], "undo")

    async def test_turned_off_during_the_download_it_is_not_given(self):
        async def fetch(*_):
            wish.turn(self.host, PID, False)

        with mock.patch.object(fy_admin, "fetch", fetch):
            await window.turn_on(self.host, PID)
        self.assertNotIn("use", self.asked)
        self.assertEqual(self.state(), (False, False, "", ""))

    async def test_the_plugin_turned_off_and_on_takes_its_service_along(self):
        await window.turn_on(self.host, PID)
        self.asked.clear()
        self.assertEqual(await window.followed(self.host, PID, False), "")
        self.assertEqual(await window.followed(self.host, PID, True), "")
        self.assertEqual(self.asked, ["rest", "wake"])
        self.fails = {"rest": "silent"}
        self.assertIn("Restart the headset", await window.followed(self.host, PID, False))

    async def test_a_plugin_that_is_off_waits_until_it_is_on_again(self):
        wish.turn(self.host, PID, True)
        self.host.off = [PID]
        self.assertEqual(window.pending(self.host), [])
        self.host.off = []
        self.assertEqual(await window.followed(self.host, PID, True), "")
        self.assertEqual(len(self.host.spawned), 1)
        await self.host.spawned[0]
        self.assertEqual(self.state(), (True, True, "", ""))

    async def test_what_its_own_installer_set_up_is_said_until_framey_looks_after_it(self):
        system = self.host.SYSTEM / window.SERVICES
        system.mkdir(parents=True)
        (system / "night-clock.service").touch()
        self.assertTrue(self.card()["own"])
        self.assertEqual(window.own_service(self.host, PID), "night-clock")
        await window.turn_on(self.host, PID)
        self.assertFalse(self.card()["own"])

    async def test_battery_limit_from_its_own_installer_has_the_switch_too(self):
        """It has no receipt of the Store. Framey knows it by its number and its name."""
        self.host.plugin("battery", name="Battery Limit")
        self.assertIn("pauses charging", window.card(self.host, "battery")["does"]["en"])
        self.host.plugin("lamp", name="Lamp")
        self.assertIsNone(window.card(self.host, "lamp"))
        self.assertEqual(await window.state(self.host, "lamp"), {})
        self.assertEqual((await window.turn_on(self.host, "lamp"))["code"], "bad_arg")

    async def test_an_older_version_is_to_be_updated_first(self):
        with mock.patch.object(fy_admin, "package", lambda *_: "b" * 40):
            said = await window.turn_on(self.host, PID)
        self.assertRegex(said["error"], "Update it first")
        self.assertEqual((self.card()["on"], self.card()["update"]), (False, True))
        async with fy_admin.swap(self.host, PID, SERVICE):
            pass
        self.assertEqual((self.card()["wrong"], self.card()["update"]), ("", False), "it is newer")

    async def test_removed_and_installed_again_it_begins_without(self):
        await window.turn_on(self.host, PID)
        window.gone(self.host, PID)
        self.assertFalse(wish.on(self.host, PID))

    def test_a_file_that_cannot_be_read_is_no_wish(self):
        self.assertEqual(wish.known(self.host), {})
        (self.host.CONF.parent / wish.FILE).write_text("{")
        self.assertIsNone(wish.known(self.host))
        self.assertFalse(wish.on(self.host, PID))
        self.assertEqual(window.pending(self.host), [])


class Part(unittest.IsolatedAsyncioTestCase):
    """Whether the part is there and new enough."""

    async def test_an_older_part_renews_itself_and_goes_on_as_it_is_when_that_fails(self):
        host = Host(Path(self.enterContext(tempfile.TemporaryDirectory())))
        now = {"ok": True, "version": 1, "framey": "1.1"}
        answers = {"version": {**now, "framey": "1.0.2"}, "look": {"renewed": True}}
        asked = []

        async def ask(do, *_, **__):
            asked.append(do)
            if isinstance(answers[do], Exception):
                raise answers[do]
            return answers[do]

        with mock.patch.object(fy_admin, "ask", ask):
            await fy_admin.ready(host)
            self.assertEqual(asked, ["version", "look"])
            answers["look"] = CatalogError("administrator_offline", "no internet")
            await fy_admin.ready(host)
            answers["version"] = {"version": 0}  # Too old for this Framey, and it could not renew.
            with self.assertRaisesRegex(CatalogError, "needs your password once"):
                await fy_admin.ready(host)
            asked.clear()
            answers["version"] = now
            await fy_admin.ready(host)
            self.assertEqual(asked, ["version"], "nothing is fetched while it is new enough")


if __name__ == "__main__":
    unittest.main()
