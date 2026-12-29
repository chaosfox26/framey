"""Shares the service's memory between plugin backends, by what they really use.

Linux ends the whole service, Framey included, when it passes its limit. So every backend gets
a share, and all shares together with Framey stay under SERVICE_MB. A backend that wants more
than its share fails by itself. Nothing here runs unless a backend starts, stops or runs out.

Front door: MemoryShares, with fits, rests_first, share, look, lend, ran_out, call_ran_out and forget. Its workers have a
`pid` (the plugin), an `os_pid` (None until it runs) and `lim["memory_mb"]`, the most it may grow
by. For rests_first also `meta["name"]`, `used` (higher means used later) and, when the worker
reports it, `jobs`: how many jobs the plugin runs by itself. `cut_short` is explained there.
For share also `state`, `inflight` (the calls it answers), and `renew`: it ran out of memory and will be started again.

Backends of plugins made for 1.0 (`lim["old"]`) are split off from one program and share its memory. Linux counts what
is shared once for the service but shows it for each process, so for them only their part (Pss) is taken.
"""

import os
import re
import time

SERVICE_MB = 120  # The service's own limits are 128 MB (slowed down) and 150 MB (ended).
ALMOST_MB = 145  # Where plugins made for 1.0 may bring the service, all of them together.
UNUSED_MB = 1  # What Linux counts for each of those before it is used: taking it is not held back.
CALL_MB = 32  # What one of those may take while it answers a call, if the others have it to spare.
LEFT_MB = 2  # What each of the others keeps then.
PAST_MB = 256  # How far each of those may go on in swap at a time, past what it was promised. In all: top_mb.
SWAP_MB = 1024  # MB of swap that all of them together leave free for the headset.
PAGE_MB = os.sysconf("SC_PAGESIZE") / (1 << 20) if hasattr(os, "sysconf") else 0
GROWN_MB, SHRUNK_MB = (
    1,
    4,
)  # By how much one, or the whole service, may change before memory is shared again.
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
        self.start = {}  # MB it uses when it has just started.
        self.began = {}  # Its process, and when that was first given a share.
        self.bound = {}  # MB it may show in all, as last told to Linux.
        self.shown = {}  # Made for 1.0: MB it showed when memory was last shared.
        self.lent = False  # Did one of them borrow from the others for a call?
        self.past = {}  # Made for 1.0: MB it may go on in swap now, past what it was promised.
        self.total = None  # MB of the whole service then.
        self.outside = FRAMEY_MB  # MB used by all but the backends, when last looked at.
        self.full = None  # Why nothing would fit even if every other plugin rested.

    def fits(self, running, new):
        """Can `new` start beside `running`? None when their real use cannot be read."""
        self.full = None
        others = [w for w in running if w is not new]
        used = self._used([*others, new])
        if used is None:
            return None if others else True
        need, most = self._need(new), SERVICE_MB
        if new.lim.get("old") and new.pid in self.start and new.pid not in self.loads:
            # It ran before and has only ended, so it comes back with what there is, and gets more later.
            need, most = min(need, new.lim.get("claim_mb", GROWTH_MB)), ALMOST_MB
        outside = self._lasting(others) if others else self._framey([])
        best = SERVICE_MB - used[new.pid]  # What it could get if it were alone.
        least = self.loads.get(new.pid, GROWTH_MB)
        if best - outside < min(least, best - FRAMEY_MB - GROWTH_MB):
            self.full = self._full(outside)
            return False
        if not others:
            return True
        room = self._room([*others, new], used) + most - SERVICE_MB
        return room >= need + sum(map(self._claim, others))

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

    def share(self, running, tries=3):
        """Give every running backend its part of what is free now.

        One that is about to end keeps what it uses and a little room, never more than it had. Its
        next process gets more, and until then its neighbours would pay for that and run out.
        One that is about to start has no process yet. Its part is set aside, so nobody else takes it.
        """
        for w in running:
            if self.began.get(w.pid, (0,))[0] != w.os_pid:
                self.began[w.pid] = w.os_pid, self.clock()
                self.bound.pop(w.pid, None)
        old = [w for w in running if w.lim.get("old")]
        for w in old:
            self.past.setdefault(w.pid, 0)  # so that each counts before swap is divided among them
        shows = self._shows(old)
        used = self._used(running)
        if not running or used is None:
            return self._hold_the_new(running)
        shows, bounds = {**used, **shows}, {}
        self.outside, self.total = self._framey(running), self._total()
        everything = SERVICE_MB - self.outside
        room = everything - sum(used.values())
        for w in filter(self._is_ending, running):
            claim = self._claim(w)
            bounds[w.pid] = shows[w.pid] + claim
            room -= claim
        workers = [w for w in running if w.pid not in bounds]
        left = room + ALMOST_MB - SERVICE_MB
        extra = room - sum(map(self._need, workers))
        # Whoever may grow least is served first, so what it cannot use goes to the others. In a
        # shortage one that is loading comes first: it would hang or fail, others are told.
        workers.sort(key=lambda w: (extra >= 0 or not self._is_loading(w), w.lim["memory_mb"]))
        for number, w in zip(range(len(workers), 0, -1), workers):
            need = self._need(w)
            least = 0 if self._is_loading(w) else 1 - need
            more = max(least, min(extra / number, w.lim["memory_mb"] - need))
            extra -= more
            self.alone[w.pid] = min(w.lim["memory_mb"], everything - used[w.pid])
            if getattr(w, "state", None) == "ready" and used[w.pid]:
                self.start.setdefault(w.pid, used[w.pid])
                self.loads.pop(w.pid, None)
            if not w.lim.get("old"):
                # Without swap even the least there is only once, or it would add up from one sharing to the next.
                self.given[w.pid] = min(need + more, max(1 if self._spare_swap() > 0 else 0, left))
                left -= self.given[w.pid]
                bounds[w.pid] = shows[w.pid] + self.given[w.pid]
        old = [w for w in old if w.pid not in bounds]
        left -= UNUSED_MB * len(old)
        if self._bind(running, {**bounds, **self._divide(old, shows, max(0, left))}) and tries:
            self.share(running, tries - 1)

    # Plugins made for 1.0. There was one store for all of them, where one could take a lot for a moment. So they share
    # all that is left up to ALMOST_MB, and each MB is promised to one of them only: whatever they do, the service goes on.
    # What such a process shows is much more than its own part, but both grow alike. `bound` is the most it may show.

    def look(self, at, running):
        """Share again if one of these, or the whole service, has changed much since. Costs little if not."""
        total = self._total()
        changed = None not in (total, self.total) and abs(total - self.total) > SHRUNK_MB
        for w in at:
            if not changed and w.pid in self.shown:
                more = self._shows([w])[w.pid] - self.shown[w.pid]
                changed = not -SHRUNK_MB <= more <= GROWN_MB
        if changed:
            self.share(running)
        elif any(self._past(w) < self.past.get(w.pid, 0) for w in at):
            for w in at:  # Swap has run low meanwhile.
                self._limit(w, self.bound[w.pid])

    def lend(self, running):
        """A call to one of these begins or has ended. Who answers one may borrow what the others do not use."""
        old = [
            w
            for w in running
            if w.lim.get("old") and w.pid in self.bound and not self._is_ending(w)
        ]
        self._lend(running, old)
        if any(
            self._spare(w) < 0 for w in old
        ):  # One keeps more after its call than it was promised.
            self.share(running)

    def _lend(self, running, old):
        calls = [w for w in old if getattr(w, "inflight", 0)]
        if (
            not calls
            and not self.lent
            or calls
            and all(self._spare(w) >= self._wish(w) for w in calls)
        ):
            return
        shows = self._shows(old)
        left = sum(max(0, self.bound[pid] - mb) for pid, mb in shows.items())
        if self._bind(old, self._divide(old, shows, left)):
            self.share(running)

    def _swap(self):
        """MB of swap that are free."""
        try:
            with open(self.proc + "/meminfo") as f:
                return next(int(x.split()[1]) / 1024 for x in f if x.startswith("SwapFree:"))
        except (OSError, ValueError, IndexError, StopIteration):
            return 0

    def _wish(self, w):
        """MB to grow by that one of these would like now. A call that only waits must not leave the others with nothing."""
        return CALL_MB if getattr(w, "inflight", 0) else self._need(w)

    def _spare(self, w):
        return self.bound[w.pid] - self._shows([w])[w.pid]

    def _shows(self, workers):
        """MB each shows now. One that has just ended may not grow any more."""
        return {
            w.pid: 0 if w.os_pid is None else self._data(w.os_pid) or self.bound.get(w.pid, 0)
            for w in workers
        }

    def _data(self, os_pid):
        """MB like VmData, and the stack, in a fifth of the time: this is read with every call."""
        try:
            with open("%s/%d/statm" % (self.proc, os_pid), "rb", 0) as f:
                return int(f.read().split()[5]) * PAGE_MB
        except (OSError, ValueError, IndexError):
            return self._status(os_pid, "VmData")

    def _divide(self, old, shows, left):
        """What each may show if they get all of these MB. `shows` was read first, so what grew meanwhile counts twice."""
        self.lent = any(getattr(w, "inflight", 0) for w in old)
        self.shown.update((w.pid, shows[w.pid]) for w in old)
        least = min(LEFT_MB, left / max(1, len(old)))
        wish = {w.pid: max(least, self._wish(w)) for w in old}
        wanted, there = sum(wish.values()) - least * len(old), left - least * len(old)
        if wanted > there:  # each gets the same part of its wish
            wish = {pid: least + (mb - least) * there / wanted for pid, mb in wish.items()}
        old = sorted(old, key=lambda w: -wish[w.pid])
        for number, w in zip(range(len(old), 0, -1), old):
            self.given[w.pid] = min(w.lim["memory_mb"], max(wish[w.pid], left / number))
            left -= self.given[w.pid]
        return {w.pid: shows[w.pid] + self.given[w.pid] for w in old}

    def _bind(self, workers, bounds):
        """Lower limits come first. One that has just taken what it loses here has taken it from the others.
        New ones come last: they have used nothing yet. True if somebody took more than those after it could give up."""
        taken = 0
        lower = [w for w in workers if bounds[w.pid] < self.bound.get(w.pid, 0)]
        for w in lower:
            self._limit(w, bounds[w.pid])
            taken += max(0, self._shows([w])[w.pid] - bounds[w.pid])
        higher = [w for w in workers if w not in lower]
        for w in sorted(higher, key=lambda w: w.pid not in self.bound):
            most = bounds[w.pid]
            least = self.bound.get(w.pid, most - self.given.get(w.pid, 0))
            self._limit(w, max(least, most - taken))
            taken -= most - self.bound[w.pid]
        return taken > 0.01

    def _hold_the_new(self, workers):
        """Real use cannot be read just now, so nobody gets a share. A new one still gets a limit."""
        for w in workers:
            if w.pid in self.bound or w.os_pid is None:
                continue
            held = self._status(w.os_pid, "VmData")
            if held is not None:
                self._limit(w, (held if w.lim.get("old") else START_MB) + GROWTH_MB)

    def _past(self, w):
        """MB that `w` may take beyond what is free. The service never holds more than its own limit for that: Linux
        moves what was unused for longest to swap, as it did for 1.0. So only while there is plenty of swap."""
        if not w.lim.get("old"):
            return 0
        # Only what lies above SWAP_MB is given away, the same to each, so that all of them together cannot use it up.
        return max(0, min(PAST_MB, self._spare_swap() / max(1, len(self.past))))

    def _spare_swap(self):
        """MB of swap that the real service may use, or less than 0."""
        return -SWAP_MB if self._service() is None else self._swap() - SWAP_MB

    def _limit(self, w, most):
        """`most` is what is promised to it. Only that is counted when memory is shared."""
        self.bound[w.pid] = most
        if w.os_pid is None:
            return
        self.past[w.pid] = self._past(w)
        try:
            self.limit(w.os_pid, (most + self.past[w.pid]) * (1 << 20))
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
            if most < 1:
                return "This plugin needs more memory than there is.", False
            return "This plugin needs more memory than the %d MB it may use." % most, False
        self.needs[w.pid] = min(most, max(self._need(w), had) * 2)
        return "This plugin ran out of memory. Framey is making more room for it: try again.", True

    def call_ran_out(self, w):
        """What to tell the person when a call to one made for 1.0 needed more than there was."""
        if self.past.get(w.pid):
            why = "This needed more memory than there is for one plugin"
        else:
            why = (
                "This needed more than the %d MB of memory that were free for it"
                % self.given.get(w.pid, 0)
            )
        return why + ", so it was not done. The plugin goes on."

    def forget(self, pid):
        for known in (
            self.needs,
            self.loads,
            self.given,
            self.alone,
            self.start,
            self.began,
            self.shown,
            self.past,
            self.bound,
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

    def _claim(self, w):
        """MB set aside for `w` beyond what it uses."""
        if not self._is_ending(w):
            return self._need(w)
        return max(0, min(GROWTH_MB, self.bound.get(w.pid, SERVICE_MB) - self._shows([w])[w.pid]))

    def _need(self, w):
        return min(self.needs.get(w.pid, w.lim.get("claim_mb", GROWTH_MB)), w.lim["memory_mb"])

    def _room(self, workers, used):
        return SERVICE_MB - self._framey(workers) - sum(used.values())

    def _used(self, workers):
        """MB each backend holds or has reserved, which is what Linux counts for its limit."""
        used = {}
        for w in workers:
            data = 0 if w.os_pid is None else self._held(w, "VmData")
            if data is None:
                return None
            first = w.lim.get("start_mb", START_MB)
            least = self.start.get(w.pid, first) if self._is_loading(w) else 0
            used[w.pid] = max(data, least)
        return used

    def _framey(self, workers):
        """MB of the service that are not backends' own: Framey, programs they started, and shared
        memory, which includes files in /tmp where that folder is kept in memory."""
        stat = self._service()
        if stat is None:
            return FRAMEY_MB
        own = (self._held(w, "RssAnon") or 0 for w in workers if w.os_pid is not None)
        return max(FRAMEY_MB, stat["anon"] + stat["shmem"] - sum(own))

    def _total(self):
        stat = self._service()
        return stat and stat["anon"] + stat["shmem"]

    def _service(self):
        """MB of each kind the whole service holds, or None outside the real service."""
        try:
            with open(self._group() + "/memory.stat") as f:
                held = dict(line.split() for line in f)
            return {kind: int(held[kind]) / (1 << 20) for kind in ("anon", "shmem")}
        except (OSError, ValueError, KeyError):
            return None

    def _group(self):
        """Where Linux keeps the numbers of the real service."""
        with open(self.proc + "/self/cgroup") as f:
            path = f.read().strip().rpartition(":")[2]
        if not path.endswith("/framey.service"):
            raise OSError("not the real service")
        return self.cgroups + path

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

    def _held(self, w, key):
        """MB that count as this backend's own: `key` as Linux says it, or its part of what is shared."""
        shown = self._status(w.os_pid, key)
        if not shown or not w.lim.get("old"):
            return shown
        try:
            with open("%s/%d/smaps_rollup" % (self.proc, w.os_pid)) as f:
                return next(int(x.split()[1]) / 1024 for x in f if x.startswith("Pss_Anon:"))
        except (OSError, ValueError, IndexError, StopIteration):
            return shown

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
