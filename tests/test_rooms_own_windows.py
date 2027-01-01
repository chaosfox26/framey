"""A plugin made for Framey styles Steam's windows and runs code in them (api.steam.windows, .style and .run): on the
stand-in for Steam, in a real browser, with Framey's own service behind it. Every plugin and every window is made up."""

import asyncio
import json
import re
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402
from inside_steam import words  # noqa: E402

KEY = "valve.steam.gamepadui."
# Steam's list of its windows, each with its key, as on the headset.
WINDOWS = """(() => {
    const ears = new Set(), all = new Map();
    window.g_PopupManager = { GetPopups: () => all.values(),
        AddPopupCreatedCallback(fn) { ears.add(fn); return { Unregister: () => ears.delete(fn) }; } };
    steam.ears = ears;
    steam.opens = key => {
        const it = { window: window.open("about:blank", "made-up-" + key, "width=300,height=200"),
            params: { strVROverlayKey: "%s" + key } };
        it.window.document.title = "SteamVR - " + key;
        all.set(key, it); for (const fn of [...ears]) fn(it); return it.window; };
    steam.closes = key => { all.get(key).window.close(); all.delete(key); };
    steam.at = key => all.get(key)?.window;
    steam.styles = key => [...steam.at(key).document.querySelectorAll("style[data-framey-style]")].map(x => x.textContent);
    steam.opens("bar");
})(), 1""" % KEY
PLUGIN = """
const page = parent.steam, said = page.said ||= [];
Framey.register({
    async start(steam, api) { page.%(name)s = api.steam; page.%(name)s_ears = api.events; %(more)s },
    dispose() { said.push("bye %(name)s"); },
});
"""
# It says in the window when it comes and when it goes.
MARK = "(said => { (window.said ??= []).push('in'); return () => window.said.push('out'); })()"


