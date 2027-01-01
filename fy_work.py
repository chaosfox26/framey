"""Functions of a plugin's Python that its page runs by name, for as long as they take: `api.run` and `api.jobs`.

Front door: the method `work`, which answers one message of a page, also of one inside Steam. What it is about stands in `do`:

    run     begin a function. Answers when it is over, or after FIRST seconds with how far it is
    watch   answers as soon as one of these has news. One question for each page, however many functions run
    jobs    which ones there are: those that run, and those whose end no page has heard yet
    heard   a page has the end of these, so they can be forgotten
    end     ask one to end

and `work_stop`, the person's own Stop. A function goes on while its page is closed. fy_backend_run lets it run in the
plugin's process, and fy-work.js shows it to the person. The design: assessment/design/long-jobs.md.
"""

import asyncio
import os
import time

import fy_progress
import fy_proto

FIRST = 0.25
WATCH = 50.0  # Seconds that a question for news stays open.
MOST = 128  # For one plugin, with those that wait: as many as fy_worker_run takes.
KEPT, KEPT_BYTES = 16, 1 << 20  # Ends that no page has heard yet, for one plugin.
# A page may still be about to ask for what ended in these last seconds.
FRESH, FRESH_BYTES = 10.0, 16 << 20
ANSWER = 512 << 10  # More results than this wait for the next answer.
PAGES = 8  # Of one plugin that watch at the same time.
GRACE = 10.0  # So long after the person's Stop the plugin's program is ended.
TEXT = 200


class WorkError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Job:
    def __init__(self, works, pid, name):
        self.works, self.pid, self.name = works, pid, name
        self.number, self.began = os.urandom(8).hex(), time.monotonic()
        self.state, self.part, self.text = "waiting", None, ""
        self.turn, self.result, self.error = 0, None, None
        self.over = self.stopping = False
        self.ended = 0.0
        self.first = True  # The page's first question is still open.
        self.task = None

    def hear(self, state, part, text):
        """From the plugin's process, which may say anything."""
        number = isinstance(part, (int, float)) and not isinstance(part, bool) and 0 <= part <= 1
        self.state = "waiting" if state == "waiting" else "running"
        self.part, self.text = part if number else None, str(text or "")[:TEXT]
        self.works.changed(self)

    def shows(self):
        return "stopping" if self.stopping and not self.over else self.state

    def says(self):
        out = {"job": self.number, "name": self.name, "turn": self.turn, "state": self.shows()}
        out.update(part=self.part, text=self.text)
        if self.error:
            out.update(code=self.error[0], error=self.error[1])
        elif self.over:
            out["result"] = self.result  # As JSON text: the page reads it.
        return out

    def line(self):
        """For Framey's own window."""
        about = {"job": self.number, "plugin": self.pid, "kind": "work"}
        return {**about, "state": self.shows(), "part": self.part, "text": self.text}


