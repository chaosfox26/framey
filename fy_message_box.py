"""Remembers what plugins have said through Steam, so that a press leads somewhere and a restart of Steam takes nothing.

Front door: `new` and `keep` for fy_steam_messages.py; `pressed`, when Steam's page tells of a press; `heard`, when the
plugin's page does what it wants on that press; `put_back`, when Steam is back; `tell`, when Framey's window opens;
`has_any`, and `forget` for a plugin that is removed. Owns ~/.config/framey/messages.json, the last few messages of the
last two days. Nothing here waits for Steam or asks it by the clock.
"""

import asyncio
import functools
import json
import re
import secrets
import time

import fy_plugins
from fy_steam_page import Refused

FILE = "messages.json"
FILE_MAX = 128 * 1024
MOST, EACH = 12, 5
AGE = 48 * 3600  # So long Steam keeps one in its list after somebody has seen it.
# Where it is: in Steam's list, not there because Steam was away, or left for Framey's window because Steam takes none.
LISTED, WAITS, FOR_WINDOW = "listed", "waits", "window"
AGAIN = (
    0,
    3,
    10,
    30,
)  # Steam's bar is back before all of Steam is. After that it is left for the next time.
HEARD = (
    2  # Seconds for a page to say that it takes the press. It does so before it does anything else.
)
PAGE = re.compile(r"[A-Za-z0-9_.-]{1,40}\Z")
TOLD = re.compile(r"[A-Za-z0-9_-]{1,40}\Z")
ARG_MAX = 4096


def _press(host, press):
    """What a press on the message leads to, checked while its maker can still hear of a mistake."""
    if press is None or press is True:
        return None
    if press is False:
        return False
    named = press if isinstance(press, dict) else {}
    ways = [name for name in ("page", "place", "call") if name in named]
    if ways == ["page", "place"]:  # Some places have pages of their own.
        ways = ["place"]
    if len(ways) != 1:
        raise Refused("invalid_arguments", "press must be false, or name one page, place or call")
    way = press[ways[0]]
    if ways == ["place"]:
        places = host.use("fy_steam_places")
        if places is None:
            raise Refused("unavailable", "The part of Framey that opens places in Steam is missing")
        places.check(press)
        return {
            name: press[name] for name in ("place", "appId", "page", "id", "text") if name in press
        }
    if ways == ["page"]:
        if not isinstance(way, str) or not PAGE.match(way):
            raise Refused("invalid_arguments", "press.page must be the id of a page")
        return {"page": way}
    if not isinstance(way, str) or not 0 < len(way) <= 64:
        raise Refused("invalid_arguments", "press.call must be the name of a function in main.py")
    try:
        whole = len(json.dumps(press.get("arg"), allow_nan=False)) <= ARG_MAX
    except (TypeError, ValueError, RecursionError):
        whole = False
    if not whole:
        raise Refused("invalid_arguments", "press.arg must be plain data of at most 4 KB")
    return {"call": way, "arg": press.get("arg")}


def _is_kept(it):
    kinds = {"key": str, "pid": str, "number": int, "at": int, "words": dict, "state": str}
    return (
        isinstance(it, dict)
        and all(type(it.get(name)) is kind for name, kind in kinds.items())
        and all(isinstance(it["words"].get(name), str) for name in ("display_name", "body"))
    )


