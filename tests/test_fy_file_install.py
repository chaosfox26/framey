"""Installing a plugin from a ZIP on the headset: what is offered, what is shown first, and what a failure leaves."""

import asyncio
import io
import json
import os
import pathlib
import stat
import sys
import unittest
import zipfile
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

STARTS = "async def call(method, arg):\n    return 1\n"
BROKEN = "raise RuntimeError('made-up fault')\n"


class FileInstall(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.fy.PLATFORM = "linux-aarch64"
        self.downloads = pathlib.Path(self.fy.HOME) / "Downloads"
        self.downloads.mkdir(parents=True)

    def put(self, zipped="lamp.zip", files=None, top=None, **manifest):
        meta = {"id": "lamp", "name": "Desk Lamp", "version": "1.2.0", **manifest}
        meta = {k: v for k, v in meta.items() if v is not None}
        inside = {"plugin.json": json.dumps(meta), "main.js": "1", **(files or {})}
        data = H.mkzip({k: v for k, v in inside.items() if v is not None}, top)
        (self.downloads / zipped).write_bytes(data)
        return data

    async def look(self, name="lamp.zip", place="downloads"):
        return await self.loader.core("file_look", {"place": place, "path": name})

    async def install(self, seen, name="lamp.zip", **more):
        arg = {
            "place": "downloads",
            "path": name,
            "identity": seen.get("identity"),
            "confirm": True,
        }
        return await self.loader.core("file_install", {**arg, **more})

    def installed(self, pid="lamp"):
        return self.loader.plugins / pid

    # What is offered

    async def test_the_picker_starts_in_downloads_and_shows_only_folders_and_zip_files(self):
        self.put()
        (self.downloads / "photo.png").write_text("x")
        (self.downloads / "more").mkdir()
        listed = await self.loader.core("file_places", {})
        self.assertEqual((listed["root"], listed["path"]), ("downloads", ""))
        self.assertEqual([x["name"] for x in listed["entries"]], ["more", "lamp.zip"])
        self.assertEqual(listed["roots"], [{"id": "downloads", "label": "Downloads"}])

    async def test_other_places_are_offered_when_they_are_there(self):
        (self.downloads.parent / "Desktop").mkdir()
        listed = await self.loader.core("file_places", {"root": "desktop"})
        self.assertEqual(listed["root"], "desktop")
        self.assertEqual([x["label"] for x in listed["roots"]], ["Downloads", "Desktop"])

    async def test_a_downloads_folder_with_another_name_is_found(self):
        self.downloads.rename(self.downloads.with_name("Descargas"))
        config = self.downloads.parent / ".config"
        config.mkdir(exist_ok=True)
        (config / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Descargas"\n')
        listed = await self.loader.core("file_places", {})
        self.assertEqual(listed["roots"], [{"id": "downloads", "label": "Descargas"}])

    async def test_without_any_of_those_folders_it_says_where_to_put_the_file(self):
        self.downloads.rmdir()
        reply = await self.loader.core("file_places", {})
        self.assertIn("Downloads", reply["error"])

    async def test_nothing_outside_the_offered_folders_can_be_listed_or_read(self):
        secret = self.downloads.parent / "private.zip"
        secret.write_bytes(self.put())
        (self.downloads / "way.zip").symlink_to(secret)
        for path in ("../private.zip", str(secret), "way.zip"):
            self.assertIn("error", await self.look(path), path)
        for place in ("home", "data", "config", "", None):
            self.assertIn("error", await self.look("lamp.zip", place), place)
            if place:
                self.assertIn(
                    "error", await self.loader.core("file_places", {"root": place}), place
                )

    # What is shown first

    async def test_it_says_what_is_inside_and_changes_nothing(self):
        self.put(
            files={"backend.py": STARTS},
            source="https://github.com/example-maker/lamp",
            platform=["linux-aarch64"],
            description="A lamp for your desk.",
        )
        before = sorted(p.name for p in self.loader.plugins.iterdir())
        seen = await self.look()
        self.assertEqual(
            {
                k: seen[k]
                for k in ("id", "name", "version", "maker", "page", "program", "downloads")
            },
            {
                "id": "lamp",
                "name": "Desk Lamp",
                "version": "1.2.0",
                "maker": "example-maker",
                "page": True,
                "program": True,
                "downloads": 0,
            },
        )
        self.assertEqual(
            (seen["eligible"], seen["installed"], seen["compat"]["state"]), (True, "", "ok")
        )
        self.assertEqual(sorted(p.name for p in self.loader.plugins.iterdir()), before)

    async def test_the_zip_github_makes_with_one_folder_on_top_is_understood(self):
        self.put(top="lamp-main")
        self.assertEqual((await self.look())["id"], "lamp")

    async def test_a_decky_package_says_so(self):
        for files in ({"main.py": "x"}, {"dist/index.js": "x"}):
            with self.subTest(files=files):
                self.put(
                    files={"main.js": None, "package.json": '{"version": "4.5.6"}', **files},
                    id=None,
                    version=None,
                    name="Made-up Deck",
                    author="Example Maker",
                    flags=[],
                )
                seen = await self.look()
                self.assertNotIn("error", seen)
                self.assertEqual(
                    (seen["format"], seen["name"], seen["version"]),
                    ("decky", "Made-up Deck", "4.5.6"),
                )
                self.assertFalse(seen["eligible"])
                self.assertIn("error", await self.install(seen))

    async def test_a_file_that_is_no_plugin_is_told_in_plain_words(self):
        (self.downloads / "text.zip").write_text("just words")
        (self.downloads / "photos.zip").write_bytes(H.mkzip({"a.png": "x", "b.png": "x"}))
        self.put("badid.zip", id="Not An Id")
        up = io.BytesIO()
        with zipfile.ZipFile(up, "w") as z:
            z.writestr("plugin.json", "{}")
            z.writestr("../out.js", "x")
        (self.downloads / "up.zip").write_bytes(up.getvalue())
        with open(self.downloads / "huge.zip", "wb") as f:
            f.truncate(self.fy.ARCHIVE_MAX + 1)
        said = {}
        for name in ("text", "photos", "badid", "up", "huge", "gone"):
            reply = await self.look(name + ".zip")
            said[name] = reply["error"]
            self.assertNotRegex(
                reply["error"], r"plugin id|no plugin\.json|unpacked|Errno|zip has|bad "
            )
        self.assertRegex(said["text"], "not a ZIP")
        self.assertRegex(said["photos"], "no Framey plugin")
        self.assertRegex(said["up"], "not safe")
        self.assertRegex(said["huge"], "20 MB")
        self.assertRegex(said["gone"], "not there")

    async def test_a_reason_the_shared_check_gives_in_a_sentence_is_shown_as_it_is(self):
        self.put()
        why = "This plugin has the same name as a part of Framey, so it cannot run."
        real, self.fy.vet = self.fy.vet, lambda *_: {"error": why}
        self.addCleanup(setattr, self.fy, "vet", real)
        self.assertEqual((await self.look())["error"], why)

    async def test_a_name_framey_cannot_use_is_not_called_no_plugin(self):
        self.put(id="Not An Id")
        self.assertRegex((await self.look())["error"], "name in it that Framey cannot use")

    async def test_framey_itself_is_no_plugin(self):
        (self.downloads / "framey.zip").write_bytes(
            H.mkzip({"framey.py": "x", "inject.js": "x"}, "framey-main")
        )
        self.assertRegex((await self.look("framey.zip"))["error"], "Framey itself")

    async def test_what_cannot_go_in_is_said_before_the_press(self):
        cases = {
            "chip": ({"platform": ["linux-x86_64"]}, "incompatible"),
            "newer": ({"framey": {"min": "99.0.0"}}, "incompatible"),
            "rights": (
                {"privileged": {"installed": "/etc/made-up/v", "helper": "/etc/made-up/h"}},
                "protected",
            ),
        }
        for name, (manifest, code) in cases.items():
            with self.subTest(name):
                self.put(**manifest)
                seen = await self.look()
                self.assertEqual((seen["eligible"], seen["code"]), (False, code))
                self.assertTrue(seen["reason"])
                self.assertEqual((await self.install(seen))["code"], code)
                self.assertFalse(self.installed().exists())

    async def test_a_linked_or_frozen_plugin_is_left_alone(self):
        home = pathlib.Path(self.fy.HOME) / "work"
        home.mkdir()
        (home / "plugin.json").write_text('{"id": "lamp", "name": "Mine"}')
        self.installed().symlink_to(home)
        self.put()
        seen = await self.look()
        self.assertEqual((seen["eligible"], seen["code"]), (False, "linked"))
        self.assertIn("error", await self.install(seen))
        self.assertEqual(sorted(p.name for p in home.iterdir()), ["plugin.json"])
        self.installed().unlink()
        self.loader.plugin("lamp", {"version": "1.0.0"})
        self.assertNotIn(
            "error", await self.loader.core("mod_freeze", {"id": "lamp", "frozen": True})
        )
        self.assertEqual((await self.look())["code"], "frozen")

    async def test_a_working_version_that_waits_for_the_next_start_is_left_alone(self):
        """Undoing an update failed: the version that works has no other copy, and the next start brings it back."""
        self.loader.plugin("lamp", {"version": "1.0.0"}, main="old")
        self.put(files={"backend.py": BROKEN})
        seen = await self.look()
        self.installed().rename(self.installed(".old-lamp"))
        for reply, words in ((await self.look(), "reason"), (await self.install(seen), "error")):
            self.assertIn("Restart Framey", reply[words])
            self.assertEqual(reply["code"], "aside")  # Not "pending": Plugins cannot show it, so no Manage.
        self.fy.recover()
        self.assertEqual((self.installed() / "main.js").read_text(), "old")

    # Installing

    async def test_one_press_installs_it_and_only_what_was_shown(self):
        self.put(
            files={
                "backend.py": STARTS,
                ".version": "a" * 40,
                ".source": "https://github.com/example-maker/lamp",
                ".identity.json": "{}",
                ".catalog.json": "{}",
            }
        )
        seen = await self.look()
        reply = await self.install(seen)
        self.assertEqual(
            (reply["ok"], reply["version"], reply["updated"]), ("lamp", "1.2.0", False)
        )
        self.assertIn("lamp", [x["id"] for x in await self.loader.core("list")])
        for name in (".version", ".identity.json", ".catalog.json"):
            self.assertFalse((self.installed() / name).exists(), name)
        self.assertTrue(
            (self.installed() / ".source").exists(), "the guide lets a maker name the project there"
        )
        self.assertTrue((self.downloads / "lamp.zip").exists(), "the person's file stays")
        self.assertEqual((await self.loader.core("catalog_job"))["job"]["state"], "ok")

    async def test_an_add_on_that_another_plugin_loads_goes_in(self):
        """Framey 1.0 took it from a link: a plugin.json and a file for another plugin, no page and no program."""
        self.put(files={"main.js": None, "provider.py": "LEVEL = 1\n"})
        seen = await self.look()
        self.assertEqual((seen["eligible"], seen["page"], seen["program"]), (True, False, False))
        self.assertEqual((await self.install(seen))["ok"], "lamp")
        self.assertEqual((self.installed() / "provider.py").read_text(), "LEVEL = 1\n")

    async def test_another_plugin_with_the_same_id_is_not_called_an_update(self):
        ours = {"source": "https://github.com/example-maker/lamp"}
        self.loader.plugin("lamp", {"name": "Desk Lamp", **ours})
        for new, replaces in (
            ({"name": "Desk Lamp", **ours}, ""),
            (
                {"name": "Desk Lamp", "author": "A Maker", **ours},
                "",
            ),  # The maker filled in a name later.
            (
                {"name": "Desk Lamp"},
                "",
            ),  # It says nothing about who made it, and the page says that.
            ({"name": "Steam Helper", **ours}, "Desk Lamp"),
            ({"name": "Desk Lamp", "author": "Somebody else"}, "Desk Lamp by example-maker"),
        ):
            self.put(**new)
            self.assertEqual((await self.look())["replaces"], replaces, new)

    async def test_a_plugin_with_an_empty_name_is_replaced_by_its_id(self):
        self.loader.plugin("lamp", {"name": ""})
        self.put(name="Steam Helper")
        self.assertEqual((await self.look())["replaces"], "lamp")

    async def test_words_from_a_file_cannot_pretend_to_be_framey(self):
        """Line breaks, and characters that turn the direction of writing."""
        self.put(
            name="Desk\nLamp\u202e",
            version="1.0\u2066.0",
            author=" Anna\n\nChecked\tby \u200bFramey ",
        )
        seen = await self.look()
        self.assertEqual(
            [seen[k] for k in ("name", "version", "maker")],
            ["Desk Lamp", "1.0.0", "Anna Checked by Framey"],
        )

    async def test_a_zip_with_endless_files_is_refused_before_its_list_is_read(self):
        """Python's reader takes in the whole list first: 165 MB for a ZIP of 20."""
        many = H.mkzip({"plugin.json": "{}", **{"f%d" % i: "" for i in range(self.fy.ENTRIES)}})
        end = many.rfind(b"PK\5\6")
        lying = many[: end + 8] + b"\1\0\1\0" + many[end + 12 :]
        wide = many[:end] + b"PK\6\7" + bytes(16) + many[end:]
        # As far from the end as Python still looks, and the mark of the larger form just before that.
        far = many + bytes(65558 - 22)
        wide_far = wide[:-2] + b"\xff\xff" + bytes(65535)
        with mock.patch.object(zipfile, "ZipFile", side_effect=AssertionError("the list was read")):
            for data in (many, lying, wide, far, wide_far):
                (self.downloads / "many.zip").write_bytes(data)
                self.assertRegex((await self.look("many.zip"))["error"], "not safe|too many")

    async def test_a_zip_with_a_comment_or_the_most_files_still_goes_in(self):
        self.put(files={"f%d" % i: "" for i in range(self.fy.ENTRIES - 2)})
        with zipfile.ZipFile(self.downloads / "lamp.zip", "a") as z:
            z.comment = b"made up"
        self.assertTrue((await self.look()).get("eligible"))

    async def test_a_name_too_long_for_the_disk_is_said_before_the_press(self):
        self.put(files={"x" * 256: "1"})
        self.assertRegex((await self.look())["error"], "not safe")

    async def test_what_changes_while_another_install_ends_is_seen(self):
        self.put()
        seen = await self.look()
        lock = self.fy.use("fy_catalog").jobs(self.fy.host).lock
        await lock.acquire()
        waiting = asyncio.create_task(self.install(seen))
        for _ in range(200):
            await asyncio.sleep(0.01)
            job = self.fy.use("fy_catalog").jobs(self.fy.host).last
            if job and job["label"].startswith("Waiting"):
                break
        own = self.downloads / "own"
        own.mkdir()
        self.installed().symlink_to(own)
        lock.release()
        self.assertEqual((await waiting)["code"], "linked")
        self.assertTrue(self.installed().is_symlink())

    async def test_a_plugin_made_for_1_0_goes_in(self):
        """1.0 asked for no more than an id and a name."""
        self.put(version=None)
        seen = await self.look()
        self.assertTrue(seen["eligible"])
        self.assertEqual((await self.install(seen))["ok"], "lamp")

    async def test_another_file_under_the_same_name_is_not_installed(self):
        self.put()
        seen = await self.look()
        self.put(files={"main.js": "something else"})
        self.assertEqual((await self.install(seen))["code"], "changed")
        self.assertFalse(self.installed().exists())

    async def test_nothing_goes_in_without_the_persons_yes(self):
        self.put()
        seen = await self.look()
        for more in ({"confirm": False}, {"identity": None}, {"identity": "x"}):
            self.assertIn("error", await self.install(seen, **more))
        self.assertFalse(self.installed().exists())

    async def test_a_link_inside_never_becomes_a_link(self):
        box = io.BytesIO(self.put())
        with zipfile.ZipFile(box, "a") as z:
            entry = zipfile.ZipInfo("notes.txt")
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(entry, "/etc/passwd")
        (self.downloads / "lamp.zip").write_bytes(box.getvalue())
        self.assertEqual((await self.install(await self.look()))["ok"], "lamp")
        self.assertFalse((self.installed() / "notes.txt").is_symlink())

    async def test_the_version_before_is_kept_and_can_come_back(self):
        self.loader.plugin("lamp", {"version": "1.0.0"}, main="old")
        self.put(files={"main.js": "new"})
        seen = await self.look()
        self.assertEqual((seen["installed"], seen["older"]), ("1.0.0", False))
        self.assertTrue((await self.install(seen))["updated"])
        self.assertEqual((self.installed() / "main.js").read_text(), "new")
        row = next(x for x in await self.loader.core("list") if x["id"] == "lamp")
        self.assertTrue(row["held"])
        self.assertNotIn("error", await self.loader.core("rollback", "lamp"))
        self.assertEqual((self.installed() / "main.js").read_text(), "old")

    async def test_an_update_found_for_the_version_before_is_forgotten(self):
        self.loader.plugin("lamp", {"version": "1.0.0"})
        state = self.fy.settings()
        self.fy.save(
            {**state, "updates": {"plugins": {"lamp": {"state": "update", "latest": "abcdef0"}}}}
        )
        self.assertEqual((await self.loader.core("update_news"))["plugins"], ["lamp"])
        self.put()
        self.assertEqual((await self.install(await self.look()))["ok"], "lamp")
        self.assertEqual((await self.loader.core("update_news"))["plugins"], [])

    async def test_plugins_get_none_of_these_folders(self):
        self.loader.plugin("lamp", {"version": "1.0.0"})
        self.put()
        for root in ("downloads", "desktop", "card"):
            reply = await self.loader.core("files_list", {"pid": "lamp", "root": root})
            self.assertEqual(reply["code"], "bad_root", root)
        listed = await self.loader.core("files_list", {"pid": "lamp"})
        self.assertFalse({"downloads", "desktop", "card"} & {x["id"] for x in listed["roots"]})

    async def test_only_the_picked_file_is_opened(self):
        self.put()
        self.put("other.zip", id="other")
        opened, real = [], os.open

        def watched(path, *args, **kwargs):
            opened.append(str(path))
            return real(path, *args, **kwargs)

        os.open = watched
        self.addCleanup(setattr, os, "open", real)
        await self.loader.core("file_places", {})
        self.assertEqual([x for x in opened if x.endswith(".zip")], [])
        await self.look()
        self.assertEqual([pathlib.Path(x).name for x in opened if x.endswith(".zip")], ["lamp.zip"])

    async def test_an_older_file_is_named_as_older(self):
        self.loader.plugin("lamp", {"version": "2.0.0"})
        self.put()
        self.assertTrue((await self.look())["older"])

    async def test_a_new_plugin_that_does_not_start_is_off_the_list(self):
        self.put(files={"backend.py": BROKEN})
        reply = await self.install(await self.look())
        self.assertIn("error", reply)
        self.assertFalse(os.path.lexists(self.installed()))
        self.assertEqual([x for x in await self.loader.core("list") if x["id"] == "lamp"], [])
        job = (await self.loader.core("catalog_job"))["job"]
        self.assertEqual((job["id"], job["state"]), ("lamp", "failed"))

    async def test_an_update_that_does_not_start_brings_the_old_one_back(self):
        self.loader.plugin("lamp", {"version": "1.0.0"}, main="old", backend=STARTS)
        self.put(files={"backend.py": BROKEN})
        reply = await self.install(await self.look())
        self.assertRegex(reply["error"], "you had are back")
        self.assertEqual((self.installed() / "main.js").read_text(), "old")

    async def test_a_full_disk_changes_nothing(self):
        self.loader.plugin("lamp", {"version": "1.0.0"}, main="old")
        self.put()
        seen = await self.look()

        def full(*args, **kwargs):
            raise OSError(28, "No space left on device")

        real, self.fy.stage_swap = self.fy.stage_swap, full
        self.addCleanup(setattr, self.fy, "stage_swap", real)
        self.assertEqual((await self.install(seen))["code"], "storage_full")
        self.assertEqual((self.installed() / "main.js").read_text(), "old")


if __name__ == "__main__":
    unittest.main()
