"""An imported Decky plugin changes to another version in place, and a failure brings everything back."""

import errno
import json
import shutil
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures" / "j")]
import fy_admin
import fy_receipts
import fy_unfinished_install
import fy_update_news
import fy_version_settings  # noqa: F401  Before a test patches sys.modules, or there are two of fy_hold.
import test_fy_decky_import_flow as flow
from over_kept import Power, PowerCut


class Cut(PowerCut):
    """Tells what runs after the cut that the power is gone, so that it writes nothing more."""

    out = False

    def limit(self, owner, name):
        change = super().limit(owner, name)

        def watched(*args, **kwargs):
            try:
                return change(*args, **kwargs)
            except Power:
                self.out = True
                raise

        return watched

    def __exit__(self, *error):
        return super().__exit__(*error) or self.out


class Update(flow.ImportCase):
    async def asyncSetUp(self):
        self.host.restore = flow.FRAMEY.restore
        self.host.log = lambda *_: None
        for name in ("use", "_link", "entries", "rmtree", "own_work"):
            setattr(self.host, name, getattr(flow.FRAMEY, name))
        self.old = self.host.PLUGINS / ".old-decky-31"
        self.config = self.host.HOME / ".config/framey/plugins/decky-31"
        self.config.mkdir(parents=True)

    async def change(self, version, **more):
        return await self.invoke({**await self.selection(version), "update": True, **more})

    async def begin(self, version="1.0.0"):
        self.assertEqual((await self.invoke(await self.selection(version))).get("ok"), "decky-31")
        self.host.reloads.clear()
        self.downloads.clear()

    def look_again(self):
        self.catalog = flow.fy_catalog._instances[self.host] = flow.fy_catalog.Catalog(
            self.host, self.catalog.fetcher, self.catalog.archive_fetcher
        )
        self.host.clock += 10**6

    def publish(self, version, flags=None):
        """The store gets a newer one."""
        data = flow.original_package(version, flags)
        sha = flow.hashlib.sha256(data).hexdigest()
        self.feed[0]["versions"].insert(0, {"name": version, "hash": sha})
        self.archives[flow.decky.CDN + sha + ".zip"] = data
        self.look_again()

    def breaks(self, broken="2.0.0", then=lambda: None):
        """This version converts the settings, and then it does not start."""

        def start(pid):
            self.host.health = ""
            if self.version() == broken:
                self.config.mkdir(exist_ok=True)
                (self.config / "mine.json").write_text("converted")
                (self.config / "new.json").write_text("new")
                self.host.health = "a private reason"
                then()

        self.host.on_reload = start

    def version(self, folder=None):
        return json.loads(((folder or self.destination()) / ".catalog.json").read_text())["version"]

    def settings(self):
        return {
            path.relative_to(self.config).as_posix(): path.read_text()
            for path in self.config.rglob("*")
            if path.is_file()
        }

    def hidden(self):
        return sorted(path.name for path in self.host.PLUGINS.glob(".*"))

    async def test_a_newer_version_comes_in_place_and_the_former_one_is_kept(self):
        await self.begin()
        (self.config / "mine.json").write_text("my choice")
        result = await self.change("2.0.0")
        self.assertEqual((result.get("ok"), result.get("updated")), ("decky-31", True), result)
        self.assertEqual((self.version(), self.version(self.old)), ("2.0.0", "1.0.0"))
        self.assertEqual(self.settings(), {"mine.json": "my choice"})
        self.assertEqual(self.host.reloads, ["decky-31"])
        self.assertEqual(self.hidden(), [".old-decky-31"])
        flow.FRAMEY.restore(self.destination())
        self.assertEqual((self.version(), self.hidden()), ("1.0.0", []))

    async def test_who_made_it_is_kept_from_the_next_update_on(self):
        """An import from before that says nothing, and then nobody can tell whether the maker changed."""

        def known():
            return fy_receipts.read_decky_receipt(self.destination())["author"]

        self.feed[0]["author"] = "Someone"
        self.look_again()
        await self.begin()
        self.assertEqual(known(), "Someone")
        path = self.destination() / ".catalog.json"
        receipt = json.loads(path.read_text())
        del receipt["author"]
        path.write_text(json.dumps(receipt))
        self.assertEqual(known(), "")
        self.assertTrue((await self.change("2.0.0")).get("updated"))
        self.assertEqual(known(), "Someone")

    async def test_the_daily_look_reads_what_the_real_store_page_says(self):
        async def details(_, arg):
            return await self.catalog.details(arg)

        store = SimpleNamespace(METHODS={"catalog_details": details})
        updates = SimpleNamespace(record=SimpleNamespace(refusal=lambda pid, latest, number: None))
        host = SimpleNamespace(PLUGINS=self.host.PLUGINS, use=lambda _: store, upd=lambda: updates)
        for version, state in (("1.0.0", "update"), ("2.0.0", "current")):
            await (self.begin() if version == "1.0.0" else self.change(version))
            found = await fy_update_news.from_store(host, [{"id": "decky-31"}])
            self.assertEqual(found["decky-31"]["state"], state, found)

    async def test_an_older_version_and_the_same_one_again_work_too(self):
        await self.begin("2.0.0")
        self.assertTrue((await self.change("1.0.0")).get("updated"))
        self.assertEqual(self.version(), "1.0.0")
        (self.destination() / "main.js").write_text("damaged")
        self.assertTrue((await self.change("1.0.0")).get("updated"))
        self.assertNotEqual((self.destination() / "main.js").read_text(), "damaged")

    async def test_one_that_does_not_start_brings_back_the_former_one_and_its_settings(self):
        await self.begin()
        (self.config / "deep").mkdir()
        before = {"mine.json": "my choice", "deep/more.json": "1", "gone.json": "2"}
        for name, text in before.items():
            (self.config / name).write_text(text)

        def start(pid):
            if self.version() == "2.0.0":  # What a new version may do before it fails.
                (self.config / "mine.json").write_text("converted")
                (self.config / "gone.json").unlink()
                (self.config / "deep/new.json").write_text("new")
                self.host.health = "a private reason"
            else:
                self.host.health = ""

        self.host.on_reload = start
        result = await self.change("2.0.0")
        self.assertEqual(result["code"], "load_failed", result)
        self.assertIn("the version and settings you had are back", result["error"])
        self.assertNotIn("private", result["error"])
        self.assertEqual(self.version(), "1.0.0")
        self.assertEqual(self.settings(), before)
        self.assertEqual(self.host.reloads, ["decky-31", "decky-31"])
        self.assertEqual(self.hidden(), [])

    async def test_one_update_after_another_and_going_back_goes_one_step(self):
        await self.begin()
        for version, before in (("2.0.0", "1.0.0"), ("3.0.0", "2.0.0"), ("4.0.0", "3.0.0")):
            if version != "2.0.0":
                self.publish(version)
            result = await self.change(version)
            self.assertTrue(result.get("updated"), result)
            self.assertEqual((self.version(), self.version(self.old)), (version, before))
            self.assertEqual(self.hidden(), [".old-decky-31"])
        flow.FRAMEY.restore(self.destination())
        self.assertEqual((self.version(), self.hidden()), ("3.0.0", []))

    async def test_a_second_update_that_fails_leaves_both_versions_as_they_were(self):
        await self.begin()
        (self.config / "mine.json").write_text("my choice")
        self.assertTrue((await self.change("2.0.0")).get("updated"))
        self.publish("3.0.0")
        self.breaks("3.0.0")
        self.assertIn("are back", (await self.change("3.0.0"))["error"])
        self.assertEqual((self.version(), self.version(self.old)), ("2.0.0", "1.0.0"))
        self.assertEqual(self.settings(), {"mine.json": "my choice"})
        self.assertEqual(self.hidden(), [".old-decky-31"])

    async def test_a_new_version_that_fails_leaves_no_settings_where_there_were_none(self):
        await self.begin()
        self.config.rmdir()
        self.breaks()
        self.assertIn("are back", (await self.change("2.0.0"))["error"])
        self.assertEqual(list(self.config.parent.iterdir()), [])

    def full(self):
        """From now on nothing more fits on the disk. Names can still change."""

        def no_space(*_, **__):
            raise OSError(errno.ENOSPC, "No space left on device")

        for target in ("shutil.copyfile", "shutil.copy2", "os.link"):
            patch = mock.patch(target, no_space)
            patch.start()
            self.addCleanup(patch.stop)

    async def test_a_full_disk_after_the_files_changed_still_brings_all_back(self):
        await self.begin()
        (self.config / "mine.json").write_text("my choice")
        self.breaks(then=self.full)
        result = await self.change("2.0.0")
        self.assertIn("the version and settings you had are back", result["error"])
        self.assertNotIn("Nothing was changed", result["error"])
        self.assertEqual((self.version(), self.settings()), ("1.0.0", {"mine.json": "my choice"}))

    async def test_without_room_for_the_settings_nothing_changes(self):
        await self.begin()
        (self.config / "mine.json").write_text("my choice")
        real, config = shutil.copytree, str(self.config)

        def copytree(source, *more, **options):
            if str(source) == config:
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(source, *more, **options)

        def unchanged(result):
            self.assertEqual(result["code"], "storage_full", result)
            self.assertIn("Nothing was changed", result["error"])
            self.assertEqual(self.version(), "1.0.0")
            self.assertEqual((self.settings(), self.hidden()), ({"mine.json": "my choice"}, []))
            self.assertEqual([p.name for p in self.config.parent.iterdir()], ["decky-31"])

        with mock.patch("shutil.copytree", copytree):
            unchanged(await self.change("2.0.0"))
        self.assertEqual(self.host.reloads, ["decky-31"], "the old program runs again")
        with mock.patch("decky_runtime.package.free", lambda folder: 100):
            unchanged(await self.change("2.0.0"))
        self.assertEqual(self.host.reloads, ["decky-31"], "this time it was not even stopped")

    async def test_settings_that_cannot_be_put_back_are_kept_and_the_person_is_told_where(self):
        await self.begin()
        (self.config / "mine.json").write_text("my choice")
        real = Path.rename

        def rename(path, target):
            if path == self.config:
                raise PermissionError(errno.EPERM, "made up")
            return real(path, target)

        self.breaks()
        with mock.patch.object(Path, "rename", rename):
            result = await self.change("2.0.0")
        self.assertEqual(result["code"], "restore_failed", result)
        self.assertNotIn("Nothing was changed", result["error"])
        kept = self.config.with_name("decky-31.before-update")
        self.assertIn("~/.config/framey/plugins/" + kept.name, result["error"])
        self.assertEqual((kept / "mine.json").read_text(), "my choice")
        self.assertEqual(self.version(), "1.0.0")

    async def test_a_copy_that_cannot_be_kept_is_said_to_go_at_the_next_start(self):
        await self.begin()
        (self.config / "mine.json").write_text("my choice")
        real, copy = Path.rename, self.config.with_name(".reset-decky-31")

        def rename(path, target):
            if path in (self.config, copy):
                raise PermissionError(errno.EPERM, "made up")
            return real(path, target)

        for back, words in ((True, "you had is back"), (False, "could not be put back")):
            self.breaks()
            if not back:
                self.host.restore = mock.Mock(side_effect=PermissionError(errno.EPERM, "made up"))
            with mock.patch.object(Path, "rename", rename):
                error = (await self.change("2.0.0"))["error"]
            self.assertIn(words, error)
            self.assertIn("~/.config/framey/plugins/.reset-decky-31", error)
            self.assertTrue(error.endswith("only until Framey starts again."), error)
            self.assertEqual((copy / "mine.json").read_text(), "my choice")
            (self.config / "mine.json").write_text("my choice")

    async def test_a_settings_file_that_goes_while_framey_counts_does_not_stop_the_update(self):
        await self.begin()
        (self.config / "mine.json").write_text("my choice")
        real = Path.rglob

        def rglob(path, pattern):
            yield from real(path, pattern)
            if path == self.config:
                yield path / "gone.tmp"

        with mock.patch.object(Path, "rglob", rglob):
            result = await self.change("2.0.0")
        self.assertTrue(result.get("updated"), result)

    async def test_the_old_program_ends_and_its_settings_are_copied_before_a_file_changes(self):
        await self.begin()
        (self.config / "mine.json").write_text("first")
        seen, known = [], {"decky-31": {}}

        async def stop(pid, reason):
            (self.config / "mine.json").write_text("saved at the end")
            seen.append(("stop", self.version()))

        def forget(pid):
            known.pop(pid)
            seen.append(("forget", self.version()))

        self.host.supervisor = SimpleNamespace(status=lambda: known, stop=stop, forget=forget)
        self.breaks(then=lambda: seen.append(("start", self.version())))
        await self.change("2.0.0")
        self.assertEqual(seen, [("stop", "1.0.0"), ("forget", "1.0.0"), ("start", "2.0.0")])
        self.assertEqual(self.settings(), {"mine.json": "saved at the end"})

    async def test_whenever_the_power_goes_the_old_version_has_its_own_settings(self):
        await self.begin()
        self.assertTrue((await self.change("2.0.0")).get("updated"))
        self.publish("3.0.0")
        mine = {"mine.json": "my choice"}
        (self.config / "mine.json").write_text("my choice")
        whole, folders = self.root / "whole", (self.host.ROOT, self.host.HOME)
        for folder in folders:
            shutil.copytree(folder, whole / folder.name)
        found = {}
        for allowed in range(400):
            for folder in folders:
                shutil.rmtree(folder)
                shutil.copytree(whole / folder.name, folder)
            self.look_again()
            request = {**await self.selection("3.0.0"), "update": True}
            power = Cut(allowed, flow.FRAMEY)
            self.breaks("3.0.0")
            start = self.host.on_reload
            self.host.on_reload = lambda pid: None if power.out else start(pid)
            with power:
                await self.invoke(request)
            if not power.out:
                break
            fy_unfinished_install.finish_resets(self.config.parent, print)
            flow.FRAMEY.recover_plugins()
            with self.subTest(cut_after=allowed, last=power.done[-1:]):
                version = self.version()
                found[version] = found.get(version, 0) + 1
                if version == "2.0.0":
                    self.assertEqual(self.settings(), mine)
                else:  # The new one, before it had failed. The old one can still be had.
                    self.assertEqual((version, self.version(self.old)), ("3.0.0", "2.0.0"))
                self.assertLessEqual(set(self.hidden()), {".old-decky-31"})
                self.assertEqual([p.name for p in self.config.parent.iterdir()], ["decky-31"])
        self.assertFalse(power.out, "every place for a cut was tried")
        self.assertGreater(min(found.get("2.0.0", 0), found.get("3.0.0", 0)), 3, found)

    async def test_without_its_administrator_rights_it_goes_back_only_to_a_version_that_ran(self):
        """One that cannot start without them stays, because the switch for them is on its card."""
        nobody = mock.patch.object(fy_admin, "KEPT", str(self.root / "nothing") + "/")
        with nobody:
            await self.begin()
            self.publish("3.0.0", ["root"])
            self.breaks("3.0.0")
            said = await self.change("3.0.0")
            self.assertEqual(said.get("code"), "load_failed", "the first version that asks for them")
            self.assertEqual(self.version(), "1.0.0")
            self.host.on_reload = None
            self.host.health = ""
            self.assertTrue((await self.change("3.0.0")).get("updated"))
            self.publish("4.0.0", ["root"])
            self.breaks("4.0.0")
            self.assertEqual((await self.change("4.0.0"))["code"], "load_failed", "both ask")
            self.assertEqual(self.version(), "3.0.0")
            self.host.health = "it did not run before either"
            self.assertEqual((await self.change("4.0.0")).get("ok"), "decky-31")
            self.assertEqual(self.version(), "4.0.0")

    async def test_a_version_that_framey_refuses_changes_nothing(self):
        await self.begin()
        data = flow.original_package("2.0.0", flags=["teleport"])
        sha = flow.hashlib.sha256(data).hexdigest()
        self.feed[0]["versions"][0]["hash"] = sha
        self.archives[flow.decky.CDN + sha + ".zip"] = data
        self.look_again()
        result = await self.change("2.0.0")
        self.assertIn("teleport", result["error"])
        self.assertEqual((self.version(), self.host.reloads, self.hidden()), ("1.0.0", [], []))

    async def test_what_is_not_frameys_to_change_is_refused_before_a_download(self):
        self.assertEqual((await self.change("2.0.0"))["code"], "not_installed")
        await self.begin()
        self.assertEqual(
            (await self.invoke(await self.selection("2.0.0")))["code"], "existing_output"
        )
        for unclear in (1, "yes"):
            self.assertEqual(
                (await self.change("2.0.0", update=unclear))["code"], "existing_output"
            )

        self.host.state["modules"] = {"frozen": {"decky-31": "1.0.0"}}
        self.assertEqual((await self.change("2.0.0"))["code"], "frozen")
        self.host.state["modules"] = {}
        self.host.waiting.add("decky-31")
        self.assertEqual((await self.change("2.0.0"))["code"], "pending")
        self.host.waiting.clear()

        request = {**await self.selection("2.0.0", "decky_testing"), "update": True}
        self.assertEqual((await self.invoke(request))["code"], "another_plugin")
        self.feed[0]["name"] = "Somebody else's"
        self.look_again()
        self.assertEqual((await self.change("2.0.0"))["code"], "another_plugin")
        self.feed[0]["name"] = "Original fixture"
        self.look_again()

        self.config.rmdir()
        self.config.symlink_to(self.root)
        self.assertEqual((await self.change("2.0.0"))["code"], "linked_settings")
        self.config.unlink()
        self.assertEqual((self.version(), self.host.reloads, self.hidden()), ("1.0.0", [], []))
        self.downloads.clear()

        receipt = self.destination() / ".catalog.json"
        whole = receipt.read_text()
        for wrong in ("", "{}", whole.replace('"decky-31"', '"decky-32"')):
            receipt.write_text(wrong)
            self.assertEqual((await self.change("2.0.0"))["code"], "existing_output", wrong)
        receipt.write_text(whole)

        moved = self.root / "own-folder"
        self.destination().rename(moved)
        self.destination().symlink_to(moved)
        self.assertEqual((await self.change("2.0.0"))["code"], "linked_output")
        self.assertEqual((self.downloads, self.host.reloads), ([], []))

    async def test_one_removed_during_the_download_stays_removed(self):
        await self.begin()
        self.before_download = lambda: flow.shutil.rmtree(self.destination())
        self.assertEqual((await self.change("2.0.0"))["code"], "not_installed")
        self.assertFalse(self.destination().exists())
        self.assertEqual(self.hidden(), [])

    async def test_the_store_says_when_a_newer_version_is_out(self):
        async def newer():
            arg = {"source": "decky_stable", "id": "decky-31"}
            return (await self.catalog.details(arg))["entry"]["update_available"]

        self.assertFalse(await newer(), "it is not installed")
        await self.begin()
        self.assertTrue(await newer())
        self.assertTrue((await self.change("2.0.0")).get("updated"))
        self.assertFalse(await newer())

    async def test_the_store_names_the_former_maker_only_when_it_is_another_one(self):
        async def before():
            self.look_again()
            arg = {"source": "decky_stable", "id": "decky-31"}
            return (await self.catalog.details(arg))["entry"]["maker_before"]

        self.feed[0]["author"] = "First Example"
        self.look_again()
        self.assertEqual(await before(), "", "it is not installed")
        await self.begin()
        self.assertEqual(await before(), "")
        self.feed[0]["author"] = "Second Example"
        self.assertEqual(await before(), "First Example")
        self.assertTrue((await self.change("2.0.0")).get("updated"))
        self.assertEqual(await before(), "", "the yes counts from now on")
        path = self.destination() / ".catalog.json"
        receipt = json.loads(path.read_text())
        del receipt["author"]
        path.write_text(json.dumps(receipt))
        self.assertEqual(await before(), "", "an older Framey wrote no maker down")

    async def test_an_older_version_is_no_update_when_the_store_withdraws_the_installed_one(self):
        async def newer():
            arg = {"source": "decky_stable", "id": "decky-31"}
            return (await self.catalog.details(arg))["entry"]["update_available"]

        await self.begin("2.0.0")
        self.feed[0]["versions"].pop(0)
        self.look_again()
        self.assertFalse(await newer())
        self.publish("2.0.1")
        self.assertTrue(await newer())
        self.publish("nightly")
        self.assertFalse(await newer(), "nobody can tell")


if __name__ == "__main__":
    unittest.main()
