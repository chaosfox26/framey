"""A reviewed plugin's helper sees its own home folder also under the Steam Deck's name.

The view is made for real here. A computer that cannot make one fails these tests; it never skips.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import fy_backends
import fy_decky_runtime
from decky_runtime import stand_ins
from optional_backend_fixture import install_runtime, package_files, unlock
from supervisor_fixture import SupCase

PROGRAM = ROOT / "decky_runtime/stand_ins.py"
DECK = os.path.join("/home", "deck")  # In one piece it would look like a person's own folder.
LISTED, OTHER = next(iter(stand_ins.VIEWS)), "0" * 64
LOOK = """
import json, os, subprocess, sys
print(json.dumps(dict(
    number=os.getpid(), user=os.getuid(), group=os.getgid(), folder=os.getcwd(), home=os.environ["HOME"],
    deck=os.path.realpath(sys.argv[1]) if os.path.exists(sys.argv[1]) else "",
    homes=sorted(os.listdir("/home")), words=sys.argv[2:],
)))
"""


@unittest.skipUnless(sys.platform.startswith("linux"), "only Linux has such views")
class View(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "person"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home))
        self.assertFalse(os.path.lexists(DECK), "this computer really has the Deck's folder")

    def start(self, *command, change=""):
        """Run the program. `change` is code that breaks one of its steps first."""
        code = "import sys; sys.path.insert(0, sys.argv[1]); import stand_ins, os\n%s\nstand_ins.main(sys.argv[2:])"
        starter = [sys.executable, "-I", "-S", "-B"]
        starter += ["-c", code % change, str(PROGRAM.parent)] if change else [str(PROGRAM)]
        return subprocess.Popen(
            [*starter, *command], env=self.env, cwd=self.home, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def look(self, change=""):
        program = self.start(sys.executable, "-I", "-c", LOOK, DECK, "a b", "", change=change)
        out, err = program.communicate(timeout=20)
        self.assertEqual(program.returncode, 0, err)
        seen = json.loads(out)
        self.assertEqual(seen["number"], program.pid)
        self.assertEqual((seen["user"], seen["group"]), (os.getuid(), os.getgid()))
        self.assertEqual((seen["folder"], seen["home"]), (str(self.home), str(self.home)))
        self.assertEqual(seen["words"], ["a b", ""])
        return seen, err

    def test_it_becomes_the_helper_with_the_decks_folder_added(self):
        before = sorted(os.listdir("/home"))
        seen, err = self.look()
        self.assertEqual(err, "", "THE VIEW COULD NOT BE MADE ON THIS COMPUTER")
        self.assertEqual(seen["deck"], str(self.home))
        folders = [name for name in before if Path("/home", name).is_dir()]
        self.assertEqual(seen["homes"], sorted([*folders, "deck"]))
        self.assertFalse(os.path.lexists(DECK))
        self.assertEqual(sorted(os.listdir("/home")), before)

    def test_one_file_has_both_names_also_for_programs_it_starts(self):
        script = 'echo one > "$1/a"; cat "$HOME/a"; echo two > "$HOME/a"; sh -c \'cat "$0/a"\' "$1"'
        out, err = self.start("/bin/sh", "-c", script, "sh", DECK).communicate(timeout=20)
        self.assertEqual((out, err), ("one\ntwo\n", ""))
        self.assertEqual((self.home / "a").read_text(), "two\n")

    def test_whichever_step_fails_the_helper_starts_with_its_own_home(self):
        fail = "def no(*a, **k): raise OSError(1, 'made up')\n"
        steps = {
            "own space": "os.unshare = no",
            "user number": "real = open\ndef broken(name, *a):\n    if 'uid_map' in str(name): no()\n    return real(name, *a)\nstand_ins.open = broken",
            "following": "stand_ins.mount = no",
            "empty homes": "real = stand_ins.mount\ndef m(source, target, kind, *a):\n    if kind == 'tmpfs': no()\n    real(source, target, kind, *a)\nstand_ins.mount = m",
            "folder back": "real = stand_ins.mount\ndef m(source, *a):\n    if str(source).startswith('/proc'): no()\n    real(source, *a)\nstand_ins.mount = m",
            "link": "os.symlink = no",
            "child": "os.fork = no",
        }
        if not [entry for entry in os.scandir("/home") if entry.is_dir(follow_symlinks=False)]:
            del steps["folder back"]
        for name, change in steps.items():
            with self.subTest(step=name):
                seen, err = self.look(fail + change)
                self.assertEqual(seen["deck"], "")
                self.assertEqual(len(err.splitlines()), 1, err)
                self.assertIn("Steam Deck", err)

    def test_it_never_goes_on_with_half_a_view(self):
        change = "stand_ins.works = lambda home: True\ndef no(*a): raise OSError(1, 'made up')\nos.symlink = no"
        program = self.start("/bin/echo", "started", change=change)
        out, err = program.communicate(timeout=20)
        self.assertNotEqual(program.returncode, 0)
        self.assertEqual(out, "")
        self.assertIn("made up", err)

    def test_a_real_deck_folder_is_left_as_it_is(self):
        change = "stand_ins.DECK = os.environ['HOME']\nstand_ins.works = stand_ins.show = None"
        self.assertEqual(self.look(change)[1], "")

    def test_an_earlier_start_does_not_wait_long(self):
        started = time.monotonic()
        for _ in range(5):
            self.start("/bin/true").communicate(timeout=20)
        self.assertLess((time.monotonic() - started) / 5, 0.5)  # 0.05 s is the goal; see the report.


class Listed(unittest.TestCase):
    def test_only_listed_packages_get_words(self):
        self.assertEqual(stand_ins.view(LISTED), "deck-home")
        for other in (OTHER, "", None, 5, ["x"], LISTED.upper()):
            self.assertEqual(stand_ins.view(other), "")
            self.assertEqual(stand_ins.words(other), ())
        with mock.patch.object(sys, "platform", "linux"):
            words = stand_ins.words(LISTED)
        self.assertEqual(words, (sys.executable, "-I", "-S", "-B", str(PROGRAM)))
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(stand_ins.words(LISTED), ())


@unittest.skipUnless(sys.platform.startswith("linux"), "only Linux has such views")
class Asked(unittest.IsolatedAsyncioTestCase):
    """What Framey puts before the worker's command, with a really installed Decky package."""

    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.manifests = {}

        class Host:
            HOME, CONF = self.home, self.home / ".config/framey/settings.json"
            API_GENERATION, PLATFORM, PLUGINS = 1, "linux-aarch64", self.home / "plugins"
            log = decky_runtime_start = lambda *words: None

            def manifest(host, path):
                return self.manifests.get(path.name)

            def ok_id(host, pid):
                return True

            def decky_managed(host, meta):
                return "decky_compat" in meta

            def use(host, name):
                return fy_decky_runtime if name == "fy_decky_runtime" else None

        self.host = Host()

    async def install(self, leave_out=()):
        files = {name: raw for name, raw in package_files().items() if name not in leave_out}
        self.descriptor = install_runtime(self.home, files)
        self.addCleanup(unlock, self.descriptor["root"])
        self.addAsyncCleanup(fy_decky_runtime.shutdown, self.host)
        state = await fy_decky_runtime.resume(self.host)
        self.assertTrue(state["enabled"], state)

    def before(self, sha256=LISTED, **more):
        marker = {"runtime_abi": 1, "wrapper_version": 2, "sha256": sha256, **more}
        self.manifests["p"] = {"id": "p", "decky_compat": marker}
        return fy_backends.backend_before(self.host, "p")

    async def test_the_installed_package_decides(self):
        await self.install()
        program = str(Path(self.descriptor["root"], "stand_ins.py"))
        self.assertEqual(self.before(), (sys.executable, "-I", "-S", "-B", program))
        self.assertEqual(self.before(OTHER, view="deck-home"), ())  # Its own wish changes nothing.
        for odd in (None, 5, "", LISTED + "\n", [LISTED]):
            self.assertEqual(self.before(odd), (), odd)
        self.manifests["p"] = {"id": "p", "decky_compat": "odd"}
        self.assertEqual(fy_backends.backend_before(self.host, "p"), ())

    async def test_plugins_that_are_not_from_decky_are_never_looked_up(self):
        self.manifests["p"] = {"id": "p"}
        self.host.use = mock.Mock(side_effect=AssertionError("asked"))
        self.assertEqual(fy_backends.backend_before(self.host, "p"), ())
        self.assertEqual(fy_backends.backend_before(self.host, "gone"), ())

    async def test_a_plugin_taken_off_the_list_loses_it_at_its_next_start(self):
        await self.install()
        self.assertTrue(self.before())
        names = [name for name in sys.modules if name.endswith(".stand_ins") and "_framey_" in name]
        self.assertEqual(len(names), 1, names)
        with mock.patch.dict(sys.modules[names[0]].VIEWS, clear=True):
            self.assertEqual(self.before(), ())

    async def test_an_older_package_without_the_file_starts_helpers_as_before(self):
        await self.install(leave_out=("stand_ins.py",))
        self.assertEqual(self.before(), ())

    async def test_with_decky_off_there_is_no_view(self):
        self.assertEqual(self.before(), ())
        self.assertFalse(fy_decky_runtime.status(self.host)["enabled"])

    async def test_a_package_with_one_changed_byte_gives_no_view(self):
        await self.install()
        self.assertTrue(self.before())
        unlock(self.descriptor["root"])
        with open(Path(self.descriptor["root"], "stand_ins.py"), "a") as program:
            program.write("# one more byte\n")
        self.assertEqual(self.before(), ())

    async def test_a_broken_decky_part_gives_no_words(self):
        self.host.use = lambda name: None
        self.assertEqual(self.before(), ())


