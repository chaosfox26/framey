"""Rooms in a real browser, on the stand-in for Steam: guards, lending, the order of removal, the old host, memory.

Every plugin here is made up. The watcher, which ends a freeze, has its own file: test_decky_rooms_watcher.py."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steam_standin as standin  # noqa: E402

STEAM = Path(__file__).resolve().parents[1] / "decky_runtime/steam"
CODE = "\n".join(
    (STEAM / name).read_text(encoding="utf-8")
    for name in ("layout.js", "room-guards.js", "room.js", "room-host.js")
)
TABLE = (STEAM / "layout-table.json").read_text(encoding="utf-8")
WAIT = "await new Promise(done => setTimeout(done, %d));"


def install(service, more="{}"):
    return "(() => { %s\nreturn installFrameyRooms(%s, %s, %s); })()" % (
        CODE,
        json.dumps(service),
        TABLE,
        more,
    )


def plugin(body, head=""):
    """A made-up plugin's file. It reports to `steam.said`, so that a test can see what ran."""
    return (
        "const R = window.SP_REACT, h = R.createElement, said = parent.steam.said ||= [];\n"
        "%s\nexport default () => (%s);\n" % (head, body)
    )


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class Rooms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steam = standin.StandIn()
        cls.steam.__enter__()
        cls.addClassCleanup(cls.steam.__exit__)
        # The stand-in loads its last part a moment after a game's page first came up. A test must not take that for
        # something left over.
        cls.steam.ask(
            "(async () => { steam.way.push('/library/app/700101');"
            " while (!window.gameDetails) await new Promise(e => setTimeout(e, 20)); })()"
        )

    def setUp(self):
        self.steam.ask(
            "(async () => { await window.__frameyRooms?.close(); steam.said = []; steam.heard.length = 0;"
            " steam.draw = () => null; steam.go = false; steam.tick = null; steam.way.push('/library/app/700101'); })()"
        )
        said = self.steam.ask(install("one"))
        self.assertEqual(said, {"answer": "found", "missing": []})

    def open(self, name, code, **more):
        url = self.steam.serve(name + ".js", code)
        return self.steam.ask(
            "__frameyRooms.open(%s)" % json.dumps({"id": name, "url": url, **more}), 20
        )

    def js(self, body, limit=10):
        return self.steam.ask("(async () => { %s })()" % body, limit)

    def note(self, name):
        return next(r for r in self.steam.ask("__frameyRooms.state()")["rooms"] if r["id"] == name)

    # ---------- a plugin runs ----------

    def test_a_plugin_draws_its_panel_with_steams_react_and_goes_without_a_trace(self):
        before = self.steam.ask("Object.keys(window).sort()")
        code = plugin(
            "{ content: h(Panel), onDismount() { said.push('bye'); } }",
            "function Panel() { const [n, set] = R.useState(0); return h('button', { onClick: () => set(n + 1) }, 'pressed ' + n); }",
        )
        self.assertEqual(self.open("panel", code), {"ok": True})
        text = self.js(
            "window.spot = document.body.appendChild(document.createElement('div')); __frameyRooms.show('panel', spot);"
            + WAIT % 200
            + "spot.querySelector('button').click();"
            + WAIT % 200
            + "return spot.textContent;"
        )
        self.assertEqual(text, "pressed 1")
        self.assertTrue(
            self.steam.ask(
                "document.querySelector('iframe').contentWindow.SP_REACT.useState === steam.React.useState"
            )
        )
        self.js("await __frameyRooms.close('panel')")
        self.assertEqual(
            self.steam.ask(
                "[spot.childNodes.length, document.querySelectorAll('iframe').length, steam.said]"
            ),
            [0, 0, ["bye"]],
        )
        self.js("spot.remove(); delete window.spot; await __frameyRooms.close()")
        self.assertEqual(self.steam.ask("Object.keys(window).sort()"), before)
        self.assertEqual(
            self.steam.ask(
                "[!!window.__frameyRooms, document.querySelectorAll('[data-framey-room]').length, steam.listeners()]"
            ),
            [False, 0, 1],
        )

    def test_a_plugin_of_several_files_from_frameys_address(self):
        self.steam.serve("lib/words.js", "export const word = 'from the second file';")
        self.steam.serve("lib/later.js", "export const later = 'and a third, later';")
        code = plugin(
            "{ onDismount() {} }",
            "import { word } from './lib/words.js'; said.push(word); import('./lib/later.js').then(x => said.push(x.later));",
        )
        self.assertEqual(self.open("files", code), {"ok": True})
        self.assertEqual(
            self.js(WAIT % 300 + "return steam.said"),
            ["from the second file", "and a third, later"],
        )

    def test_a_plugin_that_cannot_start_leaves_nothing_and_names_what_it_missed(self):
        for name, code in (
            ("throws", "throw new Error('no')"),
            ("empty", "export default 5"),
            ("broken", "export default (("),
        ):
            with self.subTest(name):
                self.assertFalse(self.open(name, code)["ok"])
        said = self.open("lacks", plugin("window.SP_REACTDOM.hydrateRoot(1)"))
        self.assertEqual(said, {"ok": False, "absent": ["hydrateRoot"]})
        self.assertEqual(
            self.steam.ask(
                "[document.querySelectorAll('iframe').length, __frameyRooms.state().rooms]"
            ),
            [0, []],
        )

    # ---------- the guards ----------

    def in_steam(self, name, head):
        """A plugin whose part `Badge` stands in Steam's own game page, as ProtonDB Badges does it."""
        code = plugin(
            "{ onDismount() { said.push('bye'); } }",
            head + "\nparent.steam.badge = () => h(Badge);",
        )
        self.assertEqual(self.open(name, code), {"ok": True})
        self.js("steam.draw = steam.badge; steam.redraw();" + WAIT % 200)

    def text(self):
        return self.steam.ask("steam.text()")

    def test_a_failing_part_in_steams_page_vanishes_alone(self):
        self.in_steam(
            "bad",
            "let bad = false; parent.steam.spoil = () => { bad = true; }; function Badge() { if (bad) throw new Error('mine'); return 'BADGE'; }",
        )
        self.assertEqual(self.text(), "Play BADGE Notes")
        self.js("steam.spoil(); steam.redraw();" + WAIT % 200)
        self.assertEqual(self.text(), "Play  Notes")
        self.assertEqual(self.note("bad")["failures"], {"part": 1})
        self.assertEqual(self.steam.ask("steam.heard"), [], "nothing reaches Steam's error reports")

    def test_every_kind_of_part_is_guarded_and_works(self):
        self.in_steam(
            "kinds",
            """
            const Memo = R.memo(() => 'memo '), Fwd = R.forwardRef((p, ref) => h('b', { ref }, 'forward ')), Lazy = R.lazy(async () => ({ default: () => 'lazy ' }));
            class Old extends R.Component { render() { return 'class '; } }
            const box = R.createRef(), Ctx = R.createContext('');
            function Badge() { R.useEffect(() => { setTimeout(() => said.push(box.current?.textContent), 700); }, []);
                return h(R.Suspense, { fallback: '' }, h(Memo), h(Fwd, { ref: box }), h(Lazy), h(Old), h(Ctx.Provider, { value: 'context' }, h(Ctx.Consumer, null, v => v)), window.SP_JSX.jsx(Memo, {}, 'k')); }""",
        )
        self.js(WAIT % 800)  # React holds a waiting part back for a third of a second.
        self.assertEqual(self.text(), "Play memo forward lazy class contextmemo  Notes")
        self.assertEqual(self.steam.ask("steam.said"), ["forward "])

    def test_a_failing_class_of_every_descent_vanishes_alone(self):
        for name, base in (
            ("one", "R.Component"),
            ("two", "R.PureComponent"),
            ("three", "parent.steam.React.Component"),
            ("four", "Mid"),
        ):
            with self.subTest(base):
                self.in_steam(
                    "class-" + name,
                    "class Mid extends R.Component {}\nclass Badge extends %s { render() { throw new Error('mine'); } }"
                    % base,
                )
                self.assertEqual(self.text(), "Play  Notes")
                self.assertEqual(self.note("class-" + name)["failures"], {"part": 1})

    def test_steams_own_classes_are_left_alone(self):
        self.js("steam.Own = class extends steam.React.Component { render() { return 'own'; } }")
        self.in_steam(
            "uses",
            "function Badge() { const it = h(parent.steam.Own); said.push(it.type === parent.steam.Own); return it; }",
        )
        self.assertEqual([self.text(), self.steam.ask("steam.said[0]")], ["Play own Notes", True])

    def test_failures_in_handlers_effects_refs_and_goodbyes_stay_with_the_plugin(self):
        self.in_steam(
            "loud",
            """
            class Old extends R.Component { componentWillUnmount() { throw new Error('class end'); } render() { return 'x'; } }
            function Badge() {
                R.useEffect(() => () => { said.push('effect end'); throw new Error('effect end'); }, []);
                return h('button', { id: 'press', ref: () => () => { throw new Error('ref end'); }, onClick() { said.push('clicked'); throw new Error('click'); } }, h(Old)); }
            setTimeout(() => { throw new Error('timer'); }, 0); Promise.reject(new Error('promise'));""",
        )
        self.js(
            "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow.document.getElementById('press').click();"
            "steam.draw = () => null; steam.redraw();" + WAIT % 300
        )
        self.assertEqual(self.text(), "Play  Notes")
        self.assertEqual(self.steam.ask("steam.said"), ["clicked", "effect end"])
        self.assertEqual(self.note("loud")["failures"], {"handler": 1, "timer": 2, "goodbye": 3})
        self.assertEqual(self.steam.ask("steam.heard"), [])

    def test_a_part_keeps_its_state_when_steam_redraws(self):
        self.in_steam(
            "state",
            "function Badge() { const [n, set] = R.useState(0); R.useEffect(() => { said.push('new'); set(7); }, []); return 'n' + n; }",
        )
        self.js("steam.redraw();" + WAIT % 100 + "steam.redraw();" + WAIT % 100)
        self.assertEqual([self.text(), self.steam.ask("steam.said")], ["Play n7 Notes", ["new"]])

    def test_three_failures_take_the_changes_off_and_leave_the_plugin(self):
        code = plugin("{}", "parent.steam.lend = () => { throw new Error('call'); };")
        self.open("thrice", code)
        self.js(
            "const room = __frameyRooms.room('thrice'); room.whenClosing('undo', () => steam.said.push('undone')); room.whenClosing('redraw', () => steam.said.push('redrawn'));"
            "window.lent = room.lend(steam.lend); lent(); lent();"
        )
        self.assertEqual(self.steam.ask("steam.said"), [])
        self.js("lent(); delete window.lent")
        self.assertEqual(self.steam.ask("steam.said"), ["undone", "redrawn"])
        note = self.note("thrice")
        self.assertEqual(
            (note["state"], note["changes"], note["why"]), ("open", False, "kept failing")
        )

    # ---------- meeting Steam's things ----------

    def test_steams_kinds_count_as_the_plugins_own(self):
        self.open(
            "kinds2",
            plugin(
                "{}",
                """
            const w = parent; class Mine extends Error {}
            said.push([new w.Map() instanceof Map, w.steamList instanceof Array, new w.Error('') instanceof Error, w.document.body instanceof HTMLElement,
                new Map() instanceof Map, new w.Set() instanceof Map, new w.Error('') instanceof Mine, new Mine() instanceof Mine, new Mine() instanceof Error, null instanceof Object]);""",
            ).replace("w.steamList", "w.eval('[]')"),
        )
        self.assertEqual(
            self.steam.ask("steam.said[0]"),
            [True, True, True, True, True, False, False, True, True, False],
        )

    def test_shared_names_reach_other_rooms_and_go_with_their_owner(self):
        self.open("giver", plugin("{}", "window.MicroSDeck = { cards: 2 }; window.private = 1;"))
        self.open(
            "taker",
            plugin(
                "{}",
                "said.push(window.MicroSDeck?.cards, window.private ?? null); parent.steam.look = () => window.MicroSDeck?.cards ?? null;",
            ),
        )
        self.assertEqual(
            self.steam.ask("[steam.said, steam.look(), 'MicroSDeck' in window]"),
            [[2, None], 2, False],
        )
        self.js("await __frameyRooms.close('giver')")
        self.assertIsNone(self.steam.ask("steam.look()"))

    def test_what_steams_react_lacks_stays_absent_and_is_noted(self):
        self.open(
            "asks",
            plugin(
                "{}",
                "said.push('hydrateRoot' in window.SP_REACTDOM, typeof window.SP_REACTDOM.hydrateRoot, typeof window.SP_REACTDOM.createRoot, typeof window.SP_REACTDOM.createPortal, typeof R.createFactory);",
            ),
        )
        self.assertEqual(
            self.steam.ask("steam.said"), [False, "undefined", "function", "function", "undefined"]
        )
        self.assertEqual(self.note("asks")["absent"], ["hydrateRoot", "createFactory"])

    # ---------- the way out ----------

    def test_the_order_of_removal_and_a_failing_stage(self):
        self.open(
            "order",
            plugin(
                "{ content: h(Panel), async onDismount() { said.push('goodbye'); await new Promise(e => setTimeout(e, 50)); said.push('goodbye ends'); throw new Error('x'); } }",
                "function Panel() { R.useEffect(() => () => said.push('unmounted'), []); return h('input', { autoFocus: true, onBlur: () => said.push('left the field') }); }\nparent.steam.fn = () => { said.push('called'); };",
            ),
        )
        said = self.js(
            """const room = __frameyRooms.room('order'); const lent = room.lend(steam.fn); lent();
            for (const stage of ['undo', 'redraw', 'listeners', 'line']) room.whenClosing(stage, () => { steam.said.push(stage); lent(); throw new Error(stage); });
            const spot = document.body.appendChild(document.createElement('div')); __frameyRooms.show('order', spot);"""
            + WAIT % 200
            + """spot.querySelector('input').focus();
            await __frameyRooms.close('order'); lent(); spot.remove(); return [steam.said, document.querySelectorAll('iframe').length, room.state(), room.held()];"""
        )
        self.assertEqual(
            said,
            [
                [
                    "called",
                    "undo",
                    "called",
                    "redraw",
                    "called",
                    "left the field",
                    "goodbye",
                    "goodbye ends",
                    "listeners",
                    "unmounted",
                    "line",
                ],
                0,
                "closed",
                0,
            ],
        )

    def test_a_goodbye_that_never_ends_waits_two_seconds(self):
        self.open("slow", plugin("{ onDismount: () => new Promise(() => {}) }"))
        ms = self.js(
            "const from = performance.now(); await __frameyRooms.close('slow'); return performance.now() - from;"
        )
        self.assertTrue(1900 < ms < 3500, ms)
        self.assertEqual(self.steam.ask("document.querySelectorAll('iframe').length"), 0)

    def test_drop_runs_none_of_the_plugins_code(self):
        self.in_steam(
            "frozen",
            "class Old extends R.Component { componentWillUnmount() { said.push('ran'); } render() { return 'x'; } }\nfunction Badge() { R.useEffect(() => () => said.push('ran'), []); return h(Old); }",
        )
        said = self.js(
            """const room = __frameyRooms.room('frozen'); room.whenClosing('undo', () => { steam.draw = () => null; }); room.whenClosing('redraw', () => steam.redraw());
            const lent = room.lend(document.querySelector('iframe').contentWindow.Function("parent.steam.said.push('ran')"));
            const now = [__frameyRooms.drop(['frozen']), document.querySelectorAll('iframe').length]; lent();"""
            + WAIT % 300
            + "return [now, steam.said, steam.text(), __frameyRooms.state().rooms];"
        )
        self.assertEqual(said, [[1, 0], [], "Play  Notes", []])

    def test_a_host_of_an_older_framey_is_removed_not_taken_over(self):
        self.open("left", plugin("{ onDismount() { said.push('bye'); } }"))
        self.assertEqual(self.steam.ask(install("one"))["answer"], "found")
        self.assertEqual(
            len(self.steam.ask("__frameyRooms.state().rooms")),
            1,
            "the same Framey again: its rooms stay",
        )
        self.assertEqual(self.steam.ask(install("two"))["answer"], "found")
        self.assertEqual(
            self.steam.ask(
                "[__frameyRooms.service, __frameyRooms.state().rooms, document.querySelectorAll('iframe').length, document.querySelectorAll('[data-framey-room]').length, steam.said]"
            ),
            ["two", [], 0, 1, ["bye"]],
        )
        self.js(
            "window.__frameyRooms.close(); Object.defineProperty(window, '__frameyRooms', { value: { service: 'x', close() { throw new Error('half dead'); } }, configurable: true });"
            "const old = document.body.appendChild(document.createElement('iframe')); old.setAttribute('data-framey-room', 'old');"
        )
        self.assertEqual(self.steam.ask(install("three"))["answer"], "found")
        self.assertEqual(
            self.steam.ask("[__frameyRooms.service, document.querySelectorAll('iframe').length]"),
            ["three", 0],
        )

    def test_a_host_that_hears_nothing_takes_everything_out(self):
        self.js("await __frameyRooms.close()")
        self.steam.ask(install("alone").replace("ALONE = 5 * 60000", "ALONE = 700"))
        self.open("lonely", plugin("{ onDismount() { said.push('bye'); } }"))
        self.js("__frameyRooms.pulse();" + WAIT % 400 + "__frameyRooms.pulse();" + WAIT % 400)
        self.assertTrue(
            self.steam.ask("!!window.__frameyRooms"), "each question starts the wait again"
        )
        self.js(WAIT % 900)
        self.assertEqual(
            self.steam.ask(
                "[!!window.__frameyRooms, document.querySelectorAll('[data-framey-room]').length, steam.said]"
            ),
            [False, 0, ["bye"]],
        )

    def test_the_drawing_test(self):
        self.assertTrue(
            self.js("__frameyRooms.raise();" + WAIT % 200 + "return __frameyRooms.draws();")
        )
        self.assertEqual(
            self.js(
                "__frameyRooms.raise(); __frameyRooms.raise(); const at = __frameyRooms.draws(); return at;"
            ),
            False,
        )

    def test_nothing_ticks_in_the_page_while_rooms_rest(self):
        self.open("rest", plugin("{}"))
        ticks = self.js(
            "const kept = [setTimeout, setInterval, requestAnimationFrame], [late, often, frame] = kept; let n = 0; window.setTimeout = (...a) => (n++, late(...a)); window.setInterval = (...a) => (n++, often(...a)); window.requestAnimationFrame = f => (n++, frame(f));"
            "await new Promise(done => late(done, 1500)); [window.setTimeout, window.setInterval, window.requestAnimationFrame] = kept; return n;"
        )
        self.assertEqual(ticks, 0)


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class RoomsWithoutALayout(unittest.TestCase):
    def test_steam_changed_no_room_opens_and_nothing_stays(self):
        for shape in ("renamed react", "no drawing part", "two reacts"):
            with self.subTest(shape), standin.StandIn(shape) as steam:
                before = steam.ask("Object.keys(window).length")
                said = steam.ask(install("one"))
                self.assertIn(said["answer"], ("not found", "not sure"))
                self.assertTrue(said["missing"])
                self.assertEqual(
                    steam.ask(
                        "[!!window.__frameyRooms, document.querySelectorAll('[data-framey-room]').length, Object.keys(window).length]"
                    ),
                    [False, 0, before],
                )


if __name__ == "__main__":
    unittest.main()
