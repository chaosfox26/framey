"""Notices that Steam's page breaks once plugins run, and turns off the one that is new, or in the end all of them.

It watches from outside: fy_session tells it what happens to Steam's main page, over the connection
that is there anyway. A start with plugins is bad if that page breaks within two minutes of it.
Whoever started in it and is new since the last good start is held back at once, by the ordinary switch: turned on,
installed or updated since. It is new until it has run for two minutes itself. The others go on. Turned on again by
the person it has one new chance.
Three bad starts in a row that nobody is held for turn all plugins off, by the switch a person has in Settings.
why_off has the words for the card of one that is held.

A page that went silent, or whose connection closed, is in doubt: it may only be slow. It broke if
another page takes its place, or if what Framey had put into it is gone once it answers again.

Front door: opened, same, answered and ended for the page, starting and forget for the plugins, breaks and calm
for the count, whom for the plugin to name, tell and on_icon for the words. All but
breaks and whom keep their own errors to themselves.
"""

import asyncio
import dataclasses
import functools
import hashlib
import json
import time
import typing

import fy_plugins

# False: only count, and log what would have been done. Plugins stay on. True since a restart of a real
# headset on 30 December 2026 counted nothing.
ACTS = True
TRIES = 3
GOOD_AFTER = (
    120  # Seconds. SteamOS counts Steam ending within this time too, and resets it after five.
)
KEEP = 600  # Seconds that a break is remembered for `breaks`, also after a good start.
PATIENCE = 90  # Seconds to wait for an install or update before Framey restarts.
FILE = "steam-page.json"
TITLE = "Your plugins are off"
BROKE = (
    "Steam's page broke three times soon after your plugins started, so Framey turned them all off. "
    "Nothing was deleted."
)
LAST = " The last one you changed is %s. That does not prove it is the cause."
ONLY = " Only %s was on."
UNSURE = " Framey cannot tell which plugin was the cause."
BACK = " To turn them on again, press Start plugins on the Plugins page."
# Asked before Framey clears a page: is it still the one that Framey had put something in?
SAME = '!!(window.__framey_targets||window.Framey||document.querySelector("[data-fy]"))'
ON_ICON = "Your plugins are off. Press to see why."
HELD = "%s was turned off"
HELD_MANY = "Some plugins were turned off"
WHY = ". Press to see why."
# Why it is held back. The first when only one can have done it, the last when the watcher in inside_steam saw it.
SOON = "Steam's page broke soon after it started. That does not prove it was the cause."
FORCED = "The headset was switched off soon after it started. That does not prove it was the cause."
AMONG = (
    "Steam's page broke soon after these started: %s. Framey cannot tell which one was the cause."
)
AMONG_FORCED = "The headset was switched off soon after these started: %s. Framey cannot tell which one was the cause."
FROZE = "It froze Steam, so Framey stopped it."
HOW = {
    "soon": "it broke soon after they started",
    "forced": "the headset was switched off soon after they started",
    "froze": "a plugin froze it",
}
OTHERS = " All other plugins go on. To try again, turn it on on the Plugins page."
OTHERS_MANY = (
    " All other plugins go on. To try again, turn them on one at a time on the Plugins page."
)
OPEN = {"id": "open:modules", "label": "Open Plugins"}
AFTERMATH = 60  # Seconds. A page in which a freeze was ended may still go away then: that is the same break.
LISTED = 3  # Names in one sentence. The rest is counted.
MOST_HELD = 200  # Of these notes on disk
FILE_MAX = 4 << 20  # Bytes. Each note names all that were held with it.


@dataclasses.dataclass
class Life:
    """Steam's page since the plugins last started in it."""

    since: float
    world: typing.Any
    steam: typing.Any  # The mark of Steam's program. It goes on when only its page breaks.
    slept: float  # Seconds that the headset has slept until then
    pids: dict = dataclasses.field(default_factory=dict)  # Who started in it: {plugin: when}
    trying: bool = True  # Until it has lived long enough to be a good start.


