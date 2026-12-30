"""Parts of plugins that are always on screen, over Steam's main window: on the stand-in for Steam, with the real React,
in a real browser. Every plugin here is made up. They draw in the way that the known ones do."""

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

# A box of 40 x 20 in the corner, as the known plugins draw it: held in place by itself, with a height of its own.
PART = """
const Part = () => { %(inside)s; return h("b", { id: "%(name)s", onClick: () => { %(click)s; },
    style: { position: "fixed", top: %(top)d, left: 0, width: 40, height: 20, zIndex: 2147483647 } }, "%(name)s"); };
"""
ADDS = 'routerHook.addGlobalComponent("%(name)s", Part);\n'
END = 'export default () => ({ content: h("i", null, "panel"), onDismount() { routerHook.removeGlobalComponent("%(name)s"); said.push("bye %(name)s"); } });\n'
MAIN = "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow"


def on_top(name, inside="", click="", top=0, more=ADDS):
    given = {"name": name, "inside": inside, "click": click, "top": top}
    return "".join(piece % given for piece in (rooms_case.PAGES_HEAD, PART, more, END))


class OnTop(rooms_case.GameCase):
    async def start(self, name="a", **more):
        self.assertEqual(await self.on(name, on_top(name, **more)), {"on": True})

    async def drawn(self):
        """What the parts show, and how many boxes there are for it."""
        return await self.ask(
            "(() => { const all = [...%s.document.querySelectorAll('[data-framey-room]')];"
            " return [all.map(box => box.textContent), all.length]; })()" % MAIN
        )

    async def see(self, *texts):
        for _ in range(160):
            if (now := await self.drawn()) == [list(texts), len(texts)]:
                return
            await self.wait()
        self.fail("over Steam's window: %r" % now)

    async def wait(self):
        await self.ask("new Promise(end => setTimeout(end, 50, 1))")

    async def quiet(self):
        """Steam has heard of no mistake, and nothing would go out to Valve."""
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    def at(self, x, y):
        return "%s.document.elementFromPoint(%d, %d)" % (MAIN, x, y)

    async def test_two_plugins_and_each_goes_alone(self):
        await self.start("a")
        await self.start("b", top=30)
        await self.see("a", "b")
        await self.rooms.turn_off("a")
        await self.see("b")
        await self.rooms.turn_off("b")
        await self.see()
        self.assertEqual(await self.ask("steam.said"), ["bye a", "bye b"])
        await self.quiet()

    async def test_covers_only_what_it_draws_and_never_framey(self):
        await self.ask(
            "(() => { const doc = %s.document, put = (id, css) => { const it = doc.body.appendChild(doc.createElement('div'));"
            " it.id = id; it.style.cssText = 'position:fixed;left:0;' + css; it.onclick = () => (steam.pressed ||= []).push(id); };"
            " put('steams', 'top:0;width:300px;height:300px;z-index:7000');"
            " put('frameys', 'top:10px;width:20px;height:5px;z-index:99989'); })()" % MAIN
        )
        await self.start(click="(steam.pressed ||= []).push('a')")
        await self.see("a")
        ids = []
        for x, y in ((30, 5), (100, 100), (5, 12)):
            ids.append(await self.ask("(it => { it.click(); return it.id; })(%s)" % self.at(x, y)))
        self.assertEqual(ids, ["a", "steams", "frameys"])
        self.assertEqual(await self.ask("steam.pressed"), ["a", "steams", "frameys"])

    async def test_the_same_name_again_and_taking_it_off(self):
        again = ADDS + (
            'steam.again = () => routerHook.addGlobalComponent("a", () => h("b", null, "new"));'
            'steam.off = () => routerHook.removeGlobalComponent("a");'
            'steam.strange = () => { routerHook.removeGlobalComponent("other"); routerHook.removeGlobalComponent(Part); };\n'
        )
        await self.start(more=again)
        await self.see("a")
        await self.ask("steam.strange()")
        await self.see("a")
        await self.ask("steam.again()")
        await self.see("new")
        await self.ask("steam.off()")
        self.assertEqual(await self.drawn(), [[], 0], "at once")
        await self.ask("steam.again()")
        await self.see("new")
        await self.quiet()

    async def test_changes_from_inside_a_drawing(self):
        """A part that adds another as soon as it is there, and one that takes itself off when it is pressed."""
        await self.start(
            inside='React.useLayoutEffect(() => { routerHook.addGlobalComponent("more", () => h("b", null, "more"));'
            ' return () => said.push("tidy"); }, [])',
            click='routerHook.removeGlobalComponent("a")',
        )
        await self.see("a", "more")
        await self.ask("%s.document.getElementById('a').click()" % MAIN)
        await self.see("more")
        self.assertEqual(await self.ask("steam.said"), ["tidy"])
        await self.quiet()

    async def test_one_that_breaks_vanishes_alone(self):
        await self.start("good")
        two = ADDS + 'routerHook.addGlobalComponent("other", () => h("b", null, "other"));\n'
        await self.start(
            "bad",
            inside="const [on, set] = React.useState(false); steam.break_ = () => set(true); if (on) throw new Error('made up')",
            more=two,
        )
        await self.see("good", "bad", "other")
        await self.ask("steam.break_()")
        await self.see("good", "", "other")
        await self.look()
        self.assertEqual(self.note("bad")["failures"], {"part": 1})
        self.assertEqual(self.note("good")["failures"], {})
        await self.quiet()

    async def test_things_that_are_no_part(self):
        code = ADDS + "".join(
            'routerHook.addGlobalComponent("%d", %s);\n' % it
            for it in enumerate(("undefined", "async () => null"))
        )
        await self.start(more=code)
        await self.see("a", "", "")
        await self.quiet()

    async def test_three_mistakes_take_it_away_and_the_plugin_stays(self):
        code = ADDS + (
            'steam.bad = () => { routerHook.removeGlobalComponent("bad");'
            ' routerHook.addGlobalComponent("bad", () => { throw new Error("made up"); }); };\n'
        )
        await self.start(more=code)
        for n in range(1, 4):
            await self.ask("steam.bad()")
            for _ in range(60):
                await self.look()
                if self.note("a")["failures"].get("part") == n:
                    break
                await self.wait()
        await self.see()
        await self.look()
        self.assertEqual((self.note("a")["state"], self.note("a")["changes"]), ("open", False))
        await self.ask("steam.bad()")
        await self.see()
        await self.look()
        self.assertEqual(self.note("a")["missing"], ["routerHook.addGlobalComponent"])
        await self.quiet()

    async def test_without_the_yes_the_rest_works(self):
        url = self.steam.serve("a.js", on_top("a"))
        await self.start("b")  # Brings the host.
        self.assertEqual(
            await self.host("open({ id: 'a', url: %s, changes: false })" % json.dumps(url)),
            {"ok": True},
        )
        await self.see("b")
        await self.look()
        self.assertEqual(self.note("a")["missing"], ["routerHook.addGlobalComponent"])
        self.assertEqual(self.note("a")["failures"], {})

    async def test_a_part_for_the_window_of_a_desktop_is_not_drawn_here(self):
        code = (
            'routerHook.addGlobalComponent("a", Part, 7); routerHook.addGlobalComponent("here", () => h("b", null, "here"), 4);\n'
            'steam.off = mode => routerHook.removeGlobalComponent("here", mode);\n'
        )
        await self.start(more=code)
        await self.see("here")
        await self.look()
        self.assertEqual(self.note("a")["missing"], ["routerHook.addGlobalComponent for a desktop"])
        await self.ask("steam.off(7)")
        await self.see("here")
        await self.ask("steam.off(4)")
        await self.see()

    async def test_a_frozen_plugin_leaves_nothing_and_runs_no_more(self):
        await self.start(inside="React.useEffect(() => () => said.push('ran'), [])")
        await self.start("b")
        await self.see("a", "b")
        left = await self.ask(
            "(() => { __frameyRooms.drop(['a']); return %s.document.querySelectorAll('[data-framey-room]').length; })()"
            % MAIN
        )
        self.assertEqual(left, 1, "in the same go: Steam's page is halted then")
        await self.see("b")
        await self.wait()
        self.assertIsNone(await self.ask("steam.said.length ? steam.said : null"))
        await self.quiet()

    async def test_gone_with_framey(self):
        await self.start()
        await self.see("a")
        await self.rooms.close()
        await self.see()
        self.assertFalse(await self.ask("!!window.__frameyRooms"))

    async def test_what_an_older_framey_left_goes(self):
        await self.ask(
            "(() => { const doc = %s.document; doc.body.appendChild(doc.createElement('div')).setAttribute('data-framey-room', 'old'); })()"
            % MAIN
        )
        await self.start()
        await self.see("a")

    async def test_steam_makes_its_window_anew(self):
        await self.start(inside="React.useEffect(() => () => said.push('tidy'), [])")
        await self.see("a")
        await self.ask(
            "(() => { const at = SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance; steam.before = at.BrowserWindow;"
            " at.BrowserWindow = null; steam.before.close(); })()"
        )
        for _ in range(30):  # Several signs of life without any window.
            await self.wait()
        self.assertEqual(await self.ask("steam.said"), ["tidy"])
        await self.ask(
            "(() => { SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow = window.open('about:blank', 'next', 'width=800,height=500'); })()"
        )
        await self.see("a")
        await self.quiet()
        await self.rooms.turn_off("a")
        await self.see()

    async def test_a_window_that_cannot_be_looked_at_does_not_take_the_sign_of_life(self):
        await self.start()
        await self.see("a")
        await self.ask(
            "Object.defineProperty(SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance, 'BrowserWindow',"
            " { configurable: true, value: { get closed() { throw new Error('made up'); } } }), 1"
        )
        await asyncio.sleep(4)
        self.assertEqual(self.rooms.state(), {"open": ["a"], "waiting": [], "steam": ""})
        await self.quiet()

    async def test_steam_has_no_window_yet(self):
        await self.ask(
            "(() => { const at = SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance; steam.real = at.BrowserWindow; at.BrowserWindow = null; })()"
        )
        if (await self.on("a", on_top("a"))) != {"on": True}:
            self.skipTest("no room opens without Steam's window, so nothing can be asked for")
        await self.ask(
            "(() => { SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow = steam.real; })()"
        )
        await self.see("a")

    async def test_one_that_cannot_even_be_drawn_stops_nobody(self):
        """It throws before React has it, each time. Steam's window comes late, and is made anew later."""
        at = "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance"
        await self.ask(
            "(() => { steam.real = %s.BrowserWindow; %s.BrowserWindow = null; })()" % (at, at)
        )
        code = (
            "class Frozen extends React.Component { componentWillUnmount() {} render() { return null; } }\n"
            'Object.freeze(Frozen.prototype); routerHook.addGlobalComponent("a", Frozen);\n'
        )
        await self.start("bad", more=code)
        await self.start("good")
        await self.ask("(() => { %s.BrowserWindow = steam.real; })()" % at)
        await self.see("", "good")
        await self.ask(
            "(() => { %s.BrowserWindow = window.open('about:blank', 'next', 'width=800,height=500'); steam.real.close(); })()"
            % at
        )
        await self.see("", "good")
        self.assertGreater(await self.host("pulse()"), 0)
        await self.look()
        self.assertEqual(self.note("bad")["failures"], {"part": 2})
        self.assertEqual(self.note("good")["failures"], {})
        await self.quiet()


# Only what is written here; the tests of the borrowed class run in their own file.
def load_tests(loader, tests, pattern):
    own = [name for name in vars(OnTop) if name.startswith("test_")]
    return unittest.TestSuite(OnTop(name) for name in own)


if __name__ == "__main__":
    unittest.main()
