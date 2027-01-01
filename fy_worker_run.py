"""In a plugin's own process: the functions of its backend.py that its page runs by name, for as long as they take.

Front door: `run` begins one, and is answered when that is over. `Runs.stop` comes from Framey too, `Runs.progress` from the
plugin itself, and `Runs.end` is for when the plugin ends. An `async def` runs in the plugin's loop, a `def` in a thread of
its own. fy_worker loads this with the first one.
"""

import asyncio
import collections
import contextvars
import inspect
import threading
import time

import fy_proto

AT_ONCE, WAITING = 32, 96
SAY = 0.25  # Seconds between two pieces of news, all functions together.
SIGN = 60.0  # A function that says the same again is alive: Framey hears that this often.
TEXT = 200
STACK = 512 << 10  # Linux counts it as the plugin's memory: 32 of them are 16 MB.
JOB = contextvars.ContextVar("framey_job", default=None)


def run(worker, base, number, message):
    """`base` is the module fy_worker, which may be the program itself and so have another name."""
    try:
        if not worker.ready:
            raise base.failure("not_ready", "backend is not started")
        worker.runs = worker.runs or Runs(worker, base)
        worker.runs.start(number, message.get("method"), message.get("args"))
    except base.Fail as fail:
        worker.reply(number, err=fail.err)
    except MemoryError:
        worker.short_of_memory(number)


class Job:
    def __init__(self, number, func, args):
        self.number, self.func, self.args = number, func, args
        self.part, self.text = None, ""
        self.task = None
        self.waited = self.began = self.stopping = self.threaded = self.over = False
        self.said = time.monotonic()
        self.told = set()  # The threads that have heard that it is to stop.

    def line(self):
        return [self.number, "running" if self.task else "waiting", self.part, self.text]


