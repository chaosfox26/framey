"""What a Decky plugin's flags mean here, the one that asks for administrator rights among them, and Framey's own notes.

Every package and every list in this file is made up.
"""

import hashlib
import io
import json
import os
import pwd
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from decky_runtime import importer
from decky_runtime.compat import decky_backend, decky_flags

HELPER = "class Plugin:\n    async def ping(self):\n        return True\n"


class Packages(unittest.IsolatedAsyncioTestCase):
    """Made-up packages, and a made-up list in place of Framey's own."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-decky-flags-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.list = self.base / "reviewed.json"
        swapped = patch.object(decky_flags, "LIST", self.list)
        swapped.start()
        self.addCleanup(swapped.stop)

    def package(self, flags, files=None, runnable=(), links=()):
        """Returns the made-up package and its fingerprint. `runnable` files are marked to run."""
        content = {
            "plugin.json": json.dumps({"name": "Example", "api_version": 1, "flags": flags}),
            "package.json": '{"version":"1.0.0","type":"module"}',
            "dist/index.js": "export default () => ({content: null});",
            "main.py": HELPER,
            **(files or {}),
        }
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            for name, text in content.items():
                info = zipfile.ZipInfo("example/" + name)
                info.create_system = 3
                kind = stat.S_IFLNK if name in links else stat.S_IFREG
                info.external_attr = (kind | (0o755 if name in runnable else 0o644)) << 16
                archive.writestr(info, text)
        data = raw.getvalue()
        return data, hashlib.sha256(data).hexdigest()

    def review(self, sha, **entry):
        entry = {
            "name": "Example",
            "version": "1.0.0",
            "reason": "Made up for a test.",
            "note": "Runs without administrator rights.",
            **entry,
        }
        self.list.write_text(json.dumps({"schema": 1, "packages": {sha: entry}}))

    def bring_in(self, data, sha, name="imported"):
        importer.import_plugin(data, sha, self.base / name, "decky-example")
        return self.base / name

    def refused(self, data, sha):
        """The one sentence Framey refuses with. Nothing may be left behind."""
        before = sorted(self.base.iterdir())
        report = importer.inspect_package(data, sha)
        self.assertFalse(report["eligible"])
        with self.assertRaises(importer.ImportError) as caught:
            self.bring_in(data, sha)
        self.assertEqual(sorted(self.base.iterdir()), before)
        return str(caught.exception)

    def backend(self, folder):
        state = self.base / "state"
        backend = decky_backend.DeckyBackend(
            folder / "vendor" / "decky",
            state / "config",
            state / "data",
            state / "logs",
            flag_rules=decky_flags,
        )
        self.addAsyncCleanup(backend.stop)
        return backend


class FlagTests(Packages):
    async def test_flags_that_ask_for_nothing_are_let_in_and_the_helper_starts(self):
        for index, flags in enumerate(
            ([], ["debug"], ["_root", "debug"], ["_debug"], ["global-dfl"])
        ):
            with self.subTest(flags=flags):
                backend = self.backend(self.bring_in(*self.package(flags), name=f"ok-{index}"))
                await backend.start()
                self.assertIs(await backend.call("ping", []), True)
                await backend.stop()

    async def test_flags_that_ask_for_more_are_refused_in_both_places_with_a_reason(self):
        for index, (flags, words) in enumerate(
            (
                (["_root", "teleport"], '"teleport"'),
                (["Root"], '"Root"'),
                ("root", "damaged"),
                (None, "damaged"),
                (7, "damaged"),
            )
        ):
            with self.subTest(flags=flags):
                if words != "damaged":  # The package check before this one stops those already.
                    self.assertIn(words, self.refused(*self.package(flags)))
                folder = self.bring_in(*self.package([]), name=f"later-{index}")
                changed = folder / "vendor/decky/plugin.json"
                changed.write_text(json.dumps({"name": "Example", "flags": flags}))
                with self.assertRaisesRegex(ValueError, words):
                    await self.backend(folder).start()

    def test_flags_that_are_no_list_of_words_are_refused(self):
        for flags in ("root", None, {"debug": 1}, [1], ["debug", None], [["debug"]]):
            with self.subTest(flags=flags):
                answer = decky_flags.decide(flags)
                self.assertIs(answer["allowed"], False)
                self.assertEqual(answer["code"], "bad_flags")
                self.assertTrue(answer["note"])

    def test_a_flag_with_strange_characters_is_named_in_plain_short_text(self):
        note = decky_flags.decide(["x\n\u202e" + "y" * 500])["note"]
        self.assertTrue(note.isprintable())
        self.assertLess(len(note), 160)

    async def test_the_helper_finds_the_rules_by_itself(self):
        folder = self.bring_in(*self.package(["_root"]))
        state = self.base / "alone"
        backend = decky_backend.DeckyBackend(
            folder / "vendor/decky", state / "config", state / "data", state / "logs"
        )
        self.addAsyncCleanup(backend.stop)
        await backend.start()


class RightsTests(Packages):
    async def test_a_plugin_with_the_flag_root_comes_in_and_runs_without_the_rights(self):
        for index, flags in enumerate((["root"], ["debug", "root"])):
            data, sha = self.package(flags)
            report = importer.inspect_package(data, sha)
            self.assertEqual((report["eligible"], report["note"]), (True, ""))
            folder = self.bring_in(data, sha, "asks-%d" % index)
            manifest = json.loads((folder / "plugin.json").read_text())
            self.assertEqual(manifest["decky_compat"]["administrator"], "backend")
            backend = self.backend(folder)
            await backend.start()
            self.assertIs(await backend.call("ping", []), True)
            await backend.stop()

    def test_only_exactly_this_flag_of_a_plugin_with_a_helper_asks_for_them(self):
        for flags in ([], ["_root"], ["debug"]):
            data, sha = self.package(flags)
            self.assertEqual(importer.inspect_package(data, sha)["administrator"], "", flags)
        self.assertEqual(decky_flags.right("root"), "")

    async def test_as_administrator_it_is_told_about_the_person_as_decky_loader_tells_it(self):
        """Made up here: the account is our own, and only the home folder says that it is the administrator's."""
        code = """
import os, decky, helpers
from settings import SettingsManager
class Plugin:
    async def told(self):
        named = {x: getattr(decky, x) for x in ("HOME", "USER", "DECKY_USER", "DECKY_USER_HOME", "DECKY_PLUGIN_SETTINGS_DIR")}
        assert all(os.environ[x] == value for x, value in named.items())
        return {**named, "user": helpers.get_user(), "id": helpers.get_user_id(), "kept": SettingsManager("mine").path}
"""
        folder, state = self.bring_in(*self.package(["root"], {"main.py": code})), self.base / "its"
        person = pwd.getpwuid(os.getuid())
        backend = decky_backend.DeckyBackend(
            folder / "vendor/decky",
            state / "config",
            state / "data",
            state / "logs",
            flag_rules=decky_flags,
            account=person.pw_name,
        )
        self.addAsyncCleanup(backend.stop)
        with patch.dict(os.environ, {"HOME": "/made-up-root"}):
            await backend.start()
            told = await backend.call("told", [])
            await backend.stop()
        wanted = {
            "HOME": "/made-up-root",
            "USER": "root",
            "DECKY_USER": person.pw_name,
            "DECKY_USER_HOME": person.pw_dir,
            "DECKY_PLUGIN_SETTINGS_DIR": str(state / "config"),
            "user": person.pw_name,
            "id": person.pw_uid,
            "kept": str(state / "config/mine.json"),
        }
        self.assertEqual(told, wanted)


