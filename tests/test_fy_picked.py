"""A plugin asks for a file or folder, the person picks it, and only that is open to it: in the whole service."""

import asyncio
import base64
import json
import os
import pathlib
import shutil
import sys
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE / "fixtures/j")]

import jharness as H

NEW = ("fy_reach.py", "fy_picked.py", "fy_choose.py", "fy-choose.js")
WINDOW = mock.Mock(
    core=None, coming=lambda pid: False
)  # Framey's window, which only has to be there.
FOR_THE_WINDOW = "choose_look choose_take choose_leave files_kept files_drop".split()


class Room(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader(files=H.repo_files_and(*NEW))
        self.addAsyncCleanup(self.loader.close)
        self.host, self.home = self.loader.fy.host, self.loader.home
        self.loader.fy.PANEL = True
        self.host.ui_sender = lambda: WINDOW
        for pid in ("viewer", "other"):
            self.loader.plugin(pid)
        self.drives = self.loader.base / "drives"
        self.card = self.drives / self.home.name / "CARD"
        self.card.mkdir(parents=True)
        reach = mock.patch.object(self.host.use("fy_reach"), "DRIVES", str(self.drives))
        mounted = mock.patch.object(self.host.use("fy_choose"), "is_drive", lambda path: True)
        for patch in (reach, mounted):
            patch.start()
            self.addCleanup(patch.stop)
        self.file = self.host.CONF.parent / "picked.json"
        self.said = []

        async def heard(plugin, name, payload):
            self.said.append((plugin, name, payload))

        self.host.notify_page = heard
        self.put("Pictures/cat.png", "cat")
        self.put("Pictures/notes.txt", "notes")

    def put(self, name, text="x", top=None):
        path = (top or self.home) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    async def asks(self, pid="viewer", **what):
        """The plugin asks. Gives its waiting answer and the question as the window hears it."""
        before = len(self.said)
        waiting = asyncio.ensure_future(self.loader.core("files_choose", {"pid": pid, **what}))
        async with asyncio.timeout(10):
            while len(self.said) == before and not waiting.done():
                await asyncio.sleep(0)
        self.addCleanup(waiting.cancel)
        return waiting, self.said[-1][2] if len(self.said) > before else None

    async def picks(self, folder, names=None, pid="viewer", **what):
        waiting, asked = await self.asks(pid, folder=names is None, **what)
        said = await self.window("take", asked, at=str(folder), names=names)
        self.assertEqual(said, {"ok": True})
        return (await waiting)["picked"]

    async def window(self, what, asked, **more):
        return await self.loader.core("choose_" + what, {"ticket": asked["ticket"], **more})

    async def plugin(self, method, pid="viewer", **what):
        return await self.loader.core(method, {"pid": pid, "id": pid, **what})

    def restart(self):
        """Framey starts anew and reads its file."""
        self.host.picked_files = None


class Asking(Room):
    async def test_the_pick_is_all_the_plugin_gets(self):
        waiting, asked = await self.asks(folder=True)
        self.assertEqual(
            (asked["plugin"], asked["folder"], asked["write"]), ("viewer", True, False)
        )
        seen = await self.window("look", asked, at=str(self.home / "Pictures"))
        self.assertEqual(seen["entries"], [])
        self.assertEqual(seen["left"], 2)
        await self.window("take", asked, at=seen["at"])
        got = (await waiting)["picked"]
        self.assertEqual([(x["name"], x["path"]) for x in got], [("Pictures", "")])
        self.assertNotIn(str(self.home), json.dumps(got))
        listed = await self.plugin("files_list", root=got[0]["root"])
        self.assertEqual([x["name"] for x in listed["entries"]], ["cat.png", "notes.txt"])
        read = await self.plugin("files_read", root=got[0]["root"], path="cat.png")
        self.assertEqual(read["text"], "cat")

    async def test_one_file_opens_that_file_and_not_the_one_beside_it(self):
        [got] = await self.picks(self.home / "Pictures", ["cat.png"])
        self.assertEqual((got["name"], got["path"]), ("cat.png", "cat.png"))
        self.assertEqual((await self.plugin("files_read", **got))["text"], "cat")
        beside = await self.plugin("files_read", root=got["root"], path="notes.txt")
        self.assertEqual(beside["code"], "not_picked")
        listed = await self.plugin("files_list", root=got["root"])
        self.assertEqual([x["name"] for x in listed["entries"]], ["cat.png"])

    async def test_only_framey_s_window_looks_and_answers(self):
        mine = self.host.new_tok("viewer")
        for method in FOR_THE_WINDOW:
            self.assertFalse(
                self.host.authorize({"method": method, "t": mine, "arg": {}})[0], method
            )
            ok = self.host.authorize({"method": method, "t": self.host.CORE_TOK, "arg": {}})[0]
            self.assertTrue(ok, method)
        for method in ("files_choose", "files_own", "files_read", "files_write"):
            ok, arg = self.host.authorize({"method": method, "t": mine, "arg": {"pid": "other"}})
            self.assertTrue(ok, method)
            self.assertEqual(arg["pid"], "viewer")

    async def test_another_plugin_gets_nothing_from_it(self):
        [got] = await self.picks(self.home / "Pictures")
        for method in ("files_list", "files_read"):
            back = await self.plugin(method, pid="other", root=got["root"], path="")
            self.assertEqual(back["code"], "not_picked", method)

    async def test_the_same_folder_again_is_the_same_permission(self):
        [one] = await self.picks(self.home / "Pictures")
        [two] = await self.picks(self.home / "Pictures")
        self.assertEqual(one["root"], two["root"])
        self.assertEqual(len((await self.plugin("files_own"))["picked"]), 1)

    async def test_several_files_at_once(self):
        got = await self.picks(self.home / "Pictures", ["cat.png", "notes.txt"], several=True)
        self.assertEqual([x["name"] for x in got], ["cat.png", "notes.txt"])
        self.assertEqual(len({x["root"] for x in got}), 1)
        waiting, asked = await self.asks()
        said = await self.window(
            "take", asked, at=str(self.home / "Pictures"), names=["cat.png", "notes.txt"]
        )
        self.assertEqual(said["code"], "bad_path")
        self.assertFalse(waiting.done())

    async def test_leaving_gives_nothing_and_a_window_that_is_shut_says_so(self):
        waiting, asked = await self.asks()
        await self.window("leave", asked)
        self.assertEqual(await waiting, {"picked": None})
        self.assertEqual((await self.window("take", asked))["code"], "late")
        self.loader.fy.PANEL = False
        waiting, asked = await self.asks()
        self.assertEqual((await waiting)["code"], "not_shown")
        self.assertIsNone(asked)

    async def test_without_a_window_the_plugin_hears_so_at_once(self):
        self.host.ui_sender = lambda: None  # Loading again, or gone.
        waiting = asyncio.ensure_future(self.loader.core("files_choose", {"pid": "viewer"}))
        self.addCleanup(waiting.cancel)
        self.assertEqual((await asyncio.wait_for(waiting, 2))["code"], "not_shown")

    async def test_whoever_asks_again_and_again_after_a_no_leaves_the_window_free(self):
        now = [100.0]
        self.host.mono = lambda: now[0]
        waiting, asked = await self.asks()
        await self.window("leave", asked)
        await waiting
        for _ in range(5):  # Each time a little less than a second after the last answer.
            now[0] += 0.9
            again, shown = await self.asks()
            self.assertEqual((await asyncio.wait_for(again, 5), shown), ({"picked": None}, None))
        _, shown = await self.asks("other")
        self.assertIsNotNone(shown, "This is about one plugin")
        await self.window("leave", shown)
        now[0] += 1.1
        _, shown = await self.asks()
        self.assertIsNotNone(shown, "Somebody who presses its button again")

    async def test_a_new_question_ends_the_old_one(self):
        old, first = await self.asks()
        new, second = await self.asks()
        self.assertEqual((await old)["code"], "replaced")
        self.assertEqual((await self.window("look", first))["code"], "late")
        self.assertIn("entries", await self.window("look", second))


class WhereItStarts(Room):
    async def look(self, **what):
        _, asked = await self.asks(**what)
        return await self.window("look", asked)

    async def test_it_starts_where_the_last_one_ended(self):
        self.assertEqual((await self.look())["at"], str(self.home))
        await self.picks(self.home / "Pictures", ["cat.png"])
        self.assertEqual((await self.look())["at"], str(self.home / "Pictures"))
        self.restart()
        self.assertEqual((await self.look())["at"], str(self.home / "Pictures"))

    async def test_a_plugin_can_start_in_what_it_has(self):
        [got] = await self.picks(self.home / "Pictures")
        (self.home / "Else").mkdir()
        await self.picks(self.home / "Else")
        self.assertEqual((await self.look(start=got["root"]))["at"], str(self.home / "Pictures"))
        seen = await self.look(start=str(self.home / "Pictures"))
        self.assertEqual(seen["at"], str(self.home / "Else"), "A path is none of its business")

    async def test_places_are_one_press_away_and_a_drive_has_its_name(self):
        (self.home / "Downloads").mkdir()
        seen = await self.look()
        places = {x["id"]: x["at"] for x in seen["places"]}
        self.assertEqual(places["home"], str(self.home))
        self.assertEqual(places["downloads"], str(self.home / "Downloads"))
        self.assertEqual(places["drive"], str(self.card))
        (self.drives / self.home.name / "STICK").mkdir()
        seen = await self.look()
        self.assertEqual({x["id"] for x in seen["places"]}, {"home", "downloads", "drives"})

    async def test_whoever_chooses_a_file_is_not_told_about_choosing_the_folder(self):
        for what, words in (({}, None), ({"folder": True}, "home_to_change")):
            _, asked = await self.asks(write=True, **what)
            seen = await self.window("look", asked, at=str(self.home))
            self.assertEqual(seen["refusal"], words)
        _, asked = await self.asks(write=True)
        self.assertEqual((await self.window("look", asked, at="/usr"))["refusal"], "system")

    async def test_the_system_is_shown_as_such(self):
        _, asked = await self.asks()
        seen = await self.window("look", asked, at="/usr")
        self.assertTrue(seen["system"])
        _, asked = await self.asks(folder=True, write=True)
        self.assertEqual((await self.window("look", asked, at="/usr"))["refusal"], "system")
        said = await self.window("take", asked, at="/usr")
        self.assertEqual(said["code"], "system")

    async def test_the_games_of_steam_are_one_press_away(self):
        self.put(".local/share/Steam/steamapps/common/Made Up Game/save.dat")
        (self.home / ".steam").mkdir()
        (self.home / ".steam/steam").symlink_to(self.home / ".local/share/Steam")
        seen = await self.look()
        games = [x["at"] for x in seen["places"] if x["id"] == "games"]
        self.assertEqual(games, [str(self.home / ".local/share/Steam/steamapps/common")])

    async def test_a_folder_that_cannot_be_changed_says_so_before_the_press(self):
        folder = self.home / "Pictures"
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        _, asked = await self.asks(folder=True, write=True)
        seen = await self.window("look", asked, at=str(folder))
        self.assertEqual(seen["refusal"], "not_to_change")
        back = await self.window("take", asked, at=str(folder))
        self.assertEqual(back["code"], "not_to_change")
        _, asked = await self.asks(folder=True)
        self.assertIsNone((await self.window("look", asked, at=str(folder)))["refusal"])


class Hostile(Room):
    async def test_no_way_out_of_a_picked_folder(self):
        self.put("secret.txt", "secret")
        (self.home / "Pictures/out.txt").symlink_to(self.home / "secret.txt")
        (self.home / "Pictures/up").symlink_to(self.home)
        [got] = await self.picks(self.home / "Pictures", write=True)
        ways = ["../secret.txt", "/etc/passwd", "a/../../secret.txt", "./cat.png", "a//b", "x\0y"]
        for path in ways:
            for method in ("files_read", "files_list", "files_write"):
                back = await self.plugin(method, root=got["root"], path=path, text="x")
                self.assertEqual(back["code"], "bad_path", (method, path))
        for path in ("out.txt", "up/secret.txt"):
            back = await self.plugin("files_read", root=got["root"], path=path)
            self.assertEqual(back["code"], "not_picked", path)
        back = await self.plugin("files_write", root=got["root"], path="up/new.txt", text="x")
        self.assertEqual(back["code"], "not_picked")
        back = await self.plugin("files_write", root=got["root"], path="out.txt", text="x")
        self.assertEqual(back["code"], "not_file")
        self.assertEqual((self.home / "secret.txt").read_text(), "secret")

    async def test_a_folder_that_became_a_link_afterwards(self):
        self.put("Other/cat.png", "other")
        [got] = await self.picks(self.home / "Pictures")
        shutil.rmtree(self.home / "Pictures")
        (self.home / "Pictures").symlink_to(self.home / "Other")
        back = await self.plugin("files_read", root=got["root"], path="cat.png")
        self.assertEqual(back["code"], "not_there")

    async def test_secrets_stay_closed_inside_a_picked_home(self):
        self.put(".ssh/id", "key")
        self.put(".config/framey/x.json", "x")
        [got] = await self.picks(self.home)
        listed = await self.plugin("files_list", root=got["root"], hidden=True)
        names = [x["name"] for x in listed["entries"]]
        self.assertNotIn(".ssh", names)
        self.assertNotIn("framey", names)
        for path in (".ssh/id", ".config/framey/x.json", "framey/framey.py"):
            back = await self.plugin("files_read", root=got["root"], path=path)
            self.assertEqual(back["code"], "private", path)
        _, asked = await self.asks()
        said = await self.window("take", asked, at=str(self.home / ".ssh"), names=["id"])
        self.assertEqual(said["code"], "private")
        self.assertEqual(
            (await self.window("look", asked, at=str(self.home / ".ssh")))["code"], "private"
        )

    async def test_a_drive_that_is_pulled_out_and_put_back(self):
        self.put("film.txt", "film", top=self.card)
        [got] = await self.picks(self.card)
        away = self.loader.base / "away"
        self.card.rename(away)
        back = await self.plugin("files_read", root=got["root"], path="film.txt")
        self.assertEqual(back["code"], "not_there")
        self.assertFalse((await self.plugin("files_own"))["picked"][0]["here"])
        self.restart()
        away.rename(self.card)
        back = await self.plugin("files_read", root=got["root"], path="film.txt")
        self.assertEqual(back["text"], "film")

    async def test_a_number_that_could_not_be_read_at_first_is_added(self):
        number = [""]
        with mock.patch.object(self.host.use("fy_reach"), "card", lambda path: number[0]):
            [first] = await self.picks(self.card)
            number[0] = "0000-0001"
            [second] = await self.picks(self.card)
            self.assertEqual(second["root"], first["root"], "One line on the page, not two")
            number[0] = "0000-0002"
            [other] = await self.picks(self.card)
            self.assertNotEqual(other["root"], first["root"])

    async def test_another_card_of_the_same_name_is_another_card(self):
        self.put("Movies/film.txt", "mine", top=self.card)
        number = ["AAAA-0001"]
        with mock.patch.object(self.host.use("fy_reach"), "card", lambda path: number[0]):
            [got] = await self.picks(self.card / "Movies")
            number[0] = "BBBB-0002"
            back = await self.plugin("files_read", root=got["root"], path="film.txt")
            self.assertEqual(back["code"], "not_there")
            [other] = await self.picks(self.card / "Movies")
            self.assertNotEqual(other["root"], got["root"])
            number[0] = "AAAA-0001"
            self.restart()
            back = await self.plugin("files_read", root=got["root"], path="film.txt")
            self.assertEqual(back["text"], "mine")

    async def test_a_name_that_is_no_valid_text_survives_a_restart(self):
        folder = os.fsdecode(os.fsencode(self.home) + b"/bad\xff")
        os.mkdir(folder)
        self.put("a.txt", "a", top=pathlib.Path(folder))
        [got] = await self.picks(folder)
        self.restart()
        back = await self.plugin("files_read", root=got["root"], path="a.txt")
        self.assertEqual(back["text"], "a")


class Changing(Room):
    async def test_writing_needs_the_question_to_have_said_so(self):
        [got] = await self.picks(self.home / "Pictures")
        back = await self.plugin("files_write", root=got["root"], path="new.txt", text="x")
        self.assertEqual(back["code"], "only_read")
        [more] = await self.picks(self.home / "Pictures", write=True)
        self.assertEqual(more["root"], got["root"])
        data = base64.b64encode(b"\0\1").decode()
        back = await self.plugin("files_write", root=got["root"], path="new.bin", b64=data)
        self.assertEqual(back, {"ok": True, "bytes": 2})
        self.assertEqual((self.home / "Pictures/new.bin").read_bytes(), b"\0\1")
        self.assertEqual(
            sorted(os.listdir(self.home / "Pictures")), ["cat.png", "new.bin", "notes.txt"]
        )

    async def test_a_file_that_cannot_be_written_stays_as_it_was(self):
        [got] = await self.picks(self.home / "Pictures", write=True)
        with mock.patch("os.replace", side_effect=OSError(5, "made up")):
            back = await self.plugin("files_write", root=got["root"], path="cat.png", text="dog")
        self.assertEqual(back["code"], "not_written")
        self.assertEqual((self.home / "Pictures/cat.png").read_text(), "cat")
        self.assertEqual(sorted(os.listdir(self.home / "Pictures")), ["cat.png", "notes.txt"])

    async def test_a_file_that_the_person_made_read_only_stays(self):
        [got] = await self.picks(self.home / "Pictures", write=True)
        file = self.home / "Pictures/notes.txt"
        file.chmod(0o444)
        back = await self.plugin("files_write", root=got["root"], path="notes.txt", text="gone")
        self.assertEqual(back["code"], "denied")
        self.assertEqual(file.read_text(), "notes")
        self.assertEqual(sorted(os.listdir(self.home / "Pictures")), ["cat.png", "notes.txt"])

    async def test_a_write_under_way_does_not_land_after_it_was_taken_back(self):
        [got] = await self.picks(self.home / "Pictures", write=True)
        real, once = os.fsync, [1]

        def taken_back(fd):
            real(fd)
            if once:  # Framey's own list is written the same way.
                once.pop()
                self.host.picked_files.forget("viewer", got["root"])

        with mock.patch("os.fsync", taken_back):
            back = await self.plugin("files_write", root=got["root"], path="cat.png", text="dog")
        self.assertEqual(back["code"], "not_picked")
        self.assertEqual((self.home / "Pictures/cat.png").read_text(), "cat")
        self.assertEqual(sorted(os.listdir(self.home / "Pictures")), ["cat.png", "notes.txt"])

    async def test_the_whole_home_is_never_there_to_change(self):
        _, asked = await self.asks(folder=True, write=True)
        said = await self.window("take", asked, at=str(self.home))
        self.assertEqual(said["code"], "home_to_change")


class Reading(Room):
    async def test_a_backend_learns_the_real_place_and_a_page_does_not(self):
        [got] = await self.picks(self.home / "Pictures")
        files = self.host.use("fy_files")
        mine = await files.hostcall(self.host, "viewer", {"picked": True})
        self.assertEqual(mine["picked"][0]["path"], str(self.home / "Pictures"))
        self.assertEqual(await files.hostcall(self.host, "other", {"picked": True}), {"picked": []})
        listed = await files.hostcall(self.host, "viewer", {"root": got["root"]})
        self.assertEqual(len(listed["entries"]), 2)
        for method in ("files_own", "files_list"):
            page = await self.plugin(method, root=got["root"], picked=True)
            self.assertNotIn(str(self.home), json.dumps(page), method)

    async def test_a_picture_from_a_picked_folder_can_be_shown(self):
        [got] = await self.picks(self.home / "Pictures", ["cat.png"])
        back = await self.plugin("resource", root=got["root"], path="cat.png")
        self.assertIn("url", back)
        beside = await self.plugin("resource", root=got["root"], path="notes.txt")
        self.assertEqual(beside["code"], "not_picked")

    async def test_a_slow_drive_does_not_hold_framey_up(self):
        [got] = await self.picks(self.home / "Pictures", ["cat.png"])
        part, turns = self.host.use("fy_picked"), 0
        real = part.place

        def slow(*what):
            time.sleep(0.5)
            return real(*what)

        with mock.patch.object(part, "place", slow):
            asked = asyncio.ensure_future(self.plugin("resource", root=got["root"], path="cat.png"))
            while not asked.done():
                await asyncio.sleep(0.02)
                turns += 1
        self.assertIn("url", await asked)
        self.assertGreater(turns, 5, "Everything else waited for the drive")

    async def test_a_long_file_is_read_in_pieces_and_no_letter_is_torn(self):
        text = "aä€" * 5
        self.put("Pictures/long.txt", text)
        [got] = await self.picks(self.home / "Pictures")
        at, out, more = 0, "", True
        while more:
            piece = await self.plugin(
                "files_read", root=got["root"], path="long.txt", max_bytes=4, **{"from": at}
            )
            out, at, more = out + piece["text"], at + piece["bytes"], piece["truncated"]
        self.assertEqual(out, text)
        (self.home / "Pictures/raw.bin").write_bytes(b"\xff\0\1")
        raw = await self.plugin("files_read", root=got["root"], path="raw.bin")
        self.assertEqual(base64.b64decode(raw["b64"]), b"\xff\0\1")
        folder = await self.plugin("files_read", root=got["root"], path="")
        self.assertEqual(folder["code"], "not_file")

    async def test_ten_thousand_files_in_one_folder(self):
        many = self.home / "Many"
        many.mkdir()
        for n in range(10001):
            (many / ("%05d.txt" % n)).touch()
        _, asked = await self.asks()
        since = time.monotonic()
        seen = await self.window("look", asked, at=str(many))
        self.assertLess(time.monotonic() - since, 3)
        self.assertEqual((len(seen["entries"]), seen["more"]), (10000, True))
        self.assertLess(len(json.dumps(seen)), 4 << 20, "One message to the window holds it")
        found = await self.window("look", asked, at=str(many), find="10000")
        self.assertEqual([x["name"] for x in found["entries"]], ["10000.txt"])


class TakingBack(Room):
    async def test_it_holds_at_once_and_after_a_restart(self):
        [got] = await self.picks(self.home / "Pictures")
        kept = (await self.loader.core("files_kept", {"id": "viewer"}))["picked"]
        self.assertEqual((kept[0]["name"], kept[0]["where"]), ("Pictures", "~/Pictures"))
        said = await self.loader.core("files_drop", {"id": "viewer", "root": got["root"]})
        self.assertEqual(said, {"ok": True})
        for again in (False, True):
            if again:
                self.restart()
            back = await self.plugin("files_read", root=got["root"], path="cat.png")
            self.assertEqual(back["code"], "not_picked")

    async def test_what_cannot_be_saved_is_no_permission(self):
        waiting, asked = await self.asks(folder=True)
        with mock.patch.object(
            self.host.use("fy_picked"), "write_json_atomic", side_effect=OSError
        ):
            said = await self.window("take", asked, at=str(self.home / "Pictures"))
        self.assertEqual(said["code"], "not_saved")
        self.assertEqual((await self.plugin("files_own"))["picked"], [])
        self.assertFalse(waiting.done(), "The person can try again")

    async def test_removing_the_plugin_takes_everything_back(self):
        await self.picks(self.home / "Pictures")
        await self.loader.core("uninstall", {"id": "viewer"})
        self.assertNotIn("viewer", json.loads(self.file.read_text())["plugins"])

    async def test_a_damaged_file_opens_nothing_and_is_kept(self):
        self.file.write_text('{"version": 1, "plugins": {"viewer": [{"root": "picked-1"')
        self.restart()
        self.assertEqual((await self.plugin("files_own"))["picked"], [])
        await self.picks(self.home / "Pictures")
        self.assertEqual(
            len([x for x in self.file.parent.iterdir() if x.name.startswith("picked")]), 2
        )

    async def test_the_list_of_plugins_says_who_has_something(self):
        async def has():
            plugins = await self.loader.core("list")
            return {x["id"]: x["picked"] for x in plugins if x["id"] in ("viewer", "other")}

        self.assertEqual(await has(), {"viewer": False, "other": False})
        await self.picks(self.home / "Pictures")
        self.assertEqual(await has(), {"viewer": True, "other": False})


class Decky(Room):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.loader.fy.decky_managed = self.host.decky_managed = lambda meta: True
        self.host.enabled = lambda pid: True

    async def test_it_gets_whole_paths_and_nothing_is_kept_but_the_place(self):
        [got] = await self.picks(self.home / "Pictures", ["cat.png"])
        path = str(self.home / "Pictures/cat.png")
        facts = os.stat(path)
        about = {"size": 3, "modified": int(facts.st_mtime), "created": int(facts.st_ctime)}
        self.assertEqual(got, {"path": path, "realpath": path, **about})
        self.assertEqual((await self.loader.core("files_kept", {"id": "viewer"}))["picked"], [])
        _, asked = await self.asks()
        self.assertEqual((await self.window("look", asked))["at"], str(self.home / "Pictures"))

    async def test_the_home_of_a_steam_deck_is_this_home(self):
        deck = str(self.home.with_name("deck"))
        _, asked = await self.asks(start=deck + "/Pictures")
        seen = await self.window("look", asked)
        self.assertEqual((seen["at"], seen["missing"]), (str(self.home / "Pictures"), ""))

    async def test_a_starting_folder_that_is_gone_is_named(self):
        _, asked = await self.asks(start=str(self.home / "Pictures/Made up/deeper"))
        seen = await self.window("look", asked)
        self.assertEqual((seen["at"], seen["missing"]), (str(self.home / "Pictures"), "deeper"))

    def own(self, pid="viewer"):
        return self.host.dirs(pid)

    async def test_it_picks_from_its_own_folders_as_on_decky(self):
        # CSS Loader begins in its themes and takes nothing from elsewhere.
        for top in (self.own().data / "decky-home/themes/Blue", self.own().config):
            picture = self.put("bright.png", top=top)
            waiting, asked = await self.asks(start=str(picture.parent))
            seen = await self.window("look", asked)
            self.assertEqual((seen["at"], seen["missing"]), (str(picture.parent), ""))
            self.assertEqual([x["name"] for x in seen["entries"]], ["bright.png"])
            said = await self.window("take", asked, at=seen["at"], names=["bright.png"])
            self.assertEqual(said, {"ok": True})
            self.assertEqual((await waiting)["picked"][0]["path"], str(picture))

    async def test_going_up_from_its_own_folder_passes_what_is_closed(self):
        self.put("x.png", top=self.own().data)
        _, asked = await self.asks(start=str(self.own().data))
        seen = await self.window("look", asked)
        self.assertEqual(seen["up"], str(self.home / ".local/share"))

    async def test_the_folders_of_others_and_framey_s_own_stay_closed(self):
        self.put("mine.txt", top=self.own().data)
        closed = [
            self.put("secret.txt", top=self.own("other").data / "decky-home/settings"),
            self.put("secret.txt", top=self.own("other").config),
            self.put("secret.txt", top=self.own("viewer-two").data),
            self.put("more.json", top=self.host.CONF.parent),
            self.put("extra.js", top=self.host.PLUGINS / "other"),
            self.put(".ssh/id_made_up"),
        ]
        for file in closed:
            _, asked = await self.asks(start=str(file.parent))
            self.assertNotEqual((await self.window("look", asked))["at"], str(file.parent))
            for what in ("look", "take"):
                back = await self.window(what, asked, at=str(file.parent), names=[file.name])
                self.assertEqual(back["code"], "private", (what, file))

    async def test_a_link_in_its_own_folder_opens_nothing_else(self):
        secret = self.put("secret.txt", top=self.own("other").data)
        self.put("mine.txt", top=self.own().data)
        (self.own().data / "way").symlink_to(secret.parent)
        _, asked = await self.asks(start=str(self.own().data))
        seen = await self.window("look", asked)
        self.assertEqual([x["name"] for x in seen["entries"]], ["mine.txt"])
        back = await self.window(
            "take", asked, at=str(self.own().data / "way"), names=["secret.txt"]
        )
        self.assertEqual(back["code"], "private")

    async def test_its_own_folder_as_a_link_to_the_keys_opens_no_keys(self):
        key = self.put(".ssh/id_made_up")
        self.own().data.parent.mkdir(parents=True, exist_ok=True)
        self.own().data.symlink_to(key.parent)
        _, asked = await self.asks()
        for at in (self.own().data, key.parent):
            back = await self.window("take", asked, at=str(at), names=[key.name])
            self.assertEqual(back["code"], "private")


class OlderPlugins(Room):
    async def test_a_plugin_made_for_framey_does_not_look_in_there(self):
        file = self.put("mine.txt", top=self.host.dirs("viewer").data)
        _, asked = await self.asks()
        back = await self.window("take", asked, at=str(file.parent), names=[file.name])
        self.assertEqual(back["code"], "private", "It has the root data for that")

    async def test_folders_named_beforehand_work_as_before(self):
        shared = self.put("Shared/a.txt").parent
        # What the settings say. They take only folders under /home, and a test's home is elsewhere.
        with mock.patch.object(self.host.use("fy_files"), "_extra", return_value=[str(shared)]):
            listed = await self.plugin("files_list")
        self.assertIn("shared", [x["id"].casefold() for x in listed["roots"]])
        self.assertFalse(self.file.exists(), "Nobody picked anything, so there is no file")

    async def test_without_the_new_part_everything_else_goes_on(self):
        self.host.MODS["fy_picked"] = None
        self.assertEqual(
            (await self.plugin("files_list", root="picked-000000000000"))["code"], "bad_root"
        )
        self.assertGreater(len(await self.loader.core("list")), 1)


if __name__ == "__main__":
    unittest.main()
