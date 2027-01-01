"""Functions of a plugin's Python that its page runs by name, for as long as they take: here in Framey's own process.

Front door: Runs. `run` gives what the function gave back, `stop` asks one to end, and `end_program` is for one that does not
listen. The other end is fy_worker_run in the plugin's process. While one is at work, its plugin neither rests nor packs.
Only when none of them has given a sign for SILENT seconds may it rest for another plugin, after all quiet ones.
"""

import asyncio
import time

from fy_backend_rules import BackendError

SILENT = 600.0


class FunctionFailed(BackendError):
    """The function failed, was stopped or ended with its plugin, and that plugin's program is fine."""

    of_function = True


class Runs:
    def __init__(self, supervisor):
        self.sup, self.doors = supervisor, {}

    async def run(self, pid, name, args, one):
        """`one.hear(state, part, text)` is told how far it is, and `one` stands for it in `stop`."""
        sup = self.sup
        # One waits for the start and the others for that one: the line of calls is shorter than what may run at once.
        async with self.doors.setdefault(pid, asyncio.Lock()):
            w = sup.asked(pid, name, args)
            # It has to start first, or is about to end. An ordinary call would wait for that, too.
            enters = w.state != "ready" or w.held or w.stopping or w.uninstalling or sup.renews(pid)
            if enters:
                w = await sup.enter(pid)
            else:
                sup._gate(w)
        number, answer = next(w.ids), asyncio.get_running_loop().create_future()
        w.calls += 1
        w.unasked, w.called, w.heard = False, time.monotonic(), time.monotonic()
        w.pending[number], w.work[number] = answer, one
        sup._cancel_timer(w)
        try:
            try:
                message = {"op": "run", "id": number, "method": name, "args": args}
                if not sup.talk.send(w, message):
                    raise BackendError("exit", "backend is not running")
            finally:
                if enters:
                    sup._release(w)  # It takes no place from the plugin's calls.
            said = await answer
        except BackendError as e:
            if e.code != "exit" or w.state in ("crashed", "failed"):
                raise
            words = "Its plugin was stopped or started again, and this ended with it"
            raise FunctionFailed("exit", words) from None
        finally:
            w.pending.pop(number, None)
            w.work.pop(number, None)
            w.used, w.last_used = next(sup._seq), sup.host.now()
            if not w.work:
                sup._arm(w)
                sup._wake()
        if said.get("ok"):
            return said.get("result")
        error = sup._ran_out(w, sup.talk.failed(said))
        raise FunctionFailed(error.code, error.message, stage=error.stage, trace=error.trace)

    def _of(self, one):
        for w in self.sup._ws.values():
            for number, it in w.work.items():
                if it is one:
                    return w, number
        return None, 0

    def stop(self, one):
        """Asks it to end. False when it has not begun, or is over."""
        w, number = self._of(one)
        if w is None:
            return False
        return self.sup.talk.send(w, {"op": "stop", "id": next(w.ids), "target": number})

    def end_program(self, one):
        """Ends the program of its plugin, and with it all that runs there. The next call starts it again."""
        w, _ = self._of(one)
        if w is not None:
            self.sup._stopper(w, "lru")

    def hear(self, w, said):
        """What the plugin's process says of those that run."""
        w.heard = time.monotonic()
        for it in said if isinstance(said, list) else ():
            try:
                number, state, part, text = it
                one = w.work[number]
            except (TypeError, ValueError, KeyError):
                continue  # It is over, or this is no news.
            one.hear(state, part, text)

    def silent(self, w):
        """Is nothing at work there but functions that have given no sign for long?"""
        others = w.inflight or w.open or w.waiters
        quiet = time.monotonic() - w.heard >= SILENT
        return bool(w.state == "ready" and w.work and not others and quiet)
