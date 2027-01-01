"""An answer from the internet for a plugin's page, of any size, in pieces that the page asks for.

A page answer in one message costs the service eight times its size in memory (assessment/design/larger-downloads.md),
so nothing larger than PIECE is ever held here: the server waits while the page does not ask. The page's side is
inside_steam/pieces.js. What it says arrives through fy_net.hostcall, with `do`:

    open     the request. Gives the status, the headers and the first piece. With `length`, a body of that size follows
    give     the next piece of that body; head: the answer to it, as from open
    next     the next piece of the answer
    stop     the page wants no more

Every rule about addresses, redirects and headers is fy_net's own.
"""

import asyncio
import base64
import os
import re
import threading
import time

import fy_large
import fy_net
from fy_turns import Turns

PIECE = 128 << 10
SILENT = 30.0  # Seconds without a byte from the server, or without a question from the page.
LOOK = 2.0  # Seconds until an open answer notices that its page or its plugin is gone.
PLACES, EACH = 8, 4  # At the same time, together and for one plugin.
# A page may name its request, to end it before the server answers.
JOB = re.compile(r"[0-9a-f]{16}")
OPEN = 32  # For one plugin, with those whose last piece nobody has taken.
# Seconds that the first answer waits for its first piece. Most answers are whole by then.
FIRST = 0.2
HEADERS, HEADER = 100, 8192
FORGOTTEN = "gone", "The page asked for nothing more, so the download ended"
KEPT_BACK = frozenset(("set-cookie", "set-cookie2"))  # The person's sign-ins are nobody's business.


class Answer:
    """One request. A thread of its own does the network's part and stops while its piece is not taken."""

    def __init__(self, pid, length):
        self.pid, self.length = pid, length
        self.loop, self.news = asyncio.get_running_loop(), asyncio.Event()
        self.transfer = fy_net._Transfer()
        self._door = threading.Condition()
        self._has, self._sent = bytearray(), bytearray()
        self._given, self._begun = 0, False
        self.head = self.error = None
        self.ended, self.stopped = False, None  # Or why it was stopped: a code and words.
        self._asking, self._asked = 0, time.monotonic()

    def forgotten(self):
        """Nobody has asked for anything for SILENT seconds, and nobody waits for an answer."""
        return not self._asking and time.monotonic() - self._asked > SILENT

    async def asked(self, question):
        """One question of the page. As long as it waits, the page is there."""
        self._asking += 1
        try:
            return await question
        finally:
            self._asking, self._asked = self._asking - 1, time.monotonic()

    # ---------- the thread ----------

    def run(self, request):
        error = None
        try:
            request(self)
        except fy_net.NetError as e:
            error = e
        except Exception:
            error = fy_net.NetError("network", "The connection failed")
        with self._door:
            if self.stopped:  # A connection that was cut from here only looks like a broken one.
                error = fy_net.NetError(*self.stopped)
            self.error, self.ended = error, True
            self._sent.clear()
            self._door.notify_all()
        self._tell()

    def _tell(self):
        try:
            self.loop.call_soon_threadsafe(self.news.set)
        except RuntimeError:
            pass  # Framey is ending.

    def _until(self, ready):
        """Holding the door: wait for the page."""
        if not self._door.wait_for(lambda: self.stopped or ready(), SILENT):
            raise fy_net.NetError(*FORGOTTEN)
        self.transfer.check()

    def __iter__(self):
        """The body that the page sends, for http.client. Nobody has a second copy for another address."""
        if self._begun:
            raise fy_net.NetError("redirect_blocked", "The redirect was not allowed")
        self._begun, left = True, self.length
        while left:
            with self._door:
                self._until(lambda: self._sent)
                piece = bytes(self._sent)
                self._sent.clear()
            self._tell()
            left -= len(piece)
            yield piece

    def pour(self, r, sock):
        """What fy_net does with the answer, once the last redirect is followed."""
        sock.settimeout(SILENT)
        headers = {}
        for name, value in r.getheaders()[:HEADERS]:
            name = name.lower()
            if name not in KEPT_BACK and len(value) <= HEADER:
                headers[name] = headers[name] + ", " + value if name in headers else value
        words = "".join(c for c in r.reason or "" if " " <= c <= "~")[:100]
        self.head = {"status": r.status, "reason": words, "headers": headers}
        self._tell()
        while chunk := r.read1(65536):
            with self._door:
                self._until(lambda: len(self._has) < PIECE)
                self._has += chunk
            self._tell()
        if r.length:
            raise fy_net.NetError("network", "The connection closed early")

    # ---------- Framey's loop ----------

    async def over_now(self):
        await self._wait(lambda: False)

    async def _wait(self, ready):
        while not ready() and not self.ended:
            self.news.clear()
            if not ready() and not self.ended:
                await self.news.wait()

    async def give(self, piece):
        """Taken once the piece before it is on its way, so that a slow server does not fill the memory."""
        if self._given + len(piece) > self.length:
            raise fy_net.NetError("bad_request", "The request body is not valid")
        await self._wait(lambda: not self._sent)
        with self._door:
            if not self.ended:
                self._given += len(piece)
                self._sent += piece
                self._door.notify_all()
        return {"done": self.ended}

    async def answered(self):
        await self._wait(lambda: self.head)
        if self.head is None:
            raise self.error
        try:
            first = await asyncio.wait_for(self.next(), FIRST)
        except asyncio.TimeoutError:
            first = {"b64": "", "done": False}
        except fy_net.NetError:
            # What went wrong is said when the page asks for more.
            first = {"b64": "", "done": False}
        return {**self.head, **first}

    async def next(self):
        await self._wait(lambda: self._has)
        with self._door:
            piece = bytes(self._has[:PIECE])
            del self._has[:PIECE]
            done = self.ended and not self._has and not self.error
            self._door.notify_all()
        if not piece and self.error:
            raise self.error
        return {"b64": base64.b64encode(piece).decode("ascii"), "done": done}

    def stop(self, why=("cancelled", "The download was stopped")):
        with self._door:
            self.stopped = self.stopped or why
            self._door.notify_all()
        self.transfer.abort()