class Works:
    def __init__(self, host):
        self.host, self.jobs, self.news = host, {}, {}
        self.pages = {}  # (plugin, page): (this question, what it asks for)
        self.later = set()  # Plugins whose ends are looked at once more, no longer fresh.
        self.shown = fy_progress.shown(host)
        self.shown.sources.append(self.lines)

    async def asked(self, a):
        ways = {"run": self._run, "watch": self._watch}
        ways.update(jobs=self._jobs, heard=self._heard, end=self._end)
        way = ways.get(a.get("do")) if isinstance(a.get("do"), str) else None
        if way is None:
            raise WorkError("bad_request", "Framey does not know this request")
        return await way(a["pid"], a)

    def _of(self, pid):
        return [it for it in self.jobs.values() if it.pid == pid]

    def _one(self, pid, number):
        job = self.jobs.get(number) if isinstance(number, str) else None
        return job if job and job.pid == pid else None

    def _news(self, pid):
        return self.news.setdefault(pid, fy_progress.News())

    async def _run(self, pid, a):
        name, args = a.get("name"), a.get("args")
        if not isinstance(name, str) or not 0 < len(name) <= 128:
            raise WorkError("bad_request", "The name of a function is missing")
        if sum(not it.over for it in self._of(pid)) >= MOST:
            raise WorkError("busy", "%d functions are running or waiting already" % MOST)
        job = Job(self, pid, name)
        self.jobs[job.number] = job
        job.task = asyncio.ensure_future(self._until_over(job, args if args is not None else []))
        self.shown.changed()
        await asyncio.wait({job.task}, timeout=FIRST)
        job.first = False
        if job.over:
            self.jobs.pop(job.number, None)
        return job.says()

    async def _until_over(self, job, args):
        state = "failed"
        try:
            result = await self.host.use("fy_backends").run(self.host, job.pid, job.name, args, job)
            job.result, state = fy_proto.dumps(result), "done"
        except asyncio.CancelledError:
            job.error = "stopped", "It was stopped"
        except Exception as e:
            code = getattr(e, "code", None)
            job.error = str(code or "failed"), str(e) or "It failed"
            if job.stopping and code == "exit":  # The person's Stop ended its program.
                job.error = "stopped", "It was stopped"
        if job.error and job.error[0] == "stopped":
            state = "stopped"
        job.state, job.over, job.ended = state, True, time.monotonic()
        self._tidy(job.pid)
        self.changed(job)

    def changed(self, job):
        job.turn += 1
        if not job.first:
            self._news(job.pid).tell()
        self.shown.changed()

    def _tidy(self, pid):
        """Ends that nobody has heard do not pile up: the oldest go first, and none that a page waits for just now.

        Between two questions of a page nobody seems to wait. So what has just ended stays for a while."""
        waited = {
            number for (who, _), (_, asks) in self.pages.items() if who == pid for number in asks
        }
        over = [it for it in self._of(pid) if it.over and not it.first and it.number not in waited]
        since = time.monotonic() - FRESH
        self._drop([it for it in over if it.ended <= since], KEPT, KEPT_BYTES)
        fresh = [it for it in over if it.ended > since]
        self._drop(fresh, 2 * MOST, FRESH_BYTES)
        if fresh and pid not in self.later:
            self.later.add(pid)
            asyncio.get_running_loop().call_later(FRESH, self._look_again, pid)

    def _look_again(self, pid):
        self.later.discard(pid)
        self._tidy(pid)

    def _drop(self, ends, most, most_bytes):
        size = sum(len(it.result or "") for it in ends)
        while ends and (len(ends) > most or size > most_bytes):
            old = ends.pop(0)
            size -= len(old.result or "")
            del self.jobs[old.number]

    async def _watch(self, pid, a):
        asks = a.get("jobs")
        if not isinstance(asks, dict) or len(asks) > 2 * MOST:
            raise WorkError("bad_request", "Framey does not know this request")
        key, mine = (pid, str(a.get("page"))[:20]), object()
        news, until = self._news(pid), time.monotonic() + WATCH
        self.pages.pop(key, None)  # Its earlier question asked for fewer, so that one ends now.
        others = [it for it in self.pages if it[0] == pid]
        for old in others[: max(0, len(others) + 1 - PAGES)]:
            del self.pages[old]
        self.pages[key] = mine, asks
        news.tell()
        try:
            while self.pages.get(key, (None,))[0] is mine:
                found, left = self._newer(pid, asks), until - time.monotonic()
                if found or left <= 0:
                    return {"jobs": found}
                await news.next(left)
            return {"jobs": []}
        finally:
            if self.pages.get(key, (None,))[0] is mine:
                del self.pages[key]

    def _newer(self, pid, asks):
        found, size = [], 0
        for number, turn in asks.items():
            job = self._one(pid, number)
            if job is None:
                gone = {"code": "gone", "error": "Framey does not know this any more"}
                found.append({"job": number, "state": "gone", **gone})
            elif type(turn) is not int or job.turn > turn:
                size += len(job.result or "")
                if found and size > ANSWER:
                    break
                found.append(job.says())
        return found

    async def _jobs(self, pid, _):
        return {
            "jobs": [{"job": it.number, "name": it.name} for it in self._of(pid) if not it.first]
        }

    async def _heard(self, pid, a):
        for number in a["jobs"] if isinstance(a.get("jobs"), list) else ():
            job = self._one(pid, number)
            if job and job.over:
                del self.jobs[number]
        return {"ok": True}

    async def _end(self, pid, a):
        if job := self._one(pid, a.get("job")):
            self._stop(job)
        return {"ok": True}

    def _runs(self):
        return getattr(self.host.supervisor, "runs", None)

    def _stop(self, job):
        if job.over or job.stopping:
            return
        job.stopping = True
        if not (self._runs() and self._runs().stop(job)):
            job.task.cancel()  # Its plugin's program is still starting.
        self.changed(job)

    def forget(self, pid):
        """Its plugin was turned off, changed or removed. What still runs ends with its program."""
        for job in self._of(pid):
            if job.over:
                del self.jobs[job.number]
        self._news(pid).tell()
        if not self._of(pid):
            del self.news[pid]

    # ---------- what the person sees ----------

    def lines(self):
        """What is over in less than a second is not worth a line."""
        running = [it for it in self.jobs.values() if not it.over]
        old = [it for it in running if time.monotonic() - it.began >= fy_progress.SHOW * 0.9]
        if len(old) < len(running):
            self.shown.changed()  # It looks again for the young ones.
        return [it.line() for it in old]

    async def stopped(self, a):
        """The person pressed Stop. A function that does not listen ends with its plugin's program."""
        job = self.jobs.get(a.get("job")) if isinstance(a.get("job"), str) else None
        if job and not job.over:
            self._stop(job)
            self.host.spawn(self._insist(job))
        return {"ok": True}

    async def _insist(self, job):
        await asyncio.wait({job.task}, timeout=GRACE)
        if not job.over and self._runs():
            self.host.log("[%s] did not stop in time, so its program was ended" % job.pid)
            self._runs().end_program(job)


def of(host):
    if getattr(host, "works", None) is None:
        host.works = Works(host)
    return host.works


async def work(host, arg):
    """fy_access puts in whose page it is."""
    return await of(host).asked(arg)


async def stop(host, arg):
    """The button beside it. Only for Framey's own window: fy_access lets no plugin ask for this."""
    return await of(host).stopped(arg if isinstance(arg, dict) else {})


METHODS = {"work": work, "work_stop": stop}
