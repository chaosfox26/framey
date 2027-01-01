"""Notices that Steam shows an error of its own while plugins have code in that page, and offers a way out.

It looks from outside, together with the question fy_session asks each page every five seconds. It reads whether Steam's
error box is there, never what it says. An error that was there before any plugin's code is Steam's own, and then
nobody is named. While Steam is well, a look reads no file and asks nothing else. Whether an update may mend the plugin that is
named, and that update, are the business of fy_card_update. If Framey ended during one, the first look after the next start
settles it. The search for the plugin behind an error, when nobody can be named, is the business of fy_card_search. An update that failed is said in Framey's window as well, if its card went before somebody pressed Done.

Front door: look and loaded_again for the page, card and act for the card, put_away and asked_for for its Done and Later,
say_removed for Framey's window, which also hears of such an update. Its words reach the card through fy_doubt.
"""

import asyncio
import dataclasses
import functools
import json
import os
import typing

import fy_plugins

PAGES = ("main", "bar")
LOOKS = 2  # So many in a row, five seconds apart. One may see an error that is already going away.
STEAM_DRAWS = 1.5  # Seconds Steam gets to draw again after its Refresh was pressed.
STAYS = 3  # So many further looks, as far apart, until a search believes that the error is gone. Some come late.
KEEP = 600  # Seconds that good news stays on the card, if nobody presses Done.
QUIET = 600  # Seconds that Later lasts, in every window. An error that is still there then is shown again.
TITLE = "Steam ran into an error"
OVER = "Steam's error is gone"
MAY = "A plugin may be the cause. "
ONLY = MAY + "Only %s puts something into this part of Steam."
CHANGED = MAY + "Framey cannot tell which one. Only %s has changed lately."
HERE = MAY + "Framey cannot tell which one. Only %s changes this page of Steam."
WORDS = {"only": ONLY, "here": HERE, "changed": CHANGED}
SEVERAL = MAY + "Framey cannot tell which one: %s."
LISTED = 3  # More names would make the card too tall for a small window.
STILL = "The error is still there."
AGAIN = "Steam shows an error again."
NO_ANSWER = "Steam did not answer. Press Refresh in Steam."
SEE = "Press Refresh in Steam to see whether that helped."
UPDATING = "Updating %s"
MEANWHILE = "%s is off meanwhile. This card says when it is done."
UNFINISHED = "%s stays off, because its update did not finish."
UNFINISHED_NOTE = "card_update"  # NOTE in fy_card_update, which is not loaded just to look for it.
IS_OFF = "%s is off"
WHAT_NOW = " On the Plugins page you can update it, turn it on or remove it."
LOOKING = "Looking for the plugin"
ONE_BY_ONE = "Framey turns the plugins off one after another and looks each time. This card says when it is done."
# Each sentence is translated by itself, because the card puts them together. That the error is gone says the title, OVER.
CAUSE = "%s was the cause and is off now."
OFF_NOW = "%s is off now."
NEWER = "%s was updated."
CAUSES = "These plugins were the cause and are off now: %s."
# One that left something behind in Steam may be the cause all the same, so this says no more than was seen.
NOT_THEM = "Steam's error stays, also without the plugins in this part of Steam."
ALL_ON = "All of them are on again."
PASSED = "Your plugins are on as before."
NOT_FOUND = "Framey could not find out which plugin it is."
STILL_OFF = "Could not be turned on again: %s."
SEARCH = "suspect_search"
LOOKED = "looked"  # As `done` of a case: the search has found that it was none of them.
SEARCH_NOTE = "card-search.json"  # FILE in fy_card_search, for the same reason.
TO_PLUGINS = [{"id": "open:modules", "label": "Open Plugins"}]
FILE = "removed-by-card.json"
GONE = "%s was removed"
KEPT = "This was done with the card about an error in Steam. Its settings are kept. "
IN_STORE = "To get it back, install it again in the Store."
ADD = "in Settings, Advanced, Add a plugin"
FROM_LINK = "To get it back, use its link %s " + ADD + "."
FROM_MAKER = "To get it back, add its file or link " + ADD + "."
WAYS = {"suspect_off": ("disable", "off"), "suspect_remove": ("uninstall", "removed")}
UPDATE = "suspect_update"
TURN_OFF = ("suspect_off", UPDATE)  # Both begin with it.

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
# Is "Remove it?" open on the card?
QUESTION = (
    "(function(q){return !!q&&q.style.display!=='none'})"
    "(document.querySelector('#framey-rescue [data-part=\"question\"]'))"
)


