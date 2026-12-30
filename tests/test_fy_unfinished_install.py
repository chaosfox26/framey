"""An App install cut off halfway never costs anyone their plugins. Runs the real startup repair."""

import asyncio
import contextlib
import fcntl
import itertools
import os
import shutil
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

SHA = "4" * 40


@contextlib.contextmanager
def app_installing():
    """Holds the App's lock, as its own script does. Raises BlockingIOError if Framey has it."""
    with open(Path(os.environ["XDG_RUNTIME_DIR"]) / "framey-app.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.aside = self.root.with_name("framey.next")

    def tree(self, folder):
        return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}

    def cut_install(self):
        """The App's own steps, up to the moment before it moves the plugins back."""
        self.loader.plugin("sample", extra={"data.txt": "mine"})
        (self.root / "store" / "kept").mkdir()
        (self.root / "store" / "kept" / "plugin.json").write_text("{}")
        self.before = {k: self.tree(self.root / k) for k in ("plugins", "store")}
        self.root.rename(self.aside)
        shutil.copytree(self.aside, self.root, ignore=shutil.ignore_patterns("plugins", "store"))
        (self.aside / ".version").write_text(SHA)

    def home_again(self):
        return all((self.root / k).is_dir() and self.tree(self.root / k) == v for k, v in self.before.items())

    def still_waiting(self):
        return all((self.aside / k).is_dir() and self.tree(self.aside / k) == v for k, v in self.before.items())


class PluginsComeHomeTests(Case):
    def test_plugins_and_store_return_after_a_cut_install(self):
        self.cut_install()
        self.fy.recover()
        self.assertTrue(self.home_again())
        self.assertEqual([m["id"] for m in self.fy.manifests()], ["sample"])
        self.assertTrue((self.aside / "framey.py").is_file())

    def test_a_public_version_without_a_file_list_is_recognised_too(self):
        self.cut_install()
        (self.aside / "core-files.txt").unlink()
        self.fy.recover()
        self.assertTrue(self.home_again())

    def test_an_empty_plugins_folder_does_not_hide_the_real_one(self):
        self.cut_install()
        (self.root / "plugins").mkdir()
        self.fy.recover()
        self.assertTrue(self.home_again())

    def test_a_second_start_finishes_what_a_cut_repair_began(self):
        self.cut_install()
        rename = os.rename

        def cut(source, target):
            if Path(source).name == "store":
                raise OSError(5, "Input/output error")
            return rename(source, target)

        with mock.patch.object(os, "rename", cut):
            self.fy.recover()
        self.assertEqual(self.tree(self.root / "plugins"), self.before["plugins"])
        self.assertEqual(self.tree(self.aside / "store"), self.before["store"])
        self.fy.recover()
        self.assertTrue(self.home_again())

    def test_each_move_is_flushed_to_disk(self):
        self.cut_install()
        flushed, fsync = [], os.fsync

        def seen(fd):
            flushed.append(Path(os.readlink("/proc/self/fd/%d" % fd)))
            return fsync(fd)

        with mock.patch.object(os, "fsync", seen):
            self.fy.recover()
        self.assertTrue(self.home_again())
        self.assertLessEqual({self.root, self.aside}, set(flushed))


