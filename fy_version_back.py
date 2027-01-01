"""Going back to the version kept from the last update, and forward again. It needs no connection.

The kept copy and the installed one change places. With each copy that is set aside lie the plugin's settings and what
Framey knew about its data then: see fy_version_settings. They come back with it when the older version cannot use the
newer ones.

Front door: kept for the window; go_back; first_start when a plugin is turned on; before_rollback and stay_if_older for
"rollback" in fy_jobs; own_way says which plugins go back only by that.
"""

import asyncio
import contextlib
import os
from pathlib import Path

import fy_hold
import fy_pkg
import fy_version_settings as settings
from fy_receipts import build_of
from fy_update_words import UpdateError
from fy_version_settings import meta as _meta

NOTHING = "There is no other version of this plugin on this headset."
LINKED = "This plugin is a link to a folder of your own, so Framey does not change it."
HELPER = (
    "A part of this plugin lies in the system. Press the dots on its page, then Go back a version."
)
BUSY_COPY = "An earlier change of this plugin was cut off. Restart Framey, then try again."
NOT_STARTED = "Version %s did not start. You still have %s, with its settings as they were."
NOT_BACK = "Version %s did not start, and %s could not be put back. Restart Framey, then try again."


class BackError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def same(one, other):
    """Whether two folders hold the same version, although one of them may be damaged."""
    builds = build_of(one), build_of(other)
    return (
        builds[0] == builds[1]
        if any(builds)
        else _meta(one).get("version") == _meta(other).get("version")
    )


def own_way(host, pid):
    """A link, or a plugin with a part of the system, as Fan Control: only "rollback" takes all of it back."""
    live = Path(host.PLUGINS) / pid
    return host._link(live) or bool(host.priv(_meta(live)))


def version_of(host, pid):
    """Of the installed one, or None."""
    known = isinstance(pid, str) and fy_pkg.ID.fullmatch(pid)
    return _meta(Path(host.PLUGINS) / pid).get("version") if known else None


def stay_if_older(host, pid, before):
    """After a person put another version in place: an older one than `before` stays."""
    now = version_of(host, pid)
    was, here = fy_pkg.parse_version(before), fy_pkg.parse_version(now)
    if not (was and here and here < was):
        return
    try:
        fy_hold.hold(host, pid, now)
    except Exception as error:  # The version is in place all the same.
        host.log("plugin", pid, "is not held at this version:", error)


def _places(host, pid):
    live = Path(host.PLUGINS) / pid
    return live, live.with_name(".old-" + pid)


def _is_older(old, live):
    """What Framey saw for itself counts first: that the person went back from one, or that its own source put the next one
    over it. Then the numbers. Where they do not say it, the one that was there first is called the older one."""
    about = settings.note(old)
    if about.get("later") or about.get("updated"):
        return not about.get("later")
    there, here = (fy_pkg.parse_version(_meta(x).get("version")) for x in (old, live))
    if here and there and here != there:
        return there < here
    return True


def kept(host, pid):
    """The other version that lies on this headset: {"version", "older", "worked"}, or None."""
    live, old = _places(host, pid)
    if not host.held(pid) or host._link(old) or own_way(host, pid):
        return None
    if same(old, live):
        return None  # The damaged one, after it was put back clean.
    version = _meta(old).get("version")
    return {
        "version": version if isinstance(version, str) else "",
        "older": _is_older(old, live),
        "worked": not settings.note(old).get("failed"),
    }


def _swap(host, live, old):
    """The two copies change places in three renames. After a cut between them, recover_plugins finishes it or undoes it."""
    hold = live.with_name(".hold-" + live.name)
    if os.path.lexists(hold):
        raise BackError("cut_off", BUSY_COPY)
    live.rename(hold)
    try:
        old.rename(live)
    except OSError:
        hold.rename(live)
        raise
    hold.rename(old)


async def _start(host, pid):
    """Why it did not start, or ""."""
    host.FAILS.pop(pid, None)
    await host.reload(pid)
    return await host.backend_check(pid)


def _check(host, pid):
    """The two folders and the two descriptions, once nothing stands against going back."""
    live, old = _places(host, pid)
    if own_way(host, pid):
        raise BackError(*(("linked", LINKED) if host._link(live) else ("own_way", HELPER)))
    if not kept(host, pid):
        raise BackError("nothing_kept", NOTHING)
    host.restore_ready(
        live
    )  # Raises for a folder that Framey did not make, and for somebody's own work.
    if unfit := host.gate({**_meta(old), "id": pid}):
        raise BackError("incompatible", unfit)
    return live, old, _meta(live), _meta(old)


async def _settle_rights(host, pid):
    """Its part with administrator rights goes along where it can, and never gains any."""
    admin = host.use("fy_admin")
    if not admin:
        return
    try:
        await admin.settle(host, pid)
    except Exception as error:
        host.log("plugin", pid, "its part with administrator rights did not go along:", error)


