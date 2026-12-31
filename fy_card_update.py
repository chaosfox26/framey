"""Lets the card about an error in Steam mend the plugin it names, by that plugin's ordinary update.

It has no way of its own to update anything: fy_updates and the Stores look, check, download and put back, as for a press in
Framey's window. This part decides whether the card may offer it, and turns the plugin on again only when it went well.

Front door, all for fy_steam_error: broke notes which version was there when Steam's page broke, known and find say which
newer one may be offered, and bring puts it in place of a plugin that is off. begin and ended frame that work with a note in
the settings, one for each plugin, so that a Framey that starts after an end in the middle finds them with unfinished and
settles each with go_on. A person's own press on the plugin's switch takes its note away (switch in fy_calls), and then
nothing here turns that plugin on or off any more.
"""

import asyncio
import dataclasses
import json
import os

from fy_update_base import frozen_in, parse_version, valid_id
from fy_update_batch import SKIPPED
from fy_update_sources import REFUSED, Sources
from fy_update_words import FROZEN, UpdateError

FILE = "broke-steam.json"
MARK = 7  # So many letters of a commit or fingerprint. The daily look keeps as many.
KEPT = 8  # Versions remembered for each plugin.
FRESH = 600  # Seconds that what was found counts, so that errors that come and go do not ask GitHub each time.
PATIENCE = 90  # Seconds to wait for another check or update.
NOTE = "card_update"  # In settings.json, beside the list of plugins that are off: whoever has one of them has both.
# The same version would be refused again.
FOR_GOOD = REFUSED.union(
    SKIPPED, "administrator protected wrong_plugin downgrade not_comparable".split()
) - {"changed"}
LETTERS = 20  # Of a version. A longer one would make the button too wide.
ON = "%s was updated and is on again."
ON_AT = "%s was updated to %s and is on again."
NOT_UPDATED = "%s stays off, because it could not be updated: %s"
NOT_NEWER = "There is no newer version after all."
READ_FIRST = "%s stays off. Look at its new version in the Store first: %s"
NOT_STARTED = "%s stays off, because its new version does not start."
ASKS = "%s was updated and stays off for now: %s"
NOT_ON = "%s was updated, but could not be turned on: %s"
BY_HAND = "%s stays off, because it was turned off in Framey meanwhile."
IS_ON = "%s is on, but could not be updated: %s"
TOO_MANY = "Open Framey first. It has something to say about other plugins that are off."
WAS_OFF = "It was turned off because of an error in Steam."
CUT_OFF = (
    "It was turned off because of an error in Steam, and Framey ended before its update was done."
)


@dataclasses.dataclass(frozen=True)
class Offer:
    """A newer version that the card may bring."""

    mark: str
    version: str = ""  # Its number, or "" while nobody has looked.


@dataclasses.dataclass(frozen=True)
class Ended:
    """How it ended, in words for the card."""

    on: bool
    text: str
    again: bool = False  # The same press may help later.


class State:
    def __init__(self):
        self.broken: dict | None = None  # None: not read.
        self.found = {}  # {plugin: (when, the version that was there, the Offer or None)}


def state(host):
    host.CARD_UPDATE = getattr(host, "CARD_UPDATE", None) or State()
    return host.CARD_UPDATE


# ---------- which versions broke Steam ----------


def here(host, pid):
    """The mark of the version that is installed, or "" for one that somebody put there by hand."""
    receipt = came_from(host, pid) or {}
    return (host.installed(pid) or receipt.get("hash", ""))[:MARK]


def came_from(host, pid):
    return Sources(host, host.upd().record).came_from(pid)


def broken(host):
    """{plugin: the marks of its versions that were there when Steam's page broke}"""
    s = state(host)
    if s.broken is None:
        try:
            saved = json.loads(host.read(host.CONF.parent / FILE, 65536))
        except (OSError, ValueError, RecursionError):
            saved = {}
        s.broken = {
            pid: marks[-KEPT:]
            for pid, marks in (saved.items() if isinstance(saved, dict) else ())
            if valid_id(pid) and isinstance(marks, list) and all(isinstance(x, str) for x in marks)
        }
    return s.broken


def broke(host, pid):
    """The card names this plugin. The version it has now is never offered for it again, also not after a restart: whoever
    went back to an older one would be sent round in a circle."""
    mark, known_ones = here(host, pid), broken(host)
    if not mark or mark in known_ones.get(pid, ()):
        return
    those = {**known_ones, pid: [*known_ones.get(pid, ()), mark][-KEPT:]}
    state(host).broken = {k: v for k, v in those.items() if os.path.lexists(host.plugin_dir(k))}
    try:
        host.use("fy_store").write_json_atomic(host.CONF.parent / FILE, state(host).broken)
    except Exception as e:  # It is still known in memory.
        host.log(FILE, "could not be saved:", str(e) or type(e).__name__)


