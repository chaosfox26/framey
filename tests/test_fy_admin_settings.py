"""Settings on their way between Framey and a helper with administrator rights. Made-up files only."""

import errno
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_admin_settings as way


def greeted(line, folders):
    try:
        return way.greet(line, folders)
    except OSError:
        return None  # The other end has hung up.


class Settings(unittest.TestCase):
    def setUp(self):
        top = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ours, self.theirs = (
            {x: str(top / side / x) for x in way.PLACES} for side in ("ours", "theirs")
        )

    def put(self, folders, name, text):
        place, _, rest = name.partition("/")
        path = Path(folders[place]) / rest
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def meet(self, ours):
        """Both ends at once. Returns what the helper's end says: whether it starts."""
        one, two = socket.socketpair()
        said = []
        with one, two, one.makefile("rwb", buffering=0) as a, two.makefile("rwb", buffering=0) as b:
            one.settimeout(10), two.settimeout(10)
            other = threading.Thread(
                target=lambda: said.append(greeted(way.Line(b), self.theirs))
            )
            other.start()
            ours(way.Line(a), self.ours)
            other.join(10)
        return said[0]

    def test_a_helper_without_settings_gets_what_framey_has_and_later_keeps_its_own(self):
        self.put(self.ours, "config/deep/kept", "a value")
        self.put(self.ours, "data/tool", "x" * 200_000).chmod(0o700)
        (Path(self.ours["config"]) / "link").symlink_to("/etc/hostname")
        self.assertTrue(self.meet(way.answer))
        config, data = (Path(self.theirs[x]) for x in way.PLACES)
        self.assertEqual((config / "deep/kept").read_text(), "a value")
        self.assertEqual((data / "tool").stat().st_mode & 0o777, 0o700)
        self.assertFalse((config / "link").is_symlink(), "links stay behind")
        self.put(self.theirs, "config/deep/kept", "newer")
        self.assertTrue(self.meet(way.answer))
        self.assertEqual((config / "deep/kept").read_text(), "newer")

    def test_a_great_many_files_with_links_and_empty_folders_come_back(self):
        """What a plugin keeps may be a whole Python environment. Only the free space is a limit."""
        for number in range(5100):
            self.put(self.theirs, "data/env/%d" % number, "")
        self.put(self.theirs, "config/kept", "with the right")
        data = Path(self.theirs["data"])
        (data / "env/python").symlink_to("/usr/bin/python3")
        (data / "lib").symlink_to("env")
        (data / "empty").mkdir()
        self.assertFalse(self.meet(way.fetch))
        ours = Path(self.ours["data"])
        self.assertEqual(len(list((ours / "env").iterdir())), 5101)
        self.assertEqual((ours / "env/python").readlink(), Path("/usr/bin/python3"))
        self.assertEqual((ours / "lib").readlink(), Path("env"))
        self.assertTrue((ours / "empty").is_dir())

    def test_a_full_disk_is_known_before_anything_changes(self):
        old = self.put(self.ours, "config/old", "stays")
        self.put(self.theirs, "config/kept", "with the right")
        said = []

        def fetch(line, folders):
            with self.assertRaises(OSError) as error:
                way.fetch(line, folders)
            said.append(error.exception.errno)

        little = mock.Mock(free=way.SPARE)
        with mock.patch.object(way.shutil, "disk_usage", return_value=little):
            self.meet(fetch)
            self.assertFalse(way.fits(self.theirs, "/"))
        self.assertEqual((said, old.read_text()), ([errno.ENOSPC], "stays"))
        self.assertTrue(way.fits(self.theirs, "/"))

    def test_when_the_switch_goes_on_what_was_written_last_counts_and_nothing_is_thrown_away(self):
        theirs = self.put(self.theirs, "config/kept", "stayed behind")
        ours = self.put(self.ours, "config/kept", "from before")
        os.utime(ours, (100, 100))
        self.assertFalse(self.meet(way.hand_over), "the helper does not start for this")
        self.assertEqual(theirs.read_text(), "stayed behind", "nothing was changed since")
        ours.write_text("changed since")
        os.utime(theirs, (200, 200))
        self.assertFalse(self.meet(way.hand_over))
        self.assertEqual(theirs.read_text(), "changed since")
        aside = Path(self.theirs["config"]).with_name("stayed-behind")
        self.assertEqual((aside / "config/kept").read_text(), "stayed behind")

    def test_they_come_back_in_place_of_the_old_ones(self):
        old = self.put(self.ours, "config/old", "gone")
        self.put(self.theirs, "config/kept", "with the right")
        self.assertFalse(self.meet(way.fetch), "the helper does not start for this")
        self.assertEqual((Path(self.ours["config"]) / "kept").read_text(), "with the right")
        self.assertFalse(old.exists())

    def test_half_a_delivery_or_a_name_that_leads_out_changes_nothing(self):
        old = self.put(self.ours, "config/old", "stays")
        for files in (
            {"name": "config/a", "size": 5},
            {"name": "config/../../b", "size": 0},
            {"name": "other/c", "size": 0},
        ):
            one, two = socket.socketpair()
            with two, two.makefile("rwb", buffering=0) as line:
                about = json.dumps(files).encode()
                one.sendall(
                    b'{"settings": "here"}\n{"bytes": 5}\n' + b"%08x" % len(about) + about
                )
                one.shutdown(socket.SHUT_WR)
                with self.assertRaises((OSError, ValueError)):
                    way.fetch(way.Line(line), self.ours)
                one.close()
            self.assertEqual(old.read_text(), "stays")
        self.assertEqual([x.name for x in Path(self.ours["config"]).parent.iterdir()], ["config"])


if __name__ == "__main__":
    unittest.main()
