"""A download of any size straight to the disk, for a plugin.

The front door is `asked`, which answers one message from the plugin's page or its Python (through fy_net.hostcall):

    download   begin, or join the same download that is running already. Gives its number and state
    watch      answers as soon as there is news, at most four times a second. So nobody asks again and again
    end        stop it. With `keep`, what has arrived stays and the same download goes on there later

A download goes on while Framey's window is closed, until its plugin is turned off. What has arrived lies hidden beside
the file, as .fy-part-..., and gets the real name only when it is whole. After a break, also of Framey itself, it goes on
where it stopped, if the server says that the file is still the same one. The person sees what loads on the plugin's page
in Framey, by fy-work.js, and can stop it there. The numbers: assessment/design/larger-downloads.md.
"""

import asyncio
import contextlib
import hashlib
import json
import math
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import fy_large
import fy_net
import fy_progress
from fy_turns import Turns

GB = 1_000_000_000
ASK = 2 * GB  # A single file larger than this needs a yes from the person.
RESERVE = GB  # What a download always leaves free on the headset.
# So often what has arrived goes from memory to the disk, and the free space is looked at.
FLUSH = 8 << 20
PLACES, EACH = 4, 2  # At the same time, together and for one plugin.
MOST, MOST_EACH = 12, 6  # With those that wait.
SILENT = 30.0  # Seconds without a byte.
# Seconds before each new try after a break. They begin anew once a try has brought FEW bytes.
WAITS = (1, 2, 4, 8, 16, 30)
PATIENCE = 600.0  # So long it goes on trying since the last FEW bytes. A router that starts again takes minutes.
FEW = 1 << 20
TELL = 0.25  # Seconds between two pieces of news.
# Seconds that a question for news stays open. The way from a plugin's Python ends at 65.
WATCH = 50.0
LOOK = 2.0  # Seconds until a running download notices that its plugin was turned off.
ANSWER = 600.0  # Seconds for the person's answer.
OLD = 7 * 86400  # Seconds after which a part that nobody went on with is removed.
ENDED = 24  # Downloads that are over and still remembered.
NAME = re.compile(r"[^./\\\x00-\x1f\x7f][^/\\\x00-\x1f\x7f]{0,119}")
SHA256 = re.compile(r"[0-9a-fA-F]{64}")
PACKED = {
    "gzip",
    "x-gzip",
    "deflate",
    "br",
    "zstd",
    "compress",
}  # Other words there mean nothing, as in browsers.
SPAN = re.compile(r"bytes (?:(\d{1,18})-\d{1,18}|\*)/(\d{1,18}|\*)")
PART = ".fy-part-"
ANY = 1 << 62  # A yes to a file whose size nobody knows.
# What Framey's window is told, in fy-download.js.
QUESTION = "function(q){this.downloads.question(q)}"
OVER = "function(ticket){this.downloads?.over(ticket)}"
NetError = fy_net.NetError


class TooLargeToGoOn(Exception):
    """The person has to say yes first."""


class Anew(Exception):
    """What has arrived does not belong to the file as it is now."""


@dataclass(frozen=True)
class Place:
    """Where a file goes. The only thing that knows folders: another kind of folder needs another `place` below."""

    root: str
    path: str
    file: Path

    @property
    def part(self):
        # Not its own name: that can be too long already, and nobody should take the part for the file.
        short = hashlib.sha256(self.file.name.encode("utf-8", "surrogatepass")).hexdigest()[:16]
        return self.file.with_name(PART + short)

    @property
    def note(self):
        return self.part.with_name(self.part.name + ".json")


def place(dirs, to):
    """`to` is a name in the plugin's own data folder. The runtime folder is memory, so nothing large goes there."""
    folder = getattr(dirs, "data", None)
    if not folder or not isinstance(to, str) or not NAME.fullmatch(to):
        raise NetError("bad_dest", "Give the file a plain name, without a folder")
    try:
        if (
            len(to.encode()) > 255
        ):  # Longer than a disk takes. Better now than when all of it is loaded.
            raise NetError("bad_dest", "That file name is too long")
        Path(folder).mkdir(parents=True, exist_ok=True, mode=0o700)
        file = Path(folder) / to
        if file.is_dir():
            raise NetError("bad_dest", "A folder has that name already")
    except (OSError, ValueError):
        raise NetError("bad_dest", "That download location is not allowed") from None
    return Place("data", to, file)


