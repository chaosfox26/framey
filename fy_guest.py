"""One plugin that runs for real, but beside the installed ones: a card that is being tried, or
somebody's own plugin in the test room.

It has an id, a folder and data of its own, and it is in no list. There is one at most, and it
ends when the window closes. Installed plugins know nothing of it.
"""

import asyncio
import os
import pathlib
import shutil
import tempfile

import fy_starters

PID = "framey-example"
PAGE_NAME = "\n//# sourceURL=main.js"  # so that Chromium can say on which line something failed
PAUSED = "Plugins are turned off right now, so nothing can be tried. Start them again first."
IN_USE = (
    "One of your plugins is called framey-example, which Framey needs for this. Rename it first."
)
GONE = "That card is not there any more. Update Framey, or try another one."
NOT_OPEN = "Open your plugin first."
STUCK = "It did not answer any more, so Framey stopped it. Often that is a loop that never ends."
ALIVE = "function(){this.post('try_alive')}"
ASK = 2  # seconds between two questions, and only while something is being tried
PATIENCE = 6  # seconds without an answer: more than a busy headset needs


class Guest:
    """temporary: the folder around it, which goes with its data when it ends."""

    def __init__(self, pid, folder, temporary=None):
        self.pid, self.folder, self.temporary = pid, folder, temporary
        self.watcher = self.guard = self.window = None
        self.heard = 0.0


def no_page(folder):
    """Its main.js is missing or cannot be read, so there is nothing to show."""
    try:
        (folder / "main.js").read_text()
    except (OSError, ValueError):
        return True
    return False


def lock(host):
    if getattr(host, "GUEST_LOCK", None) is None:
        host.GUEST_LOCK = asyncio.Lock()
    return host.GUEST_LOCK


def _window(host):
    """The window of this moment. After Steam or Framey loads it again, it is another one."""
    sender = host.ui_sender()
    return sender, getattr(sender, "core", None)


async def _unload(host, guest):
    """Take it out of the window and end its program. Its files and data stay."""
    host.drop_tok(guest.pid)
    try:
        await host.call_core(host.ui_sender(), host.DISPOSE, [guest.pid])
    except Exception as e:  # The page went away meanwhile, and the guest with it.
        host.log("plugin", guest.pid, "was not taken out of the page:", str(e) or type(e).__name__)
    if host.supervisor:
        await host.supervisor.stop(guest.pid, "disable")
        host.supervisor.forget(guest.pid)
    await host.drop(guest.pid)
    log = host.LOGS.pop(guest.pid, None)
    if log:
        log.close()
    host.FAILS.pop(guest.pid, None)


async def _end(host):
    guest = getattr(host, "GUEST", None)
    if guest is None:
        return
    if guest.watcher:
        guest.watcher.disable_all()
    if guest.guard and guest.guard is not asyncio.current_task():
        guest.guard.cancel()
    await _unload(host, guest)
    ended(host)


def ended(host):
    """The guest's program is over, or Framey itself is ending: what was only for a try goes."""
    guest, host.GUEST = getattr(host, "GUEST", None), None
    if guest and guest.temporary:
        host.purge(guest.pid)
        host.use("fy_install").forget_picked(host, guest.pid)
        shutil.rmtree(guest.temporary, ignore_errors=True)


async def _load(host, guest):
    meta = host.manifest(guest.folder)
    if not meta:
        return False
    host.load_backend(meta)
    meta, token, source = host.plugin_args(meta)
    await host.load_plugin(meta, token, source + PAGE_NAME, pid=guest.pid, redraw=False)
    return True


async def _watch_over(host, guest):
    """A plugin that never returns holds the whole window. Ask the page, and end what holds it.

    Only in Framey's own window: in Steam's page this could end something of Steam instead."""
    guest.heard = host.mono()
    while host.guest(guest.pid) is guest and host.ui_name() == "panel":
        if guest.window != _window(host):
            return await stop(host)
        page = host.ui_sender()
        await host.call_core(page, ALIVE, [])
        await asyncio.sleep(ASK)
        if host.mono() - guest.heard < PATIENCE:
            continue
        host.log("plugin", guest.pid, "did not answer and was stopped")
        await page("Runtime.terminateExecution")
        await host.notify_page("_core", "guest", {"id": guest.pid, "msg": STUCK})
        return await stop(host)


