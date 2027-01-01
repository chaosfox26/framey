"""A plugin's request to its device at home, over real connections, through the same code as the internet."""

import asyncio
import contextlib
import dataclasses
import http.server
import json
import pathlib
import shutil
import ssl
import subprocess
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
import fy_download
import fy_home_fetch
import fy_net
import fy_pieces
from fy_home_net import NoWay
from made_up_home import LAMP, ME, ROUTER, TV, HomeNet, Lan

ASKS = {"lamp": {"label": "your lamp", "why": "Turns it on", "port": 80, "scheme": "http"}}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_GET(self):
        size = int(self.headers.get("Content-Length") or 0)
        self.server.asked.append(
            (self.command, self.path, dict(self.headers), self.rfile.read(size))
        )
        to = self.server.leads_to
        self.send_response(307 if to and self.path == "/go" else 200)
        if to:
            self.send_header("Location", to)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "11")
        self.end_headers()
        self.wfile.write(b'{"on":true}')

    do_POST = do_GET


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads, self.server.asked, self.server.leads_to = True, [], None
        thread = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.net, self.dialled = HomeNet(), []
        file = pathlib.Path(folder.name, "settings.json")
        self.net.dial = self.dial
        self.devices = fy_devices.Devices(
            file.parent / "home-devices.json", self.net, self.net.lookup, log=lambda *_: None
        )
        self.asks = dict(ASKS)
        self.host = types.SimpleNamespace(
            CONF=file,
            PLUGINS=file.parent,
            HOME=file.parent,
            home_devices=self.devices,
            log=lambda *_: None,
            settings=lambda: {"prefs": {}},
            manifest=lambda path: {"id": path.name, "home": self.asks},
            plugin_dir=lambda pid: file.parent / pid,
            decky_managed=lambda meta: False,
            ui_sender=lambda: None,  # Framey's window is not there.
            dirs=lambda pid: types.SimpleNamespace(
                runtime=file.parent / "rt", data=file.parent / "data"
            ),
            use={"fy_home_fetch": fy_home_fetch}.get,
        )

    def dial(self, ip, port, patience=None):
        self.dialled.append((ip, port))
        if ip not in self.net.devices or ip in self.net.silent:
            raise OSError("nobody there")
        self.net.heard.add(self.net.really.get(ip, ip))
        sock = Lan()
        sock.settimeout(patience or 5)
        sock.connect(self.server.server_address)
        sock.ends = (self.net.me, self.net.really.get(ip, ip))
        return sock

    def agree(self, host=LAMP):
        self.devices.agree("switch", "lamp", "Lamp", self.devices.look("http", host, 80))

    async def get(self, url="home://lamp/state", pid="switch", **arg):
        return await fy_net.fetch(self.host, {"url": url, "pid": pid, **arg})

    async def refused(self, code, *args, **kw):
        before = len(self.server.asked)
        reply = await self.get(*args, **kw)
        self.assertEqual(reply.get("code"), code, reply)
        self.assertEqual(len(self.server.asked), before, "nothing may be sent")
        for private in ("192.168", "02:00", "home-1"):
            self.assertNotIn(private, json.dumps(reply))


