"""Notices when Steam's page freezes while a plugin works in it, and ends the freeze. whose.py says whose code it is.

It runs only while a room is open, and for five minutes after one was closed. watch() asks for a sign of life; `told(what, plugin)` hears what happened:

  "news"        the rooms have something new to say
  "stopped"     this plugin froze Steam and was taken out
  "all"         Steam was stuck, it is not certain why, and every room was taken out
  "no drawing"  Steam answers again but cannot draw, or no longer hears of changed values: it needs a restart
  "stuck"       Steam is stuck although no room is left: it needs a restart
  "silent"      Steam does not even obey a halt; nothing was stopped
  "answers"     after "silent": it does again

watch() returns "gone" when the page, or the host in it, is gone, and "emptied" when no room is left.
"""

import asyncio
import dataclasses
import json
import os
import time

from . import whose
from .line import Closed

HOST = "window.__frameyRooms"


@dataclasses.dataclass(frozen=True)
class Times:
    """Seconds. The reasons for each are in the design, part 4."""

    ask: float = 30
    young: float = 60  # So long after a plugin was let in, when most of them do their first work,
    ask_young: float = 3  # it asks more often. Nobody else is asked at rest.
    answer: float = 5
    patient: float = 15  # The answer's limit while Steam wakes or loads,
    quiet: float = 60  # which is this long.
    halt: float = 3
    look_again: float = 10
    last_resort: float = 60
    draw: float = 1
    step: float = 1  # A function that takes longer has not come back,
    look: float = 10  # and a look at who is stuck ends after this.
    stay: float = 300  # On watch after a room was closed, also when none is left


class Clock:
    """Linux's clock that also counts sleep, so a question that fell due during sleep is asked on waking."""

    def __init__(self):
        self._kind = getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)

    def now(self):
        return time.clock_gettime(self._kind)

    def slept(self):
        return self.now() - time.monotonic()

    async def wait(self, seconds, early):
        """Wait, or until `early` is set. True when the headset slept meanwhile."""
        before = self.slept()
        if hasattr(os, "timerfd_create"):
            await self._alarm(seconds, early)
        else:  # Python before 3.13. Then the first question after sleep comes up to `seconds` later.
            await _first(early.wait(), seconds)
        return self.slept() - before > 1

    @staticmethod
    async def _alarm(seconds, early):
        loop, rang = asyncio.get_running_loop(), asyncio.Event()
        alarm = os.timerfd_create(time.CLOCK_BOOTTIME, flags=os.TFD_NONBLOCK | os.TFD_CLOEXEC)
        try:
            os.timerfd_settime(alarm, initial=max(seconds, 0.001))
            loop.add_reader(alarm, rang.set)
            waits = [asyncio.ensure_future(it.wait()) for it in (early, rang)]
            try:
                await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for wait in waits:
                    wait.cancel()
                loop.remove_reader(alarm)
        finally:
            os.close(alarm)


async def _first(wait, seconds):
    try:
        await asyncio.wait_for(wait, seconds)
    except asyncio.TimeoutError:
        pass


async def answered(future, seconds):
    """Did it come in time? The question stays open either way. Raises Closed when the page is gone."""
    await asyncio.wait([future], timeout=max(seconds, 0))
    if not future.done():
        return False
    if isinstance(future.exception(), Closed):
        raise future.exception()
    return True


async def take_out(line, times, plugins=None, *, cut, leave=False):
    """Take out these plugins' rooms, or all, without running any of their code. While the page is halted, if it
    obeys, so that nothing comes in between; the page goes on afterwards.

    `cut`: also end the code that runs now. Only for a plugin's code, or as the last resort: Steam's own work is lost
    half way. `leave`: the host goes too, as soon as the page has time."""
    names = "undefined" if plugins is None else json.dumps(plugins)
    try:
        await line.halt(times.halt)
        done = await line.start(
            "%s?.drop(%s, %s)" % (HOST, names, json.dumps(leave)), awaitPromise=False, timeout=2000
        )
        await answered(done, times.halt)
    finally:
        if cut:
            await line.send("Runtime.terminateExecution")  # Answers only after the page goes on.
        await line.go_on()