class TwoOlderCopiesTests(Case):
    """An App install was cut off, and an update of Framey itself was cut off as well."""

    def setUp(self):
        super().setUp()
        self.cut_install()
        self.bak = self.root.with_name("framey.bak")
        shutil.copytree(self.aside, self.bak)
        for pid in ("sample", "another"):
            (self.bak / "plugins" / pid).mkdir(exist_ok=True)
            (self.bak / "plugins" / pid / "data.txt").write_text("from framey.bak")
        self.in_bak = {k: self.tree(self.bak / k) for k in ("plugins", "store")}

    def set_aside_last(self, folder):
        """Renames it as the App and the updater do, until the disk's clock has moved on."""
        other = self.bak if folder == self.aside else self.aside
        away = folder.with_name("moving")
        while folder.stat().st_ctime_ns <= other.stat().st_ctime_ns:
            folder.rename(away)
            away.rename(folder)

    def live(self):
        return {k: self.tree(self.root / k) if (self.root / k).is_dir() else {} for k in ("plugins", "store")}

    def test_the_copy_set_aside_last_comes_home_whichever_name_it_has(self):
        for last, want, other in (("bak", "in_bak", "aside"), ("aside", "before", "bak")):
            with self.subTest(last):
                self.setUp()
                untouched = {k: self.tree(getattr(self, other) / k) for k in ("plugins", "store")}
                self.set_aside_last(getattr(self, last))
                expected = {k: dict(v) for k, v in getattr(self, want).items()}
                if other == "bak":  # Only this copy has "another", so that one plugin comes home too.
                    for name in [n for n in untouched["plugins"] if n.startswith("another")]:
                        expected["plugins"][name] = untouched["plugins"].pop(name)
                self.fy.recover()
                self.assertEqual(self.live(), expected)
                self.fy.recover()
                self.assertEqual(self.live(), expected)
                # The rest of an older backup steps aside, or no button could use or replace it.
                kept = self.bak.with_name("framey.before-framey") if other == "bak" else self.aside
                self.assertEqual({k: self.tree(kept / k) for k in ("plugins", "store")}, untouched)

    def test_a_cut_between_the_two_moves_does_not_mix_the_copies(self):
        self.set_aside_last(self.bak)
        rename = os.rename

        def cut(source, target):
            if Path(source).name == "store":
                raise OSError(5, "Input/output error")
            return rename(source, target)

        with mock.patch.object(os, "rename", cut):
            self.fy.recover()
        self.fy.recover()
        self.assertEqual(self.live(), self.in_bak)

    def test_the_newer_plugins_leave_the_backup_so_framey_can_finish_its_update(self):
        self.set_aside_last(self.bak)
        self.fy.recover()
        self.assertEqual(asyncio.run(self.fy.loader_done(None)), {"ok": True})

    def test_when_nobody_can_tell_which_is_newer_nothing_moves_and_the_person_is_told(self):
        told = []

        async def page(plugin, name, payload):
            told.append((plugin, name, payload))

        def unreadable(_):
            raise PermissionError(13, "Permission denied")

        for name, when in {"equal": lambda _: 1, "unreadable": unreadable}.items():
            with self.subTest(name):
                self.setUp()
                told.clear()
                module = self.fy.use("fy_unfinished_install")
                with mock.patch.object(module, "set_aside_at", when):
                    self.fy.recover()
                    self.fy.recover()
                self.assertEqual(self.live(), {"plugins": {}, "store": {}})
                self.assertTrue(self.still_waiting())
                self.assertEqual({k: self.tree(self.bak / k) for k in ("plugins", "store")}, self.in_bak)
                self.assertIn("newer", self.loader.errors.getvalue())
                with mock.patch.object(self.fy, "notify_page", page), mock.patch.object(self.fy, "attached", lambda _: True):
                    for shown in (False, True, True):
                        asyncio.run(self.shown(shown))
                    self.assertEqual([t[:2] for t in told], [("_core", "notice")] * 2, "until it is read")
                    self.assertEqual(told[0][2]["duration"], 0, "too long for four seconds")
                    asyncio.run(self.fy.note_read(told[0][2]["note"]))
                    asyncio.run(self.shown(True))
                self.assertEqual(len(told), 2)
                self.assertIn("Nothing was deleted", told[0][2]["body"])

    async def shown(self, on):
        with mock.patch.object(self.fy, "send", mock.AsyncMock()), mock.patch.object(self.fy, "ui_panel_visibility", mock.AsyncMock()):
            await self.fy.panel(on)
            await asyncio.gather(*self.fy.BG)

    def test_a_backup_comes_home_alone_as_before(self):
        shutil.rmtree(self.aside)
        self.fy.recover()
        self.assertEqual(self.live(), self.in_bak)

    def test_a_foreign_folder_does_not_stop_the_backup(self):
        (self.aside / ".version").unlink()
        self.set_aside_last(self.aside)
        self.fy.recover()
        self.assertEqual(self.live(), self.in_bak)

    def test_nothing_comes_back_from_either_while_the_app_is_installing(self):
        self.set_aside_last(self.bak)
        with app_installing():
            self.fy.recover()
        self.assertTrue(self.still_waiting())
        self.assertEqual(self.tree(self.bak / "plugins"), self.in_bak["plugins"])


