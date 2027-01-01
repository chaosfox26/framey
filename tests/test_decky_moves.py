"""Old files that a Decky plugin asks to have moved: found in the new place, never lost, never moved twice."""

import asyncio
import errno
import json
import logging
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from decky_runtime.compat import decky_backend, decky_moves

PLUGIN = """
import os
import decky
class Plugin:
    async def _migration(self):
        self.said = [getattr(decky, kind)(*sources) for kind, sources in MOVES]
    async def said_so(self):
        return self.said
"""


class Moves(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-decky-moves-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.home = self.base / "home"
        self.root = self.base / "package"
        self.home.mkdir()
        changed = patch.dict(os.environ)
        changed.start()
        self.addCleanup(changed.stop)
        self.again()
        self.log = logging.getLogger("fy-test-moves")
        self.log.propagate = False

    def again(self):
        os.environ["HOME"] = str(self.home)
        self.config = self.home / ".config/framey/plugins/example"
        self.data = self.home / ".local/share/framey/example"
        self.logs = self.home / ".local/state/framey/example"
        self.older = self.data / "older-files"

    def put(self, where, text, age=0):
        """A file, last changed so many seconds ago."""
        path = self.home / where
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        when = path.stat().st_mtime - age
        os.utime(path, (when, when))
        return path

    def plugin(self, moves, before="", **more):
        self.root.mkdir(exist_ok=True)
        manifest = {"name": "Example", "api_version": 1, "flags": []}
        (self.root / "plugin.json").write_text(json.dumps(manifest))
        source = "MOVES = %r\n" % (moves,) + textwrap.dedent(before) + PLUGIN
        (self.root / "main.py").write_text(source)
        return decky_backend.DeckyBackend(
            self.root, self.config, self.data, self.logs, logger=self.log, **more
        )

    async def start(self, moves, before=""):
        """One start and stop of the plugin. Gives what the calls answered and what the log says."""
        backend = self.plugin(moves, before)
        with self.assertLogs(self.log, "INFO") as heard:
            self.log.info("begin")
            await backend.start()
            said = await backend.call("said_so", [])
            await backend.stop()
        self.news = backend.news()
        return said, "\n".join(heard.output)

    def files(self, folder):
        return {
            str(path.relative_to(folder)): path.read_text()
            for path in sorted(folder.rglob("*"))
            if path.is_file() and path.name not in ("moves.json", "news.txt")
        }


class OrdinaryMoves(Moves):
    async def test_a_file_and_a_folder_are_in_the_new_place_and_a_copy_is_kept(self):
        one = self.put(".config/example.json", '{"a": 1}')
        self.put(".config/example/two.json", "2")
        self.put(".config/example/deep/three.json", "3")
        folder = self.home / ".config/example"
        said, log = await self.start([("migrate_settings", [str(one), str(folder)])])
        # As Decky answers: a file by its new path, a folder by the folder that its files went to.
        self.assertEqual(
            said, [{str(one): str(self.config / "example.json"), str(folder): str(self.config)}]
        )
        moved = {"example.json": '{"a": 1}', "two.json": "2", "deep/three.json": "3"}
        self.assertEqual(self.files(self.config), moved)
        self.assertEqual(
            self.files(self.older),
            {"example.json": '{"a": 1}', "example/two.json": "2", "example/deep/three.json": "3"},
        )
        self.assertFalse(one.exists() or folder.exists())
        self.assertIn("~/.local/share/framey/example/older-files", log)
        self.assertNotIn(str(self.home), log)

    async def test_the_next_start_moves_nothing_and_keeps_what_was_changed_since(self):
        old = self.put(".config/example.json", "old")
        moves = [("migrate_settings", [str(old)])]
        await self.start(moves)
        (self.config / "example.json").write_text("new")
        said, log = await self.start(moves)
        self.assertEqual(said, [{str(old): ""}])
        self.assertEqual(self.files(self.config), {"example.json": "new"})
        self.assertEqual(self.files(self.older), {"example.json": "old"})
        self.assertNotIn("moved", log)

    async def test_each_kind_goes_to_its_own_folder(self):
        for name in ("a", "b", "c"):
            self.put("homebrew/%s/file" % name, name)
        old = [str(self.home / "homebrew" / name) for name in ("a", "b", "c")]
        said, _ = await self.start(
            [
                ("migrate_logs", [old[0]]),
                ("migrate_runtime", [old[1]]),
                ("migrate_any", [str(self.data / "films"), old[2]]),
            ]
        )
        self.assertEqual((self.logs / "file").read_text(), "a")
        self.assertEqual((self.data / "file").read_text(), "b")
        self.assertEqual((self.data / "films/file").read_text(), "c")
        self.assertEqual(said[2], {old[2]: str(self.data / "films")})

    async def test_what_the_plugin_keeps_under_deckys_home_is_moved_too(self):
        old = self.put(".local/share/framey/example/decky-home/settings/example.json", "old")
        said, _ = await self.start([("migrate_settings", [str(old)])])
        self.assertEqual(said, [{str(old): str(self.config / "example.json")}])
        self.assertEqual(self.files(self.config), {"example.json": "old"})

    async def test_the_page_is_told_once_where_the_copy_is(self):
        old = self.put(".config/example.json", "old")
        await self.start([("migrate_settings", [str(old)])])
        self.assertIn("A copy is in ~/.local/share/framey/example/older-files.", self.news)
        # Nobody saw it yet, so a later start says it again, until the page has shown it.
        backend = self.plugin([])
        self.assertIn("A copy is in", backend.news())
        backend.heard()
        self.assertEqual(self.plugin([]).news(), "")
        self.assertEqual(self.files(self.older), {"example.json": "old"})

    async def test_a_copy_outside_of_the_persons_home_is_named_in_full(self):
        """Settings of an administrator's plugin are not in the person's home, so ~ would send them astray."""
        rights = self.base / "administrator"
        own = [rights / name for name in ("config", "data", "logs")]
        for folder in own:
            folder.mkdir(parents=True)
        old = self.put(".config/example/settings.json", "mine")
        mover = decky_moves.Mover(own, [self.home, rights], logging.getLogger("made-up"))
        self.assertEqual(mover.move(str(own[0]), str(old)), str(own[0] / "settings.json"))
        self.assertIn("A copy is in %s." % (own[1] / "older-files").resolve(), mover.news)


class TheSameName(Moves):
    async def test_the_newer_one_stays_and_the_other_is_kept(self):
        for name, here, there in (("a", 0, 90), ("b", 90, 0)):
            self.put(".config/framey/plugins/example/" + name, "here", age=here)
            self.put(".config/example/" + name, "there", age=there)
            with self.subTest(name=name):
                await self.start([("migrate_settings", [str(self.home / ".config/example")])])
                stays = "here" if here < there else "there"
                self.assertEqual((self.config / name).read_text(), stays)
                self.assertEqual({"here", "there"}, {stays, *self.files(self.older).values()})

    async def test_a_default_made_during_this_start_does_not_count_as_newer(self):
        old = self.put(".config/example/settings.json", '{"mine": true}', age=9999)
        before = """
            import json
            path = os.path.join(os.environ["DECKY_PLUGIN_SETTINGS_DIR"], "settings.json")
            open(path, "w").write('{"default": 1}')
        """
        await self.start(
            [("migrate_settings", [str(old.parent)])], "import os\n" + textwrap.dedent(before)
        )
        self.assertEqual(self.files(self.config), {"settings.json": '{"mine": true}'})
        self.assertIn('{"default": 1}', self.files(self.older).values())

    async def test_an_empty_file_from_an_earlier_start_does_not_count_as_newer(self):
        # Framey's version before this one made such a file, and then refused to go on.
        self.put(".config/framey/plugins/example/settings.json", "{}")
        old = self.put(".config/example/settings.json", '{"mine": true}', age=9999)
        await self.start([("migrate_settings", [str(old.parent)])])
        self.assertEqual(self.files(self.config), {"settings.json": '{"mine": true}'})

    async def test_an_empty_old_file_does_not_replace_anything(self):
        self.put(".config/framey/plugins/example/settings.json", '{"mine": true}', age=9999)
        old = self.put(".config/example/settings.json", "{}")
        await self.start([("migrate_settings", [str(old.parent)])])
        self.assertEqual(self.files(self.config), {"settings.json": '{"mine": true}'})

    async def test_frameys_own_log_stays_and_the_old_one_is_kept(self):
        old = self.put(".config/example/plugin.log", "from before")
        os.utime(old, (2**32, 2**32))
        await self.start([("migrate_logs", [str(old)])])
        self.assertEqual((self.logs / "plugin.log").read_text(), "")
        self.assertEqual(self.files(self.older), {"plugin.log": "from before"})
        self.assertFalse(old.exists())

    async def test_frameys_own_names_in_the_new_place_are_left_alone(self):
        for name in ("older-files/moves.json", "decky-home/settings/x", "mine"):
            self.put("homebrew/example/" + name, "not Framey's")
        await self.start([("migrate_runtime", [str(self.home / "homebrew/example")])])
        self.assertEqual((self.data / "mine").read_text(), "not Framey's")
        json.loads((self.older / "moves.json").read_text())
        self.assertFalse((self.data / "decky-home/settings/x").exists())
        self.assertEqual(
            (self.older / "example/older-files/moves.json").read_text(), "not Framey's"
        )

    async def test_a_folder_and_a_file_of_the_same_name_are_both_kept(self):
        self.put(".config/framey/plugins/example/x", "a file")
        self.put(".config/example/x/inside", "in a folder")
        await self.start([("migrate_settings", [str(self.home / ".config/example")])])
        self.assertEqual(self.files(self.config), {"x": "a file"})
        self.assertIn("in a folder", self.files(self.older).values())
        self.assertFalse((self.home / ".config/example").exists())


def template(folder, name, log="template.log", file="template.json"):
    """As Decky's template for new plugins has it: ~ is the home, @ is DECKY_HOME."""
    return [
        ("migrate_logs", ["~/.config/%s/%s" % (folder, log)]),
        ("migrate_settings", ["@/settings/" + file, "~/.config/" + folder]),
        ("migrate_runtime", ["@/" + name, "~/.local/share/" + folder]),
    ]


def one(file):
    return [("migrate_settings", [file])]


# Every way in which the 121 packages of Decky's store call these four on 31 December 2026. Eight more are as the first.
WAYS = {
    "decky-spy": template("decky-template", "template"),
    "Junk-Store": template("Junk-Store", "Junk-Store"),
    "simple-timer": template("decky-simple-timer", "template"),
    "Bluetooth": template("Bluetooth", "Bluetooth", "bluetooth.log", "Bluetooth.json"),
    "decky-wifi-locker": template(
        "decky-wifi-locker", "wifi-locker", "wifi-locker.log", "wifi-locker.json"
    ),
    "network-sentinel": template(
        "network-sentinel", "network-sentinel", "network-sentinel.log", "network-sentinel.json"
    ),
    "alarme": template("alarme", "alarme", "plugin.log", "alarme.json"),
    "decky-lsfg-vk": template(
        "decky-lossless-scaling-vk",
        "lossless-scaling-vk",
        "lossless-scaling-vk.log",
        "lossless-scaling-vk.json",
    ),
    "SDH-Notebook": one("@/notebook"),
    "Emuchievements": one("@/settings/emuchievements.json"),
    "decky-steamgriddb": one("@/settings/steamgriddb.json"),
    "decky-sunshine": one("@/settings/decky-sunshine.json"),
    "SDH-AnimationChanger": [
        (
            "migrate_logs",
            ["%/animation_changer.log"],
        ),  # In /tmp itself; here in a folder of the test.
        *one("~/.config/AnimationChanger/config.json"),
        ("migrate_any", ["$/animations", "~/homebrew/animations"]),
        ("migrate_any", ["$/downloads", "~/.config/AnimationChanger/downloads"]),
    ],
}


class EveryWayInDeckysStore(Moves):
    async def test_each_finds_its_old_files_in_the_new_place(self):
        for name, ways in WAYS.items():
            with self.subTest(plugin=name):
                self.home = self.base / name
                self.home.mkdir()
                self.again()
                await self.one_plugin(ways)

    def full(self, path):
        short = {"~": self.home, "@": self.data / "decky-home", "$": self.data, "%": self.base}
        return str(short[path[0]]) + path[1:]

    async def one_plugin(self, ways):
        moves = [(kind, [self.full(path) for path in paths]) for kind, paths in ways]
        texts, places = set(), {}
        for kind, paths in moves:
            goal = {"settings": self.config, "runtime": self.data, "logs": self.logs}.get(kind[8:])
            if goal is None:
                goal, paths = Path(paths[0]), paths[1:]
            for path in paths:
                file = Path(path)
                if not file.suffix:  # A folder, with something in it and below it.
                    file = file / "deep/file.json"
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("made up: " + path)
                texts.add(file.read_text())
                places[path] = str(goal / file.name if Path(path).suffix else goal)
        said, _ = await self.start(moves)
        self.assertEqual({k: v for answer in said for k, v in answer.items()}, places)
        now = {*self.files(self.config).values(), *self.files(self.data).values()}
        self.assertLessEqual(texts, now | {*self.files(self.logs).values()})
        self.assertLessEqual(texts, {*self.files(self.older).values()})
        self.assertEqual([path for path in places if os.path.lexists(path)], [])
        again, log = await self.start(moves)
        self.assertEqual({v for answer in again for v in answer.values()}, {""})
        self.assertNotIn("moved", log)


class Trouble(Moves):
    def many(self):
        for name in ("a", "b", "c", "d"):
            self.put(".config/example/" + name, name)
        return [("migrate_settings", [str(self.home / ".config/example")])]

    async def test_a_move_that_was_cut_off_is_finished_by_the_next_start(self):
        """Cut off before each change on the disk, one after the other, as when the power goes."""
        moves, step, all_of_them = self.many(), 0, {"a": "a", "b": "b", "c": "c", "d": "d"}
        default = "import os\nopen(os.path.join(os.environ['DECKY_PLUGIN_SETTINGS_DIR'], 'a'), 'w').write('default')\n"
        while True:
            step += 1
            self.many()
            usual, left = os.replace, [step]

            def cut_off(*names, left=left, usual=usual):
                left[0] -= 1
                if not left[0]:
                    raise KeyboardInterrupt
                usual(*names)

            backend = self.plugin(moves, default)
            with patch.object(decky_moves.os, "replace", cut_off):
                try:
                    await backend.start()
                except KeyboardInterrupt:
                    pass
            await backend.stop()
            there = {
                *self.files(self.config).values(),
                *self.files(self.home / ".config/example").values(),
            }
            there |= {*self.files(self.older).values()}
            self.assertLessEqual({*all_of_them}, there, "step %d" % step)
            await self.start(moves, default)
            # The default is made at every start, so what counts is that the old one won when it was moved.
            found = self.files(self.config)
            self.assertEqual({**found, "a": "a"}, all_of_them, "step %d" % step)
            self.assertFalse((self.home / ".config/example").exists(), "step %d" % step)
            if left[0] > 0:
                break
            self.home = self.base / ("home%d" % step)
            self.home.mkdir()
            self.again()
            moves = self.many()
        self.assertGreater(step, 8)

    async def test_cut_off_at_the_very_end_what_the_person_changes_later_is_no_default(self):
        old = self.put(".config/example.json", "old", age=9999)
        moves = [("migrate_settings", [str(old)])]
        backend, usual = self.plugin(moves), decky_moves.Mover._write

        def cut_off(mover, notes):
            if notes[-1]["done"]:
                raise KeyboardInterrupt
            usual(mover, notes)

        with patch.object(decky_moves.Mover, "_write", cut_off):
            with self.assertRaises(KeyboardInterrupt):
                await backend.start()
        await backend.stop()
        self.assertFalse(old.exists())
        await self.start(moves)
        await asyncio.sleep(
            0.1
        )  # So that the change is younger than the note, and older than the next start.
        self.put(".config/framey/plugins/example/example.json", "changed")
        self.put(".config/example.json", "old once more", age=9999)
        await asyncio.sleep(0.1)
        await self.start(moves)
        self.assertEqual(self.files(self.config), {"example.json": "changed"})

    async def test_a_full_drive_costs_nothing_and_loses_nothing(self):
        moves = self.many()
        self.put(".config/framey/plugins/example/a", "newer")
        self.put(".config/example/a", "older", age=99)
        with patch.object(decky_moves, "free", return_value=0):
            _, log = await self.start(moves)
        self.assertEqual(self.files(self.config), {"a": "newer", "b": "b", "c": "c", "d": "d"})
        self.assertEqual(self.files(self.older), {"example/a": "older"})
        self.assertIn("There is no copy: ", log)
        self.assertIn("There is no copy: the drive is too full.", self.news)

    async def test_too_much_for_one_start_is_moved_without_a_copy(self):
        for limit in ("MOST_BYTES", "MOST_FILES"):
            moves = self.many()
            with self.subTest(limit=limit), patch.object(decky_moves, limit, 3):
                _, log = await self.start(moves)
                self.assertEqual(len(self.files(self.config)), 4)
                self.assertEqual(self.files(self.older), {})
                self.assertIn("There is no copy: ", log)
            for path in self.config.iterdir():
                path.unlink()

    async def test_a_plugin_that_fills_its_old_place_anew_does_not_fill_the_drive(self):
        with patch.object(decky_moves, "MOST_COPIES", 2):
            for text in ("one", "two", "three", "four"):
                self.put(".config/example/" + text, text)
                await self.start([("migrate_settings", [str(self.home / ".config/example")])])
        self.assertEqual({*self.files(self.config)}, {"one", "two", "three", "four"})
        self.assertEqual({*self.files(self.older).values()}, {"one", "two"})

    async def test_folders_with_nothing_in_them_are_not_worth_a_word(self):
        (self.home / ".config/example/deep").mkdir(parents=True)
        said, log = await self.start([("migrate_settings", [str(self.home / ".config/example")])])
        self.assertEqual([*said[0].values()], [""])
        self.assertNotIn("moved", log)
        self.assertFalse(self.older.exists())

    async def test_on_another_drive_the_file_is_copied_and_then_given_up(self):
        moves, usual = self.many(), os.replace

        def across(source, target):
            if str(source).startswith(str(self.home / ".config/example")):
                raise OSError(errno.EXDEV, "another drive")
            usual(source, target)

        with patch.object(decky_moves.os, "replace", across):
            await self.start(moves)
        self.assertEqual(self.files(self.config), {"a": "a", "b": "b", "c": "c", "d": "d"})
        self.assertEqual(len(self.files(self.older)), 4)
        self.assertFalse((self.home / ".config/example").exists())

    async def test_on_another_drive_without_room_everything_stays_where_it_is(self):
        moves = self.many()
        with (
            patch.object(decky_moves, "free", return_value=0),
            patch.object(decky_moves, "same_drive", return_value=False),
        ):
            said, log = await self.start(moves)
        self.assertEqual([*said[0].values()], [""])
        self.assertEqual(len(self.files(self.home / ".config/example")), 4)
        self.assertEqual(self.files(self.config), {})
        self.assertIn("stay where they are", log)

    async def test_a_source_that_may_not_be_changed_is_taken_once_and_stays(self):
        if os.getuid() == 0:
            self.skipTest("Nothing is closed to the administrator")
        moves = self.many()
        old = self.home / ".config/example"
        old.chmod(0o555)
        self.addCleanup(lambda: old.exists() and old.chmod(0o755))
        await self.start(moves)
        self.assertEqual(len(self.files(self.config)), 4)
        self.assertEqual(len(self.files(old)), 4)
        (self.config / "a").unlink()  # The plugin has done away with it.
        said, _ = await self.start(moves)
        self.assertEqual([*said[0].values()], [""])
        self.assertFalse((self.config / "a").exists())


class NotThePlugins(Moves):
    async def test_a_folder_that_is_not_the_plugins_stays_and_the_plugin_starts(self):
        self.put(".config/framey/plugins/other/settings.json", "another plugin's")
        self.put(".local/share/Steam/config/x", "Steam's")
        self.put(".ssh/key", "made up")
        self.put("homebrew/settings/x.json", "many plugins'")
        before = {str(p): p.read_text() for p in self.base.rglob("*") if p.is_file()}
        for source in (
            self.home,
            self.base,
            self.home / ".config",
            self.home / ".config/../.config",
            self.home / ".local/share",
            self.home / ".config/framey/plugins/other",
            self.home / ".local/share/Steam/config",
            self.home / ".ssh",
            self.home / "homebrew",
            self.home / "homebrew/settings",
            self.config,
            Path("/etc/passwd"),
        ):
            self.config.mkdir(parents=True, exist_ok=True)
            with self.subTest(source=source):
                said, log = await self.start([("migrate_runtime", [str(source)])])
                self.assertEqual(said, [{str(source): ""}])
                self.assertIn("stay", log)
                for path, text in before.items():
                    self.assertEqual(Path(path).read_text(), text)
        self.assertFalse(self.older.exists())

    async def test_another_plugins_settings_stay_also_when_dot_config_is_a_link(self):
        (self.home / "dots").mkdir()
        (self.home / ".config").symlink_to("dots")
        other = self.put(".config/framey/plugins/other/settings.json", "another plugin's")
        await self.start([("migrate_settings", [str(other.parent)])])
        self.assertTrue(other.exists())

    async def test_a_target_outside_the_plugins_own_folders_gets_nothing(self):
        old = self.put(".config/example.json", "old")
        said, log = await self.start([("migrate_any", [str(self.home / "Documents"), str(old)])])
        self.assertEqual(said, [{str(old): ""}])
        self.assertEqual(old.read_text(), "old")
        self.assertFalse((self.home / "Documents").exists())
        self.assertIn("stay", log)


class Links(Moves):
    async def test_a_link_in_the_folder_is_moved_as_a_link(self):
        film = self.put("Videos/film", "large")
        self.put(".config/example/a", "a")
        (self.home / ".config/example/film").symlink_to(film)
        (self.home / ".config/example/gone").symlink_to(self.home / "nowhere")
        await self.start([("migrate_settings", [str(self.home / ".config/example")])])
        self.assertEqual(os.readlink(self.config / "film"), str(film))
        self.assertTrue((self.config / "gone").is_symlink())
        self.assertTrue((self.older / "example/film").is_symlink())
        self.assertEqual(film.read_text(), "large")

    async def test_a_link_in_the_new_place_is_never_written_through(self):
        theirs = self.put("Documents/a", "mine")
        self.config.mkdir(parents=True)
        (self.config / "deep").symlink_to(theirs.parent, target_is_directory=True)
        self.put(".config/example/deep/a", "old")
        await self.start([("migrate_settings", [str(self.home / ".config/example")])])
        self.assertEqual(self.files(theirs.parent), {"a": "mine"})
        self.assertIn("old", self.files(self.older).values())

    async def test_a_source_that_is_a_link_leaves_what_it_leads_to(self):
        theirs = self.put("Documents/mine/a", "a").parent
        link = self.home / ".config/example"
        link.parent.mkdir()
        link.symlink_to(theirs, target_is_directory=True)
        one = self.home / ".config/example.json"
        one.symlink_to(theirs / "a")
        said, _ = await self.start([("migrate_settings", [str(link), str(one)])])
        self.assertEqual([*said[0].values()], [str(self.config), str(self.config / "example.json")])
        self.assertEqual(self.files(self.config), {"a": "a", "example.json": "a"})
        self.assertFalse((self.config / "example.json").is_symlink())
        self.assertEqual(self.files(theirs), {"a": "a"})
        self.assertFalse(link.is_symlink() or one.is_symlink())
        self.assertEqual(len([p for p in self.older.iterdir() if p.is_symlink()]), 2)

    async def test_a_link_to_nothing_is_nothing_to_move(self):
        link = self.home / ".config"
        link.mkdir()
        (link / "example").symlink_to(self.home / "nowhere")
        said, _ = await self.start([("migrate_settings", [str(link / "example")])])
        self.assertEqual([*said[0].values()], [""])
        self.assertTrue((link / "example").is_symlink())


if __name__ == "__main__":
    unittest.main()
