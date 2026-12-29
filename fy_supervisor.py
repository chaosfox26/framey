import asyncio
import importlib
import inspect
import itertools
import math
import re
from pathlib import Path

import fy_proto
import fy_store
from fy_backend_events import EventHub
from fy_backend_process import ErrorLog, Processes, clear_temp, overloaded, read_line
from fy_backend_requests import Requests
from fy_backend_room import MoreMemory, Room, about_memory, at_work, title
from fy_backend_record import Record
from fy_backend_rules import LIMITS, BackendError, identity, limits
from fy_backend_start import Start

MAX_WORKERS = 3
DEFAULT_WORKERS = 3
QUEUE_MAX = 16
SLOT_WAIT = 5.0
PING_GRACE = 2.0
EXIT_WAIT = 1.0
UNLOAD_WAIT = 3.5
CRASH_WINDOW = 300.0
CRASH_MAX = 3
END_WAIT = 8.0
CALL_WAIT = 1.0  # for a call that is running when its plugin is reloaded
CHECK = "__ping__"  # framey.py calls this while its lock is held, so it never waits for room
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
        self._looked = False  # did the last look for programs succeed?
        self._renewing = {}  # plugin: the calls that wait for its new program
        self._seq = itertools.count(1)
        self._closed = self._runtime_warned = False
        self.memory = Room(host.log)
        try:
            self.old = importlib.import_module("fy_old_backends").Old(self)
        except Exception as e:
            self.old = None  # their plugins then run by the rules for new ones
            host.log("fy_old_backends unavailable:", e)
        self.requests = Requests(host, self._send, self._task, lambda w: self._ws.get(w.pid) is w)
        self.events = EventHub(getattr(host, "events_ready", None) or (lambda: None))

    def register(self, pid, plugin_dir, meta):
        if not isinstance(pid, str) or not PLUGIN_ID.match(pid):
            raise ValueError("bad plugin id")
        meta = meta if isinstance(meta, dict) else {}
        w = self._ws.get(pid) or self._ws.setdefault(pid, Record(pid))
        lim = limits(meta if self.old else dict(meta, _framey_1_0=False))
        w.dir, w.meta, w.lim = Path(plugin_dir), identity(meta), lim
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

    async def bring_up(self, w):
        """Start this backend, and wait until it runs, as a call would."""
        await self._acquire(w)
        self._release(w)

    def look(self, at=None):
        """Share memory again if one of these plugins made for 1.0 has grown. Without `at`: any. Gives how many run."""
        old = [w for w in self._running() if w.lim.get("old")]
        self.memory.look(old if at is None else at, self._running())
        return len(old)

    async def room_freed(self, wait):
        await self._freed_by(asyncio.get_running_loop().time() + wait)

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

    def stuck(self, pid):
        w = self._ws.get(pid)
        return w is not None and w.state == "hung"

    def status(self):
        return {
            pid: w.status(self.processes.memory(w.os_pid, bool(w.lim and w.lim.get("old"))))
            for pid, w in self._ws.items()
        }

    async def call(self, pid, method, arg, taker=None):
        """`taker(text)` takes the parts of a long answer from a plugin made for 1.0. The result is then None."""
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
        while True:
            if len(self._renewing.get(pid, ())) >= w.lim.get("waiting", QUEUE_MAX):
                raise BackendError("busy", "module busy; too many pending calls")
            await self._renewed(pid)
            w = self._get(pid)
            try:
                await self._acquire(w, check=method == CHECK)
                break
            except BackendError as e:
                if e.code not in ("stopped", "forgotten") or not w.replaced:
                    raise  # else it had not begun, so the new program can take it
        w.calls += 1
        try:
            if w.lim.get("old"):
                self.memory.lend(self._running())
            return await self._run(w, method, arg, taker)
        finally:
            self._release(w)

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

    def _cap(self):
        try:
            value = self.host.settings()["prefs"]["workers_max"]
        except (KeyError, TypeError, AttributeError):
            return DEFAULT_WORKERS
        return (
            value
            if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_WORKERS
            else DEFAULT_WORKERS
        )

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
        w.used, w.last_used = next(self._seq), self.host.now()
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
        return w.state == "ready" and not (w.inflight or w.open or w.waiters)

    def _arm(self, w):
        self._cancel_timer(w)
        if w.renew and w.state == "ready" and not (w.inflight or w.open or w.uninstalling):
            if not w.held:
                w.held = self._task(self._renew(w))
        elif self._quiet(w) and not w.lim["keepalive"]:
            w.timer = self.host.loop().call_later(w.lim["idle"], self._idle, w)

    def _idle(self, w):
        w.timer = None
        if self._quiet(w):
            w.timer = self._task(self._rest_unused(w))

    async def _rest_unused(self, w):
        looked = await self._look()
        if not looked or w.program is not None:  # resting would end one a person may still use
            if looked:
                number, _, began = w.program
                await self.processes.program_ended(number, began)
            w.timer = None
            self._arm(w)
        elif self._quiet(w):
            w.timer = None  # stopping cancels the timer, which is this task
            self._stopper(w, "idle")

    async def _look(self):  # for programs of their own; only when somebody may have to rest
        workers = {x.os_pid: x.pid for x in self._running() if x.os_pid is not None}
        try:
            found = await self.processes.programs(workers)
        except Exception as e:  # nobody rests then, and nobody waits for good because of it
            self.host.log("Framey could not look for programs of plugins: %s" % e)
            found = None
        self._looked = found is not None
        if found is not None:
            for x in self._running():
                x.program = found.get(x.pid)
        return self._looked

    async def _renew(self, w):
        """It ran out of memory, and no call is open. Its program may be at work all the same, so it goes on then."""
        looked = await self._look()
        w.held = None
        if w.state == "ready" and not (w.open or w.uninstalling):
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

    def _live(self):
        return sum(not x.lim.get("old") for x in self._running())

    def _victim(self, w, waited=False):
        """Never one with a call or a program that runs: that may be putting a person's files back."""
        if not self._looked:
            return None, None
        return self.memory.victim(
            [
                x
                for x in self._ws.values()
                if x is not w and self._quiet(x) and x.program is None and not x.lim.get("old")
            ],
            waited,
        )

    async def _rest(self, victim, w, waited=False):
        victim.note = "Rested to make room for %s." % title(w)
        stopper = self._stopper(victim, "lru")
        victim.cut_short = waited
        await self._join(stopper)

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
                    self._task(self._grow(w))
        said = w.short
        return type(said)(said.code, said.message, stage=error.stage, trace=error.trace)

    async def _start_again(self, w, stopper):
        epoch, more = w.epoch, isinstance(w.short, MoreMemory)
        await self._join(stopper)
        if more and w.state == "stopped" and not w.starting and not self._gone(w, epoch):
            w.starting = w.renewing = True
            w.boot = self._task(self._boot_task(w))

    async def _grow(self, w):
        await self._look()
        while w.state == "ready" and self.memory.refusal(self._running(), w):
            victim, _ = self._victim(w)
            if victim is None:
                break
            await self._rest(victim, w)
            await self._look()  # that took a moment, and the next one may have started a program
        self.memory.share(self._running())

    async def _room(self, w, epoch):
        evicted = []
        try:
            await self._make_room(w, epoch, evicted)
        finally:
            w.note = None
            for victim in evicted:
                victim.evicted = False
                self._pump(victim)

    async def _make_room(self, w, epoch, evicted):
        loop = asyncio.get_running_loop()
        end, looked = loop.time() + SLOT_WAIT, False
        while True:
            refusal = self.memory.refusal(self._running(), w)
            if refusal is None and (w.lim.get("old") or self._live() < self._cap()):
                was, w.state = w.state, "starting"
                self.memory.share(self._running())  # what it starts with is set aside from now on
                refusal = self.memory.refusal(self._running(), w)
                if refusal is None:
                    return
                w.state = was  # another has taken it at this very moment
                self.memory.share(self._running())
            if self._gone(w, epoch):
                raise self._stopped()
            if not looked:
                await self._look()
                looked = True
                continue
            waited = loop.time() >= end
            crowded = refusal is None  # memory is fine: only the number of plugins is in the way
            victim, why = self._victim(w, waited or crowded)
            if victim is not None:
                victim.evicted = True
                evicted.append(victim)
                await self._rest(victim, w, waited and not crowded)
                looked = False
                continue
            error, may_wait = refusal or (
                BackendError("busy_workers", "too many modules running; try again shortly"),
                True,
            )
            if why and may_wait:
                error = BackendError("memory", why)
            others = [x for x in self._running() if x is not w]
            error = BackendError(error.code, error.message + at_work(others))
            if (
                not may_wait
                or waited
                or not (w.renewing or any(x not in w.checks for x in w.waiters))
            ):
                raise error
            w.note = "Waiting for room. It starts by itself in a few seconds."
            looked = False
            await self._freed_by(end)

    async def _aborted(self, w, proc=None):
        if proc is not None:
            await self.processes.kill_now(proc)
        if w.state == "starting":
            w.state = "stopped"
        self._wake()
        return self._stopped()

    async def _alone(self, w):
        end = asyncio.get_running_loop().time() + END_WAIT
        while earlier := next((x for x in self._old if x.pid == w.pid and x is not w), None):
            left = end - asyncio.get_running_loop().time()
            ending = [x for x in (earlier.boot, earlier.exited) if x is not None and not x.done()]
            if left <= 0 or not ending:
                raise BackendError(
                    "busy", "The earlier copy of this plugin is still stopping. Try again shortly."
                )
            await asyncio.wait(ending, timeout=left, return_when=asyncio.FIRST_COMPLETED)

    async def _boot(self, w):
        epoch, w.start = w.epoch, None
        self._gate(w)
        if not (w.dir / "backend.py").is_file():
            raise BackendError("no_backend", "module has no backend")
        dirs = self._paths(w.pid)
        await self._alone(w)
        await self._room(w, epoch)
        if self._gone(w, epoch):
            raise await self._aborted(w)
        self._gate(w)
        try:
            split = self.old.start if self.old and w.lim.get("old") else None
            words = getattr(self.host, "backend_before", None)
            before = words(w.pid) if words and split is None else ()
            proc = await self.processes.launch(
                self.host.ROOT, w.pid, dirs.data, dirs.logs, before, split
            )
        except OSError as e:
            self._crashed(w, "could not start backend: %s" % e)
            raise BackendError("spawn", "could not start backend: %s" % e)
        if self._gone(w, epoch):
            raise await self._aborted(w, proc)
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
                self.host.log("[%s] did not end: its earlier settings are kept aside" % w.pid)
            raise e from None
        if self._gone(w, epoch) or w.proc is not proc or w.stopping:
            raise self._stopped()
        w.state = "ready"
        self.memory.share(self._running())
        self._arm(w)

    async def _request(self, w, msg, timeout, taker=None):
        if w.proc is None:
            raise BackendError("exit", "backend is not running")
        rid = msg["id"] = next(w.ids)
        fut = asyncio.get_running_loop().create_future()
        w.pending[rid] = fut
        if taker is not None:
            w.takers[rid] = taker
        try:
            if not self._send(w, msg):
                raise BackendError("exit", "backend is not running")
            done, _ = await asyncio.wait({fut}, timeout=timeout)
            if not done:
                raise asyncio.TimeoutError
            return fut.result()
        finally:
            w.pending.pop(rid, None)
            w.takers.pop(rid, None)
            if not fut.done():
                fut.cancel()

    def _send(self, w, msg):
        if w.proc is None or w.deaf:
            return False
        try:
            w.proc.stdin.write(fy_proto.encode(msg, w.lim.get("line_max", fy_proto.LINE_MAX)))
        except fy_proto.ProtocolError as e:
            raise BackendError("too_large", str(e))
        except Exception:
            return False
        if overloaded(w.proc, w.lim.get("line_max", 0)):
            w.deaf, w.why = True, "backend stopped reading its messages and was killed"
            self._task(self.processes.kill(w.proc))
        return True

    async def _run(self, w, method, arg, taker=None):
        limit = LIMITS["timeout"][0] if method == CHECK else w.lim["timeout"]
        proc = w.proc
        msg = {"op": "call", "method": method, "arg": arg}
        try:
            rep = await self._request(w, msg, limit, taker)
        except asyncio.CancelledError:
            if "id" in msg:
                self._hung(w, proc, msg["id"])
            raise
        except asyncio.TimeoutError:
            self._hung(w, proc, msg["id"])
            raise BackendError(
                "timeout", "backend call timed out after %g s; module not responding" % limit
            )
        if rep.get("ok"):
            return rep.get("result")
        e = rep.get("error") if isinstance(rep.get("error"), dict) else {}
        error = BackendError(
            str(e.get("code") or "exception"),
            e.get("message") or "backend error",
            stage=e.get("stage"),
            trace=e.get("trace"),
        )
        raise self.memory.call_ran_out(w, error) if w.lim.get("old") else self._ran_out(w, error)

    def _hung(self, w, proc, rid):
        if w.proc is not proc or w.stopping:
            return
        self._send(w, {"op": "cancel", "id": next(w.ids), "target": rid})
        if w.state == "ready":
            w.state = "hung"
            self._task(self._health(w, proc))

    async def _health(self, w, proc):
        try:
            await self._request(w, {"op": "ping"}, PING_GRACE)
            alive = True
        except (asyncio.TimeoutError, BackendError):
            alive = False
        if w.proc is not proc or w.stopping:
            return
        if alive:
            w.state = "ready"
            self._arm(w)
            self._pump(w)
        else:
            w.why = "backend stopped responding and was killed"
            await self.processes.kill(proc)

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
                ok = self._dispatch(w, fy_proto.decode(line, most))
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

    def _dispatch(self, w, m):
        rid = m.get("re")
        if isinstance(rid, int) and not isinstance(rid, bool):
            fut = w.pending.get(rid)
            if fut is not None and not fut.done():
                fut.set_result(m)
            elif rid == 0 and isinstance(m.get("error"), dict):
                w.why = str(m["error"].get("message"))[:300]
            return True
        if m.get("ev") == "emit":
            if self._ws.get(w.pid) is w and not self._closed:
                self.events.put(w.pid, m.get("name"), m.get("payload"), m.get("dropped", 0))
            return True
        if m.get("ev") in ("busy", "jobs"):
            count = m.get("count")
            count = count if type(count) is int and count > 0 else 0
            if m["ev"] == "jobs":
                w.told = count
                return True
            w.open = count
            if not w.open:
                self._arm(w)
                self._wake()
            return True
        if "host" in m:
            self.requests.take(w, m)
            return True
        return False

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
        self.host.log("[%s] %s" % (w.pid, message))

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
            self.host.log("[%s] %s" % (w.pid, error.message))
            if not w.starting:
                self._fail_waiters(w, error)
        elif crash:
            self._crashed(w, error.message)
            self._fail_waiters(w, error)
        elif w.state != "failed":
            w.state = "stopped"
        w.stopping, w.resting, w.deaf, w.why = False, False, False, None
        if w.exited is not None and not w.exited.done():
            w.exited.set_result(None)
        self.memory.share(self._running())
        self._wake()
        self._pump(w)
