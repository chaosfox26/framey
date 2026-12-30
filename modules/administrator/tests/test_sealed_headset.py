"""The administrator's part on a pretend headset: placed, asked, updated, restarted and removed. See box.py.

It starts a real systemd in a sealed box, which only works outside the test room, so it runs when asked:
ADMIN_BOX=1 python3 -B -m unittest discover -s modules/administrator/tests -p test_sealed_headset.py
"""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import box


@unittest.skipUnless(
    os.environ.get("ADMIN_BOX") and box.possible(), "slow: set ADMIN_BOX=1 on a Steam Frame"
)
class Sealed(unittest.TestCase):
    def setUp(self):
        self.headset = box.Headset()
        self.addCleanup(self.headset.close)

    def test_the_whole_way_through_framey(self):
        self.headset.start("the_whole_way_through_framey")

    def test_the_limits_are_the_ones_steamos_uses(self):
        self.headset.start("the_limits_are_the_ones_steamos_uses")

    def test_an_update_keeps_the_settings_and_can_be_undone_also_after_a_restart(self):
        self.headset.start("an_update_keeps_the_settings_and_can_be_undone")
        self.headset.start("after_a_restart")

    def test_failures_change_nothing(self):
        self.headset.start("failures_change_nothing")

    def test_the_part_renews_itself_and_goes_back_when_the_new_one_does_not_work(self):
        self.headset.start("the_part_renews_itself")

    def test_remove_and_leave(self):
        self.headset.start("remove_and_leave")


if __name__ == "__main__":
    unittest.main()
