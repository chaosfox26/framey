"""What the tests of rooms with their watcher share: Framey's half, on the stand-in for Steam in a real browser."""

import asyncio
import json
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import steam_standin as standin  # noqa: E402
from decky_runtime.steam import decky_plugins  # noqa: E402
from inside_steam import framey_plugins, health, rooms  # noqa: E402

QUICK = health.Times(
    ask=0.6,
    answer=0.6,
    patient=1.2,
    quiet=0,
    halt=1.5,
    look_again=0.5,
    last_resort=2.5,
    draw=0.4,
    step=0.4,
    look=4,
    stay=3,
)
HEAD = "const R = window.SP_REACT, h = R.createElement, steam = parent.steam, said = steam.said ||= [];\n"
CALM = (
    HEAD
    + "steam.calm = (steam.calm || 0) + 1;\nexport default () => ({ onDismount() { said.push('bye'); } });\n"
)

# They find their place on the page of a game in the way that the known plugins do.
API = "window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2, '%(name)s')"
PAGES_HEAD = (
    "const { routerHook } = "
    + API
    + ", React = window.SP_REACT, h = React.createElement, D = window.DFL, steam = parent.steam, said = steam.said ||= [];\n"
)
BADGE = (
    PAGES_HEAD
    + """
const Badge = () => { %(inside)s; return h("u", null, "[%(name)s]"); };
const patch = routerHook.addPatch("/library/app/:appid", tree => {
    const page = D.findInReactTree(tree, x => x?.renderFunc);
    if (page) D.afterPatch(page, "renderFunc", D.createReactTreePatcher(
        [it => D.findInReactTree(it, x => x?.props?.children?.props?.overview)?.props?.children],
        (args, drawn) => {
            steam.%(name)s = (steam.%(name)s || 0) + 1;
            %(change)s;
            const box = D.findInReactTree(drawn, x => Array.isArray(x?.props?.children) && x?.props?.className?.includes(D.appDetailsClasses.InnerContainer));
            box?.props.children.splice(1, 0, h(Badge, { key: "%(name)s" }));
            return drawn;
        }));
    return tree;
});
export default () => ({ onDismount() { routerHook.removePatch("/library/app/:appid", patch); said.push("bye %(name)s"); } });
"""
)


def loops(how):
    return HEAD + how + "\nexport default () => ({ onDismount() { said.push('bye'); } });\n"


def badge(name, change="", inside=""):
    return BADGE % {"name": name, "change": change, "inside": inside}


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class RoomsCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.steam = await asyncio.to_thread(standin.StandIn().__enter__)
        self.addCleanup(self.steam.__exit__)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "decky-rooms.json"
        self.safe, self.broke, self.told = (
            False,
            [],
            [],
        )  # When Steam's page broke, as fy_way_out would know it
        self.held = {}  # Whom fy_way_out holds back, because they are new, and its words for that
        self.rooms = self.framey()

    def breaks(self, host, since):
        return sum(at > since for at in self.broke)

    def framey(self, times=QUICK):
        made = rooms.Rooms(
            self.steam.host(
                safe=lambda: self.safe,
                MODS={
                    "fy_way_out": types.SimpleNamespace(
                        breaks=self.breaks,
                        starting=lambda host, pids: self.told.append(pids),
                        ended=lambda host, why, pid=None, among=None: self.told.append(why),
                        why_off=lambda host, pid: self.held.get(pid, ""),
                    )
                },
            ),
            self.file,
            kinds={"decky": decky_plugins, "framey": framey_plugins}.get,
            ready=True,
            times=times,
            page=lambda all: next(
                (p for p in all if self.steam.is_page(p) and p["title"] == "SharedJSContext"), None
            ),
        )
        self.addAsyncCleanup(made.close)
        return made

    def plugin(self, pid, code, **more):
        async def opening():
            if more.get("kind") == "framey":
                return {"code": code}
            return {"url": self.steam.serve(pid + ".js", code)}

        return rooms.Plugin(pid, pid.title(), ("Your games",), False, opening, **more)

    async def on(self, pid, code, by=None, **more):
        by, plugin = by or self.rooms, self.plugin(pid, code, **more)
        by.agree(plugin)
        return await by.turn_on(plugin)

    async def ask(self, code, limit=10):
        return await self.steam.asked(code, limit)

    async def until(self, true, seconds=60):
        # Counted in steps: a clock also runs while a hot computer lets this program rest.
        for _ in range(seconds * 20):
            if true():
                return
            await asyncio.sleep(0.05)
        self.fail("it did not happen: %s" % self.rooms.state())

    async def gone(self, pid):
        await self.until(lambda: pid not in self.rooms.state()["open"])

    def off(self, pid, by=None):
        return (by or self.rooms).answers.why_off(pid)

    async def measured(self):
        """Steam's page after everything that can go has gone: MB of objects, frames, documents."""
        host = self.steam.host()
        page = next(
            p
            for p in await host.tabs()
            if self.steam.is_page(p) and p["title"] == "SharedJSContext"
        )
        ws = await host.WS.open(page["webSocketDebuggerUrl"])
        said = {}
        try:
            for number, method in enumerate(
                (
                    "HeapProfiler.collectGarbage",
                    "HeapProfiler.collectGarbage",
                    "Runtime.getHeapUsage",
                    "Memory.getDOMCounters",
                )
            ):
                await ws.send({"id": number, "method": method})
                while (reply := json.loads(await ws.recv())).get("id") != number:
                    pass
                said.update(reply["result"])
        finally:
            ws.abort()
        frames = await self.ask("document.querySelectorAll('iframe').length")
        return said["usedSize"] / (1 << 20), frames, said["documents"]

    async def start_calling(self, body):
        """Steam itself calls what stands in its place, from its own timer."""
        await self.ask("(() => { %s; steam.go = true; })()" % body)


class GameCase(RoomsCase):
    """Plugins that change the page of a game."""

    async def go(self, place):
        await self.ask("steam.way.push(%s); 1" % json.dumps(place))

    async def open(self, appid=700101):
        await self.go("/library/home")
        await self.go("/library/app/%d" % appid)

    async def shows(self, text):
        end = asyncio.get_running_loop().time() + 8
        while (now := await self.ask("steam.text()")) != text:
            self.assertLess(asyncio.get_running_loop().time(), end, "Steam shows %r" % now)
            await asyncio.sleep(0.05)

    async def ready(self):
        """Until the change is in Steam's list of pages: the search for that list takes a moment."""
        for _ in range(100):
            if (await self.host("layout.makerOf ? 1 : 0")) and await self.ask(
                "steam.listeners() > 1"
            ):
                await asyncio.sleep(0.2)
                return
            await asyncio.sleep(0.05)
        self.fail("the page of a game was not found")

    async def host(self, what):
        return await self.ask("window.__frameyRooms." + what)

    def note(self, pid):
        return next(room for room in self.noted["rooms"] if room["id"] == pid)

    async def look(self):
        self.noted = await self.host("state()")

    async def two(self, one=None, other=None):
        for name, code in (("a", one or badge("a")), ("b", other or badge("b"))):
            self.assertEqual(await self.on(name, code), {"on": True})
        await self.ready()
        await self.open()
