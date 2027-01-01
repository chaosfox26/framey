"""Framey's side of plugins with administrator rights. The rights themselves are in modules/administrator.

That part keeps a checked copy of such a plugin and runs its helper. Framey asks it by the plugin's ID alone,
through a door that only this account can open. A plugin without its rights runs as every other one does.

Front door: asks, refused and has for what a plugin wants, cannot have and has, give and take_back for its switch, moves_along,
fetch and swap for an update, copy_settings and rest before another version comes, concerns and leaves for its removal, before_start for its start, settle_at_start for
the start of Framey, and settle after going back.
"""

import asyncio
import contextlib
import errno
import functools
import json
import os
import socket
import sys
from pathlib import Path

if __name__ == "__main__":
    # Python does not look beside the program when it is told to trust nothing.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import fy_admin_entry
import fy_admin_settings
import fy_admin_wish
import fy_pkg
import fy_store
from fy_admin_entry import BACKEND, SERVICE
from fy_catalog_feed import finish
from fy_catalog_feed import settle as finished
from fy_pkg import right
from fy_receipts import CatalogError, read_decky_receipt, read_receipt

DOOR = "/run/framey-admin.sock"
HELPERS = "/run/framey-admin/"
KEPT = "/var/lib/framey-admin/room/plugins/"  # Everybody may read there which plugins have a right.
VERSION = 1  # The requests this file uses. The part may be newer.
ANSWER_MAX = 1 << 16
SILENT = 90  # Seconds without a word.
NOTHING = " Nothing was changed."
# The line that the Framey App leaves on a headset where it was used without a computer. See waits_for().
SETUP = os.path.expanduser("~/.local/share/applications/framey-setup.desktop")
ONLY_ORDINARY = "It asks for administrator rights. Framey can give those only to plugins from Decky's ordinary list."
CLOSED = "its part with administrator rights is not there. Restart the headset"
WORDS = {
    "missing": "Framey needs your password once for this. On your computer, get the newest Framey App from "
    "github.com/chaosfox26/framey-app, press Install / Update and enter it.",
    "offline": "The Store could not be reached. Check the Wi-Fi and try again.",
    "full": "There is not enough free space for it.",
    "fingerprint": "The file is not the one the Store names, so it was not used.",
    "withdrawn": "The Store no longer offers this plugin.",
    "not_yet": "This version cannot get administrator rights here.",
    "busy": "Framey is still installing another plugin with administrator rights. Try again when it is done.",
    "nothing_before": "There is no earlier version with administrator rights.",
    "silent": "The part for administrator rights does not answer. Restart the headset. If that does not help, open the "
    "Framey App and press Install / Update.",
    "other_version": "Only its newest version can get administrator rights. Update it first.",
    # When the switch went off. The part keeps them, see fy_admin_settings.hand_over().
    "behind_full": "Its newest settings stayed behind: there is not enough free space. They count again when you turn "
    "this on, unless some are changed before.",
    "behind": "Its newest settings stayed behind: they could not be read. They count again when you turn this on, "
    "unless some are changed before.",
    "no_way_in": "Its settings cannot be brought along now. Restart the headset and try again.",
    "not_started": "Its part with administrator rights did not start.",
    "settings": "Its settings could not be brought along.",
}
# The same with Framey setup on the headset: then nobody needs a computer.
WORDS_HERE = {
    "missing": "Framey needs your password once for this. Press + on Steam's bar, then Framey setup. Press Update or "
    "repair there and enter it.",
    "silent": "The part for administrator rights does not answer. Restart the headset. If that does not help, press + "
    "on Steam's bar, then Framey setup, and press Update or repair there.",
}


def waits_for():
    """What can set up the part for administrator rights: "setup" on this headset, or "app" on a computer."""
    return "setup" if os.path.exists(SETUP) else "app"


