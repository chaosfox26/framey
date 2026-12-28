"""Answers what a backend asks Framey for: the network, files, media and the log."""

import asyncio
import inspect

import fy_proto
from fy_backend_rules import BackendError

HOST_OPS = ("fetch", "resource", "files", "log")
HOST_TIMEOUT = 65.0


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
