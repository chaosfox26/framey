"""Leaves one visible way into Framey when a page that Steam used to have is gone."""

import asyncio
import json

PATIENCE = 60  # Seconds a page may be missing while Steam's other pages are there.
STEAM = "https://steamloopback.host/"
NO_BUTTON = (
    "Framey's button is missing because Steam's bottom bar has changed. Your plugins and settings "
    "still work here. If you close Framey, it opens again the next time Steam starts. A Framey "
    "update may bring the button back: see Settings."
)
NO_WINDOW = (
    "Framey's own window cannot open because this part of it is not working: fy_panel. Your "
    "plugins and settings still work here. Updating Framey in Settings may repair it."
)


def record(host, page):
    steam = host.use("fy_platform")
    if steam:
        steam.get(host).failed(page, "missing", "not_listed")


async def page_absent(host, name, pages, since):
    """Called at each look that did not find the page. Returns when it was first missed."""
    if name not in ("main", "bar") or not any(p.get("url", "").startswith(STEAM) for p in pages):
        return None
    now = host.mono()
    if since is None or now - since < PATIENCE:
        return now if since is None else since
    record(host, name + "_page")
    note = "missing " + name
    if note not in host.NOTED:
        host.NOTED.add(note)
        host.log("Steam's %s page has not been listed for %d seconds" % (name, PATIENCE))
    if name == "bar":
        await say_no_button(host)
    return since


async def say_no_button(host):
    """Open Framey inside Steam, once for each time Steam loads its page. False means: ask again."""
    main = host.LIVE.get("main")
    if not main:
        return False
    if getattr(main, "told_no_button", False) or host.PANEL and host.ui_name() != "main":
        return True
    told = await open_inside(host, NO_BUTTON)
    # Opening may have connected to Steam's page again.
    (host.LIVE.get("main") or main).told_no_button = told
    return told


async def no_place(host, place):
    """Steam's bar has a new shape: bar.js moved the button, or found nowhere to show it."""
    if place not in ("moved", "missing"):
        return
    steam = host.use("fy_platform")
    if steam:
        steam.get(host).failed("bar_place", "changed", "place_" + place)
    if place == "missing" and "no place" not in host.NOTED:
        host.NOTED.add("no place")
        host.spawn(keep_saying(host))


async def keep_saying(host):
    """The bar says it once, perhaps before Steam's main page is ready."""
    try:
        end = host.mono() + PATIENCE
        while not await say_no_button(host) and host.mono() < end:
            await asyncio.sleep(1)
    finally:
        host.NOTED.discard("no place")


async def leave_own_window(host):
    """Move Framey into Steam's page. Its own window is closed by the part that opened it."""
    controller = getattr(host, "panel_controller", None)
    if controller and controller.mode != "embedded":
        reply = await controller.request("embedded")
        if not reply.get("error"):
            await controller.apply_pending()
        return host.ui_name() == "main"
    await host.switch_panel_surface("main", {"open": True, "tab": None, "layout": "window"})
    return True


async def open_inside(host, reason):
    """Open Framey in Steam's own main page and say why. False while that page is not ready."""
    if host.ui_name() != "main" and not await leave_own_window(host):
        return False
    page = host.ui_sender()
    if not page or not getattr(page, "core", None):
        return False
    if not host.PANEL:
        await host.panel(True)
        await host.ui_panel_route("#home")
    notice = {"title": "Framey opened inside Steam", "body": reason}
    await host.notify_page("_core", "notice", notice)
    return True


async def launcher(host, anchor_x, **how):
    """What the button in Steam's bar does: Framey's own window, or else the panel in Steam."""
    controller = host.use("fy_panel")
    if controller:
        try:
            return await controller.get(host).toggle_launcher(anchor_x, **how)
        except Exception as e:
            host.log("Framey's own window failed:", str(e) or type(e).__name__)
    if host.PANEL and host.ui_name() == "main":
        await host.ui_panel_route(None)
        await host.panel(False)
        return None
    if await open_inside(host, NO_WINDOW):
        return None
    words = "Framey cannot open yet. Wait for Steam, then press again."
    await host.send(
        "bar", "window.FYBar&&FYBar.say&&FYBar.say(%s)" % json.dumps(host.spoken(words))
    )
    return {"error": words}
