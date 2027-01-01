"""Settings are never thrown away: today's have to make room when an older version comes, on every way that follows.

Runs the real Store, file swap, settings and start-up repair. Only the network is made up.
"""

import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import jharness as H
import test_fy_versions as V
from test_fy_versions import BROKEN, COMMITS, PICKY, STARTS

NOW = "two-months-of-work"
THEN = "lamp.settings-1.0.0"  # What the older version ran with. It has a folder once those of now are back.


class Cut(BaseException):
    """Framey ends here, as with a power cut."""


class Case(V.VersionCase):
    updated = V.BackTests.updated
    back = V.BackTests.back
    listed_row = V.BackTests.listed_row

    async def went_back(self, then=STARTS):
        """1.1.0 was in use for two months, and now 1.0.0 is back with its settings from then."""
        await self.updated(STARTS, then, before={"a": "then"}, data_version=2)
        self.save(a=NOW)
        reply = await self.back()
        self.assertEqual((reply.get("version"), reply["settings"]), ("1.0.0", True), reply)
        self.assertEqual(self.saved(), {"a": "then"})

    async def let_it_update(self):
        await self.loader.core("mod_freeze", {"id": "lamp", "frozen": False})

    def folders(self):
        """The folders beside the plugin's settings that hold some of its settings."""
        return sorted(p.name for p in self.config.parent.iterdir() if p.name != "lamp")

    async def aside(self):
        return (await self.listed_row()).get("aside")

    async def stays_aside(self, version, settings=None):
        """The plugin has other settings now, and its page names the folder with today's."""
        self.assertEqual((self.here(), self.saved()), (version, settings or {"a": "then"}))
        self.assertIn("~/.config/framey/plugins/lamp.settings-1.", await self.aside())
        found = self.config.parent / "lamp.settings-1.1.0/settings.json"
        self.assertEqual(json.loads(found.read_text()), {"a": NOW})


