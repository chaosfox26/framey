"""Says whether one more backend fits in memory, and puts running out of it into words.

fy_backend_memory shares out what is really free. While that module is missing or broken, or where
real use cannot be read, the sizes the plugins declare are added up instead.
"""

import importlib
import re

from fy_backend_rules import MEMORY_SUM, BackendError

RAN_OUT = re.compile(
    r"\bMemoryError\b|can't start new thread|Cannot allocate memory|\bbad_alloc\b"
    r"|memory allocation of \d+ bytes failed"
)
KEEPS_ON = "This plugin ran out of memory %d times in a few minutes, so Framey stopped making room."
NEEDS_MORE = "This plugin needs more memory than the %d MB it may use."


TRIES = 5


def about_memory(error):
    return RAN_OUT.search("%s %s" % (error.message, error.trace or "")) is not None


class MoreMemory(BackendError):
    """A backend ran out of memory, and its next start gets more."""


def _declared(w):
    return w.lim.get("counts_mb", w.lim["memory_mb"])


def title(w):
    return str(w.meta.get("name") or w.pid)[:40]


def at_work(workers):
    """Which of these plugins run programs of their own, in words, or nothing."""
    return "".join(
        " %s runs a program of its own (%s)." % (title(w), w.program[1])
        for w in workers
        if w.program is not None
    )


def watching(supervisor):
    """What looks at programs that Framey fetched, or None: plugins work without it."""
    try:
        return importlib.import_module("fy_backend_programs").Watch(supervisor)
    except Exception as e:
        supervisor.host.log("fy_backend_programs unavailable: %r" % e)
        return None


class Room:
    """Workers have a `pid`, `os_pid`, `meta`, `state` and `lim`, as the supervisor keeps them."""

    def __init__(self, log):
        self.log, self.shares, self.failed = log, None, None
        try:
            self.shares = importlib.import_module("fy_backend_memory").MemoryShares()
        except Exception as e:
            self._declared_only(e)

    def refusal(self, running, w):
        """None when `w` fits beside `running`, else (the error, whether waiting may help)."""
        others = [x for x in running if x is not w]
        fits = self._ask("fits", others, w)
        if fits:
            return None
        if fits is None:
            used = sum(map(_declared, others))
            if used + _declared(w) <= MEMORY_SUM:
                return None
            words = "memory limit reached: running modules use %d MB of %d MB" % (used, MEMORY_SUM)
            return BackendError("memory", words), False
        words = (
            "Not enough free memory to start this plugin while others are busy: %s. "
            "Try again when they are done, or turn one off." % ", ".join(map(title, others))
        )
        return BackendError("memory", words), True

    def holders(self, running, w, crowded):
        """The names of those in whose place `w` would have to start, or None when it fits. `crowded`: the number of
        plugins is in the way. Those made for 1.0 do not count for that, only for memory."""
        refusal = self.refusal(running, w)
        if refusal or crowded:
            return [title(x) for x in running if x is not w and (refusal or not x.lim.get("old"))]
        return None

    def victim(self, quiet, waited=False):
        """(which of these to stop to make room, None), or (None, why nobody or None).

        Never one with a program that runs: that may be putting a person's files back. But one that Framey started early
        and nobody has asked for anything goes first and at once, whatever it runs.
        For the others fy_backend_memory owns the rule. `waited`: a start has waited for room and still needs it.
        """
        unasked = [x for x in quiet if x.unasked]
        if unasked and not getattr(self.shares, "full", None):
            return unasked[-1], None
        idle = [x for x in quiet if x.program is None]
        if hasattr(self.shares, "rests_first"):
            found = self._ask("rests_first", idle, *([True] if waited else []))
            if found is not None:
                return found
        pool = [x for x in idle if not x.lim["keepalive"]] or idle
        return (min(pool, key=lambda x: (x.program is not None, x.used)) if pool else None), None

    def began(self, w):
        """When its program started, by the clock that only goes forward, or 0 when unknown."""
        number, since = getattr(self.shares, "began", {}).get(w.pid, (None, 0))
        return since if number == w.os_pid else 0

    def takes(self, w):
        """MB it held when memory was last shared, or None."""
        return round(getattr(self.shares, "took", {}).get(w.pid, 0)) or None

    def share(self, running):
        """Give every running backend its part of what is free now."""
        self._ask("share", running)

    def look(self, at, running):
        """Share again if one of these plugins made for 1.0 has grown."""
        self._ask("look", at, running)

    def fetched(self, running):
        """What programs that Framey fetched take, and which of them has to end: see fy_backend_memory."""
        return self._ask("fetched", running)

    def gives(self, w):
        """MB that are free once this backend rests, 0 when unknown."""
        return self._ask("gives", w) or 0

    def lend(self, running):
        """A call to a plugin made for 1.0 begins or has ended."""
        self._ask("lend", running)

    def call_ran_out(self, w, error):
        """`error` in words if a call to a plugin made for 1.0 ran out of memory. The plugin itself goes on."""
        if not about_memory(error):
            return error
        words = self._ask("call_ran_out", w) or NEEDS_MORE % w.lim["memory_mb"]
        self.log("[%s] a call ran out of memory: %s" % (w.pid, words))
        return BackendError("memory", words, stage=error.stage, trace=error.trace)

    def forget(self, pid):
        self._ask("forget", pid)

    def ran_out(self, w, error, before=0):
        """`error` in words if memory ran out: MoreMemory when the next start gets more.

        Call it once for each failure, since each call asks for more. `before` says how often that
        has happened lately, so that a plugin that never has enough is not given more for ever.
        """
        if not about_memory(error):
            return error
        if before >= TRIES:
            words, again = KEEPS_ON % before, False
        else:
            found = self._ask("ran_out", w, "MemoryError: %s" % error.message)
            words, again = found or (NEEDS_MORE % w.lim["memory_mb"], False)
        kind = MoreMemory if again else BackendError
        return kind("memory", words, stage=error.stage, trace=error.trace)

    def _ask(self, name, *args):
        if self.shares is None:
            return None
        try:
            return getattr(self.shares, name)(*args)
        except Exception as e:
            # Only this once: without shares nobody would be held to a limit any more.
            if repr(e) != self.failed:
                self.failed = repr(e)
                self.log("fy_backend_memory: %s failed: %r" % (name, e))
            return None

    def _declared_only(self, error):
        self.shares = None
        self.log("fy_backend_memory unavailable (%r): adding up declared sizes instead" % error)
