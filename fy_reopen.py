"""Opens Framey's window again by itself: after a restart that somebody asked for in it, such as an update, and once when
Steam's pages went while it was open.

After such a restart the wish waits in Steam's page with the button, which lives on while Framey is away. The next bar.js
finds it there and asks for the window once. A wish that is two minutes old opens nothing any more.

When the pages went, no wish can wait in them. So `lost` waits here for Steam to answer, for a minute at most, and then
opens the window once, on the page where the person was. If it goes again within ten minutes, only the button says so:
opening may be the very thing that ends Steam's pages. For the same reason a page that had just been opened is not opened
again, only Framey. fy_panel says what happened to the window, `page` which page it shows, and `shown` that it is seen. The design: assessment/design/open-again.md.
"""

import asyncio
import dataclasses
import functools
import json
import os
import re
import time
import typing
from pathlib import Path

import fy_overlay_browser
import fy_panel_trouble
import fy_platform
import fy_plugins

PATIENCE = 30  # Seconds for the rest of Framey to start. After that it is tried all the same.
WAIT = 60  # Seconds Steam's pages may take. After that the person does something else.
SOON = 10  # Seconds after a page was opened in which it may be what ended Steam's page.
CALM = 600  # Seconds after a window that came back by itself in which no other one does.
STEP = 1.0  # Seconds between two looks, only while it waits. The first one comes after it, so all pages have gone.
LINE = 6000  # Milliseconds the line in the window stays.
HOME, STRIP = "#home", "#launcher"
ROUTE = re.compile(r"[#A-Za-z0-9_.:-]{1,100}")
# Reasons of fy_panel that mean Steam's pages. Others are about SteamVR, which has not gone with them.
WENT = frozenset(
    "window_lost popup_missing popup_closing page_not_loaded page_loading timeout context_changed "
    "context_unavailable debugger_unavailable".split()
)
GAME, PLAYS = "app_target_unavailable", "Framey stays closed, because a game is in front."
PROGRAM = "steam"  # Steam itself. Its pages belong to programs with other names.
TICKS = os.sysconf("SC_CLK_TCK")
# Which of the three ways it was: only Framey's page, all pages, or the whole of Steam.
SAW = {
    "window": "Framey's window closed by itself, and Steam's other pages stayed.",
    "pages": "Steam's pages ended and came back, and Steam itself ran on.",
    "steam": "Steam's pages ended, because the whole of Steam restarted.",
    "": "Steam's pages ended.",
}
BACK = {
    "window": "Framey's window had closed by itself, so it opened again.",
    "pages": "Steam restarted its pages, so Framey opened again.",
    "steam": "Steam has restarted, so Framey opened again.",
}
# Two things that were seen, one after the other. Whether the one caused the other nobody knows.
JUST = {
    "window": "Framey's window closed just after %s opened. Back on the first page.",
    "pages": "Steam's pages ended just after %s opened. Back on the first page.",
}
AGAIN = {
    "window": "Framey's window closed again.",
    "pages": "Steam's pages ended again.",
    "steam": "Steam restarted again.",
}
TWICE = {
    "window": "Framey's window closed twice with %s open.",
    "pages": "Steam's pages ended twice with %s open.",
    "steam": "Steam restarted twice with %s open.",
}
PRESS = " Press to open."
NAME_MAX = 24  # Letters of a plugin's name. The line at the button is short.


async def wish(host, shown=None):
    """`shown`: the page to come back on. Of a plugin there is none after a start without plugins, and the strip of tiles
    is not where somebody turns them on or off. So for that it is the window (fy_switches.py)."""
    s = state(host)
    s.wished = shown or s.wished
    shown = s.wished or s.page
    kept = json.dumps("" if shown == STRIP else shown)
    script = "sessionStorage.fyReopen=Date.now();sessionStorage.fyReopenPage=" + kept
    try:
        # Not long: a page that hangs may be the very reason for the restart.
        await asyncio.wait_for(host.send("bar", script), 2)
    except Exception as e:
        host.log("the window will not open again by itself:", str(e) or type(e).__name__)


async def before_restart(host):
    """Only a window that is still open. Somebody who closed it may be in a game by now."""
    if host.PANEL:
        await wish(host)


def own_page(host):
    """One of Framey's own pages: the one that is open, or its first one."""
    shown = state(host).page
    return shown if shown.startswith("#") and shown != STRIP else HOME


