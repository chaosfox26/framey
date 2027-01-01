"""The two rules of fy_version_settings where the test of all ways does not look: a full drive, files that Framey may not
read, a cut in between, a plugin that was removed, and how many folders stay.

Runs the real Store, file swap, settings and start-up repair. Only the network is made up.
"""

import errno
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_version_older as O
from test_fy_version_older import FULL, STARTS, TODAY
from test_fy_versions import BROKEN, COMMITS

COMMITS.setdefault("1.3.0", "d" * 40)
# A bad update: it throws away what it does not know, once.
WIPES = """
async def startup(ctx):
    if not ctx.settings.get("mine"):
        ctx.settings.reset()
        ctx.settings.update({"a": "factory", "mine": 1})
async def call(method, arg):
    return 1
"""
# It changes its own file too, and then it does not start.
SPOILS_ALL = """
async def startup(ctx):
    ctx.settings.set("a", "spoiled")
    (ctx.dirs.config / "own.txt").write_text("spoiled")
    (ctx.dirs.config / "new.txt").write_text("new")
    raise RuntimeError("made-up fault")
async def call(method, arg):
    return 1
"""


class Case(O.Case):
    async def release(self, version, backend=STARTS, **more):
        self.pack(version, backend, **more)
        self.offer(version)
        await self.update()
        self.assertEqual(self.here(), version)

    async def begin(self, **settings):
        """1.0.0 from the Store, with settings and a file that the plugin writes by itself."""
        await self.fresh()
        await self.release("1.0.0")
        self.save(**(settings or TODAY))
        (self.config / "own.txt").write_text("mine")

    def own(self, folder=None):
        return ((folder or self.config) / "own.txt").read_text()


class OrdinaryUpdate(Case):
    async def test_one_after_another_leaves_no_folder_and_starts_it_once(self):
        await self.begin()
        starts, real = [], self.fy.reload

        async def reload(pid=None, *a, **k):
            starts.append(pid)
            return await real(pid, *a, **k)

        with mock.patch.object(self.fy, "reload", reload):
            for version in ("1.1.0", "1.2.0", "1.3.0"):
                await self.release(version)
                self.assertEqual((self.folders(), self.saved(), self.own()), ([], TODAY, "mine"))
        self.assertEqual(starts, ["lamp"] * 3)

    async def test_one_that_adds_a_setting_leaves_no_folder_either(self):
        await self.begin()
        adds = WIPES.replace("ctx.settings.reset()", "pass").replace('"a": "factory", ', "")
        await self.release("1.1.0", adds)
        self.assertEqual(self.saved(), {**TODAY, "mine": 1})
        await self.release("1.2.0")
        self.assertEqual(self.folders(), [])

    async def test_after_a_bad_one_the_next_one_gives_the_good_settings_a_folder(self):
        await self.begin()
        await self.release("1.1.0", WIPES)
        self.assertEqual((self.saved()["a"], self.folders()), ("factory", []), "they lie with 1.0.0")
        await self.release("1.2.0", WIPES)
        self.assertEqual(self.beside(), {"lamp.settings-1.0.0": TODAY})
        self.assertEqual(self.own(self.config.with_name("lamp.settings-1.0.0")), "mine")
        self.assertIn("/lamp.settings-1.0.0", await self.aside())

    async def test_a_bad_one_that_was_off_during_the_update(self):
        """It throws them away when it is turned on, long after Framey looked."""
        await self.begin()
        await self.loader.core("disable", "lamp")
        await self.release("1.1.0", WIPES)
        await self.loader.core("enable", "lamp")
        await self.fy.host.backend_check("lamp")
        self.assertEqual(self.saved()["a"], "factory")
        await self.release("1.2.0", WIPES)
        self.assertEqual(self.beside(), {"lamp.settings-1.0.0": TODAY})

    async def test_one_that_throws_them_away_later_than_at_its_start(self):
        await self.begin()
        await self.release("1.1.0")
        self.save(a="factory")
        await self.release("1.2.0")
        self.assertEqual(self.beside(), {"lamp.settings-1.0.0": TODAY})

    async def test_what_a_person_changed_leaves_no_folder(self):
        await self.begin()
        await self.release("1.1.0")
        self.save(**{**TODAY, "a": "changed by hand"})
        await self.release("1.2.0")
        self.assertEqual(self.folders(), [])

    async def test_one_that_does_not_start_puts_every_file_back(self):
        await self.begin()
        self.pack("1.1.0", SPOILS_ALL)
        self.offer("1.1.0")
        with self.assertRaises(AssertionError):
            await self.update()
        self.assertEqual((self.here(), self.saved(), self.own()), ("1.0.0", TODAY, "mine"))
        self.assertFalse((self.config / "new.txt").exists())
        self.assertEqual(self.folders(), [])


