"""Settings on their way between Framey and a helper with administrator rights. Made-up files only."""

import json
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_admin_settings as way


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
                target=lambda: said.append(way.greet(way.Line(b), self.theirs))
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

    def test_they_come_back_in_place_of_the_old_ones(self):
        old = self.put(self.ours, "config/old", "gone")
        self.put(self.theirs, "config/kept", "with the right")
        self.assertFalse(self.meet(way.fetch), "the helper does not start for this")
        self.assertEqual((Path(self.ours["config"]) / "kept").read_text(), "with the right")
        self.assertFalse(old.exists())

    def test_half_a_delivery_or_a_name_that_leads_out_changes_nothing(self):
        old = self.put(self.ours, "config/old", "stays")
        for files in (
            [["config/a", 5, False]],
            [["config/../../b", 0, False]],
            [["other/c", 0, False]],
        ):
            one, two = socket.socketpair()
            with two, two.makefile("rwb", buffering=0) as line:
                one.sendall(
                    b'{"settings": "here"}\n' + json.dumps({"files": files}).encode() + b"\n"
                )
                one.shutdown(socket.SHUT_WR)
                with self.assertRaises((OSError, ValueError)):
                    way.fetch(way.Line(line), self.ours)
                one.close()
            self.assertEqual(old.read_text(), "stays")
        self.assertEqual([x.name for x in Path(self.ours["config"]).parent.iterdir()], ["config"])


if __name__ == "__main__":
    unittest.main()