class OwnWindows(rooms_case.RoomsCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.rooms.host.TOKS, self.rooms.host.new_tok = {}, lambda pid: "made-up-" + pid
        self.rooms.host.enabled = lambda pid: True
        self.rooms.host.payload_max = lambda text: 1 << 19
        await self.ask(WINDOWS)

    async def one(self, name, more=""):
        said = await self.on(name, PLUGIN % {"name": name, "more": more}, kind="framey")
        self.assertEqual(said, {"on": True})

    async def does(self, name, call, limit=10):
        """What the plugin gets, without its remove()."""
        return await self.ask(
            "steam.%s.%s.then(({ remove, ...rest }) => (steam.remove = remove, rest))" % (name, call),
            limit,
        )

    async def until(self, what, value, seconds=8):
        end = asyncio.get_running_loop().time() + seconds
        while (now := await self.ask(what)) != value:
            self.assertLess(asyncio.get_running_loop().time(), end, "%s is %r" % (what, now))
            await asyncio.sleep(0.05)

    async def test_the_windows_by_name(self):
        await self.one("a")
        said = {it["name"]: it["open"] for it in await self.ask("steam.a.windows()")}
        self.assertEqual([it for it in said if said[it]], ["main", "bar", "shared"])
        self.assertIs(said["keyboard"], False)

    async def test_a_style_needs_no_other_question_comes_again_and_goes_with_its_plugin(self):
        await self.one("a")
        await self.one("b")
        for name in "ab":
            self.assertEqual(
                await self.does(name, "style('bar', '%s{}')" % name), {"ok": True, "open": True}
            )
        self.assertEqual(
            await self.does("a", "style('keyboard', 'i{}')"), {"ok": True, "open": False}
        )
        self.assertEqual(await self.ask("steam.styles('bar')"), ["a{}", "b{}"])
        await self.ask("steam.opens('keyboard'), steam.closes('bar'), steam.opens('bar'), 1")
        self.assertEqual(await self.ask("steam.styles('keyboard')"), ["i{}"])
        self.assertEqual(await self.ask("steam.styles('bar')"), ["a{}", "b{}"])
        await self.rooms.turn_off("a")
        self.assertEqual(await self.ask("steam.styles('keyboard')"), [])
        self.assertEqual(await self.ask("steam.styles('bar')"), ["b{}"])
        self.assertEqual(self.rooms.scripts.state("a"), "", "nobody was asked about code")
        await self.rooms.turn_off("b")
        self.assertEqual(await self.ask("steam.ears.size"), 0)

    async def test_code_needs_the_same_question_as_a_decky_plugin(self):
        await self.one("a")
        said = await self.does("a", "run('bar', 'window.ran = 1')")
        self.assertEqual((said["ok"], said["code"]), (False, "asked"))
        self.assertEqual(self.rooms.scripts.state("a"), "asked")
        self.assertIn("asked", words.SCRIPTS)
        self.rooms.scripts.decide("a", False)
        self.assertEqual((await self.does("a", "run('bar', '1')"))["code"], "not_allowed")
        self.assertIsNone(await self.ask("steam.at('bar').ran ?? null"))
        self.rooms.scripts.decide("a", True)
        self.assertEqual(
            await self.does("a", "run('bar', (a, b) => ({ sum: a + b, title: document.title }), 2, 3)"),
            {"ok": True, "open": True, "value": {"sum": 5, "title": "SteamVR - bar"}},
        )
        self.assertEqual((await self.does("a", "run('nowhere', '1')"))["code"], "no_window")
        self.assertIn("made up", (await self.does("a", "run('main', 'throw Error(\"made up\")')"))["error"])
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_code_comes_again_with_its_window_and_its_way_back_is_called(self):
        await self.one("a")
        self.rooms.scripts.decide("a", True)
        run = "run(%s, %s)" % (json.dumps("bar"), json.dumps(MARK))
        self.assertIs((await self.does("a", run))["ok"], True)
        await self.ask("steam.closes('bar'), steam.opens('bar'), 1")
        await self.until("steam.at('bar').said ?? []", ["in"])
        await self.rooms.turn_off("a")
        self.assertEqual(await self.ask("steam.at('bar').said"), ["in", "out"])
        self.assertEqual(await self.ask("[steam.ears.size, steam.said]"), [0, ["bye a"]])

    async def test_a_yes_that_is_taken_back(self):
        await self.one("a")
        self.rooms.scripts.decide("a", True)
        await self.does("a", "style('bar', 'i{}')")
        await self.does("a", "run('bar', %s)" % json.dumps(MARK))
        self.rooms.scripts.decide("a", False)
        await self.until("steam.at('bar').said", ["in", "out"])
        await self.ask("steam.closes('bar'), steam.opens('bar'), 1")
        await asyncio.sleep(1.3)
        self.assertIsNone(await self.ask("steam.at('bar').said ?? null"))
        self.assertEqual(await self.ask("steam.styles('bar')"), ["i{}"], "its place in Steam stays")

    async def test_three_mistakes_take_all_of_it_away(self):
        await self.one("a")
        self.rooms.scripts.decide("a", True)
        await self.does("a", "style('bar', 'i{}')")
        await self.does("a", "run('bar', %s)" % json.dumps(MARK))
        for _ in range(3):  # They wait for a window, and fail when it comes.
            await self.does("a", "run('keyboard', 'throw Error(\"made up\")')")
        await self.ask("steam.opens('keyboard'), 1")
        await self.until("steam.at('bar').said", ["in", "out"])
        self.assertEqual(await self.ask("steam.styles('bar')"), [])
        self.assertEqual((await self.does("a", "style('bar', 'i{}')"))["code"], "not_now")

    async def test_a_plugin_that_freezes_steam_loses_its_styles_and_runs_nothing_more(self):
        await self.one("a")
        await self.one("calm")
        self.rooms.scripts.decide("a", True)
        await self.does("a", "style('bar', 'i{}')")
        await self.does("calm", "style('bar', 'b{}')")
        await self.does("a", "run('bar', %s)" % json.dumps(MARK))
        await self.ask("steam.a.run('bar', 'for (;;);'), 1")
        await self.until("steam.styles('bar')", ["b{}"], 30)
        self.assertEqual(await self.ask("steam.at('bar').said"), ["in"])
        self.assertTrue(self.rooms.answers.may_have_left("a"), "its card says so")
        self.assertEqual(sorted(self.rooms.state()["open"]), ["calm"])

    async def test_a_window_that_closes_in_the_middle_is_no_mistake_and_holds_nothing_up(self):
        """Somebody opens a small menu and closes it at once, again and again. The code in it waits for something then."""
        await self.one("a")
        self.rooms.scripts.decide("a", True)
        slow = "new Promise(done => setTimeout(done, 400)).then(() => %s)" % MARK
        said = await self.does("a", "run('frame.menu.1', '1')")
        self.assertEqual(said["code"], "no_window", "a number of its own is no name")
        self.assertIs((await self.does("a", "run('menu', %s)" % json.dumps(slow)))["ok"], True)
        for number in range(4):
            await self.ask("steam.opens('frame.menu.%d'), 1" % number)
            await asyncio.sleep(0.15)
            await self.ask("steam.closes('frame.menu.%d'), 1" % number)
        self.assertEqual(await self.does("a", "run('bar', '7')"), {"ok": True, "open": True, "value": 7})
        await self.ask("steam.opens('frame.menu.9'), 1")
        await self.until("steam.at('frame.menu.9').said ?? []", ["in"])
        self.assertIs(self.rooms.answers.may_change_pages("a"), True, "it keeps its place in Steam")
        await self.rooms.turn_off("a")
        self.assertEqual(await self.ask("[steam.at('frame.menu.9').said, steam.ears.size]"), [["in", "out"], 0])

    async def test_the_example_of_the_guide(self):
        guide = (Path(__file__).resolve().parents[1] / "docs/plugins.md").read_text()
        part = guide.split("#### Steam's other windows", 1)[1]
        code = re.search(r"```js\n(.*?)```", part, re.S)[1]
        self.rooms.scripts._answers.set_scripts("a", "yes")
        self.assertEqual(await self.on("a", code, kind="framey"), {"on": True})
        self.assertEqual(await self.ask("steam.styles('bar').length"), 1)
        await self.until("steam.at('bar').document.querySelectorAll('[data-hello]').length", 1)
        await self.ask("steam.closes('bar'), steam.opens('bar'), 1")
        await self.until("steam.at('bar').document.querySelectorAll('[data-hello]').length", 1)
        await self.rooms.turn_off("a")
        self.assertEqual(await self.ask("steam.at('bar').document.querySelectorAll('[data-hello]').length"), 0)
        self.assertEqual(await self.ask("[steam.styles('bar'), steam.heard]"), [[], []])


if __name__ == "__main__":
    unittest.main()
