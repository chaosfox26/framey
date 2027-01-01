"""Plugins that add a line to the menu of a game, and those that change a page in the harder ways: with hooks of their
own, or by calling the part they have just replaced. On the stand-in for Steam, in a real browser; every plugin is made up."""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402
import steam_standin  # noqa: E402

HEAD = rooms_case.PAGES_HEAD
# The known plugins find Steam's class in one of these two ways, and add their line on both ways that the menu is drawn.
FINDS = (
    "D.findVar(v => v?.prototype?.AddToNewCollection && v?.prototype?.AddToFavorites && v?.prototype?.BuildManageSubmenu)",
    "D.fakeRenderComponent(Object.values(D.findModuleByExport(e => e?.toString?.()?.includes('().LibraryContextMenu')))"
    ".find(e => e?.toString?.().includes('createElement') && e.toString().includes('navigator:'))).type",
)


PLAIN = 'h("li", null, "[%s " + app + "] ")'
# As the known plugins write it: with the line that Decky has for menus.
ITEM = 'h(D.MenuItem, { onSelected: () => { said.push("%s " + app); if (steam.angry) throw new Error("made up"); } }, "[%s " + app + "]")'


def line(name, finds=FINDS[0], inside="", drawn=PLAIN):
    return (
        HEAD
        + """
const Menu = %(finds)s;
const Mine = ({ app }) => { %(inside)s; return %(drawn)s; };
const appOf = parts => D.findInTree(parts, x => x?.app?.appid, { walkable: ["props", "children"] })?.app.appid ?? "?";
const add = (parts, app = appOf(parts)) => {
    const old = parts.findIndex(it => it?.key === "%(name)s");
    if (old >= 0) parts.splice(old, 1);
    parts.splice(-1, 0, h(Mine, { key: "%(name)s", app }));
};
let inner = null;
const outer = D.afterPatch(Menu.prototype, "render", (_, menu) => {
    if (inner) add(menu.props.children);
    else inner = D.afterPatch(menu, "type", (_, box) => {
        D.afterPatch(box.type.prototype, "render", (_, drawn) => {
            const parts = drawn.props.children;
            if (Array.isArray(parts) && parts.length > 3) add(parts);
            return drawn;
        });
        return box;
    });
    return menu;
});
export default () => ({ onDismount() { outer.unpatch(); inner?.unpatch(); said.push("bye %(name)s"); } });
"""
    ) % {"name": name, "finds": finds, "inside": inside, "drawn": drawn.replace("%s", name)}