class State:
    """What is on disk, and the page of this moment."""

    def __init__(self, saved, boot):
        def get(name, kind, default):
            return saved[name] if type(saved.get(name)) is kind else default

        self.boot = boot
        self.bad = max(0, min(TRIES, get("bad", int, 0)))
        # What ran in the last good start. None: there was none yet.
        self.good = get("good", dict, None)
        self.changed = [x for x in get("changed", list, []) if isinstance(x, str)]
        self.broken = [x for x in get("broken", list, []) if type(x) in (int, float)]
        self.off = get("off", dict, None)  # Why plugins are off, if it was decided here.
        # Who is held back: {plugin: {"why": one of HOW, "with": all that were held with it, "told": True}}. It
        # stays until that plugin has had a good start.
        self.held = {pid: it for pid, it in get("held", dict, {}).items() if whole(pid, it)}
        before = get("trying", str, None)
        # The headset was switched off by force, too soon or while frozen. decide() says what follows.
        self.forced = bool(before and before != boot)
        self.began = [x for x in get("began", list, []) if isinstance(x, str)]
        self.running, self.seen = {}, {}
        self.page = self.life = self.doubt = None
        self.froze = None  # When a freeze in it was ended
        self.since = None  # When this page came, for a start without any plugin
        self.look = self.written = None  # The last look at the world, and what the file holds.

    def saved(self):
        trying = [x for x in (self.life, self.doubt) if x and x.trying]
        return {
            "bad": self.bad,
            "good": self.good,
            "changed": self.changed,
            "broken": self.broken,
            "off": self.off,
            "held": self.held,
            "trying": self.boot if trying else None,
            "began": sorted(set().union(*(x.pids for x in trying))),
        }


def whole(pid, it):
    """Is this note about a held plugin one that Framey wrote?"""
    return (
        isinstance(it, dict)
        and fy_plugins.ok_id(pid)
        and it.get("why") in HOW
        and isinstance(it.get("with"), list)
        and all(map(fy_plugins.ok_id, it["with"]))
    )


def quietly(function):
    @functools.wraps(function)
    def run(host, *args, **kw):
        try:
            return function(host, *args, **kw)
        except Exception as e:
            host.log("way out:", function.__name__, "failed:", str(e) or type(e).__name__)

    return run


def boot_id(path="/proc/sys/kernel/random/boot_id"):
    """New each time the headset starts."""
    try:
        with open(path) as f:
            return f.read(64).strip()
    except OSError:
        return "unknown"


def state(host):
    if getattr(host, "WAY_OUT", None) is None:
        try:
            saved = json.loads(host.read(host.CONF.parent / FILE, FILE_MAX))
        except (OSError, ValueError, RecursionError):
            saved = None
        host.WAY_OUT = State(saved if isinstance(saved, dict) else {}, boot_id())
    return host.WAY_OUT


def save(host, s):
    new = s.saved()
    if json.dumps(new) == s.written:
        return
    try:
        host.use("fy_store").write_json_atomic(host.CONF.parent / FILE, new)
        s.written = json.dumps(new)
        host.NOTED.discard(FILE)
    except Exception as e:  # It still counts in memory.
        if FILE not in host.NOTED:
            host.NOTED.add(FILE)
            host.log(FILE, "could not be saved:", str(e) or type(e).__name__)


def begin(host, s, pids):
    """A life of Steam's page with these plugins in it: {plugin: when it came}."""
    here = world(host, s)
    return Life(host.mono(), here, s.look[2], slept(), pids)


def slept():
    """Seconds since the headset was switched on in which it slept."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()


def world(host, s, fresh=False):
    """What breaks Steam's page without any plugin when it changes: SteamVR starting, an update.
    A look goes through all programs, so plugins that start one by one share one. A break never does."""
    if fresh or not s.look or not 0 <= host.mono() - s.look[0] < 2:
        steam = host.use("fy_platform")
        s.look = (
            host.mono(),
            (steam.steamvr_started(), steam.versions()) if steam else None,
            steam.steam_started() if steam else None,
        )
    return s.look[1]


def fingerprint(host, s, pid):
    """The same for the same code, whatever a Framey update does to dates and folders.
    A file is read again only when its size or date is another one."""
    files = [host.PLUGINS / pid / name for name in ("plugin.json", *code_files(host, pid))]
    look = [(f.stat().st_size, f.stat().st_mtime_ns) if f.is_file() else None for f in files]
    if s.seen.get(pid, (None,))[0] != look:
        s.seen[pid] = look, code_mark(host, pid)
    return s.seen[pid][1]


def code_files(host, pid):
    """With the file that works inside Steam, if it has one: that is the one that can break Steam's page."""
    rooms, meta = host.use("fy_rooms"), host.manifest(host.PLUGINS / pid)
    inside = rooms.part(host, meta) if rooms and meta else ""
    return ["main.js", "backend.py", *([inside] if inside else [])]


def code_mark(host, pid):
    mark = hashlib.sha256(str((host.manifest(host.PLUGINS / pid) or {}).get("version")).encode())
    for name in code_files(host, pid):
        try:
            mark.update(b"\0" + (host.PLUGINS / pid / name).read_bytes())
        except OSError:
            mark.update(b"\1")
    return mark.hexdigest()[:16]


