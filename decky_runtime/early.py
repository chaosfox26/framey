"""Starts the helpers of Decky plugins that have work of their own, as Decky does when the headset starts.

Gently: when Steam and Framey have settled, after the plugins made for Framey 1.0. First it reads which helpers those
are, then it starts them one after another, and only into memory that is free. Nobody rests for them, so on a full
headset fewer start. The others wait, and so does one that had to end for another plugin: they start once there is
room, or at the first call, and their card says who uses the room. Not in a start in which something of Framey or Steam
was broken, or without plugins.

One whose start fails is not tried again until its code changes or a person turns it on. Each reading and each start is
noted before it begins: twice in a row without an end counts too, because it may have taken Framey down with it.

Front door: want, and why_late for the plugin's card."""

import asyncio
import hashlib
import json
import weakref

from . import own_work

# By plugin: the "mark" of its code, "own": has it work of its own (None: not known yet), and how often in a row it was
# "read" without an answer and "tried" without a start that held.
FILE = "decky-early.json"
TRIES = 2
UNCHECKED = (
    "Its helper could not be checked for work of its own, so it starts when you first use it."
)
FAILED = "Its helper did not start by itself, so it starts when you first use it."
WAITS = "Its helper waits for room"  # fy-home-plugins.js knows it by these words.
ONLY_ONE = "Only one plugin may run at once, so its helper starts when you first use it."
SETTLED = 30  # Seconds from the plugins' start until the first look
LOOK, LOOKS = 10, 30  # Seconds between looks for a good moment, and how many
HOLDS = 10  # Seconds a helper has to live to count as started. The next one begins after them.
FOR_LONG = 24 * 3600  # Seconds. Whoever sleeps this long is woken when something ends.
NOT_ITS_FAULT = ("memory", "busy", "busy_workers", "stopped")
_WAITING = weakref.WeakKeyDictionary()  # host -> the plugins whose turn is still to come, in order
_NO_ROOM = (
    weakref.WeakKeyDictionary()
)  # host -> the plugins that found no room when it was their turn
_WATCHED = weakref.WeakSet()  # hosts for which somebody sleeps until there is room


def want(host, job, pid=None):
    """All Decky plugins were loaded, or this one, because a person turned it on or off or changed it. That may have made
    room for others with work of their own. `job(host, work)` runs work that ends with Decky support."""
    notes = _notes(host)
    ids = [
        meta["id"]
        for meta in host.manifests()
        if (pid in (None, meta["id"]) or _may_start(notes.get(meta["id"])))
        and host.decky_managed(meta)
        and host.may_load(meta)
        and _main(host, meta["id"]).is_file()
    ]
    if pid in ids:
        _note(host, pid, read=0, tried=0)
    _queue(host, job, ids)


def _queue(host, job, ids):
    if host in _WAITING:
        _WAITING[host].update(dict.fromkeys(ids))
    elif ids:
        _WAITING[host] = dict.fromkeys(ids)
        job(host, _go(host, job))


def _may_start(note):
    """Has it work of its own, or may it have some, and has neither the reading nor the start failed too often?"""
    if not note or note["own"] is False:
        return False
    return note["tried" if note["own"] else "read"] < TRIES


def _for_room(host):
    """Those that do not run because others took the room, or were there first. Not one that ended by itself."""
    if not host.supervisor:
        return []
    now = host.supervisor.status()
    late = _NO_ROOM.setdefault(host, set())
    late -= {
        pid for pid, it in now.items() if it.get("state") != "stopped"
    }  # Somebody has used it.
    late = late | {pid for pid, it in now.items() if it.get("note")}  # It had to end for another.
    notes = _notes(host) if late else {}
    return [pid for pid in sorted(late) if _may_start(notes.get(pid)) and _rests(host, pid)]


async def _when_there_is_room(host, job, had):
    """Sleeps until something ends in the supervisor. Nothing is asked before that. `had`: those that had their turn
    just now and did not miss it for want of room. They come again only once something has ended."""
    if host in _WATCHED:
        return
    _WATCHED.add(host)
    try:
        while True:
            late = [pid for pid in _for_room(host) if pid not in had] if _calm(host) else []
            if any(host.supervisor.holders(pid) is None for pid in late):
                break
            await host.supervisor.room_freed(FOR_LONG)
            await asyncio.sleep(SETTLED)
            had = ()
    finally:
        _WATCHED.discard(host)
    _queue(host, job, late)


def _main(host, pid):
    return host.plugin_dir(pid) / "vendor" / "decky" / "main.py"


def _calm(host):
    """Everything is up and well: Framey, Steam's page, and the plugins made for 1.0."""
    way_out = host.use("fy_way_out")
    if (
        host.safe()
        or host.UNREPAIRED
        or host.CARD
        or host.DOUBT
        or not way_out
        or not host.supervisor
    ):
        return False
    return way_out.calm(host) and not host.supervisor.old.coming()


def why_late(host, pid):
    """In words, if this helper waits for the first use though it may have work of its own. Else an empty text."""
    try:
        large = _main(host, pid).stat().st_size > own_work.MOST
    except OSError:
        return ""  # It has no helper.
    if host.supervisor and _state(host, pid) not in (None, "stopped"):
        return ""
    note = _notes(host).get(pid, {})
    if large or note.get("own", False) is None and note["read"] >= TRIES:
        return UNCHECKED
    if note.get("tried", 0) >= TRIES:
        return FAILED
    if pid not in _for_room(host):
        return ""
    if host.supervisor.only_called():
        return ONLY_ONE
    users = host.supervisor.holders(pid)
    return "" if users is None else _waits(users)


