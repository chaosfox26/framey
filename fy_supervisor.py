import asyncio
import contextlib
import importlib
import inspect
import itertools
import math
import re
import time
from pathlib import Path

import fy_proto
import fy_store
from fy_backend_events import EventHub
from fy_backend_places import Places
from fy_backend_process import ErrorLog, Processes, clear_temp, read_line
from fy_backend_requests import Requests
from fy_backend_room import MoreMemory, Room, about_memory, watching
from fy_backend_record import Record
from fy_backend_rules import LIMITS, BackendError, identity, limits
from fy_backend_start import Start
from fy_backend_talk import CHECK, Talk

QUEUE_MAX = 16
EXIT_WAIT = 1.0
UNLOAD_WAIT = 3.5
CRASH_WINDOW = 300.0
CRASH_MAX = 3
END_WAIT = 8.0
CALL_WAIT = 1.0  # for a call that is running when its plugin is reloaded
BACKOFF = (1.0, 5.0, 30.0)
REASONS = frozenset(("reload", "disable", "update", "idle", "lru", "shutdown", "uninstall"))
RESTING = ("idle", "lru")  # Framey's own stops; a call that arrives meanwhile waits for a restart
PLUGIN_ID = re.compile(r"[a-z0-9_-]{1,32}\Z")


async def _aw(value):
    return await value if inspect.isawaitable(value) else value


