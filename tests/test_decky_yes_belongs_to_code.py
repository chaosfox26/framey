"""A yes counts for the code that was shown, never for whatever stands under that name later.

Every way in which a plugin's files can change places: a package put over it, removed and added again, a link, an older
version put back, a file changed by hand. Made-up plugins, the real service."""

import asyncio
import io
import json
import shutil
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_decky_before_the_yes as before
import test_decky_question as asking
import fy_rooms  # noqa: E402
from decky_runtime import runtime
from decky_runtime.steam import decky_plugins
from inside_steam import home, rooms, shown

MORE = "addPatch('/library', f); SteamClient.User.GetX()"
CODE = "vendor/decky/dist/index.js"


class Case(before.Waiting):
    def packed(self, code, more):
        """A package with the Decky mark, as somebody could make it from an imported plugin's folder."""
        data = io.BytesIO()
        meta = {"id": "clock", "name": "Night Clock", "version": "2.0.0", "api": 1, **asking.MARK}
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("clock/plugin.json", json.dumps(meta))
            z.writestr("clock/main.js", "1")
            z.writestr("clock/" + CODE, code)
            for name, text in more.items():
                z.writestr("clock/vendor/decky/" + name, text)
        return data.getvalue()

    async def zip(self, code, **more):
        data = self.packed(code, more)
        reply = await self.fy.host.use("fy_install").install_zip(self.fy.host, data)
        self.assertIn("ok", reply)

    async def allowed(self, code=asking.GAMES):
        folder = self.decky(code)
        await self.yes()
        self.assertTrue(self.loads())
        return folder


class APackageInItsPlace(Case):
    async def test_over_one_with_a_yes(self):
        await self.allowed()
        await self.zip(MORE)
        self.assertFalse(self.loads())
        self.assertIn("ask", await self.fy.core("enable", "clock"))

    async def test_over_one_with_a_yes_also_when_it_asks_for_the_same(self):
        """Another maker's plugin is not the one that was shown."""
        await self.allowed()
        await self.zip(asking.GAMES)
        self.assertFalse(self.loads())

    async def test_over_one_with_a_yes_when_only_its_other_files_differ(self):
        await self.allowed()
        await self.zip(asking.GAMES, **{"bin/tool": "other"})
        self.assertFalse(self.loads())

    async def test_after_the_first_was_removed(self):
        await self.allowed()
        self.assertEqual(await self.fy.core("uninstall", "clock"), {"ok": True})
        self.assertNotIn("clock", self.answers().read_text())
        await self.zip(asking.GAMES)
        self.assertFalse(self.loads())

    async def test_a_look_that_ends_after_it_was_removed_writes_nothing_down(self):
        folder = self.decky(asking.GAMES)
        late = asyncio.Event()

        async def slowly(work, *rest):
            await late.wait()
            return work(*rest)

        with mock.patch.object(fy_rooms.asyncio, "to_thread", slowly):
            look = asyncio.ensure_future(fy_rooms._look(self.fy.host, "clock", "", fy_rooms.DECKY))
            await asyncio.sleep(0)
            shutil.rmtree(folder)
            late.set()
            self.assertIsNone(await look)
        there = self.answers()
        self.assertNotIn("clock", there.read_text() if there.exists() else "")

    async def test_over_one_that_needed_nothing_of_steam(self):
        self.decky(before.HARMLESS)
        await self.next_start()
        self.assertTrue(self.loads())
        await self.zip(MORE)
        self.assertFalse(self.loads())
        await self.next_start()
        self.assertFalse(self.loads())

    async def test_one_that_needs_nothing_of_steam_is_simply_on(self):
        await self.allowed()
        await self.zip(before.HARMLESS)
        self.assertTrue(self.loads())

    async def test_while_decky_support_is_off(self):
        """Then nobody can be told that the files change places."""
        await self.allowed()
        with mock.patch.object(self.manager, "handle_of", lambda host: None):
            await self.zip(MORE)
        self.assertFalse(self.loads())
        await self.next_start()
        self.assertFalse(self.loads())

    async def test_nothing_is_put_in_place_while_the_old_yes_cannot_be_forgotten(self):
        folder = await self.allowed()
        with mock.patch("fy_store.write_json_atomic", side_effect=OSError(28, "full")):
            with self.assertRaises(AssertionError):
                await self.zip(MORE)
        self.assertEqual((folder / CODE).read_text(), asking.GAMES)

    async def test_a_full_disk_does_not_keep_a_plugin_from_being_removed(self):
        folder = await self.allowed()
        with mock.patch("fy_store.write_json_atomic", side_effect=OSError(28, "full")):
            reply = await self.fy.core("uninstall", "clock")
        self.assertTrue(reply["ok"])
        self.assertIn("warning", reply)
        self.assertFalse(folder.exists())


