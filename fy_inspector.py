"""For makers: Steam's pages in the inspector of a browser on another computer, behind a switch and a key.

Front door: METHODS for Framey's window, is_on(host) and end(host). Only in developer mode, and loaded at the first call.
While it is on, one door is open to the home network. Whoever has the key in the address gets a list of Steam's pages, the
inspector's own files, which Steam brings along, and a link to each page of the list. Nobody else gets an answer. It ends
after an hour, by its switch, with developer mode, with Framey, and when the headset joins another network. Nothing is
written to disk, and neither the key nor a wrong one is ever in the log.
"""

import asyncio
import contextlib
import dataclasses
import errno
import fcntl
import hmac
import html
import re
import secrets
import socket
import struct
import time
import weakref
from pathlib import Path

import fy_platform
from fy_home_net import Home, NoWay, Unknown, of_a_home
from fy_steam_page import PAGE_ID

LASTS = 3600  # Seconds.
LOOKS = 60  # How often it looks at the clock while it is on: a timer alone would stand still while the headset sleeps.
PORTS = range(7070, 7080)
LETTERS, LONG = "abcdefghjkmnpqrstuvwxyz23456789", 8  # None that look alike.
MISTYPED = re.compile(r"[a-z0-9]{5,12}")  # A letter too few or too many, or one that no key has.
SLOWEST = 30  # Seconds after many wrong keys from one computer.
PATIENCE = 5  # Seconds for a request to arrive, and for Steam to answer.
MOST, MOST_EACH, MOST_PAGES = 64, 32, 64  # Connections, from one computer, and pages in the list.
HEAD_MAX, FILE_MAX, PIECE = 1 << 14, 32 << 20, 1 << 16
FILE = re.compile(r"devtools/(?!page/|browser/)[\w-][\w./-]{0,300}", re.ASCII)
PAGE = "devtools/page/"
KIND = re.compile(rb"\r\ncontent-type:[ \t]*([\w/+.;= -]{1,100})\r\n", re.I)
LENGTH = re.compile(rb"\r\ncontent-length:[ \t]*(\d{1,10})\r\n", re.I)
PASSED_ON = ("sec-websocket-key", "sec-websocket-version", "sec-websocket-extensions")
ADDRESS_OF_CARD = 0x8915  # Linux's number for that question.

NO_HOME = "This headset is in no home network now. Connect it to your Wi-Fi, then try again."
NO_DOOR = "Framey could not open a way in for your computer. Restart Framey, then try again."
DEV_OFF = {"error": "Developer mode is off", "code": "dev_off"}

TITLE = "Look inside Steam"
HOW = "Press a page to open its inspector. All of this ends after an hour, or when you turn it off on the headset."
SILENT = "Steam is not answering now. Load this page again in a moment."
OTHER = "Another page"
SHARED = (
    "Steam's shared page",
    "Works behind all of Steam's windows. Most Decky plugins are here.",
)
MAIN = ("Steam's main window", "What you see when Steam's menu is open.")
PANEL = ("Framey", "Framey's window, with the page of the plugin that is open in it.")
BAR = ("Steam's bar", "The bar at the bottom, with Framey's button.")
LOOK = (
    "body{max-width:640px;margin:40px auto;padding:0 20px;background:#101018;color:#fff;font:18px/1.5 system-ui,sans-serif}"
    "p,small{color:#a9a9bd}small{display:block;font-size:16px}"
    "a{display:block;margin:10px 0;padding:14px 20px;border-radius:16px;background:#1d1d2b;color:#fff;font-weight:600;text-decoration:none}"
    "a:hover,a:focus{outline:2px solid #5585ff}a small{font-weight:400}"
)

_KNOWN = weakref.WeakKeyDictionary()


class Refused(Exception):
    """Why it cannot be turned on, in words for the person."""


@dataclasses.dataclass(frozen=True)
class Spot:
    """Where the headset is at home."""

    ip: str
    card: str
    network: str | None


class Here:
    """Which home network the headset is in, and who else is in it."""

    def __init__(self, home=None, cards="/sys/class/net"):
        self._home, self._cards = home or Home(), Path(cards)

    def _address(self, card):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            asked = struct.pack("256s", card.encode()[:15])
            return socket.inet_ntoa(fcntl.ioctl(s, ADDRESS_OF_CARD, asked)[20:24])

    def _spots(self):
        """Only real network cards: the address of a VPN would lead nobody here."""
        with contextlib.suppress(OSError):
            for card in sorted(self._cards.iterdir()):
                with contextlib.suppress(OSError, Unknown):
                    # A headset's USB card keeps an address of its own, also with no cable in it.
                    real = (card / "device").exists() and (
                        card / "carrier"
                    ).read_text().strip() == "1"
                    ip = self._address(card.name) if real else ""
                    if of_a_home(ip):
                        has_router = bool(self._home.routers(card.name))
                        yield has_router, Spot(ip, card.name, self._home.place(ip).network)

    def spot(self):
        return max(self._spots(), key=lambda found: found[0], default=(False, None))[1]

    def beside(self, spot, ip):
        """Is this computer in the same home network, without a router in between?"""
        try:
            place = self._home.place(ip)
        except (Unknown, NoWay):
            return False
        return of_a_home(ip) and place.near and place.card == spot.card


