"""The question that Framey asks Steam's page for downloads and running games, in a made-up page (js/steam-news-page.cjs)."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fy_steam_data as data  # noqa: E402

GOOD = {
    "appId": 700101,
    "name": "Invented Game A",
    "state": "loading",
    "part": 0.25,
    "bytes": 15,
    "total": 60,
    "speed": 3000000,
    "seconds": 90,
    "ended": None,
    "error": "",
}


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which("node")
        if not node:
            raise AssertionError("This needs Node.js")
        # The number stands for "seen last"; the page puts the real one there.
        ask = {what: data.news(what, 987654321) for what in data.NEWS}
        ask["short"] = data.news("downloads", 987654321, wait=0.05)
        ran = subprocess.run(
            [node, str(ROOT / "tests/js/steam-news-page.cjs")],
            input=json.dumps(ask),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if ran.returncode:
            raise AssertionError(ran.stdout + ran.stderr)
        cls.out = json.loads(ran.stdout)

    def test_every_state_is_told_as_steam_itself_decides_it(self):
        states = {it["appId"] - 700100: it["state"] for it in self.out["all"]["items"]}
        self.assertEqual(
            states,
            {
                1: "loading",
                2: "paused",
                3: "waiting",
                4: "later",
                5: "done",
                6: "failed",
                7: "paused",
                8: "later",
            },
        )
        self.assertEqual(self.out["all"]["items"][0], GOOD)
        ended, failed = self.out["all"]["items"][4:6]
        self.assertEqual(
            [ended["part"], ended["ended"], failed["error"]], [1, 1800000000, "made up"]
        )

    def test_when_all_are_paused_the_one_at_its_turn_is_too(self):
        now = self.out["stopped"]["items"][0]
        self.assertEqual([now["state"], now["speed"], now["seconds"]], ["paused", 0, None])

    def test_only_this_headset_and_no_downloads_is_an_empty_list(self):
        self.assertEqual(self.out["empty"]["items"], [])

    def test_it_waits_for_something_different_and_takes_its_listeners_away(self):
        self.assertEqual([self.out[key] for key in ("left", "heard", "still")], [0, 2, 2])
        self.assertEqual(self.out["done"]["items"][0]["state"], "done")
        self.assertEqual([self.out["after"], self.out["end"]], [0, 0])

    def test_without_news_it_says_so_after_a_while(self):
        self.assertEqual(
            self.out["nothing"], {"ok": True, "seen": self.out["done"]["seen"], "items": None}
        )

    def test_a_game_that_begins_is_heard_although_steams_own_list_comes_later(self):
        self.assertEqual(self.out["idle"]["items"], [])
        self.assertEqual(
            self.out["playing"]["items"], [{"appId": 700102, "name": "Invented Game B"}]
        )

    def test_a_steam_that_has_changed_is_said_and_not_guessed(self):
        self.assertEqual(self.out["missing"], {"ok": False, "code": "missing"})
        self.assertEqual(self.out["changed"], {"ok": False, "code": "changed"})

    def test_what_the_page_says_has_the_promised_form(self):
        for key in ("empty", "all", "stopped", "done", "nothing"):
            self.assertTrue(data.news_ok("downloads", self.out[key]), key)
        for key in ("idle", "playing"):
            self.assertTrue(data.news_ok("games", self.out[key]), key)


class Form(unittest.TestCase):
    def test_anything_else_is_refused(self):
        wrong = [
            {"state": "flying"},
            {"part": 2},
            {"part": float("nan")},
            {"bytes": -1},
            {"seconds": "90"},
            {"name": 5},
            {"name": "x" * 201},
            {"appId": 0},
            {"appId": True},
            {"error": None},
            {"more": 1},
        ]
        for change in wrong:
            said = {"ok": True, "seen": 1, "items": [{**GOOD, **change}]}
            self.assertFalse(data.news_ok("downloads", said), change)
        for said in (None, [], {"ok": True}, {"ok": True, "seen": -1, "items": []}, {"ok": 1}):
            self.assertFalse(data.news_ok("downloads", said))

    def test_only_a_mark_goes_into_the_question(self):
        for seen in ("0", True, -1, 2**32, 1.0):
            with self.assertRaises(ValueError):
                data.news("downloads", seen)


if __name__ == "__main__":
    unittest.main()