class AFileThatThePersonChose(APackageInItsPlace):
    """The same package by "Install from a file". A link goes the same way once it is loaded."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.fy.PLATFORM = "linux-aarch64"
        self.downloads = Path(self.fy.HOME) / "Downloads"
        self.downloads.mkdir(parents=True)

    async def zip(self, code, **more):
        (self.downloads / "clock.zip").write_bytes(self.packed(code, more))
        chosen = {"place": "downloads", "path": "clock.zip"}
        seen = await self.fy.core("file_look", chosen)
        reply = await self.fy.core(
            "file_install", {**chosen, "identity": seen["identity"], "confirm": True}
        )
        self.assertEqual(reply.get("ok"), "clock", reply)


class Removing(Case):
    async def test_the_clean_up_never_starts_the_program_of_one_that_waits(self):
        """Its files changed after it was made ready, and nobody said yes to those."""
        tidy = "async def startup(ctx):\n    pass\n\nasync def uninstall(ctx, purge):\n    pass\n"
        for changed in (False, True):
            with self.subTest(changed=changed):
                folder = self.decky()
                (folder / "backend.py").write_text(tidy)
                await self.yes()
                supervisor = self.fy.host.supervisor
                self.assertIn("clock", supervisor.status())
                if changed:
                    (folder / CODE).write_text(MORE)
                asked, pump = [], supervisor._pump  # Only what passed the gate gets there.
                with mock.patch.object(
                    supervisor, "_pump", lambda w: (asked.append(w.pid), pump(w))[1]
                ):
                    self.assertTrue((await self.fy.core("uninstall", "clock"))["ok"])
                self.assertEqual("clock" in asked, not changed)
                self.assertFalse(folder.exists())


class OtherWays(Case):
    async def test_a_link_in_its_place(self):
        folder = await self.allowed()
        other = folder.parent.parent / "somebody"
        shutil.copytree(folder, other)
        (other / CODE).write_text(MORE)
        shutil.rmtree(folder)
        folder.symlink_to(other)
        self.assertFalse(self.loads(), "also before anything was reloaded")
        await self.fy.reload("clock")
        self.assertFalse(self.loads())

    async def test_one_that_is_only_tried_under_the_same_name(self):
        """It runs from another folder, beside the installed ones."""
        folder = await self.allowed()
        other = folder.parent.parent / "tried"
        shutil.copytree(folder, other)
        (other / CODE).write_text(MORE)
        host = self.fy.host
        host.GUEST = SimpleNamespace(pid="clock", folder=other)
        with self.assertRaises(ValueError):
            host.plugin_args(host.manifest(other))
        self.assertFalse(host.backend_admitted("clock"))
        host.GUEST = None
        self.assertTrue(self.loads())

    async def test_a_file_changed_by_hand(self):
        folder = await self.allowed()
        (folder / CODE).write_text(asking.GAMES + ";more()")
        self.assertFalse(self.loads())

    async def test_its_program_changed_or_added(self):
        for at, text in (("main.py", "one"), ("main.py", "two"), ("py_modules/part.py", "three")):
            with self.subTest(text):
                folder = await self.allowed()
                (folder / "vendor/decky" / at).parent.mkdir(exist_ok=True)
                (folder / "vendor/decky" / at).write_text(text)
                await self.fy.reload("clock")
                self.assertFalse(self.loads())

    async def test_the_files_beside_it_that_framey_starts(self):
        """main.js holds the copy that Framey's window runs, and backend.py starts the program."""
        for name in ("main.js", "backend.py"):
            for after in ("changed", "added", "gone"):
                with self.subTest(name, after=after):
                    await self.fy.core("uninstall", "clock")
                    folder = self.decky()
                    (folder / name).write_text("//" if name == "main.js" else "#")
                    if after == "added":
                        (folder / name).unlink()
                    await self.yes()
                    self.assertTrue(self.loads())
                    if after == "gone":
                        (folder / name).unlink()
                    else:
                        (folder / name).write_text(after)
                    self.assertFalse(self.loads(), "at once")
                    await self.next_start()
                    self.assertFalse(self.loads())

    async def test_what_a_running_plugin_leaves_in_its_folder_does_not_matter(self):
        folder = await self.allowed()
        for at in (
            "settings.json",
            "__pycache__/main.cpython-313.pyc",
            "py_modules/__pycache__/a.py",
        ):
            (folder / "vendor/decky" / at).parent.mkdir(parents=True, exist_ok=True)
            (folder / "vendor/decky" / at).write_text("x")
        await self.next_start()
        self.assertTrue(self.loads())

    async def test_an_older_version_put_back(self):
        """Nobody was shown the one in between, so the yes went with the version it belongs to."""
        folder = await self.allowed()
        old = folder.with_name(".old-clock")
        shutil.copytree(folder, old)
        (folder / CODE).write_text(MORE)
        await self.fy.reload("clock")
        self.assertFalse(self.loads())
        self.fy.host.restore(folder)
        await self.fy.reload("clock")
        self.assertTrue(self.loads(), "this very code was said yes to")

    async def test_an_answer_from_before_the_code_was_noted_is_none(self):
        await self.allowed()
        kept = json.loads(self.answers().read_text())
        kept["plugins"]["clock"] = {"uses": ["your games"], "helper": False}
        self.answers().write_text(json.dumps(kept))
        await self.next_start()
        self.assertFalse(self.loads())

    async def test_the_code_changes_while_the_question_is_open(self):
        folder = self.decky()
        ask = (await self.fy.core("enable", "clock"))["ask"]
        (folder / CODE).write_text(asking.GAMES + ";more()")
        reply = await self.fy.core("enable", {"id": "clock", "yes": ask["answer"]})
        self.assertIn("ask", reply)
        self.assertFalse(self.loads())
        self.assertEqual(
            await self.fy.core("enable", {"id": "clock", "yes": reply["ask"]["answer"]}),
            {"ok": True},
        )