class Pieces:
    """The front door: `asked` answers one message of a plugin's page."""

    def __init__(self, host):
        self.host, self.turns, self.open = host, Turns(PLACES, EACH), {}

    async def asked(self, pid, a):
        if a["do"] == "open":
            return await self._begin(pid, a)
        job = a.get("job")
        answer = self.open.get(job) if isinstance(job, str) else None
        if answer is None or answer.pid != pid:
            raise fy_net.NetError("gone", "This download has ended already")
        if a["do"] == "stop":
            self._forget(job)
            return {"ok": True}
        try:
            if a["do"] == "give":
                piece = fy_net._body(fy_net._sent({"body_b64": a.get("b64")}))
                return await answer.asked(answer.give(piece or b""))
            said = await answer.asked(answer.answered() if a["do"] == "head" else answer.next())
        except BaseException:  # Also when nobody waits for it any more.
            self._forget(job)
            raise
        if said["done"]:
            self._forget(job)
        return {**said, "job": job}

    async def _begin(self, pid, a):
        length = a.get("length")
        if length is not None and (type(length) is not int or length < 0):
            raise fy_net.NetError("bad_request", "The request body is not valid")
        if sum(it.pid == pid for it in self.open.values()) >= OPEN:
            raise fy_net.NetError("busy", "Too many downloads are running")
        method, headers, body = fy_large.request(self.host, a)
        url, timeout = a.get("url"), fy_net.seconds(a.get("timeout"))
        way = fy_large.way(self.host, pid, url)
        answer, job = Answer(pid, length), a.get("job")
        if not (isinstance(job, str) and JOB.fullmatch(job)) or job in self.open:
            job = os.urandom(8).hex()
        if length is not None:
            headers, body = {**headers, "Content-Length": str(length)}, answer

        def request(it):
            until = time.monotonic() + timeout
            rest = (until, 0, None, False, None, None, it.transfer)
            fy_net._run(url, method, headers, body, *rest, way=way, pour=it.pour)

        await self.turns.take(pid)
        self.open[job] = answer
        try:
            threading.Thread(target=answer.run, args=(request,), daemon=True).start()
        except BaseException:
            del self.open[job]
            self.turns.give_back(pid)
            raise
        answer.over = asyncio.ensure_future(self._until_over(job, answer))
        return (
            {"job": job}
            if length is not None
            else await self.asked(pid, {"do": "head", "job": job})
        )

    async def _until_over(self, job, answer):
        """The next one may begin with the last byte from the server. The last piece waits a while for the page."""
        over = asyncio.ensure_future(answer.over_now())
        try:
            while not (await asyncio.wait({over}, timeout=LOOK))[0]:
                if not self.host.enabled(answer.pid):
                    self._forget(job)
                elif answer.forgotten():
                    answer.stop(FORGOTTEN)
        finally:
            over.cancel()
            self.turns.give_back(answer.pid)
        answer.loop.call_later(SILENT, self.open.pop, job, None)

    def _forget(self, job):
        answer = self.open.pop(job, None)
        if answer:
            answer.stop()


def of(host):
    if getattr(host, "pieces", None) is None:
        host.pieces = Pieces(host)
    return host.pieces
