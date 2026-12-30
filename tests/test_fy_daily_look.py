"""The daily look for updates waits until Framey has started, and loads nothing before that."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fy_startup
from updates_fixture import TimerLoop


class AfterTheStart(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.prefs, self.timers = {"autocheck": True}, TimerLoop()
        self.host = SimpleNamespace(
            pref=self.prefs.get, loop=lambda: self.timers, dev_on=lambda: False, upd=mock.Mock()
        )

    async def test_starting_only_sets_a_clock(self):
        fy_startup.start_optional(self.host)
        self.host.upd.assert_not_called()
        self.assertGreaterEqual(self.timers.timers[0].delay, 60)
        self.timers.timers[0].cb()
        self.host.upd().arm_autocheck.assert_called_once_with()

    async def test_turned_off_there_is_no_clock(self):
        self.prefs["autocheck"] = False
        fy_startup.start_optional(self.host)
        self.assertEqual(self.timers.timers, [])

    async def test_turned_off_in_the_first_minutes_nothing_is_loaded(self):
        fy_startup.start_optional(self.host)
        self.prefs["autocheck"] = False
        self.timers.timers[0].cb()
        self.host.upd.assert_not_called()


if __name__ == "__main__":
    unittest.main()