# ---------- what may be offered ----------


def as_if_on(host, pid):
    """The settings, but this plugin is on. That the card has turned it off is no reason to offer nothing."""
    settings = host.settings()
    return {**settings, "disabled": [x for x in settings["disabled"] if x != pid]}


def left_alone(host, m):
    """Would the ordinary "Update all" leave this plugin as it is?"""
    pid, batch = m["id"], host.upd().batch
    from_store = bool(came_from(host, pid))
    return bool(batch.skip_reason(m, host.real(pid), as_if_on(host, pid), from_store))


def allowed(host, pid, offer):
    return offer if offer and offer.mark not in broken(host).get(pid, ()) else None


def _found(host, pid):
    """What was found a moment ago for the version that is there, as a list of one, or an empty one."""
    when, there, offer = state(host).found.get(pid, (0, None, None))
    return [offer] if there == here(host, pid) and host.mono() - when < FRESH else []


def known(host, pid):
    """The Offer that is known without asking anybody now, or None."""
    m = host.manifest(host.plugin_dir(pid))
    if not host.upd() or not m or left_alone(host, m):
        return None
    if found := _found(host, pid):
        return allowed(host, pid, found[0])
    settings = as_if_on(host, pid)
    if pid not in host.upd().record.waiting(settings)[0]:
        return None
    return allowed(host, pid, Offer(settings["updates"]["plugins"][pid]["latest"]))


async def find(host, pid):
    """Look for a newer version now: the Offer, or None when there is none. It raises when nobody can tell, such as without
    a network. Whoever turned the daily look off is not looked up behind their back either."""
    m, updates = host.manifest(host.plugin_dir(pid)), host.upd()
    if not updates or not m or updates.ctx.pref("autocheck") is not True:
        return known(host, pid)
    if left_alone(host, m):
        return None
    if not (found := _found(host, pid)):
        there, receipt = here(host, pid), came_from(host, pid)
        found = [await (_in_store(host, m, receipt) if receipt else _on_github(host, m))]
        state(host).found[pid] = (host.mono(), there, found[0])
    return allowed(host, pid, found[0])


async def _on_github(host, m):
    updates, pid = host.upd(), m["id"]
    seen = await asyncio.to_thread(updates.releases.probe, m)
    before = host.settings()["updates"]["plugins"].get(pid)
    if updates.record.judged(m, seen, before)["state"] != "update":
        return None
    # Only the plan reads whether it fits this Framey and this headset. A whole plan would leave out a plugin that is off.
    row = {"from": m.get("version", ""), "to": "", "eligible": False, "reason": ""}
    await updates.batch.plan_row(m, row)
    return Offer(seen["latest"], _new_number(seen["version"], m)) if row["eligible"] else None


async def _in_store(host, m, receipt):
    pid, news, catalog = m["id"], host.use("fy_update_news"), host.use("fy_catalog")
    seen = (await news.from_store(host, [m])).get(pid)
    if not seen:
        raise LookupError("the Store did not answer")
    if seen["state"] != "update":
        return None
    decky = "hash" in receipt
    which = {"id": pid, **receipt["list"]}
    entry = (await catalog.METHODS["catalog_details"](host, which)).get("entry") or {}
    number = entry["versions"][0]["name"] if decky and entry else entry.get("version")
    return Offer(seen["latest"], _new_number(number, m))


def _number(version):
    return version if parse_version(version) and len(version) <= LETTERS else ""


def _new_number(version, m):
    """The same number again would read as if the version that broke Steam were offered."""
    return "" if version == m.get("version") else _number(version)


# ---------- the update ----------


async def _in_turn(host, work):
    """Other checks and updates are waited for, not reported as busy."""
    end = host.mono() + PATIENCE
    while True:
        try:
            reply = await work()
        except UpdateError as e:
            reply = {"error": e.message, "code": e.code}
        if not (reply.get("busy") or reply.get("code") == "busy") or host.mono() >= end:
            return reply
        await asyncio.sleep(0.5)


async def _updated(host, pid):
    """By the Store it came from, or from its project on GitHub."""
    sources = Sources(host, host.upd().record)
    receipt = sources.came_from(pid)
    if receipt:
        if pid in frozen_in(host.settings()):  # The way over GitHub asks this itself.
            return {"error": FROZEN, "code": "frozen"}
        return await _in_turn(host, lambda: sources.newest(pid, receipt))
    return await _in_turn(host, lambda: host.core("update", pid))