class AnUpdateInPlace(Case):
    """The installer tells of it before the files change places. Then a yes that is enough stays."""

    async def update(self, code, swap=True, tell=True):
        folder = self.fy.PLUGINS / "clock"
        new = folder.parent.parent / "new"
        shutil.rmtree(new, ignore_errors=True)
        shutil.copytree(folder, new)
        (new / CODE).write_text(code)
        if tell:
            await runtime.before_install(self.fy.host, "clock", new, update=True)
        if swap:
            shutil.rmtree(folder)
            new.rename(folder)
            await self.fy.reload("clock")

    async def test_one_that_asks_for_no_more_is_not_asked_about(self):
        await self.allowed()
        for code in (asking.GAMES + ";more()", before.HARMLESS, asking.GAMES):
            await self.update(code)
            self.assertTrue(self.loads(), code)
        await self.next_start()
        self.assertTrue(self.loads())

    async def test_one_that_asks_for_more_waits_and_the_older_one_put_back_does_not(self):
        folder = await self.allowed()
        old = (folder / CODE).read_text()
        await self.update(MORE)
        self.assertFalse(self.loads())
        (folder / CODE).write_text(old)
        await self.fy.reload("clock")
        self.assertTrue(self.loads())

    async def test_going_back_from_one_that_needs_nothing(self):
        folder = await self.allowed()
        old = (folder / CODE).read_text()
        await self.update(before.HARMLESS)
        await self.fy.core("disable", "clock")
        self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True})
        (folder / CODE).write_text(old)
        await self.fy.reload("clock")
        self.assertTrue(self.loads())

    async def test_killed_before_the_files_changed_places(self):
        await self.allowed()
        await self.update(asking.GAMES + ";more()", swap=False)
        await self.next_start()
        self.assertTrue(self.loads(), "the older one is still the one that was said yes to")

    async def test_nothing_is_carried_over_from_one_that_waits(self):
        """Somebody put other files there. The yes was not for those, and so it is not for what follows them."""
        folder = await self.allowed()
        (folder / CODE).write_text(MORE)
        await self.update(asking.GAMES + ";more()")
        self.assertFalse(self.loads())

    async def test_one_that_needed_nothing_and_now_needs_steam(self):
        self.decky(before.HARMLESS)
        await self.next_start()
        await self.update(asking.GAMES)
        self.assertFalse(self.loads())

    async def test_a_program_that_is_new(self):
        folder = await self.allowed()
        new = folder.parent.parent / "with_program"
        shutil.copytree(folder, new)
        (new / "vendor/decky/main.py").write_text("")
        await runtime.before_install(self.fy.host, "clock", new, update=True)
        shutil.rmtree(folder)
        new.rename(folder)
        self.assertFalse(self.loads())

    async def test_an_update_nobody_told_of_waits(self):
        await self.allowed()
        await self.update(asking.GAMES + ";more()", tell=False)
        self.assertFalse(self.loads())

    async def test_a_yes_that_cannot_be_kept_stops_the_update(self):
        await self.allowed()
        with mock.patch("fy_store.write_json_atomic", side_effect=OSError(28, "full")):
            with self.assertRaises(OSError):
                await self.update(asking.GAMES + ";more()", swap=False)


