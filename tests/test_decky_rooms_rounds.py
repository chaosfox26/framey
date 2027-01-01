"""Freezes that end in more than one way, and who is left after them. Made-up plugins, on the stand-in for Steam."""

import asyncio
import sys
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rooms_case import CALM, RoomsCase, loops  # noqa: E402

from inside_steam import health, whose  # noqa: E402

ROUNDS = "const go = () => Promise.resolve().then(go); setTimeout(go, 300);"
ANEW = """
const page = parent.document, box = page.createElement("div");
page.body.append(box);
steam.moved = 0;
let watch;
const look = () => {
    watch?.disconnect();
    watch = new MutationObserver(look);
    watch.observe(box, { childList: true });
    steam.moved++;
    box.replaceChildren(page.createElement("p"));
};
setTimeout(look, 100);
"""


class Rounds(RoomsCase):
    async def test_an_observer_made_anew_in_each_round_loses_its_hurry_too(self):
        """A common way to change what one watches: disconnect, change, and watch again."""
        await self.on("anew", loops(ANEW))
        await asyncio.sleep(1.5)
        before = await self.ask("steam.moved", 3)
        self.assertGreater(before, 50)
        await asyncio.sleep(1)
        self.assertLess(await self.ask("steam.moved", 3) - before, 40)
        self.assertEqual((self.rooms.state()["open"], self.off("anew")), (["anew"], None))

    async def test_many_observers_that_are_each_called_once_are_not_slowed(self):
        """A long list, and an observer for each row."""
        code = loops("""
const page = parent.document, rows = Array.from({ length: 300 }, () => page.createElement("div"));
steam.heard = 0;
for (const row of rows) {
    page.body.append(row);
    new MutationObserver(() => steam.heard++).observe(row, { childList: true });
}
setTimeout(() => {
    for (const row of rows) row.append(page.createElement("i"));
    const { port1, port2 } = new MessageChannel();
    port1.onmessage = () => { steam.next = steam.heard; };
    port2.postMessage(0);
}, 50);""")
        await self.on("rows", code)
        await asyncio.sleep(0.5)
        self.assertEqual(await self.ask("steam.next"), 300)

    async def test_a_slow_one_loses_nothing_keeps_the_order_and_is_silent_when_let_go(self):
        code = loops("""
const page = parent.document, box = page.createElement("div"), names = [];
page.body.append(box);
let number = 0;
steam.names = names;
const watch = new MutationObserver(all => {
    for (const it of all) names.push(+it.addedNodes[0].textContent);
    if (number < 130) add();
});
const add = () => { const it = page.createElement("p"); it.textContent = number++; box.append(it); };
watch.observe(box, { childList: true });
steam.add = add;
steam.take = () => watch.takeRecords().map(it => +it.addedNodes[0].textContent);
steam.stop = () => watch.disconnect();
setTimeout(add, 50);""")
        await self.on("slow", code)
        await asyncio.sleep(0.6)
        taken = await self.ask("(steam.add(), steam.add(), steam.take())")
        await asyncio.sleep(0.3)
        names = await self.ask("steam.names")
        self.assertEqual(
            sorted({*names, *taken}), [*range(len(names) + len(taken))], "none lost, none twice"
        )
        self.assertEqual(names, sorted(names))
        await self.ask("(steam.add(), steam.stop(), steam.before = steam.names.length)")
        await asyncio.sleep(0.4)
        self.assertEqual(await self.ask("steam.names.length - steam.before"), 0)

    async def test_taking_a_frozen_plugin_out_runs_none_of_its_code(self):
        """Its own kind of observer has its own way to stop."""
        code = """
class Mine extends MutationObserver { disconnect() { parent.steam.ran = 1; super.disconnect(); } }
window.kept = new Mine(() => {});
kept.observe(parent.document.body, { childList: true });
setTimeout(() => { for (;;); }, 300);
Framey.register({ start() {} });"""
        self.assertEqual(await self.on("own", code, kind="framey"), {"on": True})
        await self.gone("own")
        self.assertEqual((self.off("own"), await self.ask("steam.ran || 0")), ("froze", 0))

    async def test_one_that_was_just_coming_when_a_new_one_froze_steam_comes_back(self):
        """After a start of Steam they come one after the other, so the next is always on its way."""
        self.held["new"] = "Steam's page broke soon after it started."
        await self.on("calm", CALM)
        await self.on("new", loops(ROUNDS))
        await asyncio.sleep(0.35)
        await self.on("late", CALM)
        await self.until(lambda: "new" not in self.rooms.state()["open"])
        await self.until(lambda: self.rooms.state()["open"] == ["calm", "late"], 20)
        self.assertEqual((self.off("late"), self.off("calm")), (None, None))


class Pages:
    """A page that never comes to its next task. `began`: who began what runs at each halt, one after the other."""

    def __init__(self, began):
        self.all, self.at, self.halted = began, -1, None

    async def halt(self, limit):
        if self.halted is None:
            self.at += 1
            self.halted = [self.all[self.at % len(self.all)]]
        return self.halted

    async def go_on(self):
        self.halted = None

    async def comes_to_end(self, asked, limit):
        return True

    def owners(self):
        return self.halted

    def began(self):
        return self.halted[0]


class WhoIsCut(unittest.IsolatedAsyncioTestCase):
    async def test_the_page_is_halted_in_a_plugins_code_when_it_is_cut_and_not_in_steams(self):
        """The caller ends what runs then. Steam's own function would be lost half way."""
        times = health.Times()
        for steams in range(whose.SAMPLES):
            began = ["busy"] * whose.SAMPLES
            began[steams] = None
            page = Pages(began)
            page.at = 0  # The look itself halted it once.
            page.halted = ["busy"]
            with self.subTest(steams=steams), unittest.mock.patch.object(whose, "APART", 0.001):
                asked = asyncio.get_running_loop().create_future()
                found = await whose.look(page, asked, times)
                self.assertEqual((found.what, found.plugin), ("plugin", None))
                self.assertEqual(page.began(), "busy")


if __name__ == "__main__":
    unittest.main()