@quietly
def opened(host, page):
    """There is a connection to this page. True: ask it SAME first, and give the answer to `same`."""
    s = state(host)
    before, s.page = s.page, page
    if before != page:
        s.since = host.mono()
    if before and page and before != page:
        # Also when nobody said that it ended: Framey may just have been renewing its connection.
        s.life, s.doubt = None, s.life or s.doubt
        if s.doubt:
            broke(host, s)
    decide(host, s)
    return bool(s.doubt)


@quietly
def same(host, yes):
    """The page in doubt answers again: is it the one from before, or has it loaded again?"""
    s = state(host)
    if s.doubt and yes:
        host.log("Steam's page answers again; it was only slow or the connection was lost")
        s.life, s.doubt = s.life or s.doubt, None
        save(host, s)
    elif s.doubt:
        broke(host, s)
        decide(host, s)


@quietly
def answered(host):
    """The page answered, as it does every five seconds."""
    s = state(host)
    if s.life and not s.life.trying:
        s.life.slept = slept()  # A sleep that it came through excuses no later break.
    if s.life and s.life.trying:
        well = [pid for pid, at in s.life.pids.items() if host.mono() - at >= GOOD_AFTER]
        if host.mono() - s.life.since >= GOOD_AFTER:
            s.life.trying, s.bad = False, 0
            # Whoever is on, but has not come into this page yet, is no newer for that.
            s.good = (
                dict(s.running)
                if s.good is None
                else {
                    pid: mark
                    for pid, mark in s.good.items()
                    if pid in s.running or host.enabled(pid)
                }
            )
        if s.good is not None:
            ran_well(s, well)
        save(host, s)
    elif s.good is None and not s.life and s.since is not None and not host.safe():
        if host.mono() - s.since >= GOOD_AFTER:  # Without plugins. So whoever comes now is new.
            s.good = {}
            save(host, s)


def ran_well(s, pids):
    """These lived two minutes with the code they have, also when others came after them. They are not new any more."""
    s.good.update({pid: s.running[pid] for pid in pids if pid in s.running})
    s.changed = [pid for pid in s.changed if pid in s.running and pid not in pids]
    s.held = {pid: it for pid, it in s.held.items() if pid not in pids}


@quietly
def ended(host, why, pid=None, among=None):
    """silent or closed: in doubt. reloaded, or frozen when another part had to end a freeze: it
    broke. `pid`: that part saw which plugin froze it. `among`: it saw only that it was one of these. stopped: Framey
    itself was asked to stop, so nothing is held against anybody."""
    s = state(host)
    s.life, s.doubt = None, s.life or s.doubt
    if why == "frozen":
        s.froze = None  # Another freeze is another break.
    if why == "silent" and s.doubt:
        host.log("Steam's page stopped answering")
    if why == "stopped":
        s.doubt = None
        save(host, s)
    elif why == "frozen" and pid and hold(host, s, [pid], "froze"):
        s.life, s.doubt = s.doubt, None  # The page lives on, with the other plugins in it.
        if s.life:
            s.life.pids.pop(pid, None)
        save(host, s)
    elif s.doubt and why in ("reloaded", "frozen"):
        there = s.doubt.pids
        broke(host, s, among)
        decide(host, s)
        if why == "frozen" and not host.safe():  # The page lives on, with the other plugins in it.
            stay = {it: at for it, at in there.items() if among is not None and it not in among}
            s.life = begin(host, s, stay)
            save(host, s)
    if why == "frozen":
        s.froze = host.mono()


def broke(host, s, among=None):
    life, s.doubt = s.doubt, None
    froze, s.froze = s.froze, None
    if froze is not None and host.mono() - froze < AFTERMATH:
        host.log("Steam's page ended after the freeze in it. That counts as one break")
    elif life.world != world(host, s, fresh=True) or slept() - life.slept > 1:
        host.log(
            "Steam's page ended because SteamVR started again, something was updated or the headset slept"
        )
    # Steam itself started again: most likely somebody asked for it. That counts, but nobody is held back for it.
    elif not (
        life.trying
        and life.steam == s.look[2]
        and hold(host, s, suspects(host, s, life, among), "soon")
    ):
        s.broken = [t for t in s.broken if t > time.time() - KEEP] + [time.time()]
        if life.trying:
            s.bad += 1
            host.log("Steam's page broke soon after the plugins started: %d" % s.bad)
    save(host, s)


def suspects(host, s, life, among):
    """Who is new there, and still on: one that the person has turned off meanwhile needs nobody to do it."""
    off = host.settings()["disabled"]
    return [
        pid for pid in new_in(s, life.pids) if pid not in off and (among is None or pid in among)
    ]