async def try_alive(host, _=None):
    guest = getattr(host, "GUEST", None)
    if guest:
        guest.heard = host.mono()


async def run(host, guest):
    """Make this the guest. The window hears of it when the guest registers its page.
    False, and no guest, if its plugin.json cannot be read."""
    async with lock(host):
        await _end(host)
        host.GUEST = guest
        guest.window = _window(host)
        ready = False
        guest.guard = asyncio.get_running_loop().create_task(_watch_over(host, guest))
        try:
            ready = await _load(host, guest)
        finally:
            if not ready:
                await _end(host)
    return ready


async def stop(host):
    async with lock(host):
        await _end(host)


async def again(host, pid):
    """The same guest with the files as they are now."""
    async with lock(host):
        guest = host.guest(pid)
        if guest and guest.window != _window(host):
            await _end(host)  # Nobody has started it in this new window.
            guest = None
        if not guest:
            return {"error": NOT_OPEN, "code": "not_open"}
        await _unload(host, guest)
        await host.notify_page("_core", "guest", {"id": pid, "again": True})
        lost = "main.js" if no_page(guest.folder) else "plugin.json"
        if lost == "main.js" or not await _load(host, guest):
            host.mark(pid, "load", lost + " cannot be read")
    return {"ok": True}


class _Watched:
    """What fy_dev's watcher asks of the service, for this one folder and without developer mode."""

    def __init__(self, host, guest):
        self.mono, self.now, self.loop, self.log = host.mono, host.now, host.loop, host.log
        self.real = lambda pid: str(guest.folder)
        self.save = lambda settings: None
        self.settings = lambda: {"prefs": {"dev": {"enabled": True}}}


def watch(host, on):
    guest, dev = getattr(host, "GUEST", None), host.use("fy_dev")
    if not guest or guest.temporary:
        return {"error": NOT_OPEN, "code": "not_open"}
    if not dev:
        return {"error": "This part of Framey is missing.", "code": "unavailable"}
    if guest.watcher:
        guest.watcher.disable_all()
        guest.watcher = None
    if on:
        guest.watcher = dev.HotReload(_Watched(host, guest), lambda pid: again(host, pid))
        guest.watcher.enable(guest.pid)
    return {"ok": True, "on": on}


async def try_start(host, card):
    if host.safe() or host.unreadable():
        return {"error": PAUSED, "code": "paused"}
    if os.path.lexists(host.PLUGINS / PID):
        return {"error": IN_USE, "code": "in_use"}
    found = next((c for c in fy_starters.cards(host) if c["id"] == card), None)
    if found is None or found.get("not_run"):
        return {"error": GONE, "code": "no_card"}
    await stop(host)
    host.purge(PID)  # What a Framey that was ended in the middle of this left behind.
    top = pathlib.Path(tempfile.mkdtemp(prefix="framey-example-"))
    folder = top / PID
    try:
        folder.mkdir()
        fy_starters.write(host, folder, card, PID, found["title"])
        await run(host, Guest(PID, folder, top))
    except Exception:
        shutil.rmtree(top, ignore_errors=True)
        raise
    return {"id": PID, "name": found["title"]}


async def try_stop(host, _=None):
    await stop(host)
    return {"ok": True}


async def try_cards(host, _=None):
    cards, whole = fy_starters.read(host)
    startup = None if whole else host.use("fy_startup")
    if startup:  # So that the person hears of it, with the repair beside it.
        host.spawn(startup.name_damaged(host, [fy_starters.FILE]))
    return {"cards": cards}


METHODS = {
    "try_cards": try_cards,
    "try_start": try_start,
    "try_stop": try_stop,
    "try_alive": try_alive,
}