async def again(host, press, anchor_x, page=""):
    """The button is there before the rest, so this waits for that. Whoever was faster keeps the window open. Without a
    page it is as if the person had pressed the button."""
    end = host.mono() + PATIENCE
    while not host.STARTED and host.mono() < end:
        await asyncio.sleep(0.25)
    if host.PANEL:
        return None
    if not isinstance(page, str) or not ROUTE.fullmatch(page) or page == STRIP:
        return await press(host, anchor_x)
    result = await press(host, anchor_x, whole=True)
    if host.PANEL and page != HOME:  # Framey's first page remembers its tab by itself.
        await host.ui_panel_route(page)
    return result


@dataclasses.dataclass
class Loss:
    """What was there when the window went."""

    page: str
    anchor: float
    menu: bool  # Was Steam's menu open? Otherwise the window was waiting for it, unseen.
    bar: typing.Any  # The connection to Steam's bar, or None if that is gone as well.
    at: float
    soon: bool = False  # Had its page only just been opened?
    clock: str = dataclasses.field(default_factory=lambda: time.strftime("%H:%M:%S"))
    # Since the headset was switched on, as the system notes when a program began.
    boot: float = dataclasses.field(default_factory=lambda: time.clock_gettime(time.CLOCK_BOOTTIME))

    def late(self, host):
        """The first clock stands still while the headset sleeps, the second one does not."""
        slept = time.clock_gettime(time.CLOCK_BOOTTIME) - self.boot
        return max(host.mono() - self.at, slept) >= WAIT


@dataclasses.dataclass
class State:
    page: str = HOME  # Which one the window shows, or showed last.
    since: float | None = None  # When that one was opened.
    line: str | None = None  # What the window says as soon as somebody can see it.
    came: float | None = None  # When it last came back by itself.
    wished: str | None = None  # Where the start leads that somebody asked for just now.
    owner: str = ""  # The plugin whose page was open when it went that time.
    task: asyncio.Task | None = None


def state(host):
    host.REOPEN = getattr(host, "REOPEN", None) or State()
    return host.REOPEN


def quietly(function):
    """fy_panel goes on as if this part were not there, whatever goes wrong here."""

    @functools.wraps(function)
    def run(host, *args):
        try:
            return function(host, *args)
        except Exception as e:
            host.log("reopen:", function.__name__, "failed:", str(e) or type(e).__name__)

    return run


@quietly
def page(host, route):
    """Framey's window shows this page now."""
    if isinstance(route, str) and ROUTE.fullmatch(route):
        s = state(host)
        s.page, s.since = route, host.mono()


async def window_page(host, arg=None):
    """The window itself says it, at each change of its page."""
    page(host, arg)


METHODS = {"window_page": window_page}


@quietly
def lost(host, code, page, anchor, menu):
    """The window went, and nobody had closed it. page: None for the one it showed last.
    True: this part sees to it, so nothing else needs to be said or opened."""
    s = state(host)
    if code not in WENT or getattr(host, "file_window", False):
        return False  # The second: it was there only for a plugin's question (fy_choose), which is over now.
    if s.task is None or s.task.done():
        bar, now, page = host.LIVE.get("bar"), host.mono(), page or s.page
        soon = page == s.page and s.since is not None and now - s.since < SOON
        s.line = None
        s.task = host.spawn(see_to(host, s, Loss(page, anchor, menu, bar, now, soon)))
    return True


@quietly
def pressed(host):
    """Somebody presses Framey's button. What they want counts, not what was open before."""
    state(host).line = None
    task = state(host).task
    if task and not task.done() and task is not asyncio.current_task():
        task.cancel()


async def see_to(host, s, loss):
    """Whatever comes of it, the log says once what was seen and what was done."""
    did = ""
    try:
        did = await come_back(host, s, loss)
    except asyncio.CancelledError:
        did = "" if host.stopping else "A press was faster than Framey."
        raise
    except Exception as e:
        did = "Framey could not open again: %s" % (str(e) or type(e).__name__)
    finally:
        if did:
            host.log("At", loss.clock, SAW[way(host, loss)], did)


