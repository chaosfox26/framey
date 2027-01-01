"""A plugin that makes a mistake on the page of a game: Steam's page stays, the others stay, and the plugin that did it is
counted, and stopped after three. On the stand-in for Steam, with the real React. Every plugin here is made up."""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

badge = rooms_case.badge
NONE = "export default () => ({});"
FAILS = "() => { throw new Error('made up'); }"


def drawn(change):
    """What it does with what Steam's own part drew. put() is for between "Play" and "Notes"."""
    line = 'box?.props.children.splice(1, 0, h(Badge, { key: "a" }));'
    code = badge("a")
    assert line in code
    return code.replace(line, "const put = it => box.props.children.splice(1, 0, it); " + change)


def entry(change):
    """What it does with the entry of the page in Steam's list."""
    head = rooms_case.PAGES_HEAD % {"name": "a"}
    return head + "routerHook.addPatch('/library/app/:appid', props => { %s });\n" % change + NONE


MISTAKES = {
    "an object as text": drawn("put(h('div', { key: 'a' }, { made: 'up' }))"),
    "an error as text": drawn("put(h('div', { key: 'a' }, new Error('x')))"),
    "a part that is not there": drawn("put(h(undefined, { key: 'a' }))"),
    "a control of Framey's, used wrongly": drawn("put(h(D.DropdownItem, { key: 'a', label: { made: 'up' }, rgOptions: [] }))"),
    "answers an object": drawn("return { made: 'up' }"),
    "answers later": drawn("return Promise.resolve(drawn)"),
    "puts in something that comes later": drawn("put(Promise.resolve('late'))"),
    "an async part": drawn("put(h(async () => 'late', { key: 'a' }))"),
    "its own renderFunc fails": entry("props.children.props.renderFunc = %s; return props;" % FAILS),
    "its own renderFunc in a copy fails": entry(
        "props.children = React.cloneElement(props.children, { renderFunc: %s }); return props;" % FAILS
    ),
    "its own renderFunc draws nothing": entry(
        "props.children.props.renderFunc = () => {}; return props;"
    ),
    "answers {} for the entry": entry("return {};"),
    "takes the path away": entry("delete props.path; return props;"),
    "takes the page away": entry("delete props.children;"),
    "puts an object in the page's place": entry("props.children = { made: 'up' };"),
    "puts a part that is not there in the page's place": entry("props.children = h(undefined);"),
}


