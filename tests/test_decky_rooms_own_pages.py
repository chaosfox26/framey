"""Pages of a Decky plugin's own as pages of Steam's: with an address, its values, a way back and a way forward, and gone
with the plugin. On the stand-in for Steam, with the real React. Every plugin here is made up."""

import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402
import steam_standin  # noqa: E402

PLUGIN = (
    rooms_case.PAGES_HEAD
    + """
const N = D.Navigation, go = to => () => N.Navigate(to), button = (name, press) => h("button", { key: name, onClick: press }, name);
const Bad = () => { throw new Error("made up"); };
const Picture = props => {
    const { appid, kind } = D.useParams(), { pathname, search } = D.useLocation(), [n, more] = React.useState(0);
    React.useEffect(() => { steam.pagesBegun = (steam.pagesBegun || 0) + 1; return () => said.push("page left"); }, []);
    return h("div", null, h("p", null, [appid, kind ?? "-", search || "-", n, props.match.params.appid === appid].join(" ")),
        button("more", () => more(n + 1)), button("next", go("/pictures/700102?big=1")), button("deeper", go("/made/up")), button("back", () => N.NavigateBack()),
        button("menu", e => D.showContextMenu(h(D.Menu, { label: "Mine" }, h(D.MenuItem, { onSelected: () => said.push("chosen") }, "One")), e.currentTarget)),
        button("ask", () => D.showModal(h(D.ConfirmModal, { strTitle: "Sure?", onOK: () => said.push("sure") }))));
};
routerHook.addRoute("/pictures/:appid/:kind?", Picture);
routerHook.addRoute("/made/up", () => h("p", null, "deep"));
routerHook.addRoute("/made/broken", () => h(Bad));
routerHook.addRoute("/made/half", () => h("div", null, h("p", null, "half"), h(Bad)));
routerHook.addRoute("/search", () => h("p", null, "not Steam's"));
const tall = { style: { height: 3000 } }, long = () => h("div", tall, h("p", null, "long"));
routerHook.addRoute("/form/side", () => h(D.SidebarNavigation, { title: "Side", pages: [{ title: "One", route: "/form/side/one", content: h("div", tall, "tall") }, { title: "Two", route: "/form/side/two", content: "two" }] }));
routerHook.addRoute("/form/tabs", () => h(D.Tabs, { activeTab: "one", onShowTab() {}, tabs: [{ id: "one", title: "One", content: h("div", tall, "tall") }, { id: "two", title: "Two", content: "two" }] }));
routerHook.addRoute("/form/placed", () => h("div", { style: { position: "relative", height: "100%%" } }, h("div", { id: "placed", style: { position: "absolute", inset: 0, overflow: "auto" } }, "placed")));
routerHook.addRoute("/form/long", long);
const ask = e => D.showModal(h(D.ConfirmModal, { strTitle: "Sure?", onOK: () => said.push("sure") }), e?.currentTarget?.ownerDocument.defaultView);
const menu = e => D.showContextMenu(h(D.Menu, { label: "Mine" }, h(D.MenuItem, { onSelected: () => said.push("chosen") }, "One")), e?.currentTarget);
steam.%(name)s = { go: to => N.Navigate(to), back: () => N.NavigateBack(), router: routerHook, ask, menu };
const PLACES = ["/pictures/700101/logo", "/made/broken", "/made/half", "/search"];
const patch = routerHook.addPatch("/library/app/:appid", tree => {
    const page = D.findInReactTree(tree, x => x?.renderFunc);
    D.afterPatch(page, "renderFunc", (_, drawn) => h("div", null, drawn, ...PLACES.map(to => button("%(name)s " + to, go(to))), button("%(name)s asks", ask), button("%(name)s menu", menu)));
    return tree;
});
export default () => ({ content: h("div", null, ...PLACES.map(to => button(to, go(to)))), onDismount() { routerHook.removePatch("/library/app/:appid", patch); } });
"""
)
GAME = "/library/app/700101"


