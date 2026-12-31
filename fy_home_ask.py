"""What a plugin's plugin.json asks for at home, and the question to the person about it.

    home_ask, home_search, home_look   what the window shows: who asks, what is there, what was chosen
    home_answer                        the person pressed Allow. Counts once, only for the newest question
    home_list, home_forget             what a plugin may use, and taking it back
    home_state                         all that the plugin itself may ask

Only Framey's own window can ask the first six: see SCOPED in fy_access.
"""

import asyncio
import os
import re
import time

import fy_devices
import fy_home_net
import fy_home_search
import fy_plugins

EACH = fy_devices.EACH
FRESH = 300.0  # Seconds in which a question can be answered.
LOOK = 15.0  # Seconds for a look, its name and addresses together.
SERVICE = re.compile(r"_[a-z0-9-]{1,15}\._(?:tcp|udp)")


def words(value, most):
    return " ".join(value.split())[:most] if isinstance(value, str) and value.isprintable() else ""


def declared(meta):
    """{key: what it says} for the devices in plugin.json. One that is not as it should be is left out."""
    asked = meta.get("home") if isinstance(meta, dict) else None
    out = {}
    for key, says in asked.items() if isinstance(asked, dict) else ():
        if not (fy_devices.KEY.fullmatch(key) and isinstance(says, dict) and len(out) < EACH):
            continue
        scheme = says.get("scheme", "http")
        scheme = scheme if isinstance(scheme, str) else ""
        port = says.get("port", 443 if scheme == "https" else 80)
        label, why = words(says.get("label"), 40), words(says.get("why"), 60)
        service = says.get("service")
        if fy_devices.place_ok(scheme, "0.0.0.0", port) and label:
            known = isinstance(service, str) and SERVICE.fullmatch(service)
            out[key] = {
                "label": label,
                "why": why,
                "scheme": scheme,
                "port": port,
                "service": service if known else None,
            }
    return out


def error(code):
    return {"error": SAID.get(code) or fy_devices.SAID[code], "code": code}


SAID = {
    "home_not_asked": "This plugin does not ask for such a device",
    "home_old": "This question is out of date. Choose the device again",
    "home_slow": "The device did not answer in time",
}


def told(function):
    """Every refusal reaches the window as words, never as a fault."""

    async def run(host, arg):
        a = arg if isinstance(arg, dict) else {}
        try:
            return await function(host, a)
        except fy_devices.Refused as e:
            return error(e.code)

    return run


def asked(host, a):
    """(plugin.json, what it says about this device), or (None, None)."""
    pid, key = a.get("id"), a.get("key")
    if not (
        isinstance(pid, str) and isinstance(key, str) and host.ok_id(pid) and host.enabled(pid)
    ):
        return None, None
    meta = host.manifest(host.PLUGINS / pid)
    return meta, declared(meta).get(key)


def beginning(home):
    try:
        return home.beginning()
    except fy_home_net.Unknown:
        return ""


@told
async def ask(host, a):
    meta, says = asked(host, a)
    if not says:
        return error("home_not_asked")
    devices = fy_devices.of(host)
    has = {x["key"]: x["name"] for x in devices.listed(a["id"])}
    return {
        "plugin": words(fy_plugins.trusted_name(host, meta), 60)
        or words(meta["name"], 60)
        or a["id"],
        "label": says["label"],
        "why": says["why"],
        "state": devices.state(a["id"], a["key"]),
        "name": has.get(a["key"], ""),
        "begins": beginning(devices.home),
    }


@told
async def search(host, a):
    """One at a time. It ends when the person leaves its page or chooses something (`stop`), and in
    fy_surface.panel when Framey closes."""
    stop_search(host)
    _, says = asked(host, a)
    if not says:
        return error("home_not_asked")
    if a.get("stop") is True:
        return {"devices": [], "searched": False}
    work = fy_home_search.search(fy_devices.of(host).home, says["service"])
    host.home_searching = searching = asyncio.create_task(work)
    try:
        await asyncio.wait({searching})
    finally:
        searching.cancel()
    if searching.cancelled():
        return error("home_old")
    found = searching.result()
    return {"devices": found or [], "searched": found is not None}


