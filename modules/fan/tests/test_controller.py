"""Runs the patched controller's own code against made-up sensors in a temporary folder.

It is tried on a small stand-in, and on Valve's real file when this machine has one (read only).
"""

import ast
import contextlib
import io
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALVE = Path('/usr/share/deckard-fan-control')
STAND_IN = ROOT / 'tests' / 'stand_in' / 'fancontrol.py'
COOL = {'curve': [[40, 32], [50, 38], [60, 47], [70, 58], [80, 78], [90, 98]]}
QUIET = {'ramp': [30, 60, 40, 90, 0]}


def patched(source):
    tree = ast.parse((ROOT / 'fan-apply.py').read_text())
    keep = [
        node
        for node in tree.body
        if (isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') in ('INTERP', 'REPORT', 'EDITS'))
        or (isinstance(node, ast.FunctionDef) and node.name == 'patched')
    ]
    names = {'STOCK_CONTROL': str(source), 'CONTROL': 'patched-controller'}
    exec(compile(ast.Module(body=keep, type_ignores=[]), 'fan-apply', 'exec'), names)
    return names['patched']()


class Rig:
    def __init__(self, source, base, profile):
        self.base = Path(base)
        self.names = {'__name__': 'controller'}
        sys.path.insert(0, str(source.parent))
        try:
            exec(compile(patched(source), 'controller', 'exec'), self.names)
        finally:
            sys.path.remove(str(source.parent))
        self.folder = self.base / 'cpu0_thermal'
        self.folder.mkdir()
        (self.folder / 'name').write_text('cpu0_thermal\n')
        self.config = {
            'hwmon_name': 'cpu0_thermal', 'sensor_name': 'temp1', 'nice_name': 'CPU0', 'max_temp': 95,
            'poll_mult': 1, 'temp_hysteresis': 1, 'T_threshold': 45, 'type': 'ffquad',
            'A_quad': 0.0076, 'B_quad': -0.52, 'C_quad': 28.8, 'A_ff': 1.5, 'B_ff': -15, **profile,
        }

    def heat(self, degrees):
        (self.folder / 'temp1_input').write_text('%d\n' % (degrees * 1000))

    def device(self):
        return self.names['Device'](str(self.base) + '/', self.config, 98, 1)

    def controller(self, *devices):
        """Valve's controller with these devices and a made-up fan, without its log and other sensors."""
        fan = self.base / 'fan'
        fan.mkdir()
        (fan / 'pwm1').write_text('44')
        (fan / 'fan1_input').write_text('9000')
        (fan / 'charge').write_text('Full')
        config = dict.fromkeys(('fan_min_time_on', 'fan_gain', 'ec_ramp_rate'), 1)
        config.update(
            charge_state_path=str(fan / 'charge'), fan_min_speed=30, fan_charging_min_speed=35,
            fan_max_speed=98, fan_rpm_scale=2, fan_hysteresis=6,
        )
        made = self.names['FanController'].__new__(self.names['FanController'])
        made.fan = self.names['Fan'](str(fan) + '/', config)
        made.devices = list(devices)
        made.power_rail_sensors = made.iiosensors = []
        made.power_rail_sensor_sum = 0
        made.fast_loop_interval, made.control_loop_ratio, made.log_ratio = 0, 5, 10**9
        made.initialize_log_file = lambda: None
        return made

    def rounds(self, controller, count, before=lambda number: None):
        """Run the real control loop. How often did it tell systemd that all is well, in each round?"""
        place = self.base / 'notify'
        told, number = [], 0

        def heard():
            nonlocal told
            try:
                while True:
                    if listener.recv(100) == b'WATCHDOG=1':
                        told[-1] += 1
            except BlockingIOError:
                pass

        def next_round():
            nonlocal number
            heard()
            if number == count:
                raise StopIteration
            told.append(0)
            before(number)
            number += 1

        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as listener:
            listener.bind(str(place))
            listener.setblocking(False)
            controller.fan.get_speed = next_round
            old = os.environ.get('NOTIFY_SOCKET')
            os.environ['NOTIFY_SOCKET'] = str(place)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    controller.loop_control()
            except StopIteration:
                pass
            except SystemExit:
                heard()
            finally:
                os.environ.pop('NOTIFY_SOCKET')
                if old is not None:
                    os.environ['NOTIFY_SOCKET'] = old
                place.unlink()
        return told

    def step(self, device, degrees):
        self.heat(degrees)
        device.get_avg_temp()
        with contextlib.redirect_stdout(io.StringIO()) as said:
            speed = device.get_output(0)
        return speed, said.getvalue()


class Checks:
    source = STAND_IN

    def rig(self, profile):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Rig(self.source, temp.name, profile)

    def test_reaching_the_limit_is_logged_even_when_the_fan_is_already_at_full_speed(self):
        rig = self.rig(COOL)
        rig.heat(60)
        device = rig.device()
        self.assertEqual(rig.step(device, 92), (98, ''))
        speed, said = rig.step(device, 96)
        self.assertEqual(speed, 98)
        self.assertIn('Warning: CPU0 temperature of 96.00', said)

    def test_the_warning_is_logged_once_for_each_time_the_limit_is_reached(self):
        rig = self.rig(COOL)
        rig.heat(60)
        device = rig.device()
        lines = [rig.step(device, t)[1].count('Warning') for t in (96, 97, 98, 80, 96, 96)]
        self.assertEqual(lines, [1, 0, 0, 0, 1, 0])

    def test_the_limit_always_means_full_speed(self):
        for profile in (COOL, QUIET):
            rig = self.rig(profile)
            rig.heat(60)
            device = rig.device()
            self.assertEqual([rig.step(device, t)[0] for t in (95, 99, 95, 110)], [98] * 4)

    def test_from_80_degrees_the_fan_never_goes_below_78(self):
        rig = self.rig(QUIET)
        rig.heat(60)
        device = rig.device()
        self.assertEqual(rig.step(device, 60)[0], 42)
        for degrees in (80, 85, 90, 94):
            self.assertGreaterEqual(rig.step(device, degrees)[0], 78)

    def test_a_sensor_that_cannot_be_read_at_start_counts_as_at_its_limit(self):
        rig = self.rig(COOL)
        with contextlib.redirect_stdout(io.StringIO()):
            device = rig.device()
            device.get_avg_temp()
            self.assertEqual(device.get_output(0), 98)

    def test_a_sensor_that_stops_answering_ends_the_controller(self):
        rig = self.rig(COOL)
        rig.heat(60)
        device = rig.device()
        (rig.folder / 'temp1_input').unlink()
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(20):
                device.get_avg_temp()
            with self.assertRaises(SystemExit):
                device.get_avg_temp()

    def loop(self):
        rig = self.rig(COOL)
        rig.heat(60)
        return rig, rig.controller(rig.device())

    def test_every_good_round_is_told_to_systemd_once(self):
        rig, controller = self.loop()
        self.assertEqual(rig.rounds(controller, 4), [0, 1, 1, 1])
        self.assertEqual((rig.base / 'fan/pwm1').read_text(), '47')

    def test_a_round_without_a_real_temperature_is_not_a_good_one(self):
        rig, controller = self.loop()
        sensor = rig.folder / 'temp1_input'

        def before(number):
            sensor.write_text({2: 'nonsense', 3: '255000', 4: ''}.get(number, '60000'))
        self.assertEqual(rig.rounds(controller, 6, before), [0, 1, 0, 0, 0, 1])

    def test_one_sensor_that_is_not_read_is_enough(self):
        rig, controller = self.loop()
        controller.devices.append(rig.device())
        self.assertEqual(rig.rounds(controller, 2), [0, 1])
        controller.devices[1].get_avg_temp = lambda: 60
        self.assertEqual(rig.rounds(controller, 3), [0, 0, 0])

    def test_a_loop_that_only_goes_round_is_not_healthy(self):
        rig, controller = self.loop()
        controller.loop_read_sensors = lambda: None
        self.assertEqual(rig.rounds(controller, 3), [0, 0, 0])

    def test_a_fan_that_stays_slower_than_asked_is_not_healthy(self):
        for fan, healthy in (('30', 0), ('43', 0), ('44', 1), ('46', 1), ('98', 1), ('', 0), (None, 0)):
            with self.subTest(fan=fan):
                rig, controller = self.loop()
                pwm = rig.base / 'fan/pwm1'
                set_speed = controller.fan.set_speed

                def ignored(speed, pwm=pwm, fan=fan, set_speed=set_speed):
                    set_speed(speed)
                    pwm.unlink()
                    if fan is not None:
                        pwm.write_text(fan)
                controller.fan.set_speed = ignored
                self.assertEqual(rig.rounds(controller, 2), [0, healthy])

    def test_it_also_works_when_nobody_listens(self):
        rig, controller = self.loop()
        controller.fan.get_speed = iter([None, None]).__next__
        self.assertNotIn('NOTIFY_SOCKET', os.environ)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(StopIteration):
            controller.loop_control()


class StandIn(Checks, unittest.TestCase):
    pass


@unittest.skipUnless((VALVE / 'fancontrol.py').is_file(), "Valve's fan controller is not on this machine")
class ValvesOwn(Checks, unittest.TestCase):
    source = VALVE / 'fancontrol.py'


if __name__ == '__main__':
    unittest.main()
