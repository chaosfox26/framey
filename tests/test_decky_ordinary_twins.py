"""Made-up twins of helpers that need no administrator rights.

One keeps its settings in Decky's own settings folder, one starts scripts of its own, and one
asks at its start for files from older versions to be moved.
Only that outline comes from the real plugins; no code of theirs is used, and none was run.
"""

import json
import os
import stat
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from test_decky_flags import Packages

KEEPS_SETTINGS = """
import os
from pathlib import Path
from settings import SettingsManager
folder = os.path.join(str(Path.home()), "homebrew")
class Plugin:
    store = SettingsManager("example", os.path.join(folder, "settings"))
    async def save(self, value):
        self.store.setSetting("value", value)
    async def load(self):
        return self.store.getSetting("value", "nothing")
    async def user(self):
        return os.getuid()
    async def open(self, where):
        SettingsManager("example", where)
"""
STARTS_SCRIPTS = """
import os, subprocess
import decky
class Plugin:
    async def run(self, name):
        path = os.path.join(decky.DECKY_PLUGIN_DIR, name)
        return subprocess.run([path], capture_output=True, text=True).stdout.strip()
"""
MOVES_OLD_FILES = """
import os
import decky_plugin
class Plugin:
    moved = None
    async def _migration(self):
        target = os.path.join(decky_plugin.DECKY_PLUGIN_RUNTIME_DIR, "pictures")
        old = os.path.expanduser("~/homebrew/pictures")
        decky_plugin.migrate_logs(os.path.expanduser("~/example.log"))
        self.moved = decky_plugin.migrate_any(target, old, old + "-2")
    async def answer(self):
        return self.moved
    async def ask(self, *given):
        return decky_plugin.migrate_any(*given)
"""
MARKS_ITS_SCRIPT = (
    STARTS_SCRIPTS
    + """
    async def _migration(self):
        os.chmod(os.path.join(decky.DECKY_PLUGIN_DIR, "assets", "on.sh"), 0o755)
"""
)
SCRIPT = "#!/bin/sh\necho done\n"
# The system can start it, but Framey does not mark it: its first line could name any program.
UNUSUAL = "#!/usr/bin/env -S sh\necho done\n"