class Mistakes(rooms_case.GameCase):
    async def stopped(self, pid):
        for _ in range(100):
            await self.look()
            if self.note(pid)["changes"] is False:
                return
            await asyncio.sleep(0.05)
        self.fail("it was not stopped: %s" % self.note(pid))

    async def test_every_mistake_stays_alone(self):
        self.assertEqual(await self.on("b", badge("b")), {"on": True})
        for name, code in MISTAKES.items():
            with self.subTest(name):
                await self.ask("steam.heard.length = 0; 1")
                self.assertEqual(await self.on("a", code), {"on": True})
                await self.ready()
                for n in range(3):
                    await self.open(700101 + n)
                    await self.shows("Play [b] Notes")
                await self.stopped("a")
                await self.look()
                self.assertEqual(self.note("a")["why"], "kept failing")
                self.assertEqual([self.note("b")["changes"], self.note("b")["failures"]], [True, {}])
                await self.go("/settings")
                await self.shows("settings")
                await self.rooms.turn_off("a")
                await self.open()
                await self.shows("Play [b] Notes")
                self.assertEqual(await self.ask("steam.heard"), [])

    async def test_two_at_fault_and_nobody_else(self):
        bad = MISTAKES["a part that is not there"]
        for name, code in (("a", bad), ("b", badge("b")), ("c", bad.replace("'a'", "'c'"))):
            self.assertEqual(await self.on(name, code), {"on": True})
        await self.ready()
        for n in range(3):
            await self.open(700101 + n)
            await self.shows("Play [b] Notes")
        await self.stopped("a")
        await self.stopped("c")
        self.assertEqual([self.note("b")["changes"], self.note("b")["failures"]], [True, {}])

    async def test_when_all_are_gone_no_list_of_steam_s_holds_anything_of_theirs(self):
        """React may throw a drawing away after a mistake and go on with an older list. Left changed, that one would keep
        the next plugin off the page."""
        await self.ask("steam.lists = []; 1")
        self.assertEqual(await self.on("b", badge("b")), {"on": True})
        self.assertEqual(await self.on("a", MISTAKES["a part that is not there"]), {"on": True})
        await self.ready()
        for n in range(3):
            await self.open(700101 + n)
            await self.shows("Play [b] Notes")
        self.assertGreater(await self.ask("steam.changed()"), 0)
        await self.rooms.turn_off("a")
        await self.rooms.turn_off("b")
        self.assertGreater(await self.ask("steam.lists.length"), 3)
        self.assertEqual(await self.ask("steam.changed()"), 0)

    async def test_an_error_of_steam_s_own_goes_to_steam_and_is_nobody_s_fault(self):
        await self.two()
        await self.shows("Play [b][a] Notes")
        await self.ask("steam.draw = () => { throw new Error('Steam has a bad day'); }; steam.redraw(); 1")
        await self.shows("STEAM'S PAGE IS REPLACED BY AN ERROR")
        await self.look()
        self.assertEqual([self.note(pid)["failures"] for pid in "ab"], [{}, {}])

    async def test_an_error_of_steam_s_own_that_passes_is_nobody_s_fault_either(self):
        await self.two()
        for n in range(4):
            await self.open(700101 + n % 3)
            await self.shows("Play [b][a] Notes")
            # It fails while React draws it, and once more as React makes sure. After that all is well.
            await self.ask(
                "steam.bad = 2; steam.draw = () => { if (steam.bad-- > 0) throw new Error('Steam has a bad moment'); return null; };"
                "steam.redraw(); 1"
            )
            await asyncio.sleep(0.3)
            self.assertLess(await self.ask("steam.bad"), 0, "it was not drawn again")
            self.assertNotIn("ERROR", await self.ask("steam.text()"))
        await self.look()
        for pid in "ab":
            self.assertEqual([self.note(pid)["changes"], self.note(pid)["failures"]], [True, {}])

    async def test_a_part_of_steam_s_that_is_a_class(self):
        await self.ask(
            "steam.Shelf = class extends steam.React.Component { render() { return steam.React.createElement('s', null, 'shelf'); } };"
            "steam.draw = () => steam.React.createElement(steam.Shelf, { key: 's' }); 1"
        )
        change = "const it = D.findInReactTree(drawn, x => x?.type === steam.Shelf); if (it) D.afterPatch(it, 'type', (args, out) => %s)"
        good = drawn(change % "h('s', null, 'my ', out)")
        self.assertEqual(await self.on("a", good), {"on": True})
        await self.ready()
        await self.open()
        await self.shows("Play my shelf Notes")
        await self.rooms.turn_off("a")
        await self.shows("Play shelf Notes")
        self.assertEqual(await self.on("a", drawn(change % "h(undefined)")), {"on": True})
        await self.ready()
        for n in range(3):
            await self.open(700101 + n)
            await self.shows("Play shelf Notes")
        await self.stopped("a")
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_a_plugin_may_put_a_part_of_its_own_around_the_page(self):
        code = entry(
            "const inside = props.children; props.children = h(() => h('u', null, '[around] ', inside), null); return props;"
        )
        self.assertEqual(await self.on("a", code), {"on": True})
        await self.ready()
        await self.open()
        await self.shows("[around] Play  Notes")
        await self.rooms.turn_off("a")
        await self.open()
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_a_slow_page_of_a_steam_that_keeps_its_list(self):
        """Framey looks for the list again after two seconds, and finds the same one with its own entry in it."""
        for name, code, text in (
            ("a badge", badge("a"), "[a]"),
            (
                "its own renderFunc",
                entry(
                    "const was = props.children.props.renderFunc;"
                    "props.children.props.renderFunc = (...a) => { steam.ran = (steam.ran || 0) + 1; return was(...a); }; return props;"
                ),
                "",
            ),
        ):
            with self.subTest(name):
                await self.ask("steam.keeps = true; steam.slow = 3000; 1")
                self.assertEqual(await self.on("a", code), {"on": True})
                await self.ready()
                await self.open()
                await self.shows("loading")
                await self.shows("Play %s Notes" % text)
                await self.ask("steam.slow = 0; 1")
                self.assertEqual(await self.on("b", badge("b")), {"on": True})
                await asyncio.sleep(0.5)
                await self.open(700102)
                await self.shows("Play [b]%s Notes" % text)
                await self.rooms.turn_off("b")
                await self.rooms.turn_off("a")
                await self.ask("steam.ran = 0; 1")
                await self.open(700103)
                await self.shows("Play  Notes")
                self.assertEqual(await self.ask("steam.ran"), 0, "a removed plugin still runs")
                self.assertEqual(await self.ask("steam.listeners()"), 1)


if __name__ == "__main__":
    unittest.main()
