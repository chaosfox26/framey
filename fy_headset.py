"""Tells plugins when the headset goes to sleep and wakes up, comes on or off the charger, or has a network.

One pair of ears for all of them (fy_headset_ear.py), and only while a plugin that is on wants to know. It keeps who
wants what: functions in a plugin's Python (fy_supervisor.py), its page in Framey's window (fy-headset.js), and its room
inside Steam (inside_steam/room-api.js).

Front door: headset_changed(host), invalidate(host, pid), state(host), METHODS. When somebody sleeps is never logged.
"""

import asyncio
import itertools
import weakref

import fy_headset_ear
import fy_system_bus

KINDS = ("sleep", "wake", "power", "network")
HOOKS = {
    "sleep": "headset_sleeps",
    "wake": "headset_wakes",
    "power": "headset_power",
    "network": "headset_network",
}
IN_TIME = 0.8  # Seconds for everybody together before the headset sleeps. The rest of the second is the way there.
AFTERWARDS = 10  # Seconds for each function when nothing waits for it
EVENT = "headset"  # To Framey's window
ROOM_EVENT = (
    "framey headset"  # To a room. No plugin can use this name, because it has a space in it.
)
FRESH = 1  # Seconds for which an answer about the state counts
PLAYED = 3600  # The pretended sleep in the test room was one hour long,
NIGHT = 1.5  # and this many seconds, so that one can see what the plugin shows.
NOTHING_THERE = "It has nothing for sleep and waking yet"

_HOSTS = weakref.WeakKeyDictionary()


class _Place:
    """One page or room that wants news. `there()`: is it still the same one?"""

    def __init__(self, pid, kinds, there, tell):
        self.pid, self.kinds, self.there, self.tell = pid, kinds, there, tell


class _Headset:
    def __init__(self, host):
        self.host, self.places = host, {}
        self.ear = fy_headset_ear.Ear(self.news, host.log, fy_system_bus.address())
        self.numbers, self.waiting = itertools.count(1), {}
        self.looked, self.looking, self.closed = 0.0, None, False

    # ---------- who wants what ----------

    def hearing(self):
        supervisor = self.host.supervisor
        return supervisor.hearing() if supervisor else {}

    def changed(self):
        if self.closed:
            return
        for key in [key for key, place in self.places.items() if not place.there()]:
            del self.places[key]
        wanted = {kind for place in self.places.values() for kind in place.kinds}
        for hooks, on_wake in self.hearing().values():
            wanted.update(kind for kind, hook in HOOKS.items() if hook in hooks)
            if on_wake:
                wanted.add("wake")
        self.ear.want(wanted)

    def listen(self, pid, kinds, room):
        key = (pid, room)
        self.places.pop(key, None)
        if kinds:
            self.places[key] = self._room(pid, kinds) if room else self._page(pid, kinds)
        self.changed()

    def _page(self, pid, kinds):
        host, window = self.host, _window(self.host)
        token = _token(host, pid)

        def there():
            return _window(host) == window and host.TOKS.get(token) == pid

        def tell(news):
            return host.notify_page("_core", EVENT, {**news, "to": pid})

        return _Place(pid, kinds, there, tell)

    def _room(self, pid, kinds):
        host = self.host

        def there():
            rooms = host.MODS.get("fy_rooms")
            return bool(rooms and pid in rooms.there(host))

        async def tell(news):
            host.MODS["fy_rooms"].tell(host, pid, ROOM_EVENT, news)

        return _Place(pid, kinds, there, tell)

    # ---------- telling ----------

    async def news(self, kind, value):
        """Everybody at once. Before sleep it returns when all are done, or when the time is up."""
        self.changed()
        self.looking = None  # An answer from before this news is too old, also after a night: its clock stood still.
        limit = IN_TIME if kind == "sleep" else AFTERWARDS
        jobs = [
            asyncio.ensure_future(self.one(tell, limit))
            for tell in self.tellers(kind, value, limit)
        ]
        if jobs:
            await asyncio.wait(jobs, timeout=limit)
        if kind == "wake":
            await self.start_for_waking(value)

    def tellers(self, kind, value, limit, only=None):
        """What to do for each plugin that wants this news: functions without arguments, each gives an answer to wait for."""
        found = []
        for pid, (hooks, _) in self.hearing().items():
            if HOOKS[kind] in hooks and only in (None, pid):
                found.append(
                    lambda pid=pid: self.host.supervisor.headset(pid, HOOKS[kind], value, limit)
                )
        for place in list(self.places.values()):
            if kind in place.kinds and only in (None, place.pid) and place.there():
                found.append(lambda place=place: self.ask(place, kind, value))
        return found

    @staticmethod
    async def one(tell, limit):
        """Why it went wrong, or "". A plugin's mistake is its own, and the log must not say when somebody slept."""
        try:
            await asyncio.wait_for(tell(), limit)
        except asyncio.TimeoutError:
            return "It took longer than %g seconds" % limit
        except Exception as error:
            return str(error)[:300] or type(error).__name__
        return ""

    async def ask(self, place, kind, value):
        """A page or a room says when its functions are through."""
        number, done = next(self.numbers), asyncio.get_running_loop().create_future()
        self.waiting[number] = place.pid, done
        try:
            await place.tell({"kind": kind, "value": value, "number": number})
            error = await done
        finally:
            del self.waiting[number]
        if error:
            raise RuntimeError(error)

    def heard(self, pid, number, error):
        owner, done = self.waiting.get(number, (None, None))
        if owner == pid and not done.done():
            done.set_result(error if isinstance(error, str) else "")

    async def start_for_waking(self, slept):
        """Plugins that rest and asked for it are started one after the other, while there is room."""
        supervisor = self.host.supervisor
        for pid, (hooks, on_wake) in self.hearing().items():
            if on_wake and not hooks:
                try:
                    with supervisor.unsaid(pid):
                        if await supervisor.early(pid):
                            await supervisor.headset(pid, HOOKS["wake"], slept, AFTERWARDS)
                except Exception:
                    continue  # Its state says that it failed. The log would say when somebody woke up.

    # ---------- how it is now ----------

    async def state(self):
        """One question to the system for everybody who asks within a second."""
        now = self.host.mono()
        if self.looking is None or self.looking.done() and now - self.looked > FRESH:
            self.looked, self.looking = now, asyncio.ensure_future(self.ear.look())
        return dict(await asyncio.shield(self.looking))

    async def play(self, pid):
        """Sleep and waking, pretended for the plugin in the test room. The headset stays awake."""
        out = {}
        for kind, value, limit in (("sleep", None, IN_TIME), ("wake", PLAYED, AFTERWARDS)):
            tellers = self.tellers(kind, value, limit, only=pid)
            began = self.host.mono()
            wrong = await asyncio.gather(*(self.one(tell, limit) for tell in tellers))
            took = self.host.mono() - began
            out[kind] = {
                "heard": len(tellers),
                "took": round(took, 2),
                "late": took >= limit,
                "error": next(filter(None, wrong), ""),
            }
            if tellers and kind == "sleep":
                await asyncio.sleep(NIGHT)
        return out