class EveryWay(Case):
    async def test_let_it_update_brings_them_back_with_the_same_version(self):
        await self.went_back()
        await self.let_it_update()
        await self.update()
        self.assertEqual((self.here(), self.saved()), ("1.1.0", {"a": NOW}))
        self.assertEqual(self.folders(), [THEN])

    async def test_a_newer_version_has_them_before_its_first_start(self):
        await self.went_back()
        await self.let_it_update()
        self.pack("1.2.0", PICKY.replace('"mode", "old"', '"a"') % ([NOW],), data_version=2)
        self.offer("1.2.0")
        await self.update()
        self.assertEqual((self.here(), self.here(self.old)), ("1.2.0", "1.0.0"))
        self.assertEqual((self.saved(), self.folders()), ({"a": NOW}, [THEN]))

    async def test_an_update_that_does_not_start_leaves_all_as_it_was(self):
        await self.went_back()
        await self.let_it_update()
        self.pack("1.2.0", BROKEN)
        self.offer("1.2.0")
        with self.assertRaises(AssertionError):
            await self.update()
        self.assertEqual((self.here(), self.here(self.old)), ("1.0.0", "1.1.0"))
        self.assertEqual((self.saved(), await self.aside()), ({"a": "then"}, ""))
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual((self.saved(), self.folders()), ({"a": NOW}, [THEN]))

    async def test_update_all_does_it_too(self):
        await self.went_back()
        await self.let_it_update()
        reply = await self.loader.core("batch_apply", {"ids": ["lamp"]})
        self.assertEqual(reply.get("ok"), 1, reply)
        self.assertEqual((self.here(), self.saved()), ("1.1.0", {"a": NOW}))

    async def test_choosing_the_newest_one_on_the_page_does_it_too(self):
        await self.went_back()
        self.pack("1.2.0", STARTS)
        self.offer("1.2.0")
        await self.loader.core("catalog_details", {"id": "lamp", "refresh": True})
        self.assertEqual((await self.take("1.2.0")).get("ok"), "lamp")
        self.assertEqual((self.here(), self.saved()), ("1.2.0", {"a": NOW}))

    async def test_somebodys_own_list_does_it_too(self):
        where = {"source": "custom", "url": V.OWN}
        self.pack("1.0.0", STARTS)
        self.offer("1.0.0")
        await self.update(**where)
        self.save(a="then")
        self.pack("1.1.0", STARTS, data_version=2)
        self.offer("1.1.0")
        await self.update(**where)
        self.save(a=NOW)
        self.assertEqual((await self.back())["settings"], True)
        await self.let_it_update()
        await self.update(**where)
        self.assertEqual((self.here(), self.saved(), self.folders()), ("1.1.0", {"a": NOW}, [THEN]))

    async def test_an_update_of_framey_itself_changes_nothing_about_them(self):
        await self.went_back()
        self.fy.recover()
        self.assertEqual((self.here(), self.here(self.old)), ("1.0.0", "1.1.0"))
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual(self.saved(), {"a": NOW})

    async def test_keep_leaves_them_in_their_folder(self):
        await self.went_back()
        self.assertEqual(await self.loader.core("finish", "lamp"), {"ok": "lamp"})
        await self.stays_aside("1.0.0")
        # Whoever kept the older one goes on with its settings, also in a later version.
        await self.let_it_update()
        await self.update()
        await self.stays_aside("1.1.0")

    async def test_going_back_in_plugin_tools_leaves_them_in_their_folder(self):
        await self.went_back()
        self.assertEqual(await self.loader.core("rollback", "lamp"), {"ok": "lamp"})
        await self.stays_aside("1.1.0")

    async def test_a_version_between_the_two_leaves_them_in_their_folder(self):
        await self.went_back()
        self.pack("0.9.0", STARTS)
        self.older = [self.older_row("0.9.0")]
        self.assertEqual((await self.take("0.9.0")).get("ok"), "lamp")
        await self.stays_aside("0.9.0")

    async def test_the_same_version_put_back_clean_changes_nothing_about_them(self):
        await self.went_back()
        self.older = [self.older_row("1.0.0")]
        self.assertEqual((await self.take("1.0.0")).get("ok"), "lamp")
        self.assertEqual((self.here(self.old), await self.aside()), ("1.1.0", ""))
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual(self.saved(), {"a": NOW})

    async def test_a_file_brings_them_back_like_an_update(self):
        downloads = Path(self.fy.HOME) / "Downloads"
        downloads.mkdir()
        meta = {"id": "lamp", "name": "Desk Lamp", "version": "1.1.0", "data_version": 2}
        files = {"plugin.json": json.dumps(meta), "main.js": "1", "backend.py": STARTS}
        (downloads / "lamp.zip").write_bytes(H.mkzip(files))
        await self.went_back()
        await self.let_it_update()
        arg = {"place": "downloads", "path": "lamp.zip"}
        seen = await self.loader.core("file_look", arg)
        more = {"identity": seen["identity"], "confirm": True}
        reply = await self.loader.core("file_install", {**arg, **more})
        self.assertEqual(reply.get("ok"), "lamp", reply)
        self.assertEqual((self.here(), self.saved()), ("1.1.0", {"a": NOW}))

    async def test_a_link_to_a_file_and_the_local_store_leave_them_in_their_folder(self):
        """Neither keeps a version from before, so there is nothing to undo with."""
        meta = {"id": "lamp", "name": "Desk Lamp", "version": "1.1.0", "data_version": 2}
        files = {"plugin.json": json.dumps(meta), "main.js": "1", "backend.py": STARTS}
        await self.went_back()
        self.assertEqual(await self.fy.install_zip(H.mkzip(files)), {"ok": "lamp"})
        await self.stays_aside("1.1.0")
        shutil.copytree(self.live, self.loader.root / "store/lamp")
        self.assertEqual(await self.loader.core("add", "lamp"), {"ok": "lamp"})
        await self.stays_aside("1.1.0")

    async def test_an_older_framey_that_does_not_know_the_note_cannot_take_them_along(self):
        await self.went_back()
        shutil.rmtree(self.old)
        self.fy.recover()
        await self.stays_aside("1.0.0")

    async def test_removing_the_plugin(self):
        for purge in (False, True):
            with self.subTest(purge=purge):
                await self.went_back()
                await self.loader.core("finish", "lamp")
                await self.loader.core("uninstall", {"id": "lamp", "purge": purge})
                left = [p for p in self.loader.base.rglob("*") if p.is_file()]
                left = [p for p in left if NOW.encode() in p.read_bytes()]
                self.assertEqual(len(left), 0 if purge else 1, left)
                self.assertEqual(self.config.exists(), not purge)


