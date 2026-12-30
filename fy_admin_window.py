"""What a person does with administrator rights in the window: waiting for the Framey App, taking rights back, giving
them again.

The first plugin that needs a right needs the Framey App once. What the person said yes to is kept until then, for a
day at most, and goes on by itself when the App is done. Nothing asks in between: it looks when Framey starts and when
the window opens.

Front door: METHODS for the window, wait_for_app for whoever could not go on, waiting for the window's status, go_on.
"""

import contextlib
import time

import fy_admin
import fy_store
from fy_catalog_format import CatalogError, clean_text
from fy_pkg import right

DAY = 86400
FILE = "administrator-waiting.json"
# The plugin is not to blame, so the next look tries again.
LATER = frozenset(
    "download_failed administrator_offline administrator_busy administrator_missing administrator_silent busy "
    "server_retry rate_limited".split()
)
ENDED = "It waited a day for the Framey App, and nothing was changed. Try it again."
APP = (
    "Framey needs your password once for this. Open the newest Framey App on your computer, press Install / Update "
    "and enter it. Then this goes on by itself."
)
_going = set()  # Hosts where it goes on right now.


def _file(host):
    return host.CONF.parent / FILE


def _kept(host):
    kept = fy_store.read_json(_file(host), None, 8192)
    whole = isinstance(kept, dict) and isinstance(kept.get("arg"), dict)
    known = whole and kept.get("method") in ("catalog_install", "catalog_import", "admin_give")
    return kept if known and isinstance(kept.get("until"), (int, float)) else None


def _keep(host, kept):
    fy_store.write_json_atomic(_file(host), kept)


def _forget(host):
    with contextlib.suppress(FileNotFoundError):
        _file(host).unlink()


def wait_for_app(host, method, arg, reply):
    """Keep what the person said yes to, when only the App is missing. Returns what the window is told."""
    if reply.get("code") != "administrator_missing" or host in _going:
        return reply
    try:
        name = clean_text(arg.get("name", ""), 80, "name") or str(arg.get("id"))[:80]
        _keep(host, {"method": method, "arg": arg, "name": name, "until": time.time() + DAY})
    except (CatalogError, OSError, ValueError, TypeError) as error:
        host.log("administrator rights: what waits for the App could not be kept:", error)
        return reply
    return {**reply, "error": APP, "waits": True}


def waiting(host):
    """{"name", "kind", "wrong", "now"} for the window, or None. "wrong" says why it ended with nothing done."""
    kept = _kept(host)
    if not kept:
        return None
    late = not 0 <= kept["until"] - time.time() <= DAY
    pid = kept["arg"].get("id")
    there = host.ok_id(pid) and (host.PLUGINS / pid).exists()
    give = kept["method"] == "admin_give"
    return {
        "name": str(kept.get("name", ""))[:80],
        "kind": "give" if give else "update" if there else "install",
        "wrong": str(kept.get("wrong") or (ENDED if late else ""))[:600],
        "now": host in _going,
    }


async def go_on(host):
    """Do what waits, once the part is there."""
    said = waiting(host)
    if not said or said["wrong"] or host in _going:
        return
    kept = _kept(host)
    _going.add(host)
    try:
        await fy_admin.ready(host)
        if kept["method"] == "admin_give":
            reply = await give(host, kept["arg"])
        else:
            reply = await host.use("fy_catalog").METHODS[kept["method"]](host, kept["arg"])
    except CatalogError as error:
        reply = {"error": error.message, "code": error.code}
    except Exception as error:
        host.log("administrator rights: going on failed:", type(error).__name__, error)
        reply = {"error": "Framey could not go on. Try it again.", "code": "failed"}
    finally:
        _going.discard(host)
    if _kept(host) != kept or reply.get("code") in LATER:
        return  # Cancelled or replaced meanwhile, or for the next time.
    if reply.get("error"):
        _keep(host, {**kept, "wrong": str(reply["error"])})
    else:
        _forget(host)


async def cancel(host, _):
    _forget(host)
    fy_admin.wanted(host, False)
    return {"ok": True}


def _asked(host, arg):
    pid = arg.get("id") if isinstance(arg, dict) else None
    meta = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if not right(meta):
        raise CatalogError("bad_arg", "This plugin needs no administrator rights")
    return pid, meta


async def take_back(host, arg):
    try:
        pid, _ = _asked(host, arg)
        await fy_admin.take_back(host, pid)
    except CatalogError as error:
        return {"error": error.message, "code": error.code}
    return {"ok": pid}


async def give(host, arg):
    """Give an installed plugin its right again, after the same yes as at the installation."""
    try:
        pid, meta = _asked(host, arg)
        if arg.get("administrator") != right(meta):
            raise CatalogError(
                "administrator_first", "Read what it can do first, then press again."
            )
        await fy_admin.give(host, pid, meta)
    except CatalogError as error:
        return wait_for_app(host, "admin_give", arg, {"error": error.message, "code": error.code})
    return {"ok": pid}


METHODS = {"admin_cancel": cancel, "admin_take_back": take_back, "admin_give": give}
