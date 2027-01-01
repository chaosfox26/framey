"""Trying a card: it runs like a real plugin, beside the installed ones, and leaves nothing."""

import asyncio
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

ID = "framey-example"


class GuestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.fy = self.loader.fy
        self.addAsyncCleanup(self.loader.close)
        temp = self.loader.base / "temp"
        temp.mkdir()
        patch = mock.patch.object(tempfile, "tempdir", str(temp))
        patch.start()
        self.addCleanup(patch.stop)
        self.temp = temp

    async def window(self):
        page, task = await H.attach(self.loader, page=H.PluginPage())
        self.addAsyncCleanup(self.over, task)
        self.assertTrue(await H.settle(lambda: getattr(self.fy.LIVE["main"], "core", None)))
        return page

    async def over(self, task):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    def data(self):
        dirs = self.fy.dirs(ID)
        return [d for d in (dirs.config, dirs.data, dirs.runtime, dirs.logs) if d and d.exists()]


class TryTests(GuestCase):
    async def test_a_card_is_loaded_like_a_plugin_and_answers_its_page(self):
        page = await self.window()
        reply = await self.loader.core("try_start", "slider")
        self.assertEqual(reply, {"id": ID, "name": "A slider that remembers"})
        self.assertTrue(await H.settle(lambda: page.runs))
        source = next(x for x in page.exprs() if x.startswith("(function(Framey){"))
        self.assertIn((H.REPO / "starters/slider.js").read_text(), source)
        self.assertEqual(await self.fy.backend(ID, "read", None), {"level": 50})
        await self.fy.backend(ID, "save", 70)
        self.assertEqual(await self.fy.backend(ID, "read", None), {"level": 70})

    async def test_what_was_picked_for_it_is_forgotten(self):
        await self.window()
        await self.loader.core("try_start", "slider")
        picked = self.fy.host.use("fy_picked").of(self.fy.host)
        picked.add(ID, str(self.loader.home), None, False)
        self.assertTrue(picked.listed(ID))
        await self.loader.core("try_stop")
        self.assertFalse(picked.listed(ID))

    async def test_nothing_is_left_when_framey_itself_ends(self):
        await self.window()
        await self.loader.core("try_start", "slider")
        await self.fy.backend(ID, "save", 70)
        self.assertTrue(self.data())
        await self.fy.down()
        self.assertEqual(self.data(), [])
        self.assertEqual(list(self.temp.iterdir()), [])

    async def test_nothing_is_left_once_it_stops(self):
        await self.window()
        await self.loader.core("try_start", "slider")
        await self.fy.backend(ID, "save", 70)
        self.assertTrue(self.data())
        self.assertEqual(await self.loader.core("try_stop"), {"ok": True})
        self.assertEqual(self.data(), [])
        self.assertEqual(list(self.temp.iterdir()), [])
        self.assertFalse(self.fy.enabled(ID))
        self.assertNotIn(ID, self.fy.TOKS.values())
        self.assertNotIn(ID, self.fy.supervisor.status())

    async def test_closing_the_window_stops_it(self):
        await self.window()
        await self.loader.core("try_start", "button")
        await self.fy.panel(False)
        self.assertTrue(await H.settle(lambda: self.fy.GUEST is None))
        self.assertEqual(list(self.temp.iterdir()), [])

    async def test_nothing_is_left_when_the_page_goes_away_meanwhile(self):
        await self.window()
        await self.loader.core("try_start", "slider")
        gone = mock.AsyncMock(side_effect=ConnectionError("made-up"))
        with mock.patch.object(self.fy, "call_core", gone):
            await self.loader.core("try_stop")
        self.assertTrue(gone.called)
        self.assertEqual((self.fy.GUEST, self.data(), list(self.temp.iterdir())), (None, [], []))

    async def test_it_is_in_no_list(self):
        self.loader.plugin("lamp")
        await self.window()
        await self.loader.core("try_start", "button")
        self.assertEqual([x["id"] for x in await self.loader.core("list")], ["lamp"])
        self.assertEqual([p.name for p in self.loader.plugins.iterdir()], ["lamp"])

    async def test_a_second_card_replaces_the_first(self):
        await self.window()
        await self.loader.core("try_start", "slider")
        await self.fy.backend(ID, "save", 70)
        await self.loader.core("try_start", "slider")
        self.assertEqual(await self.fy.backend(ID, "read", None), {"level": 50})
        self.assertEqual(len(list(self.temp.iterdir())), 1)

    async def test_a_plugin_of_that_name_is_never_touched(self):
        folder = self.loader.plugin(ID, main="1")
        saved = self.fy.dirs(ID).config
        saved.mkdir(parents=True)
        (saved / "settings.json").write_text('{"mine": 1}')
        reply = await self.loader.core("try_start", "slider")
        self.assertEqual(reply["code"], "in_use")
        self.assertTrue((folder / "main.js").is_file())
        self.assertEqual((saved / "settings.json").read_text(), '{"mine": 1}')

    async def test_nothing_runs_while_plugins_are_off(self):
        self.loader.trust(safe=True)
        self.assertEqual((await self.loader.core("try_start", "button"))["code"], "paused")

    async def test_only_a_card_can_be_tried(self):
        for wrong in ("../fan", "no-such", "", None, {"id": "button"}, 5):
            self.assertEqual((await self.loader.core("try_start", wrong))["code"], "no_card", wrong)

    async def test_a_plugin_or_a_page_cannot_start_one(self):
        self.loader.plugin("lamp")
        token = self.fy.new_tok("lamp")
        for asks in ({"t": token}, {}, {"t": "guess"}):
            for method in ("try_cards", "try_start", "try_stop", "try_alive"):
                self.assertFalse(self.fy.authorize({"method": method, "arg": "button", **asks})[0])

    async def test_a_failure_reaches_the_window(self):
        page = await self.window()
        await self.loader.core("try_start", "button")
        self.fy.mark(ID, "load", "SyntaxError: oops")

        def told():
            return [
                x["params"]["arguments"]
                for x in page.sent
                if x["method"] == "Runtime.callFunctionOn"
                and x["params"]["functionDeclaration"] == self.fy.EVENT
            ]

        self.assertTrue(await H.settle(told))
        said = [a["value"] for a in told()[0]]
        self.assertEqual(said[:3], ["_core", "guest", {"id": ID, "msg": "SyntaxError: oops"}])


