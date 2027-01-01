"""Plugins that put something of their own in the place of a page's part: a function, a class, an element. Each is guarded
like every other change of a page. On the stand-in for Steam, in a real browser; every plugin is made up."""

import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402
import test_rooms_every_page as every  # noqa: E402

HEAD, HOME, sign = rooms_case.PAGES_HEAD, every.HOME, every.sign
GAME = "/library/app/:appid"
# Ways to write something of one's own in the place of a page's part, without Decky's tools. `fails()` throws while
# steam.angry is set.
PUT = """
const fails = () => { if (steam.angry) throw new Error("made up"); };
class Mine extends React.Component { render() { fails(); return h(this.props.was, this.props.own); } }
class Raw extends parent.steam.React.Component { render() { fails(); return h(this.props.was, this.props.own); } }
const patch = routerHook.addPatch(%(path)s, props => { const it = props.children, was = it.type, own = it.props; %(put)s; return props; });
export default () => ({ onDismount() { routerHook.removePatch(%(path)s, patch); } });
"""
AROUND = "p => { fails(); return h(was, p); }"
WAYS = {
    "a function that only fails": "it.type = () => { throw new Error('made up'); }",
    "a function around Steam's": "it.type = " + AROUND,
    "one that draws an object": "it.type = p => (steam.angry ? { made: 'up' } : h(was, p))",
    "one that fails after its hooks": "it.type = p => { React.useState(0); fails(); return h(was, p); }",
    "an async one": "it.type = async p => h(was, p)",
    "a class": "it.type = Raw; it.props = { ...own, was, own }",
    "a class of its own React": "it.type = Mine; it.props = { ...own, was, own }",
    "memo": "it.type = parent.steam.React.memo(" + AROUND + ")",
    "memo of its own React": "it.type = React.memo(" + AROUND + ")",
    "forwardRef": "it.type = parent.steam.React.forwardRef(" + AROUND + ")",
    "no part at all": "it.type = undefined",
    "an element": "const One = " + AROUND + "; props.children = h(One, own)",
    "an element around Steam's": "const One = ({ children }) => { fails(); return children; }; props.children = h(One, null, h(was, own))",
    "an element of a class": "props.children = h(Mine, { ...own, was, own })",
    "one more change on top": "it.type = "
    + AROUND
    + "; D.afterPatch(props.children, 'type', (_, drawn) => drawn)",
    "its own element for all that was drawn": "const One = ({ children }) => { fails(); return children; };"
    " D.afterPatch(it, 'type', (_, drawn) => h(One, null, drawn))",
}


def put(name, path, how):
    return HEAD % {"name": name} + PUT % {"path": json.dumps(path), "put": how}


class OwnParts(every.Pages):
    """A plugin puts something of its own in the place of the page's part. It is guarded like every other change."""

    AT = {GAME: ("/library/app/700101", "Play  Notes"), HOME: ("/library/home", "home")}

    async def open_and_see(self, path, text):
        await self.go("/chat")
        if "REPLACED" in await self.ask(
            "steam.text()"
        ):  # By the case before, which has failed for that.
            await self.ask("steam.anewWindow(); 1")
        await self.shows("")
        await self.go(self.AT[path][0])
        await self.shows(text)

    async def failures(self, name):
        await self.look()
        return sum(self.note(name)["failures"].values())

    async def test_each_way_leaves_steams_page_and_is_counted(self):
        for path, (_, text) in self.AT.items():
            for what, how in WAYS.items():
                with self.subTest(what, path=path):
                    await self.ask("steam.angry = true; 1")
                    await self.turn_on(a=put("a", path, how), b=sign("b", path))
                    for n in (1, 2, 3):
                        await self.open_and_see(path, text + "[b]")
                        self.assertEqual(await self.failures("a"), n)
                    await self.sees("a", lambda it: it["why"] == "kept failing")
                    self.assertEqual(self.note("b")["failures"], {})
                    await self.open_and_see(path, text + "[b]")
                    self.assertEqual(await self.failures("a"), 3, "it is left out now")
                    self.assertEqual(await self.ask("steam.heard"), [])
                    if (
                        what != "one more change on top"
                    ):  # There React sees the mistake before Framey does.
                        self.assertEqual(await self.ask("steam.reports"), [], "Valve was told")
                    await self.go("/chat")
                    for name in "ab":
                        await self.rooms.turn_off(name)
                    await self.ask("steam.reports.length = steam.heard.length = 0; 1")
        await self.nothing_left()

    async def test_one_that_works_stays_as_it_is(self):
        """Also between the changes of two others, and when it begins to fail later."""
        for path, (_, text) in self.AT.items():
            for what in (
                "a function around Steam's",
                "a class",
                "memo",
                "an element around Steam's",
            ):
                with self.subTest(what, path=path):
                    await self.ask("steam.angry = false; 1")
                    how = WAYS[what] + "; steam.mine = (steam.mine || 0) + 1"
                    await self.turn_on(b=sign("b", path), a=put("a", path, how), c=sign("c", path))
                    before = await self.ask("steam.mine || 0")
                    await self.open_and_see(path, text + "[b][c]")
                    self.assertEqual(await self.failures("a"), 0)
                    self.assertGreaterEqual(await self.ask("steam.mine"), before)
                    await self.ask("steam.angry = true; 1")
                    await self.open_and_see(path, text + "[b][c]")
                    self.assertEqual(await self.failures("a"), 1)
                    await self.go("/chat")
                    for name in "abc":
                        await self.rooms.turn_off(name)
        await self.nothing_left()

    async def test_steams_part_with_properties_that_it_cannot_use(self):
        """Steam's own part then fails, because of the plugin. React has told Steam's reporter before Framey hears it."""
        await self.turn_on(
            a=put("a", GAME, "Object.defineProperty(it.props, 'renderFunc', { value: null })")
        )
        await self.open_and_see(GAME, "Play  Notes")
        self.assertEqual(await self.failures("a"), 1)


if __name__ == "__main__":
    unittest.main()
