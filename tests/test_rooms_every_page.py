"""Plugins that change Steam's other pages: home, the library, search, settings and what else stands in Steam's lists.
On the stand-in for Steam, in a real browser. Every plugin here is made up, and finds its place as the known ones do."""

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

HEAD = rooms_case.PAGES_HEAD
HOME, LIBRARY, SEARCH, SETTINGS = "/library/home", "/library", "/search", "/settings"
MEDALS, BUTTONS = "/library/app/:appid/achievements", "/app/:appid/buttons"
# Puts a sign behind what Steam draws on a page.
SIGN = """
const Sign%(n)d = () => { %(inside)s; return h("u", null, "[%(name)s]"); };
const patch%(n)d = routerHook.addPatch(%(path)s, props => {
    D.afterPatch(props.children, "type", (args, drawn) => {
        steam.%(name)s = (steam.%(name)s || 0) + 1;
        %(change)s;
        return h(React.Fragment, null, drawn, h(Sign%(n)d));
    });
    return props;
});
"""
END = """
export default () => ({ onDismount() { %s said.push("bye %s"); } });
"""


def sign(name, *paths, change="", inside=""):
    parts = [
        SIGN % {"n": n, "name": name, "path": json.dumps(path), "change": change, "inside": inside}
        for n, path in enumerate(paths)
    ]
    ends = "".join(
        "routerHook.removePatch(%s, patch%d);" % (json.dumps(p), n) for n, p in enumerate(paths)
    )
    return HEAD % {"name": name} + "".join(parts) + END % (ends, name)


def between(name):
    """Goes through the page's function and the part that remembers, and puts its sign behind Steam's row of games."""
    return (
        HEAD
        + """
const patch = routerHook.addPatch("/library/home", props => {
    D.afterPatch(props.children, "type", D.createReactTreePatcher([page => page], (_, drawn) => {
        const row = D.findInReactTree(drawn, x => x?.props?.children?.[0]?.props?.children?.props?.showBackground);
        row.props.children.splice(1, 0, h("u", { key: "%(name)s" }, "[%(name)s]"));
        return drawn;
    }));
    return props;
});
export default () => ({ onDismount() { routerHook.removePatch("/library/home", patch); } });
"""
    ) % {"name": name}


class Pages(rooms_case.GameCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.ask("steam.lists = []; 1")
        await self.go(SETTINGS)
        await self.ask("steam.anew = {}; 1")

    async def turn_on(self, **codes):
        for name, code in codes.items():
            self.assertEqual(await self.on(name, code), {"on": True})
        for name in codes:
            await self.sees(name, lambda it: it["pages"]["changes"] or it["pages"]["lacks"])

    async def sees(self, name, true):
        """Until what the host says of this plugin's room is so."""
        end = asyncio.get_running_loop().time() + 30
        while True:
            await self.look()
            if true(self.note(name)):
                return
            self.assertLess(asyncio.get_running_loop().time(), end, self.note(name))
            await asyncio.sleep(0.05)

    async def steam_says(self, code, what):
        """The same for Steam's page."""
        end = asyncio.get_running_loop().time() + 30
        while (now := await self.ask(code)) != what:
            self.assertLess(asyncio.get_running_loop().time(), end, "%s is %r" % (code, now))
            await asyncio.sleep(0.05)

    async def nothing_left(self):
        """Steam has its own again, in every list that it ever made, and heard no mistake of anybody's."""
        await self.steam_says("[steam.strange(), steam.listeners()]", [0, 1])
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])


