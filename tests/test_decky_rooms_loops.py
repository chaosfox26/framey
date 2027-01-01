"""A plugin that never lets Steam's page come to its next task, although each of its functions returns.

So froze a real plugin Steam on 31 December 2026: its MutationObserver moved an element each time that it was called, and
moving it called it again. All plugins here are made up."""

import asyncio
import dataclasses
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rooms_case import CALM, QUICK, RoomsCase, loops  # noqa: E402

MOVES = """
const page = parent.document, box = page.createElement("div"), it = page.createElement("p");
page.body.append(box); box.append(it);
steam.moved = 0;
const watch = new %s(() => {
    if (it.dataset.drawn) return;
    steam.moved++;
    box.insertBefore(it, it.nextSibling);
    box.append(it);
});
watch.observe(page.body, { childList: true, subtree: true });
setTimeout(() => { box.append(it); %s }, 100);
"""
NEXT = "const go = () => { steam.rounds = (steam.rounds || 0) + 1; return Promise.resolve().then(go); };"


class Observers(RoomsCase):
    async def test_one_that_sets_itself_off_leaves_steam_its_turn_and_comes_to_an_end(self):
        """As the real one would have: what ends its loop comes with a later task, which never had its turn."""
        code = loops(
            MOVES % ("MutationObserver", "setTimeout(() => { it.dataset.drawn = 1; }, 300);")
        )
        self.assertEqual(await self.on("mover", code), {"on": True})
        await asyncio.sleep(1.2)
        moved = await self.ask("steam.moved")
        self.assertGreater(moved, 50)
        await asyncio.sleep(0.4)
        self.assertEqual(await self.ask("steam.moved"), moved, "it is over")
        self.assertEqual((self.rooms.state()["open"], self.off("mover")), (["mover"], None))

    async def test_without_an_end_it_goes_on_slowly_and_ends_with_its_room(self):
        await self.on("mover", loops(MOVES % ("MutationObserver", "")))
        await asyncio.sleep(1)
        before = await self.ask("steam.moved")
        await asyncio.sleep(1)
        self.assertLess(await self.ask("steam.moved") - before, 40)
        self.assertEqual(self.rooms.state()["open"], ["mover"])
        await self.rooms.turn_off("mover")
        before = await self.ask("steam.moved")
        await asyncio.sleep(0.5)
        self.assertEqual(await self.ask("steam.moved"), before)

    async def test_an_ordinary_one_hears_of_all_and_can_stop(self):
        code = loops("""
const page = parent.document, box = page.createElement("div");
steam.heard = []; page.body.append(box);
const watch = new MutationObserver((all, self) => {
    steam.heard.push([all.length, self === watch, all[0].addedNodes[0].nodeName, watch instanceof MutationObserver]);
});
watch.observe(box, { childList: true });
box.append(page.createElement("b")); box.append(page.createElement("i"));
setTimeout(() => {
    box.append(page.createElement("u"));
    steam.taken = watch.takeRecords().length;
    box.append(page.createElement("s"));
    watch.disconnect();
}, 50);""")
        await self.on("reader", code)
        await asyncio.sleep(0.3)
        self.assertEqual(await self.ask("[steam.heard, steam.taken]"), [[[2, True, "B", True]], 1])


