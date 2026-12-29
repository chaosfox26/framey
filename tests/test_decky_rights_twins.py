"""Made-up twins of helpers that ask for administrator rights and do their work without them.

One lists apps, also as another user. One runs commands of the system and hands files to their
owner. One reads keyboards. Only that outline comes from the real plugins; no code of theirs is
used, and none was run.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from decky_runtime.compat import decky_flags
from test_decky_ordinary_twins import Twins

LISTS_APPS = """
import subprocess
import decky_plugin
class Plugin:
    async def apps(self):
        found = []
        own = ["runuser", "-l", decky_plugin.DECKY_USER, "-c", "flatpak list"]
        for command in (["flatpak", "list"], own):
            answer = subprocess.run(command, capture_output=True, text=True)
            found += [line for line in answer.stdout.splitlines() if line not in found]
        return found
"""
RUNS_COMMANDS = """
import asyncio, logging, os
from settings import SettingsManager
from helpers import get_user_id
runtime = "/run/user/" + str(get_user_id())
logging.basicConfig(filename=os.path.join(os.environ["DECKY_PLUGIN_LOG_DIR"], "own.log"), force=True)
store = SettingsManager(name="own", settings_directory=os.environ["DECKY_PLUGIN_SETTINGS_DIR"])
store.read()
class Plugin:
    async def run(self, command):
        started = await asyncio.create_subprocess_shell(
            command, stdout=-1, stderr=-1, stdin=-1, env={"XDG_RUNTIME_DIR": runtime})
        out, wrong = await started.communicate(b"")
        return {"code": started.returncode, "out": out.decode(), "wrong": wrong.decode()}
    async def hand_over(self, folder):
        owner = os.stat(folder)
        target = os.path.join(folder, "made")
        os.makedirs(target)
        os.chown(target, owner.st_uid, owner.st_gid)
        return os.stat(target).st_uid == os.getuid()
"""
READS_KEYBOARDS = """
import os
import decky
class Plugin:
    async def _main(self):
        self.open = {}
    async def look(self, folder):
        for name in sorted(os.listdir(folder)):
            try:
                self.open[name] = os.open(os.path.join(folder, name), os.O_RDONLY | os.O_NONBLOCK)
            except OSError as error:
                decky.logger.error("cannot open %s: %s", name, error)
        return sorted(self.open)
    async def _unload(self):
        for number in self.open.values():
            os.close(number)
"""
LEGACY = '{"name": "Example", "flags": ["root"]}'  # Two of the three name no api_version.


class RightsTwins(Twins):
    async def started(self, code, legacy=True):
        files = {"main.py": code, **({"plugin.json": LEGACY} if legacy else {})}
        backend = self.backend(self.listed(files))
        await backend.start()
        return backend

    def program(self, name, script):
        folder = self.base / "programs"
        folder.mkdir(exist_ok=True)
        (folder / name).write_text("#!/bin/sh\n" + script)
        (folder / name).chmod(0o755)
        path = mock.patch.dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}")
        path.start()
        self.addCleanup(path.stop)

    async def test_apps_are_listed_although_nobody_may_act_as_another_user(self):
        self.program("flatpak", "printf 'One\\torg.example.One\\nTwo\\torg.example.Two\\n'\n")
        self.program("runuser", "echo 'may not be used by non-root users' >&2; exit 1\n")
        backend = await self.started(LISTS_APPS)
        self.assertEqual(
            await backend.call("apps", {}, legacy=True),
            ["One\torg.example.One", "Two\torg.example.Two"],
        )

    async def test_commands_run_as_the_person_and_a_refusal_is_an_answer(self):
        backend = await self.started(RUNS_COMMANDS)
        said = await backend.call("run", {"command": "id -u"}, legacy=True)
        self.assertEqual((said["code"], said["out"].strip()), (0, str(os.getuid())))
        self.assertNotEqual(said["out"].strip(), "0")
        refused = await backend.call(
            "run", {"command": "echo 'not allowed' >&2; exit 1"}, legacy=True
        )
        self.assertEqual((refused["code"], refused["wrong"]), (1, "not allowed\n"))
        self.assertTrue((self.base / "state/logs/own.log").exists())

    async def test_giving_the_persons_files_to_the_person_needs_no_rights(self):
        folder = self.base / "apps"
        folder.mkdir()
        backend = await self.started(RUNS_COMMANDS)
        given = {"folder": str(folder)}
        self.assertIs(await backend.call("hand_over", given, legacy=True), True)

    async def test_a_keyboard_that_cannot_be_read_does_not_stop_the_others(self):
        folder = self.base / "devices"
        folder.mkdir()
        for name in ("one", "shut", "two"):
            (folder / name).write_text("")
        (folder / "shut").chmod(0)
        backend = await self.started(READS_KEYBOARDS, legacy=False)
        self.assertEqual(await backend.call("look", [str(folder)]), ["one", "two"])
        await backend.stop()

    def test_one_changed_byte_is_refused(self):
        for code in (LISTS_APPS, RUNS_COMMANDS, READS_KEYBOARDS):
            data, sha = self.package(["root"], {"main.py": code})
            self.review(sha)
            self.bring_in(data, sha, "listed-%d" % len(code))
            self.assertIn(
                "administrator rights",
                self.refused(*self.package(["root"], {"main.py": code + "#"})),
            )


# A helper under Framey's own limits, which moves a folder as such plugins do: copy, then delete.
MOVES_DATA = """
import resource, shutil, sys
sys.path.insert(0, sys.argv[1])
import fy_worker
fy_worker.limit_boot()
if len(sys.argv) > 4:  # Stands in for a drive that runs full.
    resource.setrlimit(resource.RLIMIT_FSIZE, (int(sys.argv[4]),) * 2)
