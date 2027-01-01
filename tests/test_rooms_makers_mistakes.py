"""Ordinary mistakes of a maker, one after another: Steam's page stays from the first time, the right plugin is counted, a
plugin that works stays, and Steam's error reporter hears nothing. On the stand-in for Steam, in a real browser."""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import steam_standin  # noqa: E402
import test_rooms_every_page as every  # noqa: E402
import test_rooms_menu as menu  # noqa: E402
import test_rooms_own_parts as own_parts  # noqa: E402

HOME, GAME, MEDALS, BUTTONS = every.HOME, own_parts.GAME, every.MEDALS, every.BUTTONS
AT = {
    HOME: ("/library/home", "home"),
    GAME: ("/library/app/700101", "Play  Notes"),
    MEDALS: ("/library/app/700102/achievements", "medals of 700102"),
    BUTTONS: ("/app/700102/buttons", " buttons"),
}
ONE = "const One = ({ children }) => { fails(); return children ?? null; };"
CALM = "const One = ({ children }) => children ?? null;"
RF = "const rf = own.renderFunc;"


def deep(how):
    """In what Steam's page of home has drawn: `drawn` is its outermost element."""
    return (
        "D.afterPatch(it, 'type', D.createReactTreePatcher([page => page], (_, drawn) => { %s; return drawn; }));"
        % how
    )


def news(how):
    """`row` is a part of Steam's deep inside of it, a class."""
    return deep("const row = D.findInReactTree(drawn, x => x?.type?.name === 'News'); " + how)


def tool(how):
    """While the plugin's change is made, in Steam's own drawing."""
    return "D.afterPatch(it, 'type', (_, drawn) => { %s; return drawn; });" % how


