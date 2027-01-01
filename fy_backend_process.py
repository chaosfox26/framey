"""The operating system side of a plugin worker: start it, stop it, keep its error output."""

import asyncio
import concurrent.futures
import inspect
import os
import secrets
import shutil
import signal
import sys
import time
from pathlib import Path

import fy_backend_kin
import fy_proto

TERM_WAIT = 3.0
KILL_WAIT = 3.0
ERR_MAX = 65536
ERR_RATE = 1 << 20
SAVE_FIRST = 1 << 20  # saved of each run without a limit, then SAVE_LATER every SAVE_EVERY seconds
SAVE_LATER = 60000  # with the last piece and the note it stays under 64 KB
SAVE_EVERY = 60.0
TAIL_MAX = 2000
HELD_MAX = 16384  # the end of what was left out, kept in memory: it may explain a crash
LAST_WORDS = 1.0
REST_READS = 64  # 4 MB, more than Framey and the pipe hold for a worker that has ended
TEMP = "tmp"
PASSES = 5
END_WAIT = 3.0
BACKLOG_MAX = 8 << 20
READ_BURST = 64
ENV_KEEP = ("PATH", "HOME", "LANG", "LC_ALL", "TZ", "XDG_RUNTIME_DIR", "FRAMEY_LOG_LEVEL") + (
    ("SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP") if os.name == "nt" else ()
)


def memory_kb(os_pid, shared=False):
    """`shared`: this process shares memory with others, so only its part of that counts."""
    if not os_pid or not sys.platform.startswith("linux"):
        return None
    name, key = ("smaps_rollup", "Pss:") if shared else ("status", "VmRSS:")
    try:
        with open("/proc/%d/%s" % (os_pid, name)) as f:
            for line in f:
                if line.startswith(key):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def append_errors(logs, chunk):
    """Never makes the folder: one that is gone was removed on purpose."""
    path = logs / "worker.err"
    try:
        if path.stat().st_size + len(chunk) > ERR_MAX:
            os.replace(path, path.with_name(path.name + ".1"))
    except OSError:
        pass
    try:
        with open(path, "ab") as f:
            f.write(chunk)
    except OSError:
        pass


