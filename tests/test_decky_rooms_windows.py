"""Styles and code that plugins put into Steam's own windows (injectCssIntoTab, executeInTab): on the stand-in for Steam, in
a real browser. Every plugin and every window here is made up."""

import asyncio
import json
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402
from inside_steam import window_scripts  # noqa: E402

# Steam's list of its windows. "Side_uid2" is one, "Shop" looks like one but is a page from the web.
WINDOWS = """(() => {
    const ears = new Set(), all = new Map();
    window.g_PopupManager = { GetPopups: () => all.values(),
        AddPopupCreatedCallback(fn) { ears.add(fn); return { Unregister: () => {
            if (steam.stuck) throw new Error("made up"); ears.delete(fn); } }; } };
    steam.ears = ears;
    steam.opens = (name, url = "about:blank") => {
        const it = { window: window.open(url, name, "width=300,height=200") };
        if (url === "about:blank") it.window.document.title = name;
        all.set(name, it); for (const fn of ears) fn(it); return it.window; };
    steam.side = steam.opens("Side_uid2");
    steam.styles = win => [...win.document.querySelectorAll("style[data-framey-style]")].map(x => x.textContent);
})(), 1"""
PLUGIN = (
    rooms_case.PAGES_HEAD.replace("{ routerHook }", "api")
    + """
steam.%(name)s = { css: (tab, text) => api.injectCssIntoTab(tab, text).then(x => (steam.%(name)s.last = x, "in"), x => x.message),
    out: (tab, id) => api.removeCssFromTab(tab, id).then(() => "out", x => x.message),
    code: (tab, wait, text) => api.executeInTab(tab, wait, text) };
export default () => ({ onDismount() { said.push("bye %(name)s"); } });
"""
)
PART = 'api.routerHook.addGlobalComponent("a", () => h("b", null, "part"));\n'
PARTS = (
    "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow"
    ".document.querySelectorAll('div[data-framey-room]').length"
)
WAITS = "Framey is asking whether this plugin may run its own code in Steam's windows"


