"""Taking out what a plugin left in Steam's page touches nobody else: not Steam's own things, not another plugin's, and it
keeps nothing in memory. On the stand-in for Steam, in a real browser; everything here is made up."""

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402
import test_rooms_left_behind as left  # noqa: E402
import test_rooms_own_windows as own_windows  # noqa: E402

HEAD, END, WINDOW = left.HEAD, left.END, left.WINDOW
STYLE = left.STYLE


def sets(**values):
    return (
        HEAD
        + "steam.sets ||= {}; for (const [name, to] of %s) doc.documentElement.style.setProperty(name, to);"
        % json.dumps([["--" + name, to] for name, to in values.items()])
        + END
    )


class LeftApart(rooms_case.RoomsCase):
    one, steams, marks = left.LeftBehind.one, left.LeftBehind.steams, left.LeftBehind.marks

    async def value(self, name="--x"):
        return await self.steams(
            "return doc.documentElement.style.getPropertyValue(%s)" % json.dumps(name)
        )

    async def gone_from_memory(self, what):
        for _ in range(5):
            await self.measured()
            if not await self.ask("!!%s.deref()" % what):
                return True
            await asyncio.sleep(0.1)
        return False

    # ---------- values ----------

    async def test_two_plugins_with_one_value_whoever_goes_first(self):
        for steams in ("", "steam"):
            for order in ("ab", "ba"):
                for b in ("b", "a"):  # b wants another value, or the same one.
                    with self.subTest(steams=steams, order=order, b=b):
                        await self.steams(
                            "doc.documentElement.style.setProperty('--x', '%s')" % steams
                        )
                        await self.one("a", sets(x="a"))
                        await self.one("b", sets(x=b))
                        self.assertEqual(await self.value(), b)
                        await self.rooms.turn_off(order[0])
                        self.assertEqual(await self.value(), {"a": b, "b": "a"}[order[0]])
                        await self.rooms.turn_off(order[1])
                        self.assertEqual(await self.value(), steams)

    async def test_steams_newest_value_comes_back(self):
        """Steam set it anew between two times that the plugin did."""
        await self.steams("doc.documentElement.style.setProperty('--x', 'old')")
        await self.one(
            "a",
            HEAD
            + "steam.again = () => doc.documentElement.style.setProperty('--x', 'a'); steam.again();"
            + END,
        )
        await self.steams("doc.documentElement.style.setProperty('--x', 'new'); steam.again();")
        self.assertEqual(await self.value(), "a")
        await self.rooms.turn_off("a")
        self.assertEqual(await self.value(), "new")

    async def test_a_value_that_is_short_for_several(self):
        await self.steams("doc.body.style.overflowY = 'scroll'; doc.body.style.marginTop = '3px'")
        await self.one(
            "a",
            HEAD
            + "doc.body.style.setProperty('overflow', 'hidden'); doc.body.style.setProperty('margin', '9px', 'important');"
            + END,
        )
        self.assertEqual(await self.steams("return doc.body.style.overflowY"), "hidden")
        await self.rooms.turn_off("a")
        self.assertEqual(
            sorted((await self.steams("return doc.body.style.cssText")).strip(";").split("; ")),
            ["margin-top: 3px", "overflow-y: scroll"],
        )

    # ---------- elements ----------

    async def test_steams_own_that_a_plugin_took_out_and_put_back(self):
        """As one does it that wants to stand before Steam's styles, or after them."""
        await self.steams(
            "for (const n of [1, 2]) { const it = doc.createElement('style'); it.id = 'mark-steam-' + n; doc.head.append(it); }"
        )
        await self.one("stays", rooms_case.CALM)
        await self.steams(
            "const it = doc.createElement('style'); it.id = 'mark-steam-3'; doc.head.append(it);"
        )
        moves = """
const [one, two, three] = [1, 2, 3].map(n => doc.getElementById('mark-steam-' + n));
one.remove(); doc.head.append(one); three.remove(); doc.body.append(three);
const box = doc.createElement('div'); box.id = 'mark-box'; box.append(two); doc.head.append(box);
"""
        await self.one("a", HEAD + moves + END)
        await self.rooms.turn_off("a")
        there = await self.marks()
        for n in (1, 2, 3):
            self.assertIn("mark-steam-%d" % n, there)

    async def test_an_element_of_its_own_document_that_it_forgot(self):
        """The browser may make its object anew when nobody holds it, and then in Steam's name."""
        await self.steams(
            "const it = doc.createElement('div'); it.id = 'steams-box'; doc.body.append(it);"
        )
        await self.one(
            "a",
            HEAD
            + "for (const [name, at] of [['front', doc.body], ['deep', doc.querySelector('#steams-box')]]) {"
            " const it = document.createElement('i'); it.id = 'mark-' + name; at.append(it); }"
            + END,
        )
        await self.ask(
            "(async () => { for (let n = 0; n < 40; n++) { let all = []; for (let i = 0; i < 2e5; i++) all.push({ i });"
            " all = null; await new Promise(go => setTimeout(go, 5)); } })()"
        )
        await self.measured()
        self.assertEqual(await self.marks(), ["mark-deep", "mark-front"])
        await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), [])

    async def test_turned_on_again_at_once_after_it_froze(self):
        froze = (STYLE % "mark-a").replace(
            END, "\nsteam.freeze = () => setTimeout(() => { for (;;); }, 0);" + END
        )
        await self.one("b", STYLE % "mark-b")
        await self.one("a", froze + "\ndoc.documentElement.style.setProperty('--x', 'old');")
        await self.ask("steam.freeze(); 1")
        await self.gone("a")
        await self.one(
            "a", STYLE % "mark-a" + "\ndoc.documentElement.style.setProperty('--x', 'new');"
        )
        await asyncio.sleep(0.8)  # Longer than the second look at what the frozen one left.
        self.assertEqual([await self.marks(), await self.value()], [["mark-a", "mark-b"], "new"])
        await self.rooms.turn_off("a")
        self.assertEqual([await self.marks(), await self.value()], [["mark-b"], ""])

    # ---------- the functions that Framey stands before ----------

    async def test_steams_calls_are_as_they_were(self):
        """What comes back, what is thrown, `this`, and the order in which things stand. Beside a page of its own."""
        await self.ask(
            """void (steam.tries = doc => {
    const win = doc.defaultView, said = [], { head, body, documentElement: root } = doc, make = id => Object.assign(doc.createElement("i"), { id: "try-" + id });
    const does = (name, fn) => { try { const back = fn(); said.push([name, back === undefined ? "nothing" : back?.id ?? String(back)]); }
        catch (error) { said.push([name, error.name, error.message, error instanceof win.Error || error instanceof Error || error instanceof DOMException || error instanceof win.DOMException]); } };
    for (const at of [head, body, root]) {
        const one = make("one"), two = make("two");
        does("append", () => at.append(one, "text", two)); does("none", () => at.append());
        does("prepend", () => at.prepend(make("three"))); does("child", () => at.appendChild(make("four")));
        does("before", () => at.insertBefore(make("five"), two)); does("before null", () => at.insertBefore(make("six"), null));
        does("beside", () => at.insertAdjacentElement("beforeend", make("seven")));
        does("one argument", () => at.insertBefore(make("x"))); does("no child", () => at.insertBefore(make("x"), make("y")));
        does("null", () => at.appendChild(null)); does("word", () => at.insertAdjacentElement("nowhere", make("x")));
        does("itself", () => at.appendChild(at)); does("no this", () => { try { (0, at.appendChild)(make("x")); } catch (error) { return error.name; } });
        does("another this", () => at.appendChild.call(one, make("inside")));
        said.push([...at.querySelectorAll("[id^=try]")].map(it => it.id).join());
        for (const it of at.querySelectorAll("[id^=try]")) it.remove();
    }
    const heard = [], ear = function (event) { heard.push([this === event.currentTarget, event.eventPhase]); };
    for (const at of [win, doc, root, body]) {
        does("listen", () => at.addEventListener("try", ear)); does("again", () => at.addEventListener("try", ear)); does("once", () => at.addEventListener("try", ear, { once: true, capture: true }));
        does("nobody", () => at.addEventListener("try", null)); does("too few", () => at.addEventListener("try")); does("no function", () => at.addEventListener("try", 5));
    }
    for (let n = 0; n < 2; n++) body.dispatchEvent(new win.Event("try", { bubbles: true }));
    for (const at of [win, doc, root, body]) at.removeEventListener("try", ear);
    body.dispatchEvent(new win.Event("try", { bubbles: true })); said.push(heard);
    for (const at of [root, body]) { does("set", () => at.style.setProperty("--try", "1", "important")); does("bad", () => at.style.setProperty("color", "no colour")); does("few", () => at.style.setProperty("--try"));
        said.push(at.style.cssText); at.style.removeProperty("--try"); at.removeAttribute("style"); }
    said.push(Object.keys(body).filter(key => !key.startsWith("__")), Error.stackTraceLimit);
    return said; }), 1"""
        )
        tries = "JSON.stringify(steam.tries(%s.document))" % WINDOW
        before = json.loads(await self.ask(tries))
        await self.one("a", STYLE % "mark-a")
        self.assertEqual(json.loads(await self.ask(tries)), before)
        await self.steams("steam.kept = doc.body.append; steam.listens = win.addEventListener;")
        await self.rooms.turn_off("a")
        self.assertEqual(json.loads(await self.ask(tries)), before)
        await self.steams(
            "const it = doc.createElement('i'); it.id = 'mark-kept'; steam.kept.call(doc.body, it); steam.listens.call(win, 'made-up', () => {});"
        )
        self.assertEqual(await self.marks(), ["mark-kept"])

    async def test_nothing_of_it_is_left_when_the_last_plugin_goes(self):
        own = """return [win, doc.head, doc.body, doc.documentElement, doc, doc.documentElement.style, doc.body.style]
    .flatMap(it => Object.getOwnPropertyNames(it).filter(name => /^(addE|append|prepend|insert|setProperty)/.test(name)));"""
        self.assertEqual(await self.steams(own), [])
        await self.one("a", STYLE % "mark-a")
        await self.rooms.turn_off("a")
        for _ in range(200):  # Framey watches for a while what the last one may have left.
            if not (there := await self.steams(own)):
                break
            await asyncio.sleep(0.1)
        self.assertEqual(there, [])

    async def test_another_plugin_is_tidied_up_also_when_one_changed_a_place(self):
        """a put its own function before Steam's, and forgot it. Once a is gone, b's style goes with b."""
        await self.one(
            "a",
            HEAD
            + "const was = doc.head.appendChild; doc.head.appendChild = function (it) { return was.call(this, it); };"
            + END,
        )
        await self.one("stays", rooms_case.CALM)
        await self.rooms.turn_off("a")
        await self.one("b", STYLE % "mark-b")
        await self.rooms.turn_off("b")
        self.assertEqual(await self.marks(), [])

    # ---------- memory ----------

    async def test_a_window_of_steams_that_closed_is_let_go(self):
        """A plugin that puts its style into each window of Steam's, and listens there. The plugin stays on."""
        await self.ask(own_windows.WINDOWS)
        await self.ask("steam.opens('menu'); 1")
        await self.one(
            "a",
            HEAD
            + "void (() => { const at = steam.at('menu'), it = at.document.createElement('style'); it.id = 'mark-menu'; at.document.head.append(it);"
            " at.addEventListener('made-up', () => {}); at.document.documentElement.style.setProperty('--x', '1'); })();"
            + END,
        )
        await self.ask(
            "steam.was = new WeakRef(steam.at('menu').document); steam.closes('menu'); 1"
        )
        await self.ask("__frameyRooms.pulse()")
        await asyncio.sleep(0.3)
        self.assertTrue(await self.gone_from_memory("steam.was"), "the closed window is kept")

    async def test_no_plugin_is_kept_out_by_a_window_that_went_to_the_web(self):
        """A page of another origin tells nobody anything: even the question for its document fails."""
        await self.ask(own_windows.WINDOWS)
        await self.one("a", STYLE % "mark-a")
        there = await self.ask(
            "location.origin.replace('127.0.0.1', 'localhost') + '/nothing-here'"
        )
        await self.ask("steam.at('bar').location.href = %s; 1" % json.dumps(there))
        asks = "(() => { try { return !steam.at('bar').document; } catch { return true; } })()"
        for _ in range(100):
            if await self.ask(asks):
                break
            await asyncio.sleep(0.05)
        self.assertTrue(await self.ask(asks), "it is another origin's now")
        await self.one("b", STYLE % "mark-b")
        await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), ["mark-b"])

    async def test_rooms_that_left_something_are_let_go_too(self):
        """On and off again and again, with elements, values, listeners, and a box that Steam has taken over."""
        await self.one("stays", rooms_case.CALM)
        code = """
const mine = new Array(1e5).fill(1.5), box = doc.createElement('div'); box.id = 'mark-box'; box.onclick = null; doc.body.append(box);
const it = document.createElement('i'); doc.body.append(it); it.append(document.createElement('b'));
win.addEventListener('made-up', () => mine.length); doc.documentElement.style.setProperty('--x', 'a');
steam.box = box;
"""
        await self.ask("steam.rooms = []; 1")
        for _ in range(5):
            await self.one("a", HEAD + code + END)
            await self.ask(
                "(() => { const root = __frameyRooms.layout.now('drawing').value.createRoot(steam.box);"
                " root.render(__frameyRooms.layout.now('react').value.createElement('b', null, 'Steam')); delete steam.box;"
                " steam.rooms.push(new WeakRef(document.querySelector(\"iframe[data-framey-room='a']\").contentWindow.Object)); })()"
            )
            await self.rooms.turn_off("a")
        self.assertEqual(await self.marks(), ["mark-box"] * 5)
        for _ in range(5):
            await self.measured()
        self.assertEqual(await self.ask("steam.rooms.filter(it => it.deref()).length"), 0)

    async def test_everything_goes_at_once_while_one_plugin_does_not_end(self):
        """Framey ends. One plugin never says goodbye, so all that is left goes in one go."""
        await self.one("a", STYLE % "mark-a")
        await self.one(
            "b",
            (STYLE % "mark-b").replace(
                END, "\nexport default () => ({ onDismount: () => new Promise(() => {}) });"
            ),
        )
        await self.rooms.close()
        for _ in range(100):
            if not (there := await self.marks()):
                break
            await asyncio.sleep(0.05)
        self.assertEqual(there, [])
        await asyncio.sleep(0.5)
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_the_room_is_let_go_when_the_look_fails(self):
        await self.one("stays", rooms_case.CALM)
        await self.one("a", STYLE % "mark-a")
        await self.ask(
            "void (steam.was = new WeakRef(document.querySelector(\"iframe[data-framey-room='a']\").contentWindow.Object),"
            " window.g_PopupManager = { GetPopups() { throw new Error('made up'); } })"
        )
        await self.rooms.turn_off("a")
        self.assertEqual(
            await self.marks(), [], "what is known goes, whatever Steam's list of windows says"
        )
        self.assertTrue(await self.gone_from_memory("steam.was"), "the closed room is kept")


# Only what is written here; the tests of the borrowed classes run in their own files.
if __name__ == "__main__":
    unittest.main()
