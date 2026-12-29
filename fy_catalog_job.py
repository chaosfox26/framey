"""Follow one Store install or check: say how far it is, and stop it while stopping is still safe.

A cancel is accepted until the new files are swapped in. From then on the plugin may
already be running and changing its own settings, so the install is seen through and
its normal start check decides whether the new version stays. A compatibility check changes
nothing, so it can be stopped for as long as it runs.
"""

import asyncio
import contextlib
import threading
import time
from contextvars import ContextVar

import fy_pkg
from fy_catalog_format import CatalogError

STAGES = {
    "check": "Checking the Store",
    "download": "Downloading",
    "verify": "Checking the download",
    "install": "Putting it in place",
    "start": "Starting the plugin",
}
CHECK_STAGES = {
    "check": "Checking the Store",
    "download": "Downloading",
    "read": "Reading the package",
}
WAITING = "Waiting for another change to finish"
NOT_NOW = {
    "moving": "Framey's panel is changing. Try again in a moment",
    "restarting": "Framey is restarting. Try again in a few seconds",
}
EVENT = "catalog_progress"
NOTIFY_WAIT = 2
MEASURE_EVERY = 0.25
CANCELLED = "Installation cancelled. Nothing was changed."
CANNOT_CANCEL = "This version of Decky support cannot cancel an import, so the import carries on."
TOO_LATE = "The plugin is already in place and starting, so it is too late to cancel."
_CURRENT = ContextVar("framey_catalog_job", default=None)


def current_job():
    """The job this code runs for; a quiet stand-in when nobody is following along.

    Asking for it is a promise to stop when the job is cancelled, so only then is cancel
    offered. A Decky package from before this existed never asks, and cannot be cancelled.
    """
    job = _CURRENT.get() or InstallJob()
    job.listen()
    return job


class ChangeLock:
    """One change to the plugins at a time, shared with Framey's own installs and switches.

    A loader that already locks a whole Store install does not take its lock again here.
    A Decky package from before job.changing() uses this as a plain lock around everything.
    """

    def __init__(self, host=None):
        self.host, self._own, self._taken = host, asyncio.Lock(), None

    def locked(self):
        return self._own.locked()

    def _shared(self):
        host = self.host
        methods = getattr(host, "LOCKED", None)
        if methods is None or "catalog_install" in methods or "catalog_import" in methods:
            return None
        host.LOCK = host.LOCK or asyncio.Lock()
        return host.LOCK

    async def acquire(self):
        import fy_calls

        await self._own.acquire()
        try:
            shared = self._shared()
            if shared:
                await shared.acquire()
                self._taken = shared
                why = await fy_calls.window_still(self.host)
                if why:
                    raise CatalogError("busy", NOT_NOW[why])
        except BaseException:
            self.release()
            raise

    def release(self):
        shared, self._taken = self._taken, None
        if shared:
            shared.release()
        self._own.release()

    async def __aenter__(self):
        await self.acquire()

    async def __aexit__(self, *_):
        self.release()


class InstallJob:
    STAGES, CANCELLED = STAGES, CANCELLED
    BUSY = "Another plugin is being installed"
    GONE = "That installation is not running any more"
    BROKEN = "The installation did not finish"

    def __init__(self, host=None, number=0, pid="", action="install", lock=None):
        self.host, self.number, self.pid, self.action = host, number, pid, action
        self._lock, self._queued = lock or ChangeLock(), False
        self._loop = asyncio.get_running_loop() if host is not None else None
        self._stage, self._measured, self._measured_at = "check", None, 0.0
        self._state, self._error = "running", None
        self._listened = self._committed = False
        # Files are swapped on another thread, so cancel and commit settle who came first here.
        self._decision = threading.Lock()
        self._stop = asyncio.Event()
        self._changed, self._sender = False, None

    @property
    def running(self):
        return self._state in ("running", "cancelling")

    def event(self):
        """Everything a page needs to draw this job; each event replaces the one before."""
        return {
            "job": self.number,
            "id": self.pid,
            "action": self.action,
            "stage": self._stage,
            "index": list(self.STAGES).index(self._stage) + 1,
            "total": len(self.STAGES),
            "label": WAITING if self._queued else self.STAGES[self._stage],
            "state": self._state,
            "measured": self._measured,
            "error": self._error,
            "can_cancel": self._state == "running" and self._listened and not self._committed,
        }

    def listen(self):
        if not self._listened:
            self._listened = True
            self._announce()

    def cancel(self):
        """Ask the install to stop; refuses when it would carry on regardless."""
        with self._decision:
            if self._state == "cancelling":
                return
            if not self._listened:
                raise CatalogError("cannot_cancel", CANNOT_CANCEL)
            if self._committed or not self.running:
                raise CatalogError("too_late", TOO_LATE)
            self._state = "cancelling"
        self._call(self._stop.set)
        self._announce()

    def check(self):
        if self._state == "cancelling":
            raise CatalogError("cancelled", self.CANCELLED)

    def commit(self):
        """The last moment to stop. After this returns, the new files are going in."""
        with self._decision:
            self._committed = self._state != "cancelling"
        self.check()
        self._announce()

    def stage(self, name):
        self.check()
        self._stage, self._measured = name, None
        self._announce()

    def measure(self, done, total=None):
        """Note downloaded bytes. Runs on the download's thread and stops it after a cancel."""
        self.check()
        self._measured = {"done": done, "total": total if type(total) is int else None}
        now = time.monotonic()
        if now - self._measured_at >= MEASURE_EVERY:
            self._measured_at = now
            self._announce()

    async def wait(self, work):
        """Await work that changes nothing on disk, giving up on it as soon as someone cancels."""
        task = asyncio.ensure_future(work)
        stop = asyncio.ensure_future(self._stop.wait())
        try:
            await asyncio.wait((task, stop), return_when=asyncio.FIRST_COMPLETED)
            if not task.done():
                self.check()
            return task.result()
        finally:
            stop.cancel()
            if not task.done():
                task.add_done_callback(lambda done: done.cancelled() or done.exception())
                task.cancel()

    @contextlib.asynccontextmanager
    async def changing(self):
        """Hold the lock for changing plugins. Look at the disk again inside: it may have changed."""
        turn = asyncio.ensure_future(self._lock.acquire())
        await asyncio.sleep(0)
        self._queued = not turn.done()
        self._announce()
        try:
            await self.wait(turn)
        except BaseException:
            # The turn may have come at the very moment of giving up.
            turn.add_done_callback(
                lambda done: done.cancelled() or done.exception() or self._lock.release()
            )
            raise
        finally:
            self._queued = False
        try:
            yield
        finally:
            self._lock.release()

    def close(self, state, error=None):
        self._state, self._error = state, error
        self._announce()

    def _call(self, fn):
        if self._loop is not None:
            with contextlib.suppress(RuntimeError):  # Framey is shutting down.
                self._loop.call_soon_threadsafe(fn)

    def _announce(self):
        self._call(self._wake_sender)

    def _wake_sender(self):
        self._changed = True
        if self._sender is None or self._sender.done():
            self._sender = asyncio.ensure_future(self._send())

    async def _send(self):
        """Tell the page in the background, so a slow or silent page never delays an install."""
        notify = getattr(self.host, "notify_page", None)
        while self._changed and notify is not None:
            self._changed = False
            with contextlib.suppress(Exception):
                await asyncio.wait_for(notify("_core", EVENT, self.event()), NOTIFY_WAIT)