class Runs:
    def __init__(self, worker, base):
        self.w, self.base, self.loop = worker, base, worker.loop
        self.stopped = base.Rpc.Stopped
        self.jobs, self.line, self.running = {}, collections.deque(), 0
        self.lock, self.changed, self.timed = threading.Lock(), {}, False
        self.next = 0.0
        self.home = threading.get_ident()
        if small := worker.gives_back and base.optional("fy_give_back"):
            small.keep_small()  # Each thread takes 0.6 MB then and not 2.6, so that 32 of them fit.

    def start(self, number, name, args):
        func = self._function(name)
        if len(self.jobs) >= AT_ONCE + WAITING:
            raise self.base.failure("busy", "%d are running or waiting already" % len(self.jobs))
        job = self.jobs[number] = Job(number, func, args if isinstance(args, list) else [])
        self.line.append(job)
        self._begin()
        if job.task is None:
            job.waited = True
            self._news(job)

    def stop(self, number):
        """Asks it to end. False when there is none."""
        job = self.jobs.get(number) if type(number) is int else None
        if job is None:
            return False
        if not job.stopping:  # A second time would interrupt its tidying up.
            job.stopping = True
            if job.task is None:
                self.line.remove(job)
                self._end(job, None, self._was_stopped())
            elif job.began and not job.threaded:
                job.task.cancel()
        return True

    async def end(self, limit):
        """Asks all of them to end, and waits that long."""
        for number in tuple(self.jobs):
            self.stop(number)
        if tasks := [job.task for job in self.jobs.values()]:
            await asyncio.wait(tasks, timeout=limit)

    def progress(self, part, text):
        """What the function that calls this has to say. False outside of one. May be called from any thread."""
        if isinstance(part, str) and text is None:
            part, text = None, part
        if part is not None:
            part = share(part)
        job, here = JOB.get(), threading.get_ident()
        if job is None:
            return False
        if job.stopping and here != self.home and here not in job.told:
            job.told.add(here)
            raise self.stopped("It was asked to stop")
        with self.lock:
            if job.over:
                return False
            before = job.part, job.text
            job.part = job.part if part is None else part
            job.text = job.text if text is None else str(text)[:TEXT]
            now = time.monotonic()
            changed = before != (job.part, job.text) or now - job.said >= SIGN
            job.said = now if changed else job.said
        if changed:
            self._news(job)
        return True

    def _names(self):
        """What the page may run: what `__all__` names, or else the public functions written in this file itself."""
        inside, own = vars(self.w.mod), getattr(self.w.mod, "__all__", None)
        if isinstance(own, (list, tuple)):
            names = [name for name in own if isinstance(name, str)]
        else:
            names = [
                name
                for name, it in inside.items()
                if name[:1] != "_" and getattr(it, "__module__", None) == self.w.mod.__name__
            ]
        return [
            name
            for name in names
            if name not in self.base.HOOKS
            and callable(inside.get(name))
            and not inspect.isclass(inside[name])
        ]

    def _function(self, name):
        names = self._names()
        if isinstance(name, str) and name in names:
            return getattr(self.w.mod, name)
        if isinstance(name, str) and callable(getattr(self.w.mod, name, None)):
            words = (
                'The page cannot run "%s". It runs functions that are written in backend.py itself and do not begin '
                'with "_", or those that __all__ names there' % name[:60]
            )
        else:
            import difflib  # Only for a mistake.

            words = "backend.py has no function %s." % fy_proto.dumps(str(name)[:60])
            if near := difflib.get_close_matches(str(name)[:60], names, 1):
                words += ' Did you mean "%s"?' % near[0]
        raise self.base.failure("no_function", words)

    def _begin(self):
        while self.line and self.running < AT_ONCE:
            job = self.line.popleft()
            self.running += 1
            job.task = self.loop.create_task(self._run(job))
            if job.waited:
                self._news(job)

    async def _run(self, job):
        JOB.set(job)
        result = error = None
        try:
            if job.stopping:
                raise asyncio.CancelledError
            job.began = True
            result = self.base.fitting(await self._result(job))
        except asyncio.CancelledError:
            error = self._was_stopped()
        except (SystemExit, KeyboardInterrupt):
            error = fy_proto.error("exit", "backend called exit")
        except self.base.Fail as fail:
            error = fail.err
        except Exception as e:
            error = self._described(e)
        self.running -= 1
        self._end(job, result, error)
        self._begin()

    async def _result(self, job):
        if inspect.iscoroutinefunction(job.func):
            return await job.func(*job.args)
        done, context = self.loop.create_future(), contextvars.copy_context()

        def work():
            try:
                said = context.run(job.func, *job.args), None
            except BaseException as e:
                said = None, e
            try:
                self.loop.call_soon_threadsafe(done.set_result, said)
            except RuntimeError:
                pass  # The plugin is ending.
            except MemoryError:  # Nobody would ever hear that it is over.
                self.base.leave(fy_proto.EXIT_MEMORY)

        job.threaded = True
        start_thread(work)
        result, error = await done
        job.threaded = False
        if error is not None:
            raise error
        return await result if inspect.isawaitable(result) else result

    def _described(self, error):
        try:
            said = self.base.describe(error)
        except MemoryError:
            return fy_proto.error("exception", "MemoryError")
        own = getattr(self.w.sdk_module, "FrameyApiError", None)
        if own is not None and isinstance(error, own):
            said["code"] = error.code[:40]
        return said

    def _was_stopped(self):
        return fy_proto.error("stopped", "It was stopped")

    def _end(self, job, result, error):
        with self.lock:
            job.over = True
            self.changed.pop(job.number, None)
        self.jobs.pop(job.number, None)
        self.w.reply(job.number, result, error)

    def _news(self, job):
        with self.lock:
            if job.over:
                return
            self.changed[job.number] = job
            first, self.timed = not self.timed, True
        if first:
            try:
                self.loop.call_soon_threadsafe(self._later)
            except RuntimeError:
                pass  # The plugin is ending.

    def _later(self):
        self.loop.call_later(max(0, self.next - self.loop.time()), self._say)

    def _say(self):
        with self.lock:
            said = [job.line() for job in self.changed.values()]
            self.changed.clear()
            self.timed = False
        self.next = self.loop.time() + SAY
        if said:
            self.w.write({"ev": "work", "said": said})


def share(part):
    """How much is done, from 0 to 1. A little over is a sum that did not come out even, not a mistake."""
    if isinstance(part, bool) or not isinstance(part, (int, float)) or not part < 2:
        raise ValueError("progress() takes a number from 0 to 1: 40% is 0.4")
    return round(min(max(part, 0), 1), 4)


def start_thread(work):
    before = threading.stack_size(STACK)
    try:
        threading.Thread(target=work, daemon=True).start()
    except RuntimeError as e:
        raise MemoryError from e  # Linux gave it no room.
    finally:
        threading.stack_size(before)