LATE = (
    "const [n, s] = React.useState(0); React.useEffect(() => void setTimeout(() => s(1), 60), []);"
)
UNMOUNT = "class C extends React.Component { componentWillUnmount() { fails(); } render() { return %s; } } "
# Each fails at every opening, and is out after three.
OUT = {
    "renderFunc: an element of its own": (
        GAME,
        ONE + RF + "it.props.renderFunc = (...a) => h(One, null, rf(...a))",
    ),
    "renderFunc: fails": (
        GAME,
        RF + "it.props.renderFunc = (...a) => { fails(); return rf(...a); }",
    ),
    "renderFunc: async": (GAME, RF + "it.props.renderFunc = async (...a) => rf(...a)"),
    "renderFunc: an effect": (
        GAME,
        RF
        + "it.props.renderFunc = (...a) => { React.useEffect(() => fails(), []); return rf(...a); }",
    ),
    "around Steam's content": (
        HOME,
        ONE + deep("drawn.props.children = h(One, null, drawn.props.children)"),
    ),
    "around it, and one more of its own between": (
        HOME,
        ONE
        + "const Two = ({ children }) => children; "
        + deep("drawn.props.children = h(Two, null, h(One, null, drawn.props.children))"),
    ),
    "around it, given as something else": (
        HOME,
        "const One = ({ was }) => { fails(); return was; };"
        + deep("drawn.props.children = h(One, { was: drawn.props.children })"),
    ),
    "around it, given as nothing": (
        HOME,
        deep(
            "const was = drawn.props.children; drawn.props.children = h(() => { fails(); return was; })"
        ),
    ),
    "around the page, with a badge beside it": (
        HOME,
        ONE
        + "D.afterPatch(it, 'type', (_, drawn) => h(React.Fragment, null, h('u', null, ''), h(One, null, drawn)))",
    ),
    "in the place of a part: fails": (
        HOME,
        news("const o = row.type; row.type = p => { fails(); return h(o, p); }"),
    ),
    "in the place of a part: async": (
        HOME,
        news("const o = row.type; row.type = async p => h(o, p)"),
    ),
    "in the place of a part: fails later": (
        HOME,
        news(
            "const o = row.type; row.type = p => { " + LATE + " if (n) fails(); return h(o, p); }"
        ),
    ),
    "in the place of a part: an effect": (
        HOME,
        news(
            "const o = row.type; row.type = p => { React.useEffect(() => fails(), []); return h(o, p); }"
        ),
    ),
    "in the place of a part: a class that fails when it is there": (
        HOME,
        news(
            "const o = row.type; row.type = class extends React.Component { componentDidMount() { fails(); } render() { return h(o); } }"
        ),
    ),
    "in the place of a part: memo of Steam's React": (
        HOME,
        news(
            "const o = row.type; row.type = parent.steam.React.memo(p => { fails(); return h(o, p); })"
        ),
    ),
    "a class's render: async": (
        HOME,
        news("D.afterPatch(row.type.prototype, 'render', async (_, out) => out)"),
    ),
    "a class's render: an object": (
        HOME,
        news("D.afterPatch(row.type.prototype, 'render', () => ({ made: 'up' }))"),
    ),
    "a class's render: an object deep in it": (
        HOME,
        news(
            "D.afterPatch(row.type.prototype, 'render', (_, out) => { out.props.children = { made: 'up' }; })"
        ),
    ),
    "a class's render: fails in the middle": (
        HOME,
        news(
            "D.afterPatch(row.type.prototype, 'render', (_, out) => { out.props.children = { made: 'up' }; fails(); })"
        ),
    ),
    "a class's render: its own part fails": (
        HOME,
        ONE + news("D.afterPatch(row.type.prototype, 'render', (_, out) => h(One, null, out))"),
    ),
    "a part's render: an object": (
        HOME,
        deep(
            "const row = D.findInReactTree(drawn, x => x?.type?.render); D.afterPatch(row.type, 'render', () => ({ made: 'up' }))"
        ),
    ),
    "an effect": (HOME, tool("React.useEffect(() => fails(), [])")),
    "a layout effect": (HOME, tool("React.useLayoutEffect(() => fails(), [])")),
    "an effect, later": (HOME, tool(LATE + " React.useEffect(() => { if (n) fails(); }, [n])")),
    "an effect of its own function": (
        HOME,
        "it.type = p => { React.useEffect(() => fails(), []); return h(was, p); }",
    ),
    "an effect of its own part": (
        HOME,
        "const One = () => { React.useEffect(() => fails(), []); return null; };"
        " D.afterPatch(it, 'type', (_, drawn) => h(React.Fragment, null, drawn, h(One)))",
    ),
    "a layout effect without end": (
        HOME,
        "it.type = p => { const [n, s] = React.useState(0); React.useLayoutEffect(() => { if (steam.angry) s(n + 1); }); return h(was, p); }",
    ),
    "a layout effect without end, in its own part": (
        HOME,
        "const One = ({ children }) => { const [n, s] = React.useState(0); React.useLayoutEffect(() => { if (steam.angry) s(n + 1); });"
        " return children; }; props.children = h(One, null, h(was, own))",
    ),
    "waits in a change, for ever": (
        HOME,
        "it.type = p => { if (steam.angry) React.use(new Promise(() => {})); return h(was, p); }",
    ),
    "a page whose content is a function: fails": (
        MEDALS,
        "it.type = p => { fails(); return h(was, p); }",
    ),
    "a page whose content is a function: an element": (
        MEDALS,
        ONE + "props.children = h(One, null, h(was, own))",
    ),
    "a page of several things": (BUTTONS, "it.type = p => { fails(); return h(was, p); }"),
}
# The same, but what fails is a part of Steam's, or one that React itself refuses to draw on. Its reporter hears of it first.
OUT_AND_HEARD = {
    "Steam's part without its properties": (HOME, news("row.props = null")),
    "sets its state while it is drawn": (
        HOME,
        "it.type = p => { const [n, s] = React.useState(0); if (steam.angry) s(n + 1); return h(was, p); }",
    ),
}
# These fail when the page closes. Nothing of the page is lost by it, so they are counted, and the plugin stays.
COUNTED = {
    "a class in the place of the page": (HOME, UNMOUNT % "h(was, own)" + "it.type = C"),
    "a class in the place of a part": (
        HOME,
        news("const o = row.type; " + UNMOUNT % "h(o)" + "row.type = C"),
    ),
    "a class around the page": (
        HOME,
        UNMOUNT % "this.props.children" + "props.children = h(C, null, h(was, own))",
    ),
    "the end of an effect": (HOME, tool("React.useEffect(() => () => fails(), [])")),
    "a ref on Steam's element": (HOME, deep("drawn.props.ref = el => { el.tabIndex = 0; }")),
    "a ref on one further in": (
        HOME,
        deep("drawn.props.children.props.ref = el => { el.tabIndex = 0; }"),
    ),
    "a ref on a part of Steam's that is a class": (
        HOME,
        news("row.props = { ...row.props, ref: el => { el.x = 1; } }"),
    ),
}
# No mistakes at all: the plugin stays, and nobody is counted.
WORKS = {
    "around a page whose content is a function": (
        MEDALS,
        CALM + "props.children = h(One, null, h(was, own))",
    ),
    "around it, without its properties": (MEDALS, CALM + "props.children = h(One, null, h(was))"),
    "a box around that page": (MEDALS, "props.children = h('div', null, it)"),
    "around a page of several things": (
        BUTTONS,
        CALM + "props.children = h(One, null, h(was, own))",
    ),
    "around home": (HOME, CALM + "props.children = h(One, null, h(was, own))"),
    "a change before a class's render that answers something": (
        HOME,
        news("D.beforePatch(row.type.prototype, 'render', () => ({ made: 'up' }))"),
    ),
    "a box around a game's page": (GAME, "props.children = h('div', null, it)"),
    "another key at every drawing": (
        HOME,
        "props.children = { ...it, key: String(Math.random()) }",
    ),
    "changes the entry later": (
        HOME,
        "setTimeout(() => { it.type = undefined; it.props = null; props.children = null; }, 100)",
    ),
    "waits for ever around the page": (
        HOME,
        "const One = ({ children }) => { if (steam.angry) React.use(new Promise(() => {})); return children; }; props.children = h(One, null, h(was, own))",
    ),
    "waits for ever around Steam's content": (
        HOME,
        "const never = new Promise(() => {}); const One = ({ children }) => { React.use(never); return children; };"
        + deep("drawn.props.children = h(One, null, drawn.props.children)"),
    ),
    "waits for ever and was given the page otherwise": (
        HOME,
        "const never = new Promise(() => {}); const One = ({ was }) => { React.use(never); return was; };"
        " D.afterPatch(it, 'type', (_, drawn) => h(One, { was: drawn }))",
    ),
    "a ref that works": (HOME, deep("drawn.props.ref = el => { steam.held = !!el; }")),
}


