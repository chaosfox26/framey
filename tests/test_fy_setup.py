"""Unusual setups: plugins in another folder, and how much is written to the logs. A wrong value never stops Framey."""

import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from test_fy_integration_update import Base

import fy_backend_process
import fy_catalog_install
import fy_store
from fy_catalog_format import CatalogError

LEVEL = "FRAMEY_LOG_LEVEL"


class SetupTests(Base):
    def setUp(self):
        super().setUp()
        clean = mock.patch.dict(os.environ)
        clean.start()
        self.addCleanup(clean.stop)
        os.environ.pop(LEVEL, None)

    def write(self, loader, text):
        file = loader.fy.CONF.parent / "loader.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text if isinstance(text, str) else json.dumps(text))

    async def told(self, loader):
        loader.fy.read_setup()
        return (await loader.core("status")).get("setup", [])

    def elsewhere(self, loader):
        """The whole plugins folder on another disk, with a link in its usual place."""
        disk = pathlib.Path(tempfile.mkdtemp(dir=loader.root.parent)) / "my-plugins"
        (loader.root / "plugins").rename(disk)
        (loader.root / "plugins").symlink_to(disk)
        return disk

    async def test_nothing_is_said_about_a_usual_setup(self):
        loader = await self.start()
        self.assertEqual(await self.told(loader), [])
        self.write(loader, {"log_level": "warning", "channel": "stable"})
        self.assertEqual(await self.told(loader), [])
        self.assertEqual(os.environ[LEVEL], "warning")

    async def test_a_wrong_log_level_is_named_and_the_usual_one_is_used(self):
        loader = await self.start()
        for wrong in ("loud", 7, None, ["error"], {"a": 1}):
            self.write(loader, {"log_level": wrong})
            [told] = await self.told(loader)
            self.assertEqual(told["key"], "log_level")
            self.assertIn("debug, info, warning or error", told["text"])
            self.assertNotIn(LEVEL, os.environ)

    async def test_a_loader_json_that_cannot_be_read_is_named(self):
        loader = await self.start()
        for wrong in ('{"log_level": "error",}', "[]", "x" * 5000):
            self.write(loader, wrong)
            self.assertEqual([one["key"] for one in await self.told(loader)], ["file"], wrong[:30])

    async def test_a_lost_plugins_folder_is_named_and_framey_goes_on(self):
        loader = await self.start()
        disk = self.elsewhere(loader)
        self.assertEqual(await self.told(loader), [])
        disk.rename(disk.with_name("away"))
        [told] = await self.told(loader)
        self.assertEqual(told["key"], "folder")
        self.assertIn("my-plugins", told["text"])
        self.assertEqual(await loader.core("list"), [])

    async def test_an_update_leaves_the_link_and_the_plugins_where_they_are(self):
        for lost in (False, True):
            with self.subTest(lost=lost):
                loader = await self.start()
                loader.plugin("lamp")
                disk = self.elsewhere(loader)
                if lost:
                    disk = disk.rename(disk.with_name("away"))
                sha = "b" * 40
                loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": "v2.0.0", "body": "", "assets": []})
                loader.net.commit("chaosfox26", "framey", "v2.0.0", sha)
                loader.net.archive("chaosfox26", "framey", sha, H.mkzip(H.full_tree(), top="framey-" + sha))
                self.assertEqual((await loader.core("loader_update")).get("ok"), "framey")
                self.assertTrue((loader.root / "plugins").is_symlink())
                self.assertTrue((disk / "lamp" / "plugin.json").is_file())
                self.assertFalse(os.path.lexists(loader.fy.sib(".bak") / "plugins"))

    def offer(self, loader):
        sha = "b" * 40
        loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": "v2.0.0", "body": "", "assets": []})
        loader.net.commit("chaosfox26", "framey", "v2.0.0", sha)
        loader.net.archive("chaosfox26", "framey", sha, H.mkzip(H.full_tree(), top="framey-" + sha))

    async def updated(self, loader):
        self.offer(loader)
        self.assertEqual((await loader.core("loader_update")).get("ok"), "framey")
        loader.fy.RESTART_AT = None  # Framey has restarted by now.

    def inside(self, loader, whole=True, relative=False):
        """Plugins that are really in Framey's own folder, which an update replaces and later deletes."""
        loader.plugin("lamp")
        plugins = loader.root / "plugins"
        link, real = (plugins, loader.root / "my-plugins") if whole else (plugins / "lamp", loader.root / "my-lamp")
        link.rename(real)
        link.symlink_to(os.path.relpath(real, link.parent) if relative else real)
        return real

    async def test_nothing_replaces_or_deletes_framey_while_plugins_are_inside_its_own_folder(self):
        for whole, relative in ((True, False), (True, True), (False, False)):
            with self.subTest(whole=whole, relative=relative):
                loader = await self.start()
                await self.updated(loader)
                real = self.inside(loader, whole, relative)
                for method, arg in (
                    ("loader_update", None),
                    ("loader_update", {"repair": True}),
                    ("loader_roll", None),
                    ("loader_done", None),
                ):
                    self.assertIn("Framey's own folder", (await loader.core(method, arg)).get("error", ""), method)
                self.assertIn("own folder", (await loader.fy.install_loader("v2.0.0", "c" * 40)).get("error", ""))
                self.assertTrue(real.is_dir())
                self.assertEqual([one["key"] for one in await self.told(loader)], ["inside"])

    async def test_plugins_that_an_app_left_in_the_previous_copy_are_not_deleted(self):
        loader = await self.start()
        await self.updated(loader)
        real = self.inside(loader)
        there = loader.fy.sib(".bak") / real.name
        real.rename(there)
        self.assertIn("Framey's own folder", (await loader.core("loader_done")).get("error", ""))
        loader.fy.recover()
        self.assertTrue((there / "lamp" / "plugin.json").is_file())

    async def test_a_repair_at_the_start_keeps_the_copy_that_has_the_plugins(self):
        loader = await self.start()
        await self.updated(loader)
        self.inside(loader)
        (loader.root / "framey.py").write_text("")
        for _ in range(2):
            loader.fy.recover()
            self.assertEqual(len(list(loader.root.parent.rglob("lamp/plugin.json"))), 1)
        self.assertTrue(loader.fy.loader_ok(loader.root))
        [told] = await self.told(loader)
        self.assertEqual(told["key"], "inside")
        self.assertIn("framey.before-framey/my-plugins", told["text"])

    async def test_links_to_other_places_and_inside_the_plugins_folder_are_fine(self):
        loader = await self.start()
        loader.plugin("lamp")
        plugins = loader.root / "plugins"
        (plugins / "lamp").rename(plugins / "real-lamp")
        (plugins / "lamp").symlink_to("real-lamp")
        (plugins / "round").symlink_to("round")
        for name in ("framey-plugins", "framey.mine"):
            loader.root.with_name(name).mkdir()
            (plugins / name[7:]).symlink_to(loader.root.with_name(name))
        self.assertEqual(await self.told(loader), [])
        await self.updated(loader)

    @unittest.skipUnless(os.getuid(), "an administrator may read everything")
    async def test_what_may_not_be_read_is_named(self):
        loader = await self.start()
        disk = self.elsewhere(loader)
        disk.chmod(0)
        self.addCleanup(disk.chmod, 0o755)
        [told] = await self.told(loader)
        self.assertEqual(told["key"], "folder")
        self.assertIn("may not read", told["text"])
        self.write(loader, {"log_level": "error"})
        (loader.fy.CONF.parent / "loader.json").chmod(0)
        told = await self.told(loader)
        self.assertEqual([one["key"] for one in told], ["file", "folder"])
        self.assertIn("may not read", told[0]["text"])

    async def test_an_install_from_the_store_names_the_lost_disk(self):
        loader = await self.start()
        disk = self.elsewhere(loader)
        disk.rename(disk.with_name("away"))
        with self.assertRaises(CatalogError) as caught:
            fy_catalog_install.work_folder(loader.fy)
        self.assertIn("not there now", caught.exception.message)


class LevelTests(unittest.TestCase):
    def lines(self, level):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ):
            os.environ.pop(LEVEL, None)
            if level is not None:
                os.environ[LEVEL] = level
            log = fy_store.Log("lamp", folder)
            for name in ("debug", "info", "warning", "error"):
                getattr(log, name)(name)
            return [line.split()[1].lower() for line in (pathlib.Path(folder) / "plugin.log").read_text().splitlines()]

    def test_a_level_leaves_out_what_is_below_it(self):
        self.assertEqual(self.lines(None), ["debug", "info", "warning", "error"])
        self.assertEqual(self.lines("warning"), ["warning", "error"])
        self.assertEqual(self.lines("ERROR"), ["error"])

    def test_an_odd_level_leaves_out_nothing(self):
        for odd in ("", "loud", "1"):
            self.assertEqual(len(self.lines(odd)), 4)

    def test_programs_of_plugins_hear_the_level_too(self):
        self.assertIn(LEVEL, fy_backend_process.ENV_KEEP)