def stop_search(host):
    searching = getattr(host, "home_searching", None)
    if searching:
        searching.cancel()
        host.home_searching = None


def _target(at, says):
    """What was typed or found, with a port of its own or the plugin's."""
    if not isinstance(at, str):
        raise fy_devices.Refused("home_closed")
    place, colon, port = at.partition(":")
    if colon and not (port.isascii() and port.isdecimal() and len(port) < 6):
        raise fy_devices.Refused("home_closed")
    return place, int(port) if colon else says["port"]


@told
async def look(host, a):
    _, says = asked(host, a)
    if not says:
        return error("home_not_asked")
    stop_search(host)
    host.home_question, turn = None, object()
    host.home_look = turn
    place, port = _target(a.get("at"), says)
    devices, loop = fy_devices.of(host), asyncio.get_running_loop()
    shown = a.get("address") if isinstance(a.get("address"), str) else None
    until = time.monotonic() + LOOK

    def left():
        return until - time.monotonic() if host.home_look is turn else 0

    def see():
        try:
            found = devices.look(says["scheme"], place, port, left)
            if shown in (None, found.address):
                return found
        except fy_devices.Refused:
            if shown in (None, place):
                raise
        # A name can lead nowhere, or to another device than the line that the person pressed: any device may announce
        # any name. What they saw was the address, so that is meant, and the name is not kept.
        return devices.look(says["scheme"], shown, port, left)

    try:
        found = await asyncio.wait_for(loop.run_in_executor(None, see), LOOK)
    except asyncio.TimeoutError:
        return error("home_slow")
    except fy_devices.Refused:
        if host.home_look is turn:
            raise
    if host.home_look is not turn:  # Somebody chose another one meanwhile, or closed Framey.
        return error("home_old")
    name, ticket = words(a.get("name"), 40) or found.host, os.urandom(16).hex()
    host.home_question = (ticket, a["id"], a["key"], name, found, time.monotonic())
    return {
        "ticket": ticket,
        "name": name,
        "address": found.address,
        "port": found.port,
        "encrypted": found.scheme == "https",
        "own_certificate": found.certificate is not None,
        "router": found.router is True,
        "sure": found.sure,
    }


@told
async def answer(host, a):
    question, host.home_question = getattr(host, "home_question", None), None
    if not question or not asked(host, a)[1]:
        return error("home_old")
    ticket, pid, key, name, found, at = question
    given = a.get("ticket"), a.get("id"), a.get("key")
    if given != (ticket, pid, key) or time.monotonic() - at > FRESH:
        return error("home_old")
    fy_devices.of(host).choose(pid, key, name, found, a.get("strict") is True)
    return {"ok": True, "name": name}


@told
async def listed(host, a):
    pid = a.get("id")
    if not isinstance(pid, str) or not host.ok_id(pid):
        return {"devices": []}
    says = declared(host.manifest(host.PLUGINS / pid))
    return {
        "devices": [
            {
                "key": x["key"],
                "name": x["name"],
                "address": x["address"],
                "label": says[x["key"]]["label"] if x["key"] in says else "",
            }
            for x in fy_devices.of(host).listed(pid)
        ]
    }


@told
async def forget(host, a):
    fy_devices.of(host).forget(str(a.get("id")), str(a.get("key")))
    return {"ok": True}


@told
async def state(host, a):
    """For the plugin itself. fy_access has put its own id into `pid`."""
    if not asked(host, {**a, "id": a.get("pid")})[1]:
        return {"state": "not_allowed"}
    return {"state": fy_devices.of(host).state(a["pid"], a["key"])}


METHODS = {
    "home_ask": ask,
    "home_search": search,
    "home_look": look,
    "home_answer": answer,
    "home_list": listed,
    "home_forget": forget,
    "home_state": state,
}
