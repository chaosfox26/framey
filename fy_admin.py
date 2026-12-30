"""Framey's side of plugins with administrator rights. The rights themselves are in modules/administrator.

That part keeps a checked copy of such a plugin and runs its helper. Framey asks it by the plugin's ID alone,
through a door that only this account can open. Without that part, only these plugins do not run.

Front door: ready, fetch and swap for the installation, take_back and give for the card, removed, right, has and
before_start for the start of a plugin, settle_at_start for the start of Framey, and settle after going back.
"""

import asyncio
import contextlib
import json
import os
import socket
import sys
from pathlib import Path

if __name__ == "__main__":
    # Python does not look beside the program when it is told to trust nothing.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import fy_admin_settings
import fy_pkg
import fy_store
from fy_catalog_feed import settle as finished
from fy_pkg import right
from fy_receipts import CatalogError, read_receipt

DOOR = "/run/framey-admin.sock"
HELPERS = "/run/framey-admin/"
VERSION = 1  # The requests this file uses. The part may be newer.
ANSWER_MAX = 1 << 16
SILENT = 90  # Seconds without a word.
NOTHING = " Nothing was changed."
MISSING = (
    "Framey needs your password once for this. Open the newest Framey App on your computer, press Install / Update "
    "and enter it. Then try again."
)
NEVER = "it needs administrator rights and does not have them. Get it from the Store, which can give them"
WORDS = {
    "offline": "The Store could not be reached. Check the Wi-Fi and try again.",
    "full": "There is not enough free space for it.",
    "fingerprint": "The file is not the one the Store names, so it was not used.",
    "withdrawn": "The Store no longer offers this plugin.",
    "not_yet": "Framey does not give this version administrator rights yet.",
    "busy": "Framey is still installing another plugin with administrator rights. Try again when it is done.",
    "nothing_before": "There is no earlier version with administrator rights.",
    "silent": "The part for administrator rights does not answer. Restart the headset. If that does not help, open the "
    "Framey App and press Install / Update.",
    "other_version": "Framey gives administrator rights only to the newest version. Refresh the list and choose that one.",
    "no_way_in": "Its settings cannot be brought along now. Restart the headset and try again.",
    "settings": "Its settings are too large to come along, or could not be read.",
}


def has(host, pid):
    """The right that a plugin really has now: "" also when it was taken away, or never given."""
    return right(_meta(host, pid)) if os.path.exists(HELPERS + pid) else ""


def _meta(host, pid):
    return fy_store.read_json(Path(host.PLUGINS) / pid / "plugin.json", None, 65536)


def before_start(host, pid):
    """The command that stands in for this plugin's helper: it only passes on what the real one says."""
    if not os.path.exists(HELPERS + pid):
        raise OSError(NEVER)
    ours = _folders(host, pid)
    file = str(Path(host.ROOT) / "fy_admin_line.py")
    return (sys.executable, "-I", "-S", "-B", file, pid, ours["config"], ours["data"])


def _folders(host, pid):
    ours = fy_store.dirs(pid, home=host.HOME)
    return {"config": str(ours.config), "data": str(ours.data)}


async def ask(do, far=None, **more):
    """One request. far(done, total) hears how a download goes. Cancelling this hangs up, which stops it."""
    writer = None
    try:
        reader, writer = await asyncio.open_unix_connection(DOOR, limit=ANSWER_MAX)
        writer.write(json.dumps({"do": do, **more}).encode() + b"\n")
        while line := await asyncio.wait_for(reader.readline(), SILENT):
            said = json.loads(line)
            if "ok" in said:
                return said
            if "error" in said:
                raise _failed(said["error"])
            if far:
                far(said.get("done", 0), said.get("total"))
        raise _failed("silent")
    except CatalogError:
        raise  # It is a ValueError too.
    except FileNotFoundError:
        raise CatalogError("administrator_missing", MISSING + NOTHING) from None
    except (OSError, ValueError, TypeError, asyncio.TimeoutError):
        raise _failed("silent") from None
    finally:
        if writer:
            writer.close()


def _failed(code):
    code = code if isinstance(code, str) else ""
    words = WORDS.get(code, "The part for administrator rights could not do it.")
    return CatalogError("administrator_" + (code or "failed"), words + NOTHING)


async def ready(host):
    """Raises with what to do when the part is missing, and leaves word for the Framey App."""
    try:
        said = await ask("version")
        await _renewed(host, said)
        if said.get("version", 0) < VERSION and (await ask("version")).get("version", 0) < VERSION:
            raise CatalogError("administrator_missing", MISSING + NOTHING)
    except CatalogError as error:
        if error.code in ("administrator_missing", "administrator_silent"):
            wanted(host, True)
        raise
    wanted(host, False)


