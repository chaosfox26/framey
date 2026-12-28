"""Whatever a cut install left behind: after a start a button works, and nothing of the person's is lost.

The states are the third review's sweep. Each runs the real start-up repair and the real buttons. Only
the download, and the check that a copy starts, are replaced. Every run takes the 36 states with a
whole backup that has these folders, because the 25 without a way on were all among them. All 162
take minutes: FRAMEY_ALL_STATES=1.
"""

import asyncio
import itertools
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

BOTH = ("plugins", "store")
FOLDERS = {"none": (), "empty": BOTH, "full": BOTH, "plugins": ("plugins",), "store": ("store",)}
COPIES = tuple(itertools.product(("whole", "damaged"), ("none", "empty", "full")))
CUTS = [
    (*live, *backup, following, True)
    for live, backup in itertools.product(COPIES, (("", "none"), *COPIES))
    for following in ("", "older", "newer")
]
MIXED = [
    (live, has, backup, kept, "", False)
    for live, has, backup, kept in itertools.product(
        ("whole", "damaged"), ("none", "plugins", "store"), ("whole", "damaged"), ("plugins", "store", "full")
    )
]
WORST = [s for s in CUTS if s[2] == "whole" and s[3] != "none"]
STATES = CUTS + MIXED if os.environ.get("FRAMEY_ALL_STATES") else WORST


class EveryStartingStateTests(unittest.TestCase):
    def setUp(self):
        self.loader = H.Loader()
        self.addCleanup(lambda: asyncio.run(self.loader.close()))
        self.fy, self.root = self.loader.fy, self.loader.root
        self.home, self.source = self.root.parent, self.loader.base / "source"
        shutil.rmtree(self.root / "plugins")
        shutil.rmtree(self.root / "store")
        self.root.rename(self.source)
        self.loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": "v9.0.0", "body": ""})
        self.loader.net.commit("chaosfox26", "framey", "v9.0.0", "c" * 40)
        moves = self.fy.use("fy_unfinished_install")
        for owner, name, stand_in in (
            (self.fy, "starts", lambda _: True),
            (self.fy, "install_loader", mock.AsyncMock(return_value={"ok": "framey"})),
            (moves, "flush", lambda _: None),  # Slow, and test_fy_unfinished_install checks it.
        ):
            patch = mock.patch.object(owner, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)

    def put(self, name, kind, content):
        folder = self.home / name
        shutil.copytree(self.source, folder, copy_function=os.link)
        (folder / ".version").unlink()
        (folder / ".version").write_text("b" * 40)
        if kind == "damaged":
            (folder / "fy_net.py").unlink()
        for part in FOLDERS[content]:
            (folder / part).mkdir()
            if content != "empty":
                (folder / part / ("from-" + name)).mkdir()
                (folder / part / ("from-" + name) / "mine.txt").write_text(name + " " + part)

    def build(self, live, has, backup, kept, following, half):
        for folder in self.home.glob("framey*"):
            shutil.rmtree(folder)
        self.fy.UNREPAIRED = None
        if following == "older":
            self.put("framey.next", "whole", "full")
        if backup:
            self.put("framey.bak", backup, kept)
        if following == "newer":
            self.put("framey.next", "whole", "full")
        newer, older = (self.home / n for n in ("framey.next", "framey.bak"))
        if following == "older":
            newer, older = older, newer
        while newer.exists() and older.exists() and newer.stat().st_ctime_ns <= older.stat().st_ctime_ns:
            newer.rename(newer.with_name("moving"))
            newer.with_name("moving").rename(newer)
        self.put("framey", live, has)
        if half:
            (self.home / "framey.new").mkdir()
            (self.home / "framey.new" / ".framey-stage").write_bytes(self.fy.STAGE_MARK)

    def mine(self):
        return {f.read_text() for f in self.home.rglob("mine.txt")}

    def shown(self):
        """The repair card shows only when something is wrong; the window's buttons only with a backup."""
        buttons = [("Update", self.fy.loader_update, {"confirm": True})]
        if (self.home / "framey.bak").exists():
            buttons += [("Done", self.fy.loader_done, None), ("Use previous", self.fy.loader_roll, None)]
        if self.fy.UNREPAIRED or not self.fy.loader_ok(self.root):
            buttons = [("Repair", self.fy.loader_update, {"repair": True, "confirm": True}), *buttons[2:]]
        return buttons

    def test_after_a_start_some_button_works_and_nothing_is_lost(self):
        self.assertEqual((len(CUTS), len(MIXED), len(WORST)), (126, 36, 36))
        for number, state in enumerate(STATES):
            with self.subTest(state=state):
                self.build(*state)
                before = self.mine()
                self.fy.recover()
                self.fy.recover()
                self.assertEqual(self.mine(), before)
                self.assertFalse((self.home / "framey.new").exists() and self.fy.loader_ok(self.root))
                buttons, said = self.shown(), {}
                for name, press, arg in buttons[number % len(buttons) :] + buttons[: number % len(buttons)]:
                    said[name] = asyncio.run(press(arg))
                    if "error" not in said[name]:
                        break
                else:
                    self.fail(said)
                self.assertEqual(self.mine(), before, said)


if __name__ == "__main__":
    unittest.main()
