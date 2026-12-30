"""Keeps the rooms in step with what is turned on in Framey, for fy_rooms.py."""

import asyncio
import collections
import re
import weakref

from . import words
from .rooms import Plugin

PLACE = re.compile(r"(?:[0-9a-f]{16})?")
_TURNS = weakref.WeakKeyDictionary()
_COMING = (
    weakref.WeakKeyDictionary()
)  # rooms -> how many rounds are still to decide about each plugin
_LEFT = (
    weakref.WeakKeyDictionary()
)  # rooms -> who left its room, until the next round says what comes of it
_ASKED = weakref.WeakKeyDictionary()  # rooms -> whose page is open meanwhile


def follow(host, rooms, known, look, pid=None, only=None):
    """This plugin, or all of them, or all of `only` this kind, were loaded anew: a room for each that may run and needs
    one. `known()` gives them, {id: (manifest, kind)}, and `look(manifest, kind)` the plugin as the rooms know it, or
    None. To be awaited, but from the call on it is known that they are coming."""
    ids = known()
    coming = collections.Counter(
        it for it in ([pid] if pid else ids) if it in ids and host.may_load(ids[it][0])
    )
    _COMING.setdefault(rooms, collections.Counter()).update(coming)
    _LEFT.setdefault(rooms, set()).difference_update([pid] if pid else ids)
    return _follow(host, rooms, known, look, pid, only, coming)


async def _follow(host, rooms, known, look, pid, only, coming):
    """One round at a time, so the last one also has the last word."""
    try:
        async with _TURNS.setdefault(host, asyncio.Lock()):
            ids = known()
            for it in [pid] if pid else sorted({*ids, *rooms.on(only)}):
                plugin = None
                if it in ids and host.may_load(ids[it][0]):
                    try:
                        plugin = await look(*ids[it])
                    except (OSError, ValueError) as problem:
                        host.log("plugin", it, "could not be read:", type(problem).__name__)
                # Reading took a moment, and it may be off by now.
                if isinstance(plugin, Plugin) and host.may_load(ids[it][0]):
                    await rooms.turn_on(plugin, person=pid is not None)
                else:
                    await rooms.turn_off(it)
                _decided(rooms, coming, it)
    finally:
        for it in list(coming):
            _decided(rooms, coming, it)


def _decided(rooms, coming, pid):
    if not coming.pop(pid, 0):
        return
    _COMING[rooms][pid] -= 1
    if _COMING[rooms][pid] <= 0:
        del _COMING[rooms][pid]
        if pid in _ASKED.get(rooms, ()):
            _ASKED[rooms].discard(pid)
            rooms.tell_window(pid)


async def leave(rooms, pid=None, only=None):
    """Before the helper of this plugin, or of all, ends: they go while it can still save something for them."""
    going = [pid] if pid else rooms.on(only)
    _LEFT.setdefault(rooms, set()).update(going)
    await asyncio.gather(*(rooms.turn_off(it) for it in going))


def undecided(rooms, pid=None):
    """Did this plugin, or any, leave its room without a word since on what comes of it?"""
    left = _LEFT.get(rooms, ())
    return pid in left if pid else bool(left)


async def panel(host, rooms, pid, place, mark):
    """For Framey's window: draw the panel into the element marked `place`. {"room": False}: it has no room, and the
    window runs the plugin itself. `mark()`: of the code that lies there now. So does one that asks for nothing of Steam and whose room could not open, but not
    one that was stopped there. While that is not decided, the page waits: a plugin must never run in both."""
    if not isinstance(place, str) or not PLACE.fullmatch(place):
        return {"error": "bad place", "code": "invalid_arguments"}
    uses, _ = rooms.answers.allowed(pid, mark())
    if not uses and pid not in rooms.on() and not rooms.answers.why_off(pid):
        if place and (_COMING.get(rooms, {}).get(pid) or pid in _LEFT.get(rooms, ())):
            _ASKED.setdefault(rooms, set()).add(pid)
            return {"room": True, "why": words.PANEL[""]}
        return {"room": False}
    return {"room": True, "why": await rooms.show(pid, place)}
