"""The layout module in a real browser, on the stand-in for Steam's page: renamed, doubled, missing and late parts."""

import json
import os
import pwd
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guard  # noqa: E402
import steam_standin as standin  # noqa: E402

STEAM = Path(__file__).resolve().parents[1] / "decky_runtime/steam"
LAYOUT = (STEAM / "layout.js").read_text(encoding="utf-8")
TABLE = json.loads((STEAM / "layout-table.json").read_text(encoding="utf-8"))
ALL = "(async () => { const said = {}; for (const name of Object.keys(table.parts)) said[name] = (await layout.find(name)).answer; return said; })()"


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class LayoutInABrowser(unittest.TestCase):
    def steam(self, shape="usual", table=TABLE):
        steam = standin.StandIn(shape)
        steam.__enter__()
        self.addCleanup(steam.__exit__)
        steam.ask(
            "window.table = %s; window.layout = (() => { %s; return createFrameyLayout({ window, table }); })(); 1"
            % (json.dumps(table), LAYOUT)
        )
        return steam

    def test_everything_in_its_place(self):
        steam = self.steam()
        self.assertEqual(set(steam.ask(ALL).values()), {"found"})
        self.assertEqual(steam.ask("layout.needs('rooms')"), {"answer": "found", "missing": []})
        self.assertEqual(steam.ask("layout.find('react').then(x => x.value === steam.React)"), True)
        self.assertEqual(steam.ask("layout.place()"), "/library/home")
        self.assertEqual(
            steam.ask("'ranLate' in window"),
            False,
            "looking must not run a file that Steam has not run",
        )
        self.assertEqual(steam.ask("steam.listeners()"), 1, "only Steam's own listener")

    def test_renamed(self):
        steam = self.steam("renamed react")
        said = steam.ask(ALL)
        self.assertEqual({name for name, answer in said.items() if answer != "found"}, {"react"})
        self.assertEqual(said["react"], "not found")
        self.assertEqual(self.steam("renamed store").ask(ALL)["games"], "not found")
        self.assertEqual(self.steam("renamed route").ask(ALL)["router"], "not found")

    def test_doubled(self):
        self.assertEqual(self.steam("two reacts").ask(ALL)["react"], "not sure")
        self.assertEqual(self.steam("two routers").ask(ALL)["router"], "not sure")

    def test_missing(self):
        steam = self.steam("no drawing part")
        self.assertEqual(
            steam.ask("layout.needs('rooms')"), {"answer": "not found", "missing": ["drawing"]}
        )

    def test_steam_still_starting(self):
        steam = self.steam("slow start")
        said = steam.ask(ALL)
        self.assertEqual(
            {said[name] for name in ("client", "games", "main-window", "router")},
            {"not loaded yet"},
        )
        steam.ask("steam.start(); layout.recheck(); 1")
        steam.ask("new Promise(done => setTimeout(done, 300))")
        self.assertEqual(set(steam.ask(ALL).values()), {"found"})

    def test_late(self):
        table = json.loads(json.dumps(TABLE))
        table["parts"]["details"] = {
            "what": "made up",
            "kind": "global",
            "path": "gameDetails",
            "has": {"open": "function"},
            "when": "page:/library/app/:appid",
        }
        steam = self.steam(table=table)
        self.assertEqual(steam.ask("layout.find('details').then(x => x.answer)"), "not loaded yet")
        steam.ask(
            "window.said = null; layout.whenLoaded('details').then(x => { said = x.answer; }); steam.way.push('/library/app/700101'); 1"
        )
        self.assertEqual(
            steam.ask("new Promise(done => setTimeout(() => done(said), 2000))"), "found"
        )
        self.assertEqual(steam.ask("steam.listeners()"), 1, "the layout has let go of Steam again")

        gone = self.steam("late never", table)
        gone.ask(
            "window.said = null; layout.whenLoaded('details').then(x => { said = x.answer; }); steam.way.push('/library/app/700101'); 1"
        )
        self.assertIsNone(gone.ask("said"))
        self.assertEqual(
            gone.ask("new Promise(done => setTimeout(() => done(said), 13500))", 20), "not found"
        )

    def test_dispose_leaves_nothing(self):
        steam = self.steam()
        before = steam.ask("Object.keys(window).length")
        steam.ask("layout.onTurn(() => {}); 1")
        self.assertEqual(steam.ask("steam.listeners()"), 2)
        steam.ask("layout.dispose(); 1")
        self.assertEqual(steam.ask("steam.listeners()"), 1)
        self.assertEqual(steam.ask("Object.keys(window).length"), before)


INSTALLED = (
    Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local/share/Steam/steamui"
)  # Read only, also in a sealed room.


@unittest.skipIf(guard.active(), "the test guard keeps the real Steam's files closed")
@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
@unittest.skipUnless((INSTALLED / "library.js").is_file(), "NOT RUN: Steam is not installed here")
class LayoutOnSteamsOwnFiles(unittest.TestCase):
    """The files Steam starts with, read from this computer and shown only to the test browser. Its big file is left
    out, so Steam itself does not start; what is tested is that its drawing library is found in its real form."""

    def test_the_drawing_library_is_found_and_draws(self):
        index = (INSTALLED / "index.html").read_text(encoding="utf-8")
        names = set(re.findall(r'"/((?:chunk~\w+|library)\.js)\?', index))
        head = (
            "".join(re.findall(r'<link rel="modulepreload"[^>]*>', index))
            + re.search(r'<script type="module"[^>]*></script>', index)[0]
        )
        stand = (
            "<script>const any=new Proxy(function(){},{get:(t,k)=>k===Symbol.toPrimitive?()=>'':k==='then'?undefined:any,apply:()=>any});"
            "window.SteamClient=any;window.steam={ready:true,text:()=>'yes'};</script>"
        )
        steam = standin.StandIn()
        steam.files.clear()
        steam.files["/"] = (
            "<!doctype html><html><head><title>SharedJSContext</title>"
            + stand
            + head
            + "</head><body><div id='root'></div></body></html>"
        )
        for name in names:
            steam.files["/" + name] = (INSTALLED / name).read_text(
                encoding="utf-8", errors="replace"
            )
        with steam:
            steam.ask(
                "window.table = %s; window.layout = (() => { %s; return createFrameyLayout({ window, table }); })(); 1"
                % (json.dumps(TABLE), LAYOUT)
            )
            self.assertEqual(steam.ask("layout.needs('rooms')"), {"answer": "found", "missing": []})
            drawn = """(async () => { const [react, drawing, jsx] = await Promise.all(["react", "drawing", "jsx"].map(async n => (await layout.find(n)).value));
                const box = document.createElement("div"); const root = drawing.createRoot(box); root.render(jsx.jsx("b", { children: "drawn" }));
                await new Promise(done => setTimeout(done, 300)); const said = box.textContent; root.unmount(); return said + react.version; })()"""
            self.assertRegex(steam.ask(drawn), r"^drawn19\.")


if __name__ == "__main__":
    unittest.main()
