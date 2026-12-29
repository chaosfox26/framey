"""What rooms cost and whether they give it back: 20 made-up plugins turned on and off 50 times, through the front
door, with the watcher's debugger on. Prints what it measured. Takes a few minutes; FRAMEY_ROUNDS makes it shorter."""

import asyncio
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import steam_standin as standin  # noqa: E402
import rooms_case as watched  # noqa: E402

ROUNDS = int(os.environ.get("FRAMEY_ROUNDS", 50))
MB = 1 << 20
# Leaves everything behind that a careless plugin leaves: a timer, a listener on its window, a lent function that Steam
# keeps, a part in Steam's page and 100 kB of its own.
CARELESS = (
    watched.HEAD
    + """
const mine = new Array(12800).fill(1.5);
setInterval(() => mine.length, 1000);
addEventListener('message', () => mine.length);
const lent = parent.__frameyRooms.room(%s).lend(() => mine.length);
(steam.kept ||= []).push(lent);
function Panel() { const [n] = R.useState(mine.length); return h('button', { onClick: () => mine.pop() }, 'n' + n); }
export default () => ({ content: h(Panel) });
"""
)


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class Memory(watched.RoomsCase):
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
        return said["usedSize"] / MB, frames, said["documents"]

    async def test_twenty_plugins_on_and_off_fifty_times(self):
        await self.on("stays", watched.CALM)
        names = ["plugin-%d" % n for n in range(20)]
        rounds = {}
        for round_ in range(1, ROUNDS + 1):
            for name in names:
                self.assertEqual(await self.on(name, CARELESS % json.dumps(name)), {"on": True})
            await self.ask(
                "(() => { for (const f of document.querySelectorAll('iframe')) { const id = f.getAttribute('data-framey-room'); __frameyRooms.show(id, document.body); } })()"
            )
            if round_ == 1:
                full = await self.measured()
            for name in names:
                await self.rooms.turn_off(name)
            if round_ in (1, ROUNDS // 2, ROUNDS):
                rounds[round_] = await self.measured()
        for round_, (mb, frames, documents) in rounds.items():
            print(
                "round %d: %.2f MB, %d frames, %d documents" % (round_, mb, frames, documents),
                file=sys.stderr,
            )
        print("20 rooms open: %.2f MB more" % (full[0] - rounds[1][0]), file=sys.stderr)
        half, whole = rounds[ROUNDS // 2], rounds[ROUNDS]
        self.assertEqual((half[1], whole[1]), (1, 1), "only the room that stays")
        self.assertLessEqual(whole[2], half[2] + 1, "closed rooms were cleared from memory")
        self.assertLess(whole[0] - half[0], 2)
        self.assertLess(whole[0] - rounds[1][0], 4)
        await asyncio.sleep(0)


# Only what is written here; the tests of the borrowed class run in their own file.
for name in dir(watched.RoomsCase):
    if name.startswith("test_"):
        setattr(Memory, name, None)
del name


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([Memory("test_twenty_plugins_on_and_off_fifty_times")])


if __name__ == "__main__":
    unittest.main()
