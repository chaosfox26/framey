"""Notices that Steam's page breaks again and again once plugins run, and starts without them.

It watches from outside: fy_session tells it what happens to Steam's main page, over the connection
that is there anyway. A start with plugins is bad if that page breaks within two minutes of it.
Three bad ones in a row turn all plugins off, by the same switch a person has in Settings.

A page that went silent, or whose connection closed, is in doubt: it may only be slow. It broke if
another page takes its place, or if what Framey had put into it is gone once it answers again.

Front door: opened, same, answered and ended for the page, starting for the plugins, breaks and calm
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


@dataclasses.dataclass
class Life:
    """Steam's page since the plugins last started in it."""

    since: float
    world: typing.Any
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
        before = get("trying", str, None)
        if before and before != boot:
            self.bad += 1  # The headset was switched off by force, too soon or while frozen.
        self.running, self.seen = {}, {}
        self.page = self.life = self.doubt = None
        self.look = self.written = None  # The last look at the world, and what the file holds.

    def saved(self):
        return {
            "bad": self.bad,
            "good": self.good,
            "changed": self.changed,
            "broken": self.broken,
            "off": self.off,
            "trying": self.boot if any(x and x.trying for x in (self.life, self.doubt)) else None,
        }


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
            saved = json.loads(host.read(host.CONF.parent / FILE, 65536))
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


def world(host, s, fresh=False):
    """What breaks Steam's page without any plugin when it changes: SteamVR starting, an update.
    A look goes through all programs, so plugins that start one by one share one. A break never does."""
    if fresh or not s.look or not 0 <= host.mono() - s.look[0] < 2:
        steam = host.use("fy_platform")
        s.look = host.mono(), (steam.steamvr_started(), steam.versions()) if steam else None
    return s.look[1]


def fingerprint(host, s, pid):
    """The same for the same code, whatever a Framey update does to dates and folders.
    A file is read again only when its size or date is another one."""
    files = [host.PLUGINS / pid / name for name in ("plugin.json", "main.js", "backend.py")]
    look = [(f.stat().st_size, f.stat().st_mtime_ns) if f.is_file() else None for f in files]
    if s.seen.get(pid, (None,))[0] != look:
        s.seen[pid] = look, code_mark(host, pid)
    return s.seen[pid][1]


def code_mark(host, pid):
    mark = hashlib.sha256(str((host.manifest(host.PLUGINS / pid) or {}).get("version")).encode())
    for name in ("main.js", "backend.py"):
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
    if s.life and s.life.trying and host.mono() - s.life.since >= GOOD_AFTER:
        s.life.trying = False
        s.bad, s.good, s.changed = 0, dict(s.running), []
        save(host, s)


@quietly
def ended(host, why):
    """silent or closed: in doubt. reloaded, or frozen when another part had to end a freeze: it
    broke. stopped: Framey itself was asked to stop, so nothing is held against anybody."""
    s = state(host)
    s.life, s.doubt = None, s.life or s.doubt
    if why == "silent" and s.doubt:
        host.log("Steam's page stopped answering")
    if why == "stopped":
        s.doubt = None
        save(host, s)
    elif s.doubt and why in ("reloaded", "frozen"):
        broke(host, s)
        decide(host, s)
        if why == "frozen" and not host.safe():  # The page lives on, with the other plugins in it.
            s.life = Life(host.mono(), world(host, s))
            save(host, s)


def broke(host, s):
    life, s.doubt = s.doubt, None
    if life.world != world(host, s, fresh=True):
        host.log("Steam's page ended because SteamVR started again or something was updated")
    else:
        s.broken = [t for t in s.broken if t > time.time() - KEEP] + [time.time()]
        if life.trying:
            s.bad += 1
            host.log("Steam's page broke soon after the plugins started: %d" % s.bad)
    save(host, s)


def decide(host, s):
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
    """These plugins go into a page now. every: they are all that run."""
    if not pids or host.safe():  # Off by now: none of them starts, and the reason must stay.
        return
    s = state(host)
    marks = {pid: fingerprint(host, s, pid) for pid in pids}
    s.running = marks if every else {**s.running, **marks}
    if s.good is not None:
        for pid, mark in marks.items():
            if s.good.get(pid) != mark and pid not in s.changed:
                s.changed.append(pid)
        s.changed = [p for p in s.changed if s.running.get(p, s.good.get(p)) != s.good.get(p)]
    s.life, s.off = Life(host.mono(), world(host, s)), None
    save(host, s)


@quietly
def calm(host):
    """Steam's page is there, and no start with plugins went badly since the last good one."""
    s = state(host)
    return bool(s.page and not s.doubt and not s.bad)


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
        return
    changed, only = s.off.get("changed"), s.off.get("only")
    who = LAST % changed if changed else ONLY % only if only else UNSURE
    host.spawn(say(host, s, {"title": TITLE, "body": BROKE + who + BACK, "duration": 0}))


async def say(host, s, notice):
    def read():
        if s.off is not None:  # None: plugins were started again meanwhile.
            s.off["told"] = True
            save(host, s)
        host.spawn(host.send("bar", "window.FYBar&&FYBar.news&&FYBar.news('')"))

    try:
        await host.say_note("way-out|", notice, read)
    except Exception as e:  # The next opening of the window says it.
        host.log("way out: the window could not say it:", str(e) or type(e).__name__)


def on_icon(host):
    """For Framey's icon, each time Steam's bar loads until the window has said it."""
    try:
        words = json.dumps(host.spoken(ON_ICON)) if untold(host) else ""
    except Exception as e:
        host.log("way out: the icon stays silent:", str(e) or type(e).__name__)
        words = ""
    return ["window.FYBar&&FYBar.news&&FYBar.news(%s)" % words] if words else []
