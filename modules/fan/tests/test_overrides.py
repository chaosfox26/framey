"""The two overrides and the recovery service, as text and as commands run in a temporary folder.

Quick, so it always runs. What systemd makes of them is tested by test_every_failure.py.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_steamos_update import from_apply

FAN = 'slg4ax46073v'


def settings(text):
    """The last value of each setting, as systemd reads it."""
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


class Overrides(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.names = from_apply('UNIT', 'GUARD_UNIT', 'FULL', 'GUARD', 'DROPIN')
        self.guard = settings(self.names['GUARD_UNIT'])
        self.profile = settings(self.names['UNIT'])

    def hwmon(self, *names):
        for number, name in enumerate(names):
            folder = self.base / 'hwmon' / ('hwmon%d' % number)
            folder.mkdir(parents=True)
            (folder / 'name').write_text(name + '\n')
            (folder / 'pwm1').write_text('30')

    def run_stop(self, text):
        self.assertTrue(text.startswith('+'), 'would fail if the service had no right to write to the fan')
        words = shlex.split(text[1:].replace('/sys/class/hwmon', str(self.base / 'hwmon')).replace('$$', '$'))
        return subprocess.run(words, capture_output=True, text=True, check=False, env={'PATH': os.defpath})

    def test_every_stop_writes_full_speed_to_the_fan_and_nothing_else(self):
        self.hwmon('cpu0_thermal', FAN, 'other')
        for unit in (self.guard, self.profile):
            (self.base / 'hwmon/hwmon1/pwm1').write_text('30')
            done = self.run_stop(unit['ExecStopPost'])
            self.assertEqual(done.returncode, 0, done.stderr)
            speeds = [(self.base / 'hwmon' / name / 'pwm1').read_text().strip() for name in ('hwmon0', 'hwmon1', 'hwmon2')]
            self.assertEqual(speeds, ['30', '98', '30'])

    def test_a_profile_that_hangs_is_ended_by_systemd(self):
        unit = settings(self.names['UNIT'])
        self.assertEqual((unit['WatchdogSec'], unit['WatchdogSignal'], unit['NotifyAccess']), ('10s', 'SIGKILL', 'main'))
        self.assertEqual(self.guard['TimeoutStopSec'], '5s')  # both are read, so this holds for the profile too

    def watched(self, program):
        """Run a made-up controller with the guard's watch beside it, 20 times as fast. Was it ended?"""
        text = settings(self.names['GUARD_UNIT']).get('ExecStartPost', '')
        self.assertTrue(text.startswith('-+/bin/sh -c '), 'nothing watches the controller of Valve')
        words = shlex.split(text[2:].replace('$$', '$').replace('sleep 2', 'sleep 0.1'))
        made = subprocess.Popen([sys.executable, '-c', program], stdout=subprocess.DEVNULL)
        try:
            subprocess.run(words, env={**os.environ, 'MAINPID': str(made.pid)}, stdout=subprocess.DEVNULL, check=True)
            made.wait(1.5)
        except subprocess.TimeoutExpired:
            return False
        finally:
            made.kill()
            made.wait()
        return made.returncode == -9

    def test_the_watch_ends_a_controller_that_stopped_reading_or_writing(self):
        loop = 'import time\nfan = open("/dev/null", "w")\nwhile True:\n %s\n time.sleep(0.03)\n'
        read, write = 'open("/proc/uptime").read()', 'fan.write("50"); fan.flush()'
        self.assertFalse(self.watched(loop % (read + '; ' + write)))
        for name, program in {
            'stands still': 'import time\ntime.sleep(60)',
            'only reads': loop % read,
            'only writes': loop % write,
            'only runs': loop % 'pass',
        }.items():
            with self.subTest(controller=name):
                self.assertTrue(self.watched(program))

    def test_a_missing_fan_is_said_in_the_log(self):
        self.hwmon('cpu0_thermal')
        self.assertIn('could not', self.run_stop(self.guard['ExecStopPost']).stdout)

    def test_both_always_start_the_controller_again(self):
        self.assertEqual((self.guard['Restart'], self.profile['Restart']), ('always', 'always'))
        self.assertEqual(self.guard['StartLimitIntervalSec'], '0')
        self.assertGreaterEqual(int(self.guard['RestartMaxDelaySec'].rstrip('s')), 30)
        self.assertEqual((self.profile['StartLimitIntervalSec'], self.profile['StartLimitBurst']), ('20', '10'))

    @unittest.skipUnless(shutil.which('systemd-analyze'), 'systemd is not on this machine')
    def test_systemd_accepts_the_guard_on_any_kind_of_service(self):
        folder = self.base / 'units'
        (folder / 'deckard-fan-control.service.d').mkdir(parents=True)
        (folder / 'deckard-fan-control.service.d/frame-fan-guard.conf').write_text(self.names['GUARD_UNIT'])
        unit = folder / 'deckard-fan-control.service'
        for kind in ('simple', 'exec', 'notify', 'oneshot', 'forking'):
            with self.subTest(kind=kind):
                unit.write_text('[Service]\nType=%s\nExecStart=/bin/true --run\nExecStopPost=/bin/true --stop\n' % kind)
                done = subprocess.run(['systemd-analyze', 'verify', str(unit)], capture_output=True, text=True, check=False,
                                      env={'PATH': os.defpath, 'SYSTEMD_UNIT_PATH': str(folder) + ':'})
                self.assertNotIn('deckard-fan-control', done.stderr)

    def test_the_guard_needs_nothing_of_ours_and_leaves_valves_command_alone(self):
        self.assertNotIn('/etc/frame-fan', self.names['GUARD_UNIT'])
        self.assertNotIn('ExecStart=', self.names['GUARD_UNIT'])

    def test_the_profile_is_read_after_the_guard(self):
        guard, profile = self.names['GUARD'], self.names['DROPIN']
        self.assertEqual(os.path.dirname(guard), os.path.dirname(profile))
        self.assertLess(guard, profile)

    def test_valves_start_command_is_not_repeated_in_ours(self):
        self.assertNotIn('/usr/share/deckard-fan-control/fancontrol.py', self.names['UNIT'])