def asks(host, pid):
    """What this installed plugin wants, as the Store's entry says it, or "". See fy_admin_entry."""
    receipt, meta = read_receipt(Path(host.PLUGINS) / pid), _meta(host, pid)
    if wants := (receipt or {}).get("administrator") or right(meta):
        return wants
    if receipt or not isinstance(meta, dict):
        return ""
    # Installed in another way than by the Store. The same name says that it is the same plugin.
    listed = _own_list(str(host.ROOT)).get(pid, {})
    return listed.get("administrator", "") if listed.get("name") == meta.get("name") else ""


def refused(host, pid):
    """Why this plugin cannot have the rights it wants, or "". The part fetches Decky plugins from their ordinary list
    alone. One that has them already keeps its switch, so that they can be taken away."""
    receipt = read_decky_receipt(Path(host.PLUGINS) / pid)
    elsewhere = receipt and receipt["source"] != "decky_stable"
    return ONLY_ORDINARY if elsewhere and asks(host, pid) and not has(host, pid) else ""


@functools.lru_cache(maxsize=1)
def _own_list(root):
    """{plugin: entry} of the list that came with Framey."""
    from fy_catalog_format import parse_catalog

    try:
        rows = parse_catalog((Path(root) / "catalog/index.json").read_bytes())["plugins"]
    except (OSError, ValueError):
        return {}
    return {x["id"]: x for x in rows}


def has(host, pid):
    """The right that a plugin really has now: "" also when it was taken away, or never given."""
    now = fy_store.read_json(Path(KEPT) / pid / "now.json", None, 1 << 20)
    found = now.get("right") if isinstance(now, dict) else ""
    return found if isinstance(found, str) else ""


def concerns(host, pid):
    """Whether the part may hold anything of this plugin."""
    return bool(has(host, pid) or (os.path.exists(DOOR) and asks(host, pid)))


def _meta(host, pid):
    return fy_store.read_json(Path(host.PLUGINS) / pid / "plugin.json", None, 65536)


def before_start(host, pid):
    """The command that stands in for this plugin's helper: it only passes on what the real one says.

    () for a plugin whose program runs as the person does, which is every one whose switch is off.
    """
    if has(host, pid) != BACKEND:
        return ()
    if not os.path.exists(HELPERS + pid):
        raise OSError(CLOSED)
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
        raise _failed("missing") from None
    except (OSError, ValueError, TypeError, asyncio.TimeoutError):
        raise _failed("silent") from None
    finally:
        if writer:
            writer.close()


def _failed(code):
    code = code if isinstance(code, str) else ""
    words = WORDS.get(code, "The part for administrator rights could not do it.")
    if waits_for() == "setup":
        words = WORDS_HERE.get(code, words)
    return CatalogError("administrator_" + (code or "failed"), words + NOTHING)


async def ready(host):
    """Raises with what to do when the part is missing, and leaves word for the Framey App."""
    try:
        said = await ask("version")
        await _renewed(host, said)
        if said.get("version", 0) < VERSION and (await ask("version")).get("version", 0) < VERSION:
            raise _failed("missing")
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


def moves_along(host, pid, wants):
    """Whether an update that wants this takes its right along. Every other version begins without one."""
    return bool(wants) and has(host, pid) == fy_admin_entry.right(wants)


async def fetch(host, pid, package, far=None):
    """Let the part fetch its own copy and lay it aside. It has to be the package that Framey has or installs, where
    that is known."""
    _coming.add(pid)
    if pid in _unwanted(host):
        await _delete_old(host, pid, await _known(pid))
    await ask("fetch", far, id=pid)
    waits = (await _known(pid)).get("next") or {}
    if package and waits.get("package") != package:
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
    await rest(host, pid)


async def rest(host, pid):
    """One that hangs would keep its settings from us until it ends."""
    if has(host, pid) != BACKEND:
        return
    try:
        await ask("rest", id=pid)
    except CatalogError as error:
        host.log("plugin", pid, "its part with administrator rights was not ended:", error)