class CodeThatIsNotThere(Case):
    """What nobody could read, or what lies outside the plugin's folder, is asked about and never harmless."""

    def outside(self, folder, text=MORE):
        real = folder.parent.parent / "elsewhere.js"
        real.write_text(text)
        return real

    async def asked(self):
        await self.next_start()
        self.assertFalse(self.loads())
        said = (await self.fy.core("enable", "clock"))["ask"]
        self.assertIn(home.OTHER, said["answer"])
        self.assertEqual(await self.yes(), {"ok": True})
        self.assertTrue(self.loads())

    async def test_a_linked_file(self):
        folder = self.decky(before.HARMLESS)
        real = self.outside(folder)
        (folder / CODE).unlink()
        (folder / CODE).symlink_to(real)
        await self.asked()
        real.write_text(MORE + ";more()")
        await self.fy.reload("clock")
        self.assertFalse(self.loads(), "and it changed behind the link")

    async def test_a_linked_folder(self):
        folder = self.decky(before.HARMLESS)
        self.outside(folder)
        (folder / "vendor/decky/dist/parts").symlink_to(folder.parent.parent)
        await self.asked()

    async def test_the_whole_package_is_a_link(self):
        folder = self.decky(before.HARMLESS)
        there = folder.parent.parent / "package"
        (folder / "vendor/decky").rename(there)
        (folder / "vendor/decky").symlink_to(there)
        await self.asked()

    async def test_no_code_at_all(self):
        folder = self.decky(before.HARMLESS)
        (folder / CODE).unlink()
        await self.asked()

    async def test_a_file_nobody_may_read(self):
        folder = self.decky(asking.GAMES)
        real, shut = Path.read_bytes, folder / CODE

        def read(path):
            if path.name == shut.name:
                raise PermissionError(13, "made up")
            return real(path)

        with mock.patch.object(Path, "read_bytes", read):
            await self.asked()
        await self.fy.reload("clock")
        self.assertFalse(self.loads(), "now it can be read, so it is a different question")

    async def test_a_maker_s_whole_folder_may_be_a_link(self):
        folder = self.decky(before.HARMLESS)
        folder.rename(folder.parent.parent / "mine")
        folder.symlink_to(folder.parent.parent / "mine")
        await self.next_start()
        self.assertTrue(self.loads())


class WhatItMayHaveLeft(Case):
    async def test_the_list_says_it_for_a_plugin_that_is_off(self):
        await self.allowed("addPatch('/library', f)")
        self.assertEqual((await self.row())["left"], "")
        kept = fy_rooms.rooms(self.fy.host).answers
        kept.may_leave("clock")
        self.assertEqual((await self.row())["left"], "", "it is on")
        await self.fy.core("disable", "clock")
        self.assertIn("Restart the headset", (await self.row())["left"])
        with mock.patch.object(asking.ready, "READY", False):
            self.assertEqual((await self.row())["left"], "")

    async def test_a_decky_part_that_cannot_tell_says_nothing(self):
        self.decky()
        await self.fy.core("disable", "clock")
        with mock.patch.object(rooms.Rooms, "may_have_left", side_effect=RuntimeError):
            self.assertEqual((await self.row())["left"], "")


class Looking(Case):
    async def test_it_is_read_once_and_then_only_looked_at(self):
        await self.allowed()
        self.loads()
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError):
            for _ in range(3):
                self.assertTrue(self.loads())

    async def test_today_nothing_is_read(self):
        self.decky()
        with (
            mock.patch.object(asking.ready, "READY", False),
            mock.patch.object(decky_plugins, "read", side_effect=AssertionError),
            mock.patch.object(shown, "mark", side_effect=AssertionError),
        ):
            self.assertTrue(self.loads())
            await self.zip(MORE)
            self.assertTrue(self.loads())
            self.assertEqual(await self.fy.core("uninstall", "clock"), {"ok": True})
        self.assertFalse(self.answers().exists())


if __name__ == "__main__":
    unittest.main()