class RepairRunsToItsEndTests(Case):
    """recover() catches whatever heal_loader raises, so without this only the log would say it broke."""

    def leftovers(self, names):
        """A start after two cut installs may find any of these beside Framey."""
        if "plugins in place" in names:
            self.loader.plugin("live")
        if "framey.next" in names:
            self.cut_install()
        if "framey.bak" in names:
            bak = self.root.with_name("framey.bak")
            shutil.copytree(self.root, bak, ignore=shutil.ignore_patterns("plugins", "store"))
            (bak / "plugins" / "from-bak").mkdir(parents=True)
            if "framey.next" not in names and "plugins in place" not in names:
                shutil.rmtree(self.root / "plugins")
        if "framey.new" in names:
            stage = self.root.with_name("framey.new")
            stage.mkdir()
            (stage / ".framey-stage").write_bytes(b"framey-update-stage-v1\n")

    def test_it_never_raises_and_does_its_whole_job_whatever_is_left_over(self):
        kinds = ("plugins in place", "framey.next", "framey.bak", "framey.new")
        for count in range(len(kinds) + 1):
            for names in itertools.combinations(kinds, count):
                with self.subTest(names):
                    self.setUp()
                    self.leftovers(names)
                    settings = self.loader.home / ".config" / "framey" / "plugins"
                    (settings / ".drop-sample").mkdir(parents=True)
                    self.fy.heal_loader()
                    self.fy.recover()
                    self.assertNotIn("failed", self.loader.errors.getvalue())
                    self.assertFalse(self.root.with_name("framey.new").exists())
                    self.assertEqual(list(settings.iterdir()), [])
                    live = {p.name for p in (self.root / "plugins").iterdir()}
                    if "framey.next" not in names and "plugins in place" in names:
                        self.assertEqual(live, {"live", "from-bak"} if "framey.bak" in names else {"live"})
                    elif "framey.bak" in names:
                        self.assertEqual(live, {"from-bak"})
                    elif "framey.next" in names:
                        self.assertIn("sample", live)


class OrderOfRepairsTests(Case):
    """heal_loader runs before the plugin repair, agreed with its owner: it may bring back plugins that
    were themselves halfway through an update. Inside it, Framey's own files come before the plugins:
    back() refuses to work once both Framey and its backup hold plugins, so fetching them first would
    leave a damaged Framey damaged for good."""

    def test_a_damaged_framey_is_repaired_before_older_plugins_are_fetched(self):
        self.cut_install()
        bak = self.root.with_name("framey.bak")
        shutil.copytree(self.root, bak)
        (bak / "plugins" / "from-bak").mkdir(parents=True)
        # framey.next must be the newer one: with the order turned round, its plugins would win.
        while self.aside.stat().st_ctime_ns <= bak.stat().st_ctime_ns:
            self.aside.rename(self.aside.with_name("moving"))
            self.aside.with_name("moving").rename(self.aside)
        shutil.rmtree(self.root / "plugins", ignore_errors=True)
        (self.root / "fy_net.py").unlink()
        self.assertTrue(self.fy.recover(), self.loader.errors.getvalue())
        self.assertTrue((self.root / "fy_net.py").is_file())
        self.assertEqual([p.name for p in (self.root / "plugins").iterdir()], ["from-bak"])
        self.assertEqual(self.tree(self.aside / "plugins"), self.before["plugins"])

    def test_plugins_come_home_when_framey_and_its_backup_are_both_damaged(self):
        for part in ("working", "missing"):
            with self.subTest(fy_unfinished_install=part):
                self.setUp()
                self.loader.plugin("sample", extra={"data.txt": "mine"})
                before = self.tree(self.root / "plugins")
                bak = self.root.with_name("framey.bak")
                self.root.rename(bak)
                shutil.copytree(bak, self.root, ignore=shutil.ignore_patterns("plugins", "store"))
                for folder in (self.root, bak):
                    (folder / "fy_net.py").unlink()
                broken = {"fy_unfinished_install": None} if part == "missing" else {}
                self.fy.MODS.pop("fy_unfinished_install", None)
                with mock.patch.dict(sys.modules, broken):
                    self.assertFalse(self.fy.recover())
                self.assertEqual(self.tree(self.root / "plugins"), before)
                self.assertFalse((bak / "plugins").exists())

    def test_a_plugin_that_was_itself_halfway_through_an_update_works_after_one_start(self):
        self.cut_install()
        plugins = self.aside / "plugins"
        (plugins / "sample").rename(plugins / ".old-sample")
        self.fy.recover()
        self.assertEqual([m["id"] for m in self.fy.manifests()], ["sample"])
        self.assertEqual(self.tree(self.root / "plugins"), self.before["plugins"])


