"""The one program that plugins' programs are split off from. It has loaded what most of them need, and holds nothing of any plugin.

Each that is split off is a process of its own, and does not need this program any more once it runs. So it is there
only while that saves memory: it starts with the first one and ends a while after it is of no use.

Front door: Ready. `split` gives a process, `number` says which program it is, `kept` is asked whether it has to stay
although few use it, and `count` is told when that may have changed. The other side: fy_old_worker.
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

PR_SET_CHILD_SUBREAPER = 36
START_WAIT = 15.0  # For it to load and split. What a plugin loads itself is not part of it.
UNUSED = 30.0  # Seconds it stays when it is of no use, for a start that follows soon.
# Room in its surroundings, into which each that is split off writes whose it is: see `sign` in fy_old_worker.
MARKS = {"FRAMEY_RUN": " " * 40, "FRAMEY_PLUGIN": " " * 32}
KEPT_FOR = 2  # With two it saves as much as it takes, about 15 MB. With one it is only a burden.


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


class Ready:
    def __init__(self, supervisor):
        self.sup, self.root = supervisor, supervisor.host.ROOT
        self.program = self.line = self.ending = None
        self.users = set()  # the processes split off from it that still run
        self.kept = lambda: False
        self._one = asyncio.Lock()

    def number(self):
        """Of this program, or None while it does not run."""
        there = self.program is not None and self.program.returncode is None
        return self.program.pid if there else None

    async def split(self, env):
        try:
            async with self._one:
                if self.number() is None:
                    await self._begin()
                try:
                    process = await self._split(env)
                except BaseException:
                    self.end()  # It may be in the middle of something. The next one gets a new one.
                    raise
            self.users.add(process)
            self.sup._task(self._until_it_ends(process))
            return process
        finally:
            self.count()

    async def _until_it_ends(self, process):
        await process.wait()
        self.users.discard(process)
        self.count()

    def count(self):
        """It ends a while after fewer than KEPT_FOR use it, unless somebody has to be kept running with it."""
        if self.ending is not None:
            self.ending.cancel()
            self.ending = None
        useful = len(self.users) >= KEPT_FOR or self.kept()
        if not useful and self.number() is not None and not self.sup._closed:
            self.ending = asyncio.get_running_loop().call_later(UNUSED, self._unused)

    def _unused(self):
        self.ending = None
        if not self._one.locked():  # Else `split` counts again when it is done.
            self.end()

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
                        **MARKS,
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
                raise OSError("the program that plugins start from did not answer")
            finally:
                adopt(False)
                for pipe in theirs:
                    os.close(pipe)
            number = json.loads(said).get("pid") if said else None
            if not number:
                raise OSError("the program that plugins start from could not start one")
            process = Split(number)
            files = [os.fdopen(pipe, mode, 0) for pipe, mode in zip(ours, ("wb", "rb", "rb"))]
            ours = []
            await process.attach(*files)
            return process
        finally:
            for pipe in ours:
                os.close(pipe)

    def end(self):
        if self.ending is not None:
            self.ending.cancel()
            self.ending = None
        if self.line is not None:
            self.line.close()  # It ends by itself when nobody listens any more.
            self.line = None
        if self.program is not None and self.program.returncode is None:
            try:
                self.program.kill()
            except ProcessLookupError:
                pass
        self.program = None
