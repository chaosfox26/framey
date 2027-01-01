"""Whole Decky plugins in their rooms: imported as from the store, with Decky's controls, their own helper, events and a
panel in another window. On the stand-in for Steam, in a real browser. Every plugin here is made up."""

import asyncio
import base64
import hashlib
import io
import json
import sys
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import fy_access  # noqa: E402
import fy_image  # noqa: E402
import rooms_case  # noqa: E402
import steam_standin as standin  # noqa: E402
from decky_runtime import code, importer, runtime  # noqa: E402
from inside_steam import rooms  # noqa: E402

API = "window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2, %s)"
# As Decky's own template builds one today, and as it did before.
MODERN = """
const { call, callable, addEventListener, removeEventListener, toaster, fetchNoCors, openFilePicker } = API;
const React = window.SP_REACT, h = React.createElement, D = window.DFL, said = parent.steam.said ||= [];
%s
export default () => (%s);
"""
OLDER = "(function (D, React) { const said = parent.steam.said ||= []; return function (server) { return (%s); }; })(DFL, SP_REACT)"
MARK = "0123456789abcdef"
HELPER = """
import decky
class Plugin:
    async def _main(self):
        self.count = 0
    async def add(self, by, why=""):
        self.count += by
        await decky.emit("added", self.count, why)
        return {"count": self.count}
    async def save(self, word):
        open(decky.DECKY_PLUGIN_SETTINGS_DIR + "/saved", "w").write(word)
    async def fails(self):
        raise ValueError("made up")
"""
COUNTER = """
const add = callable("add");
function Panel() {
    const { steam } = parent, [n, set] = React.useState(0), [heard, hear] = React.useState("");
    React.useEffect(() => { const f = addEventListener("added", (count, why) => hear(why + count)); steam.listening = (steam.listening || 0) + 1;
        return () => { removeEventListener("added", f); steam.listening--; }; }, []);
    return h(D.PanelSection, { title: "Made-up counter" },
        h(D.ButtonItem, { onClick: async () => set((await add(2, "now ")).count) }, "count " + n),
        h("i", null, heard),
        h(D.ToggleField, { label: "Lamp", checked: false, onChange: on => said.push(["lamp", on]) }));
}"""


def packed(name, files, module=True):
    raw = io.BytesIO()
    about = {"version": "1.0.0", **({"type": "module"} if module else {})}
    with zipfile.ZipFile(raw, "w") as bundle:
        bundle.writestr(
            "t/plugin.json",
            json.dumps({"name": name, "flags": [], **({"api_version": 2} if module else {})}),
        )
        bundle.writestr("t/package.json", json.dumps(about))
        for path, text in files.items():
            bundle.writestr("t/" + path, text)
    return raw.getvalue()