HELPER = """
import os, subprocess
async def call(method, arg):
    if method == "write":
        open(os.path.join(arg, "seen"), "w").write("hello")
        return open(os.path.join(os.environ["HOME"], "seen")).read()
    if method == "leave":
        return subprocess.Popen(["sleep", "300"]).pid
    return dict(number=os.getpid(), user=os.getuid(), deck=os.path.exists(arg), folder=os.getcwd())
"""


@unittest.skipUnless(sys.platform.startswith("linux"), "only Linux has such views")
class WithTheSupervisor(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        home = self.root / "home"
        home.mkdir(exist_ok=True)
        env = mock.patch.dict(os.environ, {"HOME": str(home)})
        env.start()
        self.addCleanup(env.stop)
        self.home = home

    def helper(self, before):
        folder, _ = self.reg("p", "ok")
        (folder / "backend.py").write_text(HELPER)
        self.host.backend_before = lambda pid: before

    async def test_the_helper_is_the_process_framey_started(self):
        self.helper((sys.executable, "-I", "-S", "-B", str(PROGRAM)))
        self.assertEqual(await self.sup.call("p", "write", DECK), "hello")
        self.assertEqual((self.home / "seen").read_text(), "hello")
        seen, status = await self.sup.call("p", "look", DECK), self.sup.status()["p"]
        self.assertTrue(seen["deck"])
        self.assertEqual(seen["user"], os.getuid())
        self.assertEqual(seen["number"], status["os_pid"])
        self.assertEqual(os.path.realpath(seen["folder"]), seen["folder"])
        self.assertGreater(status["rss_kb"], 5000)  # The helper's memory, not that of a starter.

    async def test_stopping_ends_it_and_what_it_started(self):
        self.helper((sys.executable, "-I", "-S", "-B", str(PROGRAM)))
        number = (await self.sup.call("p", "look", DECK))["number"]
        left = await self.sup.call("p", "leave", DECK)
        await self.sup.stop("p", "disable")
        for _ in range(100):
            if not any(self.alive(one) for one in (number, left)):
                break
            time.sleep(0.02)
        self.assertFalse(self.alive(number) or self.alive(left))
        self.assertFalse(os.path.lexists(DECK))

    @staticmethod
    def alive(number):
        try:
            return Path("/proc/%d/stat" % number).read_text().rpartition(")")[2].split()[0] != "Z"
        except OSError:
            return False

    async def test_every_other_plugin_gets_exactly_todays_command(self):
        started = []
        real = self.sup.processes._spawn

        def spawn(argv, env, cwd):
            started.append(argv)
            raise OSError("enough")

        self.sup.processes._spawn = spawn
        self.addCleanup(setattr, self.sup.processes, "_spawn", real)
        worker = [sys.executable, "-I", "-B", str(self.host.ROOT / "fy_worker.py")]
        self.helper(())
        for ask in (self.host.backend_before, None):
            self.host.backend_before = ask
            with self.assertRaises(Exception):
                await self.sup.call("p", "look", DECK)
            self.sup.forget("p")
            self.reg("p", "ok")
        self.assertEqual(started, [worker, worker])


if __name__ == "__main__":
    unittest.main()
