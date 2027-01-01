import asyncio
import collections
import functools
import importlib
import importlib.util
import inspect
import itertools
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import threading
import time
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))

try:
    import fy_proto
except ImportError:
    sys.path.insert(0, HERE)
    import fy_proto

    sys.path.remove(HERE)

PR_SET_PDEATHSIG = 1
PR_SET_NO_NEW_PRIVS = 38
EMIT_RATE = 100  # Events a second. What comes faster waits.
EMIT_BYTES = 1 << 20  # The same for their size, so that large ones do not come all at once.
WAIT_MAX, WAIT_BYTES = 500, 2 << 20  # How many may wait. Only then is one refused.
DROP_MAX = (1 << 31) - 1
OOM_SCORE = "/proc/self/oom_score_adj"
OOM_FIRST = 500  # Linux ends a plugin, or a program it started, before it ends Framey
CALLS_MAX = 32
TRACE_MAX = 8192
PLUGIN_ID = re.compile(r"[a-z0-9_-]{1,32}\Z")
HEADSET = ("headset_sleeps", "headset_wakes", "headset_power", "headset_network")
HOOKS = ("call", "startup", "unload", "migrate", "uninstall", *HEADSET)
OPS = ("startup", "migrate", "call", "uninstall", "unload", "headset")
DIR_KEYS = ("config", "data", "runtime", "logs")


class Fail(Exception):
    def __init__(self, err):
        super().__init__(err.get("message"))
        self.err = err


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class Box(dict):
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            raise AttributeError(key)


def failure(code, message, stage=None, trace=None):
    extra = {}
    if stage is not None:
        extra["stage"] = stage
    if trace is not None:
        extra["trace"] = trace
    return Fail(fy_proto.error(code, message, **extra))


