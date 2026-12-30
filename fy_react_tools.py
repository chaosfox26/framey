"""For makers: connects React's own tools, a program on their computer, to Steam's page.

Front door: turn_on, turn_off, is_on, and unsaid for a reason that nobody could read. The maker starts `npx react-devtools` and brings its port to the headset with SSH, so
Framey asks only the headset itself and opens nothing to the network. The tool must be in the page before React is, so
Steam's shared page loads once more, with it. A page that does not come back is loaded again without it.
"""

import asyncio
import contextlib
import json
import weakref
from time import monotonic

import fy_platform
from fy_steam_page import PAGE_ID

# False: nobody is offered it. True once a headset has shown what happens when Steam's shared page loads again: Steam's
# windows close and open, and nobody knows yet how SteamVR takes that. See design/dev-tools.md.
READY = False
PORT = (
    8097  # Where React's program listens, on the maker's computer and at this end of the SSH line.
)
TOOL_MAX = 4 << 20  # 0.6 MB in version 7.0.1.
FETCH = 10  # Seconds.
COMES_BACK = 40
LOOKS_EVERY = 0.5
ANSWERS = 5  # How long Steam's page may take for one answer.
MARK = b"ReactDevToolsBackend"
ON = "!!window.FrameyReactTools&&window.FrameyReactTools.on()"
END = "!!window.FrameyReactTools&&window.FrameyReactTools.end()"

NO_PROGRAM = (
    "React's tools do not answer. Start them on your computer with: npx react-devtools. Then connect with: "
    "ssh -R %d:127.0.0.1:%d steamos@<headset>" % (PORT, PORT)
)
NOT_THERE = "Steam's page is not connected now. Try again in a moment."
LOST = "Framey's file fy-react-tools.js is missing. Repair Framey to get it back."
TOOK_OUT = "Steam's page did not come back with React's tools in it, so Framey loaded it again without them."

STUCK = "Steam's page stands still. Restart Steam: it then starts without React's tools."
_unsaid = (
    weakref.WeakKeyDictionary()
)  # Framey's window closes with Steam's, so the reason waits for the next one.


def keep_for_later(host, why):
    host.log("React's tools:", why)
    _unsaid[host] = why
    return why


def unsaid(host):
    """Why it failed last time, once, for whoever opens the page again."""
    return _unsaid.pop(host, "")


async def _fetch():
    """The tool as React's program sends it, or None."""
    with contextlib.suppress(OSError, ValueError, TimeoutError, asyncio.IncompleteReadError):
        async with asyncio.timeout(FETCH):
            reader, writer = await asyncio.open_connection("127.0.0.1", PORT)
            try:
                # 1.0, so that the answer comes in one piece and ends with the connection.
                writer.write(b"GET / HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
                await writer.drain()
                raw = b""
                while part := await reader.read(1 << 16):
                    raw += part
                    if len(raw) > TOOL_MAX:
                        return None
            finally:
                writer.close()
        head, _, body = raw.partition(b"\r\n\r\n")
        if head.split(b"\r\n", 1)[0].split()[1:2] == [b"200"] and MARK in body:
            return body.decode()
    return None


class _Link:
    """One connection to Steam's shared page. What it asked for ends with it."""

    def __init__(self, ws):
        self.ws, self.number = ws, 0

    async def __call__(self, method, **params):
        self.number += 1
        async with asyncio.timeout(ANSWERS):
            await self.ws.send({"id": self.number, "method": method, "params": params})
            while (raw := await self.ws.recv()) is not None:
                reply = json.loads(raw)
                if reply.get("id") == self.number:
                    if "error" in reply:
                        raise RuntimeError("Steam's page refused " + method)
                    return reply["result"]
        raise ConnectionError("Steam's page hung up")

    async def says(self, expression):
        reply = await self("Runtime.evaluate", expression=expression, returnByValue=True)
        return reply["result"].get("value")


@contextlib.asynccontextmanager
async def _shared_page(host):
    page = fy_platform.shared_page(await host.tabs())
    if page is None or not PAGE_ID.match(page["id"]):
        raise ConnectionError("no shared page")
    at = (fy_platform.DEBUG_HOST, fy_platform.DEBUG_PORT, page["id"])
    ws = await host.WS.open("ws://%s:%d/devtools/page/%s" % at)
    try:
        yield _Link(ws)
    finally:
        ws.close()


async def _load_again(host, link):
    way_out = host.use("fy_way_out")
    if way_out:
        way_out.ended(host, "stopped")  # Framey asked for this, so it counts against no plugin.
    await link("Page.reload")


async def _came_back(host, link):
    """The tool is in the page, and Steam shows its window again."""
    end = monotonic() + COMES_BACK
    while monotonic() < end:
        await asyncio.sleep(LOOKS_EVERY)
        with contextlib.suppress(TimeoutError, RuntimeError, OSError, KeyError):
            window = any(
                fy_platform.MAIN_OVERLAY in tab.get("url", "") for tab in await host.tabs()
            )
            if window and await link.says("!!window.FrameyReactTools") is True:
                return True
    return False


async def turn_on(host):
    """None when it worked, or what to tell the person."""
    tool = await _fetch()
    if not tool:
        return NO_PROGRAM
    head = fy_platform.page_script(host.js("fy-react-tools.js")).strip().rstrip(";")
    if not head:
        return LOST
    loading = False
    try:
        async with _shared_page(host) as link:
            await link("Page.enable")
            await link(
                "Page.addScriptToEvaluateOnNewDocument",
                source="(%s)(function(){%s\n})" % (head, tool),
            )
            loading = True
            await _load_again(host, link)
            if await _came_back(host, link):
                return None
        async with _shared_page(host) as link:  # The one before is closed, so the tool stays out.
            await _load_again(host, link)
    except (OSError, RuntimeError, KeyError, ValueError, TimeoutError) as e:
        host.log("React's tools:", str(e) or type(e).__name__)
        return keep_for_later(host, STUCK) if loading else NOT_THERE
    return keep_for_later(host, TOOK_OUT)


async def _say(host, expression):
    try:
        async with asyncio.timeout(5), _shared_page(host) as link:
            return await link.says(expression) is True
    except (OSError, RuntimeError, KeyError, ValueError, TimeoutError):
        return False


async def is_on(host):
    return await _say(host, ON)


async def turn_off(host):
    await _say(host, END)