def _window(host):
    sender = host.ui_sender()
    return sender, getattr(sender, "core", None)


def _token(host, pid):
    return next((token for token, owner in host.TOKS.items() if owner == pid), None)


def _of(host):
    if host not in _HOSTS:
        _HOSTS[host] = _Headset(host)
    return _HOSTS[host]


def headset_changed(host):
    """A plugin started, ended, or was turned on or off."""
    _of(host).changed()


def invalidate(host, pid=None):
    """This plugin's page or room may be gone, or all of them. Who is still there is seen a moment later."""
    if host in _HOSTS:
        host.loop().call_soon(_HOSTS[host].changed)


async def shutdown(host):
    if host in _HOSTS:
        _HOSTS[host].closed = True
        await _HOSTS[host].ear.close()


async def state(host):
    return await _of(host).state()


async def hostcall(host, pid, arg):
    """For a plugin's Python: await fy.headset_state()"""
    return await state(host)


async def headset_state(host, arg=None):
    return await state(host)


async def headset_listen(host, arg):
    """{"kinds": [...]} is everything that this page or room wants from now on. None of them: nothing any more."""
    kinds = arg.get("kinds")
    if not isinstance(kinds, list) or any(kind not in KINDS for kind in kinds):
        return {"error": "Framey knows only: " + ", ".join(KINDS), "code": "invalid_arguments"}
    _of(host).listen(arg["pid"], frozenset(kinds), arg.get("room") is True)
    return {"ok": True}


async def headset_heard(host, arg):
    _of(host).heard(arg["pid"], arg.get("number"), arg.get("error"))
    return {"ok": True}


async def headset_play(host, pid):
    if not isinstance(pid, str) or not host.guest(pid):
        return {"error": "Open your plugin first.", "code": "not_open"}
    out = await _of(host).play(pid)
    if not out["sleep"]["heard"] and not out["wake"]["heard"]:
        return {"error": NOTHING_THERE, "code": "nothing_there"}
    return {"ok": True, **out}


METHODS = {
    "headset_state": headset_state,
    "headset_listen": headset_listen,
    "headset_heard": headset_heard,
    "headset_play": headset_play,
}
