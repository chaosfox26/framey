"""Answers what a backend asks Framey for: the network, files, media and the log."""

import asyncio
import inspect
import weakref

import fy_proto
from fy_backend_rules import BackendError

HOST_OPS = ("fetch", "resource", "files", "log", "steam_message", "headset")
HOST_TIMEOUT = 65.0
HOST_MAX = 4
# A large download, news about it and its end. A question for news stays open, so these take none of the places above.
FOLLOWS, FOLLOWS_MAX = ("download", "watch", "end"), 16


def follows(op, arg):
    return op == "fetch" and isinstance(arg, dict) and arg.get("do") in FOLLOWS


class Requests:
    """Takes the requests of all backends. `known(w)`: this backend's plugin is still there.

    `w.takers` has, by call, who takes an answer of a plugin made for 1.0 that comes in parts.
    """

    def __init__(self, host, send, task, known):
        self.host, self._send, self._task, self._known = host, send, task, known
        self._following = weakref.WeakSet()

    def take(self, w, m):
        op, rid = m.get("host"), m.get("id")
        beside = follows(op, m.get("arg"))
        running = sum((task in self._following) is beside for task in w.host_tasks)
        if not isinstance(rid, int) or isinstance(rid, bool):
            return
        if op == "part" and w.lim.get("old"):
            self._task(self._pass_on(w, w.proc, rid, m.get("arg")))
        elif not self._known(w):
            self._reply(w, rid, error=fy_proto.error("unavailable", "module removed"))
        elif op not in HOST_OPS:
            self._reply(w, rid, error=fy_proto.error("bad_op", "unknown host call"))
        elif running >= (FOLLOWS_MAX if beside else HOST_MAX):
            self._reply(w, rid, error=fy_proto.error("busy", "too many host calls running"))
        else:
            task = self._task(self._run(w, w.proc, op, rid, m.get("arg")))
            w.host_tasks.add(task)
            if beside:
                self._following.add(task)
            task.add_done_callback(w.host_tasks.discard)

    def _reply(self, w, rid, result=None, error=None):
        msg = {"op": "host_reply", "id": rid, "ok": error is None}
        msg["error" if error else "result"] = error or result
        self._send(w, msg)

    async def _pass_on(self, w, proc, rid, arg):
        """The backend sends the next part once this one is on its way to the page."""
        error = None
        try:
            call, text = arg
            await w.takers[call](text)
        except Exception as e:
            error = fy_proto.error("too_large", "nobody takes an answer of this size: %r" % e)
        if w.proc is proc:
            self._reply(w, rid, True, error)

    async def _run(self, w, proc, op, rid, arg):
        result, error = await answer(self.host, w.pid, op, arg)
        if w.proc is proc:
            self._reply(w, rid, result, error)


async def answer(host, pid, op, arg):
    """Run one request for `pid` and return (result, error); exactly one of them is meant."""
    try:
        call = host.hostcalls[op]
    except (KeyError, AttributeError, TypeError):
        return None, fy_proto.error("unavailable", "%s is not available" % op)
    try:
        result = await asyncio.wait_for(_run(call, pid, arg), HOST_TIMEOUT)
        if len(fy_proto.dumps(result)) > fy_proto.PAYLOAD_MAX:
            raise BackendError("too_large", "host result too large")
        return result, None
    except asyncio.TimeoutError:
        return None, fy_proto.error("timeout", "host call timed out")
    except fy_proto.ProtocolError:
        return None, fy_proto.error("bad_result", "host result is not JSON")
    except Exception as e:
        message = getattr(e, "message", None) or str(e) or type(e).__name__
        return None, fy_proto.error(str(getattr(e, "code", "error")), message)


async def _run(call, pid, arg):
    result = call(pid, arg)
    return await result if inspect.isawaitable(result) else result