class RequestTests(Case):
    async def test_an_agreed_device_answers(self):
        self.agree()
        reply = await self.get(
            "home://lamp/state?room=1", method="POST", body="on", headers={"X-Key": "made-up"}
        )
        self.assertEqual((reply["status"], reply["text"]), (200, '{"on":true}'))
        ((method, path, headers, body),) = self.server.asked
        self.assertEqual((method, path, body), ("POST", "/state?room=1", b"on"))
        self.assertEqual((headers["Host"], headers["X-Key"]), (LAMP, "made-up"))
        self.assertNotIn("192.168", json.dumps(reply))

    async def test_a_large_answer_and_a_file_come_from_it_only_with_the_same_agreement(self):
        self.host.use = {
            "fy_home_fetch": fy_home_fetch,
            "fy_pieces": fy_pieces,
            "fy_download": fy_download,
        }.get
        self.host.enabled = lambda pid: True
        for ask in ({"do": "open"}, {"do": "download", "to": "film.webm"}):
            await self.refused("home_not_allowed", **ask)
            await self.refused("blocked_address", "https://%s/film" % LAMP, **ask) if "to" not in ask else None
        self.agree()
        reply = await self.get(do="open")
        self.assertEqual((reply["status"], reply["b64"]), (200, "eyJvbiI6dHJ1ZX0="))
        reply = await self.get(do="download", to="film.webm")
        while reply.get("state") != "done":
            self.assertNotIn("error", reply)
            reply = await self.get(do="watch", job=reply["job"], turn=reply["turn"])
        file = self.host.dirs("switch").data / "film.webm"
        self.assertEqual(file.read_bytes(), b'{"on":true}')
        self.net.really[LAMP] = TV
        await self.refused("home_changed", do="open")

    async def test_ways_to_write_it(self):
        self.agree()
        for url, path in (
            ("home://lamp", "/"),
            ("HOME://lamp/", "/"),
            ("home://lamp?x=1", "/?x=1"),
            ("home://lamp/a#b", "/a"),
        ):
            self.assertEqual((await self.get(url))["status"], 200, url)
            self.assertEqual(self.server.asked[-1][1], path)

    async def test_addresses_that_are_none(self):
        self.agree()
        for url in (
            "home://",
            "home:///x",
            "home://lamp:8080/",
            "home://me@lamp/",
            "home://lamp\\x",
            "home://lamp/a b",
            "home://lamp/" + "x" * 3000,
            "home://LAMP.local/",
        ):
            await self.refused("bad_url", url)
        self.assertEqual(len(self.dialled), 1, "only the first look")

    async def test_a_plain_address_at_home_stays_closed_also_when_agreed(self):
        self.agree()
        await self.refused("scheme", "http://%s/state" % LAMP)
        await self.refused("blocked_address", "https://%s/state" % LAMP)
        self.host.settings = lambda: {"prefs": {"dev": {"enabled": True}}}
        await self.refused("blocked_address", "http://%s/state" % LAMP)

    async def test_without_agreement_or_for_another_plugin(self):
        await self.refused("home_not_allowed")
        self.agree()
        await self.refused("home_not_allowed", pid="film-night")
        self.assertEqual(len(self.dialled), 1)

    async def test_a_device_that_plugin_json_no_longer_names(self):
        self.agree()
        self.asks.clear()
        await self.refused("home_not_allowed")
        self.asks["lamp"] = {**ASKS["lamp"], "scheme": "https"}
        await self.refused("home_not_allowed")

    async def test_changed_away_gone_or_the_headset(self):
        self.agree()
        self.net.really[LAMP] = TV
        await self.refused("home_changed")
        self.net.really.clear()
        self.net.silent.add(LAMP)
        await self.refused("home_unreachable")
        self.net.silent.clear()
        with mock.patch.object(self.net, "dial", side_effect=NoWay("the Wi-Fi went away just now")):
            await self.refused("home_unreachable")
        self.assertEqual(self.devices.state("switch", "lamp"), "missing")
        self.net.silent.clear()
        self.net.id = "hotel"
        await self.refused("home_away")
        self.net.id = "home-1"
        self.net.mine.add(LAMP)
        await self.refused("home_closed")
        self.net.mine.discard(LAMP)
        self.assertEqual((await self.get())["status"], 200)
        self.assertEqual(self.devices.state("switch", "lamp"), "ready")

    async def test_a_new_address(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        self.net.devices["192.168.1.77"] = self.net.devices.pop(LAMP)
        self.net.names["lamp.local"] = ["192.168.1.77"]
        self.assertEqual((await self.get())["status"], 200)
        self.assertEqual(self.dialled[-1], ("192.168.1.77", 80))

    async def test_a_name_with_one_address_that_does_not_answer(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        self.net.names["lamp.local"] = [TV, LAMP]
        self.net.silent.add(TV)
        reply = await self.get()
        self.assertEqual(reply.get("status"), 200, reply)
        self.assertEqual(self.server.asked[-1][2]["Host"], "lamp.local")

    async def test_a_missing_part_is_said(self):
        self.agree()
        self.host.use = {}.get
        await self.refused("home_missing")

    async def test_a_fault_means_no(self):
        self.agree()
        self.net.own = lambda ip: 1 / 0
        await self.refused("home_unknown")

    async def test_no_connection_is_left_open(self):
        self.agree()
        opened, dial = [], self.net.dial
        self.net.dial = lambda *a: opened.append(dial(*a)) or opened[-1]
        await self.get()
        self.net.really[LAMP] = TV
        await self.refused("home_changed")
        self.assertEqual([s.fileno() for s in opened], [-1, -1])


class RedirectTests(Case):
    async def test_to_another_page_of_the_same_device(self):
        self.agree()
        for to in ("/there", "http://%s/there" % LAMP, "http://%s:80/there" % LAMP):
            self.server.leads_to = to
            reply = await self.get("home://lamp/go", method="POST", body="on")
            self.assertEqual(reply["status"], 200, to)
            self.assertEqual(self.server.asked[-1][1::2], ("/there", b"on"))

    async def test_to_anywhere_else(self):
        self.agree()
        for to in (
            "http://%s:8080/x" % LAMP,
            "https://%s/x" % LAMP,
            "http://%s/x" % TV,
            "http://%s/x" % ROUTER,
            "http://127.0.0.1:8080/x",
            "https://example.com/x",
            "home://lamp/x",
            "file:" + "///etc/made-up",
        ):
            self.server.leads_to = to
            count = len(self.dialled)
            reply = await self.get("home://lamp/go")
            self.assertEqual(reply.get("code"), "redirect_blocked", to)
            self.assertEqual(len(self.dialled), count + 1, "nobody else is connected to")

    async def test_in_a_circle(self):
        self.agree()
        self.server.leads_to = "/go"
        self.assertEqual((await self.get("home://lamp/go"))["code"], "redirect_blocked")
        self.assertEqual(len(self.server.asked), fy_net.HOPS_MAX + 1)

    async def test_a_website_that_points_into_the_home(self):
        self.agree()
        self.server.leads_to = "http://%s/state" % LAMP
        opener = lambda scheme, host, ip, port, share: self.website()
        for to in ("https://%s/state" % LAMP, "home://lamp/state"):
            self.server.leads_to = to
            with self.assertRaises(fy_net.NetError) as caught:
                await fy_net.fetch_plugin(
                    "switch",
                    "https://good.test/go",
                    resolver=lambda h, p: ["93.184.216.34"],
                    opener_factory=opener,
                )
            self.assertIn(caught.exception.code, ("blocked_address", "redirect_blocked"))
        self.assertEqual(len(self.dialled), 1)

    def website(self):
        sock = Lan()
        sock.connect(self.server.server_address)
        sock.ends = (ME, "93.184.216.34")
        return sock


@unittest.skipUnless(shutil.which("openssl"), "openssl makes the certificates")
class EncryptedTests(Case):
    def setUp(self):
        super().setUp()
        self.asks["lamp"] = {**ASKS["lamp"], "scheme": "https", "port": 443}
        self.plain = self.server.socket
        self.certify("lamp")

    def certify(self, name):
        """From now on the server shows a certificate that it made itself."""
        folder = self.host.HOME
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "2",
                "-subj",
                "/CN=" + name,
            ]
            + ["-keyout", folder / "key", "-out", folder / "crt"],
            check=True,
            capture_output=True,
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(folder / "crt", folder / "key")

        def get_request():
            sock, address = self.plain.accept()
            sock.settimeout(5)
            return context.wrap_socket(sock, server_side=True), address

        self.server.get_request = get_request

    def agree(self):
        self.devices.agree("switch", "lamp", "Lamp", self.devices.look("https", LAMP, 443))

    async def test_a_certificate_the_device_made_itself(self):
        self.agree()
        self.assertEqual((await self.get())["status"], 200)
        self.certify("another")
        await self.refused("home_certificate")
        self.assertEqual(self.devices.state("switch", "lamp"), "certificate")
        self.devices.choose("switch", "lamp", "Lamp", self.devices.look("https", LAMP, 443))
        self.assertEqual((await self.get())["status"], 200)

    async def test_one_that_others_vouched_for_is_replaced_by_one_of_its_own(self):
        self.agree()
        device = self.devices._plugins["switch"]["lamp"]
        self.devices._plugins["switch"]["lamp"] = dataclasses.replace(device, certificate=None)
        await self.refused("home_certificate")
        self.assertEqual(self.devices.state("switch", "lamp"), "certificate")

    async def test_a_device_that_greets_one_letter_at_a_time(self):
        self.agree()
        over, socks, before = threading.Event(), [], self.net.dial

        def get_request():
            sock, address = self.plain.accept()
            threading.Thread(target=drip, args=(sock,), daemon=True).start()
            return sock.dup(), address

        def drip(sock):
            with sock, contextlib.suppress(OSError):
                for byte in b"\x16\x03\x03\x40\x00\x02\x00\x3f\xfc\x03\x03" + bytes(16000):
                    if over.wait(0.02):
                        return
                    sock.sendall(bytes([byte]))

        def dial(*args):
            socks.append(before(*args))
            return socks[-1]

        self.addCleanup(over.set)
        self.server.get_request, self.net.dial = get_request, dial
        self.server.process_request = lambda sock, _: sock.close()
        began = time.monotonic()
        reply = await asyncio.wait_for(self.get(timeout=1), 6)
        self.assertIn(reply.get("code"), ("network", "timeout"))
        self.assertLess(time.monotonic() - began, 4)
        self.assertEqual([s.fileno() for s in socks], [-1])

    async def test_a_device_that_no_longer_speaks_https(self):
        self.agree()
        self.server.get_request = self.plain.accept
        self.server.handle_error = lambda *_: None
        await self.refused("network")


if __name__ == "__main__":
    unittest.main()
