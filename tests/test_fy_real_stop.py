"""Framey as a process of its own, with a pretend Steam: a stop takes its button out of the bar."""

import asyncio
import base64
import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

import framey

REAL_PORT = b'CDP = ("127.0.0.1", 8080)'
KEY = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
PAGE = "https://steamloopback.host/x?vrOverlayKey=valve.steam.gamepadui."


class PretendSteam:
    """Two pages that answer every request, and remember what each was asked to run."""

    def __init__(self):
        self.ran, self.loaded = {"main": [], "bar": []}, set()

    async def serve(self, reader, writer):
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            if head.startswith("GET /json"):
                await self.list_pages(writer)
            else:
                await self.page(head, reader, writer)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    async def list_pages(self, writer):
        url = "ws://127.0.0.1/devtools/page/"
        rows = [
            {"id": n, "type": "page", "url": PAGE + n, "webSocketDebuggerUrl": url + n}
            for n in self.ran
        ]
        body = json.dumps(rows).encode()
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
        await writer.drain()

    async def page(self, head, reader, writer):
        fields = dict(line.split(": ", 1) for line in head.split("\r\n")[1:] if ": " in line)
        key = next(v for k, v in fields.items() if k.lower() == "sec-websocket-key").encode()
        proof = base64.b64encode(hashlib.sha1(key + KEY).digest())
        writer.write(b"HTTP/1.1 101 Switching Protocols\r\nSec-WebSocket-Accept: " + proof)
        writer.write(b"\r\n\r\n")
        name = head.split()[1].rsplit("/", 1)[1]
        while True:
            _, size = await reader.readexactly(2)
            size &= 127
            if size > 125:
                size = int.from_bytes(await reader.readexactly(2 if size == 126 else 8), "big")
            mask, data = await reader.readexactly(4), await reader.readexactly(size)
            pad = (mask * (size // 4 + 1))[:size]
            plain = int.from_bytes(data, "big") ^ int.from_bytes(pad, "big")
            message = json.loads(plain.to_bytes(size, "big") or b"{}")
            body = json.dumps({"id": message.get("id"), "result": self.answer(name, message)})
            writer.write(b"\x81\x7e" + len(body).to_bytes(2, "big") + body.encode())

    def answer(self, name, message):
        params = message.get("params", {})
        text = params.get("expression", "")
        self.ran[name].append(text)
        if params.get("returnByValue"):
            return {"result": {"value": "object" if name in self.loaded else "undefined"}}
        if len(text) > 2000:
            self.loaded.add(name)
        return {"result": {"objectId": "core"}}


class RealProcessTests(unittest.IsolatedAsyncioTestCase):
    async def start(self, damage=lambda root: None):
        """Framey from a folder of its own. Its only Steam is the pretend one."""
        self.steam = PretendSteam()
        server = await asyncio.start_server(self.steam.serve, "127.0.0.1", 0, limit=1 << 24)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        port = server.sockets[0].getsockname()[1]
        home = pathlib.Path(tempfile.mkdtemp(prefix="fy-real-stop-"))
        self.addCleanup(shutil.rmtree, home, True)
        root, self.log = home / "framey", home / "log"
        for name in (*framey.MANIFEST, "LICENSE"):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(H.REPO / name, root / name)
        source = (root / "framey.py").read_bytes()
        self.assertEqual(source.count(REAL_PORT), 1, "never talk to the real Steam")
        pretend = REAL_PORT.replace(b"8080", b"%d" % port)
        (root / "framey.py").write_bytes(source.replace(REAL_PORT, pretend))
        (root / ".version").write_text("a" * 40)
        (root / "plugins").mkdir()
        damage(root)
        env = {"HOME": str(home), "PATH": os.defpath, "XDG_RUNTIME_DIR": str(home)}
        with open(self.log, "wb") as log:
            running = await asyncio.create_subprocess_exec(
                sys.executable, "-B", str(root / "framey.py"), env=env, stdout=log, stderr=log
            )
        self.addAsyncCleanup(self.end, running)
        return running

    async def end(self, running):
        if running.returncode is None:
            running.kill()
            await running.wait()

    async def opened(self, seconds):
        """The bar has its button, and the window got the last of its steps, not only its code."""
        ran = self.steam.ran["main"]
        return await H.settle(
            lambda: "bar" in self.steam.loaded and "Framey.restore()" in ran, seconds
        )

    async def test_the_button_leaves_the_bar_when_framey_stops(self):
        running = await self.start()
        self.assertTrue(await self.opened(40), self.log.read_text())
        before, began = len(self.steam.ran["bar"]), time.monotonic()
        running.terminate()
        await asyncio.wait_for(running.wait(), 15)
        self.assertLess(time.monotonic() - began, 5)
        await asyncio.sleep(0.1)
        self.assertIn(framey.WIPE_BAR, self.steam.ran["bar"][before:])

    async def test_a_lost_or_unreadable_card_never_costs_the_window(self):
        for kind, damage in (
            ("missing", lambda card: card.unlink()),
            ("empty", lambda card: card.write_bytes(b"")),
            ("unreadable", lambda card: card.write_bytes(b"\xff\xfe\xff")),
        ):
            with self.subTest(kind=kind):

                def lose(root, damage=damage):
                    damage(root / "fy-rescue.js")
                    (root / "fy-catalog.js").unlink()  # So that there is a card to draw.

                running = await self.start(lose)
                self.assertTrue(await self.opened(8), self.log.read_text())
                self.assertNotIn("attach failed", self.log.read_text())
                await self.end(running)


if __name__ == "__main__":
    unittest.main()