class Tries:
    """The wrong keys that came from one computer."""

    def __init__(self):
        self.turn, self.wrong, self.free = asyncio.Lock(), 0, 0.0


def _clock():
    return time.clock_gettime(time.CLOCK_BOOTTIME)  # Goes on while the headset sleeps.


def _parse(head):
    """The address asked for, and the headers by their names in small letters. ValueError if it is no request."""
    first, *lines = head.decode("latin-1").split("\r\n")
    if any(ord(letter) < 32 and letter != "\t" for line in lines for letter in line):
        raise ValueError("headers")
    asked = first.split(" ")
    if len(asked) != 2 or not asked[0].startswith("/"):
        raise ValueError("request")
    pairs = (line.partition(":") for line in lines if line)
    return asked[0].partition("?")[0], {name.lower(): value.strip() for name, _, value in pairs}


def _status(head):
    return head[9:12]  # After "HTTP/1.1 ".


async def _pump(reader, writer, left=None):
    """Pass on what comes, all of it or this many bytes."""
    while left is None or left > 0:
        piece = await reader.read(PIECE if left is None else min(PIECE, left))
        if not piece:
            return
        left = left if left is None else left - len(piece)
        writer.write(piece)
        await writer.drain()


async def _both_ways(*pairs):
    """Until one side hangs up."""
    ways = [asyncio.ensure_future(_pump(*pair)) for pair in pairs]
    try:
        await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for way in ways:
            way.cancel()
        await asyncio.gather(*ways, return_exceptions=True)


def _notice_silence(writer):
    """A computer that was switched off says nothing. Linux asks it now and then, only on this connection."""
    s = writer.get_extra_info("socket")
    s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for option, seconds in (("TCP_KEEPIDLE", 30), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
        s.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), seconds)


def _send(writer, status, kind, length, *more):
    lines = ("HTTP/1.1 " + status, "Content-Type: " + kind, "Content-Length: %d" % length)
    safe = ("Referrer-Policy: no-referrer", "X-Content-Type-Options: nosniff", "Connection: close")
    writer.write("\r\n".join((*lines, *safe, *more, "", "")).encode("latin-1"))


