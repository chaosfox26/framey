import ast
import errno
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
REQUEST = {'floor': 60, 'ceil': 98, 't0': 30, 't1': 75, 's': 0}
YAML = 'fan_min_speed: 0\nfan_charging_min_speed: 0\nfan_max_speed: 0\nfan_hysteresis: 0\n  type: ffquad\n  T_threshold: 45\n'


class ApplyFixture:
    def __init__(self):
        tree = ast.parse((ROOT / 'fan-apply.py').read_text())
        names = {'go_stock', 'invalidate_stamp', 'sub', 'interp', 'valid_points', 'parse', 'switch', 'reason_for', 'recorded_reason', 'say', 'build', 'in_place', 'cannot'}
        definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        start = next(i for i, n in enumerate(tree.body) if isinstance(n, ast.Try) and n.finalbody)
        self.recovery = compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.If) and '--stock' in ast.unparse(n.test)], type_ignores=[]), 'recovery', 'exec')
        self.reasons = next((ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'REASONS'), ())
        self.tail = compile(ast.Module(body=tree.body[start:], type_ignores=[]), 'apply-fixture', 'exec')
        early = [n for n in tree.body[:start] if isinstance(n, ast.If) and 'STARTING' in ast.unparse(n)]
        self.early = compile(ast.Module(body=early, type_ignores=[]), 'early-fixture', 'exec')
        self.files = {'yaml': YAML}
        self.events, self.looked = [], []
        self.now = 1000.0
        self.request = REQUEST
        self.fail_patch = False
        self.ns = {
            'json': json, 're': re, 'sys': SimpleNamespace(stderr=io.StringIO(), argv=['fan-apply.py']),
            'errno': errno, 'subprocess': subprocess, 'REASONS': self.reasons,
            'STAMP': 'stamp', 'APPLIED': 'applied', 'STOCK': 'yaml', 'CONTROL': 'control',
            'CONFIG': 'config', 'DROPIN': 'dropin', 'UNIT': 'unit LIST_SUM', 'STARTING': False,
            'time': SimpleNamespace(time=lambda: self.now, sleep=self.sleep),
            'read_request': lambda: self.request, 'open': self.open, 'write': self.write,
            'patched': self.patched, 'restart': lambda *_: self.events.append(('restart',)),
            'VALVE': 'valve', 'VALVE_UNIT': 'unit file', 'SUMS': 'sums', 'file_sums': lambda: 'inert sums', 'copy_helpers': lambda: None,
            'hashlib': hashlib, 'write_guard': lambda: self.events.append(('guard',)),
            'last_resort': lambda: self.events.append(('last resort',)),
            'chosen_again': lambda: self.looked.append(len(self.events)),
            'max_fan': lambda: True, 'sc': lambda *a, **k: self.events.append(('service', *a)),
            'os': SimpleNamespace(
                path=SimpleNamespace(exists=lambda p: p in self.files, dirname=lambda p: 'inert'),
                remove=self.remove, unlink=self.remove, makedirs=lambda *a, **k: None,
            ),
        }
        exec(compile(ast.Module(body=definitions, type_ignores=[]), 'apply-definitions', 'exec'), self.ns)

    def open(self, name):
        if name not in self.files:
            raise FileNotFoundError(name)
        return io.StringIO(self.files[name])

    def write(self, name, text, mode=0o644):
        self.events.append(('write', name))
        self.files[name] = text

    def remove(self, name):
        self.events.append(('remove', name))
        if name not in self.files:
            raise FileNotFoundError(name)
        del self.files[name]

    def sleep(self, seconds):
        self.events.append(('wait', seconds))
        self.now += seconds

    def patched(self):
        if self.fail_patch:
            raise ValueError('inert patch failure')
        return 'inert controller'

    def apply(self, request):
        self.request = request
        self.events.clear()
        self.looked.clear()
        try:
            exec(self.tail, self.ns)
        except SystemExit as error:
            if error.code != 0:
                raise
        finally:
            assert self.looked == [len(self.events)], 'the last thing of all: was something else chosen meanwhile?'


