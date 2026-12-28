"""Shares the service's memory between plugin backends, by what they really use.

Linux ends the whole service, Framey included, when it passes its limit. So every backend gets
a share, and all shares together with Framey stay under SERVICE_MB. A backend that wants more
than its share fails by itself. Nothing here runs unless a backend starts, stops or runs out.

Front door: MemoryShares, with fits, rests_first, share, ran_out and forget. Its workers have a
`pid` (the plugin), an `os_pid` (None until it runs) and `lim["memory_mb"]`, the most it may grow
by. For rests_first also `meta["name"]`, `used` (higher means used later) and, when the worker
reports it, `jobs`: how many jobs the plugin runs by itself. `cut_short` is explained there.
For share also `state`, and `renew`: it ran out of memory and will be started again.
"""

import os
import re
import time

SERVICE_MB = 120  # The service's own limits are 128 MB (slowed down) and 150 MB (ended).
FRAMEY_MB = 36  # Kept free for Framey even while it uses less.
START_MB = 18  # What a backend uses before its plugin does anything, until we have seen it.
WORK_FIRST = 30  # Seconds a plugin may work after a start before it can be rested for another.
OWN_THREADS = 2  # What Framey's part of every backend runs: the plugin's loop and a reader.
GROWTH_MB = 6  # The least room to work in. A backend that needs more is given it, see ran_out.
RAN_OUT = re.compile(r"\bMemoryError\b|can't start new thread|Cannot allocate memory")


def _prlimit(os_pid, size):
    import resource

    _, hard = resource.prlimit(os_pid, resource.RLIMIT_DATA)
    size = int(size) if hard == resource.RLIM_INFINITY else min(int(size), hard)
    resource.prlimit(os_pid, resource.RLIMIT_DATA, (size, hard))


