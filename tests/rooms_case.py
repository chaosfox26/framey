"""What the tests of rooms with their watcher share: Framey's half, on the stand-in for Steam in a real browser."""

import asyncio
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import steam_standin as standin  # noqa: E402
from decky_runtime.steam import health, rooms  # noqa: E402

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


def loops(how):
    return HEAD + how + "\nexport default () => ({ onDismount() { said.push('bye'); } });\n"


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
                        ended=lambda host, why: self.told.append(why),
                    )
                },
            ),
            self.file,
            ready=True,
            times=times,
            page=lambda all: next(
                (p for p in all if self.steam.is_page(p) and p["title"] == "SharedJSContext"), None
            ),
        )
        self.addAsyncCleanup(made.close)
        return made

    def plugin(self, pid, code, **more):
        async def address():
            return self.steam.serve(pid + ".js", code)

        return rooms.Plugin(pid, pid.title(), ("Your games",), False, address, **more)

    async def on(self, pid, code, by=None):
        by, plugin = by or self.rooms, self.plugin(pid, code)
        by.agree(plugin)
        return await by.turn_on(plugin)

    async def ask(self, code, limit=10):
        return await self.steam.asked(code, limit)

    async def until(self, true, seconds=12):
        end = time.monotonic() + seconds
        while not true():
            self.assertLess(time.monotonic(), end, "it did not happen: %s" % self.rooms.state())
            await asyncio.sleep(0.05)

    async def gone(self, pid):
        await self.until(lambda: pid not in self.rooms.state()["open"])

    def off(self, pid, by=None):
        return (by or self.rooms).answers.why_off(pid)

    async def start_calling(self, body):
        """Steam itself calls what stands in its place, from its own timer."""
        await self.ask("(() => { %s; steam.go = true; })()" % body)
