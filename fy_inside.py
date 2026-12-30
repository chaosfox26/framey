"""For makers: the switches that look inside Steam's pages. Valve's own menus, React's parts in the console, and React's
own tools, which fy_react_tools.py connects once a headset has shown that they may be offered.

Only in developer mode. fy-inside.js goes to a page when it is asked for, never before, and the page itself knows what is
on: Framey keeps nothing on disk. Both are off again when Steam's page loads again, when developer mode is turned off, and
when Framey ends.
"""

import asyncio
import weakref

import fy_platform
from fy_steam_page import Refused, ask

LOST = "Framey's file fy-inside.js is missing. Repair Framey to get it back."
NOT_THERE = "Steam's page is not connected now. Try again in a moment."
_on = (
    weakref.WeakSet()
)  # Each Framey that has something on, so that all others ask Steam nothing when they end.


def _window(host):
    """Finds the page that people see. The inspector shows its elements, but Steam's stores are not in it."""
    key = fy_platform.MAIN_OVERLAY
    return lambda pages: next(
        (page for page in pages if host.overlay_key(page.get("url", ""), key)), None
    )


def _pages(host):
    """Each switch, and how to find the page it works in."""
    return {"valve": fy_platform.shared_page, "react": _window(host)}


def _tools(host):
    part = host.use("fy_react_tools")
    return part if part and part.READY else None


async def _connect(host, tools, want, wrong):
    """React's own tools on, off, or as they are. Is there a connection now?"""
    failed = ""
    if want is True:
        failed = await tools.turn_on(host)
    elif want is False:
        await tools.turn_off(host)
    else:
        failed = tools.unsaid(host)
    if failed:
        wrong.append(failed)
    return await tools.is_on(host)


async def _page(host, name, find, source, wants):
    """What this page says of its own switch, or None."""
    want = {name: wants[name]} if name in wants else {}
    try:
        return await ask(host, "(%s)(CONFIG)" % source, want, find)
    except Refused:
        return None


async def _tell(host, wants):
    source = host.js("fy-inside.js").strip().rstrip(";")
    if not source:
        return {"error": LOST}
    found, wrong, tools = {}, [], _tools(host)
    if any(wants.values()):
        _on.add(host)  # Before anything is on: Framey may be asked to end in the middle of it.
    pages = _pages(host)

    async def connect():
        if tools:
            found["tools"] = await _connect(host, tools, wants.get("tools"), wrong)

    if wants.get("tools") is True:  # First, because Steam's page loads again.
        await connect()
        tools = None
    # At the same time, so that a page that stands still does not use up what Framey has left when it ends.
    _, *said = await asyncio.gather(
        connect(), *(_page(host, *page, source, wants) for page in pages.items())
    )
    for name, now in zip(pages, said, strict=True):
        if now is None:
            wrong.append(NOT_THERE)
            continue
        found[name] = now.get(name) is True
        if now.get("missing"):
            wrong.append(str(now["missing"])[:200])
    if any(found.values()):
        _on.add(host)
    return {**found, "error": wrong[0]} if wrong else found


async def end(host, left_over=False):
    """Turn them off, if one is on. `left_over`: also what an earlier Framey left on when it was ended by force."""
    if host in _on or left_over:
        told = await _tell(host, dict.fromkeys((*_pages(host), "tools"), False))
        # Otherwise a page did not hear it, and Framey asks again when it ends.
        if "error" not in told:
            _on.discard(host)


async def _asked(host, wants):
    if not host.dev_on():
        return {"error": "Developer mode is off", "code": "dev_off"}
    return await _tell(host, wants)


async def look(host, arg=None):
    return await _asked(host, {})


async def change(host, arg):
    arg = arg if isinstance(arg, dict) else {}
    return await _asked(host, {name: on for name, on in arg.items() if type(on) is bool})


METHODS = {"inside_look": look, "inside_set": change}
