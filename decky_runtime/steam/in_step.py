"""Keeps the rooms in step with what is turned on in Framey, for the loader (fy_backends.py) and Framey's window."""

import asyncio
import re
import weakref

from . import shown
from .rooms import Plugin

PLACE = re.compile(r"(?:[0-9a-f]{16})?")
_TURNS = weakref.WeakKeyDictionary()


async def follow(host, rooms, look, pid=None):
    """This plugin, or all of them, were loaded anew: a room for each that may run and needs Steam. `look(meta)` gives
    the plugin as the rooms know it, or None. One round at a time, so the last one also has the last word."""
    async with _TURNS.setdefault(host, asyncio.Lock()):
        ids = {meta["id"]: meta for meta in host.manifests() if host.decky_managed(meta)}
        for it in [pid] if pid else sorted({*ids, *rooms.on()}):
            plugin = None
            if it in ids and host.may_load(ids[it]):
                try:
                    plugin = await look(ids[it])
                except OSError as problem:
                    host.log("decky plugin", it, "could not be read:", type(problem).__name__)
            # Reading took a moment, and it may be off by now.
            if isinstance(plugin, Plugin) and host.may_load(ids[it]):
                await rooms.turn_on(plugin, person=pid is not None)
            else:
                await rooms.turn_off(it)


async def leave(rooms, pid=None):
    """Before the helper of this plugin, or of all, ends: they go while it can still save something for them."""
    await asyncio.gather(*(rooms.turn_off(it) for it in ([pid] if pid else rooms.on())))


async def panel(host, rooms, pid, place):
    """For Framey's window: draw the panel into the element marked `place`. {"room": False}: it has no room, and the
    window runs the plugin itself."""
    if not isinstance(place, str) or not PLACE.fullmatch(place):
        return {"error": "bad place", "code": "invalid_arguments"}
    uses, _ = rooms.answers.allowed(pid, shown.mark(host.plugin_dir(pid)))
    return {"room": True, "why": await rooms.show(pid, place)} if uses else {"room": False}