def shell_function(source, name):
    match = re.search(r'^' + name + r'\(\) \{.*?^\}', source, re.MULTILINE | re.DOTALL)
    return match[0] if match else ''


class ShellFixture:
    def __init__(self, base):
        self.base = Path(base)
        self.state = self.base / 'state'
        self.backup = self.state / 'backup'
        self.backup.mkdir(parents=True)
        self.stamp = self.base / 'stamp'
        self.stamp.write_text('1000.000000 stale-request')
        self.events = self.base / 'events'
        self.events.write_text('')
        self.etc = self.base / 'etc'
        (self.etc / 'fan').mkdir(parents=True)
        self.units = self.base / 'units'
        self.units.mkdir()
        self.config = self.base / 'config'
        self.config.mkdir()
        self.sudoers = self.base / 'sudoers'
        self.sudoers.mkdir()
        (self.etc / 'root-lib.sh').write_text('ff_activate() { apply_fixture; }\n')
        self.helper = (ROOT / 'update-helper.sh').read_text()

    def mapped(self, source):
        for old, new in [
            ('/usr/bin/python3 /etc/frame-fan/fan-apply.py', 'apply_fixture'),
            ('/usr/bin/python3 "$S/fan-apply.py" --guard', 'guard_fixture'),
            ('/home/steamos/.config/frame-fan', str(self.config)),
            ('/etc/systemd/system', str(self.units)),
            ('/etc/sudoers.d', str(self.sudoers)),
            ('/etc/frame-fan', str(self.etc)),
            ('/run/frame-fan.stamp', str(self.stamp)),
            ('/sys/class/hwmon', str(self.base / 'hwmon')),
        ]:
            source = source.replace(old, new)
        return source

    def run(self, body):
        names = ['backup_digest', 'backup_ok', 'restore', 'stock', 'do_rollback']
        definitions = '\n'.join(shell_function(self.helper, name) for name in names)
        script = '\n'.join([
            'set -e',
            'systemctl_fixture() { printf "service:%s\\n" "$*" >> "$EVENTS"; }',
            'systemctl() { systemctl_fixture "$@"; }',
            'sleep() { :; }',
            'rm() { printf "remove:%s\\n" "$*" >> "$EVENTS"; for p in "$@"; do if [ "$p" = "$STAMP_FIXTURE" ]; then /bin/rm -f -- "$p"; fi; done; }',
            'tar_fixture() { case "$1" in -xPpf) printf "extract\\n" >> "$EVENTS";; *) /usr/bin/tar "$@";; esac; }',
            'apply_fixture() { [ ! -e "$STAMP_FIXTURE" ] || return 75; printf "apply\\n" >> "$EVENTS"; }',
            'paths() { printf "%s\\n" "$ETC"; }',
            'ff_put() { :; }; ff_sudoers() { :; }; ff_keep() { :; }; cp() { :; }; chown() { :; }; chmod() { :; }; rmdir() { :; }',
            'sync_fixture() { :; }',
            'guard_fixture() { printf "guard\\n" >> "$EVENTS"; }',
            self.mapped(definitions),
            self.mapped(body),
        ])
        return subprocess.run(['bash', '-c', script], env={
            **os.environ, 'EVENTS': str(self.events), 'STAMP_FIXTURE': str(self.stamp),
            'STATE': str(self.state), 'ETC': str(self.etc), 'UNITDIR': str(self.units),
            'DROPIN': str(self.units / 'dropin'), 'SUDOERS': str(self.sudoers / 'fan'),
            'TAR': 'tar_fixture', 'PY': sys.executable, 'SYSTEMCTL': 'systemctl_fixture', 'SYNC': 'sync_fixture',
        }, capture_output=True, text=True, check=False)

    def archive(self):
        payload = b'good-payload'
        with tarfile.open(self.backup / 'files.tar', 'w', format=tarfile.USTAR_FORMAT) as archive:
            entry = tarfile.TarInfo('fixture.txt')
            entry.size = len(payload)
            archive.addfile(entry, io.BytesIO(payload))
        result = subprocess.run(['/usr/bin/tar', '-tPf', str(self.backup / 'files.tar')], capture_output=True, check=True)
        (self.backup / 'members').write_bytes(result.stdout)
        (self.backup / 'sha256').write_text(hashlib.sha256((self.backup / 'files.tar').read_bytes()).hexdigest() + '\n')


