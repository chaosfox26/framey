"""A plugin's page that stays as it is while it is not shown (`alwaysRender`), in rooms on the stand-in for Steam. Made up.

What it costs, measured on 29 December 2026: a page with 500 rows and buttons holds about 1 MB more while it rests."""

import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402

PANEL = """
const R = window.SP_REACT, h = R.createElement, said = parent.steam.said ||= [];
const D = window.DFL;
function Panel() {
    const [n, set] = R.useState(0), [ticks, tick] = R.useState(0), seen = D.useQuickAccessVisible();
    R.useEffect(() => { said.push('new'); const t = setInterval(() => tick(x => x + 1), 40); return () => { clearInterval(t); said.push('gone'); }; }, []);
    R.useEffect(() => { said.push(seen ? 'seen' : 'not seen'); }, [seen]);
    if (parent.steam.spoil) throw new Error('mine');
    return h('div', null, h('button', { onClick: () => set(x => x + 1) }, 'pressed ' + n), h('i', null, ticks), h('input', { defaultValue: '' }),
        h('div', { id: 'long', style: { height: '80px', overflow: 'auto' } }, h('p', { style: { height: '900px' } })), h('p', { style: { height: '3000px' } }));
}"""
PARTS = "content: h(Panel), titleView: h('b', null, 'My title'), onDismount() { said.push('bye'); }"
KEPT, PLAIN = "{ alwaysRender: true, %s }" % PARTS, "{ %s }" % PARTS
LOOK = """
    const drawn = spot => spot.querySelector('iframe').contentDocument.querySelector('main'), wait = ms => new Promise(e => setTimeout(e, ms));
    const place = (where = window) => { const it = where.document.body.appendChild(where.document.createElement('div')); it.style.height = '300px'; return it; };
    const show = async (name, spot) => { __frameyRooms.show(name, spot); await wait(150); };
    const hide = async name => { __frameyRooms.room(name).hide(); await wait(150); };
"""