class LastResort(unittest.TestCase):
    """fan-apply.py after Valve's controller did not stay up."""

    def play(self, loaded='', error=None):
        names, did = from_apply('last_resort'), []

        def sc(*args, **kw):
            did.append(args[0])
            if error:
                raise error
            return types.SimpleNamespace(stdout='DropInPaths=' + loaded)
        names.update(sc=sc, max_fan=lambda: did.append('full speed') or True)
        names['last_resort']()
        return did

    def test_with_the_guard_the_tries_go_on(self):
        self.assertEqual(self.play(from_apply()['GUARD']), ['show', 'full speed'])

    def test_without_the_guard_it_stops_the_tries_before_it_sets_full_speed(self):
        self.assertEqual(self.play('/some/other.conf'), ['show', 'stop', 'full speed'])

    def test_full_speed_is_set_even_when_systemd_does_not_answer(self):
        for error in (OSError(), subprocess.TimeoutExpired('systemctl', 30)):
            self.assertEqual(self.play(error=error)[-1], 'full speed')


class InstallFolder(unittest.TestCase):
    """The scripts run as root, so root must own them and every folder above them."""

    def trusted(self, folder, uid=os.getuid()):
        source = (ROOT / 'install-root.sh').read_text()
        check = re.search(r'^trusted\(\) \{.*?^\}', source, re.M | re.S)
        self.assertIsNotNone(check, 'install-root.sh does not check its folder')
        # Folders above the temporary one belong to root, so both count as the owner here.
        script = check[0].replace('-uid 0', r'\( -uid 0 -o -uid %d \)' % uid) + '\ntrusted "$1"'
        return subprocess.run(['bash', '-c', script, 'x', str(folder)], check=False).returncode == 0

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        self.folder = self.top / 'package'
        (self.folder / 'release-signing').mkdir(parents=True)
        for name in ('install-root.sh', 'root-lib.sh', 'release-signing/allowed_signers'):
            (self.folder / name).write_text('x')
            (self.folder / name).chmod(0o644)
        for path in (self.top, self.folder, self.folder / 'release-signing'):
            path.chmod(0o755)

    def test_a_folder_only_its_owner_can_change_is_accepted(self):
        self.assertTrue(self.trusted(self.folder))

    def test_a_folder_of_another_user_is_refused(self):
        self.assertFalse(self.trusted(self.folder, uid=os.getuid() + 1))

    def test_anything_others_can_write_is_refused(self):
        for path in ('.', 'root-lib.sh', 'release-signing', 'release-signing/allowed_signers', '..'):
            with self.subTest(writable=path):
                target = (self.folder / path).resolve()
                mode = target.stat().st_mode & 0o777
                target.chmod(mode | 0o020)
                self.assertFalse(self.trusted(self.folder))
                target.chmod(mode)

    def test_a_link_is_refused(self):
        (self.folder / 'link.sh').symlink_to('/etc/hostname')
        self.assertFalse(self.trusted(self.folder))

    def test_the_check_comes_before_anything_is_read_or_changed(self):
        source = (ROOT / 'install-root.sh').read_text()
        self.assertLess(source.index('trusted "$S"'), source.index('release-signing/allowed_signers"'))


