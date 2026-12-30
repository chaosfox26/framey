"""The link to Steam's pages: list them, open one, and check the port is this user's."""

import asyncio
import base64
import json
import os
import re
import sys
import urllib.parse

MAX_MSG = 4 << 20


def overlay_key(url, want):
    p = urllib.parse.urlsplit(url)
    return any(
        urllib.parse.parse_qs(q).get("vrOverlayKey") == [want]
        for q in (p.query, p.fragment.partition("?")[2])
    )


async def close_writer(writer):
    """Release an owned TCP writer even if shutdown cancels the caller again."""
    writer.close()
    wait = getattr(writer, "wait_closed", None)
    if not callable(wait):
        return
    cleanup = asyncio.ensure_future(wait())
    cancelled = False
    while not cleanup.done():
        try:
            await asyncio.shield(cleanup)
        except asyncio.CancelledError:
            cancelled = True
        except Exception:
            break
    if not cleanup.cancelled():
        cleanup.exception()
    if cancelled:
        raise asyncio.CancelledError


class WS:
    host = None  # Framey's own copy of this class carries its host.

    def __init__(self, reader, writer):
        self.most = MAX_MSG  # Only a page with a plugin made for Framey 1.0 may send more.
        self.r, self.w = reader, writer

    @classmethod
    async def open(cls, url):
        host = cls.host
        if not host.cdp_owner_ok():
            raise OSError("the port on 127.0.0.1:8080 is not owned by this user")
        r, w = await asyncio.wait_for(asyncio.open_connection(*host.CDP), 5)
        key = base64.b64encode(os.urandom(16)).decode()
        try:
            w.write(
                (
                    "GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
                    % (urllib.parse.urlsplit(url).path, *host.CDP, key)
                ).encode()
            )
            head = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 5)
            if b" 101 " not in head.split(b"\r\n")[0]:
                raise ConnectionError("handshake refused")
        except BaseException:
            await close_writer(w)
            raise
        return cls(r, w)

    def frame(self, op, data):
        n = len(data)
        head = bytes([0x80 | op]) + (
            bytes([0x80 | n])
            if n < 126
            else bytes([0xFE]) + n.to_bytes(2, "big")
            if n < 65536
            else bytes([0xFF]) + n.to_bytes(8, "big")
        )
        mask = os.urandom(4)
        # As one large number: byte by byte, a long answer would hold up everything else that Framey does.
        key = (mask * (n // 4 + 1))[:n]
        masked = int.from_bytes(data, "little") ^ int.from_bytes(key, "little")
        return head + mask + masked.to_bytes(n, "little")

    async def send(self, obj):
        self.w.write(self.frame(1, json.dumps(obj).encode()))
        await self.w.drain()

    async def recv(self):
        msg = b""
        try:
            while True:
                b1, b2 = await self.r.readexactly(2)
                n = b2 & 127
                if n > 125:
                    n = int.from_bytes(await self.r.readexactly(2 if n == 126 else 8), "big")
                if len(msg) + n > self.most:
                    return None
                data = await self.r.readexactly(n)
                op = b1 & 15
                if op == 8:
                    return None
                if op == 9:
                    self.w.write(self.frame(10, data))
                elif op != 10:
                    msg += data
                    if b1 & 0x80:
                        return msg.decode()
        except asyncio.IncompleteReadError:
            return None

    def close(self):
        self.w.close()

    def abort(self):
        """Drop a stuck connection; close() waits for unsent data."""
        self.w.transport.abort()


def cdp_owner_ok(host, path="/proc/net/tcp"):
    if not sys.platform.startswith("linux"):
        return True
    if host.CDP[0] != "127.0.0.1" or type(host.CDP[1]) is not int or not 1 <= host.CDP[1] <= 65535:
        return False
    listener, owners = b"0100007F:%04X" % host.CDP[1], []
    try:
        # Linux lists the open doors before the connections. Reading on takes it six times as long,
        # and each of Steam's pages asks for this every five seconds. So: small bites, and stop there.
        with open(path, "rb", 600) as f:
            next(f, None)
            for row in map(bytes.split, f):
                if len(row) > 7 and row[3] != b"0A":
                    break
                if len(row) > 7 and row[1] == listener:
                    owners.append(int(row[7]))
    except OSError:
        return False
    return bool(owners) and all(u == os.getuid() for u in owners)


async def tabs(host):
    if not host.cdp_owner_ok():
        raise OSError("the port on 127.0.0.1:8080 is not owned by this user")
    r, w = await asyncio.wait_for(asyncio.open_connection(*host.CDP), 3)
    try:
        w.write(("GET /json HTTP/1.1\r\nHost: %s:%d\r\n\r\n" % host.CDP).encode())
        head = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 3)
        body = await asyncio.wait_for(
            r.readexactly(int(re.search(rb"Content-Length:\s*(\d+)", head, re.I)[1])), 3
        )
    finally:
        await close_writer(w)
    return json.loads(body)
