"""One download with a deadline: every byte, header and redirect counts against it."""

import asyncio
import functools
import socket
import threading
import time
from contextvars import ContextVar

_WAITED_FOR = ContextVar("framey_download", default=None)
# Seconds for a download that may be large. Without it, what Framey gives a small one.
PATIENCE = ContextVar("framey_patience", default=0)


class Stop:
    """Ends a download from outside: at its deadline, or when nobody waits for it any more."""

    def __init__(self):
        self.asked, self._ends = threading.Event(), []

    def add(self, end):
        self._ends.append(end)
        if self.asked.is_set():
            end()

    def append(self, sock):
        """fy_net hands over each connection it opens this way."""
        self.add(functools.partial(hang_up, sock))

    def cut(self):
        self.asked.set()
        for end in list(self._ends):
            end()


def hang_up(sock):
    try:
        socket.socket.shutdown(sock, socket.SHUT_RDWR)
    except OSError:
        pass


async def download(fn, *a):
    """Run FN on another thread. Cancelling this closes the connections of every fetch it makes."""
    stop = Stop()
    before = _WAITED_FOR.set(stop)
    try:
        return await asyncio.to_thread(fn, *a)
    except asyncio.CancelledError:
        stop.cut()
        raise
    finally:
        _WAITED_FOR.reset(before)


def tracked(host, end, opened):
    """Connections that a deadline can cut at any point, headers included."""
    import http.client

    class Plain(http.client.HTTPConnection):
        def connect(self):
            super().connect()
            opened.append(self.sock)

    class Pinned(http.client.HTTPSConnection):
        def connect(self):
            n = host.use("fy_net")
            if n:
                ips = host.PINS.pop((self.host, self.port), None) or n._resolve(
                    self.host, self.port, None, end
                )
                self.sock = n._connect("https", self.host, self.port, ips, end, None, opened)
            elif self.host in host.GITHUB:
                super().connect()
                opened.append(self.sock)
            else:
                raise OSError("fy_net unavailable")

    return Plain, Pinned


def fetch(host, url, headers=None, hosts=None, limit=5_000_000, progress=None, to=None):
    """The body as bytes. With an open file as TO it is written there instead, and TO comes back."""
    import urllib.request

    seconds = PATIENCE.get() or host.FETCH_S
    end, stop = time.monotonic() + seconds, Stop()
    if _WAITED_FOR.get():
        _WAITED_FOR.get().add(stop.cut)
    plain, pinned = tracked(host, end, stop)

    class Https(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not newurl.lower().startswith("https://"):
                raise ValueError("redirected away from https")
            if hosts and urllib.parse.urlsplit(newurl).hostname not in hosts:
                raise ValueError("redirected to a host that is not allowed")
            if stop.asked.is_set():
                raise TimeoutError("download too slow")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    class Open(urllib.request.HTTPSHandler, urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(plain, req)

        def https_open(self, req):
            return self.do_open(pinned, req)

    timer = threading.Timer(seconds, stop.cut)
    timer.daemon = True
    timer.start()
    try:
        request = urllib.request.Request(url, headers=headers or {})
        with urllib.request.build_opener(Https, Open).open(request, timeout=host.FETCH_S) as r:
            body = read_body(r, end, limit, progress, to, host.FETCH_S)
        if stop.asked.is_set():  # Without a length, the cut looks like the end of the file.
            raise TimeoutError("download too slow")
        return body
    except Exception:
        if stop.asked.is_set():
            raise TimeoutError("download too slow") from None
        raise
    finally:
        timer.cancel()


def read_body(r, end, limit, progress, to=None, silence=float("inf")):
    """silence: after so many seconds without a byte it is given up, also when there is time left."""
    parts, n = [], 0
    keep = parts.append if to is None else to.write
    total = r.headers.get("Content-Length")
    total = int(total) if total and total.isdigit() else None
    sock = getattr(getattr(r.fp, "raw", None), "_sock", None)
    while (left := end - time.monotonic()) > 0:
        if r.isclosed():
            break
        if sock:
            sock.settimeout(min(left, silence))
        try:
            chunk = r.read1(65536)
        except (TimeoutError, socket.timeout):
            raise TimeoutError("download too slow") from None
        if not chunk:
            break
        n += len(chunk)
        if n > limit:
            raise ValueError("download too large")
        keep(chunk)
        if progress:
            progress(n, total)
    else:
        raise TimeoutError("download too slow")
    if r.length:
        raise ValueError("download incomplete: the connection closed early")
    return b"".join(parts) if to is None else to
