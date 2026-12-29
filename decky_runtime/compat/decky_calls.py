"""Lets a Decky backend call take as long as it needs.

Framey ends any backend call after a minute, while Decky plugins may download or
scan for much longer. A call that is not done within REPLY_WITHIN seconds answers
with a ticket. The panel then collects the ticket until the result is ready.

Framey cannot see work that no page is waiting for, so `busy(count)` tells it how
many calls are still running. Otherwise it could rest a plugin in mid-download.

A plugin may also start jobs that no call waits for, such as a timer, and some never end. Those
do not keep it running, but OwnJobs tells Framey about them, so that it rests such a plugin last.
"""

import asyncio
import os

RESULT = "__framey_decky_rpc_result__"
PENDING = "__framey_decky_rpc_pending__"
REPLY_WITHIN = 5
ANSWER_WAITS = 5  # Seconds a finished answer keeps its plugin running until the page collects it.
KEEP = 64
STOP_WITHIN = 2


class OwnJobs:
    """Says how many jobs a plugin runs by itself: `find()` lists them, `tell(count)` reports."""

    def __init__(self, find, tell=None):
        self._find, self._tell = find, tell
        self._known, self._told = set(), 0

    def look(self, _ended=None):
        """Look after a start or a call, which may have begun a job, and when a job ends."""
        if self._tell is None:
            return
        running = set(self._find())
        for job in running - self._known:
            job.add_done_callback(self.look)
        self._known = running
        if len(running) != self._told:
            self._told = len(running)
            try:
                self._tell(self._told)
            except Exception:
                pass  # Framey not hearing this must not end the plugin's work.


class Work:
    """Adds up what each part of a helper is doing: Framey hears one number."""

    def __init__(self, tell=None):
        self._tell, self._counts = tell, {}

    def part(self, name):
        def busy(count):
            self._counts[name] = count
            if self._tell is not None:
                try:
                    self._tell(sum(self._counts.values()))
                except Exception:
                    pass  # Framey not hearing this must not end the plugin's work.

        return busy


class DeckyCalls:
    def __init__(self, invoke, busy=None):
        self._invoke = invoke
        self._busy = busy
        self._jobs = {}
        self._unseen = set()  # Calls that Framey cannot see: running, or with an answer waiting.

    async def start(self, method, args, legacy):
        self._make_room()
        ticket = self._new_ticket()
        self._jobs[ticket] = asyncio.create_task(self._invoke(method, args, legacy))
        return await self.collect(ticket)

    async def collect(self, ticket):
        job = self._jobs.get(ticket) if type(ticket) is int else None
        if job is None:
            raise ValueError("This backend call is no longer available")
        # The job outlives a cancelled wait: closing the panel must not stop a download.
        try:
            await asyncio.wait((job,), timeout=REPLY_WITHIN)
        finally:
            if not job.done() and job not in self._unseen:
                self._unseen.add(job)
                job.add_done_callback(self._keep_answer)
                self._report()
        if not job.done():
            return {PENDING: ticket}
        self._jobs.pop(ticket, None)
        self._seen(job)
        return {RESULT: 1, "value": job.result()}

    def _new_ticket(self):
        """Random, so a ticket from before a restart cannot collect another call's answer."""
        while True:
            ticket = int.from_bytes(os.urandom(6), "big") + 1  # A page's numbers hold 53 bits.
            if ticket not in self._jobs:
                return ticket

    def _keep_answer(self, job):
        if job in self._unseen:
            asyncio.get_running_loop().call_later(ANSWER_WAITS, self._seen, job)

    def _seen(self, job):
        if job in self._unseen:
            self._unseen.discard(job)
            self._report()

    def _report(self):
        if self._busy is not None:
            try:
                self._busy(len(self._unseen))
            except Exception:
                pass  # Framey not hearing this must not end the plugin's work.

    def _make_room(self):
        """Forget the oldest results nobody collected; never drop a running call."""
        for ticket, job in list(self._jobs.items()):
            if len(self._jobs) < KEEP:
                return
            if job.done():
                self._forget(ticket)
        if len(self._jobs) >= KEEP:
            raise RuntimeError("Too many backend calls are still running")

    def _forget(self, ticket):
        job = self._jobs.pop(ticket)
        if not job.cancelled():
            job.exception()  # Read it, so asyncio does not report it as lost.

    async def stop(self):
        running = [job for job in self._jobs.values() if not job.done()]
        for job in running:
            job.cancel()
        if running:
            await asyncio.wait(running, timeout=STOP_WITHIN)
        for ticket in [ticket for ticket, job in self._jobs.items() if job.done()]:
            self._forget(ticket)
        self._jobs.clear()
        if self._unseen:
            self._unseen.clear()
            self._report()
