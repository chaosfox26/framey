import ast
import asyncio
import importlib.util
import itertools
import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location('fan_backend_under_test', ROOT / 'backend.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Headset:
    """A made-up headset in a temporary folder: a fan, one sensor and Valve's files."""

    def __init__(self, base):
        self.base = Path(base)
        self.backend = load()
        self.hwmon = self.base / 'hwmon'
        self.valve = self.base / 'valve'
        self.valve.mkdir()
        self.fan = self.sensor('slg4ax46073v', fan1_input=17258, pwm1=98)
        self.cpu = self.sensor('cpu0_thermal', temp1_input=61200)
        self.backend.VALVE = self.valve
        self.backend.CONF = self.base / 'config'
        self.backend.REQUEST = self.backend.CONF / 'fan.json'
        self.backend.SAVED = self.backend.CONF / 'fan-profiles.json'
        self.backend.APPLIED = self.base / 'applied.json'
        self.backend.CONFIG = self.base / 'ours.yaml'
        self.root = self.base / 'root'
        self.backend.PART = self.root / 'fan-apply.py'
        self.backend.WATCHER = self.root / 'frame-fan.path'
        self.backend.OVERRIDE = self.root / 'frame-fan.conf'
        self.backend.KEEP = self.root / 'keep.conf'
        self.backend.UNIT = self.root / 'deckard-fan-control.service'
        self.backend.SERVICE = self.base / 'cgroup/deckard-fan-control.service/cgroup.procs'
        self.backend.PROC = self.base / 'proc'
        for folder in (self.root, self.backend.SERVICE.parent, self.backend.PROC):
            folder.mkdir(parents=True)
        self.now = 1000.0
        self.backend.time = mock.Mock(monotonic=lambda: self.now, time=time.time)
        self.main = 77
        self.asked = 0
        self.backend.main_pid = self.main_pid
        self.install()
        self.config({'points': [[40, 32], [50, 38], [60, 47], [70, 58], [80, 78], [90, 98]]})
        self.controller('valve')
        mock.patch.object(self.backend, 'hwmons', lambda: sorted(self.hwmon.iterdir())).start()

    def install(self, guarded=True):
        for path in (self.backend.PART, self.backend.WATCHER, self.backend.UNIT):
            path.write_text('something')
        self.guard = 'check files.sha256' if guarded else 'run ours'

    def apply(self, profile):
        self.backend.APPLIED.write_text(json.dumps(profile))
        if profile.get('stock'):
            self.backend.OVERRIDE.unlink(missing_ok=True)
            self.controller('valve')
        else:
            self.backend.OVERRIDE.write_text(self.guard)
            self.config(profile)
            self.controller('ours')

    def config(self, profile):
        """What fan-apply.py writes for our controller, once for each sensor."""
        if 'points' in profile:
            line = 'curve: ' + json.dumps(profile['points'])
        else:
            line = 'ramp: ' + json.dumps([*(profile[k] for k in ('floor', 'ceil', 't0', 't1')), profile['s'] / 100])
        self.backend.CONFIG.write_text('devices:\n' + ('    T_threshold: 45\n    %s\n' % line) * 13)

    def controller(self, who, seconds=500):
        """Who runs the fan, and for how long already. None means nobody."""
        if not who:
            self.backend.SERVICE.write_text('')
            return
        self.backend.SERVICE.write_text('77\n')
        process = self.backend.PROC / '77'
        process.mkdir(exist_ok=True)
        folder = '/etc/frame-fan/fan' if who == 'ours' else '/usr/share/deckard-fan-control'
        (process / 'cmdline').write_text('/usr/bin/python\0-u\0%s/fancontrol.py\0--run\0' % folder)
        ticks = round((8000 + self.now - seconds) * self.backend.TICKS)
        (process / 'stat').write_text('77 (fan (x) y) S 1 77 77 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 %d 0 0\n' % ticks)
        self.clock()

    def clock(self):
        (self.backend.PROC / 'uptime').write_text('%.2f 1.00\n' % (8000 + self.now))

    def main_pid(self):
        self.asked += 1
        return self.main

    def program(self, *words, seconds=500, pid=77):
        """SteamOS starts another program, or the same one in another way."""
        self.controller('valve', seconds)
        (self.backend.PROC / '77' / 'cmdline').write_text('\0'.join(words) + '\0')

    def look(self, temp, pwm, times=1):
        """The page asks every 2 seconds, with the headset this hot and the fan this fast."""
        for _ in range(times):
            self.now += 2
            self.clock()
            (self.cpu / 'temp1_input').write_text('%d\n' % (temp * 1000))
            (self.fan / 'pwm1').write_text('%d\n' % pwm)
            state = self.backend.state()
        return state['control'], state['notices']

    def sensor(self, name, **files):
        folder = self.hwmon / name
        folder.mkdir(parents=True)
        (folder / 'name').write_text(name + '\n')
        for key, value in files.items():
            (folder / key).write_text('%s\n' % value)
        return folder


class BackendTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(mock.patch.stopall)
        self.headset = Headset(temp.name)

    def state(self):
        return self.headset.backend.state()


class Speed(BackendTest):
    def test_two_sensor_pulses_are_one_turn(self):
        self.assertEqual(self.state()['rpm'], 8629)

    def test_valves_own_pulse_count_is_used_when_it_changes(self):
        (self.headset.valve / 'deckard-config.yaml').write_text('fan_gain: 10\nfan_rpm_scale: 1 # one pulse\n')
        self.assertEqual(self.state()['rpm'], 17258)

    def test_an_unusable_pulse_count_falls_back_to_two(self):
        for line in ['fan_rpm_scale: 0', 'fan_rpm_scale: many', 'fan_rpm_scale: -2', '']:
            with self.subTest(line=line):
                (self.headset.valve / 'deckard-config.yaml').write_text(line + '\n')
                self.assertEqual(self.state()['rpm'], 8629)

    def test_an_unreadable_speed_is_unknown_not_zero(self):
        (self.headset.fan / 'fan1_input').unlink()
        self.assertIsNone(self.state()['rpm'])


COOL = {'points': [[40, 32], [50, 38], [60, 47], [70, 58], [80, 78], [90, 98]]}


class Notices(BackendTest):
    def notices(self):
        return self.state()['notices']

    def test_nothing_to_say_when_all_is_well(self):
        self.assertEqual(self.notices(), [])
        self.headset.apply(COOL)
        state = self.state()
        self.assertEqual((state['notices'], state['applied'], state['control']), ([], COOL, 'ours'))

    def test_a_fan_without_a_controller_is_reported_after_a_short_wait(self):
        self.headset.controller(None)
        self.assertEqual(self.notices(), [])
        self.assertTrue(self.state()['settling'])
        self.headset.now += 21
        state = self.state()
        self.assertEqual((state['notices'], state['control'], state['settling']), (['lost'], 'none', False))
        self.headset.controller('valve')
        self.assertEqual(self.notices(), [])

    def test_a_controller_that_keeps_restarting_is_reported(self):
        for _ in range(8):
            self.headset.controller('ours', seconds=2)
            self.notices()
            self.headset.now += 3
        self.assertEqual(self.notices(), ['lost'])

    def test_one_restart_is_not_a_fault(self):
        self.headset.controller('ours', seconds=2)
        self.assertEqual(self.notices(), [])
        self.headset.now += 60
        self.headset.controller('ours', seconds=62)
        self.assertEqual(self.notices(), [])

    def test_valves_controller_after_a_steamos_change_is_not_shown_as_our_profile(self):
        self.headset.apply(COOL)
        self.headset.controller('valve')
        state = self.state()
        self.assertEqual((state['notices'], state['applied']), (['changed'], {'stock': True}))

    def test_switching_to_stock_is_not_reported_as_a_change(self):
        self.headset.apply(COOL)
        self.headset.controller('valve', seconds=2)
        state = self.state()
        self.assertEqual((state['notices'], state['applied']), ([], {'stock': True}))

    def test_the_profile_that_runs_is_shown_whatever_the_record_says(self):
        rising = {'floor': 60, 'ceil': 98, 't0': 30, 't1': 75, 's': -7}
        for profile in (COOL, rising):
            for record in ('{"stock": true}', '{"stock": true, "fallback": true, "error": true}', '', 'damaged', None):
                with self.subTest(profile=profile, record=record):
                    self.headset.apply(profile)
                    if record is None:
                        self.headset.backend.APPLIED.unlink()
                    else:
                        self.headset.backend.APPLIED.write_text(record)
                    state = self.state()
                    self.assertEqual((state['applied'], state['notices']), (profile, []))

    def test_a_running_profile_that_cannot_be_told_is_never_shown_as_stock(self):
        self.headset.apply(COOL)
        for config in ('', '    curve: [[1, 2]]\n', None):
            with self.subTest(config=config):
                if config is None:
                    self.headset.backend.CONFIG.unlink()
                else:
                    self.headset.backend.CONFIG.write_text(config)
                state = self.state()
                self.assertEqual((state['applied'], state['notices']), ({}, ['unclear']))

    def test_a_missing_fan_device_is_reported(self):
        (self.headset.fan / 'pwm1').unlink()
        self.assertEqual(self.notices(), ['no_fan'])
        (self.headset.fan / 'name').write_text('something else')
        self.assertEqual(self.notices(), ['no_fan'])

    def test_a_missing_cooling_part_is_reported_and_takes_no_requests(self):
        for path in ('PART', 'WATCHER'):
            with self.subTest(missing=path):
                self.headset.install()
                getattr(self.headset.backend, path).unlink()
                self.assertEqual(self.notices(), ['removed'])
                reply = asyncio.run(self.headset.backend.call('set', COOL))
                self.assertIn('error', reply)
                self.assertFalse(self.headset.backend.REQUEST.exists())

    def test_an_empty_cooling_part_counts_as_missing(self):
        self.headset.backend.PART.write_text('')
        self.assertEqual(self.notices(), ['removed'])

    def test_after_an_update_an_old_install_reports_both_faults_worst_first(self):
        self.headset.install(guarded=False)
        self.headset.apply(COOL)
        self.headset.backend.PART.unlink()
        self.headset.backend.APPLIED.unlink()
        self.headset.controller(None)
        self.notices()
        self.headset.now += 21
        self.assertEqual(self.notices(), ['lost', 'removed'])

    def test_an_old_install_warns_before_a_steamos_update_while_a_profile_is_on(self):
        self.headset.install(guarded=False)
        self.assertEqual(self.notices(), [])
        self.headset.apply(COOL)
        self.assertEqual(self.notices(), ['old'])

    def test_an_old_install_that_steamos_keeps_does_not_warn(self):
        self.headset.install(guarded=False)
        self.headset.apply(COOL)
        self.headset.backend.KEEP.write_text('/etc/frame-fan/**\n/etc/systemd/system/frame-fan.path\n')
        self.assertEqual(self.notices(), [])
        self.headset.backend.KEEP.write_text('/etc/something-else\n')
        self.assertEqual(self.notices(), ['old'])

    def choose(self, profile, seconds_ago):
        request = self.headset.backend.REQUEST
        request.parent.mkdir(exist_ok=True)
        request.write_text(json.dumps(profile))
        os.utime(request, (time.time() - seconds_ago,) * 2)

    def test_a_chosen_profile_that_does_not_run_is_said_even_without_a_record(self):
        self.choose(COOL, 500)
        for record in (None, '', '{"stock": true}'):
            with self.subTest(record=record):
                self.headset.backend.APPLIED.unlink(missing_ok=True)
                if record is not None:
                    self.headset.backend.APPLIED.write_text(record)
                self.assertEqual(self.notices(), ['changed'])
                self.assertEqual(self.state()['applied'].get('stock'), True)

    def test_a_choice_of_just_now_or_a_known_failure_is_not_said_twice(self):
        self.choose(COOL, 2)
        self.assertEqual(self.notices(), [])
        self.choose(COOL, 500)
        self.headset.apply({'stock': True, 'fallback': True, 'reason': 'valve'})
        self.assertEqual(self.notices(), ['fallback'])
        self.headset.apply(COOL)
        self.assertEqual(self.notices(), [])
        self.choose({'stock': True}, 500)
        self.headset.controller('valve')
        self.assertEqual(self.notices(), [])

    RENAMED = ('/usr/bin/python', '-u', '/usr/share/deckard-fan-control/fan-daemon.py', '--run')
    RESTARTED = ('/usr/bin/python', '-u', '/usr/share/deckard-fan-control/fancontrol.py', '--start')

    def test_a_renamed_program_is_not_called_nothing_and_not_yet_control(self):
        for words in (self.RENAMED, self.RESTARTED, ('/usr/bin/fan-daemon',)):
            with self.subTest(words=words):
                self.headset.program(*words)
                self.assertEqual(self.headset.look(60, 40, times=60), ('unsure', ['unproven']))
                self.assertEqual(self.state()['applied'], {'stock': True})
                self.assertFalse(self.state()['settling'])

    def test_a_renamed_program_counts_once_the_fan_follows_the_heat(self):
        self.headset.program(*self.RENAMED)
        self.headset.look(60, 40, times=5)
        self.assertEqual(self.headset.look(75, 48, times=2), ('unsure', ['unproven']), 'too early')
        self.assertEqual(self.headset.look(75, 48, times=3), ('valve', []))
        self.assertEqual(self.headset.look(60, 40, times=50), ('valve', []))
        self.headset.program(*self.RENAMED, seconds=20)  # started again, so it has to show it again
        self.assertEqual(self.headset.look(60, 40), ('unsure', ['unproven']))

    def test_a_fan_that_does_not_follow_is_not_controlled(self):
        looks = {
            'never changes': [(50, 40), (60, 40), (75, 40), (85, 40), (60, 40)],
            'full speed from the guard, then one write': [(80, 98), (70, 98), (60, 40), (50, 40)],
            'changes the wrong way': [(75, 40), (60, 48), (75, 40), (60, 48)],
            'changes without any heat': [(60, 40), (60, 48), (60, 40), (60, 48)],
        }
        for name, steps in looks.items():
            with self.subTest(fan=name):
                self.headset.program(*self.RENAMED, seconds=300 + len(name))
                for temp, pwm in steps:
                    self.assertEqual(self.headset.look(temp, pwm, times=6), ('unsure', ['unproven']))

    def test_a_program_that_leaves_the_fan_slow_in_the_heat_is_no_control(self):
        """From 95 degrees Valve's controller always asks for its top speed, 55. Below that it may stay slow."""
        self.headset.program(*self.RENAMED)
        self.assertEqual(self.headset.look(94, 35, times=60), ('unsure', ['unproven']))
        self.assertEqual(self.headset.look(96, 55, times=60), ('unsure', ['hot', 'unproven']))
        self.headset.program(*self.RENAMED, seconds=60)
        self.assertEqual(self.headset.look(96, 49, times=5), ('unsure', ['hot', 'unproven']))
        self.assertEqual(self.headset.look(96, 49, times=1), ('none', ['lost', 'hot']))
        self.assertEqual(self.headset.look(60, 49, times=1), ('unsure', ['unproven']))
        self.headset.look(96, 49, times=2)
        self.headset.now += 3600  # nobody looked for an hour, so nobody knows what happened meanwhile
        self.assertEqual(self.headset.look(96, 49), ('unsure', ['hot', 'unproven']))

    def test_after_the_alarm_a_program_has_to_show_again_that_the_fan_follows(self):
        self.headset.program(*self.RENAMED)
        self.headset.look(60, 40, times=5)
        self.assertEqual(self.headset.look(75, 48, times=5), ('valve', []))
        self.assertEqual(self.headset.look(96, 40, times=8), ('none', ['lost', 'hot']))
        self.assertEqual(self.headset.look(60, 40), ('unsure', ['unproven']))

    def test_a_program_that_is_ended_again_and_again_at_full_speed_is_no_control(self):
        """The guard ends a program that does nothing after 10 to 12 seconds, so each one looks steady for a moment."""
        said = []
        for _ in range(4):
            self.headset.program(*self.RENAMED, seconds=0)
            said.append([self.headset.look(60, 98) for _ in range(6)])
        self.assertNotIn('lost', str(said[:2]), 'two starts are not enough')
        self.assertEqual(said[2][-1], ('none', ['lost']))
        self.assertNotIn('valve', str(said))

    def test_trying_one_profile_after_another_is_no_alarm(self):
        """Every choice starts the service again, and the guard's full speed is still there for 1 to 2 seconds."""
        for name in ('a new name', 'the known name'):
            for every in (4, 8, 12):
                with self.subTest(program=name, every=every):
                    for _ in range(12):
                        self.choose(COOL, 0)
                        if name == 'a new name':
                            self.headset.program(*self.RENAMED, seconds=0)
                        else:
                            self.headset.controller('valve', seconds=0)
                        said = [self.headset.look(60, 98)]
                        said += [self.headset.look(60, 40) for _ in range(every // 2 - 1)]
                        self.assertNotIn('lost', str(said))

    def test_a_new_choice_does_not_silence_an_alarm(self):
        self.headset.controller(None)
        self.assertEqual(self.headset.look(60, 98, times=12), ('none', ['lost']))
        self.choose(COOL, 0)
        self.assertEqual(self.headset.look(60, 98, times=12), ('none', ['lost']))

    def test_a_choice_dated_in_the_future_does_not_hide_a_loss(self):
        """The headset's clock was ahead when the profile was chosen, and was set back later."""
        self.choose(COOL, -86400)
        self.headset.controller(None)
        self.assertEqual(self.headset.look(60, 98, times=60), ('none', ['lost']))

    def test_a_loss_right_after_a_choice_is_still_reported(self):
        self.choose(COOL, 0)
        self.headset.controller(None)
        self.assertEqual(self.headset.look(60, 98, times=12), ('none', []))
        self.choose(COOL, 21)
        self.assertEqual(self.headset.look(60, 98, times=11), ('none', ['lost']))

    def test_other_programs_in_the_service_are_not_control(self):
        self.headset.program('/bin/sh', '-c', 'the watch of the guard')
        self.headset.main = 0
        self.assertEqual(self.headset.look(60, 40, times=15), ('none', ['lost']))
        self.headset.main = 78  # not in the service any more
        self.assertEqual(self.headset.look(60, 40), ('none', ['lost']))

    def test_the_file_check_of_a_profile_is_not_a_new_program(self):
        self.headset.apply(COOL)
        self.headset.program('/bin/sh', '-c', 'sha256sum and more')
        self.assertEqual(self.headset.look(60, 40, times=15), ('none', ['lost']))

    def test_a_new_program_that_keeps_restarting_is_reported(self):
        for _ in range(8):
            self.headset.program(*self.RENAMED, seconds=0)
            said = self.headset.look(60, 40, times=3)
        self.assertEqual(said[1], ['lost'])

    def test_systemd_is_asked_once_for_each_start_and_never_for_a_known_program(self):
        self.headset.look(60, 40, times=9)
        self.assertEqual(self.headset.asked, 0)
        self.headset.program(*self.RENAMED)
        self.headset.look(60, 40, times=9)
        self.assertEqual(self.headset.asked, 1)

    def test_the_main_program_is_read_from_systemd(self):
        backend = load()
        for printed, expected in {'77\n': 77, '0\n': 0, '': 0, 'x': 0}.items():
            with mock.patch.object(backend.subprocess, 'run', return_value=mock.Mock(stdout=printed)) as run:
                self.assertEqual(backend.main_pid(), expected)
                self.assertIn('show', run.call_args[0][0])
        with mock.patch.object(backend.subprocess, 'run', side_effect=OSError):
            self.assertEqual(backend.main_pid(), 0)

    def test_another_profile_than_the_last_choice_is_said(self):
        self.headset.apply(COOL)
        for choice in ({'stock': True}, {'points': [[40, 36], *COOL['points'][1:]]}):
            self.choose(choice, 500)
            self.assertEqual(self.notices(), ['differs'])
            self.choose(choice, 2)
            self.assertEqual(self.notices(), [])
        self.choose(COOL, 500)
        self.headset.backend.APPLIED.write_text(json.dumps({**COOL, 'max': True}))
        self.assertEqual(self.notices(), [])

    def test_heat_and_fan_faults(self):
        (self.headset.cpu / 'temp1_input').write_text('95000')
        self.assertEqual(self.notices(), ['hot'])
        (self.headset.fan / 'fan1_input').write_text('300')
        self.assertEqual(self.notices(), ['stopped', 'hot'])
        (self.headset.fan / 'pwm1').write_text('30')
        self.assertEqual(self.notices(), ['hot'])

    def test_a_sensor_that_cannot_be_read_is_reported(self):
        mock.patch.object(self.headset.backend, 'hottest', lambda: None).start()
        self.assertEqual(self.notices(), ['no_sensor'])

    def test_a_failed_profile_is_reported(self):
        self.headset.apply({'stock': True, 'fallback': True, 'max': False})
        self.assertEqual(self.notices(), ['fallback', 'max'])

    def test_the_reason_for_a_fallback_reaches_the_page(self):
        failed = {'stock': True, 'fallback': True}
        for reason in self.headset.backend.REASONS:
            self.headset.apply({**failed, 'reason': reason})
            self.assertEqual(self.state()['applied'], {**failed, 'reason': reason})
            self.assertEqual(self.notices(), ['fallback'])
        for unknown in ('something else', 5, ['start'], None):
            self.headset.apply({**failed, 'reason': unknown})
            self.assertEqual(self.state()['applied'], failed)

    def test_a_service_that_did_not_restart_is_reported_until_it_runs(self):
        self.headset.apply({'stock': True, 'error': True})
        self.headset.controller(None)
        self.assertEqual(self.notices(), ['error'])
        self.headset.controller('valve')
        self.assertEqual(self.notices(), ['fallback'])

    def test_it_never_claims_to_know_what_it_cannot_read(self):
        self.headset.backend.UNIT.unlink()
        self.headset.controller(None)
        self.notices()
        self.headset.now += 60
        state = self.state()
        self.assertEqual((state['notices'], state['control']), (['unsupported'], 'unknown'))


class Requests(BackendTest):
    def call(self, method, arg):
        return asyncio.run(self.headset.backend.call(method, arg))

    def test_out_of_range_requests_are_refused_and_nothing_is_written(self):
        low = [[40, 30], [50, 38], [60, 47], [70, 58], [80, 70], [90, 98]]
        for bad in [None, {}, {'points': low}, {'floor': 10, 'ceil': 98, 't0': 30, 't1': 75},
                    {'floor': 60, 'ceil': 99, 't0': 30, 't1': 75}, {'floor': 60, 'ceil': 98, 't0': 30, 't1': 95}]:
            with self.subTest(request=bad):
                self.assertEqual(self.call('set', bad), {'error': 'out of range'})
        self.assertFalse(self.headset.backend.REQUEST.exists())

    def test_a_good_request_is_written_for_the_cooling_part(self):
        self.assertNotIn('error', self.call('set', COOL))
        self.assertEqual(json.loads(self.headset.backend.REQUEST.read_text()), COOL)

    def test_saved_profiles_from_the_separate_version_are_kept(self):
        backend = self.headset.backend
        backend.CONF.mkdir()
        old = [{'name': 'Custom 1', 'floor': 40, 'ceil': 98, 't0': 30, 't1': 75, 's': 0}, {'name': 'Custom 2', **COOL}]
        backend.SAVED.write_text(json.dumps(old))
        names = [p['name'] for p in self.state()['profiles'] if p.get('custom')]
        self.assertEqual(names, ['Custom 1', 'Custom 2'])
        self.call('save', {'name': 'Custom 3', **COOL})
        self.assertEqual(json.loads(backend.SAVED.read_text())[:2], old)

    def test_saved_profiles_that_cannot_be_read_are_put_aside_not_overwritten(self):
        backend = self.headset.backend
        aside = backend.SAVED.with_name('fan-profiles.json.damaged')
        backend.CONF.mkdir()
        for damaged in (b'[{"name": "Custom 1", "floor": 40', b'{"name": "Custom 1"}', b'\xff\xfe'):
            for method, arg in (('save', {'name': 'Custom 3', **COOL}), ('delete', 'Custom 3')):
                with self.subTest(damaged=damaged, method=method):
                    backend.SAVED.write_bytes(damaged)
                    self.state()
                    self.assertEqual(backend.SAVED.read_bytes(), damaged)  # Looking changes nothing.
                    self.assertNotIn('error', self.call(method, arg))
                    self.assertEqual(aside.read_bytes(), damaged)
                    self.assertEqual(len(json.loads(backend.SAVED.read_text())), method == 'save')

    def test_profiles_that_can_be_read_are_never_put_aside(self):
        self.call('save', {'name': 'Custom 3', **COOL})
        self.call('delete', 'Custom 3')
        self.assertEqual([p.name for p in self.headset.backend.CONF.iterdir()], ['fan-profiles.json'])


class SameRules(unittest.TestCase):
    """The backend and the part that runs as root check a curve with their own copies of the rules."""

    def test_both_accept_and_refuse_the_same_curves(self):
        tree = ast.parse((ROOT / 'fan-apply.py').read_text())
        keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('interp', 'valid_points')]
        root = {}
        exec(compile(ast.Module(body=keep, type_ignores=[]), 'fan-apply', 'exec'), root)
        backend = load()
        seen = set()
        for i, value in itertools.product(range(6), (24, 25, 29, 30, 31, 59, 77, 78, 79, 90, 91, 98, 99)):
            for part in (0, 1):
                points = [list(p) for p in COOL['points']]
                points[i][part] = value
                answer = backend.valid_points(points)
                self.assertEqual(answer, root['valid_points'](points), points)
                seen.add(answer)
        self.assertEqual(seen, {True, False})

    def test_every_reason_is_known_everywhere_and_has_words(self):
        source = (ROOT / 'fan-apply.py').read_text()
        written = re.search(r'^REASONS = (\(.*?\))', source, re.M | re.S)
        words = re.findall(r'^\t"why\.(\w+)":', (ROOT / 'main.js').read_text(), re.M)
        german = [key[4:] for key in json.loads((ROOT / 'locales/de.json').read_text()) if re.fullmatch(r'why\.\w+', key)]
        self.assertIsNotNone(written)
        self.assertEqual(load().REASONS, ast.literal_eval(written[1]))
        everywhere = {*load().REASONS, 'do'}  # why.do: what happens next, when a reason has no such sentence of its own.
        self.assertEqual(set(words), everywhere)
        self.assertEqual(set(german), everywhere)

    def test_every_preset_is_allowed(self):
        backend = load()
        for preset in backend.BUILTIN:
            with self.subTest(preset=preset['name']):
                self.assertIsNotNone(backend.clean(preset))


if __name__ == '__main__':
    unittest.main()