async def come_back(host, s, loss):
    controller = host.panel_controller
    owner = loss.page.partition(":")[0]
    owner = owner if host.ok_id(owner) else ""
    braked = s.came is not None and loss.at - s.came < CALM
    while True:
        await asyncio.sleep(STEP)
        if loss.late(host):
            why = fy_platform.WINDOW_PROBLEMS["window_lost"].words
            await at_button(host, fy_panel_trouble.at_button(why))  # If Steam's bar is there.
            return "Framey stays closed, because that took longer than %d seconds." % WAIT
        if not controller.settled():
            continue  # The old window is still being put away, or somebody opens Framey.
        if host.PANEL:
            return "Framey was opened by hand meanwhile."
        if "bar" not in host.LIVE:
            continue
        if braked:
            words = brake_words(host, way(host, loss), owner if owner == s.owner else "")
            if await at_button(host, words):
                return "Framey does not open a second time within %d minutes." % (CALM // 60)
            continue
        front = await controller.target()
        if front.get("code") == GAME:
            return PLAYS
        if front.get("ok") and await ready(host) and not host.PANEL:
            break
    # Before the one try: if that is what ends Steam's pages, it was the last one for ten minutes.
    s.came, s.owner = host.mono(), owner
    first = loss.soon and loss.page != STRIP
    result = await controller.toggle_launcher(loss.anchor, whole=loss.page != STRIP)
    if not host.PANEL:
        return "Framey did not open again: %s" % (result.get("error") or "it was closed at once.")
    if first:
        s.page = HOME
    elif loss.page not in (STRIP, HOME) and await host.ui_panel_route(loss.page):
        s.page = loss.page
    # A game may have begun while the window was made. A VR game has no name here, but it closes Steam's menu.
    while host.PANEL:
        if (await controller.target()).get("code") == GAME:
            return await away(host, PLAYS)
        if controller.visible or not loss.menu:
            break
        if loss.late(host):
            return await away(host, "Framey stays closed, because Steam's menu is closed now.")
        await asyncio.sleep(STEP)
    if not host.PANEL:
        return "Framey opened again by itself, but its window is closed by now."
    name = plugin_name(host, owner) if first else ""
    kind = way(host, loss) or "pages"
    words = JUST["window" if kind == "window" else "pages"] % name if name else BACK[kind]
    await tell(host, words, loss.page)
    return "Framey opened again by itself, once, on the page %s." % s.page


async def away(host, why):
    await host.ui_panel_route(None)
    await host.panel(False)
    return why


async def ready(host):
    """Whether Steam could make Framey's window now. Nothing is opened."""
    if host.panel_controller.status().get("inside_steam"):
        return getattr(host.LIVE.get("main"), "ready", False)
    if fy_platform.steamvr_started() is None:
        return False  # Steam's pages can be back before SteamVR is.
    return (await fy_overlay_browser.OverlayBrowser(host).probe())["available"]


def way(host, loss):
    """Which of the three ways it was, or an empty text while Steam's bar is not back."""
    bar = host.LIVE.get("bar")
    if bar is None:
        return ""
    if bar is loss.bar:
        return "window"
    began = steam_began()
    return "steam" if began is not None and began > loss.boot else "pages"


def steam_began(proc="/proc"):
    """When Steam itself was started, in seconds since the headset was switched on. None: it does not run."""
    found = []
    for folder in Path(proc).iterdir():
        try:
            if folder.name.isdigit() and (folder / "comm").read_text() == PROGRAM + "\n":
                after_name = (folder / "stat").read_text().rpartition(")")[2].split()
                found.append(int(after_name[19]) / TICKS)
        except (OSError, ValueError, IndexError):
            pass  # It has just ended.
    return max(found, default=None)


def brake_words(host, kind, pid):
    """One sentence that names the plugin, and does not say that it was the cause: nobody knows that."""
    name = plugin_name(host, pid)
    return (TWICE[kind] % name if name else AGAIN[kind]) + PRESS


def plugin_name(host, pid):
    """Short enough for the line at the button. Empty for Framey's own pages."""
    meta = host.manifest(host.PLUGINS / pid) if pid else None
    if not meta:
        return ""
    name = " ".join(str(fy_plugins.shown_name(host, meta)).split())
    return name if len(name) <= NAME_MAX else name[: NAME_MAX - 1] + "…"


async def at_button(host, words):
    """False while the button is not there yet."""
    look = getattr(host.LIVE.get("bar"), "look", None)
    if look is None:
        return False
    try:
        words = json.dumps(host.spoken(words))
        return await look("!!(window.FYBar&&FYBar.say)&&(FYBar.say(%s),true)" % words) is True
    except Exception:
        return False  # The page has just gone, or does not answer yet.


async def tell(host, words, page):
    """One quiet line that goes away by itself. Over the strip of tiles it would cover them, so there the button says it.
    While Steam's menu is closed nobody sees the window, so the line waits for `shown`."""
    if page == STRIP:
        await at_button(host, words)
        return
    controller = host.panel_controller
    if not (controller.visible or controller.status().get("inside_steam")):
        state(host).line = words
        return
    await say(host, words)


async def shown(host):
    """The window can be seen now."""
    s = state(host)
    words, s.line = s.line, None
    if words:
        await say(host, words)


async def say(host, words):
    script = "window.Framey&&Framey.toast(%s,%d)" % (json.dumps(host.spoken(words)), LINE)
    try:
        await host.send(host.ui_name(), script)
    except Exception as e:
        host.log("the window could not say why it opened again:", str(e) or type(e).__name__)
