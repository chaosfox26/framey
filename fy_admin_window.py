"""The switch "Administrator rights" on a plugin's card.

Turning it on is the whole yes. When the administrator's part was never set up, the switch stays on and waits for the
Framey App. Then it goes on by itself: Framey looks when it starts and when its window opens.

Front door: METHODS for the window, card for the list of plugins, go_on, followed for a plugin turned on or
off, and own_service and gone for its removal.
"""

import os
import time
from pathlib import Path

import fy_admin
import fy_admin_entry
import fy_admin_wish
from fy_catalog_format import CatalogError
from fy_update_words import UpdateError

SERVICES = "etc/systemd/system"
# The plugin is not to blame, so the next look tries again.
LATER = frozenset(
    "administrator_offline administrator_busy administrator_missing administrator_silent busy".split()
)
_going = set()  # (host, plugin) that is on its way right now.
AGAIN = (
    60  # Seconds between two tries to bring one in line. Each may keep SteamOS busy for as long.
)
_tried = {}  # {(host, plugin): when}


def own_service(host, pid):
    """Its service that somebody set up with the maker's own installer, or ""."""
    unit = fy_admin_entry.unit(fy_admin.asks(host, pid))
    if not unit or host.SYSTEM is None or fy_admin.has(host, pid):
        return ""
    there = (host.SYSTEM / SERVICES / (unit + ".service")).exists()
    return unit if there else ""


def _gone(host, pid):
    """Its service was taken away behind Framey's back, for example by its maker's own uninstaller."""
    if fy_admin.has(host, pid) != fy_admin_entry.SERVICE or host.SYSTEM is None:
        return False
    unit = fy_admin_entry.unit(fy_admin.asks(host, pid))
    if not unit:
        return False
    try:
        os.stat(host.SYSTEM / SERVICES / (unit + ".service"))
    except FileNotFoundError:
        return True
    except OSError:
        pass  # Not allowed to look: that does not say that it is gone.
    return False


def astray(host):
    """Plugins that have their rights although the switch is off, or whose service is gone although it is on."""
    wishes, off = fy_admin_wish.known(host), host.settings()["disabled"]
    if wishes is None or not host.PLUGINS.is_dir():
        return []
    return [
        pid
        for pid in sorted(x.name for x in host.PLUGINS.iterdir() if host.ok_id(x.name))
        if fy_admin.has(host, pid)
        and (
            pid not in off and _gone(host, pid)
            if wishes.get(pid, {}).get("on")
            else fy_admin.asks(host, pid)
        )
    ]


def card(host, pid):
    """What the card shows, or None for a plugin that wants no such rights.

    "on" is the switch and "has" whether it counts already. "waits" is "app", "setup" (see fy_admin.waits_for) or "now" in
    between, and "wrong" says why it did not go. "still" is a switch that was turned off and has its rights nevertheless, so "on" stays true. "update"
    says that only a newer version can have them. "own" is a service that the maker's own installer set up. "refused" says
    why it can never have them, and then there is no switch.
    """
    wants = fy_admin.asks(host, pid)
    if not wants:
        return None
    if why := fy_admin.refused(host, pid):
        return {**fy_admin_entry.parts(wants), "on": False, "has": False, "refused": why}
    on, wrong = fy_admin_wish.on(host, pid), fy_admin_wish.wrong(host, pid)
    has = bool(fy_admin.has(host, pid))
    still = has and not on
    waits = ""
    if on and not has:
        if (host, pid) in _going:
            waits = "now"
        elif not Path(fy_admin.DOOR).exists():
            waits = fy_admin.waits_for()
    elif on and pid not in host.settings()["disabled"] and _gone(host, pid):
        has, waits = False, "" if wrong else "now"
    return {
        **fy_admin_entry.parts(wants),
        "on": on or still,
        "has": has,
        "still": still,
        "waits": waits,
        "wrong": wrong,
        "update": wrong == fy_admin.WORDS["other_version"],
        "own": bool(own_service(host, pid)),
    }


