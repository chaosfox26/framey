"""Update notices: the one question, one message, the dot, and plugins that came from the Store."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_calls
import fy_net
import fy_state
import fy_update_auto
import fy_update_check
import fy_update_news
from updates_fixture import LOADER_NEW, SHA_A, SHA_B, SHA_C, SHA_D, Base, TimerLoop, rel_json

STORE = "https://github.com/example/framey-plugins"


class News(Base):
    def setUp(self):
        super().setUp()
        self.host.upd = lambda: self.up

    async def ask(self, arg=None):
        return await fy_update_news.METHODS["update_ask"](self.host, arg)

    async def news(self):
        return await fy_update_news.METHODS["update_news"](self.host, None)

    async def cycle(self, days=1):
        self.host.clock += days * (fy_update_auto.DAY + 1)
        await self.up.auto.cycle(fy_update_auto.FLOOR)

    def github(self, pid, have=SHA_A, latest=SHA_B):
        self.host.add(pid, "1.0.0", sha=have, source="https://github.com/o/" + pid)
        self.host.shas[("o", pid, "HEAD")] = latest

    def no_new_framey(self):
        self.host.api["chaosfox26/framey/releases/latest"] = rel_json("v1.0.2")
        self.host.shas[("chaosfox26", "framey", "v1.0.2")] = (
            self.host.ROOT / ".version"
        ).read_text()

    def new_framey(self):
        self.host.api["chaosfox26/framey/releases/latest"] = rel_json("v1.1.0")
        self.host.shas[("chaosfox26", "framey", "v1.1.0")] = LOADER_NEW

    def store(self, pid, have=SHA_A, offered=SHA_B, version="2.0.0"):
        """A plugin from the Store, and what the Store offers now. The real Store service reads both."""
        source = {"repository": STORE, "commit": have, "path": pid}
        self.host.add(pid, "1.0.0", sha="", source="")
        receipt = {"v": 1, "id": pid, "source": source}
        (self.host.PLUGINS / pid / ".catalog.json").write_text(json.dumps(receipt))
        entry = {
            "id": pid,
            "name": pid.title(),
            "version": version,
            "description": "Made up",
            "category": "utilities",
            "tags": [],
            "updated": "2026-06-01",
            "channel": "stable",
            "kind": "plugin",
            "api": 1,
            "platform": ["linux-aarch64"],
            "source": {**source, "commit": offered},
        }
        folder = self.host.ROOT / "catalog"
        folder.mkdir(exist_ok=True)
        (folder / "index.json").write_text(
            json.dumps({"schema": 1, "name": "Made up", "plugins": [entry]})
        )


class Question(News):
    async def test_it_is_asked_until_it_is_answered(self):
        self.assertEqual(await self.ask(), {"ask": True})
        self.assertEqual(
            await self.ask(), {"ask": True}, "an install loads the window again under the question"
        )
        self.assertEqual(await self.ask({"answered": True}), {"ask": False})
        self.assertEqual(await self.ask(), {"ask": False})
        self.assertIsNot(
            self.host.settings()["prefs"].get("autocheck"), True, "asking turns nothing on"
        )

    async def test_it_is_still_answered_after_a_check(self):
        await self.ask({"answered": True})
        self.host.prefs(autocheck=True)
        self.no_new_framey()
        await self.cycle()
        self.host.prefs(autocheck=False)
        self.assertEqual(await self.ask(), {"ask": False})

    async def test_somebody_who_already_chose_is_not_asked(self):
        for prefs in ({"autocheck": True}, {"autocheck": False, "notify_plugins": True}):
            self.host.state["prefs"] = prefs
            self.assertEqual(await self.ask(), {"ask": False})

    async def test_an_answer_that_cannot_be_kept_does_no_harm(self):
        def full(_):
            raise OSError(28, "No space left on device")

        self.host.save = full
        self.assertEqual(await self.ask({"answered": True}), {"ask": False})


class Kept(News):
    async def test_changing_the_list_keeps_what_the_look_has_written_down(self):
        """Hiding, sorting or removing a plugin writes the same file, and keeps only what it knows."""
        with tempfile.TemporaryDirectory() as folder:
            self.host.CONF = Path(folder) / "settings.json"
            row = {"latest": SHA_A, "state": "current", "base": SHA_A}
            fy_state.save(
                self.host.CONF,
                {**fy_state.defaults(), "updates": {"asked": True, "plugins": {"lamp": row}}},
            )
            await fy_state.METHODS["mod_hide"](self.host, {"id": "lamp", "hidden": True})
            kept = json.loads(self.host.CONF.read_text())["updates"]
        self.assertEqual((kept.get("asked"), kept["plugins"]["lamp"]), (True, row))

    def test_a_record_without_a_base_stays_as_framey_1_0_wrote_it(self):
        row = {"latest": SHA_A, "state": "current"}
        state = {**fy_state.defaults(), "updates": {"plugins": {"lamp": row}}}
        kept, repaired = fy_state.validate(state)
        self.assertEqual((kept["updates"]["plugins"]["lamp"], bool(repaired)), (row, False))


class Message(News):
    def setUp(self):
        super().setUp()
        self.host.prefs(autocheck=True, notify_loader=True, notify_plugins=True)

    async def test_everything_found_is_one_message(self):
        self.new_framey()
        self.github("one")
        self.github("two")
        await self.cycle()
        self.assertEqual(len(self.host.notices), 1)
        said = self.host.notices[0][2]
        self.assertIn("(3)", said["title"])
        for word in ("v1.1.0", "One", "Two"):
            self.assertIn(word, said["body"])
        self.assertEqual([x["id"] for x in said["actions"]], ["open:modules", "open:settings"])

    async def test_it_is_not_repeated_for_the_same_version(self):
        self.new_framey()
        self.github("one")
        for _ in range(3):
            await self.cycle()
        self.assertEqual(len(self.host.notices), 1)
        self.host.shas[("o", "one", "HEAD")] = SHA_D
        await self.cycle()
        self.assertEqual(len(self.host.notices), 2)
        self.assertNotIn("v1.1.0", self.host.notices[1][2]["body"])
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []), "it never installs")

    async def test_a_plugin_put_there_by_hand_is_news_at_once_when_its_number_says_so(self):
        self.no_new_framey()
        self.github("byhand", have="")
        offered = {"version": "1.1.0"}
        with mock.patch.object(fy_update_check, "manifest_of", lambda *_: offered):
            await self.cycle()
            self.assertEqual((len(self.host.notices), self.up.badge()["n"]), (1, 1))
            record = self.host.settings()["updates"]["plugins"]["byhand"]
            self.assertEqual(record, {"latest": SHA_B[:7], "state": "update"})
            for same_or_older in ("1.0.0", "0.9.0"):
                offered["version"] = same_or_older
                await self.cycle()
                self.assertEqual(self.up.badge()["n"], 0, same_or_older)

    async def test_a_plugin_put_there_by_hand_is_only_news_when_something_changes(self):
        """Without a number that can be read, nobody can tell which version it is. So its first check only
        remembers what is newest."""
        self.no_new_framey()
        self.github("byhand", have="")
        await self.cycle()
        self.assertEqual((self.host.notices, self.up.badge()["n"]), ([], 0))
        await self.cycle()
        self.assertEqual(self.host.notices, [])
        self.host.shas[("o", "byhand", "HEAD")] = SHA_C
        await self.cycle()
        self.assertEqual((len(self.host.notices), self.up.badge()["n"]), (1, 1))
        await self.cycle()
        self.assertEqual((len(self.host.notices), self.up.badge()["n"]), (1, 1))


class FromTheStore(News):
    def setUp(self):
        super().setUp()
        self.host.prefs(autocheck=True, notify_plugins=True)
        self.no_new_framey()
        # Never the real list on the web: the one that came with Framey counts then.
        no_web = mock.AsyncMock(side_effect=OSError("made-up: no network"))
        web = mock.patch.object(fy_net, "fetch_plugin", no_web)
        web.start()
        self.addCleanup(web.stop)

    async def test_a_new_version_in_the_store_is_news(self):
        self.store("lamp")
        await self.cycle()
        self.assertEqual(
            await self.news(),
            {"n": 1, "loader": False, "plugins": ["lamp"], "store": ["lamp"], "decky": {}},
        )
        self.assertIn("Lamp", self.host.notices[0][2]["body"])
        self.assertEqual(self.host.latest_calls.count(("o", "lamp", "HEAD")), 0)

    async def test_the_same_version_is_not(self):
        self.store("lamp", offered=SHA_A)
        await self.cycle()
        self.assertEqual((await self.news())["plugins"], [])
        self.assertEqual(self.host.notices, [])

    async def test_one_that_does_not_fit_this_headset_is_not(self):
        self.store("lamp")
        path = self.host.ROOT / "catalog/index.json"
        path.write_text(path.read_text().replace("linux-aarch64", "linux-x86_64"))
        await self.cycle()
        self.assertEqual((await self.news())["plugins"], [])

    async def test_the_dot_goes_once_it_is_installed(self):
        self.store("lamp")
        await self.cycle()
        receipt = self.host.PLUGINS / "lamp/.catalog.json"
        receipt.write_text(receipt.read_text().replace(SHA_A, SHA_B))
        self.assertEqual((await self.news())["n"], 0)

    async def test_a_broken_store_does_not_stop_the_other_checks(self):
        self.store("lamp")
        self.github("one")
        (self.host.ROOT / "catalog/index.json").write_text("not json")
        await self.cycle()
        self.assertEqual((await self.news())["plugins"], ["one"])


class Off(News):
    async def test_turning_it_off_ends_the_timer_and_takes_the_dot_away(self):
        self.host.timer_loop = TimerLoop()
        self.host.sync_watches = lambda: None
        self.host.prefs(autocheck=True)
        self.no_new_framey()
        self.github("one")
        self.up.arm_autocheck()
        await self.cycle()
        shown = []

        async def push(badge):
            shown.append(badge["n"])

        self.up.after = push
        self.assertEqual(self.up.badge()["n"], 1)
        self.host.prefs(autocheck=False)
        await fy_calls.settled(self.host, "prefs_set", {"autocheck": False})
        self.assertTrue(self.host.timer_loop.timers[0].cancelled)
        self.assertEqual((shown, (await self.news())["n"]), ([0], 0))

    async def test_changing_another_setting_leaves_the_dot(self):
        self.host.sync_watches = lambda: None
        self.host.state["updates"] = {"plugins": {"one": {"state": "update", "latest": "x"}}}
        self.github("one")
        await fy_calls.settled(self.host, "prefs_set", {"notify_plugins": False})
        self.assertEqual(self.up.badge()["n"], 1)


if __name__ == "__main__":
    unittest.main()