class ErrorLog:
    """Copies a worker's error output to its worker.err until the worker ends.

    Past ERR_RATE bytes a second it reads no further, so the plugin waits and only slows itself.
    A plugin that prints without end is read on, but only a little of it is saved to storage.
    `finish` keeps the last words and then stops for good; `tail` holds the end of them.
    """

    def __init__(self, stream, logs):
        self.stream, self.logs, self.tail = stream, logs, b""
        self._room, self._until = SAVE_FIRST, 0.0
        self._left_out, self._held = 0, b""
        self._over = asyncio.Event()
        self._task = asyncio.ensure_future(self._keep())

    async def _keep(self):
        loop = asyncio.get_running_loop()
        start, taken = loop.time(), 0
        while not self._over.is_set():
            if taken >= ERR_RATE:
                try:
                    await asyncio.wait_for(self._over.wait(), max(0, start + 1 - loop.time()))
                except asyncio.TimeoutError:
                    pass
                start, taken = loop.time(), 0
                continue
            chunk = await self.stream.read(4096)
            if not chunk:
                break
            taken += len(chunk)
            self._take(chunk)
        rest = bytearray()
        try:
            for _ in range(REST_READS):
                chunk = await self.stream.read(65536)
                if not chunk:
                    break
                rest += chunk
                del rest[:-ERR_MAX]
        finally:
            self._last(bytes(rest))

    def _take(self, chunk):
        self.tail = (self.tail + chunk)[-TAIL_MAX:]
        now = asyncio.get_running_loop().time()
        if self._room <= 0 and now >= self._until:
            self._room, self._until = SAVE_LATER, now + SAVE_EVERY
            if self._left_out:
                chunk = self._note() + chunk
        if self._room > 0:
            self._room -= len(chunk)
            if self._room <= 0:
                self._until = max(self._until, now + SAVE_EVERY)
                chunk += (
                    b"\n[Framey: this plugin prints very much. Lines are left out from here.]\n"
                )
            append_errors(self.logs, chunk)
        else:
            self._left_out += len(chunk)
            self._held = (self._held + chunk)[-HELD_MAX:]

    def _note(self):
        note = b"\n[Framey left out %d KB here.]\n" % ((self._left_out + 1023) // 1024)
        self._left_out, self._held = 0, b""
        return note

    def _last(self, rest):
        """Save the end of it all, however much was printed."""
        self.tail = (self.tail + rest)[-TAIL_MAX:]
        end = self._held + rest
        self._left_out -= len(self._held)
        note = self._note() if self._left_out > 0 else b""
        if end:
            append_errors(self.logs, note + end[-(ERR_MAX - len(note)) :])

    async def finish(self):
        """Call it when the worker has ended. A program it left running may still hold the pipe."""
        self._over.set()
        _, late = await asyncio.wait({self._task}, timeout=LAST_WORDS)
        if late:
            self._task.cancel()
            await asyncio.wait({self._task})
        if not self._task.cancelled():
            self._task.exception()  # looked at, so that asyncio does not log it


def _clear(folder):
    try:
        if folder.is_symlink():
            folder.unlink()
        else:
            for path, _, _ in os.walk(folder):  # does not follow links
                os.chmod(path, 0o700)  # what a plugin unpacks may hold read-only folders
            shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        pass


async def clear_temp(logs):
    """Remove a worker's temporary files. They can be many, so Framey does not wait on the disk."""
    await asyncio.to_thread(_clear, logs / TEMP)


async def read_line(proc, count):
    """A worker's message number `count`. Now and then the rest of Framey gets a turn first."""
    if count % READ_BURST == 0:
        await asyncio.sleep(0)
    return await proc.stdout.readline()


def overloaded(proc, message=0):
    """True when Framey holds too much for a worker that has stopped reading. `message`: the longest it may get."""
    transport = getattr(proc.stdin, "transport", None)
    return transport is not None and transport.get_write_buffer_size() > BACKLOG_MAX + message


class Processes:
    """Starts and ends workers, each in a process group of its own. `spawn` replaces it in tests."""

    def __init__(self, spawn=None):
        self._spawn, self.real = spawn, spawn is None
        self._searches = spawn is None and hasattr(os, "pidfd_open")
        # One thread of its own: a search that hangs must not use up those the rest of Framey needs.
        self._searcher = concurrent.futures.ThreadPoolExecutor(1)
        self.run, self.count = secrets.token_hex(8), 0  # together they mark what a start brings

    async def launch(self, root, pid, folder, logs, before=(), split=None, share=None):
        """Start a worker. `before` are words before its command, for a program that becomes it.

        `share` takes the environment and the folder and splits a process off, or returns None.

        `split` is given for a plugin made for 1.0: it takes the environment and returns the process.
        """
        argv = [*before, sys.executable, "-I", "-B", str(Path(root) / "fy_worker.py")]
        env = {k: os.environ[k] for k in ENV_KEEP if k in os.environ}
        self.count += 1
        env.update(FRAMEY_PLUGIN=pid, PYTHONDONTWRITEBYTECODE="1")
        env["FRAMEY_RUN"] = "%s-%d" % (self.run, self.count)
        # /tmp is memory on this headset, so temporary files go to the plugin's own folder on disk
        env["TMPDIR"] = str(logs / TEMP)
        await clear_temp(logs)
        for path in (folder, logs, logs / TEMP):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        if split is not None:
            return await split({k: env[k] for k in ("FRAMEY_PLUGIN", "FRAMEY_RUN", "TMPDIR")})
        if self._spawn is not None:
            proc = self._spawn(argv, env, str(folder))
            return await proc if inspect.isawaitable(proc) else proc
        if share is not None and not before:
            proc = await share(env, str(folder))
            if proc is not None:
                return proc
        return await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
            cwd=str(folder),
            close_fds=True,
            limit=fy_proto.LINE_MAX + 2,
            start_new_session=os.name != "nt",
        )

    def memory(self, os_pid, shared=False):
        return memory_kb(os_pid, shared) if self._spawn is None else None

    def signal(self, proc, hard):
        try:
            if self._spawn is None and hasattr(os, "killpg"):
                os.killpg(proc.pid, signal.SIGKILL if hard else signal.SIGTERM)
            elif proc.returncode is None:
                (proc.kill if hard else proc.terminate)()
        except OSError:
            pass

    def sweep(self, proc):
        if self._spawn is None and hasattr(os, "killpg"):
            self.signal(proc, True)

    def mark(self, number):
        """(plugin, which start) if this process comes from a plugin of this Framey, else None."""
        try:
            if os.stat("/proc/%d" % number).st_uid != os.getuid():
                return None
            with open("/proc/%d/environ" % number, "rb") as f:
                env = dict(x.split(b"=", 1) for x in f.read().split(b"\0") if b"=" in x)
        except OSError:
            return None
        run, _, start = env.get(b"FRAMEY_RUN", b"").rpartition(b"-")
        if run != self.run.encode() or not start.isdigit():
            return None
        return os.fsdecode(env.get(b"FRAMEY_PLUGIN", b"")), int(start)

    def _marked(self):
        for name in os.listdir("/proc"):
            found = self.mark(int(name)) if name.isdigit() else None
            if found:
                yield int(name), found

    def _end_programs(self, pid, last, end):
        def ours(found):  # never what a later start of the plugin brought
            return found is not None and found[0] == pid and found[1] <= last

        for _ in range(PASSES):  # one may start another while they are being ended
            numbers = [number for number, found in self._marked() if ours(found)]
            for number in numbers:
                try:
                    fd = os.pidfd_open(number)  # from here on it is this process and no later one
                except OSError:
                    continue
                try:
                    if ours(self.mark(number)) and time.monotonic() < end:
                        signal.pidfd_send_signal(fd, signal.SIGKILL)
                except OSError:
                    pass
                finally:
                    os.close(fd)
            if not numbers or time.monotonic() >= end:
                return
            time.sleep(0.01)  # in a thread of its own; they need a moment to end

    async def _search(self, work, *args):
        if self._searches:
            try:
                search = asyncio.get_running_loop().run_in_executor(self._searcher, work, *args)
                return await asyncio.wait_for(search, END_WAIT)
            except (OSError, asyncio.TimeoutError):
                pass
        return None

    async def end_programs(self, pid):
        """End what plugin `pid` started and left running, once its own process has ended."""
        await self._search(self._end_programs, pid, self.count, time.monotonic() + END_WAIT)

    def _programs(self, workers):
        """Two ways to know one: by who started it, whatever environment it was given, and by its mark, once
        everything between it and the plugin has ended. What resting would end is always among these."""
        kin = {
            int(name): fy_backend_kin.of(int(name))
            for name in os.listdir("/proc")
            if name.isdigit()
        }
        whose = {number: pid for number, (pid, _) in self._marked() if number not in workers}
        whose.update(fy_backend_kin.descended(workers, kin))
        found = {}
        for number, pid in whose.items():
            one = kin.get(number) or fy_backend_kin.of(number)
            if not one.ended:
                found.setdefault(pid, (number, one.name, one.began))
        return found

    async def programs(self, workers):
        """{plugin: (number, name, when it began) of a program it runs}. `workers`: {number: plugin}.

        None when it could not look in time.
        """
        return await self._search(self._programs, workers) if self._searches else {}

    async def program_ended(self, number, began):
        """Wait until this program of a plugin has ended, without asking again and again."""
        try:
            fd = os.pidfd_open(number)
        except OSError:
            return
        if fy_backend_kin.of(number).began != began:  # its number belongs to another one by now
            os.close(fd)
        else:
            await self._closed(fd)

    async def _closed(self, fd):
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        loop.add_reader(fd, lambda: fut.done() or fut.set_result(None))
        try:
            await fut
        finally:
            loop.remove_reader(fd)
            os.close(fd)

    async def exited(self, proc):
        fd = None
        if hasattr(os, "pidfd_open"):
            try:
                fd = os.pidfd_open(proc.pid)
            except OSError:
                pass
        if fd is None:
            await proc.wait()
        else:
            await self._closed(fd)

    async def kill(self, proc):
        self.signal(proc, False)
        try:
            await asyncio.wait_for(proc.wait(), TERM_WAIT)
        except asyncio.TimeoutError:
            await self.kill_now(proc)

    async def kill_now(self, proc):
        if proc.returncode is None:
            self.signal(proc, True)
        try:
            await asyncio.wait_for(proc.wait(), KILL_WAIT)
        except asyncio.TimeoutError:
            pass
