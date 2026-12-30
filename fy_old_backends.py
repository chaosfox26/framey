"""Backends of plugins made for Framey 1.0: starts them with Framey, and keeps them running.

Front door: Old, which the supervisor makes: `start` splits off a process, `keep` looks after a plugin. Which plugins and limits: fy_old_plugins. The other side: fy_old_worker.
"""

import asyncio
import ctypes
import json
import os
import signal
import socket
import sys
from pathlib import Path
from types import SimpleNamespace

import fy_old_plugins
from fy_backend_room import MoreMemory
from fy_backend_rules import BackendError

PR_SET_CHILD_SUBREAPER = 36
START_WAIT = (
    15.0  # For the shared program to load and split. A backend's own loading is not part of it.
)
NEXT_AFTER = 10.0  # A backend that takes longer to load does not hold up the ones after it.
NO_USE = ("stopped", "forgotten", "shutdown", "failed", "no_backend", "runtime_unavailable")
NO_ROOM = ("memory", "busy", "busy_workers")
LOOK_EVERY = 5.0  # Seconds between looks at who has grown without a call, so that the others leave it more room.
TRY_AGAIN = (
    "spawn",
    "exit",
)  # A mistake in the plugin's own file is not here: it would only happen again.
LATER = " It starts by itself as soon as there is room."
PAUSES = (
    0,
    1,
    5,
    30,
    60,
)  # Seconds before one that ran out of memory starts again: the more often lately, the longer.
UNUSED = 30.0  # Seconds the shared program (17 MB) stays after the last plugin went, for one that is just started again.
AGAIN = "This plugin ran out of memory while it worked by itself. It starts again %s."


def adopt(on):
    """While this is on, a program whose parent ends becomes Framey's child. It is on during a split,
    which takes milliseconds, and up to START_WAIT for the first one, as the shared program loads. A program that some
    plugin leaves behind at that moment stays in Linux's list, dead and empty, until Framey ends."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_CHILD_SUBREAPER, *map(ctypes.c_ulong, (on, 0, 0, 0))) != 0:
        raise OSError(ctypes.get_errno(), "this system cannot hand over a process")


class Split:
    """A process that was split off, used like one of asyncio's own."""

    def __init__(self, number):
        self.pid, self.returncode = number, None
        self.stdin = self.stdout = self.stderr = None
        loop = asyncio.get_running_loop()
        self._ended = loop.create_future()
        self._fd = os.pidfd_open(number)
        loop.add_reader(self._fd, self._over)

    async def attach(self, into, out, errors):
        loop = asyncio.get_running_loop()
        transport, _ = await loop.connect_write_pipe(asyncio.BaseProtocol, into)
        self.stdin = SimpleNamespace(write=transport.write, transport=transport)
        self.stdout = await self._stream(out, fy_old_plugins.LINE_MAX + 2)
        self.stderr = await self._stream(errors, 1 << 16)

    @staticmethod
    async def _stream(pipe, limit):
        reader = asyncio.StreamReader(limit=limit)
        await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), pipe
        )
        return reader

    def _over(self):
        asyncio.get_running_loop().remove_reader(self._fd)
        os.close(self._fd)
        try:
            self.returncode = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])
        except ChildProcessError:
            self.returncode = 255  # As asyncio says when somebody else has taken the answer.
        if self.stdin is not None and not self.stdin.transport.is_closing():
            self.stdin.transport.abort()
        self._ended.set_result(None)

    async def wait(self):
        await asyncio.wait({self._ended})
        return self.returncode

    def _send(self, which):
        if self.returncode is None:
            os.kill(self.pid, which)

    def terminate(self):
        self._send(signal.SIGTERM)

    def kill(self):
        self._send(signal.SIGKILL)


class Shared:
    """The one program all of them are split off from. It starts with the first one and ends a while after the last."""

    def __init__(self, root):
        self.root = root
        self.program = self.line = None
        self._one = asyncio.Lock()

    def busy(self):
        return self._one.locked()

    async def split(self, env):
        async with self._one:
            if self.program is None or self.program.returncode is not None:
                await self._begin()
            try:
                return await self._split(env)
            except BaseException:
                self.end()  # It may be in the middle of something. The next backend gets a new one.
                raise

    async def _begin(self):
        self.end()
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        tunables = [os.environ.get("GLIBC_TUNABLES"), fy_old_plugins.SMALL_STEPS]
        with theirs:
            ours.setblocking(False)
            try:
                self.program = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", "-B", str(Path(self.root) / "fy_old_worker.py"),
                    stdin=theirs,
                    env={  # 1.0 gave them all of Framey's own. The last one goes before a plugin starts.
                        **os.environ,
                        "PYTHONDONTWRITEBYTECODE": "1",
                        "GLIBC_TUNABLES": ":".join(filter(None, tunables)),
                    },
                    start_new_session=True,
                )  # fmt: skip
            except BaseException:
                ours.close()
                raise
        self.line = ours

    async def _split(self, env):
        order = {"framey": os.getpid(), "env": env, "cwd": os.getcwd()}
        pipes = [os.pipe() for _ in range(3)]
        theirs = [pipes[0][0], pipes[1][1], pipes[2][1]]
        ours = [pipes[0][1], pipes[1][0], pipes[2][0]]
        try:
            adopt(True)
            try:
                socket.send_fds(self.line, [json.dumps(order).encode()], theirs)
                said = await asyncio.wait_for(
                    asyncio.get_running_loop().sock_recv(self.line, 4096), START_WAIT
                )
            except asyncio.TimeoutError:
                raise OSError("the program for plugins made for 1.0 did not answer")
            finally:
                adopt(False)
                for pipe in theirs:
                    os.close(pipe)
            number = json.loads(said).get("pid") if said else None
            if not number:
                raise OSError("the program for plugins made for 1.0 could not start one")
            process = Split(number)
            files = [os.fdopen(pipe, mode, 0) for pipe, mode in zip(ours, ("wb", "rb", "rb"))]
            ours = []
            await process.attach(*files)
            return process
        finally:
            for pipe in ours:
                os.close(pipe)

    def end(self):
        if self.line is not None:
            self.line.close()  # It ends by itself when nobody listens any more.
            self.line = None
        if self.program is not None and self.program.returncode is None:
            try:
                self.program.kill()
            except ProcessLookupError:
                pass
        self.program = None


