"""Gives a Decky plugin's page its own large files, and files from the internet, piece by piece.

Framey's service runs one for each plugin that needs it (own_files.py). Where that part is missing, it runs
inside the plugin's own helper, and is gone when the helper ends. Only this computer can reach it, and only
with the secret in its address.
Addresses on the internet follow the rules of Framey's own downloads (fy_net.stream).
"""

import asyncio
import ctypes
import hmac
import importlib.util
import os
import re
import secrets
import socket
import stat
import struct
import sys
import threading
from pathlib import Path
from urllib.parse import unquote

HEAD_MAX = 8192
HEAD_WAIT = 3  # Seconds for a browser to say what it wants.
SILENT = 60  # Seconds a paused film keeps its connection. The browser then asks for the rest.
TOGETHER = 8  # Answers at the same time. More wait for their turn.
AGAIN = 0.2  # Seconds until the next try when no connection could be taken.
STACK = 512 << 10  # Bytes for the calls of one answer. Usual are 1 MB, which count as memory.
M_ARENA_MAX = -8  # From malloc.h.
RANGE = re.compile(r"bytes=(\d{0,15})-(\d{0,15})")
REASONS = {
    200: "OK",
    206: "Partial Content",
    400: "Bad Request",
    404: "Not Found",
    405: "Method Not Allowed",
    416: "Range Not Satisfiable",
    502: "Bad Gateway",
}
TYPES = {
    "png": "image/png",
    "apng": "image/apng",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "avif": "image/avif",
    "gif": "image/gif",
    "svg": "image/svg+xml",
    "bmp": "image/bmp",
    "ico": "image/x-icon",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "m4a": "audio/mp4",
    "mp4": "video/mp4",
    "webm": "video/webm",
    "ttf": "font/ttf",
    "otf": "font/otf",
    "woff": "font/woff",
    "woff2": "font/woff2",
    "css": "text/css; charset=utf-8",
    "json": "application/json",
    "txt": "text/plain; charset=utf-8",
}
ALWAYS = (
    "X-Content-Type-Options: nosniff\r\nCache-Control: no-cache\r\n"
    "Access-Control-Allow-Origin: *\r\nContent-Security-Policy: sandbox\r\nConnection: close\r\n"
)


class Refused(Exception):
    """The number of the answer."""


def _open(folder, parts):
    """A file below `folder`. No link is followed, so nothing outside the folder can be reached."""
    here = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in parts:
            if part in ("", ".", "..") or "/" in part or "\0" in part:
                raise FileNotFoundError(part)
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
            below = os.open(part, flags, dir_fd=here)
            os.close(here)
            here = below
        if not stat.S_ISREG(os.fstat(here).st_mode):
            raise FileNotFoundError(parts)
        return os.fdopen(here, "rb")
    except BaseException:
        os.close(here)
        raise


def _part(wanted, size):
    """What a Range header asks for: (number of the answer, first byte, how many)."""
    match = RANGE.fullmatch(wanted or "")
    if not match or match[1] == match[2] == "":
        return 200, 0, size
    if match[1]:
        first, last = int(match[1]), min(int(match[2] or size), size - 1)
    else:
        first, last = max(0, size - int(match[2])), size - 1
    if first > last:
        raise Refused(416)
    return 206, first, last - first + 1


def _say(connection, number, headers=()):
    lines = "".join("%s: %s\r\n" % pair for pair in headers)
    head = "HTTP/1.1 %d %s\r\n%s%s\r\n" % (number, REASONS.get(number, "Answer"), lines, ALWAYS)
    connection.sendall(head.encode("latin-1", "replace"))