async def bring(host, pid, name):
    """Update this plugin, which is off, and turn it on again if that went well. Returns Ended."""
    reply = await _updated(host, pid)
    stays, why, again, version = "", "", False, reply.get("to") or reply.get("version")
    well = "ok" in reply or reply.get("state") == "ok"
    if not well and _arrived(host, pid, broken(host).get(pid, ())):  # Another update was quicker.
        version = _version(host, pid)
    elif reply.get("error"):
        stays, why, again = NOT_UPDATED, reply["error"], reply.get("code") not in FOR_GOOD
        if not again:
            state(host).found[pid] = (host.mono(), here(host, pid), None)
    elif reply.get("state") in ("ask", "skipped"):
        stays, why = READ_FIRST, reply["reason"]
    elif reply.get("current") or reply.get("state") == "current":
        stays, why = NOT_UPDATED, NOT_NEWER
    if not stays:
        return await _on_again(host, pid, name, version)
    if pid in notes(host) or pid in host.settings()["disabled"]:
        return Ended(False, stays % (name, why), again)
    return Ended(True, IS_ON % (name, why))


def _version(host, pid):
    return (host.manifest(host.plugin_dir(pid)) or {}).get("version")


def _arrived(host, pid, was):
    """Is there a version now that is none of these?"""
    return here(host, pid) not in ("", *was)


async def _switch(host, method, pid):
    """As a person's press, but nothing happens once somebody has pressed meanwhile: see switch in fy_calls."""
    return await _in_turn(host, lambda: host.core(method, {"id": pid, "card": True}))


async def _on_again(host, pid, name, version):
    reply = await _switch(host, "enable", pid)
    # A plugin inside Steam that wants more than before is off until the person has answered.
    if reply.get("ask"):
        return Ended(False, ASKS % (name, reply["error"]))
    if pid in notes(host):
        if not host.enabled(pid):
            return Ended(False, NOT_ON % (name, reply.get("error", "")))
        # While it was off, the update could not see whether its program starts.
        if await host.backend_check(pid):
            await _switch(host, "disable", pid)
            if pid in unfinished(host):
                return Ended(False, NOT_STARTED % name)
    if pid in host.settings()["disabled"]:
        return Ended(False, BY_HAND % name)
    number = _number(version)
    return Ended(True, ON_AT % (name, number) if number else ON % name)


# ---------- when Framey ends in the middle ----------


def notes(host):
    """{plugin: its note}: every one that is off because of the card, until somebody has read why or used its switch.
    "was" are its versions that broke Steam. Once the update is over, "why" says why it is still off, and "at" which version
    was there then."""
    found = host.settings().get(NOTE)
    return found if isinstance(found, dict) else {}


def _write(host, those):
    host.save({**host.settings(), NOTE: those})


def _keep(host, those):
    try:
        _write(host, those)
    except Exception as e:  # The next start finds the plugin turned on, or says why it is off.
        host.log("the end of an update could not be saved:", str(e) or type(e).__name__)


def begin(host, pid, name):
    """Before the plugin is turned off. It raises when nothing can be saved: then turning off would fail as well."""
    _write(host, {**notes(host), pid: {"name": name, "was": broken(host).get(pid, [])}})
    if pid not in notes(host):  # fy_state keeps only so many.
        raise RuntimeError(TOO_MANY)


def ended(host, pid):
    """It is on again, or somebody has read why not, so nothing is left to say. It never raises."""
    those = notes(host)
    if those.pop(pid, None):
        _keep(host, those)


def stays_off(host, pid, why):
    """The update is over. Once is enough: the next start only says why. It never raises."""
    those = notes(host)
    note = {**those.get(pid, {}), "why": why, "at": here(host, pid)}
    if pid in those and those[pid] != note:
        _keep(host, {**those, pid: note})


def changed_since(host, pid, note):
    """Did another update bring another version after this one was over?"""
    return bool(note.get("why")) and note["at"] != here(host, pid)


def unfinished(host, starts=False):
    """The notes of plugins that are off and still there. Only a Framey that starts throws the others away: later, one of a
    plugin that is on may belong to the update that runs."""
    those, off = notes(host), host.settings()["disabled"]
    left = {
        pid: note
        for pid, note in those.items()
        if pid in off and os.path.lexists(host.plugin_dir(pid))
    }
    if starts and left != those:
        _keep(host, left)
    return left


async def go_on(host, pid, note):
    """The new version is in place: turn it on, as the card would have done. Otherwise it stays off. Returns Ended."""
    if note.get("why") and not changed_since(host, pid, note):
        return Ended(False, note["why"])
    if _arrived(host, pid, note["was"]):
        return await _on_again(host, pid, note["name"], _version(host, pid))
    # After a finished update another version is here: somebody went back to the one before.
    return Ended(False, WAS_OFF if note.get("why") else CUT_OFF)