@dataclasses.dataclass
class Page:
    """What was seen in one of Steam's pages."""

    id: object = None
    watched: bool = (
        False  # False: the next look is the first one, so it cannot tell what came before.
    )
    seen: int = 0  # How many looks in a row found an error.
    among: dict = dataclasses.field(default_factory=dict)
    """The plugins that had code there when the error was first seen, the likeliest first, and what speaks for each: see
    suspects. Empty: it is Steam's own, until it goes."""
    there: set = dataclasses.field(default_factory=set)
    """The plugins that had code there when Steam was last seen well."""


@dataclasses.dataclass
class Case:
    """The error on the card."""

    page: str
    among: list  # Every plugin that a search would try, the likeliest first.
    pid: str  # The one that is named, or "".
    name: str
    text: str
    done: str = ""  # "off", "updated" or "removed": what was done with that one. Or LOOKED.
    until: float | None = None  # Set once the error is gone: how long the card says so.
    offer: typing.Any = None  # The newer version of that one, from fy_card_update.
    busy: bool = False  # It is being updated, or searched for.
    search: bool = False  # Could a search find the cause? Not twice for one error.
    looking: bool = False  # That search is going on.
    stuck: bool = False  # It could not be turned off.


class State:
    def __init__(self):
        self.pages, self.case, self.acting = {}, None, False
        self.asking = set()  # The connections with a question open. A new page is a new connection.
        self.later = ("", 0.0)  # The words that somebody said Later to, and until when.
        # What the card removed and nobody has been told of yet. None: not read.
        self.removed: list | None = None
        self.started = False  # True once an update was looked for in which the last Framey ended.
        self.unfinished = {}  # {plugin: why it is still off}, until somebody has read it.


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


def there(host, page):
    """The plugins with code in this page of Steam's: a script, or a room. Asks no page and reads no file."""
    targets = getattr(host, "targets", None)
    rooms = host.MODS.get("fy_rooms") if page == "main" else None
    return {
        *(targets.scripts_in(page) if targets else ()),
        *(rooms.hearing(host) if rooms else ()),
    }


async def suspects(host, page, before):
    """Plugins that have a script in this page of Steam's, and those that run inside Steam and change what it shows now:
    {plugin: its signs, see in_page in fy_rooms}. A script has none, because Framey cannot see what it changes. Who changes
    just this page comes first, and of those who has failed. A mistake alone is no sign: Framey caught it before Steam saw
    it. Inside Steam, Framey's own window is in its main page.

    `before`: who was there when Steam was last seen well, some seconds ago. If one of them is off or removed since then,
    Steam's box says nothing about the others, so nobody is held for it. One that is only away, for an update or because
    Framey stopped it, may be the cause like any other."""
    left = before - there(host, page)
    if not all(map(host.enabled, left)):
        return {}
    targets = getattr(host, "targets", None)
    found = left | (set(targets.scripts_in(page)) if targets else set())
    if page == host.ui_name() and not host.safe():
        found |= {m["id"] for m in host.manifests() if m.get("id")}
    rooms = host.MODS.get("fy_rooms")  # One that nobody has used yet has no room either.
    signs = await rooms.in_page(host, page) if rooms else {}
    signs = {pid: it for pid, it in signs.items() if it.get("here") or it.get("touches")}

    def likely(pid):
        its = signs.get(pid, {})
        return not its.get("here"), not its.get("failed"), pid

    first = sorted(found | set(signs), key=likely)
    return {pid: signs.get(pid, {}) for pid in first if host.enabled(pid)}