class BothSidesHoldPluginsTests(Case):
    """While Framey and its backup both have such a folder, Done, Update and Use previous version refuse."""

    def both(self, live, kept, damaged=False):
        """Each side gets its folders: with a plugin in them, empty, or not at all."""
        self.setUp()
        self.bak, self.kept = self.root.with_name("framey.bak"), self.root.with_name("framey.before-framey")
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns("plugins", "store"))
        for side, folders in ((self.root, live), (self.bak, kept)):
            for name in ("plugins", "store"):
                shutil.rmtree(side / name, ignore_errors=True)
                if name in folders:
                    (side / name).mkdir()
                if folders.get(name):
                    (side / name / folders[name]).mkdir()
                    (side / name / folders[name] / "data.txt").write_text(folders[name])
        if damaged:
            (self.root / "fy_net.py").unlink()
        starts = mock.patch.object(self.fy, "starts", lambda _: True)
        starts.start()
        self.addCleanup(starts.stop)

    def names(self, name="plugins"):
        return sorted(p.name for p in (self.root / name).iterdir())

    async def test_empty_folders_in_the_backup_never_block_the_buttons(self):
        for button in ("loader_done", "loader_roll"):
            with self.subTest(button):
                self.both({"plugins": "", "store": ""}, {"plugins": "", "store": ""})
                shutil.copytree(self.bak, self.aside)
                (self.aside / ".version").write_text(SHA)
                (self.aside / "plugins" / "sample").mkdir()
                self.fy.recover()
                self.assertEqual(self.names(), ["sample"])
                self.assertIsNone((await getattr(self.fy, button)(None)).get("error"))
                self.assertEqual(self.names(), ["sample"])

    async def test_an_empty_folder_on_either_side_gives_way(self):
        for live, kept in (("mine", ""), ("", "mine")):
            with self.subTest(live=live, kept=kept):
                self.both({"plugins": live}, {"plugins": kept})
                self.fy.recover()
                self.assertEqual(self.names(), ["mine"])
                self.assertEqual(await self.fy.loader_done(None), {"ok": True})

    async def test_a_damaged_framey_still_goes_back_when_only_an_empty_folder_is_in_the_way(self):
        self.both({"plugins": "mine"}, {"plugins": ""}, damaged=True)
        self.assertTrue(self.fy.recover())
        self.assertTrue((self.root / "fy_net.py").is_file())
        self.assertEqual(self.names(), ["mine"])

    async def test_a_backup_with_plugins_of_its_own_is_kept_whole_and_the_person_is_told(self):
        for damaged in (False, True):
            with self.subTest(damaged=damaged):
                self.both({"plugins": "new"}, {"plugins": "new", "store": "shelf"}, damaged)
                (self.bak / "plugins" / "new" / "data.txt").write_text("older")
                before = self.tree(self.bak)
                self.fy.recover()
                self.assertEqual((self.names(), self.names("store")), (["new"], ["shelf"]))
                kept = {k: v for k, v in before.items() if not k.startswith("store")}
                self.assertIsNone(self.fy.bak_busy())
                told = await self.told_after_a_restart()
                self.assertEqual(len(told), 1)
                self.assertIn("framey.before-framey", told[0])
                self.assertEqual(self.tree(self.kept), kept)

    async def told_after_a_restart(self):
        """What the window says when it is opened three times, the first message does not arrive, and the second is read."""
        self.fy.MODS.pop("fy_unfinished_install", None)
        sys.modules.pop("fy_unfinished_install", None)
        self.fy.recover()
        notice = mock.AsyncMock(side_effect=[OSError("the page went away"), None, None])
        with mock.patch.object(self.fy, "notify_page", notice), mock.patch.object(self.fy, "attached", lambda _: True):
            for _ in range(3):
                with contextlib.suppress(OSError):
                    await self.fy.use("fy_unfinished_install").tell(self.fy.host)
                    if notice.await_args:
                        await self.fy.note_read(notice.await_args.args[2]["note"])
        return [call.args[2]["body"] for call in notice.await_args_list[1:]]

    async def test_plugins_only_the_backup_has_come_home_first(self):
        self.both({"plugins": "just-added", "store": "shelf"}, {"plugins": "sample", "store": "shelf"})
        for name in ("just-added", ".old-sample"):
            (self.bak / "plugins" / name).mkdir()
            (self.bak / "plugins" / name / "data.txt").write_text("older")
        (self.bak / "plugins" / "linked").symlink_to("/nowhere")
        self.fy.recover()
        self.assertEqual(self.names(), ["just-added", "linked", "sample"])
        self.assertEqual((self.root / "plugins" / "just-added" / "data.txt").read_text(), "just-added")
        self.assertEqual((self.root / "plugins" / "sample" / "data.txt").read_text(), "sample")
        self.assertEqual(sorted(p.name for p in (self.kept / "plugins").iterdir()), [".old-sample", "just-added"])
        self.assertEqual((self.kept / "plugins" / "just-added" / "data.txt").read_text(), "older")

    async def test_a_backup_with_nothing_left_in_it_stays_a_backup(self):
        self.both({"plugins": "just-added"}, {"plugins": "sample"})
        self.fy.recover()
        self.assertEqual(self.names(), ["just-added", "sample"])
        self.assertFalse(self.kept.exists())
        self.assertEqual(await self.told_after_a_restart(), [])
        self.assertIsNone((await self.fy.loader_roll(None)).get("error"))
        self.assertEqual(self.names(), ["just-added", "sample"])

    async def test_nothing_moves_for_a_checkout_or_while_the_app_works(self):
        for why in ("checkout", "app"):
            with self.subTest(why):
                empty = {"store": ""} if why == "checkout" else {}
                self.both({"plugins": "new", **empty}, {"plugins": "old", **empty})
                if why == "checkout":
                    (self.bak / ".git").mkdir()
                before = self.tree(self.bak)
                with app_installing() if why == "app" else contextlib.nullcontext():
                    self.fy.recover()
                self.assertEqual(self.tree(self.bak), before)
                self.assertEqual(self.names(), ["new"])

    async def test_repair_is_a_way_on_when_this_part_is_missing(self):
        self.both({"plugins": "new"}, {"plugins": "old"})
        before = self.tree(self.bak)
        self.fy.MODS.pop("fy_unfinished_install", None)
        with mock.patch.dict(sys.modules, {"fy_unfinished_install": None}):
            self.fy.recover()
            self.fy.drop_bad_backup()
        self.assertIsNone(self.fy.bak_busy())
        self.assertEqual(self.tree(self.kept), before)