class FullDrive(Case):
    """Nothing can be copied any more. A rename needs no room."""

    def full(self):
        real = shutil.copytree

        def copytree(source, *a, **k):
            if self.config in (Path(source), *Path(source).parents) or "settings" in str(source):
                raise FULL
            return real(source, *a, **k)

        return mock.patch.object(shutil, "copytree", copytree)

    async def test_the_good_settings_get_their_folder_all_the_same(self):
        await self.begin()
        await self.release("1.1.0", WIPES)
        with self.full():
            await self.release("1.2.0", WIPES)
        self.assertEqual(self.beside(), {"lamp.settings-1.0.0": TODAY})

    async def test_removing_the_plugin_keeps_them_too(self):
        await self.begin()
        await self.release("1.1.0", WIPES)
        with self.full():
            reply = await self.loader.core("uninstall", {"id": "lamp", "purge": False})
        self.assertNotIn("error", reply)
        self.assertEqual((self.live.exists(), self.old.exists()), (False, False))
        self.assertEqual(self.beside(), {"lamp.settings-1.0.0": TODAY})

    async def test_when_even_a_rename_fails_nothing_is_deleted(self):
        await self.begin()
        await self.release("1.1.0", WIPES)
        real = Path.rename

        def rename(path, target):
            if ".settings-" in Path(target).name:
                raise OSError(errno.EIO, "made-up: the drive is broken")
            return real(path, target)

        self.pack("1.2.0", WIPES)
        self.offer("1.2.0")
        with mock.patch.object(Path, "rename", rename):
            await self.update()
            reply = await self.loader.core("uninstall", {"id": "lamp", "purge": False})
        self.assertIn("could not be kept, so nothing", reply.get("error", ""), reply)
        self.assertEqual((self.here(), self.here(self.old)), ("1.2.0", "1.1.0"))
        kept = self.old.with_name(".stage-lamp.kept") / ".framey-settings/config"
        self.assertEqual((self.own(kept), self.folders()), ("mine", []))
        await self.release("1.3.0", WIPES)
        self.assertEqual(self.beside(), {"lamp.settings-1.0.0": TODAY})


@unittest.skipIf(os.geteuid() == 0, "root may read everything")
class Closed(Case):
    """A program with administrator rights has left a file there that Framey may not read."""

    async def begin(self, **settings):
        await super().begin(**settings)
        await self.release("1.1.0")
        self.close()

    def close(self):
        path = self.config / "theirs"
        path.write_text("of administrators")
        path.chmod(0)

    def tearDown(self):
        for path in self.config.parent.rglob("theirs"):
            path.chmod(0o600)

    def closed(self):
        """Where such files are, and nothing of them is ever lost."""
        return [p.parent.name for p in self.config.parent.rglob("theirs")]

    async def test_going_back_goes_on_and_keeps_it(self):
        await self.begin()
        reply = await self.back()
        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)
        self.assertEqual((self.saved(), self.own()), (TODAY, "mine"))
        self.assertEqual(self.closed(), ["lamp.settings-1.1.0"])

    async def test_it_appears_after_going_back(self):
        await self.begin()
        await self.back()
        self.close()
        self.save(a="in the older one")
        reply = await self.back()
        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.1.0"), reply)
        self.assertIn({"a": "in the older one"}, self.everywhere())
        self.assertEqual(len(self.closed()), 2)

    async def test_an_update_goes_on(self):
        await self.begin()
        await self.release("1.2.0")
        await self.release("1.3.0")
        self.assertEqual((self.saved(), self.own()), (TODAY, "mine"))
        self.assertTrue(self.closed())

    async def test_an_update_that_does_not_start_puts_back_all_that_can_be_read(self):
        await self.begin()
        self.pack("1.2.0", SPOILS_ALL)
        self.offer("1.2.0")
        with self.assertRaises(AssertionError):
            await self.update()
        self.assertEqual((self.here(), self.saved(), self.own()), ("1.1.0", TODAY, "mine"))
        self.assertFalse((self.config / "new.txt").exists())
        self.assertEqual((self.closed(), self.folders()), (["lamp"], []))

    async def test_an_older_file_goes_on(self):
        await self.begin()
        reply = await self.from_file(self.package("1.0.0", STARTS))
        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)
        self.assertEqual(self.closed(), ["lamp.settings-1.1.0"])

    async def test_one_that_does_not_start_leaves_all_as_it_was(self):
        await self.begin()
        self.assertIn("error", await self.from_file(self.package("1.0.0", BROKEN)))
        self.assertEqual((self.here(), self.saved(), self.own()), ("1.1.0", TODAY, "mine"))
        self.assertTrue(self.closed())

    async def test_removed_and_an_older_one_goes_on(self):
        await self.begin()
        await self.loader.core("uninstall", {"id": "lamp", "purge": False})
        self.older = [self.older_row("1.0.0")]
        self.assertEqual((await self.take("1.0.0", source="stable")).get("ok"), "lamp")
        self.assertEqual((self.saved(), self.closed()), (TODAY, ["lamp.settings-1.1.0"]))

    async def test_where_it_cannot_be_kept_it_is_said_that_it_cannot_be_read(self):
        await self.begin()
        part = self.fy.use("fy_version_settings")
        with mock.patch.object(part, "_move_out", side_effect=PermissionError(13, "made-up")):
            reply = await self.back()
        self.assertEqual(reply.get("error"), part.NOT_READ, reply)
        self.assertEqual((self.here(), self.saved(), self.folders()), ("1.1.0", TODAY, []))