def wanted(host, yes):
    """An empty file tells the Framey App to ask for the password once, at its next Install / Update."""
    file = host.CONF.parent / "administrator-wanted"
    try:
        file.touch() if yes else file.unlink(missing_ok=True)
    except OSError as error:
        host.log("the note for the Framey App could not be changed:", error)


async def _renewed(host, said):
    """An older part looks for a newer one itself. It works on as it is when that fails."""
    ours, theirs = (fy_pkg.parse_version(x) for x in (host.VERSION, said.get("framey") or "0.0.0"))
    if not ours or not theirs or ours <= theirs:
        return
    try:
        found = await ask("look")
        host.log("administrator rights: the part looked for a newer one:", found.get("renewed"))
    except CatalogError as error:
        host.log("administrator rights: the part could not renew itself:", error)


_coming = set()  # Plugins that were fetched and are not in use yet. The tidying leaves them alone.


async def fetch(host, pid, package, far=None):
    """Let the part fetch its own copy and lay it aside. It has to be the very package that the person was shown."""
    _coming.add(pid)
    if pid in _unwanted(host):
        await _delete_old(host, pid, await _known(pid))
    await ask("fetch", far, id=pid)
    waits = (await _known(pid)).get("next") or {}
    if waits.get("package") != package:
        raise _failed("other_version")


async def _known(pid):
    plugins = (await ask("list")).get("plugins")
    found = plugins.get(pid) if isinstance(plugins, dict) else None
    return found if isinstance(found, dict) else {}


async def _end(host, pid):
    """End the helper. Forgotten, no page can start it again before the plugin is loaded next."""
    supervisor = getattr(host, "supervisor", None)
    if supervisor and pid in supervisor.status():
        await finished(supervisor.stop(pid, "update"))
        supervisor.forget(pid)


@contextlib.asynccontextmanager
async def swap(host, pid, new):
    """Around the exchange of Framey's own copy: the part changes along, and goes back along if that fails.

    `new` is the right of the version that comes, or "". Its settings and files come along either way.
    """
    old = right(_meta(host, pid))
    if not old and not new:
        yield
        return
    if new and not old and fy_admin_settings.too_large(_folders(host, pid)):
        raise _failed("settings")
    brought = False
    try:
        await _end(host, pid)
        if new:
            await ask("use", id=pid)
        else:
            brought = await _bring_settings(host, pid)
        yield
    except BaseException:
        await finished(_go_back(host, pid, bool(new)))
        raise
    try:
        # Only settings that arrived may go there.
        await (ask("keep", id=pid) if new else removed(host, pid, brought))
    except CatalogError as error:
        host.log(
            "plugin", pid, "its part with administrator rights is settled at the next start:", error
        )
    finally:
        _coming.discard(pid)


async def _go_back(host, pid, used):
    if used:
        try:
            await ask("undo", id=pid)
        except CatalogError as error:
            host.log("plugin", pid, "its part with administrator rights did not go back:", error)
    if (Path(host.PLUGINS) / pid).exists():
        await host.reload(pid)


async def _bring_settings(host, pid):
    """Whether they came. Refused when the part still has the plugin and there is no way to them."""
    if os.path.exists(HELPERS + pid):
        await asyncio.to_thread(_carry_settings, host, pid)
        return True
    if os.path.exists(DOOR) and (await _known(pid)).get("now"):
        raise _failed("no_way_in")
    return False


def _carry_settings(host, pid):
    try:
        with socket.socket(socket.AF_UNIX) as line:
            line.settimeout(SILENT)
            line.connect(HELPERS + pid)
            with line.makefile("rwb", buffering=0) as raw:
                fy_admin_settings.fetch(fy_admin_settings.Line(raw), _folders(host, pid))
    except (OSError, ValueError, TypeError) as error:
        host.log(
            "plugin",
            pid,
            "its settings did not come out of the part with administrator rights:",
            error,
        )
        raise _failed("settings") from None


async def removed(host, pid, wipe):
    """Take the plugin's copy and its rights away, and its settings too when the person asked for that.

    What fails is done at the next start, or before the plugin is installed again. See _delete_old().
    """
    _unwanted(
        host, **{"add" if wipe else "done": pid}
    )  # Who keeps them now takes back an older wish.
    await ask("remove", id=pid)
    if wipe:
        await ask("forget", id=pid)
        _unwanted(host, done=pid)


def _unwanted(host, add=None, done=None):
    """The plugins whose settings are still to be deleted in the part."""
    file = host.CONF.parent / "administrator-forget.json"
    kept = fy_store.read_json(file, None, 65536)
    kept = [x for x in kept if isinstance(x, str)] if isinstance(kept, list) else []
    now = [x for x in kept if x not in (add, done)] + ([add] if add else [])
    if now != kept:
        try:
            fy_store.write_json_atomic(file, now)
        except OSError as error:
            host.log("administrator rights: what is to be deleted could not be noted:", error)
    return now