@contextlib.contextmanager
def disk():
    """Trouble with the disk is not trouble with the network, which is all that fy_net would see in it."""
    try:
        yield
    except OSError as e:
        full = e.errno in (28, 122)  # ENOSPC, EDQUOT
        code, words = ("no_space", FULL) if full else ("bad_dest", "Could not save the download")
        raise NetError(code, words) from None


FULL = "There is not enough free space on the headset for this download"


def free(folder):
    with disk():
        found = os.statvfs(folder)
        return found.f_bavail * found.f_frsize


@dataclass(eq=False)
class Job:
    number: str
    pid: str
    url: str
    request: tuple  # method, headers, body
    place: Place
    sha256: str
    state: str = "waiting"  # waiting, running, asking, done, failed, stopped
    bytes: int = 0
    total: Optional[int] = None
    error: Optional[NetError] = None
    allowed: float = 0  # Up to this size the person has said yes.
    keep: bool = True  # What has arrived, when it ends without being whole.
    transfer: object = None
    task: object = None
    news: fy_progress.News = field(default_factory=fy_progress.News)

    @property
    def over(self):
        return self.state in ("done", "failed", "stopped")

    @property
    def missing(self):
        return max(0, (self.total or 0) - self.bytes)

    def become(self, state):
        self.state = state
        self.news.tell()

    def line(self):
        """For Framey's own window."""
        about = {"job": self.number, "plugin": self.pid, "name": self.place.file.name}
        return {**about, "state": self.state, "bytes": self.bytes, "total": self.total}

    def says(self):
        out = {"job": self.number, "turn": self.news.turn, "state": self.state}
        out.update(bytes=self.bytes, total=self.total)
        if self.state == "done":
            out.update(root=self.place.root, path=self.place.path)
        return out


def tags(r):
    """What tells one version of the file from another, the exact one first. A tag with W/ is not exact."""
    found = r.getheader("etag") or "", r.getheader("last-modified") or ""
    return [it[:256] for it in found if it and not it.startswith("W/")]


