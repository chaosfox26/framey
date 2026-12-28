"""A pretend SteamOS update in a temporary folder.

SteamOS copies only listed files from /etc to the new system. The rsync options and the list below
follow /usr/lib/steamos/holo-sync-var and /usr/lib/rauc/atomic-update-keep.conf on SteamOS 0.5.12.
The start command is the real one from fan-apply.py, run on small stand-in controllers.
"""

import ast
import hashlib
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEAMOS_KEEPS = [
    '/etc/atomic-update.conf.d/*.conf',
    '/etc/systemd/system/*.requires/**',
    '/etc/systemd/system/*.wants/**',
    '/etc/systemd/system/*.service',
    '/etc/systemd/system/*.service.d/**',
]


def from_apply(*wanted):
    """Constants and functions of fan-apply.py, without running it."""
    tree = ast.parse((ROOT / 'fan-apply.py').read_text())
    keep = []
    for node in tree.body:
        name = getattr(node, 'name', '') or (isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', ''))
        if isinstance(node, ast.Import) or name in wanted or (isinstance(node, ast.Assign) and str(name).isupper()):
            keep.append(node)
    names = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), 'fan-apply', 'exec'), names)
    return names


class Headset:
    def __init__(self, base):
        self.base = Path(base)
        self.etc = self.base / 'etc'
        self.valve = self.base / 'usr/share/deckard-fan-control'
        self.valve.mkdir(parents=True)
        self.controller(self.valve / 'fancontrol.py', 'valve')
        (self.valve / 'PID.py').write_text('gain = 1\n')
        (self.valve / 'deckard-config.yaml').write_text('fan_max_speed: 55\n')
        self.unit = self.base / 'usr/lib/systemd/system/deckard-fan-control.service'
        self.unit.parent.mkdir(parents=True)
        self.unit.write_text('[Service]\nExecStart=/usr/share/deckard-fan-control/fancontrol.py --run\n')
        self.fan = self.base / 'sys/class/hwmon/hwmon3'
        self.fan.mkdir(parents=True)
        (self.fan / 'name').write_text('slg4ax46073v\n')
        (self.fan / 'pwm1').write_text('44\n')
        self.ours = self.etc / 'frame-fan/fan'
        self.ours.mkdir(parents=True)

    def controller(self, path, name):
        path.write_text('#!/bin/sh\necho "%s $1"\n' % name)
        path.chmod(0o755)

    def mapped(self, text):
        text = re.sub(r"(?<![\w/])/(etc|usr/share|usr/lib/systemd|sys)/", lambda m: '%s/%s/' % (self.base, m[1]), text)
        left = re.search(r'(?<![\w/])/(etc|sys|run|home)/', text.replace(str(self.base), 'TEMP'))
        assert not left, 'this would leave the temporary folder'
        return text

    def install(self):
        """What the install and an apply leave behind."""
        self.controller(self.ours / 'fancontrol.py', 'ours')
        (self.etc / 'frame-fan/fan-apply.py').write_text('')
        (self.etc / 'frame-fan/.version').write_text('1.0.2\n')
        units = self.etc / 'systemd/system'
        dropin = units / 'deckard-fan-control.service.d'
        dropin.mkdir(parents=True)
        (units / 'frame-fan.path').write_text('')
        (units / 'frame-fan-stock.service').write_text('')
        for name in ('PID.py', 'deckard-config.yaml'):
            shutil.copy(self.valve / name, self.ours)
        names = from_apply('valve_parts', 'file_sums')
        names.update(VALVE=str(self.valve), VALVE_UNIT=str(self.unit), CONTROL=str(self.ours / 'fancontrol.py'))
        self.sums = names['file_sums']()
        self.record.write_text(self.sums)
        self.dropin.write_text(names['UNIT'].replace('LIST_SUM', hashlib.sha256(self.sums.encode()).hexdigest()))
        (dropin / 'frame-fan-guard.conf').write_text(names['GUARD_UNIT'])
        library = (ROOT / 'root-lib.sh').read_text()
        keep = re.search(r"cat > /etc/atomic-update\.conf\.d/frame-fan\.conf <<'EOT'\n(.*?)EOT\n", library, re.S)
        if keep:
            (self.etc / 'atomic-update.conf.d').mkdir()
            (self.etc / 'atomic-update.conf.d/frame-fan.conf').write_text(keep[1])

    def steamos_update(self):
        rules = list(STEAMOS_KEEPS)
        for extra in sorted((self.etc / 'atomic-update.conf.d').glob('*.conf')):
            rules += extra.read_text().splitlines()
        listed = self.base / 'keep'
        listed.write_text('\n'.join(re.sub('^/etc', '', rule) for rule in rules) + '\n')
        new = self.base / 'new-etc'
        subprocess.run(
            ['rsync', '-rlpgoD', '--delete', '--checksum', '--prune-empty-dirs', '--include=*/',
             '--include-from=%s' % listed, '--exclude=*', '%s/' % self.etc, '%s/' % new],
            check=True, capture_output=True,
        )
        shutil.rmtree(self.etc)
        new.rename(self.etc)

    @property
    def record(self):
        return self.ours / 'files.sha256'

    @property
    def dropin(self):
        return self.etc / 'systemd/system/deckard-fan-control.service.d/frame-fan.conf'

    def start(self, check='/usr/bin/sha256sum'):
        """Start the profile's override the way systemd would. Who runs the fan then: "ours" or "valve"?"""
        text = self.dropin.read_text()
        command = [line.split('=', 1)[1] for line in text.splitlines() if line.startswith('ExecStart=')][-1]
        command = self.mapped(command).replace('/usr/bin/systemctl', '/usr/bin/true').replace('/usr/bin/sha256sum', str(check)).replace('$$', '$')
        done = subprocess.run(shlex.split(command), capture_output=True, text=True, check=False)
        if done.returncode == 0 and self.dropin.exists():
            return done.stdout.strip().splitlines()[-1]
        # The override is gone and this start failed, so systemd's next try is Valve's own service.
        return 'valve' if done.returncode and not self.dropin.exists() else 'nobody'


