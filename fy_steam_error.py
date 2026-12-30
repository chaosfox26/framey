"""Notices that Steam shows an error of its own while plugins have code in that page, and offers a way out.

It looks from outside, together with the question fy_session asks each page every five seconds. It reads whether Steam's
error box is there, never what it says. An error that was there before any plugin's code is Steam's own, and then
nobody is named. While Steam is well, a look reads no file and asks nothing else.

Front door: look and loaded_again for the page, card and act for the card, put_away and asked_for for its Done and Later,
say_removed for Framey's window. Its words reach the card through fy_doubt.
"""

import asyncio
import dataclasses
import functools
import json
import os

PAGES = ("main", "bar")
LOOKS = 2  # So many in a row, five seconds apart. One may see an error that is already going away.
STEAM_DRAWS = 1.5  # Seconds Steam gets to draw again after its Refresh was pressed.
KEEP = 600  # Seconds that good news stays on the card, if nobody presses Done.
QUIET = 600  # Seconds that Later lasts, in every window. An error that is still there then is shown again.
TITLE = "Steam ran into an error"
OVER = "Steam's error is gone"
MAY = "A plugin may be the cause. "
ONLY = MAY + "Only %s puts something into this part of Steam."
CHANGED = MAY + "Framey cannot tell which one. Only %s has changed lately."
SEVERAL = MAY + "Framey cannot tell which one: %s."
LISTED = 3  # More names would make the card too tall for a small window.
STILL = "The error is still there."
NO_ANSWER = "Steam did not answer. Press Refresh in Steam."
FILE = "removed-by-card.json"
GONE = "%s was removed"
KEPT = "This was done with the card about an error in Steam. Its settings are kept. "
IN_STORE = "To get it back, install it again in the Store."
ADD = "in Settings, Advanced, Add a plugin"
FROM_LINK = "To get it back, use its link %s " + ADD + "."
FROM_MAKER = "To get it back, add its file or link " + ADD + "."
WAYS = {"suspect_off": ("disable", "off"), "suspect_remove": ("uninstall", "removed")}

LOOK = (
    "(function(c){var b=document.getElementsByClassName(c),i;"
    "for(i=0;i<b.length;i++)if(b[i].getClientRects().length)return true;return false})(%s)"
)
# Steam's own link in the box, "Refresh" or "(x) Dismiss". It is the only thing there that looks as if it can be pressed.
REFRESH = (
    "(function(c){var n=0;Array.from(document.getElementsByClassName(c)).forEach(function(b){"
    "var l=b.getClientRects().length&&b.querySelector('[style*=\"cursor: pointer\"]');"
    "if(l){l.click();n++}});return n})(%s)"
)


@dataclasses.dataclass
class Page:
    """What was seen in one of Steam's pages."""

    id: object = None
    watched: bool = (
        False  # False: the next look is the first one, so it cannot tell what came before.
    )
    seen: int = 0  # How many looks in a row found an error.
    among: list = dataclasses.field(default_factory=list)
    """The plugins that had code there when the error was first seen. Empty: it is Steam's own, until it goes."""


@dataclasses.dataclass
class Case:
    """The error on the card."""

    page: str
    among: list  # Every plugin that could be the cause.
    pid: str  # The one that is named, or "".
    name: str
    text: str
    done: str = ""  # "off" or "removed": what was done with that one.
    until: float | None = None  # Set once the error is gone: how long the card says so.


class State:
    def __init__(self):
        self.pages, self.case, self.acting = {}, None, False
        self.asking = set()  # The connections with a question open. A new page is a new connection.
        self.later = ("", 0.0)  # The words that somebody said Later to, and until when.
        # What the card removed and nobody has been told of yet. None: not read.
        self.removed: list | None = None


def state(host):
    host.STEAM_ERROR = getattr(host, "STEAM_ERROR", None) or State()
    return host.STEAM_ERROR


def scripts(host):
    name = json.dumps(host.use("fy_platform").PAGE_NAMES["ERROR_BOX"])
    return LOOK % name, REFRESH % name


async def ask(host, page, script):
    """The page's answer, or None."""
    sender = host.LIVE.get(page)
    if not sender or not host.use("fy_platform"):
        return None
    try:
        return await sender.look(script)
    except (OSError, RuntimeError, asyncio.TimeoutError):
        return None


