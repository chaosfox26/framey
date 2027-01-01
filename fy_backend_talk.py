"""What Framey and the backend of one plugin say to each other: a message out, its answer in, and what it says by itself.

Front door: Talk. `call` runs one call of a plugin and finds out whether a backend that is late still answers at all,
`request` and `send` are for everything else, and `take` gets each message that comes in. Starting and ending a backend
stay with fy_supervisor.
"""

import asyncio

import fy_proto
from fy_backend_process import overloaded
from fy_backend_rules import LIMITS, BackendError

CHECK = "__ping__"  # framey.py calls this while its lock is held, so it never waits for room
PING_GRACE = 2.0


class Talk:
    def __init__(self, supervisor):
        self.sup = supervisor

    async def request(self, w, msg, timeout, taker=None):
        if w.proc is None:
            raise BackendError("exit", "backend is not running")
        rid = msg["id"] = next(w.ids)
        fut = asyncio.get_running_loop().create_future()
        w.pending[rid] = fut
        if taker is not None:
            w.takers[rid] = taker
        try:
            if not self.send(w, msg):
                raise BackendError("exit", "backend is not running")
            done, _ = await asyncio.wait({fut}, timeout=timeout)
            if not done:
                raise asyncio.TimeoutError
            return fut.result()
        finally:
            w.pending.pop(rid, None)
            w.takers.pop(rid, None)
            if not fut.done():
                fut.cancel()

    def send(self, w, msg):
        if w.proc is None or w.deaf:
            return False
        try:
            w.proc.stdin.write(fy_proto.encode(msg, w.lim.get("line_max", fy_proto.LINE_MAX)))
        except fy_proto.ProtocolError as e:
            raise BackendError("too_large", str(e))
        except Exception:
            return False
        if overloaded(w.proc, w.lim.get("line_max", 0)):
            w.deaf, w.why = True, "backend stopped reading its messages and was killed"
            self.sup._task(self.sup.processes.kill(w.proc))
        return True

    async def call(self, w, method, arg, taker=None):
        limit = LIMITS["timeout"][0] if method == CHECK else w.lim["timeout"]
        proc = w.proc
        msg = {"op": "call", "method": method, "arg": arg}
        try:
            rep = await self.request(w, msg, limit, taker)
        except asyncio.CancelledError:
            if "id" in msg:
                self._hung(w, proc, msg["id"])
            raise
        except asyncio.TimeoutError:
            self._hung(w, proc, msg["id"])
            raise BackendError(
                "timeout", "backend call timed out after %g s; module not responding" % limit
            )
        if rep.get("ok"):
            return rep.get("result")
        error = self.failed(rep)
        raise (
            self.sup.memory.call_ran_out(w, error)
            if w.lim.get("old")
            else self.sup._ran_out(w, error)
        )

    def failed(self, rep):
        """The error in an answer."""
        e = rep.get("error") if isinstance(rep.get("error"), dict) else {}
        return BackendError(
            str(e.get("code") or "exception"),
            e.get("message") or "backend error",
            stage=e.get("stage"),
            trace=e.get("trace"),
        )

    def _hung(self, w, proc, rid):
        if w.proc is not proc or w.stopping:
            return
        self.send(w, {"op": "cancel", "id": next(w.ids), "target": rid})
        if w.state == "ready":
            w.state = "hung"
            self.sup._task(self._health(w, proc))

    async def _health(self, w, proc):
        try:
            await self.request(w, {"op": "ping"}, PING_GRACE)
            alive = True
        except (asyncio.TimeoutError, BackendError):
            alive = False
        if w.proc is not proc or w.stopping:
            return
        if alive:
            w.state = "ready"
            self.sup._arm(w)
            self.sup._pump(w)
        else:
            w.why = "backend stopped responding and was killed"
            await self.sup.processes.kill(proc)

    def take(self, w, m):
        rid = m.get("re")
        if isinstance(rid, int) and not isinstance(rid, bool):
            fut = w.pending.get(rid)
            if fut is not None and not fut.done():
                fut.set_result(m)
            elif rid == 0 and isinstance(m.get("error"), dict):
                w.why = str(m["error"].get("message"))[:300]
            return True
        if m.get("ev") == "emit":
            if self.sup._ws.get(w.pid) is w and not self.sup._closed:
                self.sup.events.put(w.pid, m.get("name"), m.get("payload"), m.get("dropped", 0))
            return True
        if m.get("ev") in ("busy", "jobs"):
            count = m.get("count")
            count = count if type(count) is int and count > 0 else 0
            if m["ev"] == "jobs":
                w.told = count
                return True
            w.open = count
            if not w.open:
                self.sup._arm(w)
                self.sup._wake()
            return True
        if m.get("ev") == "work":
            if self.sup.runs:
                self.sup.runs.hear(w, m.get("said"))
            return True
        if m.get("ev") == "programs":
            if self.sup.programs:
                self.sup.programs.look()
            return True
        if "host" in m:
            self.sup.requests.take(w, m)
            return True
        return False