class Watched(RoomsCase):
    async def only_the_new_one_goes(self, pid, code):
        """No halt proves whose it is: another plugin's short function may run in between. So all are taken out, and only
        the one that is new stays out."""
        self.held[pid] = "Steam's page broke soon after it started."
        await self.on("calm", CALM)
        await self.on(pid, code)
        await self.until(lambda: self.rooms.state()["open"] == [])
        await self.until(lambda: self.rooms.state()["open"] == ["calm"], 20)
        self.assertEqual((self.off(pid), self.off("calm")), (None, None))
        self.assertEqual(self.rooms.state(), {"open": ["calm"], "waiting": [], "steam": ""})

    async def test_a_promise_that_calls_itself_is_ended(self):
        await self.only_the_new_one_goes("rounds", loops(NEXT + "setTimeout(go, 300);"))
        before = await self.ask("steam.rounds")
        await asyncio.sleep(0.3)
        self.assertEqual(await self.ask("steam.rounds"), before)

    async def test_an_observer_of_steams_window_that_sets_itself_off_is_ended(self):
        """This one goes past what Framey puts in a plugin's own window."""
        await self.only_the_new_one_goes("mover", loops(MOVES % ("parent.MutationObserver", "")))

    async def test_a_loop_that_nothing_stands_around_has_a_name(self):
        await self.on("calm", CALM)
        await self.on("busy", loops("setTimeout(() => queueMicrotask(() => { for (;;); }), 300);"))
        await self.gone("busy")
        self.assertEqual((self.off("busy"), self.off("calm")), ("froze", None))
        self.assertEqual(self.rooms.state()["open"], ["calm"])

    async def test_steams_own_rounds_blame_nobody(self):
        await self.on("calm", CALM)
        await self.ask(
            "setTimeout(() => { const end = Date.now() + 2500;"
            " (function go() { if (Date.now() < end) Promise.resolve().then(go); else steam.worked = 1; })(); }, 50); 1"
        )
        await asyncio.sleep(4)
        self.assertEqual(self.rooms.state(), {"open": ["calm"], "waiting": [], "steam": ""})
        self.assertTrue(await self.ask("steam.worked"))

    async def test_steam_that_calls_a_plugin_in_its_own_rounds_blames_nobody(self):
        """Steam's list of games is long, and a plugin has a small part in each row. Then the rounds are Steam's."""
        await self.on("helps", loops("steam.make = () => 1;"))
        await self.ask(
            "setTimeout(() => { const end = Date.now() + 2500, row = __frameyRooms.room('helps').lend(steam.make);"
            " (function go() { row(); if (Date.now() < end) Promise.resolve().then(go); else steam.worked = 1; })(); }, 50); 1"
        )
        await asyncio.sleep(4)
        self.assertEqual((self.rooms.state()["open"], self.off("helps")), (["helps"], None))
        self.assertTrue(await self.ask("steam.worked"))

    async def test_two_that_set_each_other_off_name_nobody_and_both_go(self):
        await self.on("one", loops("steam.one = () => Promise.resolve().then(() => steam.two());"))
        await self.on(
            "two",
            loops(
                "steam.two = () => Promise.resolve().then(() => steam.one()); setTimeout(() => steam.two(), 300);"
            ),
        )
        await self.gone("one")
        await self.gone("two")
        self.assertEqual((self.off("one"), self.off("two")), ("stuck", "stuck"))

    async def test_when_nobody_can_be_named_and_one_is_new_only_that_one_goes_and_the_others_come_back(self):
        self.held["two"] = "Steam's page broke soon after it started."
        await self.on("calm", CALM)
        await self.on("one", loops("steam.one = () => Promise.resolve().then(() => steam.two());"))
        await self.on(
            "two",
            loops(
                "steam.two = () => Promise.resolve().then(() => steam.one()); setTimeout(() => steam.two(), 300);"
            ),
        )
        await self.gone("two")
        await self.until(lambda: self.rooms.state()["open"] == ["calm", "one"], 20)
        self.assertEqual((self.off("one"), self.off("two"), self.off("calm")), (None, None, None))
        self.assertEqual(await self.ask("steam.calm"), 2, "it started anew")

    async def test_the_log_says_where_the_plugin_was(self):
        lines = []
        self.rooms.host.log = lambda *words: lines.append(" ".join(map(str, words)))
        await self.on("rounds", loops(NEXT + "setTimeout(go, 300);"))
        await self.gone("rounds")
        [line] = [it for it in lines if "froze" in it]
        self.assertRegex(line, r"go \(rounds\.js:\d+:\d+\)")
        self.assertLess(len(line), 600)

    async def test_in_the_first_minute_after_a_plugin_came_it_asks_more_often(self):
        slow = dataclasses.replace(QUICK, ask=60, young=10, ask_young=0.5)
        framey = self.framey(slow)
        await self.on("rounds", loops(NEXT + "setTimeout(go, 1500);"), framey)
        await self.until(lambda: not framey.state()["open"], 15)
        self.assertEqual(self.off("rounds", framey), "stuck")


if __name__ == "__main__":
    unittest.main()