def suspects(host, page):
    """Plugins that have a script in this page of Steam's. Inside Steam, Framey's own window is in its main page."""
    targets = getattr(host, "targets", None)
    found = set(targets.scripts_in(page)) if targets else set()
    if page == host.ui_name() and not host.safe():
        found |= {m["id"] for m in host.manifests() if m.get("id")}
    return sorted(pid for pid in found if host.enabled(pid))


def loaded_again(host, page):
    """Nothing known of the old page holds for the new one. Plugins' code goes in at once, so an error there is new."""
    s = state(host)
    s.pages[page] = Page(id=target(host, page), watched=True)
    if s.case and s.case.page == page and s.case.until is None:
        s.case = None
        host.spawn(tell(host))


def target(host, page):
    return getattr(host.LIVE.get(page), "target_id", None)


async def look(host, page):
    """Look once. It never raises."""
    s, sender = state(host), host.LIVE.get(page)
    if page not in PAGES or not sender or sender in s.asking or s.acting:
        return
    s.asking.add(sender)
    try:
        if not host.use("fy_platform"):
            return
        shown = await ask(host, page, scripts(host)[0])
        if type(shown) is bool and not s.acting and host.LIVE.get(page) is sender:
            await judge(host, s, page, shown)
    except Exception as e:
        if "steam_error" not in host.NOTED:
            host.NOTED.add("steam_error")
            host.log("Steam's own error could not be judged:", str(e) or type(e).__name__)
    finally:
        s.asking.discard(sender)


async def judge(host, s, page, shown):
    was, case = s.pages.get(page), s.case if s.case and s.case.page == page else None
    if not was or was.id != target(host, page):
        was = s.pages[page] = Page(id=target(host, page))
        if case and case.until is None:  # Its page is gone.
            s.case = case = None
            await tell(host)
    first, was.watched = not was.watched, True
    was.seen = was.seen + 1 if shown else 0
    if was.seen == 1:
        was.among = [] if first else suspects(host, page)
        if not was.among:
            host.log(
                "Steam shows an error of its own in its", page, "page; no plugin is held for it"
            )
    elif shown and (host.safe() or not all(map(host.enabled, was.among))):
        # One of them was turned off. Steam's box stays, and proves nothing about the others. Code that only leaves for a
        # moment is no such sign: Framey's window takes it out and puts it back whenever it loads anew.
        was.among = []
    if case and case.until is not None:
        if was.seen < LOOKS and host.mono() < case.until:
            return
        s.case = None  # Read by now, or the error came back.
        await tell(host)
    elif case and not (shown and (case.done or was.among)):
        s.case = None
        await tell(host)
    if was.seen >= LOOKS and was.among and not s.case:
        s.case = new_case(host, page, was.among)
        host.log(
            "Steam shows an error in its", page, "page, with code there of", ", ".join(was.among)
        )
        await tell(host)
    elif s.case and s.case.text == s.later[0] and not quiet(host):
        await asked_for(host)


def new_case(host, page, among):
    """Only fy_way_out decides whom Framey names. Without it, nobody."""
    way_out = host.use("fy_way_out")
    why, pid = way_out.whom(host, among) if way_out else ("", "")
    who = name(host, pid) if pid else ""
    if pid:
        words = (ONLY if why == "only" else CHANGED) % who
    else:
        more = len(among) - LISTED
        listed = ", ".join(name(host, x) for x in among[:LISTED])
        words = SEVERAL % (listed + (" and %d more" % more if more > 0 else ""))
    return Case(page, among, pid, who, words)


def name(host, pid):
    said = (host.manifest(host.plugin_dir(pid)) or {}).get("name") or pid
    return " ".join(str(said).split())[:40].strip()


async def tell(host):
    """Bring the card up to date. Only fy_doubt says what the card shows when nothing of Framey is damaged."""
    doubt, case = host.use("fy_doubt"), state(host).case
    if doubt:
        await doubt.about_steam(host, case.text if case and not quiet(host) else None)


def quiet(host):
    """Did somebody say Later to just these words, less than ten minutes ago?"""
    s = state(host)
    return bool(s.case) and s.case.text == s.later[0] and host.mono() < s.later[1]


