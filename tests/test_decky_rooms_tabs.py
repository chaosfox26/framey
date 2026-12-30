"""Plugins with a tab in Steam's side menu: the card that a button on Steam's bar opens. On the stand-in for Steam, with
the real React, in a real browser. Every plugin here is made up."""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

HEAD = rooms_case.PAGES_HEAD.replace("{ routerHook }", "api").replace(".connect(2", ".connect(3")
TAB = (
    HEAD
    + """
const { tabsHook } = api;
function Inside() {
    const [n, more] = React.useState(0), seen = api.useQuickAccessVisible();
    steam.sees_%(name)s = seen;
    return h("button", { onClick: () => more(n + 1) }, "%(name)s pressed " + n);
}
tabsHook.add({ id: 41, title: "Title %(name)s", icon: h("i", null, "%(name)s"), content: h(Inside), %(more)s });
export default () => ({ onDismount() { %(bye)s said.push("bye %(name)s"); } });
"""
)


def tab(name, more="", bye="tabsHook.removeById(41);"):
    return TAB % {"name": name, "more": more, "bye": bye}


class Tabs(rooms_case.RoomsCase):
    async def bar(self, what):
        return await self.ask("steam.bar.%s ?? null" % what)

    async def has(self, what, value, seconds=8):
        end = asyncio.get_running_loop().time() + seconds
        while (now := await self.bar(what)) != value:
            self.assertLess(asyncio.get_running_loop().time(), end, "%s is %r" % (what, now))
            await asyncio.sleep(0.05)

    async def opened(self):
        """The card, once the plugins' tabs can be in it."""
        await self.bar("open(false)")
        await self.bar("open(true)")

    async def clean(self):
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    async def note(self, pid):
        rooms = (await self.ask("window.__frameyRooms.state()"))["rooms"]
        return next(room for room in rooms if room["id"] == pid)

    async def on_(self, pid, code):
        self.assertEqual(await self.on(pid, code), {"on": True})

    async def test_two_tabs_come_work_and_go_alone(self):
        await self.on_("a", tab("a"))
        await self.on_("b", tab("b", bye=""))
        await self.opened()
        await self.has("buttons()", "S* H a b")
        await self.bar("press('b')")
        await self.has("buttons()", "S H a b*")
        await self.has("shows()", "Title bb pressed 0")
        await self.bar("press('b pressed')")
        await self.has("shows()", "Title bb pressed 1")
        self.assertIs(await self.ask("steam.sees_b"), True)
        await self.rooms.turn_off("a")
        await self.has("buttons()", "S H b*")
        await self.has("shows()", "Title bb pressed 1")  # It goes on where it was.
        await self.rooms.turn_off("b")
        await self.has("buttons()", "S* H")
        await self.has("shows()", "Settingssettings of Steam")
        self.assertEqual(await self.bar("strange()"), 0)
        self.assertEqual(await self.ask("steam.said"), ["bye a", "bye b"])
        await self.clean()

    async def test_a_tab_that_is_not_looked_at_knows_it(self):
        await self.on_("a", tab("a"))
        await self.opened()
        await self.has("buttons()", "S* H a")
        await self.bar("press('a')")
        await self.has("shows()", "Title aa pressed 0")
        await self.bar("press('H')")
        await self.has("shows()", "Helphelp of Steam")
        self.assertIs(await self.ask("steam.sees_a"), False)

    async def test_it_comes_to_an_open_card_and_stays_when_steam_begins_anew(self):
        await self.opened()
        await self.on_("a", tab("a"))
        await asyncio.sleep(1)
        await self.has("buttons()", "S* H")  # The first tab of all comes with the next opening,
        await self.opened()
        await self.has("buttons()", "S* H a")
        await self.on_("b", tab("b"))
        await self.has("buttons()", "S* H a b")  # and every later one at once.
        await self.rooms.turn_off("b")
        await self.bar("press('a')")
        await self.has("buttons()", "S H a*")
        await self.bar("renew()")  # Steam makes its list anew.
        await self.has("buttons()", "S H a*")
        await self.bar("stands(false)")  # Steam takes its bar away for a while, and makes it anew.
        await asyncio.sleep(1)
        await self.bar("stands(true)")
        await asyncio.sleep(1.5)
        await self.opened()
        await self.has("buttons()", "S H a*")
        self.assertEqual((await self.note("a"))["missing"], [])
        await self.clean()

    async def test_a_steam_that_makes_its_list_anew_each_time_keeps_its_card(self):
        await self.ask("steam.tabsAnew = true")
        await self.on_("a", tab("a"))
        await self.opened()
        await asyncio.sleep(0.5)
        await self.has("buttons()", "S* H")
        await self.bar("press('H')")
        await self.has("shows()", "Helphelp of Steam")
        self.assertEqual((await self.note("a"))["missing"], ["Steam's side menu"])
        await self.clean()
        await self.ask("steam.tabsAnew = false")
        await self.opened()  # Another opening is another try.
        await self.has("buttons()", "S H* a")
        self.assertEqual((await self.note("a"))["missing"], [])
        await self.rooms.turn_off("a")
        await self.has("buttons()", "S H*")
        await self.clean()

    async def test_a_plugin_changes_its_own_tab_and_takes_it_away(self):
        code = tab("a", bye="") + (
            "steam.again = () => tabsHook.add({ id: 41, title: 'New', icon: 'n', content: 'new' });\n"
            "steam.away = () => tabsHook.removeById(41);"
        )
        await self.on_("a", code)
        await self.opened()
        await self.has("buttons()", "S* H a")
        await self.ask("steam.again(); 1")
        await self.has("buttons()", "S* H n")
        await self.bar("press('n')")
        await self.has("shows()", "Newnew")
        await self.ask("steam.away(); 1")
        await self.has("buttons()", "S* H")

    async def test_what_breaks_stays_out_and_hurts_nobody(self):
        """Its content, its title and its icon, each in the drawing of Steam's own card."""
        broken = "h(() => { throw new Error('made up'); })"
        await self.on_("b", tab("b"))
        for name, more in (
            ("content", "content: " + broken),
            ("title", "title: { no: 'part' }"),
            ("icon", "icon: " + broken),
        ):
            with self.subTest(name):
                await self.on_("a", tab("a", more))
                await self.ask("steam.bar.choose(4); 1")
                await self.opened()
                await self.has("buttons()", "S* H b " if name == "icon" else "S* H b a")
                await self.ask("steam.bar.choose('framey:a:41'); 1")
                await asyncio.sleep(0.3)
                await self.ask("steam.bar.choose('framey:b:41'); 1")
                await self.has("shows()", "Title bb pressed 0")
                self.assertTrue((await self.note("a"))["failures"], name)
                self.assertEqual((await self.note("b"))["failures"], {})
                await self.rooms.turn_off("a")
                await self.has("buttons()", "S H b*")
        await self.clean()

    async def test_a_change_to_one_of_steams_own_tabs(self):
        code = HEAD % {"name": "a"} + (
            "const change = api.tabsHook.addPatch(4, tab => ({ ...tab, title: h('b', null, 'Mine'), panel: h('div', null, tab.panel, ' and more') }));\n"
            "api.tabsHook.addPatch(6, () => { throw new Error('made up'); });\n"
            "steam.back = () => api.tabsHook.removePatch(4, change);\n"
            "export default () => ({});"
        )
        await self.on_("a", code)
        await self.opened()
        await self.has("shows()", "Minesettings of Steam and more")
        await self.has("buttons()", "S* H")
        await self.bar("press('H')")
        await self.has("shows()", "Helphelp of Steam")
        await self.ask("steam.back(); 1")
        await self.bar("press('S')")
        await self.has("shows()", "Settingssettings of Steam")
        self.assertEqual(await self.bar("strange()"), 0)
        await self.rooms.turn_off("a")
        await self.clean()

    async def test_nothing_is_left_after_framey(self):
        await self.on_("a", tab("a", bye="for (const end = Date.now() + 200; Date.now() < end;);"))
        await self.opened()
        await self.has("buttons()", "S* H a")
        await self.rooms.close()
        await self.has("buttons()", "S* H")
        self.assertEqual(await self.bar("strange()"), 0)
        await self.opened()
        await self.has("shows()", "Settingssettings of Steam")
        await self.clean()


class NoCard(rooms_case.RoomsCase):
    async def test_without_the_card_or_with_two_the_rest_goes_on(self):
        for shape in ("no card", "two cards"):
            with self.subTest(shape):
                await self.with_shape(shape)
                self.assertEqual(await self.on("a", tab("a")), {"on": True})
                await self.until_missing("a", "Steam's side menu")
                self.assertEqual(await self.ask("steam.heard"), [])
                self.assertEqual(await self.ask("steam.bar.strange()"), 0)

    async def with_shape(self, shape):
        self.steam = await asyncio.to_thread(rooms_case.standin.StandIn(shape).__enter__)
        self.addCleanup(self.steam.__exit__)
        self.rooms = self.framey()

    async def until_missing(self, pid, name):
        for _ in range(300):
            for room in (await self.ask("window.__frameyRooms.state()"))["rooms"]:
                if room["id"] == pid and name in room["missing"]:
                    return
            await asyncio.sleep(0.1)
        self.fail("nobody said that it is missing")


if __name__ == "__main__":
    unittest.main()