class Old:
    def __init__(self, supervisor):
        self.sup, self.host = supervisor, supervisor.host
        self.shared = Shared(supervisor.host.ROOT)
        self._keepers = {}
        self.watching = self.ending = None
        self._turn = (
            asyncio.Lock()
        )  # They load one after the other, or they would all ask for memory at once.

    async def start(self, env):
        try:
            return await self.shared.split(env)
        finally:
            self._count()

    def _count(self):
        """What runs does not need the shared program any more. So it ends a while after there is nothing left to keep
        running, and the next start begins a new one."""
        if self.ending is not None:
            self.ending.cancel()
            self.ending = None
        if not self._keepers and self.shared.program is not None and not self.sup._closed:
            self.ending = asyncio.get_running_loop().call_later(UNUSED, self._unused)

    def _unused(self):
        self.ending = None
        if not self.shared.busy():  # Else `start` counts again when it is done.
            self.shared.end()

    def end(self):
        if self.ending is not None:
            self.ending.cancel()
        for task in (*self._keepers.values(), *([self.watching] if self.watching else [])):
            task.cancel()
        self.shared.end()

    async def _watch(self):
        try:
            while self.sup.look() > 1:
                await asyncio.sleep(LOOK_EVERY)
        finally:
            self.watching = None

    def _say(self, w, words, stage=None):
        """On the plugin's card and, once for each new sentence, in the log."""
        if self.host.FAILS.get(w.pid, {}).get("msg") != words:
            self.host.log("[%s] %s" % (w.pid, words))
        self.host.mark(w.pid, "backend", words, stage)

    async def _pause(self, w):
        """One whose own work ran out of memory is always started again, as it was always there in 1.0."""
        pause = PAUSES[min(len(w.grown), len(PAUSES)) - 1]
        self._say(w, AGAIN % ("in %d seconds" % pause if pause else "now"))
        await asyncio.sleep(pause)

    def keep(self, w):
        """Start this backend now and again whenever it ends by itself, until its plugin goes."""
        earlier = self._keepers.get(w.pid)
        if earlier is not None:
            earlier.cancel()
        task = self._keepers[w.pid] = self.sup._task(self._keep(w))
        task.add_done_callback(lambda done: self._gone(w.pid, done))
        self._count()

    def _gone(self, pid, task):
        if self._keepers.get(pid) is task:
            del self._keepers[pid]
            self._count()

    def coming(self):
        """Is one of them still on its way, or waiting for room?"""
        return any(
            self.sup._ws[pid].state != "ready" for pid in self._keepers if pid in self.sup._ws
        )

    async def _keep(self, w):
        tries = 0
        while self.sup._ws.get(w.pid) is w and not self.sup._closed:
            try:
                await self._bring_up(w)
            except BackendError as error:
                if error.code == "backoff":
                    await asyncio.sleep(error.wait)
                    continue
                if error.code in NO_USE:
                    if error.code == "failed":
                        self.host.mark(w.pid, "backend", error, error.stage)
                    return
                if error.code in TRY_AGAIN and w.crashes:
                    continue  # after a wait, and three times at most: then the error is "failed"
                if error.code not in NO_ROOM:
                    self.host.mark(w.pid, "backend", error, error.stage)
                    return
                self._say(w, error.message + LATER, error.stage)
                tries += 1
                await self.sup.room_freed(PAUSES[min(tries, len(PAUSES) - 1)])
                continue
            tries = 0
            if self.watching is None and self.sup.look([]) > 1:
                self.watching = self.sup._task(self._watch())
            if self.host.FAILS.get(w.pid, {}).get("what") == "backend":
                del self.host.FAILS[w.pid]
            if w.exited is not None:
                await asyncio.wait({w.exited})
            if w.state == "stopped" and not w.starting and w.stop_reason:
                return  # Framey was asked to stop it.
            if w.state == "stopped" and isinstance(w.short, MoreMemory):
                await self._pause(w)

    async def _bring_up(self, w):
        async with self._turn:
            up = asyncio.ensure_future(self.sup.bring_up(w))
            try:
                await asyncio.wait({up}, timeout=NEXT_AFTER)
            except asyncio.CancelledError:
                up.cancel()
                raise
        try:
            await up
        finally:
            up.cancel()
