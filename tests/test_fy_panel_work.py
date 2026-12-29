"""How much work Framey does each time it looks whether its panel is visible.

It looks twice a second for as long as a panel is open, so waste here costs battery and
heat all the time. The work is counted, not timed: a slow or busy computer runs the same
lines of code as a fast one, so these tests say something about Framey only.
"""

import asyncio
import statistics
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import fy_panel
import test_fy_panel as fakes

LOOK = ("native", "dashboard_visible")
LOOKS = 9
# On 2026-12-28 each look ran 107 lines of Framey's own code, the same for every kind of panel.
# Work inside Python itself or SteamVR is not counted.
MOST_LINES = 150
LEAST_PAUSE = 0.5  # seconds between two looks
TOO_MANY = """Each look at the panel now runs %s lines of Framey's code, and %d is the most.
Find what was added to the loop in fy_panel.py that runs twice a second, and do it less often.
If every look really needs it, raise MOST_LINES here and write down why."""


class Native(fakes.FakeNative):
    """The usual stand-in for SteamVR does not note this question. Here it would be extra work."""

    def steam_visible(self):
        self.trace.append(("native", "steam_visible"))
        return super().steam_visible()


class Looks(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.host = fakes.FakeHost()

        async def at_once(function, *args):
            return function(*args)

        self.controller = fy_panel.Controller(
            self.host,
            native_factory=lambda **_: Native(self.host.trace),
            browser_factory=lambda _: fakes.FakeBrowser(self.host.trace),
            native_runner=at_once,
        )
        self.host.panel_controller = self.controller
        self.addAsyncCleanup(self.controller.close)

    async def looks(self, mode):
        """Open a panel and watch it. Return the lines run and the calls made for each look."""
        lines, starts = 0, []

        def count(frame, event, _):
            nonlocal lines
            path = Path(frame.f_code.co_filename)
            if path.parent != ROOT:
                return None
            lines += event == "line"
            return count

        class Trace(list):
            def append(trace, entry):
                if entry[:2] == LOOK:
                    starts.append((lines, len(trace)))
                super().append(entry)

        self.host.trace = Trace()
        result = await self.controller.request(mode)
        self.assertFalse(result.get("error"), result)
        await self.controller.apply_pending()
        starts.clear()
        before = sys.gettrace()
        sys.settrace(count)
        try:
            async with asyncio.timeout(30):
                while len(starts) <= LOOKS:
                    await asyncio.sleep(0.01)
        finally:
            sys.settrace(before)
        # The first is left out: code that already ran when the counting began is not counted.
        pairs = list(zip(starts[1:], starts[2:]))
        ran = [then[0] - now[0] for now, then in pairs]
        calls = [tuple(self.host.trace[now[1] : then[1]]) for now, then in pairs]
        return ran, calls

    async def check(self, mode):
        with (
            mock.patch.object(fy_panel, "POLL_INTERVAL", 0.01),
            mock.patch.object(fy_panel, "ALIGN_INTERVAL", 3600),
        ):
            ran, calls = await self.looks(mode)
        self.assertEqual(set(calls), {(LOOK, ("native", "own_visible"))})
        self.assertGreater(min(ran), 20, "the counting does not work")
        middle = statistics.median(ran)
        self.assertLessEqual(middle, MOST_LINES, TOO_MANY % (middle, MOST_LINES))

    def test_the_pause_between_two_looks_stays_long_enough(self):
        self.assertGreaterEqual(fy_panel.POLL_INTERVAL, LEAST_PAUSE)

    async def test_a_look_at_a_floating_panel_asks_two_things_and_stays_small(self):
        await self.check("floating")

    async def test_a_look_at_a_dashboard_panel_asks_two_things_and_stays_small(self):
        await self.check("dashboard")

    async def test_a_look_at_the_launcher_asks_two_things_and_stays_small(self):
        await self.check("compact")


if __name__ == "__main__":
    unittest.main()
