"""The goodbye when a plugin is uninstalled: its backend may run a last function of its own.

Front door: `farewell`. It only asks. Ending the backend and removing its data stay with fy_supervisor,
so a plugin can be uninstalled also when this part is missing.
"""

import asyncio

from fy_backend_rules import BackendError

WAIT = 10.5


async def farewell(sup, w, purge):
    """(what became of the hook: ran, none, skipped or failed; what went wrong, or None)."""
    try:
        await sup._acquire(w, uninstall=True)
    except BackendError as e:
        return "skipped", e.message
    try:
        rep = await sup._request(w, {"op": "uninstall", "purge": bool(purge)}, WAIT)
        if rep.get("ok"):
            return "ran" if (rep.get("result") or {}).get("ran") else "none", None
        return "failed", (rep.get("error") or {}).get("message")
    except asyncio.TimeoutError:
        await sup._terminate(w)
        return "failed", "uninstall hook timed out"
    except BackendError as e:
        return "failed", e.message
    finally:
        sup._release(w)