class UploadTests(Case):
    """framey.new may be the copy that should repair this Framey."""

    def setUp(self):
        super().setUp()
        self.stage = self.root.with_name("framey.new")
        self.stage.mkdir()
        (self.stage / ".framey-stage").write_bytes(b"framey-update-stage-v1\n")
        (self.stage / "framey.py").write_text("half an upload")

    def test_a_start_leaves_the_upload_alone_while_the_app_works(self):
        with app_installing():
            for _ in range(3):
                self.fy.recover()
            self.assertEqual((self.stage / "framey.py").read_text(), "half an upload")
        self.fy.recover()
        self.assertFalse(self.stage.exists())

    def test_a_start_leaves_it_alone_when_the_lock_cannot_be_checked(self):
        with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.loader.base / "missing")):
            self.fy.recover()
        self.assertTrue(self.stage.exists())

    def test_an_upload_folder_with_its_own_name_is_never_touched(self):
        own = self.root.with_name("framey.upload-a1b2c3d4")
        self.stage.rename(own)
        self.fy.recover()
        self.assertEqual((own / "framey.py").read_text(), "half an upload")

    def package(self):
        self.loader.net.archive("chaosfox26", "framey", "c" * 40, H.whole_package("framey-" + "c" * 40))
        return self.fy.install_loader("v2.0.0", "c" * 40)

    async def test_framey_does_not_update_itself_while_the_app_works(self):
        with app_installing():
            reply = await self.package()
        self.assertIn("Framey App", reply["error"])
        self.assertFalse(self.root.with_name("framey.bak").exists())
        self.assertEqual((self.stage / "framey.py").read_text(), "half an upload")

    async def test_the_app_is_kept_out_until_framey_has_updated_itself(self):
        busy = []

        def app_tries():
            try:
                with app_installing():
                    busy.append(False)
            except BlockingIOError:
                busy.append(True)

        flush = self.fy.sync_disk

        async def unpacked():
            app_tries()
            await flush()

        with mock.patch.object(self.fy, "sync_disk", unpacked):
            self.assertEqual((await self.package()).get("ok"), "framey")
        app_tries()
        # Both when the new Framey is unpacked and when it is in place, before the older copy goes.
        self.assertEqual(busy, [True, True, False])

    async def test_a_failed_update_lets_the_app_in_again(self):
        for name in ("mkdir", "write_bytes"):
            with self.subTest(name):
                with mock.patch.object(Path, name, side_effect=OSError(28, "No space left on device")):
                    self.assertIn("No space", (await self.package())["error"])
                with app_installing():
                    pass

    async def test_framey_can_update_itself_without_this_part_or_without_a_lock(self):
        for name in ("no part", "no lock"):
            with self.subTest(name):
                self.setUp()
                if name == "no part":
                    self.fy.MODS.pop("fy_unfinished_install", None)
                    change = mock.patch.dict(sys.modules, fy_unfinished_install=None)
                else:
                    change = mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.loader.base / "missing"))
                with change:
                    self.assertEqual((await self.package()).get("ok"), "framey")


