"""The way from a Decky plugin's page to the programs of its own plugin, which listen on this headset.

In Decky a page asks http://localhost:PORT by itself. Here it asks this door, which runs in the plugin's own helper and
passes everything on, to and fro. Only a port on which that helper itself or a program it started listens is reached:
never Steam's, Framey's or another plugin's. So the page gets nothing that its helper could not have asked for it. Only
this computer can reach the door, and only with the secret in its address.
"""

import asyncio
import hmac
import os
import re
import secrets
import time

from . import decky_streams

HEAD_MAX = 65536
HEAD_WAIT = 3  # Seconds for a browser to say what it wants.
STARTING = 20  # Seconds in which a program may still be starting. A translated one takes longer than usual.
AGAIN = 0.1
TOGETHER = 16
PIECE = 65536
# What a page sees of the program's answer is up to its own plugin, so the program's rules for other pages do not count.
OPEN = b"Access-Control-Allow-Origin: *\r\nAccess-Control-Expose-Headers: *\r\n"
MAY_ASK = (
    b"HTTP/1.1 204 No Content\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Headers: %s\r\n"
    b"Access-Control-Allow-Methods: GET, HEAD, POST, PUT, PATCH, DELETE\r\nConnection: close\r\n\r\n"
)
# Of the page, and not of what it asks.
KEPT_BACK = {"host", "origin", "referer", "cookie", "connection"}
# The page a Decky plugin is in under Decky. Some programs answer no other one.
PAGE = "https://steamloopback.host"
STEAM = 8080  # Steam's own door for developers. Closed even when a plugin has started Steam anew.
# An address on this headset to which a program sends the page on: its port, or none when it is the same program.
MOVED = re.compile(
    r"(?:http://(?:localhost|127\.0\.0\.1|\[::1\])(?::(\d+))?)?(?=/(?!/))", re.IGNORECASE
)
TOKENS = re.compile(r"[\w, -]{0,1000}")


class Refused(Exception):
    """The number of the answer."""


def family(proc="/proc"):
    """The numbers of this process and of all programs that it started."""
    kin = decky_streams.core_part("fy_backend_kin")
    here = os.getpid()
    there = {int(name): kin.of(int(name), proc) for name in os.listdir(proc) if name.isdigit()}
    return {here, *kin.descended({here: here}, there)}


def _listeners(port):
    """Linux's numbers for the sockets that listen on this port."""
    found = set()
    for table in ("tcp", "tcp6"):
        try:
            with open("/proc/self/net/" + table) as lines:
                rows = [line.split() for line in lines][1:]
        except OSError:
            continue  # No IPv6 here.
        found.update(
            row[9] for row in rows if row[3] == "0A" and int(row[1].rpartition(":")[2], 16) == port
        )
    return found


def _sockets(number):
    folder = "/proc/%d/fd" % number
    try:
        for name in os.listdir(folder):
            kind, _, socket = os.readlink(folder + "/" + name).partition(":[")
            if kind == "socket":
                yield socket[:-1]
    except OSError:
        return  # It has ended, or another account runs it.


_own = {}  # {port: the sockets there that were found to be this plugin's}. Linux gives no number twice.


def whose(port):
    """True when only this plugin's programs listen there, False when anybody else does, None when nobody does."""
    wanted = _listeners(port)
    if not wanted:
        return None
    # Looking through all programs takes long, and the plugin waits meanwhile.
    if _own.get(port) != wanted:
        if not wanted <= {socket for number in family() for socket in _sockets(number)}:
            return False
        _own[port] = wanted
    return True


