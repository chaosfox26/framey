"""The program that plugins' backends are split off from, and what Framey 1.0 gave those that were made for it.

It loads what most backends need and then waits. For each backend it splits in two, so all of them share that memory and
each one is still a process of its own. A helper in between ends at once, which makes the backend a child of Framey
itself: fy_backend_ready has asked Linux for that. So a backend does not need this program any more once it runs.
"""

import asyncio
import ctypes
import gc
import importlib
import inspect
import json
import os
import pathlib
import re
import socket
import sys
import threading
import time
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fy_old_plugins  # noqa: E402
import fy_proto  # noqa: E402
import fy_worker  # noqa: E402

for name in ("fy_sdk", "fy_store"):
    fy_worker.optional(name)
sys.path.remove(HERE)
# What the known backends load. Loaded here it is in memory once, and not once for each of them.
SHARED = (
    "base64 ctypes dataclasses datetime glob hashlib http.client logging math random shutil socket ssl struct "
    "subprocess tempfile urllib.error urllib.parse urllib.request"
).split()
ADOPTED_WAIT = 5.0
PR_SET_THP_DISABLE = 41
M_ARENA_MAX = -8
OOM_BEFORE_FRAMEY = (
    250  # Linux ends this program before Framey, and every backend before this program.
)


JSON = json.JSONEncoder(separators=(",", ":"))  # NaN and Infinity too, as in 1.0.


def long(value, depth=4):
    """Is there surely much text in this? It is asked first, because writing all of it out takes its size once more."""
    held, look = 0, [value]
    for _ in range(depth):
        inside = []
        for x in look:
            if isinstance(x, str):
                held += len(x)
            elif isinstance(x, dict):
                inside.extend(x.values())
            elif isinstance(x, (list, tuple)):
                inside.extend(x)
        look = inside
    return held > fy_proto.PAYLOAD_MAX


def written(value):
    """The value as JSON. A long text in it comes in slices, or writing it would take its size once more."""
    if not long(value) or isinstance(value, dict) and not all(isinstance(k, str) for k in value):
        yield JSON.encode(value)
    elif isinstance(value, str):
        yield '"'
        for at in range(0, len(value), fy_old_plugins.PART):
            yield JSON.encode(value[at : at + fy_old_plugins.PART])[1:-1]
        yield '"'
    else:
        named = isinstance(value, dict)
        yield "{" if named else "["
        for number, item in enumerate(value):
            yield "," if number else ""
            if named:
                yield JSON.encode(item) + ":"
            yield from written(value[item] if named else item)
        yield "}" if named else "]"


def parts(result):
    """The answer as JSON text, in pieces, without ever holding all of the text."""
    waiting, size = [], 0
    try:
        for piece in written(result):
            for at in range(0, len(piece), fy_old_plugins.PART):
                waiting.append(piece[at : at + fy_old_plugins.PART])
                size += len(waiting[-1])
                if size >= fy_old_plugins.PART:
                    yield "".join(waiting)
                    waiting, size = [], 0
    except (TypeError, ValueError, RecursionError) as e:
        raise fy_proto.ProtocolError("not serialisable: %s" % type(e).__name__)
    yield "".join(waiting)


class OldWorker(fy_worker.Worker):
    """1.0 let calls run as long as they liked, took answers of any size, and never ended a backend's own tasks."""

    line_max = fy_old_plugins.LINE_MAX
    # Framey would promise what this one gave back to the others. It fills again without showing in its size, which is
    # what Linux limits, so all of them together would pass the end of the service.
    gives_back = False

    def __init__(self, *args):
        super().__init__(*args)
        self.passing = asyncio.Lock()
        threading.excepthook = self.thread_ended
        if self.loop is not None:
            self.loop.set_task_factory(self.new_task)

    def new_task(self, loop, coro, **details):
        task = asyncio.Task(coro, loop=loop, **details)
        task.add_done_callback(self.task_ended)
        return task

    def task_ended(self, task):
        if not task.cancelled() and isinstance(getattr(task, "_exception", None), MemoryError):
            self.loop.call_later(1, self.unnoticed, task)

    def unnoticed(self, task):
        """A job of the plugin's own ran out of memory and nobody asked how it ended. In 1.0 it had more room, so the
        backend starts again with more, or its card says that it cannot."""
        if getattr(task, "_log_traceback", False):
            fy_worker.leave(fy_proto.EXIT_MEMORY)

    def thread_ended(self, failure):
        if issubclass(failure.exc_type, MemoryError):
            fy_worker.leave(fy_proto.EXIT_MEMORY)
        threading.__excepthook__(failure)

    async def deliver(self, rid, result):
        """1.0 had no limit for an answer, so a long one goes to the page in parts, one answer after the other.

        One with NaN in it goes the same way, as text: the ordinary way is JSON, which has no such number."""
        if not long(result):
            try:
                if len(fy_proto.dumps(result)) <= fy_proto.PAYLOAD_MAX:
                    return result
            except fy_proto.ProtocolError:
                pass  # `parts` lets NaN through and refuses the rest.
        async with self.passing:
            for part in parts(result):
                try:
                    await self.host("part", [rid, part])
                except fy_worker.RpcError as e:
                    raise fy_worker.failure(e.code, e.message)
        return None

    async def hook(self, name, arg, limit, stage):
        """1.0 gave names such as `startup` no meaning, so they are called only for who follows the later guide."""
        return await super().hook(name, arg, limit, stage) if self.follows(name) else False

    def follows(self, name):
        func = getattr(self.mod, name, None)
        if not callable(func):
            return False
        try:
            if set(inspect.signature(func).parameters) & {"ctx", "context", "reason"}:
                return True
            return b"framey_api" in pathlib.Path(self.mod.__file__).read_bytes()
        except (TypeError, ValueError, OSError):
            return False

    async def op_unload(self, rid, m):
        reason = m.get("reason")
        if self.inited and reason != "shutdown" and not self.follows("unload"):
            self.closing = True
            self.ready = False
            await self.farewell(gone=reason in ("disable", "uninstall"))
        return await super().op_unload(rid, m)

    async def farewell(self, gone):
        """In 1.0 a backend saw in sys.modules that it was dropped or replaced, and its tasks could tidy up."""
        if gone:
            sys.modules.pop(self.key, None)
        else:
            sys.modules[self.key] = types.ModuleType(self.key)
        end = self.loop.time() + fy_old_plugins.FAREWELL
        while (left := end - self.loop.time()) > 0:
            tasks = asyncio.all_tasks() - {asyncio.current_task()}
            if tasks:
                await asyncio.wait(tasks, timeout=left, return_when=asyncio.FIRST_COMPLETED)
            elif self.busy_elsewhere():
                await asyncio.sleep(0.1)
            else:
                return

    def busy_elsewhere(self):
        """Is there a thread or a timer of the plugin's own?"""
        timers = [t for t in getattr(self.loop, "_scheduled", ()) if not t.cancelled()]
        ours = (threading.main_thread(), self.reader)
        threads = [t for t in threading.enumerate() if t not in ours]
        return bool(timers) or any(not t.name.startswith("asyncio_") for t in threads)


