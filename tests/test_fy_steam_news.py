"""One link to Steam tells all plugins of downloads and running games, and only while one of them listens."""

import asyncio
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_access  # noqa: E402
import fy_calls  # noqa: E402
import fy_names  # noqa: E402
import fy_steam_news as steam_news  # noqa: E402
from inside_steam import calls  # noqa: E402

A, B = ({"appId": 700100 + n, "name": "Invented Game " + "AB"[n - 1]} for n in (1, 2))


class Steam:
    """Framey, and a Steam whose page answers when the test says so."""

    def __init__(self):
        self.links, self.log_lines, self.gone = [], [], False
        self.asked = asyncio.Queue()
        self.WS = self

    async def tabs(self):
        if self.gone:
            raise OSError("made up")
        page = {"id": "PAGE1", "type": "page", "title": "SharedJSContext"}
        return [{**page, "url": "https://steamloopback.host/routes/"}]

    async def open(self, url):
        self.links.append(Link(self))
        return self.links[-1]

    def log(self, *words):
        self.log_lines.append(" ".join(map(str, words)))


class Link:
    def __init__(self, steam):
        self.steam, self.closed, self.lines = steam, False, asyncio.Queue()

    async def send(self, message):
        self.steam.asked.put_nowait((self, message))

    async def recv(self):
        return await self.lines.get()

    def close(self):
        self.closed = True


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.steam = Steam()
        made_up = {"steam": "1700000000"}  # When Steam has changed, the note names the versions of this headset.
        for owner, name, value in (
            (steam_news, "PAUSE", 0.0),
            (steam_news, "LINGER", 0.05),
            (steam_news.fy_platform, "versions", lambda: made_up),
        ):
            change = mock.patch.object(owner, name, value)
            change.start()
            self.addCleanup(change.stop)

    async def asyncTearDown(self):
        await steam_news.shutdown(self.steam)

    def ask(self, turn=None, pid="lamp", what="games"):
        arg = {"pid": pid, "what": what, "turn": turn}
        return asyncio.ensure_future(steam_news.METHODS["steam_news"](self.steam, arg))

    async def question(self):
        """What Steam's page is asked next: the link, its number, and what was seen last."""
        link, message = await asyncio.wait_for(self.steam.asked.get(), 10)
        self.assertEqual(message["method"], "Runtime.evaluate")
        seen = int(re.search(r"seen !== (\d+)", message["params"]["expression"])[1])
        return link, message["id"], seen

    async def says(self, seen, items, more=None):
        link, number, before = await self.question()
        value = {"ok": True, "seen": seen, "items": items} if more is None else more
        link.lines.put_nowait('{"method": "Runtime.somethingElse"}')
        link.lines.put_nowait(json.dumps({"id": number, "result": {"result": {"value": value}}}))
        return before

    async def ended(self):
        while not all(link.closed for link in self.steam.links):
            await asyncio.sleep(0.005)


class News(Case):
    async def test_how_it_is_now_and_then_only_what_is_newer(self):
        first = self.ask()
        self.assertEqual(await self.says(11, [A]), 0)
        now = await first
        self.assertEqual(now["items"], [A])
        waiting = self.ask(now["turn"])
        self.assertEqual(await self.says(11, None), 11)  # Nothing new for a while.
        self.assertFalse(waiting.done())
        self.assertEqual(await self.says(12, [A, B]), 11)
        later = await waiting
        self.assertEqual(later["items"], [A, B])
        self.assertGreater(later["turn"], now["turn"])
        self.assertEqual(len(self.steam.links), 1)

    async def test_all_plugins_share_one_question(self):
        asked = [self.ask(pid=pid) for pid in ("lamp", "clock", "lamp")]
        await self.says(1, [B])
        self.assertEqual([(await one)["items"] for one in asked], [[B]] * 3)
        self.assertEqual(len(self.steam.links), 1)
        self.assertEqual((await self.ask(pid="late"))["items"], [B], "known already")

    async def test_a_page_whose_time_is_up_hears_that_nothing_is_new(self):
        first = self.ask()
        await self.says(1, [])
        now = await first
        with mock.patch.object(steam_news, "WATCH", 0.02):
            self.assertEqual(await self.ask(now["turn"]), {"ok": True, "turn": now["turn"]})

    async def test_nobody_asks_and_steam_is_left_alone(self):
        self.assertEqual(self.steam.links, [])
        first = self.ask()
        await self.says(1, [A])
        await first
        await asyncio.wait_for(self.ended(), 10)
        self.assertTrue(self.steam.asked.empty())
        again = self.ask()
        self.assertEqual(await self.says(1, [A]), 0, "what was known before is old")
        self.assertEqual((await again)["items"], [A])

    async def test_downloads_and_games_do_not_wait_for_each_other(self):
        games, downloads = self.ask(), self.ask(what="downloads")
        kinds = {}
        for _ in range(2):
            link, message = await asyncio.wait_for(self.steam.asked.get(), 10)
            kinds["Downloads" in message["params"]["expression"]] = link, message["id"]
        link, number = kinds[True]
        answer = {"ok": True, "seen": 3, "items": []}
        link.lines.put_nowait(json.dumps({"id": number, "result": {"result": {"value": answer}}}))
        self.assertEqual((await downloads)["items"], [])
        self.assertFalse(games.done())

    async def test_after_news_steam_is_not_asked_again_at_once(self):
        with mock.patch.object(steam_news, "PAUSE", 3600):
            first = self.ask()
            await self.says(1, [A])
            self.ask((await first)["turn"])
            await asyncio.sleep(0.05)
            self.assertTrue(self.steam.asked.empty())