class NotesTests(Packages):
    async def test_a_noted_package_brings_its_note_and_starts(self):
        data, sha = self.package(["root"])
        self.review(sha)
        report = importer.inspect_package(data, sha)
        self.assertEqual(report["note"], "Runs without administrator rights.")
        folder = self.bring_in(data, sha)
        manifest = json.loads((folder / "plugin.json").read_text())
        self.assertEqual(manifest["decky_compat"]["note"], report["note"])
        await self.backend(folder).start()

    def test_a_missing_or_broken_list_has_no_notes_and_refuses_nobody(self):
        data, sha = self.package(["root"])
        entry = {"schema": 1, "packages": {sha: {"note": 7}}}
        texts = (None, "", "{", "[]", '{"schema":1}', '{"schema":2,"packages":{}}', "\0" * 9)
        for text in (*texts, json.dumps(entry), json.dumps({"schema": 1, "packages": {sha: None}})):
            with self.subTest(text=text):
                self.list.unlink(missing_ok=True)
                if text is not None:
                    self.list.write_text(text)
                self.assertEqual(decky_flags.notes(), {})
                self.assertTrue(importer.inspect_package(data, sha)["eligible"])

    def test_a_noted_package_still_may_not_ask_for_something_unknown(self):
        data, sha = self.package(["root", "teleport"])
        self.review(sha)
        self.assertIn('"teleport"', self.refused(data, sha))

    def test_a_package_without_the_flag_gets_no_note(self):
        data, sha = self.package([])
        self.assertEqual(importer.inspect_package(data, sha)["note"], "")
        manifest = json.loads((self.bring_in(data, sha) / "plugin.json").read_text())
        self.assertNotIn("note", manifest["decky_compat"])