def is_new(host, s, page, shown):
    """Does an error begin with this look? Then what had code there before it is asked for, and never again."""
    was = s.pages.get(page)
    return shown and bool(was and was.watched and not was.seen and was.id == target(host, page))


def loaded_again(host, page):
    """Nothing known of the old page holds for the new one. Plugins' code goes in at once, so an error there is new."""
    s = state(host)
    s.pages[page] = Page(id=target(host, page), watched=True)
    if s.case and s.case.page == page and s.case.until is None and not s.case.busy:
        s.case = None
        host.spawn(tell(host))


def target(host, page):
    return getattr(host.LIVE.get(page), "target_id", None)


async def look(host, page):
    """Look once. It never raises."""
    s, sender = state(host), host.LIVE.get(page)
    if page not in PAGES or not sender or sender in s.asking or s.acting:
        return
    if page == "main" and not s.started:
        host.spawn(settle(host))
    s.asking.add(sender)
    try:
        if not host.use("fy_platform"):
            return
        shown = await ask(host, page, scripts(host)[0])
        if type(shown) is not bool:
            return
        new = is_new(host, s, page, shown)
        among = await suspects(host, page, s.pages[page].there) if new else {}
        if not s.acting and host.LIVE.get(page) is sender:  # Each answer took a moment.
            await judge(host, s, page, shown, among)
    except Exception as e:
        if "steam_error" not in host.NOTED:
            host.NOTED.add("steam_error")
            host.log("Steam's own error could not be judged:", str(e) or type(e).__name__)
    finally:
        s.asking.discard(sender)


async def judge(host, s, page, shown, among):
    was, case = s.pages.get(page), s.case if s.case and s.case.page == page else None
    if not was or was.id != target(host, page):
        was = s.pages[page] = Page(id=target(host, page))
        if case and case.until is None:  # Its page is gone.
            s.case = case = None
            await tell(host)
    was.watched = True
    was.seen = was.seen + 1 if shown else 0
    if not shown:
        was.there = there(host, page)
    if was.seen == 1:
        was.among = among  # Nobody, when this look is the first one of all.
        if not was.among:
            host.log(
                "Steam shows an error of its own in its", page, "page; no plugin is held for it"
            )
    elif shown and (host.safe() or not all(map(host.enabled, was.among))):
        # One of them was turned off. Steam's box stays, and proves nothing about the others. Code that only leaves for a
        # moment is no such sign: Framey's window takes it out and puts it back whenever it loads anew.
        was.among = {}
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
        if s.case.pid:
            host.spawn(look_for_newer(host, s.case))
    elif s.case and s.case.text == s.later[0] and not quiet(host):
        await asked_for(host)


def likeliest(way_out, host, among, others):
    """Whom of them the card may name, and why: a key of WORDS, and the plugin, or two empty texts. The only one there is, or
    the only one that changed lately. Each of several could have done it, so their signs decide only who comes first.
    `others` run inside Steam as well, and nothing is seen of them on this page. That is no proof, so the card says less."""
    why, pid = way_out.whom(host, list(among))
    return ("here" if why == "only" and others and among[pid] else why), pid


def listed(host, pids):
    more = len(pids) - LISTED
    return ", ".join(name(host, x) for x in pids[:LISTED]) + (
        " and %d more" % more if more > 0 else ""
    )


def new_case(host, page, among):
    """Without fy_way_out, which knows what changed lately, nobody is named."""
    way_out = host.use("fy_way_out")
    others = [x for x in sorted(there(host, page)) if x not in among and host.enabled(x)]
    why, pid = likeliest(way_out, host, among, others) if way_out else ("", "")
    who = name(host, pid) if pid else ""
    if pid:
        words = WORDS[why] % who
    else:
        words = SEVERAL % listed(host, list(among))
    all_of_them = [*among, *others]
    search = len(all_of_them) > 1 and bool(host.use("fy_card_search"))
    return Case(page, all_of_them, pid, who, words, search=search)