class AppInstall(unittest.TestCase):
    """The Framey App runs install-root.sh before the page exists, then trusts /etc/frame-fan/.version.

    Only the part after the checks is run, in a temporary folder, with stand-ins for what it calls.
    """

    def play(self, installs):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        ours, package = base / 'frame-fan', base / 'package'
        ours.mkdir()
        package.mkdir()
        (ours / '.version').write_text('9.9.9\n')
        (package / 'plugin.json').write_text('{"version": "9.9.9"}')
        # The worst case: the uninstall cannot finish either, and leaves everything where it is.
        (package / 'uninstall-root.sh').write_text('echo "undone" >> %s/seen; exit 1\n' % base)
        marker = re.search(r'^ff_marker\(\) \{.*?^\}', (ROOT / 'root-lib.sh').read_text(), re.M | re.S)[0]
        (package / 'root-lib.sh').write_text(
            marker.replace('/etc/frame-fan', str(ours))
            + '\nchown() { :; }\nff_install() { echo "during: $(cat %s/.version 2>/dev/null)" >> %s/seen; %s; }\n'
            % (ours, base, installs)
        )
        source = (ROOT / 'install-root.sh').read_text()
        steps = source[source.index('V=$(') : source.index('echo "fan sensor')]
        steps = steps.replace('/etc/frame-fan', str(ours))
        self.assertNotIn('systemctl', steps)
        self.assertNotIn('/etc/', steps)
        subprocess.run(
            ['bash', '-c', 'set -e\nS=$1 L=signer\n' + steps, 'x', str(package)], capture_output=True, check=False
        )
        version = ours / '.version'
        return (base / 'seen').read_text().split('\n')[:-1], version.read_text() if version.exists() else None

    def test_the_version_is_written_when_all_is_in_place(self):
        self.assertEqual(self.play('true'), (['during: '], '9.9.9\n'))

    def test_a_failed_install_never_leaves_a_version_that_looks_like_success(self):
        self.assertEqual(self.play('false'), (['during: ', 'undone'], None))

    def test_the_folder_the_app_unpacks_is_accepted(self):
        with tempfile.TemporaryDirectory() as temp:
            made, folder = Path(temp) / 'made', Path(temp) / 'ff'
            shutil.copytree(ROOT, made / 'frame-fan', ignore=shutil.ignore_patterns('__pycache__', 'tests', 'dist'))
            for path in [made / 'frame-fan', *(made / 'frame-fan').rglob('*')]:
                path.chmod(0o775 if path.is_dir() else 0o664)  # as git archive makes them
            folder.mkdir(mode=0o700)
            tar = 'umask 022; tar -czf "$2/file" -C "$1" frame-fan && tar --no-same-owner --no-same-permissions -xzf "$2/file" -C "$2"'
            subprocess.run(['bash', '-c', tar, 'x', str(made), str(folder)], check=True)
            self.assertTrue(InstallFolder.trusted(self, folder / 'frame-fan'))


if __name__ == '__main__':
    unittest.main()