async def put_away(host, done):
    """Done, which ends good news, or Later. Each counts only for the card that has that button."""
    s = state(host)
    if not s.case or done != (s.case.until is not None):
        return
    if done:
        s.case = None
    else:
        s.later = (s.case.text, host.mono() + QUIET)
    await tell(host)


async def asked_for(host):
    """Later is over: the ten minutes are, or somebody presses Framey's icon again and again."""
    s = state(host)
    if s.later[0]:
        s.later = ("", 0.0)
        await tell(host)


def card(host):
    """What the card needs beyond its text, or None."""
    case = state(host).case
    if not case or quiet(host):
        return None
    over = case.until is not None
    return {"title": OVER if over else TITLE, "name": case.name, "done": case.done, "over": over}


async def act(host, button):
    """A person pressed this on the card. The reply is one of Framey's own, or has the words for the card in "said"."""
    s, nothing = state(host), {"said": ""}
    case = s.case
    if not case or s.acting or (button in WAYS and (not case.pid or case.done == WAYS[button][1])):
        return nothing
    s.acting = True
    try:
        if button in WAYS:
            method, done = WAYS[button]
            back = way_back(host, case.pid)
            reply = await host.core(method, case.pid)
            if "ok" not in reply:
                return reply
            case.done = done
            if done == "removed":
                keep(host, [*removed(host), {"id": case.pid, "name": case.name, "back": back}])
            await host.refresh()
        return await see_whether_it_helped(host, s, case)
    finally:
        s.acting = False


async def see_whether_it_helped(host, s, case):
    if case.until is not None:
        gone = True
    else:
        look_now, refresh = scripts(host)
        pressed = await ask(host, case.page, refresh)
        await asyncio.sleep(STEAM_DRAWS)
        shown = await ask(host, case.page, look_now)
        gone = None if pressed is None or type(shown) is not bool else not shown
    if gone and case.page in s.pages:
        s.pages[case.page].seen = 0
    if not case.done:
        if not gone:
            return {"said": NO_ANSWER if gone is None else STILL}
        s.case = None
    else:
        now = "%s is %s" % (case.name, case.done)
        case.text = {
            True: now + ", and Steam's error is gone.",
            False: now + ", but Steam's error is still there.",
            None: now + ". Press Refresh in Steam to see whether that helped.",
        }[gone]
        case.until = host.mono() + KEEP if gone else None
    await tell(host)
    return {"said": ""}


def way_back(host, pid):
    """How to get this plugin again. Asked before it goes, because its own files say where it came from."""
    if os.path.lexists(host.plugin_dir(pid) / ".catalog.json"):
        return IN_STORE
    found, _ = host.source(host.manifest(host.plugin_dir(pid)) or {"id": pid})
    return FROM_LINK % ("https://github.com/" + "/".join(found[:2])) if found else FROM_MAKER


def removed(host):
    s = state(host)
    if s.removed is None:
        try:
            saved = json.loads(host.read(host.CONF.parent / FILE, 65536))
        except (OSError, ValueError, RecursionError):
            saved = []
        s.removed = [
            x
            for x in (saved if isinstance(saved, list) else [])
            if isinstance(x, dict)
            and all(isinstance(x.get(k), str) for k in ("id", "name", "back"))
            and host.ok_id(x["id"])
        ]
    return s.removed


def keep(host, those):
    """Also over a restart, so that nobody misses a plugin without knowing where it went."""
    state(host).removed = those
    try:
        if those:
            host.use("fy_store").write_json_atomic(host.CONF.parent / FILE, those)
        else:
            (host.CONF.parent / FILE).unlink(missing_ok=True)
    except Exception as e:  # It is still known in memory.
        host.log(FILE, "could not be saved:", str(e) or type(e).__name__)


async def say_removed(host):
    """Framey's window is open: say there what the card removed, and how to get it back, until somebody has read it. It
    never raises."""

    def forget(one):
        keep(host, [x for x in removed(host) if x["id"] != one["id"]])

    try:
        for one in list(removed(host)):
            if os.path.lexists(host.plugin_dir(one["id"])):  # Somebody has it again.
                forget(one)
                continue
            notice = {"title": GONE % one["name"], "body": KEPT + one["back"], "duration": 0}
            await host.say_note("removed-%s|" % one["id"], notice, functools.partial(forget, one))
    except Exception as e:  # The next opening says it.
        host.log("the window could not say what was removed:", str(e) or type(e).__name__)