class CutResetTests(Case):
    """The Reset of a plugin sets its settings aside as .reset-NAME, then deletes them as .drop-NAME."""

    def setUp(self):
        super().setUp()
        self.folder = self.loader.home / ".config" / "framey" / "plugins"
        self.loader.plugin("sample")

    def settings(self, name, text):
        (self.folder / name).mkdir(parents=True, exist_ok=True)
        (self.folder / name / "settings.json").write_text(text)

    def after_a_start(self):
        self.fy.recover()
        return self.tree(self.folder)

    def test_a_reset_cut_before_the_plugin_started_leaves_the_settings_as_they_were(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                self.settings(".reset-sample", "mine")
                shutil.rmtree(self.folder / "sample", ignore_errors=True)
                if empty:
                    (self.folder / "sample").mkdir()
                self.assertEqual(self.after_a_start(), {"sample": None, "sample/settings.json": b"mine"})

    def test_a_reset_cut_after_the_plugin_made_new_settings_is_finished(self):
        self.settings(".reset-sample", "old")
        self.settings("sample", "new")
        self.assertEqual(self.after_a_start(), {"sample": None, "sample/settings.json": b"new"})

    def test_half_deleted_settings_never_come_back(self):
        self.settings(".drop-sample", "half")
        self.assertEqual(self.after_a_start(), {})

    def test_other_folders_and_links_are_left_alone(self):
        self.settings(".reset-Not A Plugin", "mine")
        self.settings("elsewhere", "mine")
        (self.folder / ".drop-sample").symlink_to(self.folder / "elsewhere", target_is_directory=True)
        before = self.tree(self.folder)
        self.assertEqual(self.after_a_start(), before)


class NothingIsLostTests(Case):
    def test_plugins_already_in_place_are_never_replaced_or_mixed(self):
        self.cut_install()
        newer = self.root / "plugins" / "sample"
        newer.mkdir(parents=True)
        (newer / "data.txt").write_text("newer")
        self.fy.recover()
        self.assertEqual(self.tree(self.root / "plugins"), {"sample": None, "sample/data.txt": b"newer"})
        self.assertEqual(self.tree(self.aside / "plugins"), self.before["plugins"])
        self.assertIn("framey.next", self.loader.errors.getvalue())

    def test_a_folder_framey_cannot_prove_is_its_own_is_left_alone(self):
        def link(path):
            real = path.with_name("elsewhere")
            path.rename(real)
            path.symlink_to(real, target_is_directory=True)

        cases = {
            "no version": lambda: (self.aside / ".version").unlink(),
            "not a commit": lambda: (self.aside / ".version").write_text("my notes"),
            "no Framey inside": lambda: (self.aside / "framey.py").unlink(),
            "a developer's checkout": lambda: (self.aside / ".git").mkdir(),
            "a link": lambda: link(self.aside),
            "linked plugins": lambda: link(self.aside / "plugins"),
            "another user's": None,
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.setUp()
                self.cut_install()
                if change:
                    change()
                    self.fy.recover()
                else:
                    with mock.patch.object(os, "getuid", lambda: 4242):
                        self.fy.recover()
                self.assertFalse((self.root / "plugins" / "sample").exists())
                self.assertEqual(self.tree(self.aside / "plugins"), self.before["plugins"])

    def test_nothing_moves_while_the_app_is_still_installing(self):
        self.cut_install()
        with app_installing():
            self.fy.recover()
            self.assertTrue(self.still_waiting())
        self.fy.recover()
        self.assertTrue(self.home_again())

    def test_nothing_moves_when_the_app_lock_cannot_be_checked(self):
        self.cut_install()
        with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.loader.base / "missing")):
            self.fy.recover()
        self.assertTrue(self.still_waiting())

    def test_the_rest_of_the_startup_repair_runs_when_this_part_is_missing_or_broken(self):
        half = types.ModuleType("fy_unfinished_install")
        for name, module in {"missing": None, "half a file": half}.items():
            with self.subTest(name):
                self.setUp()
                self.cut_install()
                stage = self.root.with_name("framey.new")
                stage.mkdir()
                (stage / ".framey-stage").write_bytes(b"framey-update-stage-v1\n")
                (self.root.with_name("framey.bak") / "plugins" / "older").mkdir(parents=True)
                self.fy.MODS.pop("fy_unfinished_install", None)
                with mock.patch.dict(sys.modules, fy_unfinished_install=module):
                    self.fy.recover()
                self.assertTrue(self.still_waiting())
                self.assertFalse(stage.exists())  # framey.py itself holds the App's lock.
                self.assertTrue((self.root / "plugins" / "older").is_dir())

    def test_a_disk_error_leaves_everything_where_it_was(self):
        self.cut_install()
        with mock.patch.object(os, "rename", side_effect=OSError(30, "Read-only file system")):
            self.fy.recover()
        self.assertTrue(self.still_waiting())
        self.assertIn("Read-only", self.loader.errors.getvalue())

    def test_a_failed_move_is_reported_to_the_caller_in_words_a_person_can_read(self):
        self.cut_install()
        with mock.patch.object(os, "rename", side_effect=OSError(30, "Read-only file system", "/made/up/path")):
            with self.assertRaises(OSError) as raised:
                self.fy.heal_loader()
        self.assertEqual(str(raised.exception), "your plugins are still in framey.next, because moving them failed: Read-only file system")

    def test_the_simple_repair_still_uses_the_backup_when_the_lock_cannot_be_checked(self):
        self.cut_install()
        self.aside.rename(self.root.with_name("framey.bak"))
        with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.loader.base / "missing")):
            self.fy.heal_loader()
        self.assertTrue(self.home_again())