class Box:
    def __init__(self, host):
        self.host, self.timer, self.returning = host, None, None
        self.waiting = {}  # What a page calls one message -> (its plugin, the answer that is awaited)
        self.kept = self._read()

    def _read(self):
        try:
            kept = json.loads((self.host.CONF.parent / FILE).read_bytes()[:FILE_MAX])
            return [it for it in kept["messages"] if _is_kept(it)][-MOST:]
        except (OSError, ValueError, RecursionError, KeyError, TypeError):
            return []

    def save(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        try:
            store = self.host.use("fy_store")
            store.write_json_atomic(self.host.CONF.parent / FILE, {"messages": self.kept}, FILE_MAX)
        except Exception as problem:  # The messages of this Framey still lead somewhere.
            self.host.log(FILE, "could not be saved:", type(problem).__name__)

    def save_soon(self):
        """Whoever opens Steam's list sees several at once."""
        self.timer = self.timer or self.host.loop().call_later(1, self.save)

    def add(self, it):
        """Of the same words, one that has not arrived yet goes: its maker has tried again."""
        old = [
            one
            for one in self.kept
            if one["at"] > time.time() - AGE
            and not (
                one["pid"] == it["pid"] and one["words"] == it["words"] and one["state"] != LISTED
            )
        ]
        mine = [one["key"] for one in old if one["pid"] == it["pid"]]
        gone = mine[: max(0, len(mine) - EACH + 1)]
        self.kept = [*(one for one in old if one["key"] not in gone), it][-MOST:]
        self.save()

    def due(self):
        """What belongs into Steam's list, and may not be there: nobody has looked at it yet."""
        return [
            it
            for it in self.kept
            if it["state"] in (LISTED, WAITS) and not it.get("seen") and self._may_be_said(it)
        ]

    def _may_be_said(self, it):
        """Neither too old, nor of a plugin that the person has turned off, or whose messages."""
        messages = self.host.use("fy_steam_messages")
        return (
            it["at"] > time.time() - AGE
            and self.host.enabled(it["pid"])
            and bool(messages)
            and not messages.turned_off(self.host, it["pid"])
        )

    async def put_back(self):
        answered = False
        for wait in AGAIN:
            await asyncio.sleep(wait)
            due = self.due()
            if not due:
                return
            try:
                answered = True
                if await self.host.use("fy_steam_messages").again(self.host, due):
                    self._now(due, LISTED)
                    if not any(it["state"] == WAITS for it in self.due()):
                        return  # Otherwise one came in the meantime.
            except Refused:
                answered = False
        self.host.log("%d messages of plugins could not be put back into Steam's list" % len(due))
        if (
            answered
        ):  # This Steam has no such list. What nobody has seen at all is said in Framey's window.
            self._now([it for it in due if it["state"] == WAITS], FOR_WINDOW)

    def _now(self, those, state):
        for it in those:
            it["state"] = state
        self.save()

    async def tell(self):
        for it in [it for it in self.kept if it["state"] == FOR_WINDOW and self._may_be_said(it)]:
            words = {
                "title": it["words"]["display_name"],
                "body": it["words"]["body"],
                "duration": 0,
            }
            read = functools.partial(self.drop, it["key"])
            await self.host.say_note("message-%s|" % it["key"], words, read)

    def drop(self, key):
        self.kept = [it for it in self.kept if it["key"] != key]
        self.save()

    # A press

    async def follow(self, it):
        try:
            await self._lead(it)
        except Exception as error:  # Nobody waits for an answer, so it is only noted.
            self.host.log("plugin", it["pid"], "a press on its message led nowhere:", str(error))

    async def _lead(self, it):
        host, pid, press = self.host, it["pid"], it.get("press")
        places = host.use("fy_steam_places")
        if not host.enabled(pid):
            return await places.own_page(host, "#plugins")
        if it.get("told") and await self._takes(pid, it["told"]):
            return None
        if press is False:
            return None
        press = press or {}
        try:
            if "call" in press:
                return await host.backend(pid, press["call"], press.get("arg"))
            if "place" in press:
                answer = await places.open_place(host, {**press, "pid": pid})
                if "error" not in answer:
                    return None
                raise LookupError(answer["error"])
        except Exception as error:
            host.log("plugin", pid, "a press on its message opens its page instead:", str(error))
        if fy_plugins.guest(host, pid):  # Only being tried, so it is on the screen already.
            return None
        page = "" if "place" in press else press.get("page")
        return await places.own_page(host, pid + ":" + page if page else pid)

    async def _takes(self, pid, told):
        """Does a page of the plugin do something itself on this press? Only one that is still there can say so."""
        rooms, window = self.host.MODS.get("fy_rooms"), self.host.ui_sender()
        inside = bool(rooms) and pid in rooms.hearing(self.host)
        if not inside and not window:
            return False
        answer = asyncio.get_running_loop().create_future()
        self.waiting[told] = pid, answer
        try:
            if inside:
                rooms.tell(self.host, pid, "steam:press", told)
            if window:
                await self.host.notify_page("_core", "steam_press", {"plugin": pid, "told": told})
            await asyncio.wait_for(answer, HEARD)
            return True
        except TimeoutError:
            return False
        finally:
            del self.waiting[told]


def _of(host):
    if getattr(host, "message_box", None) is None:
        host.message_box = Box(host)
    return host.message_box


def new(host, pid, arg):
    """The beginning of what is kept about a message. Raises Refused when `press` cannot lead anywhere."""
    it = {"key": secrets.token_hex(16), "pid": pid, "press": _press(host, arg.get("press"))}
    told = arg.get("told")
    return {**it, "told": told} if isinstance(told, str) and TOLD.match(told) else it


async def keep(host, it, state):
    box = _of(host)
    box.add({**it, "state": state})
    if state == FOR_WINDOW and host.PANEL:
        await box.tell()
    elif state == WAITS:
        # Steam may only have been busy: then its bar stays, and nothing else would begin this.
        put_back(host)


def pressed(host, arg):
    """Steam's page tells of a press on a message, or that somebody has seen it in Steam's list. Only that page and this
    part know its key."""
    box, key = _of(host), arg.get("message")
    it = next((it for it in box.kept if it["key"] == key), None)
    if it is None:
        # Its plugin was removed, or newer messages took its place. A press still shows something.
        if isinstance(arg.get("plugin"), str) and arg.get("seen") is not True:
            host.spawn(box.follow({"pid": arg["plugin"]}))
        return
    if not it.get("seen"):
        it["seen"] = True
        box.save_soon()
    if arg.get("seen") is not True:
        host.spawn(box.follow(it))


def heard(host, pid, told):
    who, answer = _of(host).waiting.get(told if isinstance(told, str) else None, (None, None))
    if who is None or who != pid or answer.done():
        return False
    answer.set_result(True)
    return True


def put_back(host):
    """Steam's bar is there again. If Steam itself has restarted, its list is empty."""
    box = _of(host)
    if box.due() and (box.returning is None or box.returning.done()):
        box.returning = host.spawn(box.put_back())


async def tell(host):
    await _of(host).tell()


def has_any(host, pid):
    return any(it["pid"] == pid for it in _of(host).kept)


def forget(host, pid):
    box = _of(host)
    if has_any(host, pid):
        box.kept = [it for it in box.kept if it["pid"] != pid]
        box.save()
    messages = host.use("fy_steam_messages")
    if messages:  # Also when none is remembered: Steam keeps some for longer.
        host.spawn(messages.take_out(host, pid))
