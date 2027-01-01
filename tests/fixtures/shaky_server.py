"""A made-up server on this computer for large downloads: slow, broken in the middle, lying, endless, or honest."""

import gzip
import hashlib
import http.server
import socket
import sys
import threading
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import fy_net

PUBLIC = "93.184.216.34"
KB, MB = 1 << 10, 1 << 20
BLOCK = bytes(range(256)) * 256
NAMES = {"good.test": PUBLIC, "other.test": "93.184.216.35", "home.test": "192.168.1.20"}


def content(size):
    return (BLOCK * (size // len(BLOCK) + 1))[:size]


def fingerprint(size):
    return hashlib.sha256(content(size)).hexdigest()


class Handler(http.server.BaseHTTPRequestHandler):
    """/file/SIZE, and more words after a question mark: break=N ends after N bytes, once; tag=no and range=no leave that
    away; new=yes gives another tag each time; slow=N waits so many ms after each 64 KB; held=yes
    keeps all but the first 64 KB back until the test sets let_go; beside=N
    keeps the last 64 KB back until so many were on their way at once."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def answer(self):
        server = self.server
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size)
        path, _, query = self.path.partition("?")
        says = dict(pair.split("=") for pair in query.split("&") if pair)
        seen = {k.lower(): v for k, v in self.headers.items()}
        with server.guard:
            server.asked.append((self.command, self.path, seen, body))
            self.counts = True
            server.now += 1
            server.most = max(server.most, server.now)
            server.guard.notify_all()
        try:
            getattr(self, "do_" + path.split("/")[1])(path, says, seen, body)
        except OSError:
            pass
        finally:
            self.close_connection = True
            self.leave()

    def leave(self):
        """It counts no more. Before the last bytes go: whoever has them may ask for the next file at once."""
        with self.server.guard:
            self.server.now -= self.counts
            self.counts = False

    def beside(self, many):
        with (
            self.server.guard
        ):  # Counted in steps: a clock also runs while a hot computer lets this program rest.
            for _ in range(1200):
                if self.server.guard.wait_for(lambda: self.server.most >= many, 0.05):
                    break

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = answer

    def head(self, status, *headers):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, str(value))
        self.send_header("Connection", "close")
        self.end_headers()

    def do_file(self, path, says, seen, _):
        size, first = int(path.split("/")[2]), 0
        tag = '"one"' if says.get("new") != "yes" else '"%d"' % len(self.server.asked)
        wanted = seen.get("range")
        if wanted and says.get("range") != "no" and seen.get("if-range") in (None, tag):
            first = int(wanted[6:-1])
        if first >= size > 0:
            return self.head(416, ("Content-Range", "bytes */%d" % size), ("Content-Length", 0))
        headers = [
            ("Content-Length", int(says.get("says", size)) - first),
            ("Content-Type", "video/webm"),
        ]
        if says.get("tag") != "no":
            headers.append(("ETag", tag))
        if first:
            headers.append(("Content-Range", "bytes %d-%d/%d" % (first, size - 1, size)))
        self.head(206 if first else 200, *headers)
        if self.command == "HEAD":
            return
        end = size
        if "break" in says and (says.get("always") or self.path not in self.server.broken):
            self.server.broken.add(self.path)
            end = min(size, first + int(says["break"]))
        for at in range(first, end, 65536):
            begin = at % len(BLOCK)
            if at + 65536 >= end:
                self.beside(int(says.get("beside", 0)))
                self.leave()
            self.wfile.write((BLOCK[begin:] + BLOCK[:begin])[: min(65536, end - at)])
            if (
                "slow" in says and at + 65536 < end
            ):  # With everything there, the next request may come.
                time.sleep(int(says["slow"]) / 1000)
            if "held" in says:
                self.server.let_go.wait(60)

    def do_versions(self, path, says, seen, _):
        """/versions/SIZE: a file that changes while the line breaks after half. ifrange=no ignores If-Range, tag=no names
        no version with the rest, by=date tells versions apart by their date."""
        server, size, first = self.server, int(path.split("/")[2]), 0
        version, name = server.version, "Last-Modified" if says.get("by") == "date" else "ETag"
        size = server.sizes.get(version, size)
        tag = ("Mon, 0%d Dec 2026 10:00:00 GMT" if name != "ETag" else '"v%d"') % version
        wanted = seen.get("range")
        if wanted and (says.get("ifrange") == "no" or seen.get("if-range") in (None, tag)):
            first = int(wanted[6:-1])
        if first >= size:
            return self.head(416, ("Content-Range", "bytes */%d" % size), ("Content-Length", 0))
        headers = [("Content-Length", size - first)]
        if first:
            headers.append(("Content-Range", "bytes %d-%d/%d" % (first, size - 1, size)))
        if not (first and says.get("tag") == "no"):
            headers.append((name, tag))
        self.head(206 if first else 200, *headers)
        breaks = version == 1
        if breaks:  # Before the writing, which fails when the other side has left.
            server.version = 2
        self.wfile.write(
            b"%d" % version * ((size // 2 if breaks else size) - (0 if breaks else first))
        )

    def do_packed(self, path, *_):
        """/packed/KIND: compressed, although nobody asked for that."""
        data = gzip.compress(b'{"games": []}', mtime=0)
        kind = ("Content-Type", "application/json")
        self.head(200, ("Content-Encoding", path[8:]), ("Content-Length", len(data)), kind)
        self.wfile.write(data)

    def do_form(self, *_):
        self.head(303, ("Location", "/echo"), ("Content-Length", 0))

    def do_drip(self, *_):
        """A little now and then, for ever."""
        self.head(200, ("Content-Type", "text/event-stream"))
        while not self.server.over.wait(0.02):
            self.wfile.write(b".")

    def do_late(self, *_):
        self.server.over.wait(0.5)
        self.head(200, ("Content-Length", 0))

    def do_tail(self, *_):
        """Everything is there, but it never said how much, and the end comes when the test sets let_go."""
        self.head(200, ("Content-Type", "text/plain"))
        self.wfile.write(b"all of it")
        self.server.let_go.wait(60)

    def do_endless(self, *_):
        self.head(200, ("Content-Type", "application/octet-stream"))
        while True:
            self.wfile.write(BLOCK)

    def do_silent(self, *_):
        self.head(200, ("Content-Length", 1000))
        self.wfile.write(b"x" * 100)
        self.wfile.flush()
        self.server.over.wait(20)

    def do_to(self, path, *_):
        status, target = path[4:].split("/", 1)
        self.head(int(status), ("Location", target.replace("~", "/")), ("Content-Length", 0))

    def do_status(self, path, *_):
        self.head(int(path.split("/")[2]), ("Content-Length", 0))

    def do_echo(self, _path, _says, seen, body):
        data = (
            "%s %d %s %s"
            % (self.command, len(body), hashlib.sha256(body).hexdigest(), seen.get("content-type"))
        ).encode()
        self.head(
            200,
            ("Content-Length", len(data)),
            ("Content-Type", "text/plain"),
            ("Set-Cookie", "a=b"),
            ("X-Own", "yes"),
        )
        if self.command != "HEAD":
            self.wfile.write(data)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def handle_error(self, *_):
        pass


class Peer(socket.socket):
    pass


def start(case):
    """The server, and fy_net leading every made-up name to it. Both end with the test."""
    server = Server(("127.0.0.1", 0), Handler)
    server.asked, server.broken, server.guard = [], set(), threading.Condition()
    server.now = server.most = 0
    server.version, server.sizes = 1, {}
    server.over, server.let_go = threading.Event(), threading.Event()
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()

    def dial(_scheme, _host, ip, port, timeout, track=None):
        plain = socket.create_connection(server.server_address, timeout)
        sock = Peer(plain.family, plain.type, plain.proto, fileno=plain.detach())
        sock.settimeout(timeout)
        sock.getpeername = lambda: (ip, port)
        if track:
            track(sock)
        return sock

    for name, stand_in in (("_open", dial), ("_gai", lambda host, _: [NAMES[host]])):
        change = mock.patch.object(fy_net, name, stand_in)
        change.start()
        case.addCleanup(change.stop)
    case.addCleanup(thread.join, 5)
    case.addCleanup(server.server_close)
    case.addCleanup(server.shutdown)
    case.addCleanup(server.over.set)
    return server
