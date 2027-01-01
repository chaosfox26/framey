"""Puts plugins into Steam's page and takes them out again. The front door of everything in this folder.

A room is never open without its watcher (health.py). Nothing here runs, and no line to Steam is open, while no
plugin wants a room. While `ready.READY` is False, no room opens for anybody.
"""

import asyncio
import contextlib
import dataclasses
import json
import os
import time
from pathlib import Path

import fy_cdp
import fy_platform

from . import health, page_code, whose, words
from . import ready as switch
from .answers import Answers
from .calls import Calls
from .home import PAGES
from .line import Closed, Line, named
from .window_scripts import WindowScripts

INSTALL = 20  # Seconds: an old host may need four to leave.
OPEN = 30
GOODBYE = 4  # A plugin has two of them.
STEP_BACK = 1
SHOW = 5
QUICKLY = {"halt": 0.5, "step": 0.4, "look": 1.2}  # When Framey ends, five seconds must do for all.
# What the page counts of a plugin's mistakes that can have to do with an error of Steam's. A button that fails has not.
MISTAKES = ("part", "call", "goodbye")
# Leaves Steam's page for one at which Steam draws nothing, and comes back, unless somebody else goes on meanwhile.
ANEW = """(async way => {
	if (!way) return false;
	const { pathname, search = "", state } = way.location, away = "/framey/again";
	way.replace(away);
	await new Promise(done => setTimeout(done, 200));
	if (way.location.pathname !== away) return false;
	way.replace(pathname + search, state);
	return true;
})(%s?.layout.now("main-window").value?.m_history)"""
BACK = (2, 4, 8, 16, 30)  # Seconds between looks while Steam's page is away.
FAILED = (Closed, OSError, ValueError, LookupError, asyncio.TimeoutError)


@dataclasses.dataclass(frozen=True)
class Plugin:
    id: str
    name: str
    uses: tuple  # In words, for example "Your games"
    helper: bool  # Has it a program of its own, which can open files?
    # An async function that gives what room-host.js needs to open it, at least the "url" of its file. None: its kind knows
    opening: object = None
    code: str = ""  # The mark of its code, which a yes belongs to: see shown.py
    kind: str = "decky"  # Or "framey": made for Framey itself. See fy_rooms.py


