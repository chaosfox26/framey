"""The first look at a device always ends, whatever the device sends, and leaves no connection open.

Real connections, but only to a server inside this test that stands in for a lamp.
"""

import asyncio
import pathlib
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0]), str(HERE / "fixtures")]

import fy_devices
import fy_home_ask
from made_up_home import LAMP, TV, HomeNet, Lan

PATIENCE = 0.4
RECORD = b"\x16\x03\x03\x40\x00\x02\x00\x3f\xfc\x03\x03"  # Begins a greeting of 16 KB that never comes.


def nothing(sock, over):
    over.wait(20)


def letter_by_letter(sock, over):
    for byte in RECORD + bytes(16000):
        if over.wait(0.02):
            return
        sock.sendall(bytes([byte]))


def without_end(sock, over):
    while not over.is_set():
        sock.sendall(b"HTTP/1.1 200 OK\r\n" * 4000)


def hangs_up(sock, over):
    pass


class LookTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.net, self.over, self.socks = HomeNet(), threading.Event(), []
        self.net.dial = self.dial
        file = pathlib.Path(folder.name, "settings.json")
        self.devices = fy_devices.Devices(
            file.parent / "home-devices.json", self.net, self.net.lookup, log=lambda *_: None
        )
        asks = {"label": "your lamp", "scheme": "https"}
        self.host = types.SimpleNamespace(
            CONF=file,
            PLUGINS=file.parent,
            log=lambda *_: None,
            manifest=lambda path: {"id": path.name, "home": {"lamp": asks}},
            enabled=lambda _: True,
            ok_id=lambda _: True,
            home_devices=self.devices,
        )
        patch = mock.patch.object(fy_devices, "PATIENCE", PATIENCE)
        patch.start()
        self.addCleanup(patch.stop)
        self.server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.server.close)
        self.addCleanup(self.over.set)

    def device_that(self, does):
        def serve():
            while True:
                try:
                    sock, _ = self.server.accept()
                except OSError:
                    return
                threading.Thread(target=one, args=(sock,), daemon=True).start()

        def one(sock):
            with sock:
                try:
                    does(sock, self.over)
                except OSError:
                    pass

        threading.Thread(target=serve, daemon=True).start()

    def dial(self, ip, port, patience=None):
        self.net.heard.add(ip)
        sock = Lan()
        sock.settimeout(patience)
        sock.connect(self.server.getsockname())
        self.socks.append(sock)
        return sock

    async def look(self):
        return await fy_home_ask.look(self.host, {"id": "switch", "key": "lamp", "at": LAMP})

    async def test_whatever_it_sends(self):
        for does in (nothing, letter_by_letter, without_end, hangs_up):
            with self.subTest(does.__name__):
                self.device_that(does)
                began = time.monotonic()
                self.assertEqual((await self.look()).get("code"), "home_unreachable")
                self.assertLess(time.monotonic() - began, 2 * PATIENCE + 1)
                self.assertEqual([s.fileno() for s in self.socks], [-1] * len(self.socks))

    async def look_at_many(self):
        """A name with many addresses, none of which answers: looked at one after the other."""
        self.device_that(nothing)
        self.devices._lookup = lambda _: [LAMP, TV, "192.168.1.42"]
        return asyncio.create_task(
            fy_home_ask.look(
                self.host, {"id": "switch", "key": "lamp", "at": "lamp.local", "address": LAMP}
            )
        )

    async def test_after_its_time_it_does_not_go_on_unseen(self):
        with mock.patch.object(fy_home_ask, "LOOK", 0.2):
            self.assertEqual((await (await self.look_at_many()))["code"], "home_slow")
        await asyncio.sleep(2 * PATIENCE)
        tried = len(self.socks)
        self.assertEqual([s.fileno() for s in self.socks], [-1] * tried)
        await asyncio.sleep(2 * PATIENCE)
        self.assertEqual(len(self.socks), tried, "it still connects")
        self.assertEqual(tried, 1)

    async def test_when_somebody_chose_another_or_framey_closed(self):
        look = await self.look_at_many()
        await asyncio.sleep(PATIENCE / 2)
        self.host.home_look = None
        self.assertEqual((await asyncio.wait_for(look, 5))["code"], "home_old")
        self.assertEqual(len(self.socks), 1)


if __name__ == "__main__":
    unittest.main()
