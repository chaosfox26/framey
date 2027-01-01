"""What a Decky plugin opens itself while it runs inside Steam: its menus, and the dialogs beside them. Drawn by the real
React on the stand-in for Steam, in Steam's main window and in one of Framey's own. Every plugin here is made up."""

import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

WINDOWS = ("steam", "framey")
PLUGIN = (
    "const D = window.DFL;\n"
    + rooms_case.HEAD
    + """
const pick = name => () => { said.push(name); if (name === "bad") throw new Error("made up"); };
const Lines = [h(D.MenuItem, { key: 1, onSelected: pick("one") }, "One"), h(D.MenuItem, { key: 2, onSelected: pick("bad") }, "Bad")];
const Mine = () => h(D.Menu, { label: "Mine" }, ...Lines);
const Empty = () => h("p", null, "no menu");
const menu = { usual: () => h(D.Menu, { label: "Usual", onCancel: pick("cancel") }, ...Lines), mine: () => h(Mine), none: () => h(Empty) };
const open = (which, anchor) => (steam.handle = D.showContextMenu(menu[which](), anchor));
const Later = () => { const [go, set] = R.useState(false), at = R.useRef(null);
    R.useEffect(() => { if (go) open("usual", at.current); }, [go]);
    return h("button", { ref: at, onClick: () => set(true) }, "later"); };
const Confirm = p => h(D.ConfirmModal, { strTitle: "Sure?", onOK: pick("ok"), onCancel: pick("no"), ...p });
const button = (name, press) => h("button", { key: name, onClick: press }, name);
const Panel = () => h("div", null,
    button("usual", e => open("usual", e.currentTarget)), button("mine", e => open("mine", e.currentTarget)),
    button("none", e => open("none", e.currentTarget)), h(Later),
    button("taken back", e => open("usual", e.currentTarget).Hide()),
    button("sure", () => D.showModal(h(Confirm))), button("no close", () => D.showModal(h(Confirm, { bHideCloseIcon: true }))),
    button("plain", () => D.showModal(h("div", null, h(D.DialogHeader, null, "Plain words")))));
export default () => ({ content: h(Panel) });
"""
)
# What a test asks for in the page that the plugin is drawn in.
LOOK = """(() => { const page = steam.spot.querySelector("iframe").contentDocument, at = page.activeElement;
    const words = it => it && (it.getAttribute("aria-label") || it.textContent);
    const button = name => [...page.querySelectorAll("button")].find(it => it.textContent === name);
    return %s; })()"""


class Opened(rooms_case.RoomsCase):
    async def drawn(self, where):
        """The plugin's panel, in Steam's main window or in one of its own as Framey has."""
        self.assertEqual(await self.on("a", PLUGIN), {"on": True})
        await self.ask(
            """(() => { const win = %s; steam.spot = win.document.body.appendChild(win.document.createElement("div"));
            return __frameyRooms.show("a", steam.spot); })()"""
            % (
                "steam.bar.box.ownerDocument.defaultView"
                if where == "steam"
                else "open('about:blank', 'framey', 'width=500,height=500')"
            )
        )
        await self.sees("!!button('usual')", True)

    async def look(self, what):
        return await self.ask(LOOK % what)

    async def sees(self, what, want):
        for _ in range(200):
            if (now := await self.look(what)) == want:
                return
            await rooms_case.asyncio.sleep(0.05)
        self.assertEqual(now, want, what)

    async def press(self, name):
        """As a person does it: the control has the focus, and hears the press."""
        await self.look("(it => { it.focus(); it.click(); })(button(%s))" % json.dumps(name))

    async def note(self):
        room = (await self.ask("__frameyRooms.state()"))["rooms"][0]
        return room["missing"], room["failures"]

    async def quiet(self):
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    MENU = "words(page.querySelector('[role=menu]'))"

    async def test_a_menu_opens_is_used_and_goes(self):
        for where in WINDOWS:
            with self.subTest(where):
                await self.drawn(where)
                for which, name in (("usual", "Usual"), ("mine", "Mine"), ("later", "Usual")):
                    await self.press(which)
                    await self.sees("[%s, words(at)]" % self.MENU, [name, "One"])
                    self.assertEqual(
                        await self.look("button('%s').getAttribute('aria-expanded')" % which),
                        "true",
                    )
                    await self.press("One")
                    await self.sees("[%s, words(at)]" % self.MENU, [None, which])
                    self.assertEqual(await self.ask("steam.said.splice(0)"), ["one"])
                self.assertEqual(await self.note(), ([], {}))
                await self.quiet()
                await self.rooms.turn_off("a")

    async def test_it_stands_at_its_button_and_escape_takes_it_away(self):
        await self.drawn("steam")
        await self.press("usual")
        await self.sees("words(at)", "One")
        below = """(([a, b]) => b.top >= a.bottom && b.top - a.bottom < 12 && Math.abs(a.left - b.left) < 12)(
            [button("usual"), page.querySelector("[data-framey-menu-root]")].map(it => it.getBoundingClientRect()))"""
        self.assertTrue(await self.look(below))
        await self.look(
            "at.dispatchEvent(new page.defaultView.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))"
        )
        await self.sees("[%s, words(at)]" % self.MENU, [None, "usual"])
        self.assertEqual(await self.ask("steam.said"), ["cancel"])

    async def test_a_line_that_fails_is_counted_and_the_menu_opens_again(self):
        await self.drawn("steam")
        for _ in range(2):
            await self.press("usual")
            await self.sees("words(at)", "One")
            await self.press("Bad")
            await self.sees(self.MENU, None)
        self.assertEqual(await self.ask("steam.said"), ["bad", "bad"])
        await self.quiet()

    async def test_what_is_no_menu_goes_and_is_noted(self):
        await self.drawn("steam")
        await self.press("none")
        await self.sees("page.querySelector('[data-framey-menu-root]')", None)
        await self.until_noted("menus.element")
        self.assertEqual(await self.look("button('none').getAttribute('aria-expanded')"), None)
        await self.press("usual")
        await self.sees("words(at)", "One")
        await self.quiet()

    async def until_noted(self, name):
        for _ in range(200):
            if name in (await self.note())[0]:
                return
            await rooms_case.asyncio.sleep(0.05)
        self.fail(await self.note())

    async def test_a_menu_taken_back_at_once_never_comes_and_may_come_later(self):
        await self.drawn("steam")
        await self.press("taken back")
        await self.ask("new Promise(next => requestAnimationFrame(() => setTimeout(next, 0)))")
        self.assertEqual(await self.look(self.MENU), None)
        self.assertEqual(await self.note(), ([], {}))
        await self.ask("steam.handle.Show(); 1")
        await self.sees("[%s, words(at)]" % self.MENU, ["Usual", "One"])

    async def test_a_dialog_has_its_name_and_the_safe_button_has_the_focus(self):
        for where in WINDOWS:
            with self.subTest(where):
                await self.drawn(where)
                name = "(it => it && words(page.getElementById(it.getAttribute('aria-labelledby'))))(page.querySelector('dialog'))"
                for which in ("sure", "no close"):
                    await self.press(which)
                    await self.sees("[%s, words(at)]" % name, ["Sure?", "Cancel"])
                    await self.press("Cancel")
                    await self.sees("[!!page.querySelector('dialog'), words(at)]", [False, which])
                await self.press("plain")
                await self.sees("[%s, words(at)]" % name, ["Plain words", "Close"])
                await self.quiet()
                await self.rooms.turn_off("a")


if __name__ == "__main__":
    unittest.main()