class Saving:
    """One try to get the rest of a file. All of it runs in a thread of its own."""

    def __init__(self, job, free, promised, tell):
        self.job, self.free, self.promised, self.tell = job, free, promised, tell
        self.place, self.file, self.hash = job.place, None, None
        self.known = hashlib.sha256(job.url.encode()).hexdigest()  # Addresses may hold a key.

    def run(self, way):
        job, begins = self.job, 0
        with disk():
            note = self._note() or {}
            self.tag, self.size = note.get("tag"), note.get("total")
            job.allowed = max(job.allowed, note.get("allowed") or 0)
            if note and (self.tag or job.sha256):
                begins = self.place.part.stat().st_size
        method, headers, body = job.request
        if begins:
            headers = {
                **headers,
                "Range": "bytes=%d-" % begins,
                **({"If-Range": self.tag} if self.tag else {}),
            }
        self.begins, job.bytes = begins, begins
        until = time.monotonic() + SILENT
        rest = (until, 0, None, False, None, None, job.transfer)
        fy_net._run(job.url, method, headers, body, *rest, way=way, pour=self.pour)
        self._whole()

    def _note(self):
        try:
            note = json.loads(self.place.note.read_text())
            return note if note["url"] == self.known and self.place.part.is_file() else None
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def pour(self, r, sock):
        job = self.job
        sock.settimeout(SILENT)
        self._readable(r)
        begins, total = self._from(r)
        self.begins = begins
        if total is None and r.length is not None:
            total = begins + r.length
        job.bytes, job.total = begins, total
        self._room(total)
        if not begins:
            # Before the new note: Framey may end between the two, and old bytes must not count as the new version.
            forget_part(self.place)
        note = {"url": self.known, "tag": next(iter(tags(r)), self.tag), "total": total}
        note["allowed"] = job.allowed  # So that nobody is asked twice about one file.
        with disk():
            self.place.note.write_text(json.dumps(note))
            flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
            # Without a buffer: what the disk refused would be tried again at the end, as an error of its own.
            part = os.fdopen(os.open(self.place.part, flags, 0o600), "r+b", buffering=0)
        with part:
            with disk():
                self._go_on(part, begins)
            since, told = 0, time.monotonic()
            while chunk := r.read1(65536):
                job.transfer.check()
                with disk():
                    rest = memoryview(chunk)
                    while rest:
                        rest = rest[part.write(rest) :]
                if self.hash:
                    self.hash.update(chunk)
                job.bytes += len(chunk)
                since += len(chunk)
                if since >= FLUSH:
                    since = 0
                    self._to_disk(part)
                    self._room(job.total)
                if time.monotonic() - told >= TELL:
                    told = time.monotonic()
                    self.tell()
            self._to_disk(part)
        if job.total is not None and job.bytes != job.total:
            raise NetError("network", "The connection closed early")

    def _readable(self, r):
        """Framey asks for none, but some servers send a file compressed. It would not be what its name says."""
        kinds = (r.getheader("content-encoding") or "").lower().replace(" ", "").split(",")
        packed = self.place.file.suffix.lower() in (".gz", ".tgz")
        if (
            PACKED.intersection(kinds)
            and r.status in (200, 206)
            and not (self.job.sha256 or packed)
        ):
            words = (
                "The server only gives this file compressed, so it would not be what its name says"
            )
            raise NetError("compressed", words)

    def _from(self, r):
        """(first byte of this answer, size of the whole file if the server says it)."""
        span = SPAN.fullmatch(r.getheader("content-range") or "")
        size = int(span[2]) if span and span[2] != "*" else None
        if r.status == 200:
            return 0, None
        if r.status == 206 and self.begins and span and span[1]:
            if int(span[1]) != self.begins or not self._same(r, size):
                raise Anew
            return self.begins, size
        if r.status == 416 and self.begins:
            # Nothing is missing, if the file was as long as this from the beginning.
            if size != self.begins or not (self.size == size or self.job.sha256):
                raise Anew
            r.length = 0
            r.close()
            return self.begins, size
        words = "The server did not give the file (answer %d)" % r.status
        raise NetError("http", words, status=r.status)

    def _same(self, r, size):
        """Does this rest belong to the beginning that is here? If-Range asks for that, but some servers do not know it,
        and it does not go along to another host. Without a word about it only a fingerprint can tell later."""
        if None not in (size, self.size) and size != self.size:
            return False
        said = tags(r)
        return self.tag in said if said and self.tag else not self.tag or bool(self.job.sha256)

    def _go_on(self, part, begins):
        part.truncate(begins)
        if self.job.sha256:
            self.hash = hashlib.sha256()
            while piece := part.read(1 << 20):
                self.job.transfer.check()
                self.hash.update(piece)
        part.seek(begins)

    def _to_disk(self, part):
        """Otherwise Linux keeps the last part of the file in memory, and counts it as Framey's."""
        with disk():
            os.fdatasync(part.fileno())
            os.posix_fadvise(part.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)

    def _room(self, total):
        job = self.job
        if self.free(self.place.file.parent) - self.promised(job) - job.missing < RESERVE:
            raise NetError("no_space", FULL)
        # After the space: nobody is asked about a file that has no room.
        if max(total or 0, job.bytes, ASK) > max(job.allowed, ASK):
            raise TooLargeToGoOn

    def _whole(self):
        if self.hash and self.hash.hexdigest() != self.job.sha256:
            if self.begins:  # Perhaps only the join is wrong.
                raise Anew
            raise NetError("fingerprint", "This is not the expected file: its fingerprint differs")
        with contextlib.suppress(
            OSError
        ):  # Not every disk can keep such a mark. Then it only counts as before.
            os.setxattr(self.place.part, fy_net.OWN_ROOM, b"1")
        with disk():
            with self.job.transfer.lock:  # Whoever stops it now is either in time, or too late.
                self.job.transfer.check()
                os.replace(self.place.part, self.place.file)
            self.place.note.unlink(missing_ok=True)


def passes(e):
    """Is this a break after which the same request may well work?"""
    return e.code in ("network", "timeout") or e.status in (502, 503, 504)


def forget_part(where):
    for path in (where.part, where.note):
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


def clear_old(folder, busy):
    """Parts that nobody went on with for a week."""
    with contextlib.suppress(OSError), os.scandir(folder) as entries:
        for it in entries:
            if it.name.startswith(PART) and it.name.removesuffix(".json") not in busy:
                with contextlib.suppress(OSError):
                    if time.time() - it.stat(follow_symlinks=False).st_mtime > OLD:
                        os.unlink(it.path)


def clear_all(folder, busy=()):
    """The same for all plugins, once after Framey's start: the one that began a file may never load anything again."""
    with contextlib.suppress(OSError):
        for one in Path(folder).iterdir():
            clear_old(one, busy)