class Forward(Case):
    async def test_many_small_files_are_no_reason_to_lose_them(self):
        await self.went_back()
        (self.config / "cache").mkdir()
        for n in range(401):
            (self.config / "cache" / str(n)).write_text("x")
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual((self.here(), self.saved()), ("1.1.0", {"a": NOW}))
        self.assertEqual(self.folders(), ["lamp.settings-1.0.0"], "they were made there")
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual(self.saved(), {"a": "then"})
        self.assertEqual(len(list((self.config / "cache").iterdir())), 401)

    async def test_it_stops_when_those_of_now_cannot_be_copied(self):
        await self.went_back()
        full = mock.patch.object(shutil, "copytree", side_effect=OSError(28, "made-up: full"))
        with full:
            reply = await self.back()
        self.assertIn("could not be copied", reply.get("error", ""), reply)
        self.assertEqual((self.here(), self.here(self.old)), ("1.0.0", "1.1.0"))
        self.assertEqual(self.saved(), {"a": "then"})
        self.assertIn("lamp", self.fy.host.supervisor.status(), "its program runs again")
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual(self.saved(), {"a": NOW})

    async def test_an_update_that_cannot_copy_goes_in_and_leaves_them_in_their_folder(self):
        await self.went_back()
        await self.let_it_update()
        real = shutil.copytree

        def full(source, target, *a, **k):
            if str(source).startswith(str(self.config.parent)):
                raise OSError(28, "made-up: full")
            return real(source, target, *a, **k)

        with mock.patch.object(shutil, "copytree", full):
            await self.update()
        await self.stays_aside("1.1.0")

    async def test_what_was_changed_in_the_older_version_is_not_lost_either(self):
        await self.went_back()
        self.save(a="changed-in-the-older-one")
        await self.back()
        self.assertEqual((self.saved(), await self.aside()), ({"a": NOW}, ""))
        self.pack("1.2.0", STARTS)
        self.offer("1.2.0")
        await self.update()
        self.assertEqual((self.here(), self.saved()), ("1.2.0", {"a": NOW}))
        self.assertTrue((await self.aside()).endswith("/lamp.settings-1.0.0"))

    async def test_an_update_after_that_makes_no_more_folders(self):
        await self.went_back()
        await self.back()
        self.pack("1.2.0", STARTS, data_version=2)
        self.offer("1.2.0")
        await self.update()
        self.assertEqual(self.folders(), [THEN])

    async def test_a_second_time_never_writes_over_the_first(self):
        await self.went_back()
        await self.loader.core("finish", "lamp")
        await self.let_it_update()
        await self.update()
        self.save(a="later")
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual(self.folders(), ["lamp.settings-1.1.0", "lamp.settings-1.1.0-2"])
        await self.back()
        both = [THEN, "lamp.settings-1.1.0"]
        self.assertEqual((self.saved(), self.folders()), ({"a": "later"}, both))


