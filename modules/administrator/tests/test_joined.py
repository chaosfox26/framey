"""Framey's side of the switch joined to the real door, with a made-up plugin and a systemd that only takes notes."""

import hashlib
import io
import json
import os
import pwd
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
FRAMEY = HERE.parents[2]
sys.path[:0] = [str(FRAMEY), str(FRAMEY / "tests"), str(HERE.parent)]
import door
import fy_admin
import fy_admin_window as window
import fy_admin_wish as wish
import service
import units
from test_fy_admin_window import COMMIT, PID, SERVICE, Host

UNIT = "night-clock.service"


class Systemd(units.Units):
    """Real unit files in a made-up folder. `slow` is a word that takes SteamOS too long."""

    slow = None

    def __init__(self, folder):
        super().__init__(folder)
        self.up = set()

    def ask(self, *words):
        if self.slow in words:
            raise subprocess.TimeoutExpired(words, 60)
        if words[0] == "restart":
            if not (self.folder / words[1]).exists():
                raise subprocess.CalledProcessError(5, words)
            self.up.add(words[1])
        if words[0] == "disable":
            self.up.discard(words[2])

    def about(self, unit, *names):
        said = {"ActiveState": "active", "NRestarts": "0", "Result": "success"}
        return {name: said.get(name, "") for name in names}


class Joined(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        disk = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("home", "part", "steamos/etc/systemd/system"):
            (disk / name).mkdir(parents=True)
        (disk / "sock").touch()
        self.host = Host(disk / "home")
        self.host.SYSTEM = disk / "steamos"
        self.host.plugin(PID, SERVICE)
        self.systemd = Systemd(self.host.SYSTEM / window.SERVICES)
        self.door = door.Door(disk / "part", say=lambda _: None, systemd=self.systemd)
        self.door.services.top = self.host.SYSTEM
        (disk / "part/account").write_text(pwd.getpwuid(os.getuid()).pw_name + "\n")
        (disk / "part/part").mkdir()
        (disk / "part/part/framey-version").write_text(Host.VERSION)
        self.unit = self.systemd.folder / UNIT
        for where, name, value in (
            (fy_admin, "ask", self.ask),
            (fy_admin, "DOOR", str(disk / "sock")),
            (fy_admin, "KEPT", str(disk / "part/room/plugins") + "/"),
            (service, "SETTLES", 0),
        ):
            self.enterContext(mock.patch.object(where, name, value))

    def fetched(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("top/root/" + UNIT, "ExecStart=/usr/bin/true\n")
        data = packed.getvalue()
        sha = hashlib.sha256(data).hexdigest()
        about = {"version": "1.0.0", "right": "service", "package": COMMIT, "path": ""}
        self.door.shelf.put(PID, {**about, "service": SERVICE}, {sha: ("package.zip", [data])})

    async def ask(self, do, far=None, **more):
        if do == "fetch":
            self.fetched()
            return {"ok": True}
        said = self.door.answer(json.dumps({"do": do, **more}).encode())
        if "error" in said:
            raise fy_admin._failed(said["error"])
        return said

    def seen(self):
        """(the switch, whether the service runs)"""
        return window.card(self.host, PID)["on"], UNIT in self.systemd.up

    async def test_off_that_did_not_work_is_said_and_tried_again(self):
        await window.turn_on(self.host, PID)
        self.systemd.slow = "disable"
        self.assertIn("error", await window.turn_off(self.host, PID))
        card = window.card(self.host, PID)
        self.assertEqual((self.seen(), card["still"]), ((True, True), True), "the card is true")
        self.assertIn("could not do it", card["wrong"])
        await window.go_on(self.host)
        self.assertEqual(self.seen(), (True, True))
        self.systemd.slow = None
        await window.go_on(self.host)
        self.assertEqual(self.seen(), (True, True), "not at every look: each may take a minute")
        with mock.patch.object(window, "AGAIN", 0):
            await window.go_on(self.host)
        card = window.card(self.host, PID)
        self.assertEqual((self.seen(), card["still"], card["wrong"]), ((False, False), False, ""))

    async def test_off_that_did_not_work_is_tried_again_when_framey_starts(self):
        await window.turn_on(self.host, PID)
        self.systemd.slow = "disable"
        await window.turn_off(self.host, PID)
        await fy_admin.settle(self.host)
        self.assertIn("could not do it", window.card(self.host, PID)["wrong"])
        self.systemd.slow = None
        await fy_admin.settle(self.host)
        self.assertEqual((self.seen(), window.card(self.host, PID)["wrong"]), ((False, False), ""))

    async def test_a_power_cut_while_it_is_turned_on_is_mended_at_the_next_start(self):
        """The part names it first, and its service comes after. The power goes in between, or before the start."""
        for step in ("_unpacked", "_lay", "_start"):
            with self.subTest(step):
                wish.turn(self.host, PID, True)
                self.fetched()
                where = service if step == "_unpacked" else service.Services
                with mock.patch.object(where, step, side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        self.door.do_use(PID)
                self.assertNotIn(UNIT, self.systemd.up)
                await fy_admin.settle(self.host)
                self.assertEqual(self.seen(), (True, True))
                await window.turn_off(self.host, PID)

    async def test_its_own_uninstaller_took_the_service_away(self):
        await window.turn_on(self.host, PID)
        self.unit.unlink()
        self.systemd.up.clear()
        self.assertEqual(window.card(self.host, PID)["waits"], "now")
        await window.go_on(self.host)
        self.assertEqual((self.seen(), window.card(self.host, PID)["waits"]), ((True, True), ""))

    async def test_a_folder_that_cannot_be_read_does_not_say_that_it_is_gone(self):
        await window.turn_on(self.host, PID)
        look = os.stat

        def closed(path, *more, **also):
            if str(path).endswith(UNIT):
                raise PermissionError(13, "Permission denied")
            return look(path, *more, **also)

        with mock.patch.object(os, "stat", closed):
            card = window.card(self.host, PID)
        self.assertEqual((card["has"], card["waits"]), (True, ""))

    async def test_a_plugin_that_is_off_gets_its_service_back_when_it_is_on_again(self):
        await window.turn_on(self.host, PID)
        self.host.off = [PID]
        await window.followed(self.host, PID, False)
        self.unit.unlink()
        await window.go_on(self.host)
        await fy_admin.settle(self.host)
        self.assertEqual(self.seen(), (True, False))
        self.host.off = []
        await window.followed(self.host, PID, True)
        for job in self.host.spawned:
            await job
        self.assertEqual(self.seen(), (True, True))

    async def test_a_full_disk_does_not_keep_the_service_running(self):
        await window.turn_on(self.host, PID)
        self.host.off = [PID]
        with mock.patch.object(units, "write", side_effect=OSError(28, "No space left")):
            self.assertIn("free space", await window.followed(self.host, PID, False))
        self.assertNotIn(UNIT, self.systemd.up, "it stopped, whatever could be written down")
        await fy_admin.settle(self.host)
        self.assertTrue(self.door.services.resting(PID))


if __name__ == "__main__":
    unittest.main()
