"""Steam's pages in the browser of a computer: who gets in, what they get, and when it ends. With a made-up Steam, all on this computer."""

import asyncio
import json
import pathlib
import socket
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import guard  # noqa: F401  (closes the network and the real home first)

import fy_cdp
import fy_frontend
import fy_home_net
import fy_inspector as inspector

MAIN = "https://steamloopback.host/routes/?vrOverlayKey=valve.steam.gamepadui.main"
PAGES = [
    {"id": "AAA1", "type": "page", "title": "Steam", "url": MAIN},
    {"id": "AAA2", "type": "page", "title": "SharedJSContext", "url": "https://steamloopback.host/routes/"},
    {"id": "AAA3", "type": "page", "title": "Framey", "url": "about:blank?vrOverlayKey=framey.panel"},
    {"id": "AAA4", "type": "page", "title": "<b>Shop</b>", "url": "https://store.example/?token=private"},
    {"id": "AAA5", "type": "service_worker", "title": "worker", "url": "https://store.example/w.js"},
]
SCRIPT = b"export const madeUp = 1;" * 9000  # More than one piece.
UPGRADE = "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: bWFkZSB1cA==\r\nSec-WebSocket-Version: 13\r\n"


class Steam:
    """Steam's debug port: its list, the inspector's files, and an echo behind each page. Like the real one it refuses a link
    that names the web page it comes from."""

    def __init__(self):
        self.asked, self.pages, self.links = [], PAGES, 0

    async def answer(self, reader, writer):
        head = (await reader.readuntil(b"\r\n\r\n")).decode()
        path = head.split(" ")[1]
        self.asked.append(path)
        kind, status, body = "application/json", "200 OK", b""
        if path == "/json":
            body = json.dumps(self.pages).encode()
        elif path == "/devtools/core/a.js":
            kind, body = "text/javascript", SCRIPT
        elif path.startswith("/devtools/page/") and "origin:" not in head.lower():
            self.links += 1
            writer.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n")
            while piece := await reader.read(1 << 16):
                writer.write(piece)
            self.links -= 1
            return writer.close()
        else:
            status = "404 Not Found"
        writer.write(("HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n\r\n" % (status, kind, len(body))).encode() + body)
        await writer.drain()
        writer.close()


class Home:
    """The home network. `spot_now` is where the headset is in it."""

    def __init__(self):
        self.spot_now, self.neighbour = inspector.Spot("127.0.0.1", "wlan0", "home-1"), True

    def spot(self):
        return self.spot_now

    def beside(self, spot, ip):
        return self.neighbour


class Host:
    WS = None

    def __init__(self, port):
        self.CDP, self.dev, self.logged, self.told, self.words = ("127.0.0.1", port), True, [], [], {}
        self.overlay_key = fy_cdp.overlay_key

    def dev_on(self):
        return self.dev

    def cdp_owner_ok(self):
        return True

    async def tabs(self):
        return await fy_cdp.tabs(self)

    def log(self, *words):
        self.logged.append(" ".join(map(str, words)))

    def spawn(self, work):
        return asyncio.ensure_future(work)

    async def notify_page(self, *what):
        self.told.append(what)

    def use(self, name):
        return types.SimpleNamespace(spoken_all=lambda host, texts: self.words) if name == "fy_frontend" else None


class InspectorTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.steam, self.home, self.now = Steam(), Home(), 1000.0
        server = await asyncio.start_server(self.steam.answer, "127.0.0.1", 0)
        self.addCleanup(server.close)
        self.host = Host(server.sockets[0].getsockname()[1])
        inspector._KNOWN[self.host] = inspector.Inspector(self.host, self.home, lambda: self.now)

    async def asyncTearDown(self):
        inspector.end(self.host)
        await asyncio.sleep(0)

    async def turn_on(self):
        self.said = await inspector.change(self.host, {"on": True})
        self.assertTrue(self.said["on"], self.said)
        self.key = self.said["key"]
        return self.said

    async def dial(self):
        ip, port = self.said["address"].split(":")
        reader, writer = await asyncio.open_connection(ip, int(port))
        self.addCleanup(writer.close)
        return reader, writer

    async def ask(self, path, more="", raw=None):
        """All that comes back until it hangs up."""
        reader, writer = await self.dial()
        writer.write(raw if raw is not None else ("GET %s HTTP/1.1\r\nHost: made.up\r\n%s\r\n" % (path, more)).encode())
        try:
            async with asyncio.timeout(20):
                return await reader.read(-1)
        except ConnectionResetError:
            return b""

    async def link(self, page="AAA1", more=""):
        reader, writer = await self.dial()
        writer.write(("GET /%s/devtools/page/%s HTTP/1.1\r\nHost: made.up\r\n%s%s\r\n" % (self.key, page, UPGRADE, more)).encode())
        async with asyncio.timeout(20):
            return await reader.readuntil(b"\r\n\r\n"), reader, writer

    async def until(self, true):
        async with asyncio.timeout(20):
            while not true():
                await asyncio.sleep(0)

    async def state(self):
        return await inspector.look(self.host)

    async def test_off_until_somebody_turns_it_on_and_only_in_developer_mode(self):
        self.assertEqual(await self.state(), {"on": False})
        self.host.dev = False
        self.assertEqual((await inspector.change(self.host, {"on": True}))["code"], "dev_off")
        self.host.dev = True
        self.assertEqual((await inspector.change(self.host, {"on": 1}))["code"], "bad_value")
        self.assertEqual(await self.state(), {"on": False})
        self.assertEqual(self.steam.asked, [])

    async def test_the_address_is_short_and_new_each_time(self):
        first = await self.turn_on()
        self.assertRegex(first["address"], r"\A127\.0\.0\.1:70\d\d\Z")
        self.assertRegex(first["key"], r"\A[a-hjkmnp-z2-9]{4}-[a-hjkmnp-z2-9]{4}\Z")
        self.assertEqual(first["left"], 3600)
        self.assertEqual((await inspector.change(self.host, {"on": True}))["key"], first["key"], "a second press changes nothing")
        await inspector.change(self.host, {"on": False})
        self.assertNotEqual((await self.turn_on())["key"], first["key"])

    async def test_the_list_names_the_pages_and_leads_to_the_inspector_for_each(self):
        await self.turn_on()
        text = (await self.ask("/" + self.key)).decode()
        names = ["Framey", "Steam&#x27;s shared page", "Steam&#x27;s main window", "&lt;b&gt;Shop&lt;/b&gt;"]
        places = [text.index(">" + name + "<small>") for name in names]
        self.assertEqual(places, sorted(places))
        at = "%s/%s" % (self.said["address"], self.key.replace("-", ""))
        self.assertIn('href="http://%s/devtools/inspector.html?ws=%s/devtools/page/AAA1"' % (at, at), text)
        self.assertNotIn("private", text)
        self.assertNotIn("AAA5", text)
        self.assertIn("Referrer-Policy: no-referrer", text)
        self.assertTrue((await self.state())["seen"])

    async def test_the_key_may_be_typed_in_large_letters_and_without_its_line(self):
        await self.turn_on()
        for typed in (self.key.upper(), self.key.replace("-", ""), self.key + "/"):
            self.assertIn(b"200 OK", await self.ask("/" + typed), typed)

    async def test_the_list_speaks_the_chosen_language(self):
        self.host.words = {inspector.TITLE: "In Steam <hinein>"}
        await self.turn_on()
        self.assertIn(b"<h1>In Steam &lt;hinein&gt;</h1>", await self.ask("/" + self.key))

    async def test_a_silent_steam_is_said_in_words(self):
        await self.turn_on()
        self.host.tabs = mock.AsyncMock(side_effect=ConnectionRefusedError)
        self.assertIn(b"Steam is not answering now", await self.ask("/" + self.key))

    async def test_the_inspectors_files_come_through_whole(self):
        await self.turn_on()
        head, _, body = (await self.ask("/%s/devtools/core/a.js?x=1" % self.key)).partition(b"\r\n\r\n")
        self.assertIn(b"text/javascript", head)
        self.assertEqual(body, SCRIPT)
        self.assertEqual(self.steam.asked, ["/devtools/core/a.js"])

    async def test_nothing_else_goes_through(self):
        await self.turn_on()
        for path in ("json", "json/new?about:blank", "json/close/AAA1", "devtools/../json", "devtools/browser/X", "devtools/page/AAA1", "x"):
            self.assertIn(b"404", (await self.ask("/%s/%s" % (self.key, path)))[:20], path)
        self.assertEqual([path for path in self.steam.asked if path != "/json"], [])
        self.assertEqual(await self.ask("", raw=b"POST /%s HTTP/1.1\r\n\r\n" % self.key.encode()), b"")

    async def test_a_page_can_be_inspected_and_the_headset_knows_it(self):
        await self.turn_on()
        head, reader, writer = await self.link(more="Origin: http://made.up\r\n")
        self.assertIn(b" 101 ", head)
        writer.write(b"x" * 300000)
        self.assertEqual(await reader.readexactly(300000), b"x" * 300000)
        self.assertEqual((await self.state())["pages"], 1)
        self.host.told.clear()
        writer.close()
        await self.until(lambda: self.host.told and not self.steam.links)
        self.assertEqual(self.host.told[0][:2], ("_core", "inspector"))
        self.assertEqual((await self.state())["pages"], 0)

    async def test_a_page_that_is_not_in_the_list_cannot_be_inspected(self):
        await self.turn_on()
        for page in ("AAA5", "ZZZ"):
            self.assertIn(b"404", (await self.link(page))[0], page)

    async def test_without_the_key_there_is_no_answer_at_all(self):
        await self.turn_on()
        for path in ("/", "/favicon.ico", "/json", "/abc", "//" + self.key):
            self.assertEqual(await self.ask(path), b"", path)
        self.assertEqual(await self.ask("", raw=b"\x16\x03\x01\x02\x00\x01"), b"", "a browser that tries with encryption first")
        self.assertFalse((await self.state())["wrong"], "none of these was a try")
        self.assertEqual(self.steam.asked, [])

    async def test_a_wrong_key_makes_the_next_try_wait_and_is_in_no_log(self):
        await self.turn_on()
        waits = []

        async def sleep(seconds):
            waits.append(round(seconds))

        with mock.patch.object(inspector.asyncio, "sleep", sleep):
            for _ in range(7):
                self.assertEqual(await self.ask("/zzzz-zzzz"), b"")
            self.assertTrue((await self.state())["wrong"])
            self.assertIn(b"200 OK", await self.ask("/" + self.key))
            await self.ask("/" + self.key)
        self.assertEqual(waits[:7], [0, 1, 2, 4, 8, 16, 30])
        self.assertFalse((await self.state())["wrong"])
        logged = " ".join(self.host.logged)
        self.assertNotIn("zzzz", logged)
        self.assertNotIn(self.key, logged)

    async def test_a_letter_left_out_is_said_on_the_headset_and_slows_nobody(self):
        await self.turn_on()
        for typed in (self.key[:-1], self.key[:-1] + "0"):
            inspector._KNOWN[self.host]._wrong = False
            self.assertEqual(await self.ask("/" + typed), b"")
            self.assertTrue((await self.state())["wrong"], "too short, or a figure that no key has")
        self.assertEqual(inspector._KNOWN[self.host]._tries, {})

    async def test_only_from_the_home_network(self):
        await self.turn_on()
        self.home.neighbour = False
        self.assertEqual(await self.ask("/" + self.key), b"")

    async def test_the_switch_ends_it_at_once_with_every_connection(self):
        await self.turn_on()
        _, reader, _ = await self.link()
        self.assertEqual(await inspector.change(self.host, {"on": False}), {"on": False})
        with self.assertRaises((ConnectionResetError, asyncio.IncompleteReadError)):
            await reader.readexactly(1)
        with self.assertRaises(OSError):
            await self.dial()
        await self.until(lambda: not self.steam.links)

    async def test_it_ends_after_an_hour_even_if_the_headset_slept(self):
        await self.turn_on()
        self.now += 3599
        self.assertIn(b"200 OK", await self.ask("/" + self.key))
        self.now += 1
        self.assertEqual(await self.ask("/" + self.key), b"")
        self.assertEqual(await self.state(), {"on": False})

    async def test_the_hour_ends_without_anybody_asking(self):
        with mock.patch.object(inspector, "LOOKS", 0.01):
            await self.turn_on()
            self.now += 3600
            await self.until(lambda: ("_core", "inspector", {}) in self.host.told)
        with self.assertRaises(OSError):
            await self.dial()

    async def test_it_ends_with_developer_mode_and_in_another_network(self):
        for change in (lambda: setattr(self.host, "dev", False), lambda: setattr(self.home, "spot_now", inspector.Spot("127.0.0.1", "wlan0", "cafe-1"))):
            self.host.dev = True
            await self.turn_on()
            change()
            self.assertEqual(await self.ask("/" + self.key), b"")
            self.assertFalse(inspector.is_on(self.host))

    async def test_no_wifi_for_a_moment_ends_nothing(self):
        await self.turn_on()
        self.home.spot_now = None
        self.assertTrue((await self.state())["on"])

    async def test_no_home_network_is_said_in_words(self):
        self.home.spot_now = None
        reply = await inspector.change(self.host, {"on": True})
        self.assertEqual((reply["on"], reply["error"]), (False, inspector.NO_HOME))

    async def test_a_taken_door_leads_to_the_next_one(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            busy = taken.getsockname()[1]
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                next_one = free.getsockname()[1]
            with mock.patch.object(inspector, "PORTS", (busy, next_one)):
                self.assertTrue((await self.turn_on())["address"].endswith(":%d" % next_one))
            await inspector.change(self.host, {"on": False})
            with mock.patch.object(inspector, "PORTS", (busy,)):
                self.assertEqual((await inspector.change(self.host, {"on": True}))["error"], inspector.NO_DOOR)


class HereTests(unittest.TestCase):
    """Which address is shown, from a made-up copy of the system's files."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        for card in ("lo", "tun0", "usb0", "wlan0"):
            root.joinpath("cards", card).mkdir(parents=True)
        for card in ("usb0", "wlan0"):
            root.joinpath("cards", card, "device").mkdir()
            root.joinpath("cards", card, "carrier").write_text("1\n")
        root.joinpath("net").mkdir()
        rows = ["wlan0\t00000000\t0101A8C0\t0003\t0\t0\t600\t00000000", "wlan0\t0001A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF"]
        rows += ["usb0\t0002A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF", "tun0\t0000000A\t00000000\t0001\t0\t0\t50\t000000FF"]
        root.joinpath("net", "route").write_text("Iface\n" + "\n".join(rows) + "\n")
        root.joinpath("net", "arp").write_text("IP address\n")
        self.here = inspector.Here(fy_home_net.Home(root / "net", root / "nm"), root / "cards")
        self.addresses = {"wlan0": "192.168.1.23", "usb0": "192.168.2.5", "tun0": "10.0.0.8"}
        ask = mock.patch.object(inspector.fcntl, "ioctl", self.ioctl)
        ask.start()
        self.addCleanup(ask.stop)

    def ioctl(self, s, what, asked):
        card = asked.split(b"\0")[0].decode()
        if card not in self.addresses:
            raise OSError("no address")
        return struct.pack("20s4s", b"", socket.inet_aton(self.addresses[card]))

    def test_the_card_with_the_router_counts_and_no_vpn(self):
        self.assertEqual(self.here.spot(), inspector.Spot("192.168.1.23", "wlan0", None))
        del self.addresses["wlan0"]
        self.assertEqual(self.here.spot().ip, "192.168.2.5")
        (self.here._cards / "usb0" / "carrier").write_text("0\n")
        self.assertIsNone(self.here.spot(), "the headset's USB card keeps its address without a cable")

    def test_a_public_address_is_no_home(self):
        self.addresses = {"wlan0": "203.0.113.9"}
        self.assertIsNone(self.here.spot())

    def test_only_a_computer_in_the_same_network_is_beside_it(self):
        spot = self.here.spot()
        self.assertTrue(self.here.beside(spot, "192.168.1.40"))
        for ip in ("192.168.2.40", "10.0.0.9", "192.168.7.7", "203.0.113.9", "127.0.0.1"):
            self.assertFalse(self.here.beside(spot, ip), ip)


class LanguageTests(unittest.TestCase):
    def test_the_real_translator_is_called_as_it_expects(self):
        host = types.SimpleNamespace(pref=lambda key, default=None: default)
        self.assertEqual(fy_frontend.spoken_all(host, [inspector.TITLE]), {})


if __name__ == "__main__":
    unittest.main()