@contextlib.asynccontextmanager
async def swap(host, pid, new):
    """Around the exchange of Framey's own copy: the part changes along, and goes back along if that fails.

    `new` is what the version that comes wants, or "". When that is another right than it has, the old one goes.
    The switch stays as the person left it, so the new one is given next. See fy_admin_window.go_on().
    """
    if not has(host, pid):
        yield
        # That was about the version before. Settings that stayed behind still do.
        if fy_admin_wish.wrong(host, pid) not in ("", WORDS["behind"], WORDS["behind_full"]):
            fy_admin_wish.turn(host, pid, fy_admin_wish.on(host, pid))
        return
    along, brought = moves_along(host, pid, new), False
    try:
        await _end(host, pid)
        if along:
            await ask("use", id=pid)
        else:
            brought = await _bring_settings(host, pid)
        yield
    except BaseException:
        await finished(_go_back(host, pid, along))
        raise
    try:
        # Only settings that arrived may go there.
        await (ask("keep", id=pid) if along else removed(host, pid, brought))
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
    """Whether they came. Refused when the part still has the plugin and there is no way to them.

    A service of the plugin's own keeps them where its maker put them, and there they stay."""
    if has(host, pid) != BACKEND:
        return False
    if os.path.exists(HELPERS + pid):
        await finish(asyncio.to_thread(_carry, host, pid, fy_admin_settings.fetch))
        return True
    if os.path.exists(DOOR) and (await _known(pid)).get("now"):
        raise _failed("no_way_in")
    return False


def copy_settings(host, pid, folders):
    """Lay a copy of the settings and files that the part has into `folders`. Its helper rests: see rest."""
    if not os.path.exists(HELPERS + pid):
        raise _failed("no_way_in")
    _carry(host, pid, fy_admin_settings.fetch, folders)


def _carry(host, pid, way, folders=None):
    """`way`: fetch or hand_over of fy_admin_settings. Without `folders`: those of the plugin."""
    try:
        with socket.socket(socket.AF_UNIX) as line:
            line.settimeout(SILENT)
            line.connect(HELPERS + pid)
            with line.makefile("rwb", buffering=0) as raw:
                if said := way(fy_admin_settings.Line(raw), folders or _folders(host, pid)):
                    host.log("plugin", pid, "its settings with administrator rights:", said)
    except (OSError, ValueError, TypeError) as error:
        host.log(
            "plugin",
            pid,
            "its settings did not come along to or from the part with administrator rights:",
            error,
        )
        full = getattr(error, "errno", 0) in (errno.ENOSPC, errno.EDQUOT)
        raise _failed("full" if full else "settings") from None


async def leaves(host, pid, wipe):
    """The plugin was removed. Settings that the person keeps come to Framey, where the next install finds them.
    Returns what to say when they did not, or ""."""
    brought, said = False, ""
    if not wipe:
        await rest(host, pid)
        try:
            brought = await _bring_settings(host, pid)
        except CatalogError as error:
            said = error.message.removesuffix(NOTHING)
    await removed(host, pid, wipe or brought)
    return said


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
    """Away with its right. The plugin stays, and its settings come to Framey. Returns what to say on its card when
    they stayed with the part, or ""."""
    if has(host, pid) != BACKEND:
        await removed(host, pid, False)
        return ""
    await _end(host, pid)
    behind = ""
    try:
        try:
            brought = await _bring_settings(host, pid)
        except CatalogError as error:
            brought = False  # Whatever is wrong with them, the right goes.
            behind = WORDS["behind_full" if error.code == "administrator_full" else "behind"]
        await removed(host, pid, brought)
    finally:
        await host.reload(pid)
    return behind