class CutOff(Case):
    async def test_a_cut_while_the_older_one_starts_the_second_time(self):
        await self.updated(PICKY % (["old"],), PICKY % (["old", NOW],), before={"mode": "old"})
        self.save(mode=NOW)
        part, starts = self.fy.use("fy_version_back"), 0
        real = part._start

        async def start(*a):
            nonlocal starts
            starts += 1
            if starts == 2:
                raise Cut
            return await real(*a)

        with mock.patch.object(part, "_start", start), self.assertRaises(Cut):
            await self.fy.use("fy_versions").METHODS["versions_back"](self.fy.host, {"id": "lamp"})
        self.fy.recover()
        self.assertEqual((self.here(), self.saved()), ("1.0.0", {"mode": "old"}))
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual((self.here(), self.saved()), ("1.1.0", {"mode": NOW}))

    async def test_everything_is_on_the_drive_before_names_change(self):
        await self.updated(STARTS, STARTS, before={"a": "then"}, data_version=2)
        done, rename = [], Path.rename

        def renamed(path, target):
            done.append(Path(target).name)
            return rename(path, target)

        with (
            mock.patch("os.sync", lambda: done.append("sync")),
            mock.patch.object(Path, "rename", renamed),
        ):
            await self.back()
        self.assertEqual(done[0], "sync", done)
        for name in ("lamp.settings-1.1.0", ".reset-lamp"):
            self.assertEqual(done[done.index(name) - 1], "sync", done)

    async def test_no_cut_during_an_update_loses_them(self):
        """At every rename: the next start has a whole plugin, and today's settings are its own or in their folder."""
        real, step, finished = Path.rename, 0, False
        while not finished:
            step += 1
            count = 0

            def rename(path, target, stop=step):
                nonlocal count
                count += 1
                if count == stop:
                    raise Cut
                return real(path, target)

            if self.live.exists():
                await self.loader.core("uninstall", {"id": "lamp", "purge": True})
            await self.went_back()
            await self.let_it_update()
            row = await self.loader.core("catalog_details", {"id": "lamp", "refresh": True})
            arg = {"id": "lamp", "identity": row["entry"]["identity"], "confirm": True}
            with mock.patch.object(Path, "rename", rename):
                try:
                    await self.fy.use("fy_catalog").METHODS["catalog_install"](self.fy.host, arg)
                    finished = count < step
                except Cut:
                    pass
            self.fy.recover()
            with self.subTest(step=step, finished=finished):
                self.assertIn(self.here(), ("1.0.0", "1.1.0"))
                self.assertIn(self.saved(), ({"a": "then"}, {"a": NOW}))
                beside = [self.config.parent / x / "settings.json" for x in self.folders()]
                whole = [self.config / "settings.json", *beside]
                self.assertIn({"a": NOW}, [json.loads(p.read_text()) for p in whole])
        self.assertGreater(step, 4)


class Words(Case):
    async def test_settings_of_another_kind_are_not_handed_over_without_a_word(self):
        """The copy from before has none of its own, as one that a Framey without this part has kept."""
        await self.updated(STARTS, STARTS, before={"a": "then"}, data_version=2)
        self.save(a=NOW)
        shutil.rmtree(self.old / ".framey-settings")
        reply = await self.back()
        self.assertEqual(
            (reply["ok"], reply["settings"], reply.get("todays")), ("lamp", False, True)
        )
        self.assertEqual(self.saved(), {"a": NOW})

    async def test_nothing_is_said_when_both_understand_the_same_settings(self):
        await self.updated(STARTS, STARTS, before={"a": "then"})
        (self.config / "big").write_bytes(b"x" * 5_000_000)
        self.assertNotIn("todays", await self.back())

    async def test_a_freeze_by_hand_is_there_again_after_going_back_and_forward(self):
        await self.updated()
        await self.loader.core("mod_freeze", {"id": "lamp", "frozen": True})
        by_hand = self.frozen()
        await self.back()
        self.assertEqual(self.frozen()["lamp"]["version"], "1.0.0")
        await self.back()
        self.assertEqual(self.frozen(), by_hand)
        await self.back()
        await self.let_it_update()
        await self.back()
        self.assertEqual(self.frozen(), {}, "whoever let it update has ended the freeze")


class GitHub(Case):
    """The same plugin from its own project."""

    asyncSetUp = V.GitHubTests.asyncSetUp

    async def test_an_update_from_the_project_brings_them_back(self):
        meta = {"id": "lamp", "name": "Desk Lamp", "version": "1.1.0", "data_version": 2}
        files = {"plugin.json": json.dumps(meta), "main.js": "// 1.1.0"}
        self.loader.net.archive("example", "lamp", COMMITS["1.1.0"], H.mkzip(files, top="lamp"))
        self.save(a="then")
        self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
        self.save(a=NOW)
        self.assertEqual((await self.back())["settings"], True)
        self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
        self.assertEqual((self.here(), self.saved(), self.folders()), ("1.1.0", {"a": NOW}, [THEN]))


if __name__ == "__main__":
    unittest.main()