class Inspector:
    def __init__(self, host, here=None, clock=_clock):
        self._host, self._here, self._clock = weakref.ref(host), here or Here(), clock
        self._turn = asyncio.Lock()
        self._door = self._spot = self._timer = None
        self._port, self._until, self._key = 0, 0.0, ""
        self._forget()

    def _forget(self):
        self._open = {}  # {task: (address, writer)} of all connections.
        self._looking = {}  # {task: page} of those that inspect one.
        self._tries = {}
        self._seen = self._wrong = False

    # ---------- on and off ----------

    def on(self):
        """Is it on, and may it still be? Whoever asks ends it when its time is over."""
        if self._door is None:
            return False
        host, spot = self._host(), self._here.spot()
        moved = spot is not None and spot != self._spot  # Without a network nobody gets here.
        if host is None or not host.dev_on() or self._clock() >= self._until or moved:
            self.stop()
        return self._door is not None

    async def start(self):
        async with self._turn:
            if self.on():
                return
            spot = self._here.spot()
            if spot is None:
                raise Refused(NO_HOME)
            self._forget()
            door, self._port = await self._open_door(spot.ip)
            self._key = "".join(secrets.choice(LETTERS) for _ in range(LONG))
            self._door, self._spot, self._until = door, spot, self._clock() + LASTS
            self._tick()
            if self._door is not None:  # Developer mode may have been turned off meanwhile.
                self._host().log("Steam's pages are open to a computer with the key, for an hour")

    async def _open_door(self, ip):
        for port in PORTS:
            try:
                return await asyncio.start_server(self._came, ip, port, limit=HEAD_MAX), port
            except OSError as e:
                if e.errno != errno.EADDRINUSE:
                    break
        raise Refused(NO_DOOR)

    def _tick(self):
        if self.on():
            wait = min(LOOKS, max(0.0, self._until - self._clock()))
            self._timer = asyncio.get_running_loop().call_later(wait, self._tick)

    def stop(self):
        door, self._door, self._key = self._door, None, ""
        if door is None:
            return
        door.close()
        if self._timer:
            self._timer.cancel()
        me, connections = asyncio.current_task(), list(self._open.items())
        self._forget()
        for task, (_, writer) in connections:
            writer.transport.abort()
            if task is not me:
                task.cancel()
        if self._host():
            self._host().log("Steam's pages are closed to other computers again")
        self._tell()

    def _tell(self):
        """Framey's window asks again, if this page is open in it. What is new is only in the answer."""
        host = self._host()
        if host:
            host.spawn(host.notify_page("_core", "inspector", {}))

    def state(self):
        if not self.on():
            return {"on": False}
        return {
            "on": True,
            "address": "%s:%d" % (self._spot.ip, self._port),
            "key": self._key[:4] + "-" + self._key[4:],
            "left": round(self._until - self._clock()),
            "pages": len(self._looking),
            "seen": self._seen,
            "wrong": self._wrong,
        }

    # ---------- who comes in ----------

    async def _came(self, reader, writer):
        task, ip = asyncio.current_task(), writer.get_extra_info("peername")[0]
        same = sum(ip == other for other, _ in self._open.values())
        if len(self._open) >= MOST or same >= MOST_EACH or not self.on():
            return writer.transport.abort()
        if not self._here.beside(self._spot, ip):
            return writer.transport.abort()
        self._open[task] = ip, writer
        try:
            await self._answer(reader, writer, ip)
        except (OSError, ValueError, EOFError, asyncio.LimitOverrunError, asyncio.TimeoutError):
            pass  # It hung up, took too long, or sent no request.
        finally:
            self._open.pop(task, None)
            writer.close()

    async def _answer(self, reader, writer, ip):
        async with asyncio.timeout(PATIENCE):
            # A browser tries with encryption first. Hung up on at once, it goes on without.
            if await reader.readexactly(4) != b"GET ":
                return
            head = await reader.readuntil(b"\r\n\r\n")
        path, headers = _parse(head)
        given, _, rest = path[1:].partition("/")
        if not await self._is_right(ip, given):
            return
        if not rest:
            await self._list(writer)
        elif rest.startswith(PAGE):
            await self._inspect(rest[len(PAGE) :], headers, reader, writer)
        elif FILE.fullmatch(rest) and ".." not in rest:
            await self._file(rest, writer)
        else:
            _send(writer, "404 Not Found", "text/plain", 0)

    async def _is_right(self, ip, given):
        """One try at a time from each computer, and after a wrong one it waits, longer each time."""
        given = given.lower().replace("-", "")
        if len(given) != LONG or not set(given) <= set(LETTERS):
            if MISTYPED.fullmatch(given):
                self._news(self._seen, True)
            return False  # Not a try, such as a browser that asks for the site's little picture.
        if ip not in self._tries and len(self._tries) >= MOST:
            self._tries.pop(next(iter(self._tries)))
        tries = self._tries.setdefault(ip, Tries())
        async with tries.turn:
            await asyncio.sleep(max(0.0, tries.free - self._clock()))
            right = self._door is not None and hmac.compare_digest(given, self._key)
            tries.wrong = 0 if right else min(tries.wrong + 1, 10)
            if not right:
                tries.free = self._clock() + min(SLOWEST, 2 ** (tries.wrong - 1))
        self._news(self._seen or right, not right)
        return right

    def _news(self, seen, wrong):
        if (seen, wrong) != (self._seen, self._wrong):
            self._seen, self._wrong = seen, wrong
            self._tell()

    # ---------- what they get ----------

    async def _pages(self):
        found = await self._host().tabs()
        good = [p for p in found if isinstance(p, dict) and p.get("type") == "page"]
        return [p for p in good if PAGE_ID.match(str(p.get("id", "")))][:MOST_PAGES]

    def _named(self, pages):
        """[(name, what it is, id)], those that a maker looks for first."""
        host, shared = self._host(), fy_platform.shared_page(pages)
        windows = {
            fy_platform.MAIN_OVERLAY: MAIN,
            fy_platform.PANEL_OVERLAY: PANEL,
            fy_platform.BAR_OVERLAY: BAR,
        }
        known, others = {}, []
        for page in pages:
            url = str(page.get("url", ""))
            words = SHARED if page is shared else None
            for key, name in windows.items():
                words = words or (name if host.overlay_key(url, key) else None)
            if words and words not in known:
                known[words] = page["id"]
            else:
                title = " ".join(str(page.get("title", ""))[:100].split())
                others.append((title or OTHER, url.partition("?")[0][:100], page["id"]))
        first = [(*words, known[words]) for words in (PANEL, SHARED, MAIN, BAR) if words in known]
        return first + others

    async def _list(self, writer):
        host = self._host()
        try:
            pages = self._named(await self._pages())
        except (OSError, ValueError, TypeError, EOFError, asyncio.TimeoutError):
            pages = []
        words = {TITLE, HOW, SILENT, OTHER, *SHARED, *MAIN, *PANEL, *BAR}
        part = host.use("fy_frontend")
        said = part.spoken_all(host, sorted(words)) if part else {}

        def say(text):
            return html.escape(said.get(text, text) if text in words else text)

        at = "%s:%d/%s/" % (self._spot.ip, self._port, self._key)
        link = '<a href="http://%sdevtools/inspector.html?ws=%s%s" target="_blank" rel="noopener">%s<small>%s</small></a>'
        body = "".join(link % (at, at, PAGE + page, say(n), say(what)) for n, what, page in pages)
        text = (
            '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<link rel="icon" href="data:,"><title>%s</title><style>%s</style><h1>%s</h1><p>%s</p>%s'
            % (say(TITLE), LOOK, say(TITLE), say(HOW if pages else SILENT), body)
        ).encode()
        allowed = (
            "Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src data:"
        )
        kind = "text/html; charset=utf-8"
        _send(writer, "200 OK", kind, len(text), allowed, "Cache-Control: no-store")
        writer.write(text)
        await writer.drain()

    @contextlib.asynccontextmanager
    async def _steam(self, path, *more):
        """Ask Steam: (its answer's head, the rest). Never says where the request came from, which Steam would refuse."""
        host = self._host()
        if not host.cdp_owner_ok():
            raise OSError("Steam's port is not this user's")
        async with asyncio.timeout(PATIENCE):
            reader, writer = await asyncio.open_connection(*host.CDP)
        try:
            lines = ("GET /%s HTTP/1.1" % path, "Host: %s:%d" % tuple(host.CDP), *more, "", "")
            writer.write("\r\n".join(lines).encode("latin-1"))
            async with asyncio.timeout(PATIENCE):
                head = await reader.readuntil(b"\r\n\r\n")
            yield head, reader, writer
        finally:
            writer.close()

    async def _file(self, path, writer):
        async with self._steam(path, "Connection: close") as (head, reader, _):
            long, kind = LENGTH.search(head), KIND.search(head)
            size = int(long[1]) if long else FILE_MAX + 1
            if _status(head) != b"200" or size > FILE_MAX:
                return _send(writer, "404 Not Found", "text/plain", 0)
            kept = "Cache-Control: private, max-age=%d" % LASTS
            _send(writer, "200 OK", kind[1].decode() if kind else "text/plain", size, kept)
            await _pump(reader, writer, size)

    async def _inspect(self, page, headers, reader, writer):
        """A link to one page of the list, and to nothing else."""
        asks = headers.get("upgrade", "").lower() == "websocket"
        if not asks or page not in {known["id"] for known in await self._pages()}:
            return _send(writer, "404 Not Found", "text/plain", 0)
        given = ["%s: %s" % (name, headers[name]) for name in PASSED_ON if name in headers]
        more = ("Upgrade: websocket", "Connection: Upgrade", *given)
        async with self._steam(PAGE + page, *more) as (head, steam, to_steam):
            if _status(head) != b"101":
                return _send(writer, "502 Bad Gateway", "text/plain", 0)
            writer.write(head)
            _notice_silence(writer)
            task = asyncio.current_task()
            self._looking[task] = page
            self._tell()
            try:
                await _both_ways((reader, to_steam), (steam, writer))
            finally:
                if self._looking.pop(
                    task, None
                ):  # Otherwise all of it has ended, and that is said.
                    self._tell()


def is_on(host):
    known = _KNOWN.get(host)
    return known is not None and known.on()


def end(host):
    """At once, connections included."""
    known = _KNOWN.get(host)
    if known is not None:
        known.stop()


async def look(host, arg=None):
    if not host.dev_on():
        return DEV_OFF
    known = _KNOWN.get(host)
    return known.state() if known else {"on": False}


async def change(host, arg):
    on = arg.get("on") if isinstance(arg, dict) else None
    if type(on) is not bool:
        return {"error": "Say on or off", "code": "bad_value"}
    if not on:
        end(host)
    elif host.dev_on():
        try:
            await _KNOWN.setdefault(host, Inspector(host)).start()
        except Refused as e:
            return {"on": False, "error": str(e), "code": "not_on"}
    return await look(host)


METHODS = {"inspect_look": look, "inspect_set": change}