class Trouble(Case):
    async def test_a_steam_that_says_nothing_new_at_once_is_not_asked_without_a_pause(self):
        with mock.patch.object(steam_news, "PAUSE", 0.2):
            asked = self.ask()
            await self.says(7, [A])
            waiting, began = self.ask((await asked)["turn"]), 0
            clock = asyncio.get_running_loop().time
            until = clock() + 0.7
            while clock() < until:
                began += 1
                await self.says(7, None)
            waiting.cancel()
        self.assertLessEqual(began, 5)

    async def test_steam_is_not_there(self):
        self.steam.gone = True
        self.assertEqual((await self.ask())["code"], "steam_unavailable")
        self.steam.gone = False
        again = self.ask()
        await self.says(1, [A])
        self.assertEqual((await again)["items"], [A])
        self.assertEqual(self.steam.log_lines, [])

    async def test_steam_is_restarted_while_plugins_wait(self):
        first = self.ask()
        await self.says(1, [A])
        waiting = self.ask((await first)["turn"])
        link, *_ = await self.question()
        link.lines.put_nowait(None)
        self.assertEqual((await waiting)["code"], "steam_unavailable")
        self.assertTrue(link.closed)

    async def test_steam_has_changed(self):
        for said, code in (
            ({"ok": False, "code": "missing"}, "missing"),
            ({"ok": False, "code": "changed"}, "changed"),
            ({"ok": True, "seen": 1, "items": [{"appId": "700101"}]}, "changed"),
            ("made up", "changed"),
        ):
            with self.subTest(said):
                waiting = self.ask()
                await self.says(0, None, more=said)
                self.assertEqual((await waiting)["code"], code)
        self.assertNotIn("700101", " ".join(self.steam.log_lines))
        self.assertIn("steam=1700000000", " ".join(self.steam.log_lines))

    async def test_wrong_questions(self):
        for more in ({"what": "friends"}, {"what": None}, {"turn": "1"}, {"turn": True}):
            arg = {"pid": "lamp", "what": "games", "turn": None, **more}
            answer = await steam_news.steam_news(self.steam, arg)
            self.assertEqual(answer["code"], "invalid_arguments")
        self.assertEqual(self.steam.links, [])

    async def test_one_plugin_cannot_take_all_the_room(self):
        with mock.patch.object(steam_news, "PAGES", 2):
            asked = [self.ask(), self.ask()]
            await asyncio.sleep(0)
            self.assertEqual((await self.ask())["code"], "busy")
            other = self.ask(pid="clock")
            await self.says(1, [A])
            for one in (*asked, other):
                self.assertEqual((await one)["items"], [A])

    async def test_framey_ends(self):
        waiting = self.ask()
        link, *_ = await self.question()
        await steam_news.shutdown(self.steam)
        self.assertTrue(link.closed)
        await asyncio.wait_for(waiting, 10)


class Joined(unittest.TestCase):
    def test_pages_and_rooms_may_ask(self):
        self.assertEqual(fy_calls.OWNER["steam_news"], "fy_steam_news")
        self.assertIn("steam_news", fy_access.SCOPED)
        self.assertIn("steam_news", calls.OFFERED)
        self.assertEqual(fy_names.REQUIRED["fy_steam_news"], ("METHODS", "shutdown"))

    def test_at_most_four_pieces_a_second(self):
        self.assertGreaterEqual(steam_news.PAUSE, 0.25)


if __name__ == "__main__":
    unittest.main()