class Removed(Case):
    async def again(self, data):
        reply = await self.loader.core("uninstall", {"id": "lamp", "purge": False})
        self.assertNotIn("error", reply)
        return await self.from_file(data)

    async def test_the_very_same_package_again_makes_no_folder(self):
        await self.begin()
        data = self.package("1.0.0", STARTS)
        await self.from_file(data)
        for n in range(3):
            self.save(a="round %d" % n)
            before = self.folders()
            self.assertEqual((await self.again(data)).get("ok"), "lamp")
            self.assertEqual((self.saved(), self.folders()), ({"a": "round %d" % n}, before))

    async def test_very_large_settings_do_not_stand_in_the_way_of_the_same_one(self):
        await self.begin()
        data = self.package("1.0.0", STARTS)
        await self.from_file(data)
        self.save(a="since then")
        with mock.patch.object(self.fy.use("fy_version_settings"), "FAR_BYTES", 1):
            self.assertEqual((await self.again(data)).get("ok"), "lamp")
            self.assertIn("error", await self.again(self.package("1.0.0", WIPES)))
        self.assertEqual(self.saved(), {"a": "since then"})

    async def test_another_package_with_the_same_number_makes_one(self):
        await self.begin()
        await self.from_file(self.package("1.0.0", STARTS))
        self.assertEqual((await self.again(self.package("1.0.0", WIPES))).get("ok"), "lamp")
        self.assertEqual(self.saved()["a"], "factory")
        self.assertIn(TODAY, self.beside().values())

    async def test_what_is_remembered_goes_when_it_is_there_again(self):
        await self.begin()
        data = self.package("1.0.0", STARTS)
        await self.from_file(data)
        await self.loader.core("uninstall", {"id": "lamp", "purge": False})
        self.assertEqual(len(self.fy.host.module_state("lamp")["gone"]), 64)
        await self.from_file(data)
        self.assertNotIn("gone", self.fy.host.module_state("lamp"))


class TenNewest(Case):
    async def test_the_oldest_go_and_the_one_that_waits_stays(self):
        await self.begin()
        await self.release("1.1.0")
        for n in range(14):
            self.save(a="state %d" % n)
            self.assertEqual((await self.back()).get("ok"), "lamp")
        words = [x["a"] for x in self.beside().values()]
        part = self.fy.use("fy_version_settings")
        waits = part.waiting(self.fy.host, "lamp")
        self.assertEqual(len(words), part.MOST + bool(waits), words)
        for n in range(5, 14):
            self.assertIn("state %d" % n, [*words, self.saved()["a"]])
        self.assertNotIn("state 0", words)

    async def test_a_change_that_fails_deletes_none(self):
        await self.begin()
        for n in range(12):
            folder = self.config.with_name("lamp.settings-0.%d" % n)
            folder.mkdir()
            (folder / "settings.json").write_text('{"a": "old %d"}' % n)
        self.pack("1.1.0", BROKEN)
        self.offer("1.1.0")
        with self.assertRaises(AssertionError):
            await self.update()
        self.assertEqual(len(self.folders()), 12)
        await self.release("1.1.0")
        self.assertEqual(len(self.folders()), 10)
        self.assertNotIn("lamp.settings-0.0", self.folders())


if __name__ == "__main__":
    unittest.main()