class StateIntegrity(unittest.TestCase):
    def test_duplicate_request_skips_only_while_its_custom_state_remains(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)
        self.assertLess(fixture.events.index(('restart',)), fixture.events.index(('write', 'stamp')))
        stamp = fixture.files['stamp']
        fixture.now = 1001
        fixture.apply(REQUEST)
        self.assertEqual(fixture.events, [])
        self.assertEqual(fixture.files['stamp'], stamp)

    def test_stock_then_same_custom_request_reapplies_within_five_seconds(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)
        fixture.now = 1000.1
        fixture.apply({'stock': True})
        self.assertEqual(json.loads(fixture.files['applied']), {'stock': True})
        fixture.now = 1003.1
        fixture.apply(REQUEST)
        self.assertEqual(json.loads(fixture.files['applied']), REQUEST)
        self.assertIn(('restart',), fixture.events)

    def test_failed_changed_request_then_prior_request_retries_after_fallback(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)
        fixture.now = 1002
        fixture.fail_patch = True
        fixture.apply({**REQUEST, 'floor': 61})
        self.assertEqual(json.loads(fixture.files['applied']), {'stock': True, 'fallback': True, 'reason': 'valve'})
        self.assertNotIn(('write', 'stamp'), fixture.events)
        fixture.now = 1003.1
        fixture.fail_patch = False
        fixture.apply(REQUEST)
        self.assertEqual(json.loads(fixture.files['applied']), REQUEST)
        self.assertIn(('restart',), fixture.events)

    def test_direct_stock_and_activation_discard_stale_stamp(self):
        library = (ROOT / 'root-lib.sh').read_text()
        uninstall = (ROOT / 'uninstall-root.sh').read_text()
        uninstall = uninstall[uninstall.index('\nD=') + 1:]
        for transition in ['stock', 'activate-saved', 'activate-stock', 'install', 'uninstall']:
            with self.subTest(transition=transition), tempfile.TemporaryDirectory() as temp:
                fixture = ShellFixture(temp)
                if transition in ['activate-saved', 'install']:
                    (fixture.config / 'fan.json').write_text('{}')
                if transition == 'stock':
                    body = 'stock'
                elif transition == 'uninstall':
                    body = uninstall
                else:
                    body = shell_function(library, 'ff_activate')
                    if transition == 'install':
                        body += '\n' + shell_function(library, 'ff_install') + '\nff_install inert-source'
                    else:
                        body += '\nff_activate'
                result = fixture.run(body)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(fixture.stamp.exists())
                events = fixture.events.read_text().splitlines()
                stamp_event = next(i for i, e in enumerate(events) if str(fixture.stamp) in e)
                if transition == 'install':
                    discard = next(i for i, e in enumerate(events) if 'frame-fan.conf' in e)
                    self.assertLess(stamp_event, discard)
                    self.assertLess(events.index('guard'), discard)

    def test_an_install_fails_and_says_so_when_the_watcher_for_settings_does_not_run(self):
        library = (ROOT / 'root-lib.sh').read_text()
        for enabled, running in ((0, 0), (0, 3), (1, 3), (1, 0)):
            with self.subTest(enabled=enabled, running=running), tempfile.TemporaryDirectory() as temp:
                fixture = ShellFixture(temp)
                service = '''systemctl() {
                  systemctl_fixture "$@" || return
                  case "$*" in
                    "enable --now frame-fan.path") return %d;;
                    "is-active "*frame-fan.path) return %d;;
                  esac
                }
                ''' % (enabled, running)
                result = fixture.run(service + shell_function(library, 'ff_activate') + '\nff_activate\necho "went on"')
                if (enabled, running) == (0, 0):
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn('went on', result.stdout)
                    self.assertEqual(result.stderr, '')
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn('went on', result.stdout)
                    self.assertIn('The watcher for new settings (frame-fan.path) is not running', result.stderr)

    def test_an_uninstall_keeps_the_guard_until_valves_service_has_proved_itself(self):
        uninstall = (ROOT / 'uninstall-root.sh').read_text()
        uninstall = uninstall[uninstall.index('\nD=') + 1:]
        for health in ('steady', 'keeps restarting', 'not active'):
            with self.subTest(health=health), tempfile.TemporaryDirectory() as temp:
                fixture = ShellFixture(temp)
                fan = fixture.base / 'hwmon/hwmon0'
                fan.mkdir(parents=True)
                (fan / 'name').write_text('slg4ax46073v\n')
                (fan / 'pwm1').write_text('30\n')
                service = '''systemctl() {
                  systemctl_fixture "$@"
                  if [ "$1" = show ] && [ "$HEALTH" = "keeps restarting" ]; then wc -l < "$EVENTS"; fi
                  if [ "$1" = is-active ]; then [ "$HEALTH" != "not active" ]; fi
                }
                '''
                result = fixture.run('HEALTH=%r\n' % health + service + uninstall)
                events = fixture.events.read_text().splitlines()
                guard = [i for i, e in enumerate(events) if e.startswith('remove:') and 'frame-fan-guard.conf' in e]
                ours = [e for e in events if e.startswith('remove:') and str(fixture.etc) in e]
                if health == 'steady':
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertGreater(guard[0], events.index('service:is-active deckard-fan-control'))
                    self.assertTrue(ours)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual((guard, ours), ([], []))
                    self.assertEqual((fan / 'pwm1').read_text().strip(), '98')
                    self.assertIn('held at full speed', result.stderr)

    def test_restore_discards_stamp_before_reactivating_old_library(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = ShellFixture(temp)
            fixture.archive()
            result = fixture.run('restore')
            self.assertEqual(result.returncode, 0, result.stderr)
            events = fixture.events.read_text().splitlines()
            self.assertIn('apply', events)
            self.assertFalse(fixture.stamp.exists())

    def test_backup_creation_stores_digest_of_completed_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = ShellFixture(temp)
            (fixture.state / 'backup.new').mkdir()
            start = fixture.helper.index('  paths > "$STATE/backup.new/list"')
            end = fixture.helper.index('  rm -rf "$STATE/backup"', start)
            result = fixture.run('create_fixture() {\n' + fixture.helper[start:end] + '\n}\ncreate_fixture')
            self.assertEqual(result.returncode, 0, result.stderr)
            backup = fixture.state / 'backup.new'
            self.assertTrue((backup / 'sha256').is_file())
            self.assertEqual((backup / 'sha256').read_text().strip(), hashlib.sha256((backup / 'files.tar').read_bytes()).hexdigest())

    def test_invalid_backup_refuses_before_any_live_deletion(self):
        for corruption in ['missing-archive', 'missing-digest', 'wrong-digest', 'truncated', 'truncated-rehashed', 'payload', 'members', 'missing-members']:
            for action in ['restore', 'do_rollback']:
                with self.subTest(corruption=corruption, action=action), tempfile.TemporaryDirectory() as temp:
                    fixture = ShellFixture(temp)
                    fixture.archive()
                    archive = fixture.backup / 'files.tar'
                    if corruption == 'missing-archive':
                        archive.unlink()
                    elif corruption == 'missing-digest':
                        (fixture.backup / 'sha256').unlink()
                    elif corruption == 'wrong-digest':
                        (fixture.backup / 'sha256').write_text('0' * 64 + '\n')
                    elif corruption in ['truncated', 'truncated-rehashed']:
                        archive.write_bytes(archive.read_bytes()[:516])
                        if corruption == 'truncated-rehashed':
                            (fixture.backup / 'sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '\n')
                    elif corruption == 'payload':
                        data = bytearray(archive.read_bytes())
                        data[512:524] = b'evil-payload'
                        archive.write_bytes(data)
                        listing = subprocess.run(['/usr/bin/tar', '-tPf', str(archive)], capture_output=True, check=True)
                        self.assertEqual(listing.stdout, (fixture.backup / 'members').read_bytes())
                    elif corruption == 'members':
                        (fixture.backup / 'members').write_text('other-name\n')
                    else:
                        (fixture.backup / 'members').unlink()
                    result = fixture.run(action)
                    self.assertNotEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(fixture.events.read_text(), '')
                    self.assertTrue(fixture.stamp.exists())


    def test_the_guard_is_there_before_the_override_changes_in_either_direction(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)
        self.assertLess(fixture.events.index(('guard',)), fixture.events.index(('write', 'dropin')))
        fixture.now += 10
        fixture.apply({'stock': True})
        self.assertLess(fixture.events.index(('guard',)), fixture.events.index(('remove', 'dropin')))

    def test_a_full_disk_still_goes_back_to_valves_control(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)

        def full():
            raise OSError(28, 'No space left on device')
        fixture.ns['write_guard'] = full
        fixture.now += 10
        fixture.apply({'stock': True})
        self.assertNotIn('dropin', fixture.files)
        self.assertEqual(json.loads(fixture.files['applied']), {'stock': True})

    def test_when_nothing_restarts_the_last_resort_comes_before_the_record(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)

        def refuse(*_):
            raise RuntimeError
        fixture.ns['restart'] = refuse
        fixture.now += 10
        with self.assertRaises(RuntimeError):
            fixture.apply({**REQUEST, 'floor': 61})
        self.assertLess(fixture.events.index(('last resort',)), fixture.events.index(('write', 'applied')))
        self.assertEqual(json.loads(fixture.files['applied']), {'stock': True, 'fallback': True, 'reason': 'start', 'error': True})

    def start(self, fixture, request):
        """The headset starts, with this as the last choice. What was done, apart from reading?"""
        fixture.files.pop('stamp', None)
        fixture.now += 1000
        fixture.ns['STARTING'] = True
        fixture.apply(request)
        fixture.ns['STARTING'] = False
        return fixture.events

    def test_a_start_with_everything_in_place_changes_nothing(self):
        fixture = ApplyFixture()
        self.assertEqual(self.start(fixture, {'stock': True}), [])
        fixture.apply(REQUEST)
        self.assertEqual(self.start(fixture, REQUEST), [])

    def test_a_start_brings_the_last_choice_back(self):
        other = {**REQUEST, 'floor': 70}
        for name, change in {
            'an update changed a file': lambda files: files.update(sums='old sums'),
            'an update removed the override': lambda files: files.pop('dropin'),
            'the list is gone': lambda files: files.pop('sums'),
            'another override': lambda files: files.update(dropin='unit of an older version'),
            'a rollback brought another choice': lambda files: files.update(applied=json.dumps(other)),
            'the record is gone': lambda files: files.pop('applied'),
            'the record is damaged': lambda files: files.update(applied='x'),
            'it had fallen back': lambda files: (files.pop('dropin'), files.update(applied='{"stock": true, "fallback": true}')),
        }.items():
            with self.subTest(change=name):
                fixture = ApplyFixture()
                fixture.apply(REQUEST)
                change(fixture.files)
                self.assertEqual(self.start(fixture, REQUEST).count(('restart',)), 1)
                self.assertEqual(json.loads(fixture.files['applied']), REQUEST)
                self.assertIn('dropin', fixture.files)
                self.assertEqual(self.start(fixture, REQUEST), [])

    def give_up(self, fixture, request):
        """The start check waited, and no controller came."""
        fixture.request = request
        fixture.events.clear()
        fixture.ns.update(STARTING=True, controller_runs=lambda: False, REQUEST='request')
        fixture.files['request'] = 'something'
        with self.assertRaises(SystemExit) as ended:
            exec(fixture.early, fixture.ns)
        self.assertIn('no controller', str(ended.exception.code))
        return fixture.events

    def test_a_start_that_gives_up_says_so(self):
        fixture = ApplyFixture()
        self.assertEqual(self.give_up(fixture, REQUEST), [('write', 'applied')])
        late = {'stock': True, 'fallback': True, 'reason': 'late'}
        self.assertEqual(json.loads(fixture.files['applied']), late)
        self.assertEqual(self.give_up(fixture, REQUEST), [], 'the same words were written again')

    def test_a_start_that_gives_up_leaves_the_rest_alone(self):
        def damaged():
            raise ValueError
        fixture = ApplyFixture()
        self.assertEqual(self.give_up(fixture, {'stock': True}), [])
        fixture.ns['read_request'] = damaged
        self.assertEqual(self.give_up(fixture, None), [])
        fixture = ApplyFixture()
        fixture.apply(REQUEST)
        self.assertEqual(self.give_up(fixture, REQUEST), [], 'the profile is still switched on')

    def test_a_missing_file_of_valve_is_a_new_steamos_and_not_a_disk_fault(self):
        ns = ApplyFixture().ns
        for path, reason in {'valve/fancontrol.py': 'valve', 'unit file': 'valve', '/etc/frame-fan/x': 'files'}.items():
            self.assertEqual(ns['reason_for'](FileNotFoundError(errno.ENOENT, 'gone', path)), reason)

    def test_a_start_with_stock_chosen_ends_an_older_profile(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)
        self.assertIn(('restart',), self.start(fixture, {'stock': True}))
        self.assertNotIn('dropin', fixture.files)

    def test_a_start_leaves_valves_controller_alone_when_the_changes_do_not_fit(self):
        fixture = ApplyFixture()
        fixture.apply(REQUEST)
        fixture.files.pop('dropin')
        fixture.fail_patch = True
        self.assertEqual(self.start(fixture, REQUEST), [('write', 'applied')])
        self.assertEqual(json.loads(fixture.files['applied']), {'stock': True, 'fallback': True, 'reason': 'valve'})
        self.assertEqual(self.start(fixture, REQUEST), [], 'the same words were written again')
        fixture.fail_patch = False  # a later update fits again
        self.start(fixture, REQUEST)
        self.assertEqual(json.loads(fixture.files['applied']), REQUEST)

    def test_a_program_with_a_new_name_counts_after_10_seconds(self):
        tree = ast.parse((ROOT / 'fan-apply.py').read_text())
        code = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'controller_runs']
        clock = SimpleNamespace(now=0.0)

        def wait(pids, words=b'/usr/share/deckard-fan-control/fan-daemon.py\0--run\0'):
            clock.now, start = 0.0, 0.0
            ns = {
                'subprocess': subprocess, 'open': lambda *a: io.BytesIO(words),
                'sc': lambda *a, **k: SimpleNamespace(stdout=str(pids(clock.now)).encode()),
                'time': SimpleNamespace(monotonic=lambda: clock.now, sleep=lambda s: setattr(clock, 'now', clock.now + s)),
            }
            exec(compile(ast.Module(body=code, type_ignores=[]), 'wait', 'exec'), ns)
            return ns['controller_runs'](), clock.now

        self.assertEqual(wait(lambda now: 5, b'python\0/usr/x/fancontrol.py\0--start\0'), (True, 0))
        found, took = wait(lambda now: 5)
        self.assertTrue(found and 10 <= took < 12, took)
        found, took = wait(lambda now: 5 if now < 8 else 6)
        self.assertTrue(found and 18 <= took < 20, took)
        self.assertEqual(wait(lambda now: 0), (False, 60))
        self.assertEqual(wait(lambda now: int(now / 5) + 1), (False, 60), 'it keeps restarting')

    def test_the_start_service_is_installed_switched_on_and_removed(self):
        library = (ROOT / 'root-lib.sh').read_text()
        unit = re.search(r"cat > /etc/systemd/system/frame-fan-boot\.service <<'EOT'\n(.*?)EOT\n", library, re.S)
        self.assertIsNotNone(unit)
        self.assertIn('ExecStart=/usr/bin/python3 /etc/frame-fan/fan-apply.py --start\n', unit[1])
        self.assertNotIn('oneshot', unit[1], 'the start of the headset would wait for it')
        install = shell_function(library, 'ff_install')
        self.assertLess(install.index('systemctl enable frame-fan-boot.service'), install.index('ff_activate'))
        uninstall = (ROOT / 'uninstall-root.sh').read_text()
        self.assertIn('systemctl disable --now frame-fan-boot.service', uninstall)
        self.assertIn('/etc/systemd/system/frame-fan-boot.service', uninstall)

    def test_the_reason_is_written_before_valves_controller_is_watched(self):
        """Watching takes 3 seconds. If the headset is switched off then, the reason must be there already."""
        tree = ast.parse((ROOT / 'fan-apply.py').read_text())
        real = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'restart']
        expected = {'stock': True, 'fallback': True, 'reason': 'stopped'}
        for full_disk in (False, True):
            with self.subTest(full_disk=full_disk):
                fixture = ApplyFixture()
                fixture.apply(REQUEST)
                fixture.events.clear()
                exec(compile(ast.Module(body=real, type_ignores=[]), 'restart', 'exec'), fixture.ns)
                fixture.ns['status'] = lambda: 'ActiveState=active'
                write, during, tries = fixture.write, [], []

                def write_once_full(name, text, mode=0o644):
                    tries.append(name)
                    if full_disk and len(tries) == 1:
                        raise OSError(errno.ENOSPC, 'inert')
                    write(name, text, mode)

                fixture.ns['write'] = write_once_full
                fixture.ns['time'].sleep = lambda s: during.append(json.loads(fixture.files['applied']))
                with self.assertRaises(SystemExit):
                    fixture.ns['go_stock'](True, 'stopped')
                self.assertEqual(during, [REQUEST if full_disk else expected])
                self.assertEqual(json.loads(fixture.files['applied']), expected, 'written at the end after all')
                started = fixture.events.index(('service', 'restart', 'deckard-fan-control'))
                self.assertLess(started, fixture.events.index(('write', 'applied')), 'the fan comes before the words')

    def fall_back(self, error):
        fixture = ApplyFixture()

        def fail():
            raise error
        fixture.ns['patched'] = fail
        fixture.apply(REQUEST)
        return fixture

    def test_it_starts_again_only_when_something_else_was_chosen_meanwhile(self):
        tree = ast.parse((ROOT / 'fan-apply.py').read_text())
        code = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'chosen_again']
        for before, now, times, again in (
            (b'cool', b'cool', None, False), (b'cool', b'full', None, True), (b'cool', b'full', '19', True),
            (b'cool', b'full', '20', False), (None, b'full', None, False), (b'cool', OSError(), None, False), (b'cool', ValueError(), None, False), (b'cool', RecursionError(), None, False),
        ):
            with self.subTest(before=before, now=now, times=times):
                read, started, env = [before] if before else [], [], {'FRAME_FAN_AGAIN': times} if times else {}

                def look(now=now, read=read):
                    if isinstance(now, Exception):
                        raise now
                    read[:] = [now]
                ns = {'READ': read, 'read_request': look, 'say': lambda text: None, 'sys': SimpleNamespace(executable='python', argv=['fan-apply.py', '--start']),
                      'os': SimpleNamespace(environ=env, execv=lambda *a, started=started: started.append(a))}
                exec(compile(ast.Module(body=code, type_ignores=[]), 'again', 'exec'), ns)
                ns['chosen_again']()
                self.assertEqual(started, [('python', ['python', 'fan-apply.py', '--start'])] if again else [])
                self.assertEqual(env.get('FRAME_FAN_AGAIN'), str(int(times or 0) + 1) if again else times)

    def test_a_fallback_writes_down_why(self):
        for error, reason in (
            (ValueError('a line of Valve that is gone'), 'valve'),
            (SyntaxError('made-up'), 'valve'),
            (OSError(errno.ENOSPC, 'No space left on device'), 'full'),
            (PermissionError(errno.EACCES, 'Permission denied', '/made-up/folder/private'), 'files'),
            (RuntimeError(), 'start'),
            (subprocess.CalledProcessError(1, ['systemctl']), 'start'),
            (subprocess.TimeoutExpired(['systemctl'], 30), 'start'),
            (KeyError('surprise'), 'other'),
        ):
            with self.subTest(error=repr(error)):
                fixture = self.fall_back(error)
                self.assertEqual(json.loads(fixture.files['applied']), {'stock': True, 'fallback': True, 'reason': reason})
                self.assertIn('reason: %s' % reason, fixture.ns['sys'].stderr.getvalue())

    def test_the_reason_never_holds_the_text_of_the_error(self):
        fixture = self.fall_back(PermissionError(errno.EACCES, 'Permission denied', '/made-up/folder/private'))
        written = fixture.files['applied'] + fixture.ns['sys'].stderr.getvalue()
        self.assertIn('files', written)
        self.assertNotIn('made-up', written)

    def test_a_log_that_cannot_be_written_does_not_stop_the_fallback(self):
        fixture = ApplyFixture()
        fixture.fail_patch = True

        class Broken:
            def write(self, text):
                raise BrokenPipeError

            flush = write
        fixture.ns['sys'].stderr = Broken()
        fixture.apply(REQUEST)
        self.assertIn(('restart',), fixture.events)
        self.assertNotIn(('last resort',), fixture.events)

    def recover(self, record, *words):
        fixture = ApplyFixture()
        if record is not None:
            fixture.files['applied'] = record
        fixture.ns['sys'].argv += ['--stock', *words]
        with self.assertRaises(SystemExit) as done:
            exec(fixture.recovery, fixture.ns)
        self.assertEqual(done.exception.code, 0)
        self.assertIn(('restart',), fixture.events)
        return json.loads(fixture.files['applied'])

    def test_recovery_says_why_and_keeps_an_earlier_better_reason(self):
        back = {'stock': True, 'fallback': True}
        self.assertEqual(self.recover(json.dumps(REQUEST), 'stopped'), {**back, 'reason': 'stopped'})
        self.assertEqual(self.recover(json.dumps({**back, 'reason': 'start'}), 'stopped'), {**back, 'reason': 'start'})
        self.assertEqual(self.recover(None, 'settings'), {**back, 'reason': 'settings'})
        for damaged in ('', '[]', 'damaged', '{"fallback": true, "reason": ["x"]}', '{"fallback": true, "reason": "x"}'):
            self.assertEqual(self.recover(damaged, 'stopped'), {**back, 'reason': 'stopped'})
        self.assertEqual(self.recover(None), back)
        self.assertEqual(self.recover(None, 'nonsense'), back)

    def test_every_caller_of_recovery_says_why(self):
        library = (ROOT / 'root-lib.sh').read_text()
        calls = re.findall(r'fan-apply\.py --stock(?: (\w+))?', library)
        self.assertEqual(sorted(calls), ['settings', 'stopped'])


if __name__ == '__main__':
    unittest.main()