class OwnFolderBesideALinkTests(Case):
    def test_a_persons_folder_set_aside_for_a_linked_plugin_survives_every_start(self):
        target = self.loader.home / "frame-fan"
        target.mkdir()
        (target / "plugin.json").write_text('{"id": "fan", "version": "1.0.0"}')
        (self.loader.plugins / "fan").symlink_to(target, target_is_directory=True)
        for with_manifest in (True, False):
            with self.subTest(with_manifest=with_manifest):
                own = self.loader.plugins / ".old-fan"
                own.mkdir()
                (own / "notes.txt").write_text("the only copy")
                if with_manifest:
                    (own / "plugin.json").write_text('{"id": "fan", "version": "0.1.0"}')
                before = self.tree(own)
                self.fy.recover()
                self.fy.recover()
                self.assertTrue(own.is_dir())
                self.assertEqual(self.tree(own), before)
                shutil.rmtree(own)

    def test_that_folder_survives_when_the_link_is_taken_away_again(self):
        for with_manifest, place in ((True, "fan"), (False, ".old-fan")):
            with self.subTest(with_manifest=with_manifest):
                own = self.loader.plugins / ".old-fan"
                own.mkdir()
                (own / "notes.txt").write_text("the only copy")
                if with_manifest:
                    (own / "plugin.json").write_text('{"id": "fan", "version": "0.1.0"}')
                before = self.tree(own)
                self.fy.recover()
                self.fy.recover()
                self.assertTrue((self.loader.plugins / place).is_dir())
                self.assertEqual(self.tree(self.loader.plugins / place), before)
                shutil.rmtree(self.loader.plugins / place)

    def test_an_interrupted_update_never_replaces_that_folder(self):
        target = self.loader.home / "frame-fan"
        target.mkdir()
        (self.loader.plugins / "fan").symlink_to(target, target_is_directory=True)
        for name in (".old-fan", ".hold-fan"):
            folder = self.loader.plugins / name
            folder.mkdir()
            (folder / "plugin.json").write_text('{"id": "fan", "name": "Fan", "version": "0.1.0", "short": "x"}')
            (folder / "notes.txt").write_text(name)
        self.fy.recover()
        self.assertEqual((self.loader.plugins / ".old-fan" / "notes.txt").read_text(), ".old-fan")


if __name__ == "__main__":
    unittest.main()