class Mistakes(own_parts.OwnParts):
    """Each beside another plugin, turned on before it or after it."""

    AT = AT
    # Not again what the other file has.
    test_each_way_leaves_steams_page_and_is_counted = None
    test_one_that_works_stays_as_it_is = None
    test_steams_part_with_properties_that_it_cannot_use = None

    spoilt = False

    async def another_steam(self):
        await self.rooms.close()
        self.steam = await asyncio.to_thread(steam_standin.StandIn().__enter__)
        self.addCleanup(self.steam.__exit__)
        self.rooms = self.framey()
        await self.ask("steam.lists = []; steam.anew = {}; 1")

    async def counts(self, name, n):
        end = asyncio.get_running_loop().time() + 8
        while (now := await self.failures(name)) != n:
            self.assertLess(
                asyncio.get_running_loop().time(), end, "%s: %d, not %d" % (name, now, n)
            )
            await asyncio.sleep(0.05)

    async def each(self, ways, check, orders=("ab",)):
        for what, (path, how) in ways.items():
            for order in orders:
                with self.subTest(what, order=order):
                    if self.spoilt:
                        await self.another_steam()
                    self.spoilt = True  # Until all of this has gone well: what one breaks may not count for the next.
                    codes = {"a": own_parts.put("a", path, how), "b": every.sign("b", path)}
                    await self.ask("steam.angry = true; 1")
                    await self.turn_on(**{name: codes[name] for name in order})
                    await check(path, AT[path][1] + "[b]")
                    self.assertEqual(self.note("b")["failures"], {}, "the other one is counted")
                    self.assertEqual(await self.ask("steam.heard"), [])
                    if ways is not OUT_AND_HEARD:
                        self.assertEqual(await self.ask("steam.reports"), [], "Valve was told")
                    await self.go("/chat")
                    for name in "ab":
                        await self.rooms.turn_off(name)
                    await self.ask("steam.reports.length = steam.heard.length = 0; 1")
                    self.spoilt = False
        await self.go("/chat")
        await self.nothing_left()

    async def fails_and_is_out(self, path, text):
        for n in (1, 2, 3):
            await self.open_and_see(path, text)
            await self.counts("a", n)
            await self.shows(text)
        await self.sees("a", lambda it: it["why"] == "kept failing")
        await self.open_and_see(path, text)
        await self.look()
        self.assertEqual(await self.failures("a"), 3, "it is left out now")

    async def test_what_fails_when_the_page_opens(self):
        await self.each(OUT, self.fails_and_is_out)

    async def test_what_fails_in_an_effect_when_the_other_came_first(self):
        ways = {
            what: it
            for what, it in OUT.items()
            if what.startswith(("an effect", "a layout effect", "renderFunc: an effect"))
        }  # Those deeper in the page do not find their place behind the other's sign.
        self.assertEqual(len(ways), 8)
        await self.each(ways, self.fails_and_is_out, ("ba",))

    async def test_what_react_sees_first(self):
        await self.each(OUT_AND_HEARD, self.fails_and_is_out)

    async def test_what_fails_when_the_page_closes(self):
        async def check(path, text):
            for n in range(5):
                await self.open_and_see(path, text)
                await self.counts("a", n)
            self.assertEqual(self.note("a")["why"], "")

        await self.each(COUNTED, check)

    async def test_what_is_no_mistake(self):
        async def check(path, text):
            for _ in range(4):
                await self.open_and_see(path, text)
            await asyncio.sleep(0.15)  # Nothing is to come here, so there is no sign to wait for.
            self.assertEqual(await self.ask("steam.text()"), text)
            self.assertEqual(await self.failures("a"), 0)

        await self.each(WORKS, check)

    async def test_an_effect_that_fails_again_and_again_counts_once_for_an_opening(self):
        """And nothing of the page begins anew for it: what was drawn is right."""
        code = own_parts.put("a", HOME, tool("React.useEffect(() => fails())"))
        await self.ask("steam.angry = true; 1")
        await self.turn_on(a=code, b=every.sign("b", HOME))
        await self.open_and_see(HOME, "home[b]")
        await self.counts("a", 1)
        begun = await self.ask("steam.anew.home")
        for _ in range(4):
            await self.ask("steam.redrawHome(); 1")
        await self.shows("home[b]")
        self.assertEqual((await self.failures("a"), await self.ask("steam.anew.home")), (1, begun))

    async def test_a_part_put_into_itself(self):
        """Without an end, React would go round in there, and everybody's plugins with it."""
        for how in (
            "drawn.props.children = h('div', null, drawn)",
            "drawn.props.children = [drawn.props.children, drawn]",
            "drawn.props.children = h(({ children }) => children, null, drawn)",
            "const row = D.findInReactTree(drawn, x => x?.type?.name === 'News'); row.props = { children: drawn }",
        ):
            with self.subTest(how):
                await self.turn_on(a=own_parts.put("a", HOME, deep(how)), b=every.sign("b", HOME))
                await self.fails_and_is_out(HOME, "home[b]")
                self.assertEqual((self.off("b"), self.note("b")["failures"]), (None, {}))
                await self.go("/chat")
                for name in "ab":
                    await self.rooms.turn_off(name)
        await self.nothing_left()


