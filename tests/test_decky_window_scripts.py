"""Who may run its own code in Steam's windows, what is kept of the answer, and how a person is asked. No browser."""

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import test_decky_question as asking  # noqa: E402
import fy_rooms  # noqa: E402
from inside_steam import home, window_scripts, words  # noqa: E402
from inside_steam.answers import Answers  # noqa: E402
from inside_steam.window_scripts import WindowScripts  # noqa: E402

CODE = {"tab": "SP", "wait": False, "code": "1"}


class Deciding(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "decky-rooms.json"
        self.ran, self.hold = [], None

        async def run(code):
            self.ran.append(code)
            if self.hold:
                await self.hold.wait()
            return {"success": True, "result": 1}

        async def start(code):
            return asyncio.ensure_future(run(code))

        self.looks = []
        self.scripts = WindowScripts(Answers(self.file), start, look=lambda: self.looks.append(1))

    async def test_one_at_a_time_and_the_answer_outlives_a_restart(self):
        self.assertIs((await self.scripts.ask("a", CODE))["success"], False)
        self.assertEqual((Answers(self.file).scripts("a"), self.ran), ("asked", []))
        self.scripts.decide("a", True)
        self.hold = asyncio.Event()
        first = asyncio.ensure_future(self.scripts.ask("a", CODE))
        await asyncio.sleep(0)
        self.assertEqual(self.scripts.suspect(), "a", "its code has not come back")
        self.assertIn("still running", (await self.scripts.ask("a", CODE))["result"])
        self.hold.set()
        self.assertIs((await first)["success"], True)
        self.assertIsNone(self.scripts.suspect())
        self.assertEqual((Answers(self.file).scripts("a"), len(self.ran)), ("yes", 1))
        for wrong in ({}, {**CODE, "tab": 1}, {**CODE, "code": None}):
            self.assertIs((await self.scripts.ask("a", wrong))["success"], False)
        self.assertEqual(len(self.ran), 1)

    async def test_a_refusal_has_a_code_and_a_yes_that_is_taken_back_is_told_to_the_plugin(self):
        self.assertEqual((await self.scripts.ask("a", CODE))["code"], "asked")
        self.scripts.decide("a", True)
        await asyncio.sleep(0)
        self.assertEqual(self.ran, [], "a yes is told by starting the plugin anew")
        self.scripts.decide("a", False)
        await asyncio.sleep(0.01)
        told = '{"event": "framey windows", "payload": "no"}'
        self.assertEqual(self.ran, ["hear(%s, %s)" % (json.dumps("a"), json.dumps(told))])
        self.assertEqual((await self.scripts.ask("a", CODE))["code"], "not_allowed")

    async def test_a_no_counts_also_when_steam_cannot_be_told(self):
        async def gone(call):
            raise AttributeError("no line to Steam")

        self.scripts._start = gone
        self.scripts.decide("a", True)
        self.scripts.decide("a", False)
        await asyncio.sleep(0)
        self.assertEqual(self.scripts.state("a"), "no")

    async def test_who_is_not_waited_for_any_more_stays_a_suspect_until_the_browser_has_answered(
        self,
    ):
        self.scripts.decide("a", True)
        self.hold = asyncio.Event()
        with mock.patch.object(window_scripts, "LIMIT", 0.02):
            self.assertIn("longer", (await self.scripts.ask("a", CODE))["result"])
            self.assertEqual((self.scripts.suspect(), self.looks), ("a", [1]))
            self.assertIn("still running", (await self.scripts.ask("a", CODE))["result"])
        self.hold.set()
        await asyncio.sleep(0.01)
        self.assertIsNone(self.scripts.suspect())

    async def test_a_break_of_steam_s_page_soon_after_puts_the_yes_on_hold(self):
        for later, broke, state in (
            (5, 1, "hold"),
            (5, None, "hold"),
            (5, 0, "yes"),
            (90, 1, "yes"),
        ):
            with self.subTest((later, broke)):
                self.scripts.decide("a", True)
                await self.scripts.ask("a", CODE)
                self.scripts.lost = self.scripts._ran["a"] + later
                self.scripts.page_lost(lambda since, broke=broke: broke)
                self.assertEqual(self.scripts.state("a"), state)

    async def test_the_yes_goes_with_the_plugin_and_with_other_code(self):
        answers = self.scripts._answers
        first, other = (
            home.Home(True, (), True, False, "one"),
            home.Home(True, (), True, False, "two"),
        )
        answers.needs_no_question("a", first)
        self.scripts.decide("a", True)
        answers.carry_over("a", "one", other)
        answers.needs_no_question("a", other)
        self.assertEqual(self.scripts.state("a"), "yes", "an update keeps it")
        answers.needs_no_question("a", home.Home(True, (), True, False, "by hand"))
        self.assertEqual(self.scripts.state("a"), "")
        self.scripts.decide("a", True)
        answers.forget("a")
        self.assertEqual(Answers(self.file).scripts("a"), "")

    def test_such_a_plugin_gets_a_room_and_a_style_is_asked_about(self):
        run, style = (
            home.choose("api.executeInTab('SP', true, x)"),
            home.choose("injectCssIntoTab('SP', x)"),
        )
        self.assertEqual((run.steam, run.uses), (True, ()))
        self.assertEqual((style.steam, style.uses), (True, (home.PAGES,)))

    def test_the_question_is_short_enough_for_the_window(self):
        ask = words.script_question("Night Clock")
        self.assertEqual(set(ask) | {"elsewhere"}, set(words.question(asking.plugin())))
        self.assertLessEqual(max(len(line) for _, line in ask["out"]), 43)


class Card(asking.Service):
    async def row(self):
        return next(it for it in await self.fy.core("list", None) if it["id"] == "clock")

    async def test_the_card_asks_and_takes_it_back(self):
        self.decky("executeInTab('SP', true, x)")
        await self.fy.core("disable", "clock")
        self.assertEqual(
            await self.fy.core("enable", "clock"), {"ok": True}, "no question before it is needed"
        )
        self.assertNotIn("scripts", await self.row())
        self.assertIn("error", await self.fy.core("decky_scripts", {"id": "clock"}), "nobody asked")
        await fy_rooms.rooms(self.fy.host).scripts.ask("clock", CODE)
        self.assertEqual((await self.row())["scripts"]["state"], "asked")
        ask = (await self.fy.core("decky_scripts", {"id": "clock"}))["ask"]
        self.assertIn("ask", await self.fy.core("decky_scripts", {"id": "clock", "answer": True}))
        with mock.patch.object(self.fy, "reload") as loads:
            yes = {"id": "clock", "answer": ask["answer"]}
            self.assertEqual(await self.fy.core("decky_scripts", yes), {"ok": True})
            loads.assert_called_once()
        self.assertEqual((await self.row())["scripts"]["state"], "yes")
        await self.fy.core("disable", "clock")
        self.assertEqual((await self.row())["scripts"]["state"], "yes", "also while it is off")
        self.assertEqual(
            await self.fy.core("decky_scripts", {"id": "clock", "answer": False}), {"ok": True}
        )
        self.assertEqual((await self.row())["scripts"]["state"], "no")

    async def test_a_plugin_cannot_answer_for_itself(self):
        self.decky()
        for token in (self.fy.new_tok("clock"), "made-up"):
            allowed, _ = self.fy.authorize(
                {"method": "decky_scripts", "t": token, "arg": {"id": "clock"}}
            )
            self.assertFalse(allowed)


if __name__ == "__main__":
    unittest.main()