class StuckTests(GuestCase):
    """A loop that never ends would hold the whole window, so Framey ends it."""

    def setUp(self):
        self.answers = True

    async def play(self, name):
        import fy_guest

        for limit, value in (("ASK", 0.02), ("PATIENCE", 0.2)):
            patch = mock.patch.object(self.fy.use("fy_guest") or fy_guest, limit, value)
            patch.start()
            self.addCleanup(patch.stop)
        page = await self.window()
        self.fy.ui_name = lambda: name
        send = page.send

        async def heard(obj):
            await send(obj)
            asks = obj["params"].get("functionDeclaration") == self.fy.use("fy_guest").ALIVE
            if asks and self.answers:
                await self.loader.core("try_alive")

        page.send = heard
        await self.loader.core("try_start", "button")
        return page

    def stopped(self, page):
        return [x for x in page.sent if x["method"] == "Runtime.terminateExecution"]

    async def test_a_page_that_answers_is_left_alone(self):
        page = await self.play("panel")
        await asyncio.sleep(0.6)
        self.assertEqual(self.stopped(page), [])
        self.assertIsNotNone(self.fy.GUEST)

    async def test_a_stuck_page_is_ended_and_the_window_told(self):
        page = await self.play("panel")
        self.answers = False
        self.assertTrue(await H.settle(lambda: self.fy.GUEST is None))
        self.assertEqual(len(self.stopped(page)), 1)
        self.assertTrue(
            await H.settle(lambda: any("never ends" in str(x["params"]) for x in page.sent))
        )

    async def test_steam_s_own_page_is_never_ended(self):
        page = await self.play("main")
        self.answers = False
        await asyncio.sleep(0.6)
        self.assertEqual(self.stopped(page), [])

    async def test_a_new_window_is_not_asked_about_the_plugin_of_the_old_one(self):
        await self.play("panel")
        self.fy.LIVE["main"].core = "the window that was loaded after it"
        self.assertTrue(await H.settle(lambda: self.fy.GUEST is None))

    async def test_nothing_is_asked_once_it_ends(self):
        page = await self.play("panel")
        await self.loader.core("try_stop")
        await asyncio.sleep(0.1)
        before = len(page.sent)
        await asyncio.sleep(0.3)
        self.assertEqual(len(page.sent), before)


class CardTests(GuestCase):
    async def test_every_card_is_readable_on_the_screen(self):
        cards = (await self.loader.core("try_cards"))["cards"]
        index = json.loads((H.REPO / "starters/index.json").read_text())
        self.assertEqual([c["id"] for c in cards], [c["id"] for c in index])
        for card in cards:
            self.assertLessEqual(len(card["title"]), 26, card["id"])
            self.assertLessEqual(len(card["says"]), 48, card["id"])
            for name, text in card["code"].items():
                for line in text.splitlines():
                    self.assertLessEqual(len(line), 52, card["id"] + " " + name + ": " + line)
                    self.assertNotIn("\t", line)

    async def test_a_card_shows_what_it_says_it_shows(self):
        for card in (await self.loader.core("try_cards"))["cards"]:
            for call in card["shows"]:
                python = call.startswith("fy.")
                code = card["code"]["backend.py" if python else "main.js"]
                self.assertIn((call if python else "api." + call) + "", code, card["id"])


if __name__ == "__main__":
    unittest.main()