def new_in(s, pids):
    """Who of these is new since the last good start, or was held back before. Nobody, while no good start is known."""
    return sorted(pid for pid in pids if pid in s.held or s.good is not None and pid in s.changed)


def hold(host, s, pids, why):
    """Turn these off, by the ordinary switch. False when nobody is to be held, or when it cannot be kept: then the
    count to three goes on."""
    if not pids or not ACTS or host.safe() or host.unreadable():
        return False
    settings = host.settings()
    try:
        host.save({**settings, "disabled": sorted({*settings["disabled"], *pids})})
    except (OSError, RuntimeError, ValueError) as e:
        host.log("a plugin could not be held back:", type(e).__name__)
        return False
    for pid in pids:
        s.held.pop(pid, None)
        s.running.pop(pid, None)
        s.held[pid] = {"why": why, "with": pids}
    s.held = dict([*s.held.items()][-MOST_HELD:])
    save(host, s)
    host.log("Steam's page:", HOW[why] + ", so these are off now:", ", ".join(pids))
    host.spawn(leave(host, pids))
    return True


async def leave(host, pids):
    """They are kept out of Steam's next page already. This also ends their programs and tells an open window."""
    for pid in pids:
        try:
            await host.core("disable", pid)
        except Exception as e:
            host.log("a plugin that is held back did not end:", type(e).__name__)
    if getattr(host, "PANEL", False):
        tell(host)


def held_now(host, s):
    """Those that are still off, and still there. On again, a plugin has its chance and nothing is said about it."""
    off = host.settings()["disabled"]
    return [pid for pid in s.held if pid in off and host.manifest(host.PLUGINS / pid)]


@quietly
def _why_off(host, pid):
    s = state(host)
    if pid not in s.held or pid not in held_now(host, s):
        return ""
    note = s.held[pid]
    if note["why"] == "froze":
        return FROZE
    one, more = (FORCED, AMONG_FORCED) if note["why"] == "forced" else (SOON, AMONG)
    return more % listed(host, note["with"]) if len(note["with"]) > 1 else one


def why_off(host, pid):
    """For the card of a plugin that Framey holds back: why, or "" for any other."""
    return _why_off(host, pid) or ""


def listed(host, pids):
    more = len(pids) - LISTED
    return ", ".join(name(host, it) for it in pids[:LISTED]) + (
        " and %d more" % more if more > 0 else ""
    )


def decide(host, s):
    if s.forced:
        s.forced, began = False, new_in(s, s.began)
        if not hold(host, s, began, "forced"):
            s.bad += 1
        save(host, s)
    if s.bad < TRIES or host.safe():
        return
    if not ACTS:
        pid = whom(host, list(s.running))[1]
        who = pid and fy_plugins.maker_name(host.manifest(host.PLUGINS / pid) or {"id": pid})
        s.bad = 0  # As if it had acted, so the log says it once for each time.
        save(host, s)
        host.log(
            "Steam's page broke %d times in a row. Framey would start without plugins now and name"
            " %s. It only counts for now, so plugins stay on" % (TRIES, who or "nobody")
        )
        return
    switches = host.use("fy_switches")
    if not switches:
        host.log("plugins stay on, because fy_switches is missing or damaged")
        return
    _, reply = switches.switch(host, "safe", True)
    if not reply.get("ok"):
        host.log("plugins could not be turned off:", reply.get("error"))
        return
    s.bad, s.off = 0, suspect(host, s)
    save(host, s)
    host.log("Steam's page broke %d times in a row, so Framey starts without plugins" % TRIES)
    host.spawn(restart(host))


def whom(host, among):
    """Which of these plugins may be named as the likely cause: the only one there is, or the only one of them that
    changed since the last good start. Of two that changed, their order says nothing: after a restart it is the order
    in which they started. Returns why, "only" or "changed", and the plugin; or two empty texts."""
    if len(among) == 1:
        return "only", among[0]
    changed = [pid for pid in state(host).changed if pid in among]
    return ("changed", changed[0]) if len(changed) == 1 else ("", "")


def suspect(host, s):
    why, pid = whom(host, list(s.running))
    return {why: name(host, pid)} if pid else {}


def name(host, pid):
    meta = host.manifest(host.PLUGINS / pid)
    return " ".join(str(fy_plugins.shown_name(host, meta) if meta else pid).split())[:40]