class RunnableTests(Packages):
    """Marked files and the system's scripts may run (test_decky_scripts). Framey's list hands out no such right."""

    SCRIPTS = {"assets/on.sh": "#!/bin/sh\necho on\n", "assets/off.sh": "#!./on.sh\necho off\n"}

    def mode(self, folder, name):
        return stat.S_IMODE((folder / "vendor/decky" / name).stat().st_mode)

    def test_a_file_that_may_not_run_stays_so_whatever_the_list_says(self):
        data, sha = self.package(["root"], self.SCRIPTS, runnable=["assets/on.sh"])
        self.review(sha, run=["assets/off.sh"])
        folder = self.bring_in(data, sha)
        self.assertEqual(self.mode(folder, "assets/on.sh"), 0o755)
        for name in ("assets/off.sh", "main.py", "plugin.json"):
            self.assertEqual(self.mode(folder, name) & 0o111, 0, name)

    def test_a_link_is_never_made_runnable(self):
        data, sha = self.package(
            [], {"assets/on.sh": "../../outside"}, runnable=["assets/on.sh"], links=["assets/on.sh"]
        )
        with self.assertRaisesRegex(importer.ImportError, "could not be verified"):
            importer.inspect_package(data, sha)
        # The package check above already stops links; the step that sets the right checks again.
        root, outside = self.base / "root", self.base / "outside"
        for folder in (root, outside):
            folder.mkdir()
        (outside / "on.sh").write_text("keep")
        (root / "file.sh").symlink_to(outside / "on.sh")
        (root / "folder").symlink_to(outside, target_is_directory=True)
        for name in ("file.sh", "folder/on.sh"):
            with self.subTest(name=name), self.assertRaisesRegex(importer.ImportError, "link"):
                importer.let_run(root, name)
        self.assertEqual(stat.S_IMODE((outside / "on.sh").stat().st_mode) & 0o111, 0)

    def test_an_import_that_is_cut_off_leaves_nothing(self):
        data, sha = self.package([], self.SCRIPTS, runnable=self.SCRIPTS)
        before = sorted(self.base.iterdir())
        done = []

        def stop_at_the_second(root, name):
            done.append(name)
            if len(done) == 2:
                raise KeyboardInterrupt

        with patch.object(importer, "let_run", stop_at_the_second):
            with self.assertRaises(KeyboardInterrupt):
                self.bring_in(data, sha)
        self.assertEqual(len(done), 2)
        self.assertEqual(sorted(self.base.iterdir()), before)


class OwnListTests(unittest.TestCase):
    """The list Framey ships, read as it is."""

    def test_every_entry_is_whole_and_lets_its_package_in(self):
        packages = json.loads(decky_flags.LIST.read_text(encoding="utf-8"))["packages"]
        self.assertEqual(
            {(entry["name"], entry["version"]) for entry in packages.values()},
            {
                ("TunnelDeck", "1.0.6"),
                ("WiFi Locker", "1.0.2"),
                ("Quick Launch", "1.2.1"),
                ("Better Keyboard", "0.3.4"),
                ("DeckyClocker", "1.0.0"),
            },
        )
        for sha, entry in packages.items():
            with self.subTest(name=entry["name"]):
                self.assertTrue(entry["reason"])
                answer = decky_flags.decide(["root"], sha)
                self.assertEqual(answer["code"], "administrator", answer["note"])
                self.assertEqual(answer["note"], entry["note"])
                # That it runs without rights is said by the Store (catalog-decky-known.test.js).
                self.assertTrue(answer["note"])


if __name__ == "__main__":
    unittest.main()