class Menus(rooms_case.GameCase):
    async def shows(self, text):
        end = asyncio.get_running_loop().time() + 6
        while (now := await self.ask("steam.menu()")) != text:
            self.assertLess(asyncio.get_running_loop().time(), end, "the menu shows %r" % now)
            await asyncio.sleep(0.05)

    async def test_two_plugins_add_a_line_and_each_goes_alone(self):
        await self.ask("steam.openMenu(); 1")
        await self.shows("Play Collect Manage Properties")
        for name, finds in zip("ab", FINDS, strict=True):
            self.assertEqual(await self.on(name, line(name, finds)), {"on": True})
        for game in (0, 1, 0):
            await self.ask("steam.openMenu(%d); 1" % game)
            await self.shows(
                "Play Collect Manage [a 70010%d] [b 70010%d] Properties" % (game + 1, game + 1)
            )
        await self.ask("steam.redrawMenu(); 1")
        await self.shows("Play Collect Manage [a 700101] [b 700101] Properties")
        await self.ask("steam.openOther(); 1")
        await self.shows("Sort")
        await self.look()
        self.assertEqual([self.note("a")["missing"], self.note("a")["menu"]], [[], True])
        await self.ask("steam.openMenu(); 1")
        begun = await self.ask("steam.menuBegun")
        await self.rooms.turn_off("a")
        await self.shows("Play Collect Manage [b 700101] Properties")
        await self.rooms.turn_off("b")
        await self.shows("Play Collect Manage Properties")
        self.assertEqual(await self.ask("steam.menuBegun"), begun, "the open menu began anew")
        self.assertEqual(await self.ask("steam.ownMenus()"), True)
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    async def test_a_line_of_deckys_is_one_of_steams_own_there(self):
        self.assertEqual(await self.on("a", line("a", drawn=ITEM)), {"on": True})
        await self.ask("steam.openMenu(); 1")
        await self.shows("Play Collect Manage [a 700101] Properties")
        await self.ask("steam.openMenu(1); 1")
        await self.shows("Play Collect Manage [a 700102] Properties")
        await self.ask("steam.openMenu(); 1")
        await self.shows("Play Collect Manage [a 700101] Properties")
        await self.ask("steam.pressMenu('[a 700101]'); 1")
        self.assertEqual(await self.ask("steam.said"), ["a 700101"])
        await self.ask("steam.angry = true; steam.pressMenu('[a 700101]'); 1")
        await self.look()
        self.assertEqual(
            (self.note("a")["missing"], self.note("a")["failures"]), ([], {"handler": 1})
        )
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    async def test_a_line_that_cannot_be_drawn_vanishes_alone(self):
        self.assertEqual(
            await self.on("a", line("a", inside="throw new Error('made up')")), {"on": True}
        )
        self.assertEqual(await self.on("b", line("b")), {"on": True})
        await self.ask("steam.openMenu(); 1")
        await self.shows("Play Collect Manage [b 700101] Properties")
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_steam_whose_menus_cannot_be_changed(self):
        """Then the class is there, so that the plugin starts, and the report says what it does not get."""
        other = await asyncio.to_thread(steam_standin.StandIn("no menus").__enter__)
        self.addCleanup(other.__exit__)
        self.steam = other
        self.rooms = self.framey()
        self.assertEqual(await self.on("a", line("a")), {"on": True})
        await self.look()
        self.assertIn("the menu of a game", " ".join(self.note("a")["missing"]))

        self.assertFalse(self.note("a")["menu"])

    async def late(self, *names):
        """As after a restart of the headset: Framey opens the rooms while Steam's own window is not there yet."""
        other = await asyncio.to_thread(steam_standin.StandIn("slow start").__enter__)
        self.addCleanup(other.__exit__)
        self.steam = other
        self.rooms = self.framey()
        for name in names:
            code = line(name).replace("({ onDismount", "({ content: 'its page', onDismount")
            self.assertEqual(await self.on(name, code), {"on": True})

    async def noted_missing(self, name, there):
        end = asyncio.get_running_loop().time() + 20
        while True:
            await self.look()
            note = self.note(name)
            missing = any("the menu of a game" in it for it in note["missing"])
            if missing is there and note["menu"] is not there:
                return
            self.assertLess(asyncio.get_running_loop().time(), end, note)
            await asyncio.sleep(0.05)

    async def words(self, name):
        return await self.ask(
            "(() => { const spot = document.createElement('div'); document.body.append(spot);"
            " __frameyRooms.show('%s', spot); return spot.textContent; })()" % name
        )

    async def test_the_line_comes_when_steams_window_comes_after_the_rooms(self):
        await self.late("a")
        await self.noted_missing("a", True)
        self.assertIn("the menu of a game", await self.words("a"))
        await self.ask("steam.start(); 1")
        await self.noted_missing("a", False)
        self.assertNotIn("the menu of a game", await self.words("a"))
        await self.ask("steam.openMenu(); 1")
        await self.shows("Play Collect Manage [a 700101] Properties")
        self.assertEqual(await self.on("b", line("b")), {"on": True})
        await self.ask("steam.openMenu(1); 1")
        await self.shows("Play Collect Manage [a 700102] [b 700102] Properties")
        for name in "ab":
            await self.rooms.turn_off(name)
        self.assertEqual(await self.ask("[steam.ownMenus(), steam.listeners()]"), [True, 1])

    async def test_nothing_waits_for_the_menu_once_the_plugin_is_gone(self):
        await self.late("a", "b")
        for name in "ab":
            await self.rooms.turn_off(name)
        await self.ask("steam.start(); 1")
        self.assertEqual(await self.on("c", line("c")), {"on": True})
        await self.noted_missing("c", False)
        await self.rooms.turn_off("c")
        self.assertEqual(await self.ask("[steam.ownMenus(), steam.listeners()]"), [True, 1])


HOOKS = """
let turns = 0;
const patch = routerHook.addPatch("/library", props => {
    D.afterPatch(props.children, "type", D.createReactTreePatcher([root => root], (_, page) => {
        const [mark] = React.useState(() => ++turns);
        React.useEffect(() => () => { said.push("closed " + mark); }, []);
        const kept = page.type.type;
        D.wrapReactType(page);
        D.replacePatch(page.type, "type", args => {
            const hooks = Object.values(React.__CLIENT_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE).find(x => x?.useEffect);
            const useMemo = hooks.useMemo;
            hooks.useMemo = (make, by) => useMemo(() => [...make(), { id: "%(name)s", title: "%(name)s", content: "" }], by);
            %(change)s;
            const drawn = kept(...args);
            hooks.useMemo = useMemo;
            return drawn;
        });
        return page;
    }));
    return props;
});
export default () => ({ onDismount() { routerHook.removePatch("/library", patch); } });
"""


class HarderWays(rooms_case.GameCase):
    """As the best known plugin for tabs in Steam's library does it."""

    def code(self, name, change=""):
        return HEAD % {"name": name} + HOOKS % {"name": name, "change": change}

    async def test_hooks_in_a_change_and_the_part_called_by_the_plugin(self):
        await self.ask("steam.lists = []; 1")
        for name in "ab":
            self.assertEqual(await self.on(name, self.code(name)), {"on": True})
        await self.ready()
        await self.go("/library/tab/Installed")
        await self.shows("All Here* a b 3 games")
        for _ in range(3):
            await self.ask("steam.redrawLibrary(); 1")
        await self.go("/library/tab/AllGames")
        await self.shows("All* Here a b 3 games")
        await self.rooms.turn_off("a")
        await self.shows("All* Here b 3 games")
        await self.look()
        self.assertEqual(self.note("b")["failures"], {})
        await self.rooms.turn_off("b")
        await self.shows("All* Here 3 games")
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    async def test_a_plugin_that_fails_with_steams_hooks_changed(self):
        self.assertEqual(
            await self.on("a", self.code("a", "throw new Error('made up')")), {"on": True}
        )
        await self.ready()
        await self.go("/library/tab/Installed")
        await self.shows("All Here* 3 games")
        await self.ask("steam.bar.open(true); 1")
        self.assertEqual(await self.ask("steam.strangeHooks()"), False)
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])


if __name__ == "__main__":
    unittest.main()
