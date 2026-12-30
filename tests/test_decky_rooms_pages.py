"""Plugins that change the page of a game, from their rooms: on the stand-in for Steam, with the real React, in a real
browser. Every plugin here is made up. They find their place in the way that the known ones do."""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

HEAD, badge = rooms_case.PAGES_HEAD, rooms_case.badge

# As plugins did it before there was createReactTreePatcher; some change Steam's own remembering part directly.
OLDER = (
    HEAD
    + """
const patch = routerHook.addPatch("/library/app/:appid", props => {
    D.afterPatch(props.children.props, "renderFunc", (args, drawn) => {
        %(wrap)s;
        D.afterPatch(drawn.props.children.type, "type", (args, page) => {
            const box = D.findInReactTree(page, x => Array.isArray(x?.props?.children) && x?.props?.className?.includes(D.appDetailsClasses.InnerContainer));
            box?.props.children.splice(1, 0, h("u", { key: "%(name)s" }, "[%(name)s]"));
            return page;
        });
        return drawn;
    });
    return props;
});
export default () => ({ onDismount() { routerHook.removePatch("/library/app/:appid", patch); } });
"""
)


class GamePages(rooms_case.GameCase):
    async def test_two_badges_and_each_goes_alone(self):
        await self.two()
        await self.shows("Play [b][a] Notes")
        begun = await self.ask("steam.begun")
        await self.rooms.turn_off("a")  # The page of the game is open meanwhile.
        await self.shows("Play [b] Notes")
        self.assertEqual(await self.ask("steam.begun"), begun, "Steam's own part began anew")
        await self.open(700102)
        await self.shows("Play [b] Notes")
        begun = await self.ask("steam.begun")
        await self.rooms.turn_off("b")
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("steam.begun"), begun, "nor when the last one goes")
        self.assertEqual(await self.ask("[steam.said, steam.heard]"), [["bye a", "bye b"], []])
        await self.open()
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("steam.listeners()"), 1, "only Steam's own listener")

    async def test_one_that_fails_before_the_page_is_drawn(self):
        """It leaves its copy of the page's entry broken. Alone, and beside one that works."""
        bad = HEAD % {"name": "a"} + (
            "routerHook.addPatch('/library/app/:appid', props => { said.push('tried'); props.children = null; throw new Error('made up'); });\n"
            "export default () => ({});"
        )
        for beside, text in ((None, "Play  Notes"), (badge("b"), "Play [b] Notes")):
            with self.subTest(text):
                if beside:
                    self.assertEqual(await self.on("b", beside), {"on": True})
                self.assertEqual(await self.on("a", bad), {"on": True})
                await asyncio.sleep(0.5)
                for n in range(4):
                    await self.open(700101 + n % 3)
                    await self.shows(text)
                self.assertEqual(await self.ask("steam.heard"), [])
                await self.look()
                self.assertEqual(self.note("a")["changes"], False)
                self.assertEqual(await self.ask("steam.said.filter(x => x === 'tried').length"), 3)
                await self.rooms.turn_off("a")
                await self.ask("steam.said.length = 0")

    async def test_older_ways_to_the_same_place_beside_a_newer_one(self):
        await self.two(other=OLDER % {"name": "b", "wrap": "D.wrapReactType(drawn.props.children)"})
        self.assertEqual(await self.on("c", OLDER % {"name": "c", "wrap": ""}), {"on": True})
        await self.open()
        await self.shows("Play [c][b][a] Notes")
        for pid, left in (("a", "[c][b]"), ("b", "[c]"), ("c", "")):
            await self.rooms.turn_off(pid)
            await self.shows("Play %s Notes" % left)
        self.assertEqual(await self.on("c", OLDER % {"name": "c", "wrap": ""}), {"on": True})
        await self.ready()
        await self.open()
        await self.shows("Play [c] Notes")
        await self.rooms.turn_off("c")
        await self.open()
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_one_fails_and_the_other_stays(self):
        await self.two(one=badge("a", change="throw new Error('made up')"))
        await self.shows("Play [b] Notes")
        for n in range(4):
            await self.open(700101 + n % 3)
        await self.shows("Play [b] Notes")
        await self.look()
        self.assertEqual(
            [self.note("a")["changes"], self.note("a")["why"]], [False, "kept failing"]
        )
        self.assertEqual([self.note("b")["changes"], self.note("b")["failures"]], [True, {}])
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_a_badge_that_cannot_be_drawn_vanishes_alone(self):
        await self.two(one=badge("a", inside="throw new Error('made up')"))
        await self.shows("Play [b] Notes")
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_a_thousand_redraws(self):
        await self.two()
        await self.shows("Play [b][a] Notes")
        begun = await self.ask("steam.begun")
        drawn = "(async () => { for (let n = 0; n < %d; n++) { steam.redraw(); await new Promise(e => setTimeout(e)); } return steam.a; })()"
        await self.ask(drawn % 200, 60)
        before = await self.measured()
        first = await self.ask("steam.a")
        await self.ask(drawn % 1000, 60)
        half = await self.measured()
        await self.ask(drawn % 1000, 60)
        after = await self.measured()
        grown = [half[0] - before[0], after[0] - half[0]]
        print("1,000 redraws, twice: %.3f and %.3f MB more" % tuple(grown), file=sys.stderr)
        self.assertLess(grown[1], 0.1)
        self.assertGreaterEqual(await self.ask("steam.a") - first, 1800, "it was not redrawn")
        self.assertLess(
            await self.ask("steam.a") - first, 2200, "one drawing calls a plugin more than once"
        )
        await self.shows("Play [b][a] Notes")
        self.assertEqual(await self.ask("steam.begun"), begun)
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_other_pages_are_refused_in_words(self):
        code = (
            HEAD % {"name": "a"}
            + "routerHook.addPatch('/library/home', tree => { said.push('called'); return tree; });\nexport default () => ({});"
        )
        self.assertEqual(await self.on("a", code), {"on": True})
        await self.open()
        await self.shows("Play  Notes")
        await self.look()
        self.assertEqual(self.note("a")["missing"], ["routerHook.addPatch /library/home"])
        self.assertEqual(await self.ask("steam.said"), [])

    async def test_a_page_that_is_open_already_changes_when_it_is_opened_next(self):
        await self.open()
        self.assertEqual(await self.on("a", badge("a")), {"on": True})
        await self.ready()
        await self.shows("Play  Notes")
        await self.open()
        await self.shows("Play [a] Notes")

    async def test_a_frozen_plugin_leaves_no_badge(self):
        await self.two()
        await self.shows("Play [b][a] Notes")
        await self.host("drop(['a'])")
        await self.shows("Play [b] Notes")
        self.assertNotIn("bye a", await self.ask("steam.said || []"))


if __name__ == "__main__":
    unittest.main()