def modern(name, content, head=""):
    return (MODERN % (head, content)).replace("API", API % json.dumps(name), 1)


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class Plugins(rooms_case.RoomsCase):
    def framey(self, times=rooms_case.QUICK):
        made = super().framey(times)
        host = made.host
        folder = self.file.parent
        self.helpers, self.asked = {}, []
        (folder / "plugins").mkdir(exist_ok=True)

        async def core(method, arg):
            self.asked.append((method, arg))
            if (
                method == "fetch"
            ):  # As fy_pieces.py answers when everything fits into the first piece.
                self.assertEqual(arg["do"], "open")
                b64 = base64.b64encode(("from " + arg["url"]).encode()).decode()
                return {"job": "1", "status": 200, "headers": {}, "b64": b64, "done": True}
            return {"requested": True}

        async def backend(pid, method, arg):
            return await (await self.helper(pid)).call(method, arg)

        for name, value in {
            "PLUGINS": folder / "plugins",
            "plugin_dir": lambda pid: folder / "plugins" / pid,
            "manifest": lambda at: json.loads((Path(at) / "plugin.json").read_text()),
            "TOKS": {},
            "CORE_TOK": "core",
            "NOAUTH": fy_access.NOAUTH,
            "ok_id": lambda pid: isinstance(pid, str),
            "enabled": lambda pid: True,
            "use": lambda name: None,
            "new_tok": lambda pid: (
                host.TOKS.setdefault("made-for-" + pid, pid) and "made-for-" + pid
            ),
            "core": core,
            "backend": backend,
        }.items():
            setattr(host, name, value)
        for name in ("authorize", "backend_ok", "payload_max"):
            setattr(host, name, lambda arg, fn=getattr(fy_access, name): fn(host, arg))
        self.addAsyncCleanup(self.end, host)
        return made

    async def end(self, host):
        for helper in self.helpers.values():
            await helper.stop()
        await code.shutdown(host)

    async def helper(self, pid):
        """The plugin's own program, here inside the test."""
        if pid not in self.helpers:
            at = self.file.parent
            dirs = types.SimpleNamespace(
                **{name: at / pid / name for name in ("config", "data", "logs")}
            )
            for path in vars(dirs).values():
                path.mkdir(parents=True)
            api = types.SimpleNamespace(
                PLUGIN=pid,
                dirs=dirs,
                log=lambda *words: None,
                events=types.SimpleNamespace(
                    emit=lambda name, arg=None: self.rooms.tell(pid, name, arg)
                ),
            )
            made = runtime._BackendAdapter(at / "plugins" / pid / "vendor/decky", api)
            await made.start()
            self.helpers[pid] = made
        return self.helpers[pid]

    def put(self, pid, name, files, module=True):
        raw = packed(name, files, module)
        at = self.file.parent / "plugins" / pid
        importer.import_plugin(raw, hashlib.sha256(raw).hexdigest(), at, pid)
        # Framey's address answers Steam's page only. Here that is the stand-in's.
        code._state(self.rooms.host).server.origin = self.steam.origin

    async def on(self, pid, by=None):
        by = by or self.rooms
        plugin = rooms.Plugin(pid, pid.title(), ("Your games",), True)
        by.agree(plugin)
        return await by.turn_on(plugin)

    async def panel(self, pid, own_window=False):
        """Its panel where Framey's window has marked the place. Framey is in Steam's main window here, or has its own."""
        window = (
            "(window.__frameyPanelHost = { popup: window.open('about:blank', 'framey', 'width=600,height=500') }).popup"
            if own_window
            else "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow"
        )
        await self.ask(
            "(() => { const { document } = %s; steam.spot?.remove();"
            " steam.spot = document.body.appendChild(document.createElement('section'));"
            " steam.spot.setAttribute('data-framey-place', '%s'); steam.spot.style.height = '400px';"
            " steam.main = () => steam.spot.querySelector('iframe')?.contentDocument.querySelector('main') ?? steam.spot; })()"
            % (window, MARK)
        )
        return await self.rooms.show(pid, MARK)

    async def reads(self, words, where="steam.main().textContent"):
        now = None
        for _ in range(60):
            now = await self.ask(where)
            if now and words in now:
                return
            await asyncio.sleep(0.05)
        self.assertIn(words, now or "")

    async def listening(self):
        """The counter's panel hears its helper. React adds a listener only after it has drawn the panel."""
        await self.reads("1", "String(steam.listening)")

    async def press(self, words):
        await self.ask(
            "[...steam.main().querySelectorAll('button')].find(x => x.textContent.includes(%s)).click()"
            % json.dumps(words)
        )

    # ---------- a plugin works ----------

    async def test_a_plugin_with_a_helper_calls_it_hears_it_and_draws_with_deckys_controls(self):
        self.put(
            "clock",
            "Night Clock",
            {
                "dist/index.js": modern("Night Clock", "{ content: h(Panel) }", COUNTER),
                "main.py": HELPER,
            },
        )
        self.assertEqual(await self.on("clock"), {"on": True})
        self.assertEqual(await self.panel("clock"), "")
        await self.reads("count 0")
        await self.listening()
        await self.press("count")
        await self.reads("count 2")
        await self.reads("now 2")
        await self.ask("steam.main().querySelector('input[type=checkbox]').click()")
        self.assertEqual(await self.ask("steam.said"), [["lamp", True]])
        # The window closes and opens again: the plugin went on meanwhile, and its panel begins anew.
        self.assertEqual(await self.rooms.show("clock", ""), "")
        self.assertEqual(await self.ask("steam.spot.childNodes.length"), 0)
        self.assertEqual(await self.panel("clock"), "")
        await self.listening()
        await self.press("count")
        await self.reads("now 4")
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_what_framey_says_about_older_files_counts_as_read_only_with_the_panel_open(self):
        from decky_runtime.compat.decky_backend import DeckyBackend

        early = "void add(0).then(() => said.push('early'));"  # As it loads, with no panel yet.
        self.put(
            "clock",
            "Night Clock",
            {
                "dist/index.js": modern("Night Clock", "{ content: h(Panel) }", COUNTER + early),
                "main.py": HELPER,
            },
        )
        moved = mock.patch.object(DeckyBackend, "news", lambda self: "A copy is in ~/made-up.")
        with moved, mock.patch.object(DeckyBackend, "heard") as heard:
            self.assertEqual(await self.on("clock"), {"on": True})
            await self.reads("early", "String(steam.said)")
            heard.assert_not_called()
            self.assertEqual(await self.panel("clock"), "")
            await self.reads("A copy is in ~/made-up.", "steam.spot.textContent")  # Above its page.
            await self.press("count")  # Its answer comes after that of the line before.
            await self.reads("count 2")
            heard.assert_called_once_with()

    async def test_it_runs_once_and_an_event_for_a_halted_page_comes_later(self):
        count = COUNTER + "\nparent.steam.ran = (parent.steam.ran || 0) + 1;"
        self.put(
            "clock",
            "Night Clock",
            {
                "dist/index.js": modern("Night Clock", "{ content: h(Panel) }", count),
                "main.py": HELPER,
            },
        )
        self.assertEqual(await self.on("clock"), {"on": True})
        await self.panel("clock")
        await self.reads("count 0")
        await self.listening()
        line = self.rooms._line
        self.assertIsNotNone(await line.halt(2))
        self.assertTrue(self.rooms.tell("clock", "added", [7, "late "]))
        await asyncio.sleep(0.2)
        await line.go_on()
        await self.reads("late 7")
        await self.rooms.show("clock", "")
        await self.panel("clock")
        self.assertEqual(await self.ask("steam.ran"), 1, "shown twice, run once")

    async def test_a_listener_goes_with_what_its_adding_gave_back(self):
        head = (
            "const f = n => said.push(n), given = addEventListener('x', f); said.push(given === f);"
            "removeEventListener('x', given); addEventListener('y', f);"
        )
        self.put("ears", "Ears", {"dist/index.js": modern("Ears", "{}", head)})
        self.assertEqual(await self.on("ears"), {"on": True})
        self.rooms.tell("ears", "x", [1])
        self.rooms.tell("ears", "y", [2])
        await self.reads("2", "String(steam.said)")
        self.assertEqual(await self.ask("steam.said"), [True, 2])

    async def test_an_older_plugin_works_the_same(self):
        self.put(
            "older",
            "Older",
            {
                "dist/index.js": OLDER
                % "{ title: 'Older', content: React.createElement(D.PanelSection, null, React.createElement(D.ButtonItem, {"
                " onClick: async () => said.push(await server.callPluginMethod('add', { by: 3 })) }, 'add')) }",
                "main.py": HELPER,
            },
            module=False,
        )
        self.assertEqual(await self.on("older"), {"on": True})
        await self.panel("older")
        await self.press("add")
        await self.reads("3", "JSON.stringify(steam.said || '')")
        self.assertEqual(await self.ask("steam.said"), [{"success": True, "result": {"count": 3}}])

    async def test_a_plugin_of_several_files_gets_the_later_ones_too(self):
        self.put(
            "files",
            "Files",
            {
                "dist/index.js": modern("Files", "{ content: h('b', null, word) }")
                + "\nimport { word } from './chunk.js'; parent.steam.later = () => import('./later.js').then(x => x.more);",
                "dist/chunk.js": "export const word = 'from the second file';",
                "dist/later.js": "export const more = 'and a third';",
            },
        )
        self.assertEqual(await self.on("files"), {"on": True})
        await self.panel("files")
        await self.reads("from the second file")
        self.assertEqual(await self.ask("steam.later()"), "and a third")

    async def test_its_code_is_not_kept_longer_than_needed(self):
        self.put("small", "Small", {"dist/index.js": modern("Small", "{}")})
        self.assertEqual(await self.on("small"), {"on": True})
        packages = code._state(self.rooms.host).server.packages
        self.assertEqual(len(packages), 0, "one file is read once")
        self.put(
            "files",
            "Files",
            {"dist/index.js": "import './b.js';" + modern("Files", "{}"), "dist/b.js": ""},
        )
        self.assertEqual(await self.on("files"), {"on": True})
        self.assertEqual(len(packages), 1)
        await self.rooms.turn_off("files")
        self.assertEqual(len(packages), 0)

    async def test_messages_and_downloads_go_through_framey(self):
        self.put(
            "asks",
            "Asks",
            {
                "dist/index.js": modern(
                    "Asks",
                    "{}",
                    "toaster.toast({ title: 'Made up', body: 'words' });"
                    "fetchNoCors('https://example.invalid/a').then(x => x.text()).then(x => said.push(x));"
                    "fetch('https://example.invalid/b').then(x => x.text()).then(x => said.push(x));"
                    "call('anything').catch(x => said.push('no helper'));",
                )
            },
        )
        self.assertEqual(await self.on("asks"), {"on": True})
        await self.reads("/b", "JSON.stringify(steam.said || '')")
        self.assertEqual(
            sorted(json.dumps(it, sort_keys=True) for it in self.asked)[-1],
            json.dumps(
                ["steam_notify", {"body": "words", "id": "asks", "pid": "asks", "title": "Made up"}]
            ),
        )

    async def test_a_message_brings_the_plugin_s_own_drawing_and_its_press(self):
        """The picture is drawn with Steam's library, which draws a moment later when nobody asks it to do it now."""
        self.put(
            "bell",
            "Bell",
            {
                "dist/index.js": modern(
                    "Bell",
                    "{}",
                    "const Drawn = () => h('svg', { viewBox: '0 0 10 10' }, h('path', { d: 'M0 0h10v10z', fill: 'currentColor' }));"
                    "toaster.toast({ title: 'Made up', logo: h(Drawn), playSound: false, onClick: () => said.push('pressed') });",
                )
            },
        )
        self.assertEqual(await self.on("bell"), {"on": True})
        for _ in range(200):
            if self.asked:
                break
            await asyncio.sleep(0.05)
        ((method, sent),) = self.asked
        self.assertEqual((method, sent["sound"]), ("steam_notify", False))
        self.assertTrue(sent["picture"].startswith("data:image/png;base64,"))
        picture = base64.b64decode(sent["picture"].partition(",")[2])
        self.assertEqual(fy_image.check(picture), ("png", 152, 152))
        self.rooms.tell("bell", "steam:press", sent["told"])
        await self.reads("pressed", "JSON.stringify(steam.said || '')")
        self.assertEqual(self.asked[1], ("steam_notify", {"heard": sent["told"], "id": "bell", "pid": "bell"}))

    async def test_framey_s_own_window_closes_and_opens_again(self):
        code = "function Panel() { React.useEffect(() => { said.push('drawn'); return () => said.push('gone'); }, []); return h('b', null, 'here'); }"
        self.put(
            "clock",
            "Night Clock",
            {"dist/index.js": modern("Night Clock", "{ content: h(Panel) }", code)},
        )
        await self.on("clock")
        self.assertEqual(await self.panel("clock", own_window=True), "")
        await self.reads("here")
        await self.ask("window.__frameyPanelHost.popup.close()")
        await self.reads("gone", "JSON.stringify(steam.said)")
        self.assertEqual(await self.panel("clock", own_window=True), "")
        await self.reads("here")
        self.assertEqual(await self.ask("steam.said"), ["drawn", "gone", "drawn"])
        await self.ask("window.__frameyPanelHost.popup.close()")

    async def test_the_place_says_why_there_is_no_panel(self):
        news = []
        self.rooms._news = news.append
        self.assertIn("does not run inside Steam", await self.panel("small"))
        self.put("small", "Small", {"dist/index.js": modern("Small", "{}")})
        await self.on("small")
        self.assertIn("no page of its own", await self.panel("small"))
        self.assertIn("small", news)
        await self.ask("steam.spot.remove()")
        self.assertIn("could not draw", await self.rooms.show("small", MARK))
        self.put("bad", "Bad", {"dist/index.js": modern("Bad", "missing.thing")})
        self.assertEqual((await self.on("bad"))["on"], False)
        self.assertIn("did not start", await self.panel("bad"))

    # ---------- and goes ----------

    async def test_what_it_saves_as_it_goes_is_saved(self):
        self.put(
            "saves",
            "Saves",
            {
                "dist/index.js": modern(
                    "Saves",
                    "{ async onDismount() { await call('save', 'kept'); said.push('saved'); } }",
                ),
                "main.py": HELPER,
            },
        )
        self.assertEqual(await self.on("saves"), {"on": True})
        await self.rooms.turn_off("saves")
        self.assertEqual(await self.ask("steam.said"), ["saved"])
        self.assertEqual(
            [it.read_text() for it in (self.file.parent / "saves").rglob("saved")], ["kept"]
        )
        await self.until(lambda: self.rooms._line is None)  # The page is watched for a moment more.
        self.assertEqual(
            await self.ask("[!!window.__frameyRooms, document.querySelectorAll('iframe').length]"),
            [False, 0],
        )

    async def test_nothing_of_framey_stays_in_steams_page_or_in_a_room(self):
        before = await self.ask("Object.keys(window).sort()")
        self.put("small", "Small", {"dist/index.js": modern("Small", "{}")})
        self.assertEqual(await self.on("small"), {"on": True})
        self.assertEqual(
            await self.ask(
                "[window, document.querySelector('iframe').contentWindow].flatMap(w => Object.getOwnPropertyNames(w).filter(x => x.startsWith('frameyDoor')))"
            ),
            [],
        )
        await self.rooms.turn_off("small")
        self.assertEqual(await self.ask("Object.keys(window).sort()"), before)

    async def test_the_key_is_of_no_use_after_the_room_and_framey_calls_stay_closed(self):
        self.put("small", "Small", {"dist/index.js": modern("Small", "{}"), "main.py": HELPER})
        self.assertEqual(await self.on("small"), {"on": True})
        key = next(iter(self.rooms.calls._keys))
        for what in ({"core": "enable", "a": "x"}, {"core": "steam_read", "a": {}}):
            self.rooms.calls.hear(json.dumps({"k": key, "n": 9, **what}))
        await asyncio.sleep(0.2)
        self.assertEqual(self.asked, [])
        await self.rooms.turn_off("small")
        self.rooms.calls.hear(
            json.dumps({"k": key, "n": 9, "m": "add", "a": {"args": [1], "legacy": False}})
        )
        await asyncio.sleep(0.2)
        self.assertEqual(self.helpers, {})

    async def test_a_frozen_plugin_is_taken_out_with_its_panel_and_runs_nothing_more(self):
        self.put(
            "stuck",
            "Stuck",
            {
                "dist/index.js": modern(
                    "Stuck",
                    "{ content: h(D.ButtonItem, { onClick() { for (;;); } }, 'freeze'), onDismount() { said.push('bye'); } }",
                    "call('add', 1).then(() => {}, () => said.push('told'));",
                ),
                "main.py": HELPER,
            },
        )
        self.assertEqual(await self.on("stuck"), {"on": True})
        await self.panel("stuck")
        await self.reads("freeze")
        await self.ask("void setTimeout(() => steam.main().querySelector('button').click())")
        await self.gone("stuck")
        self.assertEqual(self.off("stuck"), "froze")
        await self.reads("0", "String(steam.spot.childNodes.length)")
        self.assertEqual(await self.ask("steam.said || []"), [])
        self.assertEqual(self.rooms.calls._keys, {})


if __name__ == "__main__":
    unittest.main()