async def look_for_newer(host, case):
    """Offer what is known already, then ask once. The card is there before that, also without the part that knows it. Without
    an answer, what was known stays."""
    part = host.use("fy_card_update")
    if not part:
        return
    try:
        part.broke(host, case.pid)
        await offer(host, case, None, part.known(host, case.pid))
        before = case.offer
        await offer(host, case, before, await part.find(host, case.pid))
    except Exception as e:
        host.log("no newer version could be looked for:", type(e).__name__)


async def offer(host, case, before, newer):
    """The card must not change while somebody answers its question, or under what it says about a press."""
    s = state(host)
    if newer == before:
        return
    while s.case is case and (await question_open(host) or s.acting):
        await asyncio.sleep(0.5)
    if s.case is case and case.offer == before:
        case.offer = newer
        await tell(host)


async def question_open(host):
    asked = [await ask(host, page, QUESTION) for page in {"main", host.ui_name()}]
    return True in asked


def name(host, pid):
    meta = host.manifest(host.plugin_dir(pid))
    said = fy_plugins.shown_name(host, meta) if meta else pid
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
        read(host, s.case.pid)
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
    title = OVER if over else TITLE
    if case.busy:
        title = LOOKING if case.looking else UPDATING % case.name
    shown = {"title": title, "name": case.name, "done": case.done, "over": over}
    if case.busy:
        shown["busy"] = True
    elif has_button(case, UPDATE):
        shown["update"] = case.offer.version
    if has_button(case, SEARCH):
        shown["search"] = True
    return shown


def has_button(case, button):
    """What the page sends proves nothing."""
    if button == UPDATE:
        return case.offer is not None and (case.done == "off" or not (case.done or case.stuck))
    if button == SEARCH:  # When nobody is named, or the one that was is off and it did not help.
        waits = case.until is None and not case.busy
        return case.search and waits and (not case.pid or case.done == "off")
    return button not in WAYS or bool(case.pid and case.done != WAYS[button][1])


async def act(host, button):
    """A person pressed this on the card. The reply is one of Framey's own, or has the words for the card in "said"."""
    s, nothing = state(host), {"said": ""}
    case = s.case
    if not case or s.acting or not has_button(case, button):
        return nothing
    s.acting, reply = True, None
    try:
        reply = await {UPDATE: mend, SEARCH: seek}.get(button, help_out)(host, s, case, button)
        return reply
    finally:
        s.acting = case.busy
        if button in TURN_OFF and not case.done and reply != host.BUSY:
            await not_turned_off(host, s, case)


async def help_out(host, s, case, button):
    if button in WAYS:
        method, done = WAYS[button]
        back = way_back(host, case.pid)
        reply = await host.core(method, case.pid)
        if "ok" not in reply:
            return reply
        case.done = done
        if done == "removed":
            keep(host, [*removed(host), {"id": case.pid, "name": case.name, "back": back}])
        await load_window_anew(host)
    return await see_whether_it_helped(host, s, case)


async def not_turned_off(host, s, case):
    """The answer for the person follows. Beside an update there is no room for "Remove it", so that button goes: an update
    begins with turning it off as well."""
    if case.pid in host.settings()["disabled"]:
        case.done = "off"  # Only something after that failed.
        s.unfinished[case.pid] = UNFINISHED % case.name  # Said only if an update has left a note.
    else:
        case.stuck = True
        if case.offer:
            host.use("fy_card_update").ended(host, case.pid)
    await tell(host)


async def load_window_anew(host):
    try:
        await host.refresh()
    except Exception as e:  # It may just have been closed. What was pressed goes on.
        host.log("Framey's window did not load anew:", str(e) or type(e).__name__)


async def mend(host, s, case, _):
    """Turn it off at once, so that Steam's page can come back. The update takes its time, and nobody waits for it."""
    host.use("fy_card_update").begin(host, case.pid, case.name)
    s.unfinished.pop(case.pid, None)
    if case.pid not in host.settings()["disabled"]:
        reply = await host.core("disable", {"id": case.pid, "card": True})
        if "ok" not in reply:
            return reply
        case.done = "off"
        await load_window_anew(host)
    gone = await refreshed(host, s, case)
    case.busy, case.text, case.until = True, MEANWHILE % case.name, None
    s.case = case  # Steam may have loaded its page anew just now, which ends every other card.
    host.spawn(updated(host, s, case, gone))
    await tell(host)
    return {"said": ""}