class CheckJob(InstallJob):
    STAGES, CANCELLED = CHECK_STAGES, "The check was stopped. Nothing was kept."
    BUSY = "A plugin compatibility check is already running"
    GONE = "That check is not running any more"
    BROKEN = "The check did not finish. Check it again."
    version = ""

    def event(self):
        return {**super().event(), "version": self.version}


class JobDesk:
    """Holds the running install, or the last one, so a reopened page can pick it up."""

    kind = InstallJob

    def __init__(self, host):
        self.host, self.job, self.lock = host, None, ChangeLock(host)

    @property
    def last(self):
        return self.job.event() if self.job else None

    @contextlib.contextmanager
    def track(self, pid, action):
        if self.job and self.job.running:
            raise CatalogError("busy", self.kind.BUSY)
        known = isinstance(pid, str) and fy_pkg.ID.fullmatch(pid)
        number = self.job.number + 1 if self.job else 1
        job = self.job = self.kind(self.host, number, pid if known else "", action, self.lock)
        token = _CURRENT.set(job)
        try:
            yield job
            job.close("ok")
        except CatalogError as error:
            job.close("cancelled" if error.code == "cancelled" else "failed", error.message)
            raise
        except BaseException:
            job.close("failed", job.BROKEN)
            raise
        finally:
            _CURRENT.reset(token)

    def cancel(self, number):
        job = self.job
        if type(number) is not int or not job or job.number != number or not job.running:
            raise CatalogError("no_job", self.kind.GONE)
        job.cancel()
        return {"ok": True, "job": job.number}


class CheckDesk(JobDesk):
    """The one compatibility check at a time. It can take longer than a page waits for an answer,
    so its answer is kept for the page that asks for it again."""

    kind = CheckJob

    def __init__(self, host):
        super().__init__(host)
        self._asked = self._answer = None

    async def run(self, arg, work):
        """work: gives the reply, or a reply that says what went wrong."""
        with self.track(arg.get("id"), "check") as job:
            version = arg.get("version_identity")
            job.version = version if isinstance(version, str) else ""
            self._asked = self._what(arg)
            answer = self._answer = asyncio.get_running_loop().create_future()
            try:
                reply = await work()
            except BaseException:
                answer.cancel()
                raise
            answer.set_result(reply)
            if reply.get("error"):
                raise CatalogError(reply.get("code") or "", reply["error"])
        return reply

    async def again(self, arg):
        """The answer of the check that was already asked for. Starts nothing."""
        answer = self._answer
        if answer is not None and self._asked == self._what(arg):
            await asyncio.wait((answer,))
            if not answer.cancelled():
                return answer.result()
        raise CatalogError("no_job", self.kind.BROKEN)

    def about(self, source, pid):
        """The check of this plugin that runs or gave a result, for a page that opens now."""
        if self._asked and self._asked[:2] == (source, pid):
            last = self.last
            if last["state"] in ("running", "cancelling", "ok"):
                return last
        return None

    @staticmethod
    def _what(arg):
        return tuple(arg.get(part) for part in ("source", "id", "version_identity"))