@unittest.skipUnless(shutil.which('rsync'), 'rsync is not on this machine')
class SteamOSUpdate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.headset = Headset(temp.name)
        self.headset.install()

    def test_the_chosen_profile_runs_after_an_install(self):
        self.assertEqual(self.headset.start(), 'ours --run')

    def test_valves_controller_runs_when_an_update_removed_ours(self):
        for extra in (self.headset.etc / 'atomic-update.conf.d').glob('*.conf'):
            extra.unlink()
        self.headset.steamos_update()
        self.assertFalse((self.headset.etc / 'frame-fan').exists())
        self.assertTrue(self.headset.dropin.with_name('frame-fan-guard.conf').exists())
        self.assertEqual(self.headset.start(), 'valve')

    def test_an_update_keeps_our_files_and_the_chosen_profile(self):
        self.headset.steamos_update()
        for name in ['frame-fan/.version', 'frame-fan/fan-apply.py', 'systemd/system/frame-fan.path']:
            self.assertTrue((self.headset.etc / name).exists(), name)
        self.assertEqual(self.headset.start(), 'ours --run')

    def broken(self, path, text):
        """What starts when this file has this text (None: is gone). Afterwards all is as before."""
        before, dropin = path.read_bytes(), self.headset.dropin.read_text()
        mode = path.stat().st_mode
        if text is None:
            path.unlink()
        else:
            path.write_text(text)
        who = self.headset.start()
        path.write_bytes(before)
        path.chmod(mode)
        self.headset.dropin.write_text(dropin)
        return who

    def test_valves_controller_runs_when_any_file_is_not_as_it_was(self):
        for folder in (self.headset.valve, self.headset.ours, self.headset.unit.parent):
            for path in sorted(folder.glob('[!.a]*')):
                if path == self.headset.record:
                    continue
                for text in (path.read_text() + '# newer\n', '', None):
                    with self.subTest(file='/'.join(path.parts[-2:]), text=text and text[-9:]):
                        self.assertEqual(self.broken(path, text), 'valve')
        self.assertEqual(self.headset.start(), 'ours --run')

    def test_the_fan_is_at_full_speed_before_the_files_are_checked(self):
        seen = self.headset.base / 'seen'
        check = self.headset.base / 'sha256sum'
        check.write_text('#!/bin/sh\ncat %s/pwm1 >> %s\nexec /usr/bin/sha256sum "$@"\n' % (self.headset.fan, seen))
        check.chmod(0o755)
        self.assertEqual(self.headset.start(check), 'ours --run')
        self.assertEqual(seen.read_text().split(), ['98', '98'])

    def test_a_missing_fan_does_not_keep_the_controller_from_starting(self):
        shutil.rmtree(self.headset.fan)
        self.assertEqual(self.headset.start(), 'ours --run')

    def test_valves_controller_runs_when_our_record_is_missing_damaged_or_cut_off(self):
        lines = self.headset.sums.splitlines(True)
        self.assertEqual(len(lines), 7)
        for text in [None, '', 'nonsense\n', *(''.join(lines[:n]) for n in range(1, 7)), ''.join(lines) + 'nonsense\n']:
            with self.subTest(record=text and len(text)):
                self.assertEqual(self.broken(self.headset.record, text), 'valve')

    def test_the_backup_and_the_uninstall_cover_the_keep_list(self):
        helper = (ROOT / 'update-helper.sh').read_text()
        paths = re.search(r'^paths\(\) \{.*?^\}', helper, re.M | re.S)[0]
        names = '\n'.join(re.findall(r'^(?:ETC|UNITDIR|DROPIN|SUDOERS|KEEP)=.*$', helper, re.M))
        listed = subprocess.run(
            ['bash', '-c', self.headset.mapped(names) + '\n' + paths + '\npaths'],
            capture_output=True, text=True, check=True,
        ).stdout.splitlines()
        keep = str(self.headset.etc / 'atomic-update.conf.d/frame-fan.conf')
        self.assertIn(keep, listed)
        # A restore removes what is listed before it unpacks. The guard has to stay through that.
        self.assertEqual([path for path in listed if 'frame-fan-guard' in path], [])
        self.assertTrue(self.headset.dropin.with_name('frame-fan-guard.conf').exists())
        self.assertIn('rm -f /etc/atomic-update.conf.d/frame-fan.conf\n', (ROOT / 'uninstall-root.sh').read_text())


if __name__ == '__main__':
    unittest.main()