class Keep(rooms_case.RoomsCase):
    async def room(self, name, body):
        code = PANEL + "\nexport default () => (%s);\n" % body
        self.assertEqual(await self.on(name, code), {"on": True})

    async def js(self, body, limit=10):
        return await self.ask("(async () => { %s %s })()" % (LOOK, body), limit)

    async def test_what_was_typed_pressed_and_scrolled_is_there_again(self):
        await self.room("kept", KEPT)
        said = await self.js(
            """const one = place(); await show('kept', one);
            const doc = one.querySelector('iframe').contentDocument;
            drawn(one).querySelector('button').click(); drawn(one).querySelector('input').value = 'typed';
            doc.scrollingElement.scrollTop = 120; doc.getElementById('long').scrollTop = 60;
            await hide('kept'); const left = one.childNodes.length;
            const other = SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow, two = place(other);
            await show('kept', two);
            const now = two.querySelector('iframe').contentDocument;
            const after = [drawn(two).querySelector('button').textContent, drawn(two).querySelector('input').value, now.scrollingElement.scrollTop, now.getElementById('long').scrollTop, now.querySelector('header').textContent];
            drawn(two).querySelector('button').click(); await wait(50);
            const pressed = drawn(two).querySelector('button').textContent;
            await hide('kept'); one.remove(); two.remove();
            return [left, after, pressed, steam.said.filter(x => x === 'new').length];"""
        )
        self.assertEqual(said, [0, ["pressed 1", "typed", 120, 60, "My title"], "pressed 2", 1])

    async def test_it_goes_on_while_nobody_looks_and_knows_that(self):
        await self.room("goes-on", KEPT)
        said = await self.js(
            """const spot = place(); await show('goes-on', spot); const ticks = () => +drawn(spot).querySelector('i').textContent;
            const before = ticks(); await hide('goes-on'); await wait(300); await show('goes-on', spot);
            const more = ticks() - before; spot.remove(); return [more, steam.said];"""
        )
        self.assertGreater(said[0], 5)
        self.assertEqual(said[1], ["new", "seen", "not seen", "seen"])

    async def test_turned_off_all_of_it_ends_at_once(self):
        """Also what goes on by itself: a timer, a page that rests, and what it listens to."""
        code = PANEL + (
            "setInterval(() => { parent.steam.beat = (parent.steam.beat || 0) + 1; }, 20);"
            "parent.addEventListener('made-up', () => said.push('heard'));"
            "\nexport default () => (%s);\n" % KEPT
        )
        self.assertEqual(await self.on("goes-on", code), {"on": True})
        said = await self.js(
            "const spot = place(); await show('goes-on', spot); await hide('goes-on'); const one = steam.beat; await wait(200); return steam.beat - one;"
        )
        self.assertGreater(said, 3, "it goes on while nobody looks")
        await self.rooms.turn_off("goes-on")
        said = await self.js(
            "const one = steam.beat, words = steam.said.length; await wait(300); "
            "return [steam.beat - one, steam.said.length - words, steam.said.slice(-2).sort(), document.querySelectorAll('iframe').length];"
        )
        self.assertEqual(said, [0, 0, ["bye", "gone"], 0])

    async def test_any_other_page_begins_anew(self):
        await self.room("plain", PLAIN)
        said = await self.js(
            """const spot = place(); await show('plain', spot); drawn(spot).querySelector('button').click(); await hide('plain'); await show('plain', spot);
            const text = drawn(spot).querySelector('button').textContent; spot.remove(); return [text, steam.said.filter(x => x === 'new').length];"""
        )
        self.assertEqual(said, ["pressed 0", 2])

    async def test_it_goes_with_the_plugin_also_while_nobody_looks(self):
        await self.room("goes", KEPT)
        said = await self.js(
            """const spot = place(); await show('goes', spot); await hide('goes'); steam.said.length = 0;
            const room = __frameyRooms.room('goes'); await __frameyRooms.close('goes'); await wait(100);
            spot.remove(); return [steam.said, document.querySelectorAll('iframe').length, room.held()];"""
        )
        self.assertEqual(sorted(said[0]), ["bye", "gone"])
        self.assertEqual(said[1:], [0, 0])

    async def test_after_a_mistake_the_next_opening_draws_it_anew(self):
        await self.room("mistake", KEPT)
        said = await self.js(
            """const spot = place(); await show('mistake', spot); steam.spoil = true; drawn(spot).querySelector('button').click(); await wait(100);
            const empty = drawn(spot).textContent; steam.spoil = false; await hide('mistake'); await show('mistake', spot);
            const again = drawn(spot).querySelector('button')?.textContent; spot.remove(); return [empty, again];"""
        )
        self.assertEqual(said, ["", "pressed 0"])

    async def test_a_plugin_that_empties_its_page_can_be_closed_and_opened_again(self):
        await self.room("empties", KEPT)
        said = await self.js(
            """const spot = place(); await show('empties', spot);
            spot.querySelector('iframe').contentDocument.body.replaceChildren(); await hide('empties');
            const left = spot.childNodes.length; await show('empties', spot);
            const again = drawn(spot).querySelector('button').textContent; await hide('empties');
            await __frameyRooms.close('empties'); await wait(100); spot.remove();
            return [left, again, document.querySelectorAll('iframe').length, steam.said.filter(x => x === 'gone' || x === 'bye').sort()];"""
        )
        self.assertEqual(said, [0, "pressed 0", 0, ["bye", "gone", "gone"]])

    async def test_fifty_openings_leave_no_old_pages(self):
        await self.room("often", KEPT)
        said = await self.js(
            """const spot = place(), old = [];
            for (let n = 0; n < 50; n++) { __frameyRooms.show('often', spot); old.push(new WeakRef(spot.querySelector('iframe').contentDocument)); await wait(5); }
            window.old = old; await hide('often'); spot.remove(); return document.querySelectorAll('iframe').length;""",
            20,
        )
        self.assertEqual(said, 1)
        await self.measured()  # Clears away what nobody holds.
        self.assertLess(await self.ask("old.filter(x => x.deref()).length"), 3)


class OnAGame(rooms_case.GameCase):
    js = Keep.js

    async def test_a_mistake_elsewhere_does_not_cost_what_was_typed(self):
        """Its badge on Steam's page breaks. Its own page is well and stays as it was."""
        code = rooms_case.badge("both", inside="if (steam.spoiled) throw new Error('mine')").split("export default")[0]
        code += "const R = React;" + PANEL.split("window.DFL;", 1)[1]
        self.assertEqual(await self.on("both", code + "\nexport default () => (%s);\n" % KEPT), {"on": True})
        press = "drawn(spot).querySelector('button')"
        await self.js("window.spot = place(); await show('both', spot); %s.click(); await hide('both');" % press)
        await self.ask("steam.spoiled = true; 1")
        await self.open()
        await self.look()
        self.assertGreater(sum(self.note("both")["failures"].values()), 0)
        said = await self.js("await show('both', spot); const now = %s.textContent; spot.remove(); return now;" % press)
        self.assertEqual(said, "pressed 1")


if __name__ == "__main__":
    unittest.main()
