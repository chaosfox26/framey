"""A hand-driven clock, loop and inotify for the developer tool tests."""

import asyncio
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fy_dev

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINUX = sys.platform.startswith("linux")
BASE = 1_000_000


class Handle:
    def __init__(self, at, fn, args):
        self.at, self.fn, self.args, self.dead = at, fn, args, False

    def cancel(self):
        self.dead = True


class Task:
    def __init__(self, coro):
        self.coro = coro


class FakeLoop:
    def __init__(self):
        self.now = 0.0
        self.timers = []
        self.readers = {}
        self.tasks = []

    def call_later(self, delay, fn, *args):
        h = Handle(self.now + delay, fn, args)
        self.timers.append(h)
        return h

    def live(self):
        return [h for h in self.timers if not h.dead]

    def advance(self, dt):
        end = self.now + dt
        while True:
            due = sorted((h for h in self.timers if not h.dead and h.at <= end), key=lambda h: h.at)
            if not due:
                break
            h = due[0]
            self.timers.remove(h)
            self.now = max(self.now, h.at)
            h.fn(*h.args)
        self.now = end

    def add_reader(self, fd, cb):
        self.readers[fd] = cb

    def remove_reader(self, fd):
        return self.readers.pop(fd, None) is not None

    def create_task(self, coro):
        t = Task(coro)
        self.tasks.append(t)
        return t

    def drain(self):
        while self.tasks:
            asyncio.run(self.tasks.pop(0).coro)

    def close(self):
        for t in self.tasks:
            t.coro.close()
        self.tasks = []


class FakeLibc:
    def __init__(self, init_fails=False, watch_limit=None):
        self.init_fails = init_fails
        self.watch_limit = watch_limit
        self.r = self.w = None
        self.flags = None
        self.inits = 0
        self.watches = {}
        self.removed = []
        self.next = 1

    def inotify_init1(self, flags):
        self.inits += 1
        self.flags = flags
        if self.init_fails:
            return -1
        self.r, self.w = os.pipe()
        return self.r

    def inotify_add_watch(self, fd, path, mask):
        if self.watch_limit is not None and len(self.watches) >= self.watch_limit:
            return -1
        wd = self.next
        self.next += 1
        self.watches[wd] = (os.fsdecode(path), mask)
        return wd

    def inotify_rm_watch(self, fd, wd):
        self.removed.append(wd)
        self.watches.pop(wd, None)
        return 0

    def wd_for(self, path):
        return next(wd for wd, (p, _) in self.watches.items() if p == str(path))

    def emit(self, wd, mask, name=b""):
        raw = name + b"\0" if name else b""
        raw += b"\0" * (-len(raw) % 16)
        os.write(self.w, fy_dev.HEADER.pack(wd, mask, 0, len(raw)) + raw)

    def close(self):
        for fd in (self.r, self.w):
            try:
                os.close(fd)
            except (OSError, TypeError):
                pass


class FakeHost:
    def __init__(self, loop, enabled=True):
        self.loop_ = loop
        self.state = {"prefs": {"dev": {"enabled": enabled}}}
        self.roots = {}
        self.saves = 0
        self.logs = []
        self.reloaded = []

    def loop(self):
        return self.loop_

    def mono(self):
        return self.loop_.now

    def now(self):
        return BASE + self.loop_.now

    def settings(self):
        return json.loads(json.dumps(self.state))

    def save(self, s):
        self.saves += 1
        self.state = json.loads(json.dumps(s))

    def real(self, pid):
        return self.roots.get(pid)

    def log(self, *a):
        self.logs.append(a)

    async def reload_one(self, pid):
        self.reloaded.append(pid)

    @property
    def hot_state(self):
        return self.state["prefs"]["dev"]


def tree(base, name, files=("main.js", "sub/a.py", ".git/x", "__pycache__/y.pyc", ".stage-1/z")):
    root = os.path.join(base, name)
    for rel in files:
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(rel)
    return root


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.loop = FakeLoop()
        self.addCleanup(self.loop.close)
        self.host = FakeHost(self.loop)
        self.host.roots["p"] = tree(self.tmp, "p")
        self.host.roots["q"] = tree(self.tmp, "q", ("q.js",))
        self.libc = FakeLibc()
        self.addCleanup(self.libc.close)

    def hot(self, **kw):
        kw.setdefault("libc", self.libc)
        h = fy_dev.HotReload(self.host, self.host.reload_one, **kw)
        self.addCleanup(h.disable_all)
        return h

    def fire(self, hot, wd, mask, name=b""):
        self.libc.emit(wd, mask, name)
        self.loop.readers[hot._fd]()

    def settle(self, dt=0.5):
        self.loop.advance(dt)
        self.loop.drain()
