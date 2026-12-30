"""The names of Steam's styles, read from its installed files. Steam's folder is made up here."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decky_runtime.steam import style_names  # noqa: E402

INDEX = (
    '<script>globalThis.CLSTAMP="1";</script><link rel="stylesheet" href="/css/first.css?contenthash=a">'
    '<link rel="modulepreload" href="/chunk~aa.js?contenthash=b"><script type="module" src="/library.js?contenthash=c"></script>'
)
SHEET = "._9capsule-{color:red}.V5title-,.Qwide_x-:hover{margin:0}@media (max-width:800px){.m$x,.Zbox-9{top:1px}}"
LIST = (
    "r({TopCapsule:()=>tM,Title:()=>qa,LabelHeight:()=>mQ,Wide:()=>w2,Lost:()=>gone,Time:()=>$z,"
    '"Size-1":()=>`Zbox-9`,NoValue:()=>nope,default:()=>all});'
    "var tM=`_9capsule-`,qa=`V5title-`,mQ=`24px`,w2=`Qwide_x- V5title-`,gone=`NotInASheet-`,$z=`800ms`;"
)
FOUND = {
    "TopCapsule": "_9capsule-",
    "Title": "V5title-",
    "LabelHeight": "24px",
    "Wide": "Qwide_x- V5title-",
    "Time": "800ms",
    "Size-1": "Zbox-9",
}


class StyleNames(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.write("index.html", INDEX)
        self.write("library.js", 'import("./chunk~bb.js");const s=["css/second.css"]')
        self.write("chunk~aa.js", "var unrelated=1")
        self.write("chunk~bb.js", LIST)
        self.write("css/first.css", ".other{}")
        self.write("css/second.css", SHEET)
        style_names.forget()

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())

    def read(self):
        return style_names.read(self.folder)

    def test_a_list_is_read_with_only_the_values_that_steams_style_sheets_know(self):
        self.assertEqual(self.read(), [FOUND])

    def test_a_list_none_of_whose_names_is_in_a_style_sheet_is_not_there(self):
        self.write("css/second.css", ".other{}")
        self.assertEqual(self.read(), [])

    def test_a_list_of_measures_alone_is_no_list_of_styles(self):
        self.write("chunk~bb.js", "r({One:()=>a,Two:()=>b,default:()=>c});var a=`1px`,b=`2px`")
        self.assertEqual(self.read(), [])

    def test_a_name_with_two_possible_values_is_left_out(self):
        self.write("chunk~bb.js", LIST + "function f(){var tM=`V5title-`}")
        self.assertEqual(self.read(), [{k: v for k, v in FOUND.items() if k != "TopCapsule"}])

    def test_the_same_list_in_two_files_counts_once(self):
        self.write("chunk~aa.js", LIST)
        self.assertEqual(self.read(), [FOUND])

    def test_files_that_older_versions_left_behind_do_not_count(self):
        self.write("old.js", LIST.replace("TopCapsule", "OldCapsule"))
        self.write("css/old.css", ".NotInASheet-{}")
        self.assertEqual(self.read(), [FOUND])

    def test_a_renamed_or_damaged_or_missing_file_gives_no_list_and_no_error(self):
        for text in (
            LIST.replace("r({", "r(["),
            LIST.replace(",Title", ";Title"),
            LIST[:120],
            b"\xff\x00" * 500,
            "",
        ):
            with self.subTest(text=text[:20]):
                self.write("chunk~bb.js", text)
                self.assertEqual(self.read(), [])
        (self.folder / "chunk~bb.js").unlink()
        self.assertEqual(self.read(), [])
        (self.folder / "index.html").unlink()
        self.assertEqual(self.read(), [])
        self.assertEqual(style_names.lists(self.folder), "[]")

    def test_nothing_but_names_and_styles_comes_out(self):
        self.write(
            "chunk~bb.js", LIST + "r({Login:()=>token,default:()=>x});const token=`made-up-login`"
        )
        self.assertNotIn("made-up-login", json.dumps(self.read()))

    def test_a_name_used_again_for_something_else_does_not_lend_its_value(self):
        """Steam's packer uses short names again. Only the text between a list and the next one belongs to it."""
        again = "function f(){let tM=`V5title-`}"
        self.write("chunk~bb.js", again + LIST + "r({A:()=>b,default:()=>c});" + again)
        self.assertEqual(self.read(), [FOUND])
        # Its own value stands in a form that is not known. Then a stranger's is not taken for it.
        unknown = LIST.replace("tM=`_9capsule-`", 'tM="_9capsule-"')
        self.write("chunk~bb.js", again + unknown + "r({A:()=>b,default:()=>c});" + again)
        self.assertEqual(self.read(), [{k: v for k, v in FOUND.items() if k != "TopCapsule"}])

    def test_one_damaged_name_does_not_cost_the_other_lists(self):
        broken = b"r({\"\xff\":()=>`_9capsule-`,default:()=>x});"
        (self.folder / "chunk~bb.js").write_bytes(broken + LIST.encode())
        self.assertIn(FOUND, self.read())

    def test_damaged_text_does_not_keep_it_busy(self):
        start = time.monotonic()
        for text in (
            "r({ab:()=>abcdefgh" + ":()=>abcdefgh" * 5000 + "!",
            "r({" + "a:()=>b," * 50000 + "!",
        ):
            self.write("chunk~bb.js", "default:()=>" + text)
            self.assertEqual(self.read(), [])
        self.assertLess(time.monotonic() - start, 10)

    def test_only_real_files_inside_steams_folder_are_read(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        other = Path(outside.name) / "other.js"
        other.write_text(LIST)
        for place in ("chunk~bb.js", "index.html"):
            for target in ("link", "endless", "pipe", "folder"):
                with self.subTest(place=place, target=target):
                    path = self.folder / place
                    path.unlink()
                    if target == "pipe":
                        os.mkfifo(path)
                    elif target == "folder":
                        path.mkdir()
                    else:
                        path.symlink_to(other if target == "link" else "/dev/zero")
                    self.assertEqual(self.read(), [])
                    self.assertEqual(style_names.lists(self.folder), "[]")
                    path.rmdir() if target == "folder" else path.unlink()
                    self.write(place, INDEX if place == "index.html" else LIST)
                    style_names.forget()

    def test_steams_folder_itself_may_be_a_link_and_files_may_link_inside_it(self):
        with tempfile.TemporaryDirectory() as home:
            link = Path(home) / "steamui"
            link.symlink_to(self.folder)
            (self.folder / "chunk~bb.js").rename(self.folder / "real.js")
            (self.folder / "chunk~bb.js").symlink_to("real.js")
            self.assertEqual(style_names.read(link), [FOUND])

    def test_a_file_beyond_the_limit_is_not_read(self):
        with mock.patch.object(style_names, "FILE_MAX", len(LIST) - 1):
            self.assertEqual(self.read(), [])

    # ---------- when it is read ----------

    def reads(self):
        """Counts how often the program is started."""
        real = subprocess.run
        counted = mock.patch.object(style_names.subprocess, "run", side_effect=real)
        self.addCleanup(counted.stop)
        return counted.start()

    def lists(self):
        return json.loads(style_names.lists(self.folder))

    def test_it_is_read_by_a_program_of_its_own_once_for_each_steam_version(self):
        run = self.reads()
        for _ in range(3):
            self.assertEqual(self.lists(), [FOUND])
        self.assertEqual(run.call_count, 1)
        self.write("chunk~bb.js", LIST.replace("TopCapsule", "NewCapsule"))
        self.write("index.html", INDEX.replace('"1"', '"2"'))
        self.assertIn("NewCapsule", self.lists()[0])
        self.assertEqual(run.call_count, 2)

    def test_steam_updates_its_files_one_after_another(self):
        self.lists()
        self.write("index.html", INDEX.replace('"1"', '"2"'))
        self.assertEqual(self.lists(), [FOUND], "the rest is still the old one")
        self.write("library.js", 'import("./chunk~cc.js");const s=["css/second.css"]')
        self.write("chunk~cc.js", LIST.replace("TopCapsule", "NewCapsule"))
        self.assertIn("NewCapsule", self.lists()[0], "and now it is new")

    def test_what_changed_while_it_was_read_is_not_kept(self):
        real = subprocess.run

        def slow(*args, **more):
            ran = real(*args, **more)
            self.write("index.html", INDEX.replace('"1"', '"2"'))
            return ran

        with mock.patch.object(style_names.subprocess, "run", side_effect=slow):
            self.assertEqual(self.lists(), [])
        self.assertEqual(self.lists(), [FOUND])
        real_bytes = style_names._bytes

        def changing(folder, name):
            data = real_bytes(folder, name)
            if name == "chunk~bb.js":
                self.write("library.js", 'import("./chunk~bb.js");const s=["css/second.css"];more')
            return data

        with mock.patch.object(style_names, "_bytes", changing), self.assertRaises(ValueError):
            self.read()

    def test_a_reading_that_failed_gives_nothing_and_is_not_tried_again_at_once(self):
        late = subprocess.TimeoutExpired("x", 1)
        for how in (
            {"side_effect": late},
            {"side_effect": OSError()},
            {"return_value": mock.Mock(stdout=b"half [", returncode=0)},
            {"return_value": mock.Mock(stdout=b"[]", returncode=0)},
        ):
            style_names.forget()
            with mock.patch.object(style_names.subprocess, "run", **how) as run:
                self.assertEqual(self.lists(), [])
                self.assertEqual(self.lists(), [])
                self.assertEqual(run.call_count, 1)
            with mock.patch.object(style_names, "AGAIN", 0):
                self.assertEqual(self.lists(), [FOUND])


if __name__ == "__main__":
    unittest.main()