async def go_back(host, pid):
    """Exchange the two copies. The caller holds the lock for changing plugins.

    Returns the version that is here now, whether its own settings came back with it, and "todays" when it should have had
    them and did not. If it does not start, all is as it was.
    """
    live, old, ours, theirs = await asyncio.to_thread(_check, host, pid)
    names = [str(m.get("version") or "?") for m in (theirs, ours)]
    before, older = fy_hold.held(host, pid), _is_older(old, live)
    state, failed, known = host.module_state(pid), host.FAILS.get(pid), settings.note(old)
    other_data = settings.data_version(old) != settings.data_version(live)
    theirs_come, brought = settings.belongs(old, live), False
    await settings.end(host, pid)
    try:
        # Before anything else: an older version may throw away what it does not know.
        await asyncio.to_thread(settings.make_way, host, pid, old, live)
        laid = settings.laid(live)
        if older:
            settings.later(live)
        await asyncio.to_thread(os.sync)
        await asyncio.to_thread(_swap, host, live, old)
    except (OSError, BackError, UpdateError):
        with contextlib.suppress(OSError):
            await asyncio.to_thread(settings.let_be, host, pid, live)
        await host.reload(pid)
        raise
    try:
        # The older one is in place now, so it is held first: a cut must not undo the person's choice.
        if older:
            fy_hold.hold(host, pid, names[0])
        else:  # A freeze by hand from before is there again, unless the person let it update since.
            fy_hold.put_back(host, pid, known.get("held") if before else None)
        # Before the start, the plugin's program may be a part of what changes along, and before its settings come: those
        # of a plugin that keeps its rights stay with them.
        await _settle_rights(host, pid)
        # Both are needed: the ones to bring, and a copy of those that would go.
        can_bring = laid and known.get("settings") is True and not settings.elsewhere(host, pid)
        if can_bring and theirs_come:
            await settings.end(host, pid)
            await asyncio.to_thread(settings.bring, host, pid, live, old)
            brought = True
        why = await _start(host, pid)
        if why and can_bring and not brought:
            why = await _with_its_own(host, pid, live, old, why)
            brought = True
        if why:
            raise BackError("start_failed", NOT_STARTED % tuple(names))
    except Exception as error:
        host.log("plugin", pid, "could not go back:", error)
        await _undo(host, pid, live, old, names, (before, state, failed), laid)
        raise
    off = older and can_bring and not brought and pid in host.settings()["disabled"]
    await asyncio.to_thread(_leave, host, pid, live, off)
    todays = {"todays": True} if older and other_data and not brought else {}
    return {"ok": pid, "version": names[0], "settings": brought, **todays}


def _leave(host, pid, live, off):
    """The version in `live` is here now, so what lay with it, and what waited for it, is given up. `off`: it has not started
    yet, and may need its own settings when it does. Nothing here may undo the change."""
    try:
        settings.arrived(host, pid, live)
        settings.wait(live) if off else settings.drop(host, pid, live)
        settings.tidy(host, pid)
    except Exception as error:
        host.log("plugin", pid, "settings from before stay beside it:", error)


async def _with_its_own(host, pid, live, old, why):
    """The older one, in `live`, did not start with the newer settings. Its own come back; why it does not start then, or ""."""
    host.log("plugin", pid, "did not start with the newer settings:", why)
    await settings.end(host, pid)
    await asyncio.to_thread(settings.bring, host, pid, live, old, spoiled=True)
    return await _start(host, pid)


async def first_start(host, pid):
    """It went back while it was off, and is turned on now. Those of the newer version have their folder already."""
    live, old = _places(host, pid)
    if not settings.note(live).get("untried"):
        return
    try:
        if why := await host.backend_check(pid):
            await settings.end(host, pid)
            await asyncio.to_thread(settings.keep_changes, host, pid, old)
            await _with_its_own(host, pid, live, old, why)
        await asyncio.to_thread(settings.drop, host, pid, live)
    except (OSError, ValueError) as error:
        # They still lie there, for the next time it is turned on.
        host.log("plugin", pid, "its own settings did not come back:", error)
        await host.reload(pid)


async def before_rollback(host, pid):
    """Its program ends, and before an older version comes, the settings of now get their folder. Why they do not, or ""."""
    live, old = _places(host, pid)
    await settings.end(host, pid)
    try:
        await asyncio.to_thread(settings.make_way, host, pid, old, live)
        return ""
    except UpdateError as error:
        await host.reload(pid)
        return error.message


async def _undo(host, pid, live, old, names, was, laid):
    before, state, failed = was
    try:
        await settings.end(host, pid)
        await asyncio.to_thread(_swap, host, live, old)
        fy_hold.put_back(host, pid, before)
        if settings.elsewhere(host, pid):
            # Those in use are not here, so today's keep their folder.
            await asyncio.to_thread(settings.drop, host, pid, live)
        else:
            if laid:
                await asyncio.to_thread(settings.put_back, host, pid, live)
            await asyncio.to_thread(settings.let_be, host, pid, live)
        if state:
            host.set_module_state(pid, state)
        await _settle_rights(host, pid)
    except Exception as error:
        host.log("plugin", pid, "could not be put back:", error)
        raise BackError("restore_failed", NOT_BACK % tuple(names)) from error
    finally:
        await host.reload(pid)
    if failed:
        host.FAILS[pid] = failed