def report(trace):
    if len(trace) > TRACE_MAX:
        half = TRACE_MAX // 2
        trace = trace[:half] + "\n... shortened ...\n" + trace[-half:]
    try:
        print(trace.rstrip("\n"), file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass


def describe(exc, stage=None):
    trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    report(trace)
    return fy_proto.error(
        "exception",
        str(exc) or type(exc).__name__,
        **({"stage": stage} if stage else {}),
        trace=trace[-600:],
    )


def bad_result(result):
    kind = type(result).__name__
    return failure("bad_result", "result of type %s is not JSON serialisable" % kind)


def fitting(result):
    """The result, if it can be sent to a page."""
    try:
        size = len(fy_proto.dumps(result))
    except fy_proto.ProtocolError:
        raise bad_result(result)
    if size > fy_proto.PAYLOAD_MAX:
        raise failure("too_large", "result is %d bytes; limit is %d" % (size, fy_proto.PAYLOAD_MAX))
    return result


def takes_arg(func):
    try:
        params = inspect.signature(func).parameters.values()
    except (TypeError, ValueError):
        return True
    kinds = (
        inspect.Parameter.POSITIONAL_ONLY,
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
        inspect.Parameter.VAR_POSITIONAL,
    )
    return any(p.kind in kinds for p in params)


async def invoke(func, *args):
    if args and not takes_arg(func):
        args = ()
    result = func(*args)
    return await result if inspect.isawaitable(result) else result


def clamp(value, default, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return default
    return min(max(value, low), high)


def vmdata_bytes():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmData:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def limit_data(megabytes):
    """This process may grow by `megabytes`, until Framey sets another limit. Its programs have none: see `Unlimited`."""
    try:
        import resource
    except ImportError:
        return False, "unsupported platform"
    used = vmdata_bytes()
    if used is None:
        return False, "VmData unreadable"
    limit = used + (int(megabytes) << 20)
    try:
        share, most = resource.getrlimit(resource.RLIMIT_DATA)  # Framey may have set less already
        share = limit if share == resource.RLIM_INFINITY else min(share, limit)
        resource.setrlimit(resource.RLIMIT_DATA, (share, most))
    except (OSError, ValueError, AttributeError) as e:
        return False, str(e)
    return True, None


class Unlimited:
    """While a plugin starts a program, the plugin's own limit rests, because a program would inherit it.

    Linux still holds Framey, its plugins and their programs together to the limits of the service. If that is not
    enough, it ends a program before any plugin: a program inherits the score that says so, too.
    """

    def __init__(self):
        self.lock, self.starts, self.own, self.score = threading.Lock(), 0, None, None

    def __enter__(self):
        import resource

        with self.lock:
            if not self.starts:
                self.score = oom_score(1000)
            self.starts += 1
            _, most = resource.getrlimit(resource.RLIMIT_DATA)  # `most` never changes.
            before, _ = resource.prlimit(0, resource.RLIMIT_DATA, (most, most))
            if before != most:  # Framey may have set another one since an earlier start began.
                self.own = before

    def __exit__(self, *_):
        import resource

        with self.lock:
            self.starts -= 1
            if self.starts:
                return
            if self.own is not None:
                _, most = resource.getrlimit(resource.RLIMIT_DATA)
                before, _ = resource.prlimit(0, resource.RLIMIT_DATA, (self.own, most))
                if before != most:  # Framey set another one meanwhile, and that one counts.
                    resource.setrlimit(resource.RLIMIT_DATA, (before, most))
            self.own = None
            oom_score(self.score)

    def around(self, start):
        @functools.wraps(start)
        def started(*args, **kwargs):
            with self:
                return start(*args, **kwargs)

        return started

    def everywhere(self):
        """Python's ways to start a program. `os.popen`, `os.system` below and asyncio use the first."""
        if importlib.util.find_spec("resource") is None:
            return
        subprocess.Popen.__init__ = self.around(subprocess.Popen.__init__)
        os.system = system
        for place, name in (
            (os, "posix_spawn"),
            (os, "posix_spawnp"),
            (sys.modules.get("_posixsubprocess"), "fork_exec"),  # multiprocessing uses this one
        ):
            if hasattr(place, name):
                setattr(place, name, self.around(getattr(place, name)))
        if hasattr(os, "register_at_fork"):
            os.register_at_fork(
                before=self.__enter__,
                after_in_parent=self.__exit__,
                after_in_child=self.__init__,  # Another thread may have held the lock.
            )


def system(command):
    """`os.system`, but the plugin's own limit rests only until the command has started, not until it has ended."""
    try:
        code = subprocess.Popen(command, shell=True, close_fds=False, restore_signals=False).wait()
    except OSError:
        return -1
    return -code if code < 0 else code << 8


def oom_score(new=None, more=0):
    """What it was. The higher, up to 1000, the sooner Linux ends this process when memory is full."""
    try:
        with open(OOM_SCORE, "r+") as f:
            old = int(f.read())
            if new is not None or more:
                f.seek(0)
                f.write(str(min(1000, (old if new is None else new) + more)))
            return old
    except (OSError, ValueError, MemoryError):
        return None


def limit_boot():
    try:
        import resource
    except ImportError:
        return
    for name, value, fixed in (("RLIMIT_CORE", 0, True), ("RLIMIT_NOFILE", 1024, False)):
        try:
            kind = getattr(resource, name)
            most = value if fixed else resource.getrlimit(kind)[1]
            soft = value if most == resource.RLIM_INFINITY else min(value, most)
            resource.setrlimit(kind, (soft, most))
        except (ValueError, OSError, AttributeError):
            pass


def privileges():
    if not sys.platform.startswith("linux"):
        return True, None
    try:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        arg = ctypes.c_ulong
        parent = os.getppid()
        if libc.prctl(PR_SET_PDEATHSIG, arg(int(signal.SIGKILL)), arg(0), arg(0), arg(0)) != 0:
            print(
                "framey worker: parent-death signal unavailable: %s"
                % os.strerror(ctypes.get_errno()),
                file=sys.stderr,
            )
        elif os.getppid() != parent:
            leave(0)
        if libc.prctl(PR_SET_NO_NEW_PRIVS, arg(1), arg(0), arg(0), arg(0)) != 0:
            return False, "no_new_privs unavailable: %s" % os.strerror(ctypes.get_errno())
    except Exception as e:
        return False, "no_new_privs unavailable: %s" % e
    return True, None


def optional(name):
    sys.path.insert(0, HERE)
    try:
        return importlib.import_module(name)
    except Exception:
        return None
    finally:
        if HERE in sys.path:
            sys.path.remove(HERE)


def leave(code):
    os._exit(code)


class Rpc:
    Stopped = type("Stopped", (asyncio.CancelledError,), {})  # Comes out of `progress` in a `def`.

    def __init__(self, worker):
        self.worker = worker

    def emit(self, name, payload=None):
        return self.worker.emit(name, payload)

    async def emit_in_turn(self, name, payload=None):
        return await self.worker.outbox.put_in_turn(name, payload)

    def event_dropped(self, count=1):
        self.worker.event_dropped(count)

    def later(self, seconds, act):
        """Runs `act` on the worker's loop. May be called from any thread."""
        loop = self.worker.loop
        loop.call_soon_threadsafe(loop.call_later, seconds, act)

    async def host(self, op, arg=None):
        return await self.worker.host(op, arg)

    def busy(self, count):
        self.worker.write({"ev": "busy", "count": count})

    def jobs(self, count):
        self.worker.write({"ev": "jobs", "count": count})

    def programs(self):
        self.worker.write({"ev": "programs"})

    def progress(self, part, text):
        """What a function that the page runs has to say. False outside of one."""
        runs = self.worker.runs
        return runs.progress(part, text) if runs else False


class Outbox:
    """Sends events to Framey in order, not all at once. `write(data)` sends one line, `lock` guards that and this."""

    def __init__(self, loop, lock, write):
        self.loop, self.lock, self.write = loop, lock, write
        self.queue, self.size = collections.deque(), 0
        self.window, self.count, self.bytes = 0.0, 0, 0
        self.dropped = 0
        self.timed = False
        self.asking = collections.deque()  # (event, future), waiting for a place.

    def put(self, name, payload):
        """False if this event was refused. The next one that is sent says how many were."""
        data = self._line(name, payload)
        return data is not None and self._put(data)

    async def put_in_turn(self, name, payload):
        """The same for who can wait: while the queue is full, this waits for a place in it."""
        data = self._line(name, payload)
        if data is None:
            return False
        with self.lock:
            full = self.asking or not self._fits(len(data))
            wait = full and self.timed and len(self.asking) < WAIT_MAX
            if wait and asyncio.get_running_loop() is self.loop:
                place = self.loop.create_future()
                self.asking.append((data, place))
            else:
                place = None
        return self._put(data) if place is None else await place

    def lost(self, count=1):
        with self.lock:
            self.dropped = min(DROP_MAX, self.dropped + count)

    def flush(self):
        """Send all that still waits, now."""
        with self.lock:
            while self.queue:
                if not self._send(self._next()):
                    return
                self._let_in()

    def _line(self, name, payload):
        if fy_proto.event_ok(name, payload):
            return fy_proto.encode({"ev": "emit", "name": name, "payload": payload})
        self.lost()
        return None

    def _put(self, data):
        with self.lock:
            if not self.queue and self._turn(len(data)):
                return self._send(data)
            if self.loop is None or not self._fits(len(data)):
                self.dropped = min(DROP_MAX, self.dropped + 1)
                return False
            self._add(data)
            first, self.timed = not self.timed, True
        if first:
            try:
                self.loop.call_soon_threadsafe(self._later)
            except RuntimeError:
                pass  # The worker is ending.
        return True

    def _fits(self, size):
        return not self.queue or len(self.queue) < WAIT_MAX and self.size + size <= WAIT_BYTES

    def _turn(self, size):
        now = time.monotonic()
        if now - self.window >= 1.0:
            self.window, self.count, self.bytes = now, 0, 0
        if self.count and (self.count >= EMIT_RATE or self.bytes + size > EMIT_BYTES):
            return False
        self.count += 1
        self.bytes += size
        return True

    def _add(self, data):
        self.queue.append(data)
        self.size += len(data)

    def _next(self):
        data = self.queue.popleft()
        self.size -= len(data)
        return data

    def _send(self, data):
        if self.dropped:
            data = data[:-2] + b',"dropped":%d}\n' % self.dropped
        if not self.write(data):
            return False
        self.dropped = 0
        return True

    def _later(self):
        self.loop.call_later(max(0.01, self.window + 1.0 - time.monotonic()), self._drain)

    def _drain(self):
        with self.lock:
            while self.queue and self._turn(len(self.queue[0])):
                self._send(self._next())
                self._let_in()
            self.timed = bool(self.queue)
            if self.timed:
                self._later()

    def _let_in(self):
        while self.asking and self._fits(len(self.asking[0][0])):
            data, place = self.asking.popleft()
            if not place.done():
                self._add(data)
                place.set_result(True)


class Worker:
    line_max = fy_proto.LINE_MAX
    gives_back = True

    def __init__(self, loop, out, sdk_module=None, store_module=None):
        self.loop, self.out = loop, out
        self.sdk_module, self.store_module = sdk_module, store_module
        self.lock = threading.Lock()
        self.outbox = Outbox(loop, self.lock, lambda data: self.write_data(data))
        self.tasks, self.calls, self.waiting = set(), {}, {}
        self.cancelled, self.hook_tasks = set(), set()
        self.lifecycle = None
        self.closing = False
        self.limits_configured = False
        self.host_ids = itertools.count(1)
        self.inited = self.ready = self.migrated = self.limits_applied = False
        self.limits_reason = "startup incomplete"
        self.mod = self.sdk = self.plugin = self.key = None
        self.startup_timeout = 10.0
        self.runtime = self.dirs = self.reader = self.runs = None

    def write(self, obj):
        data = fy_proto.encode(obj, self.line_max)
        with self.lock:
            return self.write_data(data)

    def write_data(self, data):
        try:
            view = memoryview(data)
            while view:
                written = os.write(self.out, view)
                if written <= 0:
                    leave(0)
                    return False
                view = view[written:]
        except OSError:
            leave(0)
            return False
        return True

    def reply(self, rid, result=None, err=None):
        msg = {"re": rid, "ok": err is None}
        msg["error" if err else "result"] = err or result
        try:
            self.write(msg)
        except fy_proto.ProtocolError:
            self.write(
                {"re": rid, "ok": False, "error": fy_proto.error("too_large", "reply too large")}
            )
        except MemoryError:
            self.short_of_memory(rid)

    def short_of_memory(self, rid):
        """Each call has to end. If even this takes too much, or nobody knows which call it is, the backend starts again."""
        try:
            if rid is not None:
                error = fy_proto.error("exception", "MemoryError")
                return self.write({"re": rid, "ok": False, "error": error})
        except MemoryError:
            pass
        leave(fy_proto.EXIT_MEMORY)

    def term(self):
        if self.closing:
            return
        self.on_line(b'{"op":"unload","reason":"shutdown","id":0}\n')

    def die(self, code, message):
        try:
            self.write({"re": 0, "ok": False, "error": fy_proto.error(code, message)})
        finally:
            leave(3)

    def emit(self, name, payload=None):
        return self.outbox.put(name, payload)

    def event_dropped(self, count=1):
        if type(count) is int and count > 0:
            self.outbox.lost(count)

    async def host(self, op, arg):
        hid = next(self.host_ids)
        fut = self.loop.create_future()
        self.waiting[hid] = fut
        try:
            try:
                self.write({"host": op, "id": hid, "arg": arg})
            except fy_proto.ProtocolError as e:
                raise RpcError("too_large", str(e))
            return await fut
        finally:
            self.waiting.pop(hid, None)

    def host_reply(self, m):
        hid = m.get("id")
        fut = self.waiting.get(hid) if type(hid) is int else None
        if fut is None or fut.done():
            return
        if m.get("ok"):
            fut.set_result(m.get("result"))
        else:
            e = m.get("error") if isinstance(m.get("error"), dict) else {}
            fut.set_exception(
                RpcError(
                    str(e.get("code") or "error"), str(e.get("message") or "host call failed")[:300]
                )
            )

    def on_line(self, line):
        try:
            m = fy_proto.decode(line, self.line_max)
        except fy_proto.ProtocolError as e:
            return self.die("too_large" if "large" in str(e) else "exception", str(e))
        except MemoryError:  # Framey writes the number of a call last.
            number = re.search(rb'"id":(\d+)\}\s*\Z', line[-40:])
            return self.short_of_memory(int(number[1]) if number else None)
        op, rid = m.get("op"), m.get("id")
        if not isinstance(rid, int) or isinstance(rid, bool):
            rid = 0
        if op == "host_reply":
            return self.host_reply(m)
        if op == "ping":
            return self.reply(rid, {"pong": True})
        if op == "cancel":
            target = m.get("target")
            task = self.calls.get(target) if type(target) is int else None
            cancelled = bool(task and task not in self.cancelled and task.cancel())
            if cancelled:
                self.cancelled.add(task)
            return self.reply(rid, {"cancelled": cancelled})
        if op == "stop":
            return self.reply(rid, bool(self.runs and self.runs.stop(m.get("target"))))
        if op not in OPS and op != "run":
            return self.reply(rid, err=fy_proto.error("exception", "unknown op"))
        if self.closing:
            return self.reply(rid, err=fy_proto.error("not_ready", "backend is stopping"))
        if op == "run":
            part = optional("fy_worker_run")
            if part:
                return part.run(self, sys.modules[__name__], rid, m)
            missing = "a part of Framey is missing: fy_worker_run"
            return self.reply(rid, err=fy_proto.error("unavailable", missing))
        if op == "call":
            if rid in self.calls or len(self.calls) >= CALLS_MAX:
                return self.reply(
                    rid,
                    err=fy_proto.error(
                        "busy",
                        "too many calls running"
                        if rid not in self.calls
                        else "call id already running",
                    ),
                )
        elif op == "unload":
            self.closing = True
            self.ready = False
        elif op != "headset" and (self.lifecycle is not None or self.hook_tasks):
            return self.reply(
                rid, err=fy_proto.error("busy", "backend lifecycle operation is running", stage=op)
            )
        task = self.loop.create_task(self.run(rid, getattr(self, "op_" + op), m))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        if op == "call":
            self.calls[rid] = task

            def call_done(done, r=rid):
                if self.calls.get(r) is done:
                    self.calls.pop(r, None)
                self.cancelled.discard(done)

            task.add_done_callback(call_done)
        elif op not in ("unload", "headset"):
            self.lifecycle = task

            def lifecycle_done(done):
                if self.lifecycle is done:
                    self.lifecycle = None

            task.add_done_callback(lifecycle_done)

    async def run(self, rid, operation, message):
        err = None
        result = None
        try:
            result = await operation(rid, message)
        except asyncio.CancelledError:
            return
        except Fail as f:
            err = f.err
        except Exception as e:
            try:
                err = describe(e)
            except MemoryError:
                err = fy_proto.error("exception", "MemoryError")
        if self.lifecycle is asyncio.current_task():
            self.lifecycle = None  # before the reply: Framey may send the next step at once
        if asyncio.current_task() not in self.cancelled:
            self.reply(rid, result, err)

    def init(self, m):
        if self.inited:
            return
        try:
            plugin, file, d = m["plugin"], m["file"], m["dirs"]
            if (
                not isinstance(plugin, str)
                or not PLUGIN_ID.match(plugin)
                or not isinstance(file, str)
            ):
                raise ValueError("bad startup message")
            limits = m.get("limits") if isinstance(m.get("limits"), dict) else {}
            self.startup_timeout = clamp(limits.get("startup_timeout"), 10.0, 1.0, 60.0)
            paths = {
                k: None if k == "runtime" and d[k] is None else pathlib.Path(d[k]) for k in DIR_KEYS
            }
            if not self.limits_configured:
                self.limits_applied, self.limits_reason = limit_data(
                    clamp(limits.get("memory_mb"), 32, 16, 64)
                )
                self.limits_configured = True
            store = self.store_module
            self.dirs = (
                store.Dirs(**paths) if store is not None and hasattr(store, "Dirs") else Box(paths)
            )
            meta = Box(m.get("meta") if isinstance(m.get("meta"), dict) else {})
            self.runtime = Box(m.get("runtime") if isinstance(m.get("runtime"), dict) else {})
            self.runtime.update(
                plugin=plugin, version=meta.get("version"), plugin_dir=pathlib.Path(file).parent
            )
            descriptor = self.runtime.get("decky_runtime")
            managed = "decky_compat" in meta or meta.get("_framey_decky_managed") is True
            if descriptor is not None or managed:
                validate = getattr(self.sdk_module, "validate_decky_runtime_descriptor", None)
                if not callable(validate):
                    raise ValueError("Optional runtime validation is unavailable")
                validate(descriptor)
            self.plugin, self.key = plugin, "fy_" + plugin
            if self.sdk_module is not None:
                self.sdk = self.sdk_module.build(plugin, meta, self.dirs, self.runtime, Rpc(self))
                sys.modules["framey_api"] = self.sdk
            self.mod = self.load(file)
        except (Exception, SystemExit) as e:
            raise Fail(describe(e, "import"))
        self.inited = True

    def load(self, file):
        spec = importlib.util.spec_from_file_location(self.key, file)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[self.key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(self.key, None)
            raise
        return mod

    def context(self, **extra):
        sdk = self.sdk
        values = dict(
            plugin=self.plugin,
            runtime=getattr(sdk, "runtime", self.runtime),
            dirs=getattr(sdk, "dirs", self.dirs),
            settings=getattr(sdk, "settings", None),
            log=getattr(sdk, "log", None),
            from_version=None,
            to_version=None,
            data_from=None,
            data_to=None,
            purge=False,
            reason=None,
        )
        values.update(extra)
        return types.SimpleNamespace(**values)

    async def hook(self, name, arg, limit, stage):
        func = getattr(self.mod, name, None)
        if not callable(func):
            return False

        async def checked():
            try:
                return await invoke(func, arg)
            except (Exception, SystemExit) as e:
                raise Fail(describe(e, stage))

        task = self.loop.create_task(checked())
        self.tasks.add(task)
        self.hook_tasks.add(task)

        def hook_done(done):
            self.tasks.discard(done)
            self.hook_tasks.discard(done)
            if not done.cancelled():
                done.exception()

        task.add_done_callback(hook_done)
        try:
            done, _ = await asyncio.wait((task,), timeout=limit)
            if not done:
                task.cancel()
                raise failure("timeout", "%s hook timed out after %g s" % (name, limit), stage)
            task.result()
        except asyncio.CancelledError:
            task.cancel()
            raise
        return True

    async def op_startup(self, rid, m):
        if self.ready:
            raise failure("stage", "already started", "startup")
        self.init(m)
        await self.hook("startup", self.context(), self.startup_timeout, "startup")
        self.ready = True
        if self.gives_back and (spare := optional("fy_give_back")):
            spare.give_back()  # What reading and compiling the plugin took.
        hooks = [n for n in HOOKS if callable(getattr(self.mod, n, None))]
        return {
            "hooks": hooks,
            "migrated": self.migrated,
            "limits_applied": self.limits_applied,
            "limits_reason": self.limits_reason,
        }

    async def op_migrate(self, rid, m):
        if self.ready:
            raise failure("stage", "backend already started", "migrate")
        self.init(m)
        ctx = self.context(
            from_version=m.get("from_version"),
            to_version=m.get("to_version"),
            data_from=m.get("data_from"),
            data_to=m.get("data_to"),
        )
        ran = await self.hook("migrate", ctx, self.startup_timeout, "migrate")
        self.migrated = self.migrated or ran
        return {"migrated": ran}

    async def op_uninstall(self, rid, m):
        if not self.inited:
            raise failure("not_ready", "backend is not started")
        ran = await self.hook(
            "uninstall", self.context(purge=bool(m.get("purge"))), 10.0, "uninstall"
        )
        return {"ran": ran}

    async def op_call(self, rid, m):
        if not self.ready:
            raise failure("not_ready", "backend is not started")
        func = getattr(self.mod, "call", None)
        if not callable(func):
            raise failure("exception", "backend has no call()")
        try:
            result = func(m.get("method"), m.get("arg"))
            if inspect.isawaitable(result):
                result = await result
        except asyncio.CancelledError:
            raise
        except SystemExit:
            raise failure("exit", "backend called exit")
        except Exception as e:
            raise Fail(describe(e))
        try:
            return await self.deliver(rid, result)
        except fy_proto.ProtocolError:
            raise bad_result(result)

    async def op_headset(self, rid, m):
        """News of the headset for a function that the plugin has for it. True when it has heard it and is done."""
        name = m.get("hook")
        func = getattr(self.mod, name, None) if self.ready and name in HEADSET else None
        if not callable(func):
            return False
        try:
            await asyncio.wait_for(invoke(func, m.get("arg")), clamp(m.get("limit"), 1, 0.1, 60))
        except asyncio.TimeoutError:
            raise failure("timeout", "%s took too long" % name, "headset")
        except SystemExit:
            raise failure("exit", "%s called exit" % name, "headset")
        except Exception as e:
            raise Fail(describe(e, "headset"))
        return True

    async def deliver(self, rid, result):
        """What to answer to this call."""
        return fitting(result)

    async def op_unload(self, rid, m):
        self.closing = True
        self.ready = False
        reason = m.get("reason") if isinstance(m.get("reason"), str) else "reload"
        err = None
        began = self.loop.time()
        if self.runs:
            await self.runs.end(1.0)  # Before `unload`, which may take away what they use.
        others = [t for t in self.tasks if t is not asyncio.current_task()]
        self.cancelled.update(self.calls.values())
        for task in others:
            task.cancel()
        for fut in tuple(self.waiting.values()):
            fut.cancel()
        self.waiting.clear()
        if self.inited:
            try:
                await self.hook("unload", reason, 3.0 - (self.loop.time() - began), "unload")
            except Fail as f:
                err = f.err
        others = [t for t in self.tasks if t is not asyncio.current_task() and not t.done()]
        for task in others:
            task.cancel()
        if others:
            await asyncio.wait(others, timeout=1.0)
        for fut in tuple(self.waiting.values()):
            fut.cancel()
        self.waiting.clear()
        self.outbox.flush()
        close = getattr(getattr(self.sdk, "log", None), "close", None)
        for last in (getattr(self.sdk, "_last_words", None), close):
            if callable(last):
                try:
                    last()
                except Exception:
                    pass
        self.reply(rid, {"unloaded": True}, err)
        leave(0)

    def pack(self, line):
        """In the thread that reads, so that the plugin's own work goes on meanwhile."""
        spare = optional("fy_give_back")
        self.reply(fy_proto.decode(line)["id"], bool(spare and spare.pack()))

    def read(self, fd):
        stream = os.fdopen(fd, "rb")
        try:
            while True:
                line = stream.readline(self.line_max + 2)
                if not line:
                    break
                if not line.endswith(b"\n"):
                    if len(line) >= self.line_max + 2:
                        self.die("too_large", "line too large")
                    break
                if line.startswith(b'{"op":"pack",'):
                    self.pack(line)
                    continue
                try:
                    self.loop.call_soon_threadsafe(self.on_line, line)
                except RuntimeError:
                    return
        except OSError:
            pass
        except MemoryError:
            leave(fy_proto.EXIT_MEMORY)
        finally:
            stream.close()
        try:
            self.loop.call_soon_threadsafe(self.term)
        except RuntimeError:
            leave(0)


def settle(text):
    """This process was split off for a plugin of today. It gets the surroundings that a program of its own has."""
    env, folder = json.loads(text)
    os.environ.clear()
    os.environ.update(env)
    os.chdir(folder)
    while HERE in sys.path:
        sys.path.remove(HERE)


def main(kind=Worker, limit=limit_boot, guard=None):
    """guard() makes sure that nobody gains rights. Only a plugin that has them all already brings another one."""
    if split := os.environ.get(fy_proto.SPLIT):
        settle(split)
        kind, limit = Worker, limit_boot
    rfd, wfd = os.dup(0), os.dup(1)
    nul = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nul, 0)
    os.close(nul)
    os.dup2(2, 1)
    if os.name == "nt":
        import msvcrt

        for fd in (rfd, wfd):
            msvcrt.setmode(fd, os.O_BINARY)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except Exception:
            pass
    if hasattr(os, "nice"):
        try:
            os.nice(max(0, 19 - os.nice(0)))
        except OSError:
            pass
    limit()
    Unlimited().everywhere()
    oom_score(more=OOM_FIRST)
    safe, reason = (guard or privileges)()
    if not safe:
        worker = kind(None, wfd)
        worker.reply(0, err=fy_proto.error("exception", reason, stage="import"))
        leave(3)
        return
    sdk_module, store_module = optional("fy_sdk"), optional("fy_store")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    worker = kind(loop, wfd, sdk_module, store_module)
    try:
        loop.add_signal_handler(signal.SIGTERM, worker.term)
    except (NotImplementedError, RuntimeError, ValueError):
        pass
    try:
        threading.stack_size(262144)
    except (ValueError, RuntimeError):
        pass
    worker.reader = threading.Thread(target=worker.read, args=(rfd,), daemon=True)
    worker.reader.start()
    try:
        threading.stack_size(1 << 20)  # the usual 8 MB each would use up a plugin's memory
    except (ValueError, RuntimeError):
        pass
    try:
        loop.run_forever()
    except MemoryError as e:
        try:
            describe(e)
        finally:
            leave(fy_proto.EXIT_MEMORY)


if __name__ == "__main__":
    main()
