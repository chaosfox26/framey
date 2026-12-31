"""Breaks one thing at a time on a sealed, made-up headset and checks who runs the fan afterwards.

Slow (over 10 minutes), so it only runs when asked: FAN_BOX=1 python3 -B -m unittest tests/test_every_failure.py
It uses a real systemd and Valve's real controller. See box.py for how it is kept away from the real fan.
"""

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import box

FULL = 98


@unittest.skipUnless(
    os.environ.get("FAN_BOX") and box.possible(), "slow: set FAN_BOX=1 on a Steam Frame"
)
class EveryFailure(unittest.TestCase):
    def play(self, name):
        seen = box.play(name)
        self.log = "\n".join(seen.pop("log"))
        print("\n%s %s" % (name, json.dumps(seen)), file=sys.stderr)
        return seen

    def never_low(self, seen):
        """Writing full speed after a stop takes a moment, but never longer than this.

        2 seconds, because Valve's own controller also takes 1 to 2 seconds to react: it acts once a
        second, on the average of the last second. The old faults lasted for 39 seconds or more.
        """
        self.assertLess(seen["low_alone"], 2, self.log)

    def valve_takes_over(self, seen, within):
        self.assertIsNotNone(seen["valve_after"], self.log)
        self.assertLess(seen["valve_after"], within, self.log)
        self.never_low(seen)

    def held_at_full_speed(self, seen):
        self.never_low(seen)
        self.assertGreater(seen["full"], 0.8, self.log)
        self.assertGreater(int(seen["service"]["NRestarts"]), 0, "it gave up")
        self.assertNotEqual(seen["service"]["ActiveState"], "failed", "it gave up")

    def controlled_all_along(self, seen, who):
        self.assertEqual((seen["code"], seen["version"], seen["path"]), (0, "9.9.9", "active"), self.log)
        self.assertEqual(seen["who"], [who], self.log)
        self.assertIn("frame-fan-guard.conf", seen["overrides"])
        self.never_low(seen)

    def test_the_app_moves_on_from_101(self):
        seen = self.play("app_moves_on_from_101")
        self.assertTrue(seen["old_ran"], self.log)
        self.controlled_all_along(seen, "ours --run")

    def test_the_app_installs_for_the_first_time(self):
        self.controlled_all_along(self.play("app_installs_for_the_first_time"), "valve --run")

    def test_the_app_installs_but_the_profile_cannot_start(self):
        seen = self.play("app_install_cannot_start_the_profile")
        self.controlled_all_along(seen, "valve --run")
        self.assertEqual(seen["reason"], "valve")

    def test_of_quick_presses_the_last_one_counts(self):
        seen = self.play("presses_in_a_row")["seen"]
        self.assertEqual(len(seen), 6)
        for name, end in seen.items():
            with self.subTest(name):
                self.assertTrue(end["right"], (end["applied"], self.log))
                self.assertEqual(end["who"], ["valve --run" if "own after" in name else "ours --run"], self.log)
                self.never_low(end)

    def test_the_chosen_profile_comes_back_by_itself_at_a_start(self):
        ours, valve = "ours --run", "valve --run"
        expected = {
            "nothing changed": (ours, ours, None),
            "valve changed a comment": (valve, ours, None),
            "our changes no longer fit": (valve, valve, "valve"),
            "and the next start": (valve, valve, "valve"),
            "a later update fits again": (valve, ours, None),
            "rolled back": (ours, ours, None),
            "rolled back, stock was chosen": (ours, valve, None),
        }
        seen = self.play("starts_after_updates")["seen"]
        self.assertEqual({k: (v["first"], *v["then"], v["reason"]) for k, v in seen.items()}, expected, self.log)
        for name, start in seen.items():
            with self.subTest(start=name):
                self.assertTrue(start["settled"])
                self.assertEqual(start["service"], "inactive")
                self.assertEqual(start["cooler"], name.startswith("rolled back"))
                self.never_low(start)

    def test_a_power_cut_while_moving_from_101_does_not_lose_the_profile(self):
        start = self.play("power_cut_while_moving")["seen"]["power cut"]
        self.assertEqual((start["first"], start["then"], start["settled"]), ("valve --run", ["ours --run"], True), self.log)
        self.never_low(start)

    def test_a_renamed_controller_of_valve_that_works_never_raises_the_alarm(self):
        played = self.play('renamed_program')
        said = [code for _, _, notices, _, _ in played['seen'] for code in notices]
        self.assertNotIn('lost', said, self.log)
        self.assertIn('unproven', said)
        _, control, notices, reason, _ = played['seen'][-1]
        self.assertEqual((played['active'], control, notices, reason), ('active', 'valve', ['fallback'], 'valve'), self.log)

    def test_trying_profiles_while_valves_program_has_a_new_name_is_no_alarm(self):
        seen = self.play('trying_profiles_with_a_new_program')['seen']
        self.assertNotIn('lost', [code for _, _, notices, _, _ in seen for code in notices], self.log)
        self.assertEqual((seen[-1][1], seen[-1][3]), ('unsure', 'valve'), self.log)

    def test_a_new_program_that_does_not_control_the_fan_is_never_called_control(self):
        for name in ('new_program_does_nothing', 'new_program_ignores_the_fan'):
            with self.subTest(name=name):
                seen = self.play(name)['seen']
                self.assertNotIn('valve', [control for _, control, _, _, _ in seen], self.log)
                self.assertIn('lost', [code for _, _, notices, _, _ in seen for code in notices], self.log)

    def test_our_controller_hangs(self):
        seen = self.play("our_controller_hangs")
        self.assertLess(seen["full_after"], 13, self.log)
        self.valve_takes_over(seen, 16)
        self.assertEqual(seen["reason"], "stopped")

    def test_valves_controller_hangs_with_stock(self):
        seen = self.play("stock_controller_hangs")
        self.assertLess(seen["full_after"], 15, self.log)
        self.valve_takes_over(seen, 18)

    def test_a_controller_that_works_is_left_alone(self):
        self.assertEqual(self.play("nothing_hangs")["quiet"], {"ours": True, "valve": True}, self.log)

    def test_our_controller_is_empty(self):
        self.valve_takes_over(self.play("damaged_controller"), 10)

    def test_our_controller_is_cut_off(self):
        self.valve_takes_over(self.play("cut_off_controller"), 10)

    def test_our_controller_crashes_once(self):
        seen = self.play('our_controller_crashes_once')
        self.valve_takes_over(seen, 10)
        self.assertEqual(seen['reason'], 'stopped', self.log)
        self.assertLess(seen['reason_after'], 2, 'written only after the 3 seconds of watching')

    def test_our_controller_keeps_ending_although_every_file_is_right(self):
        seen = self.play('ends_cleanly_with_the_right_files')
        self.valve_takes_over(seen, 60)
        self.assertGreater(seen['full'], 0.7, self.log)

    def test_a_sensor_is_gone_with_stock(self):
        self.held_at_full_speed(self.play('stock_and_a_sensor_gone'))

    def test_a_sensor_is_gone_while_the_chip_is_hot(self):
        seen = self.play("sensor_gone_while_hot")
        self.held_at_full_speed(seen)
        self.assertLess(int(seen["service"]["NRestarts"]), 15, "it restarts in a tight loop")

    def test_control_comes_back_when_the_sensor_does(self):
        seen = self.play("sensor_comes_back")
        self.held_at_full_speed(seen["before"])
        self.assertIsNotNone(seen["back_after"], self.log)
        self.never_low(seen)

    def test_a_new_steamos_starts_its_controller_in_another_way(self):
        self.valve_takes_over(self.play("new_start_command"), 10)

    def test_everything_of_ours_is_gone_except_what_steamos_keeps(self):
        self.valve_takes_over(self.play("everything_of_ours_gone"), 10)

    def test_the_recovery_script_is_empty(self):
        self.valve_takes_over(self.play("recovery_script_empty"), 65)

    def test_valves_controller_ends_as_if_all_was_well(self):
        seen = self.play("stock_controller_exits_cleanly")
        self.held_at_full_speed(seen["before"])
        self.valve_takes_over(seen, 65)

    def test_the_service_is_stopped_by_hand(self):
        seen = self.play("stopped_by_hand")
        self.assertEqual((seen["who"], seen["speed"]), ([], FULL))
        self.never_low(seen)


if __name__ == "__main__":
    unittest.main()