class Supervisor:
    def __init__(self, host, spawn=None):
        self.host, self.processes = host, Processes(spawn)
        self._ws, self._tasks, self._freed, self._old = {}, set(), [], set()
        self._renewing = {}  # plugin: the calls that wait for its new program
        self._seq = itertools.count(1)
        self._closed = self._runtime_warned = False
        self.ended = lambda: None  # called when one has ended, or the person allows more at once
        self.memory, self.programs = Room(host.log), watching(self)
        self.places = Places(self)
        try:
            self.ready = importlib.import_module("fy_backend_ready").Ready(self)
        except Exception as e:
            self.ready = None  # each then has a program of its own, also those made for 1.0
            host.log("fy_backend_ready unavailable:", e)
        if self.ready and self.memory.shares is not None:
            self.memory.shares.ready = self.ready.number
        try:
            self.splits = importlib.import_module("fy_backend_split").Splits(self)
        except Exception as e:
            self.splits = None  # each then has a program of its own, and fewer fit
            host.log("fy_backend_split unavailable:", e)
        try:
            self.old = importlib.import_module("fy_old_backends").Old(self)
        except Exception as e:
            self.old = None  # their plugins then run by the rules for new ones
            host.log("fy_old_backends unavailable:", e)
        self.talk = Talk(self)
        self._request, self._send = self.talk.request, self.talk.send
        try:
            self.runs = importlib.import_module("fy_backend_run").Runs(self)
        except Exception as e:
            self.runs = None  # calls go on; only `api.run` has no answer then
            host.log("fy_backend_run unavailable:", e)
        self.requests = Requests(host, self._send, self._task, lambda w: self._ws.get(w.pid) is w)
        self.events = EventHub(getattr(host, "events_ready", None) or (lambda: None))

    def register(self, pid, plugin_dir, meta):
        if not isinstance(pid, str) or not PLUGIN_ID.match(pid):
            raise ValueError("bad plugin id")
        meta = meta if isinstance(meta, dict) else {}
        w = self._ws.get(pid) or self._ws.setdefault(pid, Record(pid))
        lim = limits(meta if self.old else dict(meta, _framey_1_0=False))
        woke = bool(w.lim and w.lim.get("on_wake"))
        w.dir, w.meta, w.lim = Path(plugin_dir), identity(meta), lim
        if not lim.get("old") and pid in self._settings("modules").get("by_hand", ()):
            lim.update(keepalive=False, goes_on=False, on_wake=False)
        w.stop_reason = None
        w.meta.setdefault("id", pid)
        backend = meta.get("backend")
        declared = backend.get("memory_mb") if isinstance(backend, dict) else None
        if (
            isinstance(declared, (int, float))
            and not isinstance(declared, bool)
            and declared > LIMITS["memory_mb"][2]
        ):
            self.host.log("[%s] memory_mb %s clamped to %d" % (pid, declared, w.lim["memory_mb"]))
        if self.old and lim.get("old"):
            self.old.keep(w)
        if woke or lim.get("on_wake"):
            self._hears_changed()

    async def bring_up(self, w):
        """Start this backend, and wait until it runs, as a call would."""
        await self._acquire(w)
        self._release(w)

    def holders(self, pid):
        """May it start before anybody calls? Then None. Else the names of those who use the room it needs."""
        return self.places.holders(self._get(pid))

    def only_called(self):
        return self.places.only_called()

    def state(self, pid):
        w = self._ws.get(pid)
        return w.state if w and w.dir else None

    def takes(self, pid):
        """MB that this backend held when memory was last shared, or None."""
        w = self._ws.get(pid)
        return self.memory.takes(w) if w and w.os_pid else None

    def goes_on(self, pid):
        """May it work while nobody uses it?"""
        return bool(self._get(pid).lim.get("goes_on"))

    def room_soon(self, pid):
        """Seconds until others can pack what they do not use, or None when nobody has any."""
        return self.places.packs.soon(self._get(pid)) if self.places.packs else None

    def afresh(self, pid):
        """Its earlier failures hold it back no longer."""
        w = self._get(pid)
        if w.state in ("crashed", "failed") and not w.starting:
            w.state = "stopped"
            w.crashes.clear()

    def settle(self, pid):
        """The person lets it work in the background, or only while it is used. Then it rests now, or once it is quiet."""
        w = self._ws.get(pid)
        if w and w.state in ("starting", "ready"):
            if w.state == "ready":
                self._arm(w)
            w.look_again = w.timer is None
            if w.timer:
                self._cancel_timer(w)
                self._idle(w)

    async def early(self, pid):
        """Start it before anybody calls, if there is room. Does it run?"""
        w = self._get(pid)
        if w.state == "stopped" and not w.starting:
            if self.holders(pid) is not None and (
                self.only_called()
                or not await self.places.pack_for(w)
                or self.holders(pid) is not None
            ):
                return False
            w.unasked, w.look_again = True, False
            await self._acquire(w, check=True)
            self._release(w)
            if w.look_again:
                self.settle(pid)
        return w.state == "ready"

    def look(self, at=None):
        """Share memory again if one of these plugins made for 1.0 has grown. Without `at`: any. Gives how many run."""
        old = [w for w in self._running() if w.lim.get("old")]
        self.memory.look(old if at is None else at, self._running())
        return len(old)

    async def room_freed(self, wait):
        await self._freed_by(asyncio.get_running_loop().time() + wait)

    def room_changed(self):
        """The person changed how many plugins may run at once: whoever waits for room looks again, and those that run follow."""
        self._wake()
        self.places.changed()
        self.ended()

    def let_go(self, pid, reason):
        """End a backend made for 1.0 without waiting for its farewell. False when `pid` is not one."""
        w = self._ws.get(pid)
        if w is None or not w.lim.get("old"):
            return False
        self.forget(pid, reason)
        return True

    def forget(self, pid, reason=None):
        w = self._ws.pop(pid, None)
        self.events.clear(pid)
        self.memory.forget(pid)
        if w is not None:
            w.epoch += 1
            if w.proc is not None or w.starting:
                self._old.add(w)
            self._cancel_timer(w)
            self._fail_waiters(w, BackendError("forgotten", "module removed"))
            self._stopper(w, reason or w.stop_reason or "reload")
            if w.hears or w.lim and w.lim.get("on_wake"):
                self._hears_changed()

    def _hears_changed(self):
        """Another plugin wants news of the headset, or one no longer does. Plugins run without that part, too."""
        try:
            self.host.headset_changed()
        except Exception as error:
            self.host.log("news of the headset is not there for plugins:", type(error).__name__)

    def hearing(self):
        """{plugin: (its functions for news of the headset, whether it wants to be started when that wakes)}"""
        return {
            pid: (w.hears, bool(w.lim.get("on_wake")))
            for pid, w in self._ws.items()
            if w.lim and (w.hears or w.lim.get("on_wake"))
        }

    async def headset(self, pid, hook, arg, limit):
        """True when that function of a running plugin is done. None when it has none or does not run."""
        w = self._ws.get(pid)
        if w is None or w.state != "ready" or hook not in w.hears:
            return None
        message = {"op": "headset", "hook": hook, "arg": arg, "limit": limit + 0.2}
        with self.unsaid(pid, hook in ("headset_sleeps", "headset_wakes")):
            reply = await self._request(w, message, limit)
        if not reply.get("ok"):
            raise BackendError("exception", (reply.get("error") or {}).get("message") or "failed")
        return True

    @contextlib.contextmanager
    def unsaid(self, pid, so=True):
        """While it is told of sleep or waking, or started for that, the log does not say what goes wrong with it: the time
        beside that line would be when somebody slept. Its state says it all the same."""
        w = self._get(pid)
        w.unsaid += so
        try:
            yield
        finally:
            w.unsaid -= so

    def _say(self, w, words):
        if not w.unsaid:
            self.host.log("[%s] %s" % (w.pid, words))

    def stuck(self, pid):
        w = self._ws.get(pid)
        return w is not None and w.state == "hung"

    def status(self):
        return {
            pid: w.status(
                self.processes.memory(w.os_pid, w.split or bool(w.lim and w.lim.get("old")))
            )
            for pid, w in self._ws.items()
        }

    async def call(self, pid, method, arg, taker=None):
        """`taker(text)` takes the parts of a long answer from a plugin made for 1.0. The result is then None."""
        self.asked(pid, method, arg)
        w = await self.enter(pid, check=method == CHECK)
        w.calls += 1
        if method != CHECK:
            w.unasked, w.called = False, time.monotonic()
        try:
            if w.lim.get("old"):
                self.memory.lend(self._running())
            return await self.talk.call(w, method, arg, taker)
        finally:
            self._release(w)

    def asked(self, pid, method, arg):
        """Its record, if this may be asked of it."""
        w = self._get(pid)
        if self._closed:
            raise BackendError("shutdown", "loader is shutting down")
        if not isinstance(method, str) or not 0 < len(method) <= 128:
            raise BackendError("bad_method", "bad method name")
        try:
            size = len(fy_proto.dumps(arg))
        except fy_proto.ProtocolError:
            raise BackendError("bad_arg", "argument is not JSON")
        most = w.lim.get("arg_max", fy_proto.PAYLOAD_MAX)
        if size > most:
            raise BackendError("too_large", "argument is %d bytes; limit is %d" % (size, most))
        return w

    def renews(self, pid):
        """Does it get a new program just now?"""
        return pid in self._renewing

    async def enter(self, pid, check=False):
        """Its record, once its backend runs and has a place for one more call. `_release` gives that back."""
        w = self._get(pid)
        while True:
            if len(self._renewing.get(pid, ())) >= w.lim.get("waiting", QUEUE_MAX):
                raise BackendError("busy", "module busy; too many pending calls")
            await self._renewed(pid)
            w = self._get(pid)
            try:
                await self._acquire(w, check=check)
                return w
            except BackendError as e:
                if e.code not in ("stopped", "forgotten") or not w.replaced:
                    raise  # else it had not begun, so the new program can take it

    async def stop(self, pid, reason="reload"):
        w = self._ws.get(pid)
        if w is not None:
            w.epoch += 1
            w.stop_reason, w.resting = reason, False
            self._fail_waiters(w, self._stopped())
            self._wake()
            await self._join(self._stopper(w, reason))
            if w.start is not None and w.start.copied:
                await self._settled(w)  # its settings are being put back
            await self._until_exit([w], END_WAIT)

    def lingers(self, pid, but=None):
        """A program of this plugin that was forgotten and has not ended yet, or None."""
        return next((x for x in self._old if x.pid == pid and x is not but), None)

    async def gone(self, pid, but=None):
        """Wait until every program of this plugin that was forgotten has ended. False when one still runs."""
        end = asyncio.get_running_loop().time() + END_WAIT
        while earlier := self.lingers(pid, but):
            left = end - asyncio.get_running_loop().time()
            ending = [x for x in (earlier.boot, earlier.exited) if x is not None and not x.done()]
            if left <= 0 or not ending:
                return False
            await asyncio.wait(ending, timeout=left, return_when=asyncio.FIRST_COMPLETED)
        return True

    async def renew(self, pid, reason, register):
        await self._renewed(pid)  # one after the other
        w, self._renewing[pid] = self._ws.get(pid), []  # calls wait for the new program from here
        try:
            if w is not None:
                w.replaced = True
                self._fail_waiters(w, self._stopped())
                end = asyncio.get_running_loop().time() + CALL_WAIT
                while w.inflight and await self._freed_by(end):
                    pass  # a short call that is running may finish
            await self.stop(pid, reason)
            self.forget(pid)
            register()  # in the same step, so nobody can start the old program again
        finally:
            if w is not None and self._ws.get(pid) is w:
                w.replaced = False  # it was not, so calls must not try it again and again
            for fut in self._renewing.pop(pid, ()):
                if not fut.done():
                    fut.set_result(None)

    async def _renewed(self, pid):
        while (waiting := self._renewing.get(pid)) is not None:
            fut = asyncio.get_running_loop().create_future()
            waiting.append(fut)
            await fut

    async def restart(self, pid):
        w = self._get(pid)
        await self.stop(pid, "reload")
        w.crashes.clear()
        w.last_error = None
        if w.state in ("failed", "crashed"):
            w.state = "stopped"
        meta = self.host.manifest(w.dir)
        if isinstance(meta, dict):
            self.register(pid, w.dir, meta)

    async def uninstall(self, pid, purge=False, do_purge=True):
        w = self._ws.get(pid)
        if w is not None:
            if w.uninstalling:
                raise BackendError("busy", "module is being uninstalled")
            w.uninstalling = True
        try:
            return await self._uninstall(pid, w, purge, do_purge)
        finally:
            if w is not None:
                w.uninstalling = False

    async def _farewell(self, w, purge):
        try:
            return await importlib.import_module("fy_backend_farewell").farewell(self, w, purge)
        except Exception as e:  # it is uninstalled all the same
            self.host.log("fy_backend_farewell unavailable:", e)
            return (
                "failed",
                "A part of Framey is missing, so the plugin could not clean up after itself.",
            )

    async def _uninstall(self, pid, w, purge, do_purge):
        hook, error = "skipped", None
        if w is not None and w.lim.get("old") and not (w.state == "ready" and w.inflight == 0):
            self.let_go(pid, "uninstall")  # its calls have no time limit, so nothing waits for them
        elif w is not None:
            self._fail_waiters(w, BackendError("stopped", "module is being uninstalled"))
            try:
                hook, error = await self._farewell(w, purge)
            finally:
                w.epoch += 1
                self._fail_waiters(w, self._stopped())
                self._wake()
                if not self.let_go(pid, "uninstall"):
                    await self._join(self._stopper(w, "uninstall"))
                    await self._settled(w)
        purged = False
        if purge and do_purge:
            try:
                result = await _aw(self.host.purge(pid))
                purged = not (isinstance(result, dict) and result.get("failed"))
            except Exception as e:
                error = error or "purge failed: %s" % e
        out = {"ok": True, "purged": purged, "hook": hook}
        if error:
            out["error"] = str(error)[:300]
        return out

    async def shutdown(self, total=4.0):
        self._closed = True
        if self.old:
            self.old.end()
        if self.ready:
            self.ready.end()
        every = list(self._ws.values()) + list(self._old)
        for w in every:
            w.epoch += 1
            self._cancel_timer(w)
            self._fail_waiters(w, BackendError("shutdown", "loader is shutting down"))
        self._wake()
        booting = [
            w.boot for w in every if w.boot is not None and not w.boot.done() and w.proc is None
        ]
        if booting:
            await asyncio.wait(booting, timeout=total)
        live = [w for w in every if w.proc is not None]
        for w in live:
            w.stopping, w.state = True, "stopping"
            self._send(w, {"op": "unload", "id": next(w.ids), "reason": "shutdown"})
        await self._until_exit(live, total)
        left = [w for w in live if w.proc is not None]
        for w in left:
            self.processes.signal(w.proc, False)
        await self._until_exit(left, 1.0)
        left = [w for w in left if w.proc is not None]
        for w in left:
            self.processes.signal(w.proc, True)
        await self._until_exit(left, 1.0)
        undoing = [w.boot for w in every if w.boot is not None and not w.boot.done()]
        if undoing:
            await asyncio.wait(undoing, timeout=1.0)

    def _settings(self, group):
        found = self.host.settings().get(group)
        return found if isinstance(found, dict) else {}

    def _get(self, pid):
        w = self._ws.get(pid)
        if w is None or w.dir is None:
            raise BackendError("no_backend", "module has no backend")
        return w

    def _task(self, coro):
        task = self.host.loop().create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        task.add_done_callback(lambda t: t.cancelled() or t.exception())
        return task

    async def _join(self, task):
        if task is not None:
            await asyncio.wait({task})

    async def _settled(self, w):
        if w.boot is not None:
            await asyncio.wait({w.boot}, timeout=END_WAIT)
        await self._until_exit([w], END_WAIT)

    async def _until_exit(self, ws, timeout):
        futs = [w.exited for w in ws if w.exited is not None and not w.exited.done()]
        if futs:
            await asyncio.wait(futs, timeout=timeout)

    def _paths(self, pid):
        dirs = fy_store.dirs(pid, home=self.host.HOME)
        if dirs.runtime is None:
            if not self._runtime_warned:
                self._runtime_warned = True
                self.host.log(
                    "XDG_RUNTIME_DIR is not set and /run/user/<uid> is not a private directory; backends will not start"
                )
            raise BackendError("runtime", "XDG_RUNTIME_DIR is not set")
        return dirs

    def _prune(self, w, now):
        for times in (w.crashes, w.grown):
            while times and now - times[0] > CRASH_WINDOW:
                times.popleft()

    def _gone(self, w, epoch):
        return self._closed or w.epoch != epoch or self._ws.get(w.pid) is not w

    def _stopped(self):
        if self._closed:
            return BackendError("shutdown", "loader is shutting down")
        return BackendError("stopped", "module was stopped while starting")

    def _gate(self, w):
        admitted = getattr(self.host, "backend_admitted", None)
        if callable(admitted) and not admitted(w.pid):
            raise BackendError(
                "runtime_unavailable", "The module compatibility runtime is unavailable"
            )
        if w.state == "failed":
            e = w.last_error or {}
            raise BackendError(
                "failed", e.get("message") or "module failed; reload it", stage=e.get("stage")
            )
        now = self.host.mono()
        self._prune(w, now)
        if w.state == "crashed" and w.crashes:
            wait = BACKOFF[min(len(w.crashes), len(BACKOFF)) - 1] - (now - w.crashes[-1])
            if wait > 0:
                error = BackendError(
                    "backoff", "module crashed; try again in %d s" % math.ceil(wait)
                )
                error.wait = wait
                raise error

    async def _acquire(self, w, uninstall=False, check=False):
        if self._closed or self._ws.get(w.pid) is not w:
            raise self._stopped()
        if (w.stopping and not w.resting) or (w.uninstalling and not uninstall):
            raise BackendError("stopped", "module is being stopped")
        self._gate(w)
        if len(w.waiters) >= w.lim.get("waiting", QUEUE_MAX):
            raise BackendError("busy", "module busy; too many pending calls")
        fut = asyncio.get_running_loop().create_future()
        w.waiters.append(fut)
        if check:
            w.checks.add(fut)
            fut.add_done_callback(w.checks.discard)
        self._pump(w)
        try:
            await fut
        except BaseException:
            if fut.done() and not fut.cancelled() and fut.exception() is None:
                self._release(w)
            elif fut in w.waiters:
                w.waiters.remove(fut)
            raise

    def _release(self, w):
        w.inflight -= 1
        if w.lim.get("old"):
            self.look([w])
            self.memory.lend(self._running())
        elif w.split and w.proc is not None:
            self.look([w])  # shared memory may have become its own, past its limit
        w.used = next(self._seq)
        if not w.unasked:  # A start by itself is no use, and would tell when the headset woke.
            w.last_used = self.host.now()
        if w.inflight == 0:
            self._arm(w)
            self._wake()
        self._pump(w)

    def _pump(self, w):
        if self._closed or self._ws.get(w.pid) is not w or w.evicted:
            return
        if not w.starting:
            try:
                self._gate(w)
            except BackendError as error:
                self._fail_waiters(w, error)
                return
        while w.waiters:
            fut = w.waiters[0]
            if fut.done():
                w.waiters.popleft()
                if not w.waiters and w.state == "ready" and w.inflight == 0:
                    self._arm(w)
            elif w.state == "ready":
                if w.held or w.inflight >= (1 if w.uninstalling else w.lim["concurrency"]):
                    return
                w.waiters.popleft()
                w.inflight += 1
                self._cancel_timer(w)
                fut.set_result(None)
            elif w.state in ("stopped", "crashed", "failed") and not w.starting:
                w.starting = True
                w.boot = self._task(self._boot_task(w))
                return
            else:
                return

    def _fail_waiters(self, w, err):
        while w.waiters:
            fut = w.waiters.popleft()
            if not fut.done():
                fut.set_exception(BackendError(err.code, err.message, stage=err.stage))

    def _wake(self):
        freed, self._freed = self._freed, []
        for fut in freed:
            if not fut.done():
                fut.set_result(None)

    async def _freed_by(self, end):
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self._freed.append(fut)
        try:
            await asyncio.wait_for(fut, end - loop.time())
        except asyncio.TimeoutError:
            return False  # `end` came first
        finally:
            if fut in self._freed:
                self._freed.remove(fut)
        return True

    def _cancel_timer(self, w):
        if w.timer is not None:
            w.timer.cancel()
            w.timer = None

    def _quiet(self, w):
        return w.state == "ready" and not (w.inflight or w.open or w.work or w.waiters)

    def _arm(self, w):
        self._cancel_timer(w)
        if (
            w.renew
            and w.state == "ready"
            and not (w.inflight or w.open or w.work or w.uninstalling)
        ):
            if not w.held:
                w.held = self._task(self._renew(w))
        elif self._quiet(w) and not w.lim.get("goes_on", w.lim["keepalive"]):
            w.timer = self.host.loop().call_later(w.lim["idle"], self._idle, w)

    def _idle(self, w):
        w.timer = None
        if self._quiet(w):
            w.timer = self._task(self._rest_unused(w))

    async def _rest_unused(self, w):
        looked = await self.places.look()
        if not looked or w.program is not None:  # resting would end one a person may still use
            if looked:
                number, _, began = w.program
                await self.processes.program_ended(number, began)
            w.timer = None
            self._arm(w)
        elif self._quiet(w):
            w.timer = None  # stopping cancels the timer, which is this task
            self._stopper(w, "idle")

    async def _renew(self, w):
        """It ran out of memory, and no call is open. Its program may be at work all the same, so it goes on then."""
        looked = await self.places.look()
        w.held = None
        if w.state == "ready" and not (w.open or w.work or w.uninstalling):
            w.renew = False
            if looked and w.program is None:
                return await self._start_again(w, self._stopper(w, "lru"))
            w.short = None
            self.memory.share(self._running())
            self._arm(w)
        self._pump(w)

    async def _boot_task(self, w):
        try:
            await self._boot(w)
        except asyncio.CancelledError:
            self._fail_waiters(w, self._stopped())
            await self._terminate(w)
            raise
        except MoreMemory:
            pass  # its callers keep waiting: _pump starts it again below, with more room
        except BackendError as e:
            self._fail_waiters(w, e)
        except Exception as e:
            self._fail_waiters(w, BackendError("start", "backend could not start: %s" % e))
            await self._terminate(w)
        finally:
            w.starting = w.renewing = False
            w.boot = None
            if w.proc is None:
                if w.state == "starting":
                    w.state = "stopped"
                self._old.discard(w)
                self.memory.share(self._running())  # what was set aside for it is free again
                self._wake()
        self._pump(w)

    def _running(self):
        return [
            x
            for x in list(self._ws.values()) + list(self._old)
            if x.proc is not None or x.state in ("starting", "ready", "hung", "stopping")
        ]

    def _ran_out(self, w, error):
        if not about_memory(error):
            return error
        if w.short is None:  # a process is counted once, however often it tells of its failure
            now = self.host.mono()
            self._prune(w, now)
            always = w.lim.get("old") and w.state == "ready"  # fy_old_backends makes the pauses
            w.short = self.memory.ran_out(w, error, 0 if always else len(w.grown))
            if always:
                w.short = MoreMemory("memory", w.short.message)
            more = isinstance(w.short, MoreMemory)
            if more:
                w.grown.append(now)
            if w.state == "ready" and w.proc is not None and not w.stopping:
                w.renew = True  # it may be half broken now, so it ends once nothing is running
                if more:
                    self._task(self.places.grow(w))
        said = w.short
        return type(said)(said.code, said.message, stage=error.stage, trace=error.trace)

    async def _start_again(self, w, stopper):
        epoch, more = w.epoch, isinstance(w.short, MoreMemory)
        await self._join(stopper)
        if more and w.state == "stopped" and not w.starting and not self._gone(w, epoch):
            w.starting = w.renewing = True
            w.boot = self._task(self._boot_task(w))

    async def _aborted(self, w, proc=None):
        if proc is not None:
            await self.processes.kill_now(proc)
        if w.state == "starting":
            w.state = "stopped"
        self._wake()
        return self._stopped()

    async def _alone(self, w):
        if not await self.gone(w.pid, w):
            raise BackendError(
                "busy", "The earlier copy of this plugin is still stopping. Try again shortly."
            )

    async def _boot(self, w):
        epoch, w.start = w.epoch, None
        self._gate(w)
        if not (w.dir / "backend.py").is_file():
            raise BackendError("no_backend", "module has no backend")
        dirs = self._paths(w.pid)
        await self._alone(w)
        split = self.old.start if self.old and w.lim.get("old") else None
        words = getattr(self.host, "backend_before", None) if split is None else None
        try:
            before = words(w.pid) if words else ()
            splits = self.splits if split is None else None
            if splits:
                splits.plan(w, before)
            await self.places.take(w, epoch)
            if self._gone(w, epoch):
                raise await self._aborted(w)
            self._gate(w)
            proc = await self.processes.launch(
                self.host.ROOT, w.pid, dirs.data, dirs.logs, before, split, splits and splits.start
            )
        except OSError as e:
            self._crashed(w, "could not start backend: %s" % e)
            raise BackendError("spawn", "could not start backend: %s" % e)
        if self._gone(w, epoch):
            raise await self._aborted(w, proc)
        w.split, w.brings = bool(splits) and splits.has(proc), 0
        w.proc, w.os_pid, w.stopping, w.why = proc, proc.pid, False, None
        w.open = w.told = 0
        w.note, w.short, w.renew = None, None, False
        self.memory.share(self._running())
        w.exited = asyncio.get_running_loop().create_future()
        reader = self._task(self._read(w, proc, dirs.logs))
        stderr = getattr(proc, "stderr", None)
        w.errors = ErrorLog(stderr, dirs.logs) if stderr is not None else None
        self._task(self._reap(w, proc, reader))

        def ask(message, timeout):
            return self._request(w, message, timeout)

        start = w.start = Start(self.host, w.pid, w.dir, w.meta, w.lim, dirs, ask)
        try:
            result = await start.run()
            w.limits_applied = result.get("limits_applied")
            w.limits_reason = result.get("limits_reason")
        except BackendError as error:
            e = self._ran_out(w, error)
            again = isinstance(e, MoreMemory)
            if w.proc is proc and not w.stopping:
                w.last_error = {"code": e.code, "message": e.message, "stage": e.stage}
                w.state = "starting" if again else "failed"
                await self._terminate(w)
            if await self._ended(w, proc):
                await start.undo()
            else:
                self._say(w, "did not end: its earlier settings are kept aside")
            raise e from None
        if self._gone(w, epoch) or w.proc is not proc or w.stopping:
            raise self._stopped()
        w.state = "ready"
        w.hears = tuple(name for name in result.get("hooks") or () if name.startswith("headset_"))
        if w.hears:
            self._hears_changed()
        self.memory.share(self._running())
        self._arm(w)

    async def _read(self, w, proc, logs):
        why = None
        for count in itertools.count(1):
            try:
                line = await read_line(proc, count)
            except (ValueError, asyncio.LimitOverrunError):
                why = "protocol violation: oversize line"
                break
            if not line.endswith(b"\n"):
                break
            try:
                most = w.lim.get("line_max", fy_proto.LINE_MAX)
                ok = self.talk.take(w, fy_proto.decode(line, most))
            except fy_proto.ProtocolError as e:
                ok, why = False, "protocol violation: %s" % e
            if not ok:
                why = why or "protocol violation: unknown message"
                break
        w.why = w.why or why
        if why is None:
            try:
                await asyncio.wait_for(proc.wait(), EXIT_WAIT)
            except asyncio.TimeoutError:
                w.why = w.why or "backend closed its output"
        if proc.returncode is None:
            await self.processes.kill(proc)
        self.processes.sweep(proc)
        await self.processes.end_programs(w.pid)
        if w.errors is not None:
            await w.errors.finish()
        await clear_temp(logs)
        self._down(w, proc)

    async def _reap(self, w, proc, reader):
        await self.processes.exited(proc)
        self.processes.sweep(proc)
        await asyncio.wait({reader}, timeout=EXIT_WAIT)
        if not reader.done():
            proc.stdout.feed_eof()

    async def _ended(self, w, proc):
        if w.proc is proc:
            await self._join(w.stopper)
        if w.proc is proc:
            await self._until_exit([w], END_WAIT)
        return w.proc is not proc

    async def _terminate(self, w):
        proc = w.proc
        if proc is None:
            return
        w.stopping = True
        await self.processes.kill(proc)
        await self._until_exit([w], EXIT_WAIT)

    def _stopper(self, w, reason):
        if w.stopper is None and w.proc is not None:
            w.cut_short = w.cut_short and w.state != "ready"
            w.stopping, w.state = True, "stopping"
            w.resting = reason in RESTING
            self._cancel_timer(w)
            w.stopper = self._task(self._stop_run(w, reason if reason in REASONS else "reload"))
        return w.stopper

    async def _stop_run(self, w, reason):
        proc = w.proc
        try:
            try:
                wait = UNLOAD_WAIT + w.lim.get("farewell", 0)
                await self._request(w, {"op": "unload", "reason": reason}, wait)
            except (asyncio.TimeoutError, BackendError):
                pass
            await self._until_exit([w], EXIT_WAIT)
            if w.proc is proc:
                await self.processes.kill(proc)
                await self._until_exit([w], EXIT_WAIT)
        finally:
            w.stopper = None

    def _crashed(self, w, message):
        now = self.host.mono()
        self._prune(w, now)
        w.crashes.append(now)
        w.crash_total += 1
        w.last_error = {"code": "crash", "message": message, "stage": None}
        w.state = "failed" if len(w.crashes) >= CRASH_MAX else "crashed"
        self._wake()
        self._say(w, message)

    def _down(self, w, proc):
        if w.proc is not proc:
            return
        self.processes.sweep(proc)
        w.cut_short = w.cut_short and w.state != "ready"
        if not w.starting:
            self._old.discard(w)
        w.proc = w.os_pid = None
        w.open = w.told = 0
        w.program = None
        message = w.why or "backend exited unexpectedly (code %s)" % proc.returncode
        crash = not w.stopping
        last = w.errors.tail.decode("utf-8", "replace") if crash and w.errors is not None else ""
        if proc.returncode == fy_proto.EXIT_MEMORY:
            last = "MemoryError"
        error = BackendError("exit", message)
        if about_memory(BackendError("exit", last)):
            error = self._ran_out(w, BackendError("exit", "MemoryError"))
        for fut in list(w.pending.values()):
            if not fut.done():
                fut.set_exception(error)
        w.pending.clear()
        for task in list(w.host_tasks):
            task.cancel()
        self._cancel_timer(w)
        if crash and isinstance(error, MoreMemory):
            w.state = "stopped"
            w.last_error = {"code": error.code, "message": error.message, "stage": None}
            self._say(w, error.message)
            if not w.starting:
                self._fail_waiters(w, error)
        elif crash:
            self._crashed(w, error.message)
            self._fail_waiters(w, error)
        elif w.state != "failed":
            w.state = "stopped"
        w.stopping, w.resting, w.deaf, w.why = False, False, False, None
        if w.hears:
            w.hears = ()
            self._hears_changed()
        if w.exited is not None and not w.exited.done():
            w.exited.set_result(None)
        self.memory.share(self._running())
        self._wake()
        self._pump(w)
        self.ended()