def _waits(users):
    # Longer names would push the end of the sentence out of the plugin's screen.
    users = [n if len(n) <= 24 else n[:23].rstrip() + "…" for n in dict.fromkeys(users)]
    said = WAITS + ". It starts by itself."
    if not users:
        return said
    if len(users) > 2:
        named = "%s, %s and %d more" % (*users[:2], len(users) - 2)
    else:
        named = " and ".join(users)
    return "%s %s %s the room." % (said, named, "use" if len(users) > 1 else "uses")


async def _go(host, job):
    had = set()
    try:
        await asyncio.sleep(SETTLED)
        for _ in range(LOOKS):
            if _calm(host):
                break
            await asyncio.sleep(LOOK)
        works = {}  # All are read first: once the room is taken, nobody could be told what still waits for it.
        while (_WAITING[host] or works) and _calm(host):
            if _WAITING[host]:
                pid = next(iter(_WAITING[host]))
                del _WAITING[host][pid]
                had.add(pid)
                _NO_ROOM.get(host, set()).discard(pid)
                works.pop(pid, None)
                if await _works(host, pid):
                    works[pid] = None
            else:
                pid = next(iter(works))
                del works[pid]
                await _start(host, pid)
        # Whoever is left when it was not calm any more waits too, or nobody would think of it again.
        _NO_ROOM.setdefault(host, set()).update(_WAITING[host], works)
    finally:
        del _WAITING[host]
    if host.supervisor and any(map(_may_start, _notes(host).values())):
        job(host, _when_there_is_room(host, job, had - _NO_ROOM.get(host, set())))


def _no_room(host, pid):
    """Is there none for it? Then it is noted who waits."""
    if host.supervisor.holders(pid) is None:
        return False
    _NO_ROOM.setdefault(host, set()).add(pid)
    return True


def _rests(host, pid):
    """The plugin, if its helper may run and does not."""
    meta = host.manifest(host.plugin_dir(pid))
    return meta if meta and host.may_load(meta) and _state(host, pid) == "stopped" else None


async def _works(host, pid):
    meta = _rests(host, pid)
    return bool(meta) and await _has_own_work(host, pid, meta.get("version"))


async def _start(host, pid):
    if not _rests(host, pid) or _no_room(host, pid):
        return
    if not _try(host, pid, "tried"):
        return
    failed = ""  # If it finds no room now, another was faster.
    try:
        if await host.supervisor.early(pid):
            await asyncio.sleep(HOLDS)
            if _state(host, pid) not in ("ready", "stopped"):
                failed = "it ended by itself"
        else:
            _no_room(host, pid)
    except Exception as problem:
        if getattr(problem, "code", None) not in NOT_ITS_FAULT:
            failed = str(problem) or type(problem).__name__
        else:
            _no_room(host, pid)
    finally:  # Also when Framey ends in the ordinary way meanwhile.
        _note(host, pid, tried=TRIES if failed else 0)
    if failed:
        host.log(
            "decky plugin",
            pid,
            "could not start by itself, and is not tried again until it is used:",
            failed,
        )


async def _has_own_work(host, pid, version):
    path = _main(host, pid)
    try:
        if path.stat().st_size > own_work.MOST:
            return False
        code = await asyncio.to_thread(path.read_bytes)
    except OSError:
        return False
    mark = hashlib.sha256(str(version).encode() + b"\0" + code).hexdigest()[:16]
    known = _notes(host).get(pid, {})
    if known.get("mark") != mark:
        _note(host, pid, mark=mark, own=None, read=0, tried=0)
    elif known["own"] is not None:
        return known["own"]
    if _no_room(host, pid) or not _try(host, pid, "read"):  # Reading takes memory too.
        return False
    own = await asyncio.to_thread(own_work.ask, path)
    _note(host, pid, own=own)
    if (
        own is None
    ):  # After a SteamOS update this may be the only sign that Python needs more than it may take.
        host.log(
            "decky plugin", pid, "reading its helper gave no answer, so it starts at its first use"
        )
    return own


def _try(host, pid, what):
    """Noted before it begins, because it may end Framey. Once can have been a power cut."""
    times = _notes(host).get(pid, {}).get(what, 0)
    if times < TRIES:
        _note(host, pid, **{what: times + 1})
    return times < TRIES


def _state(host, pid):
    return host.supervisor.status().get(pid, {}).get("state")


def _notes(host):
    try:
        kept = json.loads(host.read(host.CONF.parent / FILE, 65536))
        good = {
            pid: note
            for pid, note in kept.items()
            if type(note["mark"]) is str and note["own"] in (True, False, None)
        }
        return {
            pid: note
            for pid, note in good.items()
            if type(note["read"]) is type(note["tried"]) is int
        }
    except (OSError, ValueError, RecursionError, AttributeError, KeyError, TypeError):
        return {}


def _note(host, pid, **news):
    there, notes = {meta["id"] for meta in host.manifests()}, _notes(host)
    notes[pid] = {**notes.get(pid, {}), **news}
    try:
        host.use("fy_store").write_json_atomic(
            host.CONF.parent / FILE, {it: note for it, note in notes.items() if it in there}
        )
    except Exception as problem:
        host.log(FILE, "could not be saved:", type(problem).__name__)
