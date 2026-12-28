"""Builds and signs a release the way the owner will, with a throwaway key and a throwaway repository."""

import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = (ROOT / 'update-helper.sh').read_text()


def helper_program(name):
    """A check that the update helper runs on the headset, taken from the helper itself."""
    return re.search(r"^%s='\n(.*?)^'$" % name, HELPER, re.M | re.S)[1]


@unittest.skipUnless(shutil.which('git') and shutil.which('ssh-keygen'), 'needs git and ssh-keygen')
class Release(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.env = {
            'PATH': os.environ['PATH'], 'HOME': str(self.base), 'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@users.noreply.github.com',
            'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 'test@users.noreply.github.com',
        }
        self.key = self.base / 'throwaway'
        self.run_ok('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'test', '-f', str(self.key))
        self.repo = self.base / 'framey'
        self.fan = self.repo / 'modules/fan'
        shutil.copytree(ROOT, self.fan, ignore=shutil.ignore_patterns('__pycache__', 'dist'))
        (self.repo / 'framey.py').write_text('# not part of Fan Control\n')
        public = ' '.join(self.key.with_suffix('.pub').read_text().split()[:2])
        (self.fan / 'release-signing/allowed_signers').write_text(
            'framey-release namespaces="framey-fan-release" %s\n' % public
        )
        self.version = re.search(r'"version": "([0-9.]+)"', (self.fan / 'plugin.json').read_text())[1]
        self.git('init', '-q')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'test')
        self.git('tag', 'fan-v' + self.version)

    def run_ok(self, *args, **more):
        done = subprocess.run(args, capture_output=True, env=self.env, check=False, **more)
        self.assertEqual(done.returncode, 0, done.stderr.decode())
        return done.stdout.decode()

    def git(self, *args):
        return self.run_ok('git', '-C', str(self.repo), *args)

    def sign(self, tag):
        return subprocess.run(
            ['bash', str(self.fan / 'tools/sign-release.sh'), tag, str(self.key)],
            capture_output=True, text=True, env=self.env, check=False,
        )

    def test_the_package_passes_the_headsets_own_checks(self):
        done = self.sign('fan-v' + self.version)
        self.assertEqual(done.returncode, 0, done.stderr)
        package, signature = self.fan / 'dist/frame-fan.tar.gz', self.fan / 'dist/frame-fan.tar.gz.sig'
        with package.open('rb') as data:
            self.run_ok('ssh-keygen', '-Y', 'verify', '-f', str(self.fan / 'release-signing/allowed_signers'),
                        '-I', 'framey-release', '-n', 'framey-fan-release', '-s', str(signature), stdin=data)
        self.run_ok('python3', '-I', '-c', helper_program('TARPY'), str(package))
        with tarfile.open(package) as archive:
            names = set(archive.getnames())
        for name in ['plugin.json', 'main.js', 'backend.py', 'fan-apply.py', 'root-lib.sh', 'update-helper.sh', 'install-root.sh']:
            self.assertIn('frame-fan/' + name, names)
        self.assertFalse([n for n in names if 'framey.py' in n or 'modules' in n])
        unpacked = self.base / 'unpacked'
        self.run_ok('tar', '-xzf', str(package), '-C', str(self.base), '--one-top-level=' + str(unpacked))
        marker = self.base / 'marker'
        marker.write_text('0.9.0\n')
        shown = self.run_ok('python3', '-I', '-c', helper_program('VERPY'), str(unpacked / 'frame-fan/plugin.json'), str(marker))
        self.assertEqual(shown.strip(), self.version)

    def test_the_upload_goes_where_headsets_look(self):
        done = self.sign('fan-v' + self.version)
        self.assertIn('gh release upload v%s ' % self.version, done.stdout)
        repository = re.search(r'--repo (\S+)', done.stdout)[1]
        self.assertIn('API=https://api.github.com/repos/%s/releases/latest\n' % repository, HELPER)

    def test_the_same_tag_always_gives_the_same_package(self):
        package = self.fan / 'dist/frame-fan.tar.gz'
        self.sign('fan-v' + self.version)
        first = package.read_bytes()
        os.utime(self.repo)
        self.env['TZ'] = 'Asia/Tokyo'
        subprocess.run(['sleep', '1.1'], check=True)
        self.sign('fan-v' + self.version)
        self.assertEqual(package.read_bytes(), first)

    def test_a_tag_that_does_not_match_the_version_is_refused(self):
        for tag in ['fan-v9.9.9', 'v' + self.version]:
            with self.subTest(tag=tag):
                self.git('tag', '-f', tag)
                done = self.sign(tag)
                self.assertNotEqual(done.returncode, 0)
                self.assertFalse((self.fan / 'dist/frame-fan.tar.gz').exists())

    def test_the_release_file_check_passes(self):
        done = subprocess.run(['sh', str(ROOT / 'tools/check-release-files.sh')], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == '__main__':
    unittest.main()