async def updated(host, s, case, gone):
    """The rest of mend. The card says how it ended, also when somebody hid it or Steam's page is a new one by now."""
    part, on, text, again = host.use("fy_card_update"), False, UNFINISHED % case.name, False
    try:
        try:
            ended = await part.bring(host, case.pid, case.name)
            on, text, again = ended.on, ended.text, ended.again
        except Exception as e:
            host.log("the update from the card failed:", str(e) or type(e).__name__)
        if not on:
            part.stays_off(host, case.pid, text)
        # Before the last look, because what loads there may put code into Steam's page.
        await load_window_anew(host)
        more = ""
        if not gone:
            gone = await refreshed(host, s, case)
            more = "" if gone else SEE if gone is None else STILL
        elif on and await error_shows(host, case):
            gone, more = False, AGAIN
        case.done, case.offer = "updated" if on else "off", case.offer if again else None
        case.text = "%s %s" % (text, more) if on and more else text
        case.until = host.mono() + KEEP if gone else None
        s.case = case if os.path.lexists(host.plugin_dir(case.pid)) else None
    finally:
        if on:
            part.ended(host, case.pid)
        else:  # For Framey's window, if the card goes before somebody has read it.
            s.unfinished[case.pid] = text
        case.busy = s.acting = False
    await tell(host)
    if more == AGAIN:
        part.broke(host, case.pid)


async def seek(host, s, case, _):
    """It takes its time, and nobody waits for it."""
    case.busy = case.looking = True
    case.search, case.text = False, ONE_BY_ONE
    host.spawn(sought(host, s, case))
    await tell(host)
    return {"said": ""}


def how_it_is(who, done, gone):
    """After something was done with that plugin."""
    now = "%s is %s" % (who, done)
    return {
        True: {"off": OFF_NOW % who, "removed": GONE % who + "."}.get(done, NEWER % who),
        False: now + ", but Steam's error is still there.",
        None: "%s. %s" % (now, SEE),
    }[gone]


def found_out(host, part, case, ended):
    """What the card says after a search. Whoever was found stays off, so it is named, however the search ended."""
    if len(ended.guilty) == 1:
        case.pid, case.done = ended.guilty[0], "off"
        case.name = name(host, case.pid)
        gone = None if ended.how == part.UNKNOWN else ended.gone
        said = [CAUSE % case.name if ended.sure and gone else how_it_is(case.name, "off", gone)]
    elif ended.guilty:
        case.done, said = "off", [CAUSES % listed(host, ended.guilty)]
    elif ended.how == part.UNKNOWN:
        said = [NOT_FOUND]
    elif ended.how == part.NOT_THEM:
        case.done, said = LOOKED, [NOT_THEM, *([] if ended.left else [ALL_ON])]
    else:
        case.done, said = LOOKED, [] if ended.gone else [STILL]
        said += [] if ended.left else [PASSED]
    if ended.left:
        said.append(STILL_OFF % listed(host, ended.left))
    return " ".join(said)


async def sought(host, s, case):
    """The rest of seek. The card says how it ended."""
    part, seen, mine = host.use("fy_card_search"), s.pages.get(case.page), target(host, case.page)

    async def well():
        gone = await refreshed(host, s, case)
        for _ in range(STAYS):
            if gone:
                shown = await error_shows(host, case)
                gone = None if shown is None else not shown
        same = s.pages.get(case.page) is seen and target(host, case.page) == mine
        return gone if same else None  # Steam has loaded its page anew, so its error went by that.

    text, over = NOT_FOUND, False
    try:
        off = [case.pid] if case.pid else []
        case.pid, case.name, case.done = "", "", ""
        ended = await part.find(
            host, case.among, case.page, well, functools.partial(load_window_anew, host), off
        )
        over = ended.gone and ended.how != part.UNKNOWN
        text = found_out(host, part, case, ended)
    except Exception as e:
        host.log("the search for the plugin failed:", str(e) or type(e).__name__)
    finally:
        case.busy = case.looking = s.acting = False
    case.text, case.until = text, host.mono() + KEEP if over else None
    if case.done and case.page in s.pages:
        s.pages[case.page].among = {}  # What is still there was judged by this.
    s.case = case
    await tell(host)
    if case.pid:
        await look_for_newer(host, case)