class Door:
    """`busy(count)` hears how many connections are open. Everything runs in the loop of the helper."""

    def __init__(self, busy=None):
        self._busy, self._secret = busy, secrets.token_hex(32)
        self._server, self._open, self._began = None, set(), 0
        self._making = asyncio.Lock()  # Two pages may ask at once, and both get the same door.

    async def address(self):
        async with self._making:
            if self._server is None:
                # Without it nobody could tell whose a program is: no door then.
                decky_streams.core_part("fy_backend_kin")
                self._began = time.monotonic()
                self._server = await asyncio.start_server(
                    self._serve, "127.0.0.1", 0, limit=HEAD_MAX
                )
        return "http://127.0.0.1:%d/%s" % (self._port(), self._secret)

    def close(self):
        server, self._server = self._server, None
        if server is not None:
            server.close()
        for task in self._open:
            task.cancel()

    def _port(self):
        return self._server.sockets[0].getsockname()[1]

    def _report(self):
        if self._busy is not None:
            self._busy(len(self._open))

    async def _serve(self, reader, writer):
        ends, task = [writer], asyncio.current_task()
        self._open.add(task)
        self._report()
        try:
            try:
                await self._pass_on(reader, writer, ends)
            except Refused as refused:
                writer.write(
                    b"HTTP/1.1 %d Refused\r\nFramey-Door: closed\r\n%sConnection: close\r\nContent-Length: 0\r\n\r\n"
                    % (refused.args[0], OPEN)
                )
                await writer.drain()
        except (
            OSError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
            asyncio.TimeoutError,
        ):
            pass  # One of the two has gone.
        except asyncio.CancelledError:
            pass  # The door closes. Nobody waits for this task.
        finally:
            for end in ends:
                end.close()
            self._open.discard(task)
            self._report()

    async def _pass_on(self, reader, writer, ends):
        method, target, headers = _question(await asyncio.wait_for(_head(reader), HEAD_WAIT))
        if len(self._open) > TOGETHER:
            raise Refused(503)
        found = dict(headers)
        if self._server is None or found.get("host") != "127.0.0.1:%d" % self._port():
            raise Refused(400)
        _, secret, port, rest = (target + "///").split("/", 3)
        if not hmac.compare_digest(secret.encode("latin-1"), self._secret.encode()):
            raise Refused(404)
        if not re.fullmatch(r"[1-9]\d{0,4}", port):
            raise Refused(400)
        if method == "OPTIONS" and "access-control-request-method" in found:
            asked = found.get("access-control-request-headers", "")
            writer.write(MAY_ASK % (asked if TOKENS.fullmatch(asked) else "").encode())
            await writer.drain()
            return
        rest = rest.removesuffix("///")
        their_reader, their_writer = await self._reach(int(port))
        ends.append(their_writer)
        line = found.get("upgrade", "").lower() == "websocket"
        said = ["%s /%s HTTP/1.1" % (method, rest), "Host: localhost:" + port]
        said += ["Connection: " + ("Upgrade" if line else "close")]
        if "origin" in found:
            said.append("Origin: " + PAGE)
        said += ["%s: %s" % pair for pair in headers if pair[0] not in KEPT_BACK]
        their_writer.write("\r\n".join([*said, "", ""]).encode("latin-1"))
        ways = [asyncio.ensure_future(_copy(reader, their_writer))]
        place = "/%s/%%s" % self._secret, port
        ways.append(asyncio.ensure_future(_answer(their_reader, writer, place)))
        try:  # When one side has ended there is nothing more to say.
            await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for way in ways:
                way.cancel()
            await asyncio.gather(*ways, return_exceptions=True)

    async def _reach(self, port):
        while (own := whose(port)) is None and time.monotonic() - self._began < STARTING:
            await asyncio.sleep(AGAIN)
        if own is None:
            raise Refused(502)
        if not own or port == STEAM:
            raise Refused(403)
        for host in ("127.0.0.1", "::1"):
            try:
                found = await asyncio.open_connection(host, port, limit=HEAD_MAX)
            except OSError:
                continue
            if whose(port) is not False:
                return found
            # The program has ended since, and somebody else has its port. Nothing was said yet.
            found[1].close()
            raise Refused(403)
        raise Refused(502)


async def _head(reader):
    return (await reader.readuntil(b"\r\n\r\n")).decode("latin-1").split("\r\n")[:-2]


def _question(lines):
    words = lines[0].split(" ")
    if len(words) != 3 or not words[1].startswith("/"):
        raise Refused(400)
    pairs = (line.partition(":") for line in lines[1:])
    return words[0], words[1], [(name.strip().lower(), value.strip()) for name, _, value in pairs]


async def _copy(reader, writer):
    while piece := await reader.read(PIECE):
        writer.write(piece)
        await writer.drain()


def _through(line, place):
    """A line of the answer. Where it sends the page on to a program on this headset, that goes through the door too."""
    name, _, there = line.partition(":")
    found = MOVED.match(there.strip()) if name.lower() == "location" else None
    if not found:
        return line
    door, port = place
    port = found[1] or ("80" if found[0] else port)
    return "Location: " + door % port + there.strip()[found.end() :]


async def _answer(reader, writer, place):
    first, *lines = await _head(reader)
    if " 101" not in first[:13]:  # An ordinary answer, no open line.
        dropped = ("access-control-", "connection:", "content-security-policy")
        lines = [_through(line, place) for line in lines if not line.lower().startswith(dropped)]
        lines.append("Connection: close\r\n" + OPEN.decode()[:-2])
    writer.write("\r\n".join([first, *lines, "", ""]).encode("latin-1"))
    await writer.drain()
    await _copy(reader, writer)