class MemoryShares:
    def __init__(
        self, proc="/proc", cgroups="/sys/fs/cgroup", limit=_prlimit, clock=time.monotonic
    ):
        self.proc, self.cgroups, self.limit, self.clock = proc, cgroups, limit, clock
        self.needs = {}  # MB of growth a plugin turned out to need.
        self.loads = {}  # The same for one that ran out while loading, so less is no use to it.
        self.given, self.alone = {}, {}  # The growth it has now, and would have by itself.
        self.most = {}  # MB it may hold in all, as last told to Linux.
        self.start = {}  # MB it uses when it has just started.
        self.began = {}  # Its process, and when that was first given a share.
        self.outside = FRAMEY_MB  # MB used by all but the backends, when last looked at.
        self.full = None  # Why nothing would fit even if every other plugin rested.

    def fits(self, running, new):
        """Can `new` start beside `running`? None when their real use cannot be read."""
        self.full = None
        others = [w for w in running if w is not new]
        used = self._used([*others, new])
        if used is None:
            return None if others else True
        need = self._need(new)
        outside = self._lasting(others) if others else self._framey([])
        best = SERVICE_MB - used[new.pid]  # What it could get if it were alone.
        least = self.loads.get(new.pid, GROWTH_MB)
        if best - outside < min(least, best - FRAMEY_MB - GROWTH_MB):
            self.full = self._full(outside)
            return False
        if not others:
            return True
        return self._room([*others, new], used) >= need + sum(self._claim(w, used) for w in others)

    def rests_first(self, idle, waited=False):
        """(who of these idle backends to stop to make room, None), or (None, why nobody).

        Stopping one ends whatever it does by itself, such as a timer, so those come last. One that
        has just started stays, or two plugins used in turn would push each other out every time.
        Once a start has `waited`, one with no job of its own may be cut short all the same. It has
        `cut_short` set from then on, until it next stops for another reason: its next turn is full.
        When Framey and files alone leave too little, as `fits` has just found, nobody rests in vain.
        """
        if self.full:
            return None, self.full

        def order(w):
            return self._works_alone(w), w.lim.get("keepalive", False), w.used

        ready = [w for w in idle if self._seconds_left(w) <= 0]
        if waited and not ready:
            ready = [
                w for w in idle if not getattr(w, "cut_short", False) and not self._works_alone(w)
            ]
        if ready:
            return min(ready, key=order), None
        if not idle:
            return None, None
        names = ", ".join(str(w.meta.get("name") or w.pid)[:40] for w in idle)
        words = (
            "There is no room to start this plugin yet. Still at work: %s. "
            "Turn %s off, or try again in %d seconds."
        )
        which = "one of them" if len(idle) > 1 else "it"
        return None, words % (names, which, max(1, round(min(map(self._seconds_left, idle)))))

    def share(self, running):
        """Give every running backend its part of what is free now.

        One that is about to end keeps what it uses and a little room, never more than it had. Its
        next process gets more, and until then its neighbours would pay for that and run out.
        """
        workers = [w for w in running if w.os_pid is not None]
        for w in workers:
            if self.began.get(w.pid, (None,))[0] != w.os_pid:
                self.began[w.pid] = w.os_pid, self.clock()
                self.most.pop(w.pid, None)
        used = self._used(workers)
        if not workers or used is None:
            return self._hold_the_new(workers)
        self.outside = self._framey(workers)
        everything = SERVICE_MB - self.outside
        ending = [w for w in workers if self._is_ending(w)]
        workers = [w for w in workers if w not in ending]
        room = everything - sum(used.values())
        for w in ending:
            claim = self._claim(w, used)
            room -= claim
            self._limit(w, used[w.pid] + claim)
        extra = room - sum(map(self._need, workers))
        # Whoever may grow least is served first, so what it cannot use goes to the others. In a
        # shortage one that is loading comes first: it would hang or fail, others are told.
        workers.sort(key=lambda w: (extra >= 0 or not self._is_loading(w), w.lim["memory_mb"]))
        for left, w in zip(range(len(workers), 0, -1), workers):
            need = self._need(w)
            least = 0 if self._is_loading(w) else 1 - need
            more = max(least, min(extra / left, w.lim["memory_mb"] - need))
            extra -= more
            self.given[w.pid] = need + more
            self.alone[w.pid] = min(w.lim["memory_mb"], everything - used[w.pid])
            if getattr(w, "state", None) == "ready" and used[w.pid]:
                self.start.setdefault(w.pid, used[w.pid])
                self.loads.pop(w.pid, None)
            self._limit(w, used[w.pid] + need + more)

    def _hold_the_new(self, workers):
        """Real use cannot be read just now, so nobody gets a share. A new one still gets a limit."""
        for w in workers:
            if w.pid not in self.most and self._status(w.os_pid, "VmData") is not None:
                self._limit(w, START_MB + GROWTH_MB)

    def _limit(self, w, most):
        self.most[w.pid] = most
        try:
            self.limit(w.os_pid, most * (1 << 20))
        except (ImportError, AttributeError, OSError, ValueError):
            pass  # It has just ended, or this system has no such limit.

    def ran_out(self, w, text):
        """(what to tell the person, whether trying again can work) if `text` says memory ran out."""
        if not RAN_OUT.search(text or ""):
            return None
        had, most = self.given.get(w.pid, GROWTH_MB), self.alone.get(w.pid, w.lim["memory_mb"])
        if had >= most - 1 and self.outside > FRAMEY_MB + GROWTH_MB:
            loading = self._is_loading(w)
            if loading:
                # It would run out again, so it waits for more room instead of counting as broken.
                # One that runs has only asked for too much this once, and may start as before.
                self.loads[w.pid] = min(w.lim["memory_mb"], max(self._need(w), had) * 2)
            return "This plugin ran out of memory. " + self._full(self.outside), loading
        if had >= most - 1:
            return "This plugin needs more memory than the %d MB it may use." % most, False
        self.needs[w.pid] = min(most, max(self._need(w), had) * 2)
        return "This plugin ran out of memory. Framey is making more room for it: try again.", True

    def forget(self, pid):
        for known in (
            self.needs,
            self.loads,
            self.given,
            self.alone,
            self.most,
            self.start,
            self.began,
        ):
            known.pop(pid, None)

    def _seconds_left(self, w):
        os_pid, since = self.began.get(w.pid, (None, 0))
        return since + WORK_FIRST - self.clock() if os_pid == w.os_pid else 0

    def _works_alone(self, w):
        """Does the plugin run a job, a thread or a program that no call is waiting for?"""
        if getattr(w, "jobs", 0):
            return True
        folder = "%s/%d/task" % (self.proc, w.os_pid)
        try:
            threads = os.listdir(folder)
            if len(threads) > OWN_THREADS:
                return True
            for thread in threads:
                with open("%s/%s/children" % (folder, thread)) as f:
                    if f.read().strip():
                        return True
        except OSError:
            pass  # A thread has just ended, or this Linux does not list programs.
        return False

    def _is_ending(self, w):
        return getattr(w, "renew", False) or getattr(w, "state", None) == "stopping"

    def _is_loading(self, w):
        return w.os_pid is None or getattr(w, "state", None) == "starting"

    def _claim(self, w, used):
        """MB set aside for `w` beyond what it uses."""
        if not self._is_ending(w):
            return self._need(w)
        return max(0, min(GROWTH_MB, self.most.get(w.pid, SERVICE_MB) - used[w.pid]))

    def _need(self, w):
        return min(self.needs.get(w.pid, GROWTH_MB), w.lim["memory_mb"])

    def _room(self, workers, used):
        return SERVICE_MB - self._framey(workers) - sum(used.values())

    def _used(self, workers):
        """MB each backend holds or has reserved, which is what Linux counts for its limit."""
        used = {}
        for w in workers:
            data = 0 if w.os_pid is None else self._status(w.os_pid, "VmData")
            if data is None:
                return None
            least = self.start.get(w.pid, START_MB) if self._is_loading(w) else 0
            used[w.pid] = max(data, least)
        return used

    def _framey(self, workers):
        """MB of the service that are not backends' own: Framey, programs they started, and shared
        memory, which includes files in /tmp where that folder is kept in memory."""
        stat = self._service()
        if stat is None:
            return FRAMEY_MB
        own = (self._status(w.os_pid, "RssAnon") or 0 for w in workers if w.os_pid is not None)
        return max(FRAMEY_MB, stat["anon"] + stat["shmem"] - sum(own))

    def _service(self):
        """MB of each kind the whole service holds, or None outside the real service."""
        try:
            with open(self.proc + "/self/cgroup") as f:
                path = f.read().strip().rpartition(":")[2]
            if not path.endswith("/framey.service"):
                return None
            with open(self.cgroups + path + "/memory.stat") as f:
                held = dict(line.split() for line in f)
            return {kind: int(held[kind]) / (1 << 20) for kind in ("anon", "shmem")}
        except (OSError, ValueError, KeyError):
            return None

    def _lasting(self, others):
        """MB that stay in use when these others rest: Framey itself and files kept in memory."""
        stat = self._service()
        if stat is None:
            return FRAMEY_MB
        try:
            with open(self.proc + "/self/status") as f:
                own = next(int(x.split()[1]) / 1024 for x in f if x.startswith("RssAnon:"))
        except (OSError, ValueError, IndexError, StopIteration):
            own = 0
        shared = sum(self._status(w.os_pid, "RssShmem") or 0 for w in others if w.os_pid)
        return max(FRAMEY_MB, own + stat["shmem"] - shared)

    def _full(self, outside):
        return (
            "Framey and what its plugins left behind, such as files in /tmp, use %d of %d MB, which "
            "leaves too little for this plugin. Restart the headset to clear them, then try again."
            % (outside, SERVICE_MB)
        )

    def _status(self, os_pid, key):
        """MB from Linux, 0 for a process that has ended, or None when it cannot be known.

        A number can be reused, so nothing is said of a process that is not Framey's own child.
        """
        found = {}
        try:
            with open("%s/%d/status" % (self.proc, os_pid)) as f:
                for line in f:
                    name, _, value = line.partition(":")
                    if name in ("PPid", key):
                        found[name] = int(value.split()[0])
        except (FileNotFoundError, ProcessLookupError):
            return 0 if os.path.isdir(self.proc + "/self") else None
        except (OSError, ValueError, IndexError):
            return None
        # One that has ended but is not cleared away yet no longer lists any memory.
        return found.get(key, 0) / 1024 if found.get("PPid") == os.getpid() else None
