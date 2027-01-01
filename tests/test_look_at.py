"""The tool that looks at a plugin for the Store, with made-up plugins, lists and projects. Nothing of them is run here:
tests/test_look_open.py does that, in the closed room."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import look_at
import look_checks
import look_open
import look_page
from fy_catalog_notes import CHECKS, read_looks

META = {"id": "lamp", "name": "Lamp", "version": "1.0.0", "api": 1, "platform": ["linux-aarch64"]}
FINE = {"end": "fine", "names": []}


def elf(machine):
    """The first bytes of a compiled program: 183 is the headset's processor, 62 a computer's."""
    head = bytearray(64)
    head[:7] = b"\x7fELF\x02\x01\x01"
    head[16:18], head[18:20] = (2).to_bytes(2, "little"), machine.to_bytes(2, "little")
    head[20:24], head[52:54] = (1).to_bytes(4, "little"), (64).to_bytes(2, "little")
    return bytes(head)


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-look-at-")
        self.addCleanup(temporary.cleanup)
        self.top = Path(temporary.name)

    def package(self, files=(), where="package", **meta):
        folder = self.top / where
        for name, text in {
            "plugin.json": json.dumps({**META, **meta}),
            "main.js": "Framey.register({});",
            **dict(files),
        }.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(text if isinstance(text, bytes) else text.encode())
        return folder


class Checks(Folder):
    def look(self, files=(), entry=None, proven=True, **meta):
        folder = self.top / str(len(list(self.top.iterdir())))
        self.package(files, folder.name, **meta)
        return look_checks.look(
            folder, {"id": "lamp", "version": "1.0.0", **(entry or {})}, proven
        )[0]

    def test_a_small_plugin_with_nothing_special_is_fine(self):
        self.assertEqual(
            self.look(),
            dict.fromkeys(
                ("files", "package", "asks", "internet", "programs", "old", "large"), FINE
            ),
        )

    def test_the_files_count_only_when_they_are_those_of_the_commit_on_the_list(self):
        self.assertEqual(self.look(proven=False)["files"], {"end": "not_run", "why": "proof"})
        for wrong in ({"id": "other"}, {"version": "1.0.1"}):
            self.assertEqual(self.look(entry=wrong)["files"]["end"], "fault")

    def test_what_the_checker_refuses_went_wrong(self):
        self.assertEqual(self.look({"backend.py": "def call(:"})["package"]["end"], "fault")
        self.assertEqual(self.look(icon="assets/none.png")["package"]["end"], "note")

    def test_everything_it_asks_for_is_named(self):
        self.assertEqual(
            self.look(entry={"administrator": {"service": "x"}})["asks"],
            {"end": "note", "names": ["administrator"]},
        )
        asked = self.look(steam={"page": "steam.js"}, home=["lamp"], backend={"keepalive": True})[
            "asks"
        ]
        self.assertEqual(asked, {"end": "note", "names": ["steam", "home", "keepalive"]})

    def test_a_program_that_starts_by_itself_is_named_too(self):
        for key in ("keepalive", "start_with_framey", "start_on_wake"):
            with self.subTest(key):
                asks = self.look({"backend.py": ""}, backend={key: True})["asks"]
                self.assertEqual(asks, {"end": "note", "names": ["keepalive"]})

    def test_addresses_and_ways_to_the_internet_are_named_with_their_file(self):
        found = self.look(
            {
                "main.js": 'fetch("https://Lamp.example.com/a"); fetch("https://lamp.example.com/b"); const n = "http://www.w3.org/2000/svg";',
                "backend.py": "import urllib.request\nurllib.request.urlopen(address)",
                "get.sh": "curl $1",
                "README.md": "https://words.example.org",
            }
        )["internet"]
        self.assertEqual(
            found,
            {
                "end": "note",
                "names": [
                    "urllib.request (backend.py)",
                    "lamp.example.com (main.js)",
                    "curl (get.sh)",
                ],
            },
        )

    def test_a_program_for_another_processor_went_wrong_unless_the_right_one_is_there_too(self):
        wrong = self.look({"lib/tool": elf(62)})["programs"]
        self.assertEqual(wrong, {"end": "fault", "names": ["lib/tool (x86_64)"]})
        both = self.look({"lib/tool": elf(62), "lib/arm": elf(183)})["programs"]
        self.assertEqual(both, {"end": "note", "names": ["lib/arm (aarch64)", "lib/tool (x86_64)"]})

    def test_scripts_packed_files_and_code_that_starts_programs_are_named(self):
        found = self.look(
            {"set-up.sh": "true", "more.zip": b"PK", "backend.py": "import os\nos.system('x')"}
        )["programs"]
        self.assertEqual(
            found, {"end": "note", "names": ["more.zip", "set-up.sh", "os.system (backend.py)"]}
        )

    def test_old_plugins_and_what_python_no_longer_has(self):
        folder = self.top / "old"
        self.package(
            {"backend.py": "import imp\nfrom . import telnetlib\nasync def call(m, a): pass"}, "old"
        )
        (folder / "plugin.json").write_text('{"id": "lamp", "name": "Lamp", "version": "1.0.0"}')
        found = look_checks.look(folder, META, True)[0]
        self.assertEqual(found["old"], {"end": "note", "names": ["Framey 1.0", "imp (backend.py)"]})
        self.assertEqual(found["package"], FINE, "that no api is named is said by `old` alone")

    def test_a_large_file_is_named(self):
        self.assertEqual(
            self.look({"assets/a.bin": bytes(2_100_000)})["large"],
            {"end": "note", "names": ["assets/a.bin (2.1 MB)"]},
        )

    def test_many_findings_are_counted_and_framey_can_read_them(self):
        names = look_checks._result("n%d" % n for n in range(30))["names"]
        self.assertEqual((len(names), names[-1]), (12, "+ 19"))

    def test_a_link_is_refused_and_the_fingerprint_is_about_names_and_content(self):
        first, second = self.package(where="a"), self.package(where="b")
        prints = [look_checks.look(folder, META, True)[1] for folder in (first, second)]
        self.assertEqual(prints[0], prints[1])
        (second / "main.js").rename(second / "main2.js")
        self.assertNotEqual(look_checks.look(second, META, True)[1], prints[0])
        (first / "more").symlink_to("/etc")
        with self.assertRaisesRegex(ValueError, "more is a link"):
            look_checks.look(first, META, True)


class Listed(Folder):
    def setUp(self):
        super().setUp()
        self.copy = self.top / "project"
        self.package({"old.txt": "left out"}, "project/lamp")
        (self.copy / ".gitattributes").write_text("/lamp/old.txt export-ignore\n")
        self.git("init", "-q")
        self.commit = self.commit_all()
        fan = {
            "id": "fan",
            "name": "Fan",
            "kind": "setup",
            "source": {"repository": "https://github.com/example/fan"},
        }
        self.plugins = [self.entry(), fan]
        (self.top / "docs").mkdir()
        self.desk = look_at.Desk(self.top / "index.json", self.top / "docs/looked-at.md")
        self.list()
        self.ended = {"end": "fine", "names": []}
        opened = mock.patch.object(look_open, "opened", side_effect=lambda *_: self.ended)
        self.opened = opened.start()
        self.addCleanup(mock.patch.stopall)

    def git(self, *arg):
        who = [
            "-c",
            "user.name=Made up",
            "-c",
            "user.email=made-up@example.com",
            "-c",
            "commit.gpgsign=false",
        ]
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        run = subprocess.run(
            ["git", "-C", str(self.copy), *who, *arg],
            env=clean,
            check=True,
            capture_output=True,
            text=True,
        )
        return run.stdout.strip()

    def commit_all(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "Made up")
        return self.git("rev-parse", "HEAD")

    def entry(self, version="1.0.0"):
        source = {
            "repository": "https://github.com/example/lamp",
            "commit": self.commit,
            "path": "lamp",
        }
        return {
            "id": "lamp",
            "name": "Lamp",
            "version": version,
            "kind": "plugin",
            "source": source,
        }

    def list(self):
        self.desk.list.write_text(
            json.dumps({"schema": 1, "name": "Made up", "plugins": self.plugins})
        )

    def run_tool(self, *arg):
        return look_at.main([str(x) for x in arg], self.desk)

    def looks(self):
        looks, refused = read_looks(json.loads(self.desk.notes.read_text()))
        self.assertEqual(refused, 0)
        return looks

    def test_one_command_writes_the_result_and_the_page(self):
        before = self.desk.list.read_text()
        (self.copy / "lamp/main.js").write_text("changed since, and not on the list")
        said = self.run_tool("run", "lamp", self.copy)
        self.assertIn("nothing stood out", said)
        self.assertIn("None of this says that the plugin is safe", said)
        (look,) = self.looks()
        self.assertEqual({x["end"] for x in look["checks"].values()}, {"fine"})
        self.assertEqual((look["commit"], look["day"]), (self.commit, look_at.today()))
        self.assertEqual(self.desk.list.read_text(), before, "the list itself stays as it is")
        self.assertEqual(self.desk.problems(), [])
        page = self.desk.page.read_text()
        self.assertIn("## Lamp 1.0.0\n", page)
        self.assertIn("https://github.com/example/lamp/tree/%s/lamp" % self.commit, page)
        self.assertIn("No person has written down yet that they read this version.", page)
        self.assertIn("## Fan\n\nNot looked at here", page)

    def test_the_store_gets_and_the_tool_reads_the_same_files(self):
        folder = look_checks.unpack(self.copy, self.commit, "lamp", self.top / "out")
        self.assertEqual(sorted(x.name for x in folder.iterdir()), ["main.js", "plugin.json"])
        for commit, path in (("0" * 40, "lamp"), (self.commit, "other")):
            with self.assertRaises(ValueError):
                look_checks.unpack(self.copy, commit, path, self.top / ("no-" + path))

    def test_a_copy_that_lacks_files_is_not_called_the_same(self):
        for number in range(30):
            (self.copy / "lamp" / ("tone-%02d.txt" % number)).write_text("made up %d" % number)
        (
            self.copy / "lamp/silence"
        ).touch()  # Then git's pieces end between two files, which looks whole.
        self.commit = self.plugins[0]["source"]["commit"] = self.commit_all()
        self.list()
        for number in range(30):  # Wherever git stops, no part of a package passes for the whole.
            lost = self.git("rev-parse", "HEAD:lamp/tone-%02d.txt" % number)
            file = self.copy / ".git/objects" / lost[:2] / lost[2:]
            kept = file.read_bytes()
            file.chmod(0o600)
            file.unlink()
            with self.subTest(number), self.assertRaisesRegex(ValueError, "is not in"):
                self.run_tool("run", "lamp", self.copy)
            self.assertFalse(self.desk.notes.exists())
            file.write_bytes(kept)
        self.run_tool("run", "lamp", self.copy)

    def test_nothing_that_the_copy_sets_up_for_git_is_run(self):
        ran = self.top / "ran"
        (self.copy / ".gitattributes").write_text("* filter=made-up\n")
        self.commit = self.plugins[0]["source"]["commit"] = self.commit_all()
        self.list()
        self.git("config", "filter.made-up.smudge", "touch '%s'; cat" % ran)
        self.run_tool("run", "lamp", self.copy)
        self.assertFalse(ran.exists(), "a plugin's code runs in the closed room alone")

    def test_the_same_commit_in_another_folder_is_something_else(self):
        self.package({"main.js": "Framey.register({other: 1});"}, "project/second")
        self.commit = self.plugins[0]["source"]["commit"] = self.commit_all()
        self.list()
        self.run_tool("run", "lamp", self.copy)
        self.assertEqual(self.desk.problems(), [])
        self.plugins[0]["source"]["path"] = "second"
        self.list()
        self.assertIn("lamp 1.0.0 was not looked at", self.desk.problems()[0])
        self.assertIn("**Not looked at yet.**", self.desk.text())

    def test_a_reader_that_framey_cannot_show_is_refused_not_lost(self):
        self.run_tool("run", "lamp", self.copy)
        for wrong in (("person", "x" * 61), ("ai", "Made-up Model", "--not", *"abcdefghijklm")):
            with self.assertRaisesRegex(ValueError, "could not read"):
                self.run_tool("read", "lamp", *wrong)
        self.assertEqual(self.looks()[0]["read"], [])

    def test_a_check_that_did_not_run_is_never_fine(self):
        self.ended = {"end": "not_run", "why": "room"}
        self.assertIn("1 check did not run", self.run_tool("run", "lamp", self.copy))
        self.assertEqual(
            self.looks()[0]["checks"]["opened"], {"end": "not_run", "names": [], "why": "room"}
        )
        page = self.desk.page.read_text()
        self.assertIn("1 check did not run", page)
        self.assertIn(
            "| Opening and closing | **did not run** | there was no closed test room |", page
        )
        with mock.patch.object(look_checks, "look", return_value=({"files": FINE}, "0" * 64)):
            checks, _ = look_at.results(self.copy / "lamp", self.entry(), True)
        self.assertEqual([checks[key]["end"] for key in CHECKS].count("not_run"), len(CHECKS) - 1)

    def test_a_new_version_or_an_old_page_is_named_with_the_line_to_run(self):
        with self.assertRaisesRegex(ValueError, "look_at.py run lamp COPY"):
            self.run_tool("check")
        self.run_tool("run", "lamp", self.copy)
        self.package(where="project/lamp", version="1.1.0")
        old, self.commit = self.commit, self.commit_all()
        self.plugins[0] = self.entry("1.1.0")
        self.list()
        self.assertEqual(
            len(self.desk.problems()),
            2,
            "the version is not looked at, and the page is about the one before",
        )
        self.run_tool("page")
        self.assertIn("**Not looked at yet.**", self.desk.page.read_text())
        self.run_tool("run", "lamp", self.copy)
        self.assertEqual(
            [x["commit"] for x in self.looks()],
            [self.commit, old],
            "people can still choose the older one",
        )
        self.assertEqual(self.desk.problems(), [])

    def test_who_read_it_stands_apart_and_nobody_is_made_up(self):
        with self.assertRaisesRegex(ValueError, "Run the checks first"):
            self.run_tool("read", "lamp", "person", "somebody")
        self.run_tool("run", "lamp", self.copy)
        for wrong in (
            ("robot",),
            ("ai",),
            ("ai", "--not", "tests/"),
            ("person", "a", "b"),
            ("person", "a", "--not"),
        ):
            with self.assertRaises(ValueError):
                self.run_tool("read", "lamp", *wrong)
        self.run_tool("read", "lamp", "ai", "Made-up Model", "--not", "tests/", "docs/")
        page = self.desk.page.read_text()
        self.assertIn("An AI (Made-up Model) read the code on ", page)
        self.assertIn(
            "That is not a person's judgement. Not read: `tests/`, `docs/`. No person has written down yet",
            page,
        )
        self.run_tool("read", "lamp", "person")
        self.run_tool("read", "lamp", "person", "somebody")
        self.run_tool("read", "lamp", "person", "somebody")
        self.run_tool("run", "lamp", self.copy)
        self.assertEqual(
            [x["name"] for x in self.looks()[0]["read"]],
            ["somebody", "", "Made-up Model"],
            "a new run keeps them",
        )
        page = self.desk.page.read_text()
        self.assertIn("somebody read the code on ", page)
        self.assertIn("A person read the code on ", page)
        self.assertNotIn("No person", page)

    def test_a_part_with_administrator_rights_is_said_not_to_have_been_started(self):
        self.plugins[0]["administrator"] = {"service": "lamp.service"}
        self.list()
        self.run_tool("run", "lamp", self.copy)
        self.assertIn(
            "| Opening and closing | worked | its part with administrator rights was not started |",
            self.desk.page.read_text(),
        )

    def test_words_out_of_a_package_stay_words(self):
        self.ended = {"end": "fault", "names": ["a | b ` [c](https://example.com)"]}
        self.run_tool("run", "lamp", self.copy)
        self.assertIn(
            "| **went wrong** | `a / b ' [c](https://example.com)` |", self.desk.page.read_text()
        )

    def test_what_is_not_on_the_list_is_only_tried(self):
        for pid in ("fan", "other"):
            with self.assertRaisesRegex(ValueError, "no version on the list"):
                self.run_tool("run", pid, self.copy)
        self.assertIn("Its files            not run", self.run_tool("try", self.copy / "lamp"))
        self.assertFalse(self.desk.notes.exists())


class Shipped(unittest.TestCase):
    def test_every_listed_version_was_looked_at_and_the_page_says_so(self):
        self.assertEqual(
            look_at.Desk().problems(),
            [],
            "Run these lines, and commit catalog/looked-at.json and the page",
        )

    def test_the_page_promises_nothing(self):
        text = look_at.PAGE.read_text(encoding="utf-8").lower().replace("**", "").replace("\n", " ")
        self.assertIn("none of this says that a plugin is safe", text)
        self.assertEqual(text.count("safe"), 1)
        for word in ("approved", "trusted", "verified", "certified", "guarantee"):
            self.assertNotIn(word, text)

    def test_page_and_store_know_the_same_checks(self):
        self.assertEqual(tuple(look_page.NAMES), CHECKS)


if __name__ == "__main__":
    unittest.main()