class Windows(rooms_case.RoomsCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.rooms.host.TOKS, self.rooms.host.new_tok = {}, lambda pid: "made-up-" + pid
        self.rooms.host.enabled = lambda pid: True
        self.rooms.host.payload_max = lambda text: 1 << 19
        await self.ask(WINDOWS)

    async def one(self, name):
        self.assertEqual(await self.on(name, PLUGIN % {"name": name}), {"on": True})

    async def styles(self, win="steam.side"):
        return await self.ask("steam.styles(%s)" % win)

    async def code(self, name, text, tab="Side", wait=False, limit=10):
        return await self.ask(
            "steam.%s.code(%s)" % (name, ",".join(map(json.dumps, (tab, wait, text)))), limit
        )

    async def test_a_style_comes_with_its_windows_and_goes_with_its_plugin(self):
        await self.one("a")
        await self.one("b")
        self.assertEqual(await self.ask("steam.a.css('Side', 'i{color:red}')"), "in")
        self.assertEqual(await self.ask("steam.b.css('Side_uid2', 'b{color:red}')"), "in")
        self.assertEqual(await self.ask("steam.b.css('SP', 'u{color:red}')"), "in")
        self.assertEqual(await self.styles(), ["i{color:red}", "b{color:red}"])
        self.assertEqual(
            await self.styles(
                "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow"
            ),
            ["u{color:red}"],
        )
        await self.ask("steam.later = steam.opens('Side_uid3'), 1")
        self.assertEqual(await self.styles("steam.later"), ["i{color:red}", "b{color:red}"])
        self.assertIn("no window", await self.ask("steam.a.css('Nothing', 'i{}')"))
        self.assertIn("256 KB", await self.ask("steam.a.css('Side', 'x'.repeat(300000))"))
        self.assertIn(
            "no such style", await self.ask("steam.a.out('Side', steam.b.last)"), "of another"
        )
        await self.rooms.turn_off("a")
        self.assertEqual(await self.styles(), ["b{color:red}"])
        await self.rooms.turn_off("b")
        self.assertEqual(await self.styles("steam.later"), [])
        self.assertEqual(await self.ask("steam.ears.size"), 0, "nobody listens any more")

    async def test_code_runs_only_after_a_yes_of_its_own(self):
        await self.one("a")  # With a yes to all that a plugin is asked about.
        self.assertEqual(
            await self.code("a", "window.ran = 1"), {"success": False, "result": WAITS}
        )
        self.assertEqual(self.rooms.scripts.state("a"), "asked")
        self.rooms.scripts.decide("a", False)
        self.assertIn("not allowed", (await self.code("a", "window.ran = 1"))["result"])
        self.assertEqual(await self.ask("steam.a.css('Side', 'i{}')"), "in", "the rest works")
        self.assertIsNone(await self.ask("steam.side.ran ?? null"))
        self.rooms.scripts.decide("a", True)
        for text, wait, answer in (
            ("window.ran = 1; document.title", False, "Side_uid2"),
            ("Promise.resolve(7)", True, 7),
            ("Promise.resolve(7)", False, None),
            ("({})", False, None),
        ):
            self.assertEqual(
                await self.code("a", text, wait=wait), {"success": True, "result": answer}, text
            )
        self.assertEqual(await self.ask("steam.side.ran"), 1)
        self.assertEqual(
            await self.code("a", "throw new Error('made up')"),
            {"success": False, "result": "Error: made up"},
        )
        self.assertIs((await self.code("a", "1;" * 140000))["success"], False, "too large")
        self.assertTrue(self.rooms.answers.may_have_left("a"), "its card says how to clear it")
        self.rooms.scripts.decide("a", False)
        self.assertIs((await self.code("a", "1"))["success"], False)

    async def test_a_name_from_the_steam_deck_finds_the_window_that_does_this_here(self):
        """On the headset the side menu is a window with a key of its own and quite another title."""
        await self.ask("""(() => { const popups = g_PopupManager.GetPopups;
            const card = { window: window.open("about:blank", "card", "width=300,height=200"),
                params: { strVROverlayKey: "valve.steam.gamepadui.barpopup" } };
            card.window.document.title = "SteamVR - valve.steam.gamepadui.barpopup (0)";
            g_PopupManager.GetPopups = () => [...popups(), card].values(); steam.card = card.window; })(), 1""")
        await self.one("a")
        self.rooms.scripts.decide("a", True)
        self.assertEqual(await self.ask("steam.a.css('QuickAccess', 'i{}')"), "in")
        self.assertEqual(await self.styles("steam.card"), ["i{}"])
        said = await self.code("a", "document.title", tab="QuickAccess_uid2")
        self.assertIn("barpopup", said["result"])
        self.assertIn("no window", await self.ask("steam.a.css('SteamLibraryWindow', 'i{}')"))

    async def test_an_answer_that_is_too_long_harms_no_other_plugin(self):
        """5 MB are more than Framey's line to Steam takes: it broke, and all plugins there began anew."""
        await self.one("a")
        await self.one("calm")
        self.rooms.scripts.decide("a", True)
        for text, wait in (
            ("'x'.repeat(5 << 20)", False),
            ("Promise.resolve('x'.repeat(5 << 20))", True),
        ):
            said = await self.code("a", text, wait=wait)
            self.assertEqual(said, {"success": False, "result": "The answer may have 256 KB"})
        self.assertEqual(sorted(self.rooms.state()["open"]), ["a", "calm"])
        self.assertEqual(self.said_goodbye(await self.ask("steam.said ?? []")), [])
        self.assertEqual((await self.code("a", "'x'.repeat(256 * 1024)"))["success"], True)

    @staticmethod
    def said_goodbye(said):
        return [it for it in said if it.startswith("bye")]

    async def test_a_promise_that_nobody_waits_for_is_no_error_of_steams(self):
        await self.one("a")
        self.rooms.scripts.decide("a", True)
        await self.ask(
            "steam.side.addEventListener('unhandledrejection', e => { steam.loud = String(e.reason); }), 1"
        )
        text = "%s(async () => { throw new Error('made up'); })()"
        self.assertEqual(await self.code("a", text % ""), {"success": True, "result": None})
        await asyncio.sleep(0.3)
        self.assertIsNone(await self.ask("steam.loud ?? null"))
        await self.code("a", text % "void ")
        await asyncio.sleep(0.3)
        self.assertIn("made up", await self.ask("steam.loud ?? null"), "others are still told")

    async def test_all_else_goes_also_when_steam_does_not_let_go_of_the_listener(self):
        self.assertEqual(await self.on("a", PLUGIN % {"name": "a"} + PART), {"on": True})
        self.assertEqual(await self.ask("steam.a.css('Side', 'i{}')"), "in")
        self.assertEqual(await self.ask(PARTS), 1)
        await self.ask("steam.stuck = true, 1")
        await self.rooms.turn_off("a")
        self.assertEqual((await self.ask(PARTS), await self.styles()), (0, []))

    async def test_no_page_from_the_web_and_nothing_before_the_login(self):
        await self.one("a")
        self.rooms.scripts.decide("a", True)
        await self.ask("steam.opens('Shop', 'data:text/html,<title>Shop</title>'), 1")
        await asyncio.sleep(0.3)
        self.assertIn("no window", (await self.code("a", "1", tab="Shop"))["result"])
        self.assertIn("no window", await self.ask("steam.a.css('Shop', 'i{}')"))
        await self.ask("steam.way.push('/login'), 1")
        self.assertIn("Nobody is logged in", (await self.code("a", "1"))["result"])

    async def test_code_that_never_ends_is_found_also_when_nobody_waits_for_it_any_more(self):
        """The watcher may need longer than the plugin is made to wait."""
        with mock.patch.object(window_scripts, "LIMIT", 0.3):
            await self.test_code_that_never_ends_is_found_and_named()

    async def test_code_that_never_ends_is_found_and_named(self):
        await self.one("a")
        await self.one("calm")
        self.rooms.scripts.decide("a", True)
        asyncio.ensure_future(
            self.ask("steam.a.code('Side', false, 'for (;;);'), 1", 20)
        ).add_done_callback(lambda it: it.cancelled() or it.exception())
        await self.until(lambda: self.off("a"), 20)
        self.assertEqual(self.off("a"), "froze")
        self.assertEqual(self.rooms.state()["open"], ["calm"])


if __name__ == "__main__":
    unittest.main()