def pending(host):
    """Plugins whose switch is on and does not count yet. One that is turned off waits until it is on again."""
    off = host.settings()["disabled"]
    return [
        pid
        for pid, wish in (fy_admin_wish.known(host) or {}).items()
        if wish["on"]
        and pid not in off
        and (host, pid) not in _going
        and (host.PLUGINS / pid).exists()
        and fy_admin.asks(host, pid)
        and not fy_admin.has(host, pid)
        and not fy_admin.refused(host, pid)
    ]


async def go_on(host):
    """Give what waits, once the part is there, and try again what did not work."""
    if not Path(fy_admin.DOOR).exists():
        return
    for pid in pending(host):
        await _give(host, pid)
    for pid in astray(host):
        now = time.monotonic()
        if now - _tried.get((host, pid), -AGAIN) >= AGAIN:
            _tried[host, pid] = now
            await _bring_in_line(host, pid)


async def _bring_in_line(host, pid):
    import fy_update_base

    try:
        async with fy_update_base.changing(host):
            await fy_admin.settle(host, only=pid)
    except (CatalogError, UpdateError) as error:
        host.log("plugin", pid, "with administrator rights is not in line yet:", error)


async def _give(host, pid):
    _going.add((host, pid))
    try:
        await fy_admin.give(host, pid, lambda: fy_admin_wish.on(host, pid))
        if pid in host.settings()["disabled"]:
            await fy_admin.follow_switch(host, pid, False)
        if fy_admin_wish.on(host, pid):
            fy_admin_wish.turn(host, pid, True)
        return {"ok": pid}
    except CatalogError as error:
        if not fy_admin_wish.on(host, pid):
            return {"ok": pid}  # Turned off again meanwhile.
        if error.code == "administrator_missing":
            fy_admin_wish.turn(host, pid, True)
            return {"ok": pid, "waits": fy_admin.waits_for()}
        said = error.message.removesuffix(fy_admin.NOTHING)
        fy_admin_wish.turn(host, pid, error.code in LATER, said)
        return {"error": said, "code": error.code}
    finally:
        _going.discard((host, pid))


def _asked(host, pid):
    if not host.ok_id(pid) or not host.manifest(host.PLUGINS / pid):
        raise CatalogError("bad_arg", "unknown plugin")
    return pid


async def turn_on(host, pid):
    try:
        if not fy_admin.asks(host, _asked(host, pid)):
            raise CatalogError("bad_arg", "This plugin needs no administrator rights")
        if why := fy_admin.refused(host, pid):
            raise CatalogError("administrator_refused", why)
    except CatalogError as error:
        return {"error": error.message, "code": error.code}
    fy_admin_wish.turn(host, pid, True)
    if fy_admin.has(host, pid) or (host, pid) in _going:
        return {"ok": pid}
    return await _give(host, pid)


async def turn_off(host, pid):
    try:
        fy_admin_wish.turn(host, _asked(host, pid), False)
    except CatalogError as error:
        return {"error": error.message, "code": error.code}
    if not pending(host):
        fy_admin.wanted(host, False)
    try:
        if fy_admin.has(host, pid):
            _tried.pop((host, pid), None)
            if behind := await fy_admin.take_back(host, pid):
                fy_admin_wish.turn(host, pid, False, behind)
    except CatalogError as error:
        said = error.message.removesuffix(fy_admin.NOTHING)
        if fy_admin.has(host, pid):
            fy_admin_wish.turn(host, pid, False, said)  # The card says it, and go_on() tries again.
        return {"error": said, "code": error.code}
    return {"ok": pid}


async def followed(host, pid, on):
    """After a plugin was turned on or off. Returns what went wrong, or ""."""
    said = ""
    try:
        await fy_admin.follow_switch(host, pid, on)
    except CatalogError as error:
        said = error.message.removesuffix(fy_admin.NOTHING)
    if on and pid in (*pending(host), *astray(host)):
        _tried.pop((host, pid), None)
        host.spawn(go_on(host))
        return ""  # What is missing comes by itself now.
    return said


def gone(host, pid):
    """The plugin was removed. Installed again, it begins without rights."""
    fy_admin_wish.turn(host, pid, False)
    if not pending(host):
        fy_admin.wanted(host, False)


async def state(host, pid):
    """The same as in the list, for the plugin's own page."""
    return (card(host, pid) if host.ok_id(pid) else None) or {}


METHODS = {"admin_on": turn_on, "admin_off": turn_off, "admin_state": state}