class Twins(Packages):
    def setUp(self):
        super().setUp()
        self.home = self.base / "home"
        self.home.mkdir()
        before = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        self.addCleanup(
            lambda: os.environ.pop("HOME") if before is None else os.environ.update(HOME=before)
        )

    def listed(self, files, runnable=(), **entry):
        data, sha = self.package(["root"], files, runnable=runnable)
        self.review(sha, **entry)
        return self.bring_in(data, sha)

    def tree(self, folder):
        """Everything in a folder, with what each file holds and when it last changed."""
        return {
            str(path): (path.lstat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
            for path in [folder, *folder.rglob("*")]
        }


class SettingsTwinTests(Twins):
    async def test_settings_in_deckys_folder_are_kept_in_framey_instead(self):
        folder = self.listed({"main.py": KEEPS_SETTINGS})
        backend = self.backend(folder)
        await backend.start()
        self.assertEqual(await backend.call("load", []), "nothing")
        self.assertNotEqual(await backend.call("user", []), 0)
        await backend.call("save", ["kept"])
        await backend.stop()
        self.assertFalse((self.home / "homebrew").exists())
        again = self.backend(folder)
        await again.start()
        self.assertEqual(await again.call("load", []), "kept")
        saved = json.loads((self.base / "state/config/example.json").read_text())
        self.assertEqual(saved, {"value": "kept"})

    async def test_a_real_decky_folder_stays_exactly_as_it_was(self):
        theirs = self.home / "homebrew/settings"
        theirs.mkdir(parents=True)
        (theirs / "example.json").write_text('{"value": "from Decky"}')
        before = self.tree(self.home)
        backend = self.backend(self.listed({"main.py": KEEPS_SETTINGS}))
        await backend.start()
        self.assertEqual(await backend.call("load", []), "nothing")
        await backend.call("save", ["ours"])
        self.assertEqual(self.tree(self.home), before)

    async def test_every_other_folder_stays_refused(self):
        theirs = self.home / "homebrew/settings"
        (theirs / "inside").mkdir(parents=True)
        (self.home / "alias").symlink_to(self.home / "homebrew", target_is_directory=True)
        (self.home / "direct").symlink_to(theirs, target_is_directory=True)
        backend = self.backend(self.listed({"main.py": KEEPS_SETTINGS}))
        await backend.start()
        before = self.tree(self.home)
        for where in (
            theirs / "inside",
            theirs.parent,
            f"{theirs}/../settings",
            f"{theirs}/inside/..",
            self.home / "alias/settings",
            self.home / "direct",
            self.base / "other/homebrew/settings",
            "homebrew/settings",
        ):
            with self.subTest(where=str(where)), self.assertRaises(ValueError):
                await backend.call("open", [str(where)])
        self.assertEqual(self.tree(self.home), before)

    async def test_a_decky_settings_folder_that_is_a_link_stays_refused(self):
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        (self.home / "homebrew").mkdir()
        (self.home / "homebrew/settings").symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaises(ValueError):
            await self.backend(self.listed({"main.py": KEEPS_SETTINGS})).start()
        self.assertEqual(list(elsewhere.iterdir()), [])


class ScriptTwinTests(Twins):
    FILES = {"main.py": STARTS_SCRIPTS, "assets/on.sh": SCRIPT}

    async def started(self, folder):
        backend = self.backend(folder)
        await backend.start()
        return backend

    async def test_a_script_the_package_marks_can_be_started(self):
        backend = await self.started(self.listed(self.FILES, runnable=["assets/on.sh"]))
        self.assertEqual(await backend.call("run", ["assets/on.sh"]), "done")

    async def test_a_helper_that_marks_its_own_script_at_its_start_can_start_it(self):
        folder = self.listed({"main.py": MARKS_ITS_SCRIPT, "assets/on.sh": UNUSUAL})
        script = folder / "vendor/decky/assets/on.sh"
        self.assertEqual(stat.S_IMODE(script.stat().st_mode) & 0o111, 0, "not by the import")
        backend = await self.started(folder)
        self.assertEqual(await backend.call("run", ["assets/on.sh"]), "done")

    async def test_an_unmarked_script_of_the_system_can_be_started_and_an_unusual_one_cannot(self):
        backend = await self.started(self.listed({**self.FILES, "assets/other.sh": UNUSUAL}))
        self.assertEqual(await backend.call("run", ["assets/on.sh"]), "done")
        with self.assertRaises(PermissionError):
            await backend.call("run", ["assets/other.sh"])

    async def test_a_script_replaced_or_added_later_gets_nothing_from_framey(self):
        folder = self.listed(self.FILES, runnable=["assets/on.sh"])
        assets = folder / "vendor/decky/assets"
        (assets / "on.sh").unlink()
        for name in ("on.sh", "new.sh"):
            (assets / name).write_text(SCRIPT)
        backend = await self.started(folder)
        for name in ("assets/on.sh", "assets/new.sh"):
            with self.subTest(name=name):
                with self.assertRaises(PermissionError):
                    await backend.call("run", [name])
                mode = (folder / "vendor/decky" / name).stat().st_mode
                self.assertEqual(stat.S_IMODE(mode) & 0o111, 0)


class OldFilesTwinTests(Twins):
    def helper(self):
        return self.backend(self.bring_in(*self.package([], {"main.py": MOVES_OLD_FILES})))

    async def test_a_helper_that_moves_old_files_starts_when_there_are_none(self):
        backend = self.helper()
        await backend.start()
        old = str(self.home / "homebrew/pictures")
        self.assertEqual(await backend.call("answer", []), {old: "", old + "-2": ""})
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse((self.base / "state/data/pictures").exists())

    async def test_old_files_that_are_there_are_moved_and_the_helper_starts(self):
        old = self.home / "homebrew/pictures"
        old.mkdir(parents=True)
        (old / "one.txt").write_text("made up")
        backend, state = self.helper(), self.base / "state/data"
        await backend.start()
        new = str(state / "pictures")
        self.assertEqual(await backend.call("answer", []), {str(old): new, str(old) + "-2": ""})
        for folder in (state / "pictures", state / "older-files/pictures"):
            self.assertEqual((folder / "one.txt").read_text(), "made up")
        self.assertFalse(old.exists())

    async def test_a_target_or_a_source_that_is_no_path_is_refused(self):
        backend = self.helper()
        await backend.start()
        for given, error in (
            ([], TypeError),
            ([None, "/made/up"], TypeError),
            (["", "/made/up"], ValueError),
            (["/made/up", 7], TypeError),
            (["/made/up", ""], ValueError),
        ):
            with self.subTest(given=given), self.assertRaises(error):
                await backend.call("ask", given)


if __name__ == "__main__":
    unittest.main()
