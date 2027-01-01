"""Finds out which plugin makes Steam show an error, when the card about it cannot tell and a person asks for it.

It turns the plugins off one after another until Steam's page is well, and then on again one after another. Whoever brings the
error back was the cause and stays off. All others are on again at the end, also when Steam's page went away in the middle.
Which are off because of the search stands on disk before each of them goes, so that a Framey that starts after an end in the
middle turns them on again. A plugin that somebody else turns on or off meanwhile is left alone.

Front door, all for fy_steam_error: find, and go_on for the first look after a start.
"""

import asyncio
import contextlib
import dataclasses
import json
import os

FILE = "card-search.json"
PATIENCE = 90  # Seconds to wait for other work, such as an install.
COMES = 10  # Seconds for a plugin's code to be in Steam's page again.
ROOM = 30  # Seconds for its room inside Steam to open or to go. The search goes on without that.
FOUND, NOT_THEM, PASSED, UNKNOWN = "found", "not them", "passed", "unknown"


@dataclasses.dataclass
class Ended:
    how: str
    guilty: list = dataclasses.field(default_factory=list)  # They are off, and stay off.
    sure: bool = False  # The error came back with each of them.
    gone: bool = True  # Is Steam's error gone now?
    left: list = dataclasses.field(default_factory=list)  # Could not be turned on again.


def _path(host):
    return host.CONF.parent / FILE


def _keep(host, pids):
    """Who is off because of the search. Raises OSError when that cannot be kept."""
    if pids:
        host.use("fy_store").write_json_atomic(_path(host), pids)
    else:
        _path(host).unlink(missing_ok=True)


def _kept(host):
    try:
        saved = json.loads(host.read(_path(host), 65536))
    except (OSError, ValueError, RecursionError):
        return []
    return [pid for pid in saved if host.ok_id(pid)] if isinstance(saved, list) else []


def _is_off(host, pid):
    return pid in host.settings()["disabled"]


async def _turn(host, pid, on):
    """By the plugin's own switch, as a person does it, and until its room inside Steam is open or gone. Is it so now?"""
    end = host.mono() + PATIENCE
    while (said := await host.core("enable" if on else "disable", pid)) == host.BUSY:
        if host.mono() >= end:
            break
        await asyncio.sleep(0.5)
    rooms = host.MODS.get("fy_rooms")
    if rooms:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(rooms.settled(host), ROOM)
    if _is_off(host, pid) == on:
        host.log("the search could not turn", pid, "on:" if on else "off:", said.get("error"))
    return _is_off(host, pid) != on


class _Search:
    """`off`: whom it has turned off and not decided about yet."""

    def __init__(self, host, page, look, anew):
        self.host, self.page, self.look, self.anew = host, page, look, anew
        self.off, self.guilty = [], []
        self.scripts = self.scripts_now()

    def scripts_now(self):
        """Whose code is in this window. Framey has the part for that only once a plugin needed it."""
        targets = getattr(self.host, "targets", None)
        return set(targets.scripts_in(self.page)) if targets else set()

    async def turn(self, pid, on):
        done = await _turn(self.host, pid, on)
        if pid in self.scripts:
            await self.anew()  # Framey's own window puts these in, and takes them out.
        return done

    def can_draw(self, pid):
        """Can Framey have Steam's page drawn anew once this plugin is on again? The rooms do that, while one is open."""
        rooms = self.host.MODS.get("fy_rooms")
        ready = pid not in self.scripts or (rooms and rooms.hearing(self.host))
        return self.page == "main" and bool(ready)

    async def drawn_anew(self, pid):
        """This plugin is on again. Has Steam drawn its page with it since then?"""
        end = self.host.mono() + COMES
        while pid in self.scripts and pid not in self.scripts_now():
            if self.host.mono() >= end:
                return False
            await asyncio.sleep(0.1)
        rooms = self.host.MODS.get("fy_rooms")
        return self.can_draw(pid) and bool(rooms) and await rooms.draw_anew(self.host)

    async def go(self, among):
        gone = await self.look()
        for pid in [] if gone in (True, None) else among:
            if not _is_off(self.host, pid):
                _keep(self.host, [*self.off, pid])
                if not await self.turn(pid, False):
                    continue
                self.off.append(pid)
            elif pid not in self.off:
                continue  # Somebody else has turned it off.
            gone = await self.look()
            if gone is not False:
                break
        if gone is None:
            return Ended(UNKNOWN)
        if not gone:
            return Ended(NOT_THEM, gone=False)
        return await self.bring_back() if self.off else Ended(PASSED)

    async def bring_back(self):
        """The error is gone. The last one that went comes first: all speaks for that one. Whoever brings the error back is
        the cause only if it goes again without that one."""
        last, sure, look_again = self.off[-1], True, False
        for pid in reversed(self.off[:]):
            if not _is_off(self.host, pid):  # Somebody else has turned it on.
                self.decided(pid)
                look_again = True
                continue
            if pid == last and not self.can_draw(pid):
                sure = False  # The error could not come back. That it went with this one is all there is.
                self.found(pid)
                continue
            if not await self.turn(pid, True):
                continue  # The end of the search tries it once more, and says so.
            seen = await self.drawn_anew(pid)
            gone = await self.look()
            if gone is None:
                return Ended(UNKNOWN, self.guilty)
            if gone and (seen or pid != last):
                self.decided(pid)
                continue
            await self.turn(pid, False)
            without = await self.look()
            if without is False:
                # It is there without this one too. So it came late, from one that is on again.
                return Ended(UNKNOWN, self.guilty)
            sure = sure and not gone
            self.found(pid)
            if without is None:
                return Ended(UNKNOWN, self.guilty)
        gone = not look_again or await self.look() is True
        return Ended(FOUND if self.guilty else PASSED, self.guilty, sure, gone)

    def decided(self, pid):
        self.off.remove(pid)
        try:
            _keep(self.host, self.off)
        except OSError as e:  # If Framey ends now, the next one turns on one too many. No reason to end the search.
            self.host.log(FILE, "could not be saved:", type(e).__name__)

    def found(self, pid):
        self.decided(pid)
        self.guilty.append(pid)


async def find(host, among, page, look, anew, off=()):
    """`among`: the plugins, the likeliest first. `off`: whom of them the card has turned off already. `look()`: presses
    Steam's Refresh if its error is there. Is it gone then? None: nobody can tell, and the search ends. `anew()`: Framey's own
    window loads again. Returns Ended. Raises OSError when nothing can be kept; then nothing was turned off."""
    search = _Search(host, page, look, anew)
    search.off = [pid for pid in among if pid in off]
    try:
        ended = await search.go(among)
    except Exception:  # Not when Framey ends: then the next start brings them back.
        await _all_on(host, search)
        raise
    ended.left = await _all_on(host, search)
    return ended


async def _all_on(host, search):
    """Whoever is still off because of the search comes back."""
    left = []
    for pid in search.off:
        if _is_off(host, pid) and not await search.turn(pid, True):
            left.append(pid)
    try:
        _keep(host, [])
    except OSError as e:  # The next start finds them on, and does nothing.
        host.log(FILE, "could not be removed:", type(e).__name__)
    return left


async def go_on(host):
    """A Framey before this one ended during a search. Nobody knows what it would have found, so all of them come back."""
    those = [
        pid for pid in _kept(host) if _is_off(host, pid) and os.path.lexists(host.plugin_dir(pid))
    ]
    for pid in those:
        if await _turn(host, pid, True):
            host.log(
                pid,
                "is on again. Framey ended while it was looking for the cause of an error in Steam",
            )
    _keep(host, [])
    return those
