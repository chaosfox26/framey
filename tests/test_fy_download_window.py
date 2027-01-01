"""What the person sees of a plugin's downloads in Framey's window, and what they can do there: fy_download."""

import asyncio
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import fy_access
import fy_calls
import fy_download
import fy_progress
import test_fy_download as files
from test_fy_download import KB, MB


class Line(files.Case):
    """One line on the plugin's own page while a file loads."""

    def setUp(self):
        super().setUp()
        self.change("SHOW", 0.1, fy_progress)
        self.host.window = types.SimpleNamespace(core="1")

    def lines(self):
        return [what for function, what in self.host.told if "work.now(" in function]

    async def until(self, ready):
        for _ in range(500):
            if ready():
                return
            await asyncio.sleep(0.01)
        self.fail("it never came")

    async def test_the_window_hears_what_loads_and_that_it_is_over(self):
        began = asyncio.get_running_loop().time()
        await self.whole("file/%d?slow=40" % MB)
        took = asyncio.get_running_loop().time() - began
        await self.until(lambda: self.lines() and not self.lines()[-1])
        middle = [it for lines in self.lines() for it in lines]
        self.assertLessEqual(len(self.lines()), took / fy_progress.SHOW + 2)
        self.assertEqual(
            {(it["plugin"], it["name"], it["total"]) for it in middle if it["total"]},
            {("film", "film.webm", MB)},
        )
        self.assertTrue(any(0 < it["bytes"] < MB for it in middle))
        self.assertEqual(self.host.parts, ["work"], "its file is brought once for this window")
        told = len(self.lines())
        await asyncio.sleep(0.3)
        self.assertEqual(len(self.lines()), told, "and nothing is sent once nothing loads")

    async def test_a_file_that_is_there_at_once_shows_nothing(self):
        await self.whole("file/%d" % KB)
        await asyncio.sleep(0.3)
        self.assertEqual((self.lines(), self.host.parts), ([], []))

    async def test_no_window_no_news_and_a_new_window_hears_it_also_while_it_waits(self):
        self.host.window = None
        self.change("WAITS", (15,))
        self.change("PATIENCE", 20)
        said = await self.begin("file/%d?break=%d" % (3 * MB, 2 * MB))
        while said["state"] != "waiting" or not said["bytes"]:
            said = await self.ask(do="watch", job=said["job"], turn=said["turn"])
        self.assertEqual(self.lines(), [])
        self.host.window = types.SimpleNamespace(core="2")
        await self.until(self.lines)
        self.assertEqual(self.lines()[-1][0]["state"], "waiting")
        await self.ask(do="end", job=said["job"])

    async def test_a_window_that_is_drawn_anew_hears_it_again(self):
        said = await self.begin("file/%d?slow=40" % (3 * MB))
        await self.until(self.lines)
        self.host.window.core = "2"  # The same connection, and a page that knows nothing.
        self.host.told.clear()
        await self.until(self.lines)
        self.assertEqual(self.host.parts, ["work", "work"])
        await self.ask(do="end", job=said["job"])

    async def test_a_window_that_goes_away_stops_nothing(self):
        async def gone(*_, **_named):
            raise ConnectionError("closed")

        self.host.call_core = gone
        await self.whole("file/%d?slow=20" % MB)
        self.assertEqual(len(self.file()), MB)

    async def test_the_person_stops_it_there(self):
        said = await self.begin("file/%d?slow=20" % (4 * MB))
        await self.until(self.lines)
        self.assertEqual(await fy_download.stop(self.host, {"job": "other"}), {"ok": True})
        self.assertEqual(
            await fy_download.stop(self.host, {"job": self.lines()[-1][0]["job"]}), {"ok": True}
        )
        await self.refused(self.follow(said), "cancelled")
        self.assertEqual(self.lies(), [])
        await self.until(lambda: not self.lines()[-1])

    def test_only_framey_itself_can_say_it(self):
        self.assertEqual(fy_calls.OWNER["download_stop"], "fy_download")
        self.assertNotIn("download_stop", fy_access.SCOPED)


class Question(files.Case):
    """A question that is over goes away, so that nobody answers one that nobody hears."""

    def setUp(self):
        super().setUp()
        self.change("ASK", MB)
        self.host.window = types.SimpleNamespace(core="1")

    async def asked(self):
        said = await self.begin("file/%d" % (3 * MB))
        while not self.host.asked:
            await asyncio.sleep(0.01)
        return said, self.host.asked[-1]["ticket"]

    def taken_away(self):
        return [what for function, what in self.host.told if "over(" in function]

    async def test_stopped_by_the_plugin(self):
        said, ticket = await self.asked()
        await self.ask(do="end", job=said["job"])
        await asyncio.sleep(0)
        self.assertEqual(self.taken_away(), [ticket])

    async def test_nobody_answered(self):
        self.change("ANSWER", 0.1)
        said, ticket = await self.asked()
        await self.refused(self.follow(said), "said_no")
        await asyncio.sleep(0)
        self.assertEqual(self.taken_away(), [ticket])

    async def test_an_answer_takes_it_away_by_itself(self):
        said, ticket = await self.asked()
        await fy_download.answer(self.host, {"ticket": ticket, "yes": True})
        await self.follow(said)
        self.assertEqual(self.taken_away(), [])


if __name__ == "__main__":
    unittest.main()