class Downloads:
    def __init__(self, host, free=free):
        self.host, self.free, self.turns = host, free, Turns(PLACES, EACH)
        self.jobs, self.questions = {}, {}
        self.shown = fy_progress.shown(host)
        self.shown.sources.append(self.lines)

    async def asked(self, pid, a):
        if a["do"] == "download":
            return await self._begin(pid, a)
        number = a.get("job")
        job = self.jobs.get(number) if isinstance(number, str) else None
        if job is None or job.pid != pid:
            raise NetError("gone", "This download is not known any more")
        if a["do"] == "watch":
            return await self._watch(job, a.get("turn"))
        if a["do"] == "end":
            return await self._end(job, a.get("keep") is True)
        raise NetError("bad_request", "Framey does not know this request")

    async def _begin(self, pid, a):
        import fy_files

        url, sha256 = a.get("url"), a.get("sha256")
        if sha256 is not None and not (isinstance(sha256, str) and SHA256.fullmatch(sha256)):
            raise NetError("bad_request", "sha256 needs the 64 characters of a fingerprint")
        method, headers, body = fy_large.request(self.host, a)
        headers = {k: v for k, v in headers.items() if k.lower() not in ("range", "if-range")}
        fy_large.way(self.host, pid, url)
        where = place(fy_files.plugin_dirs(self.host, pid), a.get("to"))
        running = [it for it in self.jobs.values() if not it.over]
        for it in running:
            if it.place.file == where.file:
                if it.pid == pid and (it.url, it.sha256) == (url, (sha256 or "").lower()):
                    return it.says()
                raise NetError("busy", "Another download writes this file at the moment")
        if len(running) >= MOST or sum(it.pid == pid for it in running) >= MOST_EACH:
            raise NetError("busy", "Too many downloads are waiting already")
        request = method, headers, body
        job = Job(os.urandom(8).hex(), pid, url, request, where, (sha256 or "").lower())
        for old in [n for n, it in self.jobs.items() if it.over][:-ENDED]:
            del self.jobs[old]
        self.jobs[job.number] = job
        job.task = asyncio.ensure_future(self._run(job))
        return job.says()

    async def _watch(self, job, turn):
        if turn == job.news.turn and not job.over:
            await job.news.next(WATCH)
        if job.error:
            raise job.error
        return job.says()

    async def _end(self, job, keep):
        if not job.over:
            job.keep = keep
            job.task.cancel()
            await asyncio.wait({job.task})
        return {"ok": True}

    async def _run(self, job):
        try:
            await self._until_whole(job)
            self._become(job, "done")
        except asyncio.CancelledError:  # Nobody else waits for this task.
            job.error = NetError("cancelled", "The download was stopped")
            self._over(job, "stopped")
        except NetError as e:
            job.error = e
            if (
                e.code in ("no_space", "fingerprint", "said_no", "compressed")
                or e.code == "http"
                and not passes(e)
            ):
                job.keep = False
            self._over(job, "failed")
        except Exception as e:
            self.host.log("a download failed:", type(e).__name__)
            job.error = NetError("network", "The download failed")
            self._over(job, "failed")

    def _over(self, job, state):
        if not job.keep:
            forget_part(job.place)
        self._become(job, state)

    async def _until_whole(self, job):
        busy = {it.place.part.name for it in self.jobs.values() if not it.over}
        await asyncio.to_thread(clear_old, job.place.file.parent, busy)
        tries = anew = furthest = 0
        begun, until = False, math.inf
        while True:
            ask = False
            await self.turns.take(job.pid)
            try:
                self._still_wanted(job)
                self._become(job, "running")
                return await self._try(job)
            except TooLargeToGoOn:
                ask = True
            except Anew:
                forget_part(job.place)
                anew, furthest, job.bytes, job.total = anew + 1, 0, 0, None
                if anew > 2:
                    raise NetError("network", "The file on the server keeps changing") from None
                continue
            except NetError as e:
                # Without anything so far, the address may simply be wrong, and waiting would only hide that.
                begun, now = begun or job.bytes > 0, time.monotonic()
                if until == math.inf or job.bytes - furthest >= FEW:
                    tries, furthest, until = 0, job.bytes, now + PATIENCE
                if not passes(e) or not begun or now >= until:
                    raise
            finally:
                self.turns.give_back(job.pid)
            if ask:
                self._become(job, "asking")
                await self._ask(job)
                job.allowed = job.total or ANY
            else:
                self._become(job, "waiting")
                await self._pause(job, WAITS[min(tries, len(WAITS) - 1)])
                tries += 1

    async def _pause(self, job, seconds):
        """It holds no place meanwhile, and ends with its plugin."""
        until = time.monotonic() + seconds
        while (left := until - time.monotonic()) > 0:
            self.shown.look()
            await asyncio.sleep(min(LOOK, left))
            self._still_wanted(job)

    def _still_wanted(self, job):
        if not self.host.enabled(job.pid):
            job.keep = self.host.plugin_dir(job.pid).is_dir()  # Of a removed one nothing stays.
            raise NetError("cancelled", "The plugin was turned off")

    async def _try(self, job):
        """Saving.run in a thread that cannot hold up the end of Framey."""
        loop, over = asyncio.get_running_loop(), asyncio.get_running_loop().create_future()
        job.transfer = fy_net._Transfer()
        way = fy_large.way(self.host, job.pid, job.url)

        def call(*what):
            with contextlib.suppress(RuntimeError):  # Framey is ending.
                loop.call_soon_threadsafe(*what)

        saving = Saving(job, self.free, self._promised, lambda: call(self._become, job, job.state))

        def work():
            error = None
            try:
                saving.run(way)
            except Exception as e:
                error = e
            call(over.set_result, error)

        threading.Thread(target=work, daemon=True).start()
        try:
            while not over.done():
                await asyncio.wait({over}, timeout=LOOK)
                if not over.done():
                    self._still_wanted(job)
        finally:
            job.transfer.abort()
            await asyncio.wait({over}, timeout=5)
        if over.result():
            raise over.result()

    def _promised(self, job):
        """What the others still need, also those that wait. Read in a thread: a moment's difference does no harm."""
        others = [it for it in list(self.jobs.values()) if it is not job]
        return sum(it.missing for it in others if it.state in ("running", "waiting"))

    # ---------- what the person sees ----------

    def lines(self):
        return [it.line() for it in self.jobs.values() if not it.over]

    def _become(self, job, state):
        job.become(state)
        self.shown.changed()

    async def stopped(self, a):
        """The person pressed Stop. The plugin hears that it was stopped, and nothing half-finished stays."""
        job = self.jobs.get(a.get("job")) if isinstance(a.get("job"), str) else None
        return await self._end(job, False) if job else {"ok": True}

    # ---------- the question about a really large file ----------

    async def _ask(self, job):
        """In Framey's window, by fy-download.js. Returns with a yes, and otherwise raises."""
        screen = self.shown.screen()
        if screen is None:
            words = "This file is over 2 GB. Framey's window has to be open, to ask the person"
            raise NetError("no_window", words)
        ticket, answer = os.urandom(16).hex(), asyncio.get_running_loop().create_future()
        meta = self.host.manifest(self.host.plugin_dir(job.pid)) or {}
        with disk():
            room = self.free(job.place.file.parent)
        question = {
            "ticket": ticket,
            "plugin": meta.get("name", job.pid),
            "bytes": job.total,
            "free": room,
        }
        self.questions[ticket] = answer
        try:
            await self.host.send_family("download")
            await self.host.call_core(screen[0], QUESTION, [question])
            until = time.monotonic() + ANSWER
            while not answer.done() and time.monotonic() < until:
                await asyncio.wait({answer}, timeout=LOOK)
                self._still_wanted(job)
                if not answer.done() and self.shown.screen() != screen:
                    words = "Framey's window was closed before the person answered"
                    raise NetError("no_window", words)
        finally:
            del self.questions[ticket]
            if not answer.done():  # Nobody would hear a late press, so the question goes away.
                self.host.spawn(self.host.call_core(screen[0], OVER, [ticket]))
        if not answer.done() or answer.result() is not True:
            raise NetError("said_no", "The person did not want this download")

    def answered(self, a):
        answer = self.questions.get(a.get("ticket")) if isinstance(a.get("ticket"), str) else None
        if answer is None or answer.done():
            return {"error": "This question is out of date", "code": "gone"}
        answer.set_result(a.get("yes") is True)
        return {"ok": True}


def of(host):
    if getattr(host, "downloads", None) is None:
        host.downloads = Downloads(host)
    return host.downloads


async def answer(host, arg):
    """Only Framey's own window may say it: fy_access lets no plugin ask for this."""
    return of(host).answered(arg if isinstance(arg, dict) else {})


async def stop(host, arg):
    """The button beside a running download. Only for Framey's own window, as above."""
    return await of(host).stopped(arg if isinstance(arg, dict) else {})


METHODS = {"download_answer": answer, "download_stop": stop}