async def give(host, pid, wanted_still, far=None):
    """The right for the version that is installed. wanted_still() is asked again after the download."""
    import fy_update_base
    from fy_update_words import UpdateError

    helper = fy_admin_entry.right(asks(host, pid)) == BACKEND
    try:
        await ready(host)
        if helper and not await asyncio.to_thread(_fit, host, pid):
            raise _failed("full")
        await fetch(host, pid, package(host, pid), far)
        async with fy_update_base.changing(host):
            if not wanted_still():
                return
            if helper:
                await _end(host, pid)
            try:
                await ask("use", id=pid)
                if helper:  # Not left to its first start, which has only 30 seconds.
                    await finish(asyncio.to_thread(_carry, host, pid, fy_admin_settings.hand_over))
                await ask("keep", id=pid)
            except BaseException:
                await finished(_go_back(host, pid, True))
                raise
            if helper:
                await host.reload(pid)
    except UpdateError as error:
        raise CatalogError(error.code, error.message) from None
    finally:
        _coming.discard(pid)


def _fit(host, pid):
    try:
        return fy_admin_settings.fits(_folders(host, pid), Path(KEPT).parent)
    except OSError as error:
        host.log("plugin", pid, "its settings could not be read:", error)
        raise _failed("settings") from None


async def follow_switch(host, pid, on):
    """The plugin was turned on or off, and its service with it. A helper starts when it is needed."""
    if (right := has(host, pid)) == SERVICE:
        await ask("wake" if on else "rest", id=pid)
    elif right and not on:
        await rest(host, pid)


def package(host, pid):
    """What names the exact package of an installed plugin that wants a right, or "" when nobody can tell."""
    meta = _meta(host, pid)
    if not asks(host, pid):
        return ""
    if "decky_compat" in meta:
        return meta["decky_compat"].get("sha256") or ""
    receipt = read_receipt(Path(host.PLUGINS) / pid)
    return receipt["source"]["commit"] if receipt else ""


def _next_step(ours, theirs):
    """What the part has to do so that it holds the same package as Framey again."""
    named = {x: (theirs.get(x) or {}).get("package") for x in ("now", "undo", "before")}
    if not ours or named["now"] == ours:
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
    if meta and theirs.get("now"):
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
    wishes, off = fy_admin_wish.known(host), host.settings()["disabled"]
    for pid, theirs in plugins.items():
        if only not in (None, pid) or (only is None and pid in _coming):
            continue
        meta = _meta(host, pid)
        if meta is None and (os.path.lexists(folder / pid) or _set_aside(host, pid)):
            continue  # Its description cannot be read now. That is no reason to take anything away.
        had, wrong = has(host, pid), ""
        try:
            wrong = await _settle_one(host, pid, theirs, meta, wishes, pid in off, only is None)
        except CatalogError as error:
            host.log("plugin", pid, "with administrator rights is not settled:", error)
            wrong = error.message.removesuffix(NOTHING)
        if had and meta and wishes is not None and wrong != fy_admin_wish.wrong(host, pid):
            fy_admin_wish.turn(host, pid, fy_admin_wish.on(host, pid), wrong)  # For its card.


async def _settle_one(host, pid, theirs, meta, wishes, off, at_start):
    """Returns what its card has to say then, or ""."""
    if meta is None:
        await ask("remove", id=pid)
        return ""
    # A file that cannot be read says nothing about what the person wants.
    if not asks(host, pid) or (wishes is not None and not wishes.get(pid, {}).get("on")):
        if any(theirs.get(x) for x in ("now", "next", "undo")):
            return await take_back(host, pid)
        return ""
    if step := _next_step(package(host, pid), theirs):
        host.log("plugin", pid, "with administrator rights:", step)
        await ask(step, id=pid)
        if at_start and step in ("undo", "restore"):
            await host.reload(pid)  # Its helper ran from the version that is gone now.
    if theirs.get("there") is False and not off:
        host.log("plugin", pid, "its service is not there, so it is put in place again")
        await ask("use", id=pid)
    if has(host, pid) == SERVICE and bool(theirs.get("rests")) != off:
        await follow_switch(host, pid, not off)
    return ""


if __name__ == "__main__" and sys.argv[1:] == ["leave"]:
    # For whoever takes Framey away: every such plugin, its settings and the part itself go. Nothing there is fine too.
    try:
        asyncio.run(ask("leave"))
    except CatalogError as problem:
        if problem.code != "administrator_missing":
            sys.exit(problem.message)