class Watcher:
    def __init__(
        self,
        line,
        service,
        told,
        *,
        empty,
        suspect=lambda: None,
        times=None,
        clock=None,
        page_age=1e9,
    ):
        """`suspect()`: whose code in another of Steam's windows has not come back, or None. No halt reaches that."""
        self.line, self.told, self._empty, self._suspect = line, told, empty, suspect
        self.busy = False  # With a freeze. Then it ends by itself once no room is left.
        self.left = False  # Was a room closed on this page? Its plugin may have left code in Steam.
        self.times, self.clock = times or Times(), clock or Clock()
        self._pulse = "%s?.service===%s?%s.pulse():0" % (HOST, service, HOST)
        self._soon, self._turn = asyncio.Event(), None
        self._patient_until = self.clock.now() + self.times.quiet - page_age
        self._stay_until = self._young_until = 0

    def soon(self):
        """Ask now, and often for a while: a plugin is being turned on."""
        self._young_until = self.clock.now() + self.times.young
        self._soon.set()

    def keep_watch(self):
        """A room was closed on this page, and its plugin may have left something in Steam that loops later. So it
        watches for a while more, also when no room is left."""
        self.left, self._stay_until = True, self.clock.now() + self.times.stay

    def staying(self):
        return self.clock.now() < self._stay_until

    def _patient(self):
        return self.clock.now() < self._patient_until

    async def watch(self):
        try:
            while True:
                self._soon.clear()
                if not await self._ask():
                    return "gone"
                young = self.clock.now() < self._young_until
                wait = min(self.times.ask, self.times.ask_young) if young else self.times.ask
                if self._empty():
                    if not self.staying():
                        return "emptied"
                    wait = min(wait, self._stay_until - self.clock.now())
                if await self.clock.wait(wait, self._soon):
                    self._patient_until = self.clock.now() + self.times.quiet
        except Closed:
            return "gone"

    async def _question(self):
        """A sign of life. The page answers it only when it has come to its next piece of work: an answer that a
        halted page could give would prove nothing."""
        return await self.line.start(self._pulse)

    async def _ask(self):
        """One question. False when the host is no longer there."""
        asked = await self._question()
        if not await answered(asked, self.times.patient if self._patient() else self.times.answer):
            self.busy = True
            asked = await self._freeze(asked)
            self.busy = False
        if not asked.done():
            return self._empty()
        if asked.exception():
            asked = await self._question()
            if not await answered(asked, self.times.patient) or asked.exception():
                return False
        turn, self._turn = self._turn, asked.result()
        if self._turn and self._turn != turn:
            await self.told("news", None)
        return bool(self._turn)

    async def _freeze(self, asked):
        """Until Steam answers. Returns the question it answered, or the open one when Steam has to be restarted.
        Only a plugin's code is ever ended, or, after a whole minute, whatever runs."""
        first = silent = None
        ended = False
        while not asked.done():
            found = await whose.look(self.line, asked, self.times)
            if found.what == "answers":
                break
            if found.what == "silent" and silent is not None and (pid := self._suspect()):
                found = whose.Found("plugin", pid)
            if found.what == "plugin":
                named = None if found.plugin is None else [found.plugin]
                await take_out(self.line, self.times, named, cut=True)
                ended = True
                self.keep_watch()
                await self.told("stopped" if named else "all", found.plugin)
                asked = await self._question()  # Ending the loop may have taken the old one along.
                if await answered(asked, self.times.answer):
                    await self._can_draw()
                    return asked
                continue
            if found.what == "silent":
                if silent is None:
                    silent = self.clock.now()
                    await self.told("silent", None)
                # Perhaps the page was replaced unseen. A new one answers a new question and never the old.
                again = await self._question()
                if await answered(again, self.times.look_again):
                    if asked.done():
                        break
                    return again
                # The browser does not halt code whose frame is gone. Only then is it cut unseen.
                since = silent if self.left else None
            else:
                since = first = self.clock.now() if first is None else first
            if (
                since is not None
                and self.clock.now() - since >= self.times.last_resort
                and not self._patient()
            ):
                await take_out(self.line, self.times, cut=True)
                self.keep_watch()
                await self.told("all", None)
                return await self._after_all()
            if found.what == "steam":
                await self.line.go_on()
                await answered(asked, self.times.look_again)
        if silent is not None:
            await self.told("answers", None)
        if ended:  # It took Steam a while to answer after that.
            await self._can_draw()
        return asked

    async def _after_all(self):
        asked = await self._question()
        if await answered(asked, self.times.answer):
            # What made Steam stick may still be in its data. No room is left to blame for the next time.
            await self.clock.wait(self.times.look_again, asyncio.Event())
            asked = await self._question()
            if await answered(asked, self.times.answer):
                await self._can_draw()
                return asked
        await self._hurt("stuck")
        return asked

    async def _hurt(self, how):
        """Only a restart of Steam helps now, so there is nothing left to watch for."""
        self._stay_until = 0
        await self.told(how, None)

    async def _can_draw(self):
        """A loop that was ended while Steam drew leaves a page that answers but never draws again. One that was ended
        inside a change of Steam's values leaves a page where nobody hears of any change; draws() asks that too."""
        if await answered(await self.line.start(HOST + "?.raise()"), self.times.answer):
            await asyncio.sleep(self.times.draw)
            drawn = await self.line.start(HOST + "?.draws()")
            if (
                await answered(drawn, self.times.answer)
                and not drawn.exception()
                and drawn.result() is False
            ):
                await self._hurt("no drawing")
