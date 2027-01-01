"""Decides which plugin backend may start, which one waits for a place, and which one rests to make room for it.

As many run as fit in memory, or one when the person has chosen that; those made for Framey 1.0 count only for memory.
How much fits, and who rests first, is fy_backend_room's to say. Here it is asked, waited for and done.

Front door: Places. `take` gets a place for a start or says why there is none, `grow` makes room for one that runs and
needs more, and `rest_for` lets one rest for a program of another. `holders` and `only_called` are for a start that
nobody asked for. `changed` is told of the person's choice. `look` finds the programs that backends run, because one with
a program never rests for another.
"""

import asyncio
import importlib
import math

from fy_backend_room import at_work, title
from fy_backend_rules import BackendError

SLOT_WAIT = 5.0
PAGE_WAIT = (
    0.3  # Seconds for Framey's window to say whose page is open. Without an answer nobody's is.
)
FOR_LONG = 24 * 3600  # Seconds. Whoever sleeps this long is woken when something ends.
ALONE = "Rested, because only one plugin may run at a time."


class Places:
    """The supervisor keeps the backends, starts and stops them, and says when a place has become free."""

    def __init__(self, supervisor):
        self.sup, self.memory = supervisor, supervisor.memory
        self.looked = False  # did the last look for programs succeed?
        try:
            self.packs = importlib.import_module("fy_backend_pack").Packs(supervisor)
        except Exception as e:  # Plugins rest a little sooner then.
            self.packs = None
            supervisor.host.log("fy_backend_pack unavailable: %r" % e)
        self.following = None  # the task in which those that run follow a new choice of the person

    def most(self):
        """One, when the person has chosen that. The setting was a number up to 3 once; any other means as many as fit."""
        try:
            value = self.sup.host.settings()["prefs"]["workers_max"]
        except (KeyError, TypeError, AttributeError):
            return math.inf
        return 1 if type(value) is int and value == 1 else math.inf

    def taken(self):
        return sum(not x.lim.get("old") for x in self.sup._running())

    def holders(self, w):
        """Before anybody calls it, it may start only into what is free. None when it may, else the names of those who
        use that room."""
        if self.sup.splits and w.os_pid is None and not w.lim.get("old"):
            self.sup.splits.plan(w)
        return self.memory.holders(self.sup._running(), w, self.only_called())

    def only_called(self):
        """Is there never a place for one that nobody has called? The only one is kept free."""
        return self.most() < 2

    def changed(self):
        """The person chose one plugin at a time, or no longer. That counts for those that run too."""
        if self.only_called() and (self.following is None or self.following.done()):
            self.following = self.sup._task(self._only_one())

    async def _only_one(self):
        """All rest but the one used last. Whoever is at work finishes first, and nothing asks again until something ends."""

        def free(x):
            return self.sup._quiet(x) and x.program is None

        while self.only_called() and not self.sup._closed:
            await self.look()
            there = [x for x in self.sup._running() if not x.lim.get("old")]
            last = max(there, key=lambda x: (not free(x), not x.unasked, x.used), default=None)
            others = [x for x in there if x is not last]
            if not others:
                return
            if resting := [x for x in others if free(x) and self.looked]:
                for x in resting:
                    x.note = ALONE
                await asyncio.wait([self.sup._stopper(x, "lru") for x in resting])
                continue
            ends = [self.sup._freed_by(asyncio.get_running_loop().time() + FOR_LONG)]
            ends += [self.sup.processes.program_ended(*x.program[::2]) for x in there if x.program]
            ends = [asyncio.ensure_future(it) for it in ends]
            try:
                await asyncio.wait(ends, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for it in ends:
                    it.cancel()

    async def look(self):
        """For programs of their own; only when somebody may have to rest."""
        running = self.sup._running
        workers = {x.os_pid: x.pid for x in running() if x.os_pid is not None}
        try:
            found = await self.sup.processes.programs(workers)
        except Exception as e:  # nobody rests then, and nobody waits for good because of it
            self.sup.host.log("Framey could not look for programs of plugins: %s" % e)
            found = None
        self.looked = found is not None
        if found is not None:
            for x in running():
                x.program = found.get(x.pid)
        return self.looked

    async def pack_for(self, w):
        """Before anybody rests for `w`: do quiet ones have memory that they do not use? True if one packed some."""
        return self.packs is not None and await self.packs.make_room(w)

    async def _look_who(self):
        """Before one is chosen to rest: which run programs, and whose page is open."""

        async def page():
            ask = getattr(self.sup.host, "open_plugin", None)
            try:
                return await asyncio.wait_for(ask(), PAGE_WAIT) if ask else ""
            except Exception:
                return ""

        shown, _ = await asyncio.gather(page(), self.look())
        for x in self.sup._ws.values():
            x.shown = x.pid == shown

    def _victim(self, w, waited=False, crowded=False):
        """Never one with a call, and for memory never one that stays. When the person has chosen one at a time
        (`crowded`), that comes first. And nobody rests while only Framey itself wants `w`."""
        if not self.looked or w.unasked and len(w.checks) == len(w.waiters):
            return None, None
        quiet = [
            x
            for x in self.sup._ws.values()
            if x is not w
            and (self.sup._quiet(x) or self.sup.runs and self.sup.runs.silent(x))
            and not x.lim.get("old")
            and (crowded or not x.stays)
        ]
        return self.memory.victim(quiet, waited)

    async def _rest(self, victim, w, waited=False):
        victim.note = "Rested to make room for %s." % title(w)
        stopper = self.sup._stopper(victim, "lru")
        victim.cut_short = waited
        await self.sup._join(stopper)

    async def rest_for(self, w, over):
        """Let an idle plugin rest, if a program of `w` gets the `over` MB from it that it needs. Else False."""
        await self._look_who()
        victim, _ = self._victim(w, True)
        if victim is None or self.memory.gives(victim) < over:
            return False
        await self._rest(victim, w, True)
        return True

    async def grow(self, w):
        await self._look_who()
        await self.pack_for(w)
        while w.state == "ready" and self.memory.refusal(self.sup._running(), w):
            victim, _ = self._victim(w)
            if victim is None:
                break
            await self._rest(victim, w)
            await (
                self._look_who()
            )  # that took a moment, and the next one may have started a program
        self.memory.share(self.sup._running())

    async def take(self, w, epoch):
        """Returns once `w` has a place, or raises why not. `epoch`: it is not wanted any more once that has changed."""
        evicted = []
        try:
            await self._make_room(w, epoch, evicted)
        finally:
            w.note = None
            for victim in evicted:
                victim.evicted = False
                self.sup._pump(victim)

    async def _make_room(self, w, epoch, evicted):
        loop, running = asyncio.get_running_loop(), self.sup._running
        end, looked = loop.time() + SLOT_WAIT, False
        while True:
            refusal = self.memory.refusal(running(), w)
            if refusal is None and (w.lim.get("old") or self.taken() < self.most()):
                was, w.state = w.state, "starting"
                self.memory.share(running())  # what it starts with is set aside from now on
                refusal = self.memory.refusal(running(), w)
                if refusal is None:
                    return
                w.state = was  # another has taken it at this very moment
                self.memory.share(running())
            if self.sup._gone(w, epoch):
                raise self.sup._stopped()
            if not looked:
                await self._look_who()
                looked = True
                continue
            if refusal and refusal[1] and await self.pack_for(w):
                looked = False
                continue
            waited = loop.time() >= end
            crowded = refusal is None  # memory is fine: only the number of plugins is in the way
            victim, why = self._victim(w, waited or crowded, crowded)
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
            others = [x for x in running() if x is not w]
            error = BackendError(error.code, error.message + at_work(others))
            if (
                not may_wait
                or waited
                or not (w.renewing or any(x not in w.checks for x in w.waiters))
            ):
                raise error
            w.note = "Waiting for room. It starts by itself in a few seconds."
            looked = False
            await self.sup._freed_by(end)