class Rooms:
    def __init__(
        self,
        host,
        path=None,
        *,
        kinds,
        news=lambda pid: None,
        ready=None,
        times=None,
        page=fy_platform.shared_page,
    ):
        self.host = host
        # kinds("decky") -> decky_plugins.py, or None while Decky support is off; kinds("framey") -> framey_plugins.py
        self._kinds, self._taught = kinds, {}
        self.answers = Answers(path or Path(host.CONF).parent / "decky-rooms.json", host.log)
        self.service, self.door = os.urandom(8).hex(), "frameyDoor" + os.urandom(8).hex()
        self.scripts = WindowScripts(
            self.answers, self._start_script, news, lambda: self._watcher and self._watcher.soon()
        )
        self.calls = Calls(host, self._say, self.scripts.ask)
        self.ready = switch.READY if ready is None else ready
        self.times, self._page = times or health.Times(), page
        self.steam = None  # A key of words.STEAM, when Steam itself needs something
        self._news = news  # Called when a plugin's panel can be shown now, or no longer
        self._wanted, self._stops, self._open, self._whys = {}, {}, set(), {}
        self._changes = {}  # plugin -> which of Steam's pages it changes, and which it did not find
        self._line = self._watcher = self._watching = self._returning = None
        self._again = set()  # Who was just coming when Steam froze, and had no part in it
        self._lock, self._closing, self._hurt = asyncio.Lock(), False, 0

    # ---------- for the rest of Framey ----------

    async def turn_on(self, plugin, person=True):
        """{"on": True}, or {"on": False} with "ask" (the question) or "why" (the reason, in words)."""
        refused = self._refused(plugin, person)
        if refused:
            self._whys[plugin.id] = refused.get("why", "")
            return refused
        self._whys.pop(plugin.id, None)
        if person:
            self.answers.turned_on(plugin.id)
        async with self._lock:
            if self._closing:
                return self._no("not ready")
            if self.host.safe():  # Perhaps since a moment ago: a third bad start turns plugins off.
                return self._no("without plugins")
            self._wanted[plugin.id] = plugin
            code = "" if self._line else await self._connect()
            if not code and self.steam == "restart":
                code = "restart"  # The page is still watched, but it cannot recover.
            said = self._no(code) if code else await self._enter(plugin)
            if plugin.id in self._again:
                self._again.discard(plugin.id)
                self._come_back()
            elif not said["on"]:
                self._whys[plugin.id] = said["why"]
                self._wanted.pop(plugin.id, None)
                await self._leave_if_empty()
            self._news(plugin.id)
            return said

    def agree(self, plugin):
        """The person said yes to the question about this plugin."""
        self.answers.agree(plugin)

    def ask(self, plugin, answer=None):
        """The question a person has to answer before this plugin may be on, or None. `answer` is their yes to it."""
        if self.answers.agreed(plugin):
            return None
        question = words.question(plugin)
        if answer != question["answer"]:
            # If there was a yes, it was for less than this. So it waits again.
            self.answers.forget(plugin.id)
            return question
        self.agree(plugin)
        return None

    def tell_window(self, pid):
        """It is decided where this plugin runs. Its page in Framey's window asks again."""
        self._news(pid)

    def on(self, kind=None):
        return [pid for pid, it in self._wanted.items() if kind in (None, it.kind)]

    def hearing(self):
        """Whose room is open. While one opens, its plugin has not said yet what it listens for."""
        return [pid for pid in self._wanted if pid in self._open and pid not in self._stops]

    async def show(self, pid, place):
        """Draw its panel into the element of Framey's window that has this mark. "" for none: take it away. Returns ""
        or why nothing is seen, in words."""
        said = "" if self._wanted.get(pid) else "off"
        if self._line and pid in self._open:
            code = "%s?.place(%s, %s)" % (health.HOST, json.dumps(pid), json.dumps(place))
            with contextlib.suppress(*FAILED):
                said = await self._line.run(code, SHOW)
        if said != "off" and said in words.PANEL:
            return words.PANEL[said]
        return (
            self._whys.get(pid)
            or self.why_off(Plugin(pid, "This plugin", (), False))
            or words.PANEL["off"]
        )

    async def turn_off(self, pid):
        self._wanted.pop(pid, None)
        if pid in self._stops:
            self._stops[pid].set()
        async with self._lock:
            if pid in self._open and self._line and pid not in self._wanted:
                await self._shut(pid)
            await self._leave_if_empty()

    def allow_again(self):
        self.answers.allow_again()

    def state(self):
        """What the cards show. Asks nobody."""
        return {
            "open": sorted(self._open),
            "waiting": sorted(set(self._wanted) - self._open),
            "steam": words.STEAM.get(
                self.steam or ("changes off" if self.answers.changes_off else ""), ""
            ),
        }

    def changes(self, pid):
        """{"changes", "lacks", "goes_on"}, as words.changes() says it, or None if there is nothing to say."""
        return self._changes.get(pid) if pid in self._open else None

    async def signs(self):
        """For an error that Steam shows: who may be its cause, {plugin: {"here", "failed", "touches"}}. Here: it changes the
        page that Steam shows, or that page is its own. Failed: the page has counted mistakes of its code inside Steam since
        its room was opened. Touches: it keeps something of Steam's changed on every page. Whoever has none of the three is
        left out. When the page does not answer, all that is known is who changes some page."""
        if not self._line or not self._open:
            return {}
        try:
            rooms = (await self._line.run(health.HOST + ".state()", SHOW))["rooms"]
        except FAILED:
            changing = sorted(pid for pid in self._open if self._changes.get(pid))
            return {pid: {"here": False, "failed": False, "touches": True} for pid in changing}
        signs = {
            room["id"]: {
                "here": room["here"],
                "failed": any(room["failures"].get(kind) for kind in MISTAKES),
                "touches": room["touches"],
            }
            for room in rooms
            if room["id"] in self._open
        }
        return {pid: them for pid, them in signs.items() if any(them.values())}

    async def draw_anew(self):
        """Has Steam drawn the page that it shows anew, with all plugins that are on?"""
        with contextlib.suppress(*FAILED):
            return bool(self._line) and await self._line.run(ANEW % health.HOST, SHOW)
        return False

    def why_off(self, plugin):
        code = self.answers.why_off(plugin.id)
        return words.why(code, plugin.name) if code else ""

    def may_have_left(self, pid):
        """What clears Steam of a plugin that is off, or "" if there is nothing to say."""
        return "" if pid in self._open or not self.answers.may_have_left(pid) else words.LEFT

    async def clear_left(self):
        """After a crash of Framey: take out what it left in Steam's page."""
        async with self._lock:
            if self.answers.in_page is None or self._line:
                return
            with contextlib.suppress(*FAILED):
                self._line = await self._dial(sees=False)
                await self._line.run(health.HOST + "?.close()", INSTALL)
                self.answers.set_in_page(None)
            await self._hang_up()

    async def close(self):
        """Take everything out, also when Steam's page is stuck. For "Start without plugins" and for every end of
        Framey; at most about five seconds."""
        self._closing = True
        for stop in self._stops.values():
            stop.set()
        # Whoever is opening a line or a room right now sees that and takes it back.
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._lock.acquire(), STEP_BACK)
            self._lock.release()
        for task in (self._watching, self._returning):
            if task and task is not asyncio.current_task():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        if self._line:
            await self._empty_page()
        await self._hang_up()
        self._wanted.clear()

    # ---------- refusing ----------

    @staticmethod
    def _no(code, plugin=None, part=""):
        return {
            "on": False,
            "code": code,
            "why": words.why(code, plugin.name if plugin else "This plugin", part),
        }

    def _refused(self, plugin, person):
        if not self.ready or self._closing:
            return self._no("not ready")
        if self.host.safe():
            return self._no("without plugins")
        if not self.answers.agreed(plugin):
            return {"on": False, "ask": words.question(plugin)}
        if self.answers.rooms_off:
            return self._no("rooms off")
        off = self.answers.why_off(plugin.id)
        return self._no(off, plugin) if off and not person else None

    # ---------- the line and the host ----------

    async def _dial(self, sees=True):
        page = self._page(await self.host.tabs())
        if page is None:
            raise LookupError("no page")
        return await Line.open(self.host, page, fy_cdp.close_writer, sees)

    async def _connect(self):
        """Open the line and put the host in. Returns "" or the reason why not."""
        try:
            self._line = line = await self._dial()
            if self._closing or not line.sees:
                # Who cannot see whose code is stuck cannot end it either, and no room opens without a watcher.
                await self._hang_up()
                return "not ready" if self._closing else "unwatched"
            age, there = await line.run("[performance.now() / 1000, !!%s]" % health.HOST)
            if self.steam == "restart" and age > time.monotonic() - self._hurt:
                await self._hang_up()
                return "restart"  # Still the page that cannot recover.
            if self.answers.in_page is not None and not there:
                self.answers.lost_page(self._breaks, time.time())
                self.scripts.page_lost(self._breaks)
                if self.answers.rooms_off:
                    self.answers.set_in_page(None)
                    await self._hang_up()
                    return "rooms off"
            if self.answers.in_page is None:
                # Before it is true, so that a crash in between is not missed.
                self.answers.set_in_page(time.time())
            line.told = self.calls.hear
            await line.ask("Runtime.addBinding", {"name": self.door})
            try:
                script = await asyncio.to_thread(page_code.install, self.service, self.door)
                said = await line.run(named(script, "host"), INSTALL)
            except (OSError, ValueError):  # The page answers, but one file of Framey's stops all.
                if not await self._damaged(line):
                    raise
                said = {"answer": "damaged"}
            self._taught = {}  # This page has learned nothing yet.
        except LookupError:
            return "no page"
        except FAILED:
            await self._hang_up()
            return "no answer"
        if said["answer"] != "found":
            self.answers.set_in_page(None)
            await self._hang_up()
            if said["answer"] == "damaged":
                return "damaged"
            return "steam changed" if said["answer"] in ("not found", "not sure") else "no page"
        if self._closing:
            with contextlib.suppress(*FAILED):
                await line.run(health.HOST + "?.close()", GOODBYE)
                self.answers.set_in_page(None)
            await self._hang_up()
            return "not ready"
        self.steam = None
        self._watcher = health.Watcher(
            line,
            json.dumps(self.service),
            self._told,
            empty=lambda: not self._wanted,
            suspect=self.scripts.suspect,
            times=self.times,
            page_age=age,
        )
        self._watching = asyncio.ensure_future(self._watch(self._watcher))
        return ""

    async def _damaged(self, line):
        """Is one of Framey's own files for this page missing, or no script? They are named on the card for repairs."""
        bad = [page_code.named(it) for it in page_code.files() if not it.is_file()]
        for name, check in [] if bad else await asyncio.to_thread(lambda: [*page_code.checks()]):
            try:
                await line.run(check, SHOW)
            except ValueError:
                # A page that is just loading again refuses everything, so it raises here.
                await line.run("0", SHOW)
                bad.append(name)
        startup = self.host.use("fy_startup") if bad else None
        if startup:
            await startup.name_damaged(self.host, bad)
        return bool(bad)

    def _breaks(self, since):
        """How often Steam's page broke since then. fy_way_out counts; nobody else keeps a second count. None when
        it cannot be asked."""
        count = self._way_out("breaks", since)
        return count if type(count) is int else None

    def _way_out(self, call, *about):
        try:
            return getattr(self.host.MODS["fy_way_out"], call)(self.host, *about)
        except Exception:
            return None

    async def _start_script(self, call):
        return await self._line.start("%s.%s" % (health.HOST, call))

    def _say(self, pid, text):
        """Put a message for one room on the line, without waiting for a page that may be busy or halted."""

        async def send(line):
            with contextlib.suppress(*FAILED):
                await line.start(
                    "%s?.hear(%s, %s)" % (health.HOST, json.dumps(pid), json.dumps(text))
                )

        if self._line and pid in self._open:
            asyncio.ensure_future(send(self._line))

    def tell(self, pid, name, payload):
        """An event of a plugin's helper. False: it has no room."""
        self.calls.tell(pid, name, payload)
        return pid in self._open

    async def _hang_up(self):
        line, self._line, self._watcher = self._line, None, None
        for pid in list(self._open):
            self._closed(pid)
        if line:
            await line.close()

    async def _leave_if_empty(self):
        """The last plugin is gone, and so is the time to watch what it may have left: no host, no line, no timer."""
        if self._wanted or not self._line or self._closing:
            return
        if self._watcher.busy or self._watcher.staying():
            return
        try:
            await self._line.run(health.HOST + "?.close()", GOODBYE)
        except FAILED:
            return self._watcher and self._watcher.soon()
        self.answers.set_in_page(None)
        if self._watching and self._watching is not asyncio.current_task():
            self._watching.cancel()
        await self._hang_up()

    async def _empty_page(self):
        """Everything out, at most in about four seconds. A plugin's code that is stuck is ended. Steam's own work
        is not: then the rooms go at once, and the host by itself when Steam has finished."""
        line, quick = self._line, dataclasses.replace(self.times, **QUICKLY)
        try:
            leaving = await line.start(health.HOST + "?.close()")
            if line.halted:
                await line.go_on()
            if not await health.answered(leaving, 2.5):
                found = await whose.look(line, leaving, quick)
                if found.what != "answers":
                    await health.take_out(line, quick, cut=found.what == "plugin", leave=True)
            gone = await line.start("!" + health.HOST)
            if await health.answered(gone, 0.5) and not gone.exception() and gone.result():
                self.answers.set_in_page(None)
        except FAILED:
            pass  # The mark on disk stays, and the next start clears up.

    # ---------- one plugin ----------

    async def _teach(self, name):
        """The part of Framey for this kind of plugin, with its script in the page. Raises LookupError without one."""
        kind = self._kinds(name)
        if kind is None:
            raise LookupError("no part for this kind of plugin")
        if self._taught.get(name) is not kind:
            script = await asyncio.to_thread(kind.script)
            if script:
                await self._line.run(named("%s.learn(%s)" % (health.HOST, script), name), INSTALL)
            self._taught[name] = kind
        return kind

    async def _enter(self, plugin):
        """Open its room. The watcher asks at once, so a plugin that freezes as it starts is found too."""
        stop = self._stops[plugin.id] = asyncio.Event()
        stopped = asyncio.ensure_future(stop.wait())
        self._open.add(plugin.id)
        said = None
        self._way_out(
            "starting", [plugin.id]
        )  # Or it would not count a break with only rooms open.
        try:
            kind = await self._teach(plugin.kind)
            more = {
                "kind": plugin.kind,
                **await (
                    plugin.opening() if plugin.opening else kind.opening(self.host, plugin.id)
                ),
                "id": plugin.id,
                "key": self.calls.open(plugin.id),
                "changes": self.answers.may_change_pages(plugin.id),
            }
            if more["changes"] and PAGES in plugin.uses:
                self.answers.may_leave(plugin.id)
            opening = await self._line.start("%s.open(%s)" % (health.HOST, json.dumps(more)))
            self._watcher.soon()
            await asyncio.wait(
                [opening, stopped], timeout=OPEN, return_when=asyncio.FIRST_COMPLETED
            )
            if opening.done():
                said = opening.result()
        except FAILED:
            pass
        finally:
            stopped.cancel()
            del self._stops[plugin.id]
        if said and said["ok"] and plugin.id in self._wanted and not self._closing:
            kind.end(self.host, plugin.id, all_read=True)
            return {"on": True}
        # Turned off meanwhile, or it waits for something that never comes. Not when Framey ends or the watcher took it
        # out: then all of it is gone already, or goes now.
        if plugin.id in self._open and self._line and not self._closing:
            await self._shut(plugin.id)
        self._closed(plugin.id)
        off = self.answers.why_off(plugin.id)
        if off:
            return self._no(off, plugin)
        absent = (said or {}).get("absent")
        return self._no("lacks", plugin, absent[0]) if absent else self._no("did not start", plugin)

    async def _shut(self, pid):
        """Close one room in the page, politely."""
        self._watcher.keep_watch()
        try:
            await self._line.run("%s.close(%s)" % (health.HOST, json.dumps(pid)), GOODBYE)
        except FAILED:
            if self._watcher:  # It finds out whose code is stuck, and ends it.
                self._watcher.soon()
        self._closed(pid)

    def _closed(self, pid):
        if pid in self._open:
            self._news(pid)
        self._open.discard(pid)
        self._changes.pop(pid, None)  # A room that opens anew has done nothing yet.
        self.calls.close(pid)
        plugin = self._wanted.get(pid)
        for kind in [plugin.kind] if plugin else self._taught:
            if part := self._kinds(kind):
                part.end(self.host, pid)

    # ---------- what the watcher says ----------

    def _note_freeze(self, pid):
        """For the plugin's maker, and for us: which of its functions ran. Names and places, never what they hold."""
        where = self._line.where() if self._line else []
        self.host.log(
            "plugins inside Steam:",
            pid or "nobody can say which one",
            "froze Steam and was ended in",
            " < ".join(where) or "no function of a plugin",
        )

    async def _told(self, what, pid):
        if what == "stopped" or what == "all":
            if self.steam == "silent":
                self.steam = None  # Something was stopped after all. How Steam is now, the watcher says next.
            self._note_freeze(pid)
            gone = [pid] if what == "stopped" else list(self._wanted)
            # A freeze that was ended is a break of the page too. A plugin with a name is turned off there by the ordinary
            # switch, and so is one that is new when nobody has a name. Then the others did nothing, and come back.
            self._way_out("ended", "frozen", *([pid] if what == "stopped" else [None, gone]))
            new = [it for it in gone if self._way_out("why_off", it)] if what == "all" else []
            if not new:
                self.answers.turned_off(gone, "froze" if what == "stopped" else "stuck")
            for it in gone:
                if not new or it in new:
                    self._wanted.pop(it, None)
                self._closed(it)
                if it in self._stops:
                    self._stops[it].set()
                    if new and it not in new:
                        self._again.add(it)
            # It also ended the count's watch over this page, so the rooms that stay are announced again.
            if self._open:
                self._way_out("starting", sorted(self._open))
            if new:
                self._come_back()
        elif what in ("no drawing", "stuck"):
            self.steam, self._hurt = "restart", time.monotonic()
        elif what in ("silent", "answers"):
            self.steam = "silent" if what == "silent" else None
        elif what == "news":
            with contextlib.suppress(ValueError, asyncio.TimeoutError):
                for room in (await self._line.run(health.HOST + ".state()"))["rooms"]:
                    self._changes[room["id"]] = words.changes(room)
                    if room["why"] == "kept failing":
                        self.answers.no_changes(room["id"])
                    if room["id"] not in self._open:  # Steam was too busy when it was to go.
                        await self._line.start(
                            "%s.close(%s)" % (health.HOST, json.dumps(room["id"]))
                        )

    async def _watch(self, watcher):
        try:
            ended = await watcher.watch()
        except Exception as problem:  # Then nobody watches, so no room may stay.
            self.host.log("Decky rooms: the watcher failed:", type(problem).__name__)
            self.answers.turned_off(list(self._wanted), "unwatched")
            self._wanted.clear()
            ended = "failed"
        async with self._lock:
            if watcher is not self._watcher or self._closing:
                return
            if ended != "gone":
                await self._empty_page()
            else:
                self.scripts.lost = time.time()
            await self._hang_up()
        self._come_back()

    def _come_back(self):
        if self._wanted and not self._returning:
            self._returning = asyncio.ensure_future(self._return())

    async def _return(self):
        """Steam's page went away. Wait until it is back and has been quiet, then open the rooms one after another."""
        try:
            looks = 0
            while self._wanted and not self._closing:
                await asyncio.sleep(BACK[min(looks, len(BACK) - 1)])
                looks += 1
                if await self._quiet() and await self._reopen():
                    return
        finally:
            self._returning = None

    async def _quiet(self):
        with contextlib.suppress(*FAILED):
            line = await self._dial(sees=False)
            try:
                age, there = await line.run("[performance.now() / 1000, !!%s]" % health.HOST)
            finally:
                await line.close()
            if there:
                return True  # Only the line had broken; the rooms are still open.
            await asyncio.sleep(max(0, self.times.quiet - age))
            return True
        return False

    async def _reopen(self):
        """True when there is nothing more to wait for."""
        for plugin in list(self._wanted.values()):
            async with self._lock:
                if self._closing or self.host.safe():
                    self._wanted.clear()
                    break
                if self._watcher and (self._watcher.busy or self.steam == "restart"):
                    return False  # After a freeze: the page has to answer first.
                code = "" if self._line else await self._connect()
                if code in ("no page", "no answer"):
                    return False
                if code:
                    # A damaged file is Framey's own fault, and over with the next start of a whole one.
                    if code != "damaged":
                        self.answers.turned_off(list(self._wanted), code)
                    self._wanted.clear()
                    return True
                if plugin.id not in self._wanted:
                    continue
                said = await self._enter(plugin)
                if plugin.id in self._again:
                    self._again.discard(plugin.id)
                    return False
                if not said["on"] and self._line:
                    self._wanted.pop(plugin.id, None)
                self._news(plugin.id)
        async with self._lock:
            await self._leave_if_empty()
        return True
