"""What a plugin puts into Steam's own page past the room goes with it: styles, boxes, listeners. Steam's own and another
plugin's stay. On the stand-in for Steam, in a real browser; everything here is made up."""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

WINDOW = "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow"
HEAD = rooms_case.HEAD + "const win = %s, doc = win.document;\n" % WINDOW
END = "\nexport default () => ({ onDismount() { said.push('bye'); } });\n"
# As Deck Shelves and others do it: made with Steam's document, and never taken away.
STYLE = (
    HEAD
    + "const it = doc.createElement('style'); it.id = '%s'; it.textContent = 'made-up {}'; doc.head.appendChild(it);"
    + END
)
MARKS = "[...%s.document.querySelectorAll('[id^=mark]')].map(it => it.id)" % WINDOW


class LeftBehind(rooms_case.RoomsCase):
    async def one(self, name, code, **more):
        self.assertEqual(await self.on(name, code, **more), {"on": True})

    async def steams(self, code):
        """Steam's own code does this in its main window."""
        return await self.ask(
            "(() => { const win = %s, doc = win.document; %s })()" % (WINDOW, code)
        )

    async def marks(self):
        return sorted(await self.ask(MARKS))

    async def test_a_style_goes_and_everybody_elses_stays(self):
        await self.steams(
            "const it = doc.createElement('style'); it.id = 'mark-steam'; doc.head.append(it);"
        )
        await self.one("a", STYLE % "mark-a")
        await self.one("b", STYLE % "mark-b")
        await self.steams(
            "const it = doc.createElement('style'); it.id = 'mark-steam-2'; doc.head.append(it);"
        )
        self.assertEqual(
            await self.marks(), ["mark-a", "mark-b", "mark-steam", "mark-steam-2"]
        )
        await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), ["mark-b", "mark-steam", "mark-steam-2"])
        await self.one("a", STYLE % "mark-a")
        await self.rooms.turn_off("b")
        self.assertEqual(await self.marks(), ["mark-a", "mark-steam", "mark-steam-2"])

    async def test_every_way_into_the_page(self):
        ways = """
const box = name => { const it = doc.createElement('div'); it.id = 'mark-' + name; return it; };
doc.body.append(box('append')); doc.body.prepend(box('prepend')); doc.body.insertBefore(box('before'), doc.body.firstChild);
doc.body.insertAdjacentElement('beforeend', box('adjacent')); doc.documentElement.appendChild(box('root'));
const many = doc.createDocumentFragment(); many.append(box('part-1'), box('part-2')); doc.body.append(many);
setTimeout(() => doc.body.append(box('later')), 50);
const own = document.createElement('div'); own.id = 'mark-own'; doc.body.append(own);
const deep = document.createElement('i'); deep.id = 'mark-deep'; doc.querySelector('#steams-box').append(deep);
"""
        await self.steams(
            "const it = doc.createElement('div'); it.id = 'steams-box'; doc.body.append(it);"
        )
        await self.one("a", HEAD + ways + END)
        for _ in range(100):
            if "mark-later" in (there := await self.marks()):
                break
            await asyncio.sleep(0.05)
        self.assertEqual(len(there), 10, there)
        await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), [])
        self.assertTrue(await self.steams("return !!doc.querySelector('#steams-box')"))

    async def test_what_holds_something_of_steams_stays(self):
        """Steam's drawing stands in it by now, or it was Steam's before the plugin moved it."""
        await self.steams(
            "const it = doc.createElement('div'); it.id = 'mark-moved'; doc.body.append(it);"
        )
        await self.one(
            "a",
            HEAD
            + "const it = doc.createElement('div'); it.id = 'mark-taken'; doc.body.append(it, doc.getElementById('mark-moved'));"
            + END,
        )
        await self.ask(
            "(() => { const root = __frameyRooms.layout.now('drawing').value.createRoot(%s.document.getElementById('mark-taken'));"
            " root.render(__frameyRooms.layout.now('react').value.createElement('b', null, 'Steam')); })()"
            % WINDOW
        )
        await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), ["mark-moved", "mark-taken"])

    async def test_steams_own_through_a_function_of_a_plugins_stays(self):
        """A plugin put its own function before the page's: what Steam puts in comes from the plugin's code then."""
        await self.one(
            "a",
            HEAD
            + "const was = doc.head.appendChild; doc.head.appendChild = function (it) { return was.call(this, it); };"
            + END,
        )
        await self.steams(
            "const it = doc.createElement('style'); it.id = 'mark-steam'; doc.head.appendChild(it);"
        )
        await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), ["mark-steam"])

    async def test_listeners_go_and_let_go_of_the_room(self):
        listens = """
const heard = () => { steam.heard = (steam.heard || 0) + 1; };
win.addEventListener('made-up', heard); doc.addEventListener('made-up', heard, true);
doc.body.addEventListener('made-up', { handleEvent: heard }, { capture: true });
"""
        count = "steam.heard = 0; doc.body.dispatchEvent(new win.Event('made-up', { bubbles: true })); return steam.heard;"
        await self.steams("win.addEventListener('made-up', () => { steam.own = (steam.own || 0) + 1; });")
        await self.one("stays", rooms_case.CALM)
        await self.one("a", HEAD + listens + END)
        self.assertEqual(await self.steams(count), 3)
        await self.ask(
            "void (steam.was = new WeakRef(document.querySelector(\"iframe[data-framey-room='a']\").contentWindow.Object))"
        )
        await self.rooms.turn_off("a")
        self.assertEqual(await self.steams(count), 0)
        self.assertEqual(await self.ask("steam.own"), 2)
        await self.measured()
        self.assertFalse(await self.ask("!!steam.was.deref()"), "a listener keeps the closed room")

    async def test_values_on_steams_page_go_back(self):
        await self.steams("doc.documentElement.style.setProperty('--steams', '1px');")
        sets = "for (const [name, to] of [['--steams', '2px'], ['--mine', '3px'], ['--later', '4px']]) doc.documentElement.style.setProperty(name, to);"
        await self.one("a", HEAD + sets + END)
        await self.steams("doc.documentElement.style.setProperty('--later', '5px');")
        await self.rooms.turn_off("a")
        said = "return ['--steams', '--mine', '--later'].map(it => doc.documentElement.style.getPropertyValue(it));"
        self.assertEqual(await self.steams(said), ["1px", "", "5px"])

    async def test_a_frozen_plugin_leaves_nothing_either(self):
        await self.one("b", STYLE % "mark-b")
        await self.one(
            "a", (STYLE % "mark-a").replace(END, "\nsetTimeout(() => { for (;;); }, 300);" + END)
        )
        await self.gone("a")
        for _ in range(100):
            if (there := await self.marks()) == ["mark-b"]:
                break
            await asyncio.sleep(0.05)
        self.assertEqual(there, ["mark-b"])

    async def test_a_plugin_made_for_framey(self):
        code = (
            "Framey.register({ start() { const win = parent.%s, it = win.document.createElement('style');"
            " it.id = 'mark-a'; win.document.head.append(it); } });" % WINDOW
        )
        await self.one("a", code, kind="framey")
        self.assertEqual(await self.marks(), ["mark-a"])
        await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), [])

    async def test_steams_page_is_its_own_again_after_the_last(self):
        own = """return [win, doc.head, doc.body, doc.documentElement, doc, doc.documentElement.style]
    .flatMap(it => Object.getOwnPropertyNames(it).filter(name => /^(addE|append|prepend|insert|setProperty)/.test(name)));"""
        self.assertEqual(await self.steams(own), [])
        await self.one("a", STYLE % "mark-a")
        await self.rooms.close()
        self.assertEqual(await self.marks(), [])
        self.assertEqual(await self.steams(own), [])

    async def test_what_does_not_end_is_told_and_the_plugin_stays(self):
        """The end of an effect fails before it has tidied up, each time that a page closes."""
        code = rooms_case.badge(
            "a",
            inside="React.useEffect(() => () => { steam.ends = (steam.ends || 0) + 1; throw new Error('made up'); }, [])",
        )
        await self.one("a", code)
        for number in (1, 2, 3):
            if number == 3:
                self.assertFalse((self.rooms.changes("a") or {}).get("goes_on"), "twice may be chance")
            for place in ("/library/app/700101", "/library/home"):
                await self.ask("steam.way.push('%s'); 1" % place)
                wanted = number if place.endswith("home") else number - 1
                for _ in range(100):
                    if await self.ask("[steam.ends || 0, steam.text().includes('[a]')]") == [
                        wanted,
                        not place.endswith("home"),
                    ]:
                        break
                    await asyncio.sleep(0.05)
                else:
                    self.fail("%s: %s" % (place, await self.ask("[steam.ends, steam.text()]")))
        await self.until(lambda: (self.rooms.changes("a") or {}).get("goes_on"))
        self.assertEqual(self.rooms.changes("a")["changes"], ["game"])
        self.assertIn("a", self.rooms.state()["open"], "it stays on")
        self.assertFalse(self.off("a"))
        await self.rooms.turn_off("a")
        await self.one("a", code)
        self.assertFalse((self.rooms.changes("a") or {}).get("goes_on"), "off and on ends it")


if __name__ == "__main__":
    unittest.main()
