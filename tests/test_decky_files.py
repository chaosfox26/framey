"""Choosing a file for a Decky plugin: its own helper lists the folders, Framey's picker shows them."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_decky_backend_limits as limits
from decky_runtime.compat import decky_files

DECK = os.path.join("/home", "deck")


class Folders(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "person"
        (self.home / "Downloads/old").mkdir(parents=True)
        (self.home / "Downloads/a.png").write_text("a")
        (self.home / "Downloads/b.txt").write_text("b")
        (self.home / ".hidden").mkdir()
        (self.home / "out").symlink_to("/etc")

    def ask(self, **question):
        return decky_files.answer(question, self.home)

    def test_the_first_question_names_the_places(self):
        reply = self.ask(list={"root": None, "path": ""})
        self.assertEqual(reply["roots"][0], {"id": "Home", "label": "Home"})
        self.assertEqual((reply["root"], reply["entries"], reply["parent"]), ("", [], None))

    def test_a_folder_is_listed_for_the_picker(self):
        reply = self.ask(list={"root": "Home", "path": "Downloads", "exts": ["png"]})
        self.assertEqual([(e["name"], e["type"]) for e in reply["entries"]], [("old", "dir"), ("a.png", "file")])
        self.assertEqual(reply["parent"], "")
        folders = self.ask(list={"root": "Home", "path": "Downloads", "dirs_only": True})
        self.assertEqual([e["name"] for e in folders["entries"]], ["old"])
        names = lambda **more: [e["name"] for e in self.ask(list={"root": "Home", "path": "", **more})["entries"]]
        self.assertNotIn(".hidden", names())
        self.assertIn(".hidden", names(hidden=True))

    def test_the_start_folder_is_found_again_under_its_place(self):
        starts = {
            str(self.home / "Downloads"): "Downloads",
            os.path.join(DECK, "Downloads"): "Downloads",  # Written into many plugins.
            DECK: "",
            str(self.home / "Downloads/a.png"): "Downloads",
            str(self.home / "Downloads/gone/deeper"): "Downloads",
            "~/Downloads": "Downloads",
            "/etc": "",
            "": "",
        }
        for given, path in starts.items():
            self.assertEqual(self.ask(start=given), {"root": "Home", "path": path}, given)
        for odd in (None, 5, "\0", ["x"], str(self.home / "Downloads/../..")):
            self.assertEqual(self.ask(start=odd), {"root": "Home", "path": ""}, odd)

    def test_what_was_chosen_gets_its_whole_path(self):
        (self.home / "again").symlink_to(self.home / "Downloads")
        self.assertEqual(
            self.ask(chosen={"root": "Home", "path": "again/a.png"}),
            {"path": str(self.home / "again/a.png"), "realpath": str(self.home / "Downloads/a.png")},
        )

    def test_links_to_folders_can_be_opened_and_broken_ones_are_shown_as_no_file(self):
        (self.home / "games").symlink_to(self.home / "Downloads")
        (self.home / "lost").symlink_to(self.home / "nowhere")
        kinds = {e["name"]: e["type"] for e in self.ask(list={"root": "Home", "path": ""})["entries"]}
        self.assertEqual((kinds["games"], kinds["lost"]), ("dir", "other"))
        self.assertTrue(self.ask(list={"root": "Home", "path": "games"})["entries"])

    def test_a_very_full_folder_is_shortened_and_says_so(self):
        for number in range(decky_files.SHOWN + 1):
            (self.home / "Downloads/old" / str(number)).touch()
        reply = self.ask(list={"root": "Home", "path": "Downloads/old"})
        self.assertEqual((len(reply["entries"]), reply["truncated"]), (decky_files.SHOWN, True))

    def test_faults_come_back_as_words(self):
        for question in (
            {"list": {"root": "Home", "path": "gone"}},
            {"list": {"root": "Home", "path": "../.."}},
            {"list": {"root": "Home", "path": "out"}},
            {"list": {"root": "Elsewhere", "path": ""}},
            {"chosen": {"root": "Home", "path": "out/passwd"}},
            {"chosen": None},
            {"other": 1},
        ):
            reply = decky_files.answer(question, self.home)
            self.assertTrue(reply["error"] and reply["code"], question)


class ThroughTheHelper(limits.ImportedCase):
    async def test_a_plugins_helper_answers_beside_its_own_calls(self):
        self.install("one")
        Path(self.host.HOME, "Music").mkdir(parents=True)
        question = {"files": {"start": os.path.join(DECK, "Music")}}
        reply = await self.supervisor.call("one", "framey_files", question)
        self.assertEqual(reply, {"root": "Home", "path": "Music"})
        self.assertTrue(await self.call("one", "ping"))


if __name__ == "__main__":
    unittest.main()
