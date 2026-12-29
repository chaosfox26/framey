"""Stands in for Steam: two pages, on a free local port, that accept Framey's window and button.

It prints its port, then "loaded" each time one of the two is in its page. The pages
themselves are the ones the tests use (tests/fixtures/j/jharness.py).
"""

import asyncio
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/fixtures/j"))

from jharness import WorldPage  # noqa: E402

ADDRESS = "https://steamloopback.host/routes/?vrOverlayKey=valve.steam.gamepadui."
PARTS = {"main": "Framey", "bar": "FYBar"}  # what Framey defines in each page
loaded = set()


async def read_frame(reader):
    """One WebSocket message from Framey, or None when it closes. Its frames are always masked."""
    first, second = await reader.readexactly(2)
    size = second & 127
    if size > 125:
        size = int.from_bytes(await reader.readexactly(2 if size == 126 else 8), "big")
    mask = await reader.readexactly(4)
    data = await reader.readexactly(size)
    if first & 15 == 8:
        return None
    keys = (mask * (size // 4 + 1))[:size]
    whole = int.from_bytes(data, "big") ^ int.from_bytes(keys, "big")
    return json.loads(whole.to_bytes(size, "big"))


def frame(text):
    data = text.encode()
    size = bytes([len(data)]) if len(data) < 126 else b"\x7e" + len(data).to_bytes(2, "big")
    return b"\x81" + size + data


async def answer(reader, writer):
    try:
        path = (await reader.readuntil(b"\r\n\r\n")).split()[1]
        if path == b"/json":
            port = writer.get_extra_info("sockname")[1]
            pages = [
                {
                    "id": name,
                    "type": "page",
                    "url": ADDRESS + name,
                    "webSocketDebuggerUrl": "ws://127.0.0.1:%d/%s" % (port, name),
                }
                for name in PARTS
            ]
            body = json.dumps(pages).encode()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body))
            return
        writer.write(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
        name, page = path[1:].decode(), WorldPage()
        while (message := await read_frame(reader)) is not None:
            await page.send(message)
            if page.has(PARTS[name]) and name not in loaded:
                loaded.add(name)
                print("loaded", flush=True)
            while not page.q.empty():
                writer.write(frame(page.q.get_nowait()))
    except (asyncio.IncompleteReadError, ConnectionError):
        pass  # Framey stopped.
    finally:
        writer.close()


async def main():
    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    print(server.sockets[0].getsockname()[1], flush=True)
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