async def restart(host):
    """Plugins are already kept out of the next page. This also ends their programs."""
    host.RESTART_AT = (
        host.mono()
    )  # No change begins now, and one that waits for the window gives up.
    end = host.mono() + PATIENCE
    while any(x and x.locked() for x in (host.LOCK, host.UPDATING)) and host.mono() < end:
        await asyncio.sleep(0.5)
        host.RESTART_AT = host.mono()
    try:
        host.restart()
    except OSError as e:
        host.RESTART_AT = None
        host.log("restart failed:", e)


@quietly
def starting(host, pids, every=False):
    """These plugins go into a page now. every: they are all that run in Framey's window. One that works only inside Steam
    is not among them, and goes on."""
    if not pids or host.safe():  # Off by now: none of them starts, and the reason must stay.
        return
    s, now, before = state(host), host.mono(), {}
    marks = {pid: fingerprint(host, s, pid) for pid in pids}
    ran = s.running
    if every:
        ran = {pid: mark for pid, mark in ran.items() if pid in marks or host.enabled(pid)}
    if s.life:  # The same code again in the same page goes on being as old as it is.
        before = {
            pid: at
            for pid, at in s.life.pids.items()
            if pid in ran and ran[pid] == marks.get(pid, ran[pid])
        }
    if any(pid in s.held and pid not in before for pid in marks):
        s.froze = None  # Tried again. What breaks from now on is not what is left of that freeze.
    s.running = {**ran, **marks}
    if s.good is not None:
        for pid, mark in marks.items():
            if s.good.get(pid) != mark and pid not in s.changed:
                s.changed.append(pid)
        s.changed = [p for p in s.changed if s.running.get(p, s.good.get(p)) != s.good.get(p)]
    s.life, s.off = begin(host, s, {**dict.fromkeys(marks, now), **before}), None
    save(host, s)


@quietly
def calm(host):
    """Steam's page is there, and no start with plugins went badly since the last good one."""
    s = state(host)
    return bool(s.page and not s.doubt and not s.bad)


@quietly
def forget(host, pid):
    """It is removed. If it comes back it counts as changed since the last good start, and that is true."""
    s = state(host)
    for notes in (s.good or {}, s.running, s.seen, s.held):
        notes.pop(pid, None)
    s.changed = [it for it in s.changed if it != pid]
    save(host, s)


def breaks(host, since):
    """How often Steam's page broke with plugins in it since this time.time(), for ten minutes back."""
    return sum(t >= since for t in state(host).broken)


def untold(host):
    s = state(host)
    return s if s.off is not None and not s.off.get("told") and host.safe() else None


@quietly
def tell(host):
    """The window is open: say it there until somebody has read it."""
    s = untold(host)
    if not s:
        return tell_held(host)
    changed, only = s.off.get("changed"), s.off.get("only")
    who = LAST % changed if changed else ONLY % only if only else UNSURE

    def read():
        if s.off is not None:  # None: plugins were started again meanwhile.
            s.off["told"] = True

    host.spawn(say(host, s, {"title": TITLE, "body": BROKE + who + BACK, "duration": 0}, read))


def untold_held(host):
    s = state(host)
    return [pid for pid in held_now(host, s) if not s.held[pid].get("told")]


def held_title(host, pids):
    return HELD % name(host, pids[0]) if len(pids) == 1 else HELD_MANY


def tell_held(host):
    s, pids = state(host), untold_held(host)
    if not pids:
        return
    together = s.held[pids[0]]["with"]
    one = len(pids) == 1
    why = why_off(host, pids[0]) if one or {*pids} == {*together} else AMONG % listed(host, pids)
    notice = {
        "title": held_title(host, pids),
        "body": why + (OTHERS if one else OTHERS_MANY),
        "duration": 0,
        "actions": [OPEN],
    }

    def read():
        for pid in pids:
            if pid in s.held:
                s.held[pid]["told"] = True

    host.spawn(say(host, s, notice, read))


async def say(host, s, notice, was_read):
    def read():
        was_read()
        save(host, s)
        host.spawn(host.send("bar", "window.FYBar&&FYBar.news&&FYBar.news('')"))

    try:
        await host.say_note("way-out|", notice, read)
    except Exception as e:  # The next opening of the window says it.
        host.log("way out: the window could not say it:", str(e) or type(e).__name__)


def on_icon(host):
    """For Framey's icon, each time Steam's bar loads until the window has said it."""
    try:
        words = ON_ICON if untold(host) else ""
        if not words and (pids := untold_held(host)):
            words = held_title(host, pids) + WHY
        words = json.dumps(host.spoken(words)) if words else ""
    except Exception as e:
        host.log("way out: the icon stays silent:", str(e) or type(e).__name__)
        words = ""
    return ["window.FYBar&&FYBar.news&&FYBar.news(%s)" % words] if words else []
