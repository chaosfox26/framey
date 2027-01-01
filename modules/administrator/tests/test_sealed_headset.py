"""The administrator's part on a pretend headset: placed, asked, updated, restarted and removed. See box.py.

It starts a real systemd in a sealed box, which only works outside the test room, so it runs when asked:
ADMIN_BOX=1 FRAMEY_BATTERY_LIMIT=CLONE python3 -B -m unittest discover -s modules/administrator/tests -p test_sealed_headset.py
CLONE is a folder with EpicGazel/frame-battery. Without it, the tests with the real Battery Limit are skipped.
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

    def battery(self):
        files = box.battery_limit()
        if files is None:
            self.skipTest("set FRAMEY_BATTERY_LIMIT to a clone of EpicGazel/frame-battery")
        self.headset.bring(files)

    def test_battery_limit_the_whole_way_through_framey(self):
        self.battery()
        self.headset.start("battery_limit_through_framey")

    def test_the_whole_way_through_framey(self):
        self.headset.start("the_whole_way_through_framey")

    def test_a_plugin_that_hangs_and_settings_that_stay_behind(self):
        print(*self.headset.start("bad_days"), sep="\n")

    def test_the_real_battery_limit_with_a_made_up_charger(self):
        self.battery()
        self.headset.start("battery_limit_as_its_maker_wrote_it")

    def test_battery_limit_never_runs_twice_starts_with_the_headset_and_goes_with_framey(self):
        self.battery()
        self.headset.start("its_own_installer_was_first")
        self.headset.start("battery_limit_after_a_restart")

    def test_it_runs_as_administrator_and_is_told_what_decky_loader_tells(self):
        self.headset.start("it_runs_as_administrator_and_is_told_what_decky_loader_tells")

    def test_its_page_reaches_its_own_program_and_no_other(self):
        self.headset.start("its_page_reaches_its_own_program_and_no_other")

    def test_an_update_keeps_the_settings_and_can_be_undone_also_after_a_restart(self):
        self.headset.start("an_update_keeps_the_settings_and_can_be_undone")
        self.headset.start("after_a_restart")

    def test_failures_change_nothing(self):
        self.headset.start("failures_change_nothing")

    def test_the_part_renews_itself_and_goes_back_when_the_new_one_does_not_work(self):
        self.headset.start("the_part_renews_itself")

    def test_remove_and_leave(self):
        self.headset.start("remove_and_leave")

    def test_a_steamos_without_a_folder_on_the_large_disk(self):
        small = box.Headset(large=False)
        self.addCleanup(small.close)
        small.start("without_a_large_disk")


if __name__ == "__main__":
    unittest.main()
