"""The cards in "Make your own" are complete, true and harmless.

They are compared with the tables in API_MAP.md, which tools/maps.py keeps in step with the code.
"""

import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import jharness as H
from test_fy_guest import ID, GuestCase

# Calls that no card shows, each with its reason. A new call needs a card or a line here.
SAME = "the same as a call that has a card, with a small difference"
INSIDE = "Framey does it for you, or only an update or an import needs it"
FILES = "it opens the person's own files; docs/plugins.md shows it"
STEAM = "it acts in Steam itself; its card comes when it was seen in the headset"
READS = "it reads what Steam does now; its card comes when it was seen in the headset"
WITHOUT = {
    "files": FILES,
    "download": FILES,
    "fy.download": FILES,
    "stream": SAME,
    "fy.picked": FILES,
    "steam.open": STEAM,
    "steam.downloads": READS,
    "steam.games": READS,
    "fy.steam_notify": SAME,
    "runtime.api": SAME,
    "runtime.plugin": SAME,
    "events.once": SAME,
    "events.off": SAME,
    "i18n.load": SAME,
    "pages.list": SAME,
    "compat.modules": INSIDE,
    "fy.headset_state": SAME,
    "fy.PLUGIN": SAME,
    "fy.API": SAME,
    "fy.runtime.framey": SAME,
    "fy.runtime.api": SAME,
    "fy.runtime.platform": SAME,
    "fy.runtime.python": SAME,
    "fy.runtime.plugin": SAME,
    "fy.runtime.version": SAME,
    "fy.runtime.plugin_dir": SAME,
    "fy.dirs.config": SAME,
    "fy.dirs.runtime": SAME,
    "fy.dirs.logs": SAME,
    "fy.settings.update": SAME,
    "fy.settings.delete": SAME,
    "fy.settings.all": SAME,
    "fy.settings.reset": SAME,
    "fy.log.debug": SAME,
    "fy.log.warning": SAME,
    "fy.log.error": SAME,
    "fy.log.dropped": INSIDE,
    "fy.log.close": INSIDE,
    "fy.migrate.move": INSIDE,
    "fy.migrate.keys": INSIDE,
    "fy.migrate.copy_once": INSIDE,
    "fy.migrate.snapshot": INSIDE,
    "fy.compat.backend": INSIDE,
    "fy.fetch": SAME,
    "fy.resource_url": SAME,
    "fy.resource_revoke": SAME,
    "fy.companion": INSIDE,
}
OUTSIDE = ("fetch", "openURL", "target", "fy.fetch", "home.choose")


def table(name, before=""):
    text = (H.REPO / "API_MAP.md").read_text()
    part = text.split("<!-- maps:%s -->" % name)[1].split("<!-- /maps -->")[0]
    calls = re.findall(r"^\| `(?:await )?([A-Za-z_.0-9]+)", part, re.M)
    return {before + c for c in calls if c not in ("api.", "fy.")}


class CardsTests(GuestCase):
    async def cards(self):
        return (await self.loader.core("try_cards"))["cards"]

    async def test_every_call_has_a_card_or_a_reason(self):
        calls = table("page") | table("backend", "fy.")
        self.assertGreater(len(calls), 70)
        shown = {call for card in await self.cards() for call in card["shows"]}
        self.assertEqual(shown - calls, set(), "a card shows a call that does not exist")
        self.assertEqual(calls - shown - set(WITHOUT), set(), "no card and no reason")
        self.assertEqual(set(WITHOUT) & shown, set(), "a reason that is not needed any more")
        self.assertEqual(set(WITHOUT) - calls, set(), "a reason for a call that is gone")

    async def test_no_words_on_a_card_trail_off(self):
        """Dots at the end look like words that were cut off."""
        for file in sorted((HERE.parent / "starters").iterdir()):
            self.assertIsNone(re.search(r'(\.\.\.|\u2026)["`]', file.read_text("utf-8")), file.name)

    async def test_no_card_that_runs_reaches_outside(self):
        for card in await self.cards():
            code = "\n".join(card["code"].values())
            for call in OUTSIDE:
                used = re.search(r"\b%s\(" % re.escape(call), code)
                self.assertFalse(used and "not_run" not in card, card["id"] + " uses " + call)
            if "not_run" not in card:
                self.assertNotRegex(code, r"https?://(?!www\.w3\.org/2000/svg)", card["id"])
                self.assertNotRegex(code, r"subprocess|os\.system|unlink|rmtree|rename", card["id"])

    async def test_a_card_that_is_only_to_read_never_starts(self):
        read = [c for c in await self.cards() if "not_run" in c]
        self.assertEqual({c["id"] for c in read}, {"download", "home", "link", "steam"})
        for card in read:
            self.assertEqual((await self.loader.core("try_start", card["id"]))["code"], "no_card")

    async def test_news_from_the_python_part_reaches_the_window(self):
        page = await self.window()
        await self.loader.core("try_start", "news")
        await self.fy.backend(ID, "count", None)

        def heard():
            sent = [[a.get("value") for a in x["params"].get("arguments", [])] for x in page.sent]
            return [a[2] for a in sent if a[:2] == [ID, "number"]]

        self.assertTrue(await H.settle(lambda: heard() == [1, 2, 3, 4, 5]), heard())
        await self.loader.core("try_stop")

    async def test_every_python_part_answers_what_its_page_asks(self):
        await self.window()
        for card in await self.cards():
            asked = re.findall(r'api\.call\("(\w+)"(, )?', card["code"]["main.js"])
            runs = re.search(r'api\.run\("(\w+)"', card["code"]["main.js"])
            self.assertEqual(bool(asked or runs), "backend.py" in card["code"], card["id"])
            if not asked:
                continue
            self.assertNotIn("error", await self.loader.core("try_start", card["id"]))
            for method, more in asked:
                reply = await self.fy.backend(ID, method, 7 if more else None)
                if reply != {"error": "No battery found"}:
                    self.assertNotIn("error", reply, card["id"])
        await self.loader.core("try_stop")
        self.assertEqual(self.data(), [])

    async def test_the_card_for_long_work_counts_says_how_far_it_is_and_stops(self):
        await self.window()
        self.assertNotIn("error", await self.loader.core("try_start", "job"))
        ask = {"pid": ID, "do": "run", "name": "count", "args": [500]}
        said = await self.loader.core("work", ask)
        while not said["text"].startswith("Star "):
            jobs = {said["job"]: said["turn"]}
            news = await self.loader.core("work", {"pid": ID, "do": "watch", "jobs": jobs})
            self.assertTrue(news["jobs"])
            said = news["jobs"][0]
        self.assertGreater(said["part"], 0)
        await self.loader.core("work", {"pid": ID, "do": "end", "job": said["job"]})
        job = self.fy.host.works.jobs[said["job"]]
        self.assertTrue(await H.settle(lambda: job.over))
        self.assertEqual(job.state, "stopped")
        await self.loader.core("try_stop")


if __name__ == "__main__":
    unittest.main()