async def take_back(host, pid):
    """Away with its right. The plugin stays, and so do its settings: they come to Framey, or stay with the part."""
    await _end(host, pid)
    try:
        try:
            brought = await _bring_settings(host, pid)
        except CatalogError:
            brought = False  # Whatever is wrong with them, the right goes.
        await removed(host, pid, brought)
    finally:
        await host.reload(pid)


async def give(host, pid, meta):
    """The right again, for the very version that is installed."""
    import fy_update_base
    from fy_update_words import UpdateError

    try:
        await ready(host)
        await fetch(host, pid, package(host, pid, meta))
        async with fy_update_base.changing(host):
            await _end(host, pid)
            try:
                await ask("use", id=pid)
                await ask("keep", id=pid)
            finally:
                await host.reload(pid)
    except UpdateError as error:
        raise CatalogError(error.code, error.message) from None
    finally:
        _coming.discard(pid)


def package(host, pid, meta):
    """What names the exact package of an installed plugin that needs a right."""
    if not right(meta):
        return ""
    if "decky_compat" in meta:
        return meta["decky_compat"].get("sha256") or "unknown"
    receipt = read_receipt(Path(host.PLUGINS) / pid)
    return receipt["source"]["commit"] if receipt else "unknown"


def _next_step(ours, theirs):
    """What the part has to do so that it holds the same package as Framey again."""
    named = {x: (theirs.get(x) or {}).get("package") for x in ("now", "undo", "before")}
    if not ours:
        return "remove"
    if named["now"] == ours:
        return "keep" if theirs.get("undo") or theirs.get("next") else ""
    return "undo" if named["undo"] == ours else "restore" if named["before"] == ours else ""


def _set_aside(host, pid):
    """Whether it waits in an older copy of Framey, because nobody could tell which copy is newer."""
    root = Path(host.ROOT).resolve()
    return any(root.parent.glob(root.name + ".*/plugins/" + pid))


async def settle_at_start(host):
    """Runs beside Framey's start. Nothing waits for a part that hangs: the lock is taken after it has answered."""
    import fy_update_base

    if not os.path.exists(DOOR):
        return
    try:
        await _renewed(host, await ask("version"))
        async with fy_update_base.changing(host):
            await settle(host)
    except Exception as error:
        host.log("startup administrator rights failed:", str(error) or type(error).__name__)


async def _delete_old(host, pid, theirs, delete=True):
    """Delete the settings that could not be deleted before, so that the plugin does not begin with them.

    Taking the right away can fail after they were noted. Then the plugin runs on with those very settings.
    """
    meta = _meta(host, pid)
    if meta is None and os.path.lexists(Path(host.PLUGINS) / pid):
        return  # Its description cannot be read now, so nobody knows whether it uses them.
    if meta is None and _set_aside(host, pid):
        return
    if right(meta) and theirs.get("now"):
        _unwanted(host, done=pid)
    elif delete:
        await removed(host, pid, True)


async def settle(host, only=None):
    """Bring the part in line with what Framey has: at Framey's start for all, after going back for `only` one."""
    folder = Path(host.PLUGINS)
    if not os.path.exists(DOOR) or not folder.is_dir():
        return
    plugins = (await ask("list"))["plugins"]
    for pid in _unwanted(host):
        if only not in (None, pid) or (only is None and pid in _coming):
            continue
        try:
            await _delete_old(host, pid, plugins.get(pid) or {}, delete=only is None)
        except CatalogError as error:
            host.log("plugin", pid, "its old settings are still with the part:", error)
    for pid, theirs in plugins.items():
        if only not in (None, pid):
            continue
        if only is None and pid in _coming:
            continue
        meta = _meta(host, pid)
        if meta is None and os.path.lexists(folder / pid):
            continue  # Its description cannot be read now. That is no reason to take anything away.
        step = _next_step(package(host, pid, meta or {}), theirs)
        if step == "remove" and meta is None and _set_aside(host, pid):
            continue
        if step == "remove" and meta and (theirs.get("undo") or {"package": 1})["package"] is None:
            # It was gaining the right, so what the part has of its settings goes too.
            step = "undo"
        if step:
            host.log("plugin", pid, "with administrator rights:", step)
            try:
                await ask(step, id=pid)
                if only is None and step in ("undo", "restore"):
                    await host.reload(pid)  # Its helper ran from the version that is gone now.
            except CatalogError as error:
                host.log("plugin", pid, step, "failed:", error)


if __name__ == "__main__" and sys.argv[1:] == ["leave"]:
    # For whoever takes Framey away: every such plugin, its settings and the part itself go. Nothing there is fine too.
    try:
        asyncio.run(ask("leave"))
    except CatalogError as problem:
        if problem.code != "administrator_missing":
            sys.exit(problem.message)
