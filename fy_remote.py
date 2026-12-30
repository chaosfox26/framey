"""Remote access: whether computers in the network can sign in to this headset, and turning that on.

Front door: METHODS for Framey's window. remote_state looks, remote_on turns it on after the
person's yes, remote_seen says that they read the news about it. Framey never turns it off: that is
Enable Developer Mode in Steam. Everything here works without administrator rights, and nothing
runs while nobody looks. Without host.SYSTEM, as in every test, it looks at nothing and starts nothing.
"""

import asyncio
import os

import fy_platform
import fy_store

WAIT = 20  # Seconds until the page is told that SteamOS's own program takes longer.
ASKING = 5  # Seconds for systemctl.
STANDS = {"active": True, "reloading": True}
STANDS.update(dict.fromkeys(("inactive", "failed", "activating", "deactivating"), False))
OTHER, STEAM = "other", "steam"  # Who turned it on, as far as Framey can tell.
_TURNING = {}  # By host: SteamOS's program while it works.

NOT_ON = "SteamOS did not turn remote access on. Nothing was changed. Try again after a restart."
NO_PROGRAM = "This version of SteamOS has no way for Framey to turn remote access on."
ASK_FIRST = "Say yes to the question first."


def _at(host, place):
    return host.SYSTEM / place.lstrip("/")


def _kept(host):
    return host.CONF.parent / "remote-access.json"


async def _runs(host):
    """What systemd says, or None. Only asked when its links do not tell."""
    try:
        program = await asyncio.create_subprocess_exec(
            _at(host, fy_platform.SYSTEMCTL),
            "is-active",
            os.path.basename(fy_platform.SSH_SERVICE),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError:
        return None
    try:
        said, _ = await asyncio.wait_for(program.communicate(), ASKING)
    except asyncio.TimeoutError:
        program.kill()
        return None
    return STANDS.get(said.decode(errors="replace").strip())


async def look(host):
    """ "on", "off", "later" (on again after a restart), "now" (on until a restart) or "unknown"."""
    if host.SYSTEM is None:
        return "unknown"
    starts, runs = (_at(host, x) for x in (fy_platform.SSH_STARTS, fy_platform.SSH_RUNS))
    if not starts.parent.is_dir() or not _at(host, fy_platform.SSH_SERVICE).is_file():
        return "unknown"
    try:
        running = [name for name in os.listdir(runs.parent) if name.startswith("invocation:")]
    except OSError:
        running = []
    starts, up = os.path.lexists(starts), runs.name in running
    if starts != up or not running:
        up = await _runs(host)
        if up is None:
            return "unknown"
    return {(1, 1): "on", (0, 0): "off", (1, 0): "later", (0, 1): "now"}[starts, up]


def _note(host, old, new):
    if new != old:
        try:
            fy_store.write_json_atomic(_kept(host), new)
        except OSError as error:
            host.log("the state of remote access is not saved:", error)


def _read(host):
    old = fy_store.read_json(_kept(host), {})
    return old if isinstance(old, dict) else {}


def _news(host, on, ours):
    """Who else turned it on since the last look, until that is read: OTHER, STEAM or "".

    The very first look is no news: whoever installed Framey with its App has it on. Steam's mark
    stays while Developer Mode is on, and then Steam does nothing more. So only a new mark names Steam.
    """
    old, mark = _read(host), _at(host, fy_platform.DEVELOPER_MODE).exists()
    news = ""
    if on and not ours and old.get("asked") is not True:
        if old.get("news") in (OTHER, STEAM):
            news = old["news"]
        elif old.get("on") is False:
            news = STEAM if mark and old.get("developer") is False else OTHER
    asked = not on and host in _TURNING
    _note(host, old, {"on": on, "news": news, "developer": mark, "asked": asked})
    return news


async def _state(host, ours=False):
    now, turning = await look(host), host in _TURNING
    news = "" if now == "unknown" else _news(host, now != "off", ours or turning)
    return {
        "state": "turning" if turning and now in ("off", "later") else now,
        "news": news,
        "can": host.SYSTEM is not None and os.access(_at(host, fy_platform.SSH_TURN_ON), os.X_OK),
    }


async def remote_state(host, _arg=None):
    return await _state(host)


async def _turn_on(host, program):
    """Wait for SteamOS's program to its end. It runs as administrator, so Framey could not stop it."""
    try:
        code = await program.wait()
    finally:
        _TURNING.pop(host, None)
    if (await _state(host, ours=True))["state"] == "off":
        host.log("remote access is still off; SteamOS's program ended with", code)


async def remote_on(host, arg=None):
    """Answers with the state, which is "turning" when SteamOS needs longer than WAIT."""
    if not isinstance(arg, dict) or arg.get("confirm") is not True:
        return {"error": ASK_FIRST, "code": "confirmation_required"}
    before = await _state(host)
    if before["state"] != "off":
        return before
    old = _read(host)
    _note(
        host, old, {**old, "asked": True}
    )  # Before the start, so that nobody else is named for it.
    try:
        program = await asyncio.create_subprocess_exec(
            _at(host, fy_platform.SSH_TURN_ON),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError as error:
        host.log("remote access:", error)
        await _state(host)  # Takes the note back.
        return {"error": NO_PROGRAM, "code": "no_program"}
    turning = _TURNING[host] = asyncio.ensure_future(_turn_on(host, program))
    await asyncio.wait((turning,), timeout=WAIT)
    reply = await _state(host)
    return {"error": NOT_ON, "code": "not_on"} if reply["state"] == "off" else reply


async def remote_seen(host, _arg=None):
    old = _read(host)
    if old.get("news"):
        _note(host, old, {**old, "news": ""})
    return {"ok": True}


METHODS = {"remote_state": remote_state, "remote_on": remote_on, "remote_seen": remote_seen}