async def refreshed(host, s, case):
    """Press Steam's Refresh in that page, unless its error is gone. Is it now? None: Steam does not say."""
    if case.until is not None:
        gone = True
    else:
        pressed = await ask(host, case.page, scripts(host)[1])
        shown = await error_shows(host, case)
        gone = None if pressed is None or shown is None else not shown
    if gone and case.page in s.pages:
        s.pages[case.page].seen = 0
    return gone


async def error_shows(host, case):
    """Once Steam had time to draw. None: Steam does not say."""
    await asyncio.sleep(STEAM_DRAWS)
    shown = await ask(host, case.page, scripts(host)[0])
    return shown if type(shown) is bool else None


async def see_whether_it_helped(host, s, case):
    gone = await refreshed(host, s, case)
    if case.done in ("", LOOKED):
        if not gone:
            return {"said": NO_ANSWER if gone is None else STILL}
        s.case = None
    else:
        case.text = how_it_is(case.name, case.done, gone)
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
        await say_unfinished(host)
        for one in list(removed(host)):
            if os.path.lexists(host.plugin_dir(one["id"])):  # Somebody has it again.
                forget(one)
                continue
            notice = {"title": GONE % one["name"], "body": KEPT + one["back"], "duration": 0}
            await host.say_note("removed-%s|" % one["id"], notice, functools.partial(forget, one))
    except Exception as e:  # The next opening says it.
        host.log("the window could not say what the card did:", str(e) or type(e).__name__)


async def settle(host):
    """The Framey before this one may have ended while the card was updating a plugin. Asked once, before any card."""
    s = state(host)
    if s.started:
        return
    s.started = True
    if os.path.lexists(host.CONF.parent / SEARCH_NOTE) and (part := host.use("fy_card_search")):
        try:
            if await part.go_on(host):
                await load_window_anew(host)
        except Exception as e:
            host.log("a search for a plugin could not be ended:", str(e) or type(e).__name__)
    part = host.use("fy_card_update") if UNFINISHED_NOTE in host.settings() else None
    for pid, note in (part.unfinished(host, starts=True) if part else {}).items():
        if part.unfinished(host).get(pid) == note:  # Nobody saw to it while another was settled.
            await settle_one(host, s, part, pid, note)


async def settle_one(host, s, part, pid, note):
    try:
        ended = await part.go_on(host, pid, note)
        on, text = ended.on, ended.text
    except Exception as e:
        host.log("an update from the card could not go on:", str(e) or type(e).__name__)
        on, text = False, UNFINISHED % note["name"]
    if on:
        host.log(text)
        part.ended(host, pid)
        return await load_window_anew(host)
    part.stays_off(host, pid, text)
    s.unfinished[pid] = text
    if host.PANEL:  # Otherwise its next opening says it.
        await say_unfinished(host)


async def say_unfinished(host):
    s = state(host)
    if not s.started:
        return await settle(host)
    part = host.use("fy_card_update") if s.unfinished else None
    for pid, note in (part.unfinished(host) if part else {}).items():
        why = s.unfinished.get(pid)
        if not why or (s.case and s.case.pid == pid):  # It is being updated, or the card says it.
            continue
        if part.changed_since(host, pid, note):
            why = part.WAS_OFF
        body = why + ("" if why.endswith((".", "!", "?")) else ".") + WHAT_NOW
        title = IS_OFF % note["name"]
        notice = {"title": title, "body": body, "duration": 0, "actions": TO_PLUGINS}
        await host.say_note("card-update-%s|" % pid, notice, functools.partial(read, host, pid))


def read(host, pid):
    """Somebody has read why it is off, on the card or in Framey's window. It is never said twice."""
    part = host.use("fy_card_update") if state(host).unfinished.pop(pid, None) else None
    if part:
        part.ended(host, pid)
