"""What a plugin in a room finds of Steam's style names, and what it hears otherwise. In a real browser, on the stand-in
for Steam. The plugin and the names are made up."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import steam_standin as standin  # noqa: E402
from decky_runtime.steam import decky_plugins  # noqa: E402

LISTS = [{"TopCapsule": "made_capsule", "Enter": "made_enter"}, {"Featured": "made_featured"}]
PLUGIN = """
const R = window.SP_REACT, D = window.DFL, kept = [];
D.findModuleChild((...shown) => { kept.push(...shown); });
const list = D.findClassModule(m => m.Featured), callers = [];
// A plugin's file is strict and cannot ask this itself, but it can make a function that is not.
const ask = Function("callers", "return function who() { callers.push(who.caller); return false; }")(callers);
for (const name of ["findModule", "findModuleChild", "findModuleExport", "findModuleByExport", "findClassModule", "findVar"]) D[name](ask);
parent.steam.said = {
    header: D.appDetailsHeaderClasses.TopCapsule,
    featured: list.Featured,
    asked: callers.length > 5 && callers.every(it => it === null),
    mine: Object.getPrototypeOf(list) === Object.prototype,
    steams: kept.some(it => it instanceof parent.Object && !(Object.getPrototypeOf(it) === Object.prototype || Object.getPrototypeOf(it) === null)),
    menu: (Menu => { const was = Menu.prototype.render; Menu.prototype.render = function () { return was.call(this); }; return new Menu().render(); })(
        D.fakeRenderComponent(D.findModuleByExport(e => e?.toString && e.toString().includes("().LibraryContextMenu")).DrawMenu).type),
    count: D.findModule(m => m.TabCount && m.TabTitle).TabCount,
    root: String(D.getReactRoot(document.body)),
    bundled: String(R.__esModule), // What the tool that builds most plugins asks of each part.
};
export default () => ({ content: R.createElement("p", null, "made up") });
"""


class Names(unittest.TestCase):
    def setUp(self):
        if standin.missing():
            self.skipTest("NOT RUN: " + standin.missing())

    def test_a_plugin_finds_the_names_in_its_own_window_and_the_report_says_what_was_missing(self):
        # A Steam whose menus cannot be changed. How it is where they can: test_rooms_menu.py.
        with standin.StandIn("no menus") as steam:
            with mock.patch.object(decky_plugins.style_names, "lists", return_value=json.dumps(LISTS)):
                self.assertEqual(steam.ask(standin.with_decky("one"))["answer"], "found")
            url = steam.serve("names.js", PLUGIN)
            opened = steam.ask(
                "__frameyRooms.open(%s)" % json.dumps({"id": "names", "url": url}), 20
            )
            self.assertEqual(opened, {"ok": True})
            self.assertEqual(
                steam.ask("steam.said"),
                {
                    "header": "made_capsule",
                    "featured": "made_featured",
                    "asked": True,  # A search was called, and could not learn by whom.
                    "mine": True,
                    "steams": False,
                    "menu": None,  # There, so that the plugin starts, and empty.
                    "count": "fy-decky-tab-count",
                    "bundled": "undefined",
                    "root": "null",  # The plugin goes on without what it wanted to change by itself.
                },
            )
            (room,) = steam.ask("__frameyRooms.state().rooms")
            self.assertIn("Steam: the menu of a game [LibraryContextMenu]", room["missing"])
            self.assertIn("DFL.getReactRoot", room["missing"])
            self.assertEqual(room["absent"], [])
            words = steam.ask(
                "(() => { const spot = document.createElement('div'); document.body.append(spot);"
                " __frameyRooms.show('names', spot); return spot.textContent; })()"
            )
            self.assertIn("Missing here: ", words)
            self.assertIn("the menu of a game", words)
            self.assertNotIn("LibraryContextMenu", words)

    def test_a_plugin_that_leaves_out_window_listens_in_its_own_room_and_not_in_steams_page(self):
        plugin = """
const said = parent.steam.said = [], hear = event => said.push(event.type);
addEventListener("made-up", hear);
addEventListener("made-up-2", hear);
removeEventListener("made-up-2", hear);
parent.steam.fire = name => { parent.dispatchEvent(new parent.Event(name)); const steams = said.length; dispatchEvent(new Event(name)); return [steams, said.length]; };
export default () => ({});
"""
        for strict in (True, False):
            with self.subTest(strict=strict), standin.StandIn() as steam:
                code = standin.with_decky("one")
                steam.ask(code if strict else code.replace('"use strict";', "", 1))
                url = steam.serve("bare.js", plugin)
                self.assertEqual(
                    steam.ask(
                        "__frameyRooms.open(%s)" % json.dumps({"id": "bare", "url": url}), 20
                    ),
                    {"ok": True},
                )
                self.assertEqual(steam.ask("steam.fire('made-up')"), [0, 1])
                self.assertEqual(steam.ask("steam.fire('made-up-2')"), [1, 1])
                steam.ask("__frameyRooms.close('bare')")
                self.assertEqual(
                    steam.ask("(dispatchEvent(new Event('made-up')), steam.said)"), ["made-up"]
                )


if __name__ == "__main__":
    unittest.main()