class OwnPages(rooms_case.GameCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.begin()

    def framey(self, times=rooms_case.QUICK):
        """What the plugin asks of Framey is kept here, and not answered."""
        made, self.asked = super().framey(times), []
        made.host.payload_max = lambda text: self.asked.append(json.loads(text)) or 0
        return made

    async def not_opened(self):
        for _ in range(240):
            if self.asked:
                break
            await rooms_case.asyncio.sleep(0.05)
        words = {
            "title": "Page not opened",
            "body": "Steam could not show this page of a. Open the plugin in Framey.",
        }
        self.assertEqual([(it["core"], it["a"]) for it in self.asked], [("steam_notify", words)])
        self.assertIn("nativeRoutes.steamPage", (await self.note())["missing"])

    async def begin(self, *names):
        await self.ask("steam.lists = []; 1")
        for name in names or "a":
            self.assertEqual(await self.on(name, PLUGIN % {"name": name}), {"on": True})
        if (await self.ask("window.standinShape")) != "renamed route":
            await self.ready()
            await self.open()
            await self.sees("!!button('a /made/half')", True)

    # The page of a plugin's own, wherever in Steam's window it stands, and what the tests ask of it.
    LOOK = """(() => { const main = steam.bar.box.ownerDocument, of = name => [...main.querySelectorAll("iframe")].find(it => it.title === name);
        const page = of("a")?.contentDocument, other = of("b")?.contentDocument, panel = window.spot?.querySelector("iframe").contentDocument, over = main.querySelector("[data-framey-room] iframe")?.contentDocument;
        const button = (name, on = main) => [...on.querySelectorAll("button")].find(it => it.textContent === name);
        const at = steam.way.location.pathname, text = it => it?.querySelector("p")?.textContent; return %s; })()"""

    async def look(self, what):
        return await self.ask(self.LOOK % what)

    async def sees(self, what, want):
        for _ in range(240):
            if (now := await self.look(what)) == want:
                return
            await rooms_case.asyncio.sleep(0.05)
        self.assertEqual(now, want, what)

    async def press(self, name, on="main"):
        await self.look("void button(%s, %s).click()" % (json.dumps(name), on))

    async def quiet(self):
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    async def note(self, pid="a"):
        await rooms_case.GameCase.look(self)
        return next(room for room in self.noted["rooms"] if room["id"] == pid)

    async def panel(self, own=True):
        await self.ask(
            """(() => { const win = %s; window.spot = win.document.body.appendChild(win.document.createElement("div"));
            return __frameyRooms.show("a", spot); })()"""
            % (
                "open('about:blank', 'framey', 'width=500,height=500')"
                if own
                else "steam.bar.box.ownerDocument.defaultView"
            )
        )
        await self.sees("!!button('/made/half', panel)", True)

    async def test_nothing_of_steams_is_touched_before_the_first_visit(self):
        await self.ask("steam.a.router.removeRoute('/made/up'); 1")
        entries = "steam.lists.slice(-2).map(list => list.length - steam.copies.get(list).length)"
        self.assertEqual(await self.ask(entries), [0, 0])
        await self.press("a /pictures/700101/logo")
        await self.sees("text(page)", "700101 logo - 0 true")
        self.assertEqual(await self.ask(entries), [1, 0])

    async def test_it_opens_goes_back_and_forward(self):
        before = await self.ask("steam.text()")
        await self.press("a /pictures/700101/logo")
        await self.sees("[at, text(page)]", ["/pictures/700101/logo", "700101 logo - 0 true"])
        await self.ask("steam.way.go(-1); 1")
        await self.sees("[at, !!page]", [GAME, False])
        self.assertEqual(await self.ask("steam.text()"), before)
        await self.ask("steam.way.go(1); 1")
        await self.sees("[at, text(page)]", ["/pictures/700101/logo", "700101 logo - 0 true"])
        await self.press("back", "page")
        await self.sees("[at, !!page]", [GAME, False])
        self.assertEqual(await self.ask("steam.said"), ["page left"] * 2)
        note = await self.note()
        self.assertEqual((note["missing"], note["failures"]), ([], {}))
        await self.quiet()

    async def test_a_page_that_was_left_goes_from_memory(self):
        await self.ask("steam.opened = []; 1")
        for _ in range(6):
            await self.press("a /pictures/700101/logo")
            await self.sees("text(page)", "700101 logo - 0 true")
            await self.press("menu", "page")
            await self.press("One", "page")
            await self.look("steam.opened.push(new WeakRef(page.defaultView.Object))")
            await self.press("back", "page")
            await self.sees("[at, !!page]", [GAME, False])
        for _ in range(40):
            await self.measured()  # It lets the browser clear its memory.
            left = await self.ask("steam.opened.filter(it => it.deref()).length")
            if left <= 1:
                break
            await rooms_case.asyncio.sleep(0.2)
        self.assertLessEqual(left, 1, "only the last one may still be known")

    async def test_the_same_page_goes_on_with_other_values(self):
        await self.press("a /pictures/700101/logo")
        await self.sees("text(page)", "700101 logo - 0 true")
        await self.press("more", "page")
        await self.sees("text(page)", "700101 logo - 1 true")
        await self.press("next", "page")
        await self.sees("text(page)", "700102 - ?big=1 1 true")
        await self.press("deeper", "page")
        await self.sees("[at, text(page)]", ["/made/up", "deep"])
        for at, says in (
            ("/pictures/700102", "700102 - ?big=1 0 true"),
            ("/pictures/700101/logo", "700101 logo - 0 true"),
        ):
            await self.ask("steam.way.go(-1); 1")
            await self.sees("[at, text(page)]", [at, says])
        self.assertEqual(await self.ask("steam.pagesBegun"), 2)
        await self.quiet()

    async def test_from_its_panel_it_opens_in_the_panel_as_before(self):
        for own in (True, False):
            with self.subTest(own_window=own):
                await self.panel(own)
                await self.press("/pictures/700101/logo", "panel")
                await self.sees(
                    "[at, !!page, text(panel.querySelector('dialog'))]",
                    [GAME, False, "700101 logo - 0 true"],
                )
                await self.press("Close", "panel")
                await self.ask("__frameyRooms.hide('a'); spot.remove(); window.spot = null; 1")

    async def test_without_a_press_it_opens_where_the_person_can_see_it(self):
        await self.panel()
        await self.ask("steam.a.go('/pictures/700101'); 1")
        await self.sees("[at, text(panel.querySelector('dialog'))]", [GAME, "700101 - - 0 true"])
        await self.ask("__frameyRooms.hide('a'); spot.remove(); window.spot = null; 1")
        await self.ask("steam.a.go('/pictures/700101'); 1")
        await self.sees("[at, text(page)]", ["/pictures/700101", "700101 - - 0 true"])

    async def test_with_both_open_each_press_stays_where_it_was_made(self):
        await self.press("a /pictures/700101/logo")
        await self.sees("text(page)", "700101 logo - 0 true")
        await self.panel()
        for where, other in (("page", "panel"), ("panel", "page"), ("page", "panel")):
            if where == "panel":
                await self.press("/pictures/700101/logo", "panel")
                await self.sees("text(panel.querySelector('dialog'))", "700101 logo - 0 true")
            await self.press("menu", where)
            await self.sees(
                "[page, panel].map(it => !!it.querySelector('[role=menu]'))",
                [where == "page", where == "panel"],
            )
            await self.press("One", where)
            await self.press("ask", where)
            await self.sees("!!button('OK', %s)" % where, True)
            self.assertFalse(await self.look("!!button('OK', %s)" % other))
            await self.press("OK", where)
            await self.sees("!!button('OK', %s)" % where, False)
        self.assertEqual(await self.ask("steam.said"), ["chosen", "sure"] * 3)
        await self.press("deeper", "page")
        await self.sees("[at, text(page)]", ["/made/up", "deep"])
        # It has waited for something after that press.
        await self.ask("steam.a.go('/pictures/700102'); 1")
        await self.sees("[at, text(page)]", ["/pictures/700102", "700102 - - 0 true"])
        self.assertEqual(
            await self.look("text(panel.querySelector('dialog'))"), "700101 logo - 0 true"
        )
        await self.quiet()

    async def test_a_page_that_breaks_says_so_and_has_a_way_out(self):
        await self.press("a /made/broken")
        await self.sees("text(page)", "This page of a stopped working.")
        await self.press("Back", "page")
        await self.sees("[at, !!page]", [GAME, False])
        await self.press("a /made/half")
        await self.sees("text(page)", "half")
        self.assertEqual((await self.note())["failures"], {"part": 2})
        await self.quiet()

    async def test_after_three_mistakes_its_pages_go_and_steam_goes_back(self):
        for left in (2, 1, 0):
            await self.press("a /made/broken")
            if left:
                await self.sees("text(page)", "This page of a stopped working.")
                await self.press("Back", "page")
            await self.sees("[at, !!page, !!button('a /search')]", [GAME, False, bool(left)])
        self.assertEqual((await self.note())["changes"], False)
        self.assertEqual(await self.ask("steam.strangeNow()"), False)

    async def test_when_the_plugin_goes_steam_is_where_the_person_was(self):
        await self.press("a /pictures/700101/logo")
        await self.sees("text(page)", "700101 logo - 0 true")
        await self.press("next", "page")
        await self.press("deeper", "page")
        await self.sees("text(page)", "deep")
        await self.rooms.turn_off("a")
        await self.sees("[at, !!page]", [GAME, False])
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("steam.strangeNow()"), False)
        await self.quiet()

    async def test_a_frozen_plugin_goes_without_its_code(self):
        await self.press("a /pictures/700101/logo")
        await self.sees("text(page)", "700101 logo - 0 true")
        await self.ask("__frameyRooms.drop(['a'])")
        await self.sees("[at, !!page]", [GAME, False])
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("[steam.said ?? [], steam.strangeNow()]"), [[], False])

    async def test_a_page_that_the_plugin_takes_back(self):
        await self.press("a /pictures/700101/logo")
        await self.sees("text(page)", "700101 logo - 0 true")
        await self.ask("steam.a.router.removeRoute('/pictures/:appid/:kind?'); 1")
        await self.sees("[at, !!page, !!button('a /search')]", [GAME, False, True])
        self.assertEqual(await self.ask("steam.way.location.pathname"), GAME)

    async def test_steams_own_address_stays_steams(self):
        await self.ask(
            "steam.been = []; steam.way.listen(at => void steam.been.push(at.pathname)); 1"
        )
        await self.press("a /search")
        await self.not_opened()
        self.assertEqual(await self.ask("steam.been"), [], "the person stays where they are")
        await self.sees("[at, !!page]", [GAME, False])
        await self.quiet()

    async def test_steams_page_stays_when_a_plugin_that_wanted_its_address_goes(self):
        await self.ask("steam.a.go('/made/up'); 1")
        await self.sees("text(page)", "deep")
        await self.go("/search")
        await self.sees("[at, !!page]", ["/search", False])
        await self.rooms.turn_off("a")
        await self.away()
        await self.go("/library/home")
        await self.go("/search")
        await rooms_case.asyncio.sleep(0.5)
        self.assertEqual(await self.look("at"), "/search")
        await self.quiet()

    async def test_two_plugins_with_the_same_address(self):
        self.assertEqual(await self.on("b", PLUGIN % {"name": "b"}), {"on": True})
        await self.open()
        await self.sees("!!button('b /made/half')", True)
        await self.press("b /pictures/700101/logo")
        await self.sees("[!!page, text(other)]", [False, "700101 logo - 0 true"])
        await self.ask("steam.way.go(-1); 1")
        await self.sees("at", GAME)
        await self.press("a /pictures/700101/logo")
        await self.sees("[text(page), !!other]", ["700101 logo - 0 true", False])
        await self.rooms.turn_off("a")
        await self.sees("at", GAME)
        await self.press("b /pictures/700101/logo")
        await self.sees("[!!page, text(other)]", [False, "700101 logo - 0 true"])

    async def test_the_way_back_leaves_out_pages_that_are_gone(self):
        self.assertEqual(await self.on("b", PLUGIN % {"name": "b"}), {"on": True})
        await self.press("a /pictures/700101/logo")
        await self.sees("text(page)", "700101 logo - 0 true")
        await self.ask("steam.b.go('/made/up'); 1")
        await self.sees("[!!page, text(other)]", [False, "deep"])
        await self.rooms.turn_off("a")
        self.assertEqual(await self.look("[at, text(other)]"), ["/made/up", "deep"])
        await self.rooms.turn_off("b")
        await self.sees("[at, !!other]", [GAME, False])
        await self.shows("Play  Notes")

    async def test_pages_have_the_height_of_their_place(self):
        """As the forms of Decky's own pages need it: what is long scrolls inside, and the rest stays in sight."""
        whole = "[page.documentElement.scrollHeight - page.defaultView.innerHeight < 2, "
        inside = "[...page.querySelectorAll('main *')].some(it => it.scrollHeight > 2900 && it.clientHeight > 200 && it.clientHeight < 500)]"
        for form, there, says in (
            ("side", "button('Two', page)", whole + inside),
            ("tabs", "button('Two', page)", whole + inside),
            (
                "placed",
                "page?.getElementById('placed')",
                whole + "page.getElementById('placed').clientHeight > 300]",
            ),
            (
                "long",
                "text(page)",
                "[page.documentElement.scrollHeight > 2900, page.querySelector('main').clientHeight > 300]",
            ),
        ):
            with self.subTest(form):
                await self.ask("steam.a.go('/form/%s'); 1" % form)
                await self.sees("!!(%s)" % there, True)
                await self.sees(says, [True, True])
        await self.quiet()

    async def test_a_page_that_was_left_at_once_is_no_mistake(self):
        await self.ask("steam.a.go('/made/up'); setTimeout(steam.a.back, 10); 1")
        await self.sees("at", "/made/up")
        await self.sees("[at, !!page]", [GAME, False])
        await rooms_case.asyncio.sleep(
            3.5
        )  # As long as Framey waits for a page: only then would it say so.
        self.assertEqual((await self.look("at"), self.asked), (GAME, []))

    async def dialog(self, name, press=True):
        """One dialog and one menu from the plugin's button on Steam's own page, or without any press."""
        for what, there, answer, said in (
            ("ask", "!!button('OK', over)", "OK", "sure"),
            ("menu", "!!over.querySelector('[role=menu]')", "One", "chosen"),
        ):
            if press:
                await self.press(name + (" asks" if what == "ask" else " menu"))
            else:
                await self.ask("steam.%s.%s(); 1" % (name, what))
            await self.sees("!!over && " + there, True)
            self.assertEqual(
                await self.look("[over.defaultView.innerHeight, main.activeElement.tagName, at]"),
                [await self.look("main.defaultView.innerHeight"), "IFRAME", GAME],
            )
            await self.press(answer, "over")
            await self.sees("!!over", False)
            self.assertEqual((await self.ask("steam.said")).pop(), said)

    async def test_a_dialog_and_a_menu_from_a_button_on_steams_page(self):
        await self.look("button('a menu').focus()")
        before = await self.look("main.body.children.length")
        for _ in range(3):
            await self.dialog("a")
        self.assertEqual(
            await self.look("[main.body.children.length, main.activeElement.textContent]"),
            [before, "a menu"],
        )
        await self.dialog("a", press=False)
        note = await self.note()
        self.assertEqual((note["missing"], note["failures"], note["changes"]), ([], {}, True))
        await self.quiet()

    async def test_the_menu_stands_at_the_button_and_goes_with_escape(self):
        await self.press("a menu")
        await self.sees("!!over && !!over.querySelector('[role=menu]')", True)
        near = """(() => { const a = button('a menu').getBoundingClientRect(), b = over.querySelector('[role=menu]').getBoundingClientRect();
            return Math.abs(a.left - b.left) < 9 && (Math.abs(a.bottom - b.top) < 9 || Math.abs(a.top - b.bottom) < 9); })()"""
        self.assertTrue(await self.look(near))
        await self.look(
            "void over.activeElement.dispatchEvent(new over.defaultView.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))"
        )
        await self.sees("!!over", False)

    async def test_the_same_with_its_panel_open(self):
        await self.panel()
        await self.dialog("a")
        self.assertFalse(await self.look("!!panel.querySelector('dialog, [role=menu]')"))
        await self.press("/made/half", "panel")
        await self.sees("[at, !!panel.querySelector('dialog')]", [GAME, True])

    async def test_one_that_is_open_goes_with_the_plugin(self):
        for how in ("turn_off", "drop"):
            await self.press("a asks")
            await self.sees("!!over && !!button('OK', over)", True)
            if how == "drop":
                await self.ask("__frameyRooms.drop(['a'])")
            else:
                await self.rooms.turn_off("a")
            await self.sees("!!over", False)
            await self.shows("Play  Notes")
            if how == "turn_off":
                await self.begin()
        await self.quiet()

    async def test_a_dialog_that_cannot_be_shown_is_no_mistake(self):
        """Steam's window is gone. The plugin keeps its changes, and the person hears where to look."""
        await self.ask(
            "steam.at = SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance; SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance = null; 1"
        )
        for what in ("ask", "menu", "ask", "menu"):
            self.assertEqual(await self.ask("typeof steam.a.%s()" % what), "object")
        await self.ask("SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance = steam.at; 1")
        note = await self.note()
        self.assertEqual((note["failures"], note["changes"]), ({}, True))
        self.assertEqual(sorted(note["missing"]), ["dialogs.closedPage", "menus.closedPage"])
        self.assertEqual([it["a"]["title"] for it in self.asked], ["a wants to show something"])
        await self.quiet()

    async def visit(self, name="a"):
        """Its page, then on to another page of Steam's."""
        await self.press(name + " /pictures/700101/logo")
        await self.sees("text(%s)" % ("page" if name == "a" else "other"), "700101 logo - 0 true")
        await self.go("/library/home")
        await self.sees("[at, !!page, !!other]", ["/library/home", False, False])

    async def test_back_leaves_out_the_page_of_a_plugin_that_is_gone(self):
        await self.visit()
        await self.rooms.turn_off("a")
        await self.away()  # The hardest case: nothing of Framey is there any more.
        for step in (-1, 1):
            await self.ask("steam.way.go(%d); 1" % step)
            await self.sees("at", GAME)
            await self.shows("Play  Notes")
        await self.quiet()

    async def away(self):
        await self.rooms.close()
        self.assertEqual(await self.ask("typeof __frameyRooms"), "undefined")
        self.rooms = self.framey()

    async def test_back_leaves_it_out_when_another_plugin_stays(self):
        self.assertEqual(await self.on("b", PLUGIN % {"name": "b"}), {"on": True})
        await self.ask("steam.b.router.removeRoute('/pictures/:appid/:kind?'); 1")
        await self.visit()
        await self.rooms.turn_off("a")
        await self.ask("steam.way.go(-1); 1")
        await self.sees("[at, !!page, !!button('b /search')]", [GAME, False, True])

    async def test_back_finds_the_page_of_a_plugin_that_was_updated(self):
        await self.visit()
        await self.rooms.turn_off("a")
        await self.away()
        self.assertEqual(await self.on("a", PLUGIN % {"name": "a"}), {"on": True})
        await self.ask("steam.way.go(-1); 1")
        await self.sees("[at, text(page)]", ["/pictures/700101/logo", "700101 logo - 0 true"])
        await self.ask("steam.way.go(-1); 1")
        await self.sees("[at, !!page]", [GAME, False])
        await self.quiet()

    async def test_a_page_that_steam_shows_before_the_plugin_is_there(self):
        """As when Steam loads its page anew at that address."""
        await self.rooms.turn_off("a")
        await self.away()
        await self.go("/made/up")
        await self.sees("[at, main.querySelectorAll('iframe').length]", ["/made/up", 0])
        self.assertEqual(await self.on("a", PLUGIN % {"name": "a"}), {"on": True})
        await self.sees("[at, text(page)]", ["/made/up", "deep"])
        await self.rooms.turn_off("a")
        await self.sees(
            "at", "/library/home"
        )  # Nobody knows what lies behind the page that Steam began with.

    async def test_the_better_fit_of_two_pages_opens(self):
        await self.ask("steam.a.router.addRoute('/made/:any', () => null); 1")
        await self.ask("steam.a.go('/made/other'); 1")
        await self.sees("at", "/made/other")
        await self.ask("steam.a.go('/made/up'); 1")
        await self.sees("[at, text(page)]", ["/made/up", "deep"])

    async def test_a_steam_whose_pages_are_not_found(self):
        await self.rooms.turn_off("a")
        other = await rooms_case.asyncio.to_thread(steam_standin.StandIn("renamed route").__enter__)
        self.addCleanup(other.__exit__)
        self.steam = other
        self.rooms = self.framey()
        await self.begin("a")
        await self.ask("steam.a.go('/pictures/700101'); 1")
        await self.not_opened()
        self.assertEqual(await self.look("[at, !!page]"), ["/library/home", False])
        await self.quiet()


if __name__ == "__main__":
    unittest.main()
