"""Steam keeps some of what it draws, such as the tabs of its library. A plugin may write its own part into that, and is then
turned off while the page is open: every tab still shows Steam's games. On the stand-in for Steam; every plugin is made up."""

import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import test_rooms_every_page as every  # noqa: E402
import test_rooms_own_parts as own_parts  # noqa: E402

LIBRARY = every.LIBRARY
# The way to the list of tabs that the known plugins take.
INTO = (
    "const fails = () => { if (steam.angry) throw new Error('made up'); };"
    "D.afterPatch(it, 'type', (_, page) => { D.afterPatch(page, 'type', (_, library) => { D.wrapReactType(library);"
    " D.afterPatch(library.type, 'type', (_, drawn) => { const t = D.findInReactTree(drawn, x => x?.tabs && x?.activeTab);"
    " for (const one of t.tabs) { const was = one.content.type; %s; } return drawn; }); return library; }); return page; });"
)
MARK = "h('u', null, '[a]')"
WAYS = {
    "its part around the content": "const Mine = ({ children }) => { fails(); return h(React.Fragment, null, children, "
    + MARK
    + "); }; one.content = h(Mine, null, one.content)",
    "its function in the place of Steam's": "one.content.type = p => { fails(); return h(React.Fragment, null, h(was, p), "
    + MARK
    + "); }",
    "its class in the place of Steam's": "one.content.type = class extends React.Component { render() { fails();"
    " return h(React.Fragment, null, h(was, this.props), " + MARK + "); } }",
    "its own in the place of all that a tab shows": "const Mine = p => { fails(); return h(React.Fragment, null, h(was, p), "
    + MARK
    + "); }; one.content = h(Mine, one.content.props)",
    "Steam's content under a name of its own": "const Mine = p => { fails(); return h(React.Fragment, null, p.steams, "
    + MARK
    + "); }; one.content = h(Mine, { steams: one.content })",
    "its part that remembers": "one.content.type = React.memo(p => { fails(); return h(React.Fragment, null, h(was, p), "
    + MARK
    + "); })",
}


class KeptParts(every.Pages):
    async def open_library(self, order, how):
        await self.go("/chat")
        await self.ask("steam.angry = false; 1")
        codes = {
            "a": own_parts.put("a", LIBRARY, INTO % ("if (!one.mine) { one.mine = 1; %s }" % how)),
            "b": every.sign("b", LIBRARY),
        }
        await self.turn_on(**{name: codes[name] for name in order})
        await self.go("/library/tab/Installed")
        await self.shows("All Here* 3 games[a][b]")

    async def each_tab(self, text):
        for tab, shown in (("AllGames", "All* Here"), ("Installed", "All Here*")):
            await self.go("/library/tab/" + tab)
            await self.shows("%s 3 games%s" % (shown, text))

    async def test_turned_off_while_the_library_is_open(self):
        for what, how in WAYS.items():
            with self.subTest(what):
                await self.open_library("ab", how)
                await self.rooms.turn_off("a")
                await self.each_tab("[b]")
                await self.rooms.turn_off("b")
                await self.each_tab("")
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    async def test_one_that_begins_to_fail_leaves_the_games(self):
        for what, how in WAYS.items():
            with self.subTest(what):
                await self.open_library("ab", how)
                await self.ask("steam.angry = true; 1")
                await self.each_tab("[b]")
                await self.look()
                self.assertGreaterEqual(sum(self.note("a")["failures"].values()), 1)
                self.assertEqual(self.note("b")["failures"], {})
                for name in "ab":
                    await self.rooms.turn_off(name)
                await self.each_tab("")

    async def test_two_around_the_same_and_the_outer_one_goes(self):
        """What the other one put there stays, and Steam's games in it."""
        around = (
            "if (!one.%(name)s) { one.%(name)s = 1; const Mine%(name)s = ({ children }) => h(React.Fragment, null, children,"
            " h('u', null, '[%(name)s]')); one.content = h(Mine%(name)s, null, one.content); }"
        )
        await self.turn_on(
            **{n: own_parts.put(n, LIBRARY, INTO % (around % {"name": n})) for n in "ac"},
            b=every.sign("b", LIBRARY),
        )
        await self.go("/library/tab/Installed")
        await self.each_tab("[a][c][b]")
        await self.rooms.turn_off("c")
        await self.each_tab("[a][b]")
        await self.rooms.turn_off("a")
        await self.each_tab("[b]")


if __name__ == "__main__":
    unittest.main()