try:
    shutil.copytree(sys.argv[2], sys.argv[3], dirs_exist_ok=True)
    shutil.rmtree(sys.argv[2])
except (OSError, shutil.Error):
    print("failed")
"""


class MovingData(unittest.TestCase):
    """What the note of AutoFlatpaks rests on."""

    def setUp(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        self.home, self.drive = Path(made.name, "home"), Path(made.name, "drive")
        self.home.mkdir()

    def fill(self, size):
        with (self.home / "save").open("wb") as file:
            file.truncate(size)  # Empty inside, so it takes no room.

    def move(self, source, target, *room):
        words = [sys.executable, "-B", "-c", MOVES_DATA, HERE.parent, source, target, *room]
        words = [str(word) for word in words]
        done = subprocess.run(words, capture_output=True, text=True, timeout=60, check=True)
        return done.stdout.strip()

    def size(self, folder):
        return (folder / "save").stat().st_size

    def test_a_large_file_moves_whole_and_back_whole(self):
        size = (64 << 20) + 1024  # Framey once cut every file off at 64 MB.
        self.fill(size)
        self.assertEqual(self.move(self.home, self.drive), "")
        self.assertEqual((self.size(self.drive), self.home.exists()), (size, False))
        self.assertEqual(self.move(self.drive, self.home), "")
        self.assertEqual((self.size(self.home), self.drive.exists()), (size, False))

    def test_after_a_failed_move_the_same_move_again_brings_all_of_it(self):
        self.fill(5000)
        self.assertEqual(self.move(self.home, self.drive, 3000), "failed")
        self.assertEqual((self.size(self.home), self.size(self.drive)), (5000, 3000))
        self.assertEqual(self.move(self.home, self.drive), "")
        self.assertEqual(self.size(self.drive), 5000)

    def test_after_a_failed_move_moving_back_destroys_the_good_copy(self):
        self.fill(5000)
        self.move(self.home, self.drive, 3000)
        self.move(self.drive, self.home)
        self.assertEqual(self.size(self.home), 3000)


class HonestNotes(unittest.TestCase):
    """What the person reads must name what they would otherwise find out by surprise."""

    def test_each_note_names_the_limit(self):
        packages = json.loads(decky_flags.LIST.read_text(encoding="utf-8"))["packages"]
        notes = {entry["name"]: entry["note"] for entry in packages.values()}
        for name, words in (
            ("Quick Launch", "another user"),
            ("AutoFlatpaks", "fails, do the same move again before you open the app"),
            ("AutoFlatpaks", "Moving back can destroy the good copy"),
            ("Better Keyboard", "every key .* while Steam's keyboard is open"),
            ("Better Keyboard", "debug setting writes your keys into its log"),
        ):
            with self.subTest(name=name, words=words):
                self.assertRegex(notes.get(name, ""), words)

    def test_the_page_says_what_else_may_not_work(self):
        page = (decky_flags.LIST.parents[1] / "frontend/known.js").read_text(encoding="utf-8")
        self.assertRegex(page, "AutoFlatpaks .*May not repair or hold back apps")


del Twins

if __name__ == "__main__":
    unittest.main()