def inner(name, first="", kind=""):
    """The line of test_rooms_menu.py, with something before it in the change of the class that draws the menu."""
    code = menu.line(name)
    old = 'D.afterPatch(box.type.prototype, "render", (_, drawn) => {'
    assert old in code
    return code.replace(old, old.replace("(_, drawn)", kind + "(_, drawn)") + first)


class Menu(menu.Menus):
    """The same in the menu of a game."""

    for name in [name for name in dir(menu.Menus) if name.startswith("test_")]:
        locals()[name] = None
    del name

    async def test_what_a_change_of_the_menus_own_class_does_wrong(self):
        for what, code, lines, counted in (
            ("async", inner("a", kind="async "), "", True),
            ("an object", inner("a", "return { made: 'up' };"), "", True),
            ("fails", inner("a", "throw new Error('made up');"), "", True),
            ("a ref on Steam's box", inner("a", "drawn.props.ref = el => { el.tabIndex = 0; };"), "[a %d] ", False),
        ):  # fmt: skip
            with self.subTest(what):
                self.assertEqual(await self.on("a", code), {"on": True})
                self.assertEqual(await self.on("b", menu.line("b")), {"on": True})
                for n in range(4):
                    await self.ask("steam.openMenu(%d); 1" % (n % 2))
                    game = 700101 + n % 2
                    here = lines % game if lines else ""
                    now = await self.settled()
                    self.assertIn(
                        now,
                        {
                            "Play Collect Manage %s[b %d] Properties" % (mine, game)
                            for mine in (here, "[a %d] " % game)
                        },
                    )
                await self.look()
                self.assertEqual(self.note("b")["failures"], {})
                failures = self.note("a")["failures"]
                self.assertTrue(failures, "nobody is counted")
                self.assertEqual("call" in failures, counted)
                self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])
                for name in "ab":
                    await self.rooms.turn_off(name)
                await self.ask("steam.openMenu(); 1")
                await self.shows("Play Collect Manage Properties")
                self.assertEqual(await self.ask("steam.ownMenus()"), True)

    async def settled(self):
        """What the menu shows once it has shown the same three times."""
        before, times = None, 0
        while times < 3:
            await asyncio.sleep(0.05)
            now = await self.ask("steam.menu()")
            before, times = now, times + 1 if now == before else 0
        return before


if __name__ == "__main__":
    unittest.main()