class EveryPage(Pages):
    async def test_each_page_that_steam_has(self):
        pages = {
            HOME: ("/library/home", "home"),
            LIBRARY: ("/library/tab/Installed", "All Here* 3 games"),
            SEARCH: ("/search", "Games* found"),
            SETTINGS: ("/settings", "settings"),
            MEDALS: ("/library/app/700102/achievements", "medals of 700102"),
            BUTTONS: ("/app/700102/buttons", " buttons"),
            "/apprunning": ("/apprunning", "a game runs"),
            "/keyboard": ("/keyboard", "keys"),
        }
        for at, text in pages.values():
            await self.go(at)
            await self.shows(text)
        await self.go("/chat")
        await self.turn_on(a=sign("a", *pages))
        for at, text in pages.values():
            with self.subTest(at):
                await self.go(at)
                await self.shows(text + "[a]")
        await self.look()
        self.assertEqual(self.note("a")["missing"], [])
        await self.go("/chat")
        await self.rooms.turn_off("a")
        for at, text in pages.values():
            await self.go(at)
            await self.shows(text)
        await self.nothing_left()

    async def test_redraws_and_going_away_while_the_page_is_open(self):
        """With plugins that put something between Steam's own parts, as the known ones do."""
        await self.turn_on(a=between("a"), b=between("b"))
        await self.go(HOME)
        await self.shows("home[b][a]")
        for _ in range(5):
            await self.ask("steam.redrawHome(); 1")
        await self.shows("home[b][a]")
        await self.rooms.turn_off("a")
        await self.shows("home[b]")
        await self.rooms.turn_off("b")
        await self.shows("home")
        self.assertEqual(await self.ask("steam.anew.home"), 1, "the open page began anew")
        await self.go(SETTINGS)
        await self.shows("settings")
        await self.nothing_left()

    async def test_what_plugins_read_from_decky_itself(self):
        """TabMaster looks there for its own earlier change of the library, and whether another plugin is still coming."""
        await self.on(
            "a",
            HEAD % {"name": "a"}
            + """
const mine = () => [...DeckyPluginLoader.routerHook.routerState._routePatches.get("/library") ?? []].length;
const one = props => props, counts = [mine()];
routerHook.addPatch("/library", one); counts.push(mine());
routerHook.removePatch("/library", one); counts.push(mine());
said.push([counts, DeckyPluginLoader.pluginReloadQueue.length, DeckyPluginLoader.plugins.map(it => it.name)]);
export default () => ({});""",
        )
        self.assertEqual(await self.ask("steam.said"), [[[0, 1, 0], 0, ["a"]]])

    async def test_one_page_alone_costs_the_others_nothing(self):
        await self.turn_on(a=sign("a", SEARCH))
        self.assertEqual(await self.ask("steam.strange()"), 1)
        await self.go(HOME)
        await self.shows("home")
        await self.ask("steam.bar.renew(); 1")
        self.assertEqual(await self.ask("steam.a || 0"), 0)

    async def test_mistakes_stay_alone_and_with_one_page(self):
        """In what a plugin does to the page, and in what it puts there. The other plugin and the page stay."""
        for more in (
            {"change": "throw new Error('made up')"},
            {"inside": "throw new Error('made up')"},
        ):
            with self.subTest(more):
                await self.turn_on(a=sign("a", HOME, **more), b=sign("b", HOME, LIBRARY))
                await self.go(HOME)
                await self.shows("home[b]")
                await self.go("/library/tab/Installed")
                await self.shows("All Here* 3 games[b]")
                self.assertEqual(await self.ask("steam.heard"), [])
                await self.go(SETTINGS)
                for name in "ab":
                    await self.rooms.turn_off(name)

    async def test_a_page_that_is_not_there(self):
        """And one at whose address Steam draws nothing. Both are named, and the rest of the plugin works."""
        await self.turn_on(a=sign("a", "/news/of/tomorrow", "/chat", "/", HOME))
        await self.go(HOME)
        await self.shows("home[a]")
        await self.look()
        self.assertEqual(
            sorted(self.note("a")["missing"]),
            ["Steam's page /", "Steam's page /chat", "Steam's page /news/of/tomorrow"],
        )
        self.assertEqual(
            self.note("a")["pages"],
            {"changes": [HOME], "lacks": ["/news/of/tomorrow", "/chat", "/"]},
        )
        for _ in range(100):  # For the plugin's page in Framey.
            if said := self.rooms.changes("a"):
                break
            await asyncio.sleep(0.05)
        self.assertEqual(said, {"changes": ["home"], "lacks": ["/news/of/tomorrow", "/chat", "/"]})
        await self.rooms.turn_off("a")
        self.assertIsNone(self.rooms.changes("a"))
        await self.go("/chat")
        await self.shows("")

    async def test_a_part_deep_inside_as_the_library_has_it(self):
        """The way of the known plugins: through the page's function, the part that remembers, to the list of tabs."""
        code = (
            HEAD % {"name": "a"}
            + """
const patch = routerHook.addPatch("/library", props => {
    D.afterPatch(props.children, "type", (_, page) => {
        D.afterPatch(page, "type", (_, library) => {
            D.wrapReactType(library);
            D.afterPatch(library.type, "type", (_, drawn) => {
                const it = D.findInReactTree(drawn, x => x?.tabs && x?.activeTab);
                it.tabs = [...it.tabs, { id: "mine", title: "Mine", content: h("u", null, "my games") }];
                if (library.props.tab === "mine") it.activeTab = "mine";
                return drawn;
            });
            return library;
        });
        return page;
    });
    return props;
});
export default () => ({ onDismount() { routerHook.removePatch("/library", patch); } });
"""
        )
        await self.turn_on(a=code)
        await self.go("/library/tab/AllGames")
        await self.shows("All* Here Mine 3 games")
        await self.go("/library/tab/mine")
        await self.shows("All Here Mine* my games")
        await self.ask("steam.redrawLibrary(); 1")
        await self.shows("All Here Mine* my games")
        await self.rooms.turn_off("a")
        await self.shows("All* Here 3 games")
        await self.nothing_left_of_a_page_that_is_open()

    async def nothing_left_of_a_page_that_is_open(self):
        await self.go(SETTINGS)
        await self.shows("settings")
        await self.nothing_left()

    async def test_steam_makes_its_window_anew(self):
        """Then its lists are others, and nobody told Framey."""
        await self.turn_on(a=sign("a", HOME))
        await self.go(HOME)
        await self.shows("home[a]")
        await self.ask("steam.anewWindow(); 1")
        await self.go(SETTINGS)
        await self.steam_says("steam.strangeNow()", True)
        await self.go(HOME)
        await self.shows("home[a]")

    async def test_a_mistake_of_steams_own_counts_for_no_plugin(self):
        """Steam's part fails, and works when it is drawn once more. The plugin did nothing."""
        await self.turn_on(a=sign("a", SETTINGS))
        for day in range(1, 7):  # More often than a plugin may fail.
            await self.go(HOME)
            await self.ask("steam.badDays = 1")
            await self.go(SETTINGS)
            await self.steam_says("[steam.badDays, steam.mended]", [0, day])
        await self.look()
        self.assertEqual((self.note("a")["failures"], self.note("a")["why"]), ({}, ""))
        await self.go(HOME)
        await self.go(SETTINGS)
        await self.shows("settings[a]")

    async def test_a_page_of_steams_that_failed(self):
        """Steam then has no list of pages at all for a while. It comes back in a new one, and so do the changes."""
        await self.turn_on(a=sign("a", HOME))
        await self.go(HOME)
        await self.shows("home[a]")
        for _ in range(5):  # However often it happens.
            await self.ask("steam.breakDown(); 1")
            await self.go(SETTINGS)
            await self.sees(
                "a", lambda it: not it["pages"]["changes"]
            )  # Framey has let go of the old lists.
            await self.ask("steam.mend(); 1")
            await self.go("/chat")
            await self.sees("a", lambda it: it["pages"]["changes"])
        await self.go(HOME)
        await self.shows("home[a]")
        await self.look()
        self.assertEqual(self.note("a")["missing"], [])

    async def test_turned_on_while_steam_shows_no_page(self):
        await self.ask("steam.breakDown(); 1")
        self.assertEqual(await self.on("a", sign("a", HOME)), {"on": True})
        await self.sees(
            "a", lambda it: it["missing"]
        )  # Framey has looked for the last time, for now.
        await self.ask("steam.mend(); 1")
        await self.go(SETTINGS)
        await self.sees("a", lambda it: it["pages"]["changes"])
        await self.go(HOME)
        await self.shows("home[a]")


if __name__ == "__main__":
    unittest.main()