def core_part(name):
    """A file of Framey's own, such as fy_net. In a helper it has no name to import it by, only its place."""
    known = "_framey_core_" + name.removeprefix("fy_")
    if known not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            known, Path(sys.modules["fy_proto"].__file__).with_name(name + ".py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[known] = module
    return sys.modules[known]


class _Internet:
    """Framey's own downloads, loaded with the first address."""

    def __init__(self):
        self._lock, self._running = threading.Lock(), 0

    def __call__(self, url, take, headers):
        with self._lock:
            net = core_part("fy_net")
            self._running += 1
        try:
            net.stream(url, take, headers=headers)
        finally:
            with self._lock:
                self._running -= 1
                if not self._running:
                    net.rest()  # A waiting thread would look like a job of the plugin's.


def _share_free_memory():
    """One store of free memory for all threads. Otherwise each reader takes 2 MB more, and keeps it."""
    try:
        ctypes.CDLL(None).mallopt(M_ARENA_MAX, 1)
    except (AttributeError, OSError):
        pass  # Not every C library has it; everything works the same without.


class Streams:
    """`package` and `data` are the plugin's two folders, `fetch` is as fy_net.stream.

    The loop of the service or the helper takes the connections, so nothing waits in a thread while nobody reads.
    `busy(count)` hears how many answers are running. `allowed()` is asked before each answer: once it says
    no, the address is gone until somebody asks for it again. All but `_serve` and below runs in the loop.
    """

    def __init__(self, name, package, data, busy=None, fetch=None, allowed=None):
        self.name, self._busy, self._fetch = name, busy, fetch or _Internet()
        self._allowed = allowed or (lambda: True)
        # The same places as in Decky. A picture may also lie beside `dist`, as in some packages.
        self._places = {
            "assets": ((package, ("dist", "assets")), (package, ("assets",))),
            "dist": ((package, ("dist",)),),
            "data": ((data, ()),),
        }
        self._secret = secrets.token_hex(32)
        self._loop = self._listener = None
        self._live, self._answering = set(), set()

    def address(self):
        """Where the page finds it. It begins to listen when it is asked for the first time."""
        if self._listener is None:
            _share_free_memory()
            self._loop = asyncio.get_running_loop()
            self._listener = socket.create_server(("127.0.0.1", 0))
            self._listener.setblocking(False)
            self._listen()
        return "http://127.0.0.1:%d/%s" % (self._listener.getsockname()[1], self._secret)

    def close(self):
        listener, self._listener = self._listener, None
        if listener is not None:
            self._loop.remove_reader(listener)
            listener.close()
        for connection in self._live:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _accept(self):
        if not self._allowed():
            self.close()
            return
        if len(self._live) >= TOGETHER:
            self._loop.remove_reader(self._listener)  # The others wait until one has ended.
            return
        try:
            connection, _ = self._listener.accept()
        except (BlockingIOError, ConnectionError):
            return  # It has gone again.
        except OSError:  # Mostly no file handle left. Asking again at once would only use the chip.
            self._loop.remove_reader(self._listener)
            self._loop.call_later(AGAIN, self._listen)
            return
        connection.setblocking(True)
        self._live.add(connection)
        usual = threading.stack_size(STACK)
        try:
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()
        except RuntimeError:  # No memory for a thread just now. The browser asks again.
            self._ended(connection)
        finally:
            threading.stack_size(usual)

    def _began(self, connection):
        if connection in self._live:
            self._answering.add(connection)
            self._report()

    def _ended(self, connection):
        connection.close()
        self._live.discard(connection)
        if connection in self._answering:
            self._answering.discard(connection)
            self._report()
        self._listen()

    def _listen(self):
        if self._listener is not None:
            self._loop.add_reader(self._listener, self._accept)

    def _report(self):
        if self._busy is not None:
            self._busy(len(self._answering))

    def _tell_loop(self, what, connection):
        try:
            self._loop.call_soon_threadsafe(what, connection)
        except RuntimeError:
            pass  # The helper is ending.

    def _serve(self, connection):
        try:
            connection.settimeout(HEAD_WAIT)
            try:
                method, target, headers = self._question(connection)
                connection.settimeout(SILENT)
                self._answer(connection, method, target, headers)
            except Refused as refused:
                _say(connection, refused.args[0], [("Content-Length", "0")])
        except OSError:
            pass  # The page has gone, or wants no more of it.
        finally:
            connection.close()  # Here, so the page sees the end even while the plugin's loop is at work.
            self._tell_loop(self._ended, connection)

    def _question(self, connection):
        head = b""
        while b"\r\n\r\n" not in head:
            piece = connection.recv(HEAD_MAX)
            head += piece
            if not piece or len(head) > HEAD_MAX:
                raise Refused(400)
        first, *lines = head.partition(b"\r\n\r\n")[0].decode("latin-1").split("\r\n")
        words = first.split(" ")
        if len(words) != 3 or not words[1].startswith("/"):
            raise Refused(400)
        pairs = (line.partition(":") for line in lines)
        headers = {name.strip().lower(): value.strip() for name, _, value in pairs}
        if headers.get("host") != "127.0.0.1:%d" % connection.getsockname()[1]:
            raise Refused(400)
        if words[0] not in ("GET", "HEAD"):
            raise Refused(405)
        return words[0], words[1], headers

    def _answer(self, connection, method, target, headers):
        path, _, query = target.partition("?")
        _, secret, kind, *rest = (path + "//").split("/")
        if not hmac.compare_digest(secret.encode("latin-1"), self._secret.encode()):
            raise Refused(404)
        self._tell_loop(self._began, connection)
        if kind == "web" and query.startswith("url="):
            self._from_web(connection, method, unquote(query[4:]), headers)
        elif kind == "plugins":
            self._from_folder(connection, method, [unquote(part) for part in rest[:-2]], headers)
        else:
            raise Refused(404)

    def _from_folder(self, connection, method, path, headers):
        name, place, *parts = path if len(path) > 2 else ("", "")
        if name != self.name or place not in self._places:
            raise Refused(404)
        for folder, above in self._places[place]:
            try:
                file = _open(folder, (*above, *parts))
                break
            except OSError:
                continue
        else:
            raise Refused(404)
        with file:
            size = os.fstat(file.fileno()).st_size
            number, first, length = _part(headers.get("range"), size)
            kind = TYPES.get(parts[-1].rpartition(".")[2].lower(), "application/octet-stream")
            said = [("Content-Type", kind), ("Content-Length", length), ("Accept-Ranges", "bytes")]
            if number == 206:
                said.append(("Content-Range", "bytes %d-%d/%d" % (first, first + length - 1, size)))
            _say(connection, number, said)
            if method == "GET" and length:
                connection.sendfile(file, first, length)  # The system copies it, not this program.

    def _from_web(self, connection, method, url, headers):
        begun = []

        def take(number, found, pieces):
            begun.append(True)
            _say(connection, number, found.items())
            for piece in pieces if method == "GET" else ():
                connection.sendall(piece)

        wanted = {name: headers[name] for name in ("accept", "range") if name in headers}
        try:
            self._fetch(url, take, headers=wanted)
        except Exception:  # fy_net's own errors, which this file does not know by name.
            if not begun:
                raise Refused(502) from None
            # Broken off in the middle: an ordinary end would pass for a whole file.
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