def backend(order, pipes, tell, line):
    """Runs in the new process and never returns."""
    os.setsid()
    line.close()
    for number, pipe in enumerate(pipes):
        os.dup2(pipe, number)
        os.close(pipe)
    os.write(tell, b"%d" % os.getpid())
    os.close(tell)
    end = time.monotonic() + ADOPTED_WAIT
    while (
        os.getppid() != order["framey"]
    ):  # it asks to end with its parent, which must be Framey by then
        if time.monotonic() > end:
            os._exit(3)
        time.sleep(0.002)
    os.environ.update(order["env"])
    sign(
        json.loads(order["env"][fy_proto.SPLIT])[0]
        if fy_proto.SPLIT in order["env"]
        else order["env"]
    )
    os.chdir(order["cwd"])
    sys.path.append(HERE)  # Framey's own folder was on it.
    fy_worker.main(OldWorker, limit=lambda: None)


def sign(env):
    """Linux shows for a process the surroundings it began with, and here those are the ready program's. So its marks are
    written over the room kept there. By them Framey finds what a plugin left running, also a copy of the plugin itself."""
    with open("/proc/self/stat") as f:
        begin, end = map(int, f.read().rpartition(")")[2].split()[47:49])
    there = ctypes.string_at(begin, end - begin)
    for name in ("FRAMEY_RUN", "FRAMEY_PLUGIN"):
        room, mark = re.search(rb"\b%s=( +)\0" % name.encode(), there), env[name].encode()
        if room and len(mark) <= len(room[1]):
            ctypes.memmove(begin + room.start(1), mark.ljust(len(room[1]), b"\0"), len(room[1]))


def split(order, pipes, line):
    """The number of the new process, or None. When this returns, it is Framey's child."""
    hear, tell = os.pipe()
    helper = os.fork()
    if helper == 0:
        try:
            os.close(hear)
            if os.fork() == 0:
                backend(order, pipes, tell, line)
        except BaseException:
            traceback.print_exc()
        finally:
            os._exit(1)
    os.close(tell)
    with os.fdopen(hear, "rb") as told:
        number = told.read()
    os.waitpid(helper, 0)
    return int(number) if number else None


def spare_memory():
    """Both are inherited by every backend: no 2 MB pages for a few KB, and one store of free memory, not one a thread."""
    try:
        libc = ctypes.CDLL(None)
        libc.prctl(PR_SET_THP_DISABLE, *map(ctypes.c_ulong, (1, 0, 0, 0)))
        libc.mallopt(M_ARENA_MAX, 1)
    except (OSError, AttributeError):
        pass


def main():
    line = socket.socket(fileno=os.dup(0))
    spare_memory()
    had = (
        os.environ.pop("GLIBC_TUNABLES", "")
        .removesuffix(fy_old_plugins.SMALL_STEPS)
        .removesuffix(":")
    )
    if had:  # Not what Framey added: that is for this program, not for what a plugin starts.
        os.environ["GLIBC_TUNABLES"] = had
    try:
        with open("/proc/self/oom_score_adj", "r+") as f:
            score = min(1000, int(f.read()) + OOM_BEFORE_FRAMEY)
            f.seek(0)
            f.write(str(score))
    except (OSError, ValueError):
        pass
    for name in SHARED:
        try:
            importlib.import_module(name)
        except ImportError:
            pass
    gc.collect()
    gc.freeze()  # Looking for garbage in what is shared would copy it.
    if spare := fy_worker.optional("fy_give_back"):
        spare.give_back()  # Or every backend would inherit it.
    while True:
        data, pipes, _, _ = socket.recv_fds(line, 65536, 3)
        if not data:
            return
        try:
            answer = {"pid": split(json.loads(data), pipes, line)}
        except OSError as e:
            answer = {"error": str(e)}
        for pipe in pipes:
            os.close(pipe)
        line.send(json.dumps(answer).encode())


if __name__ == "__main__":
    main()
