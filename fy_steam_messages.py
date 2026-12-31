"""Shows a plugin's message as one of Steam's own, so it is seen while Framey is closed.

Front door: METHODS for the plugin's page, `hostcall` for its Python, `asked` for the plugin list.
The person can turn it off for each plugin; that choice is kept by fy_state.py. Steam's own
settings for messages still apply, so an accepted message is not always a visible one.
"""

import itertools
import time
import weakref

import fy_platform
import fy_plugins
from fy_steam_page import Allowance, Refused, ask

TITLE_MAX, BODY_MAX = 80, 200
NAME_MAX = 40
SIGNED = " (Framey plugin)"
JOINERS = "\u200c\u200d"  # Invisible, and needed inside many emoji and Persian words.
SHOWN_MS = 5000
EACH = [(3, 60), (20, 3600)]
TOTAL = [(6, 60)]

_states = weakref.WeakKeyDictionary()
_numbers = itertools.count(1)

# Without fnTray Steam keeps no copy in its list. Without bCritical the person's own settings
# decide. "read" keeps a click from telling Steam's servers about a message they do not know.
SHOW = """(async () => {
  const message = CONFIG;
  if (location.origin !== '@PAGE_ORIGIN@') return {ok: false, code: 'steam_unavailable'};
  const store = window.@MESSAGE_STORE@;
  if (!store || typeof store.@SHOW_MESSAGE@ !== 'function') return {ok: false, code: 'messages_gone'};
  const item = {notification_type: message.type, notification_id: message.id, read: true, viewed: 0,
                timestamp: message.at, body_data: JSON.stringify(message.words)};
  await store.@SHOW_MESSAGE@(
    {showToast: true, eFeature: 0, toastDurationMS: message.shown},
    {notificationID: message.number, rtCreated: message.at, eType: message.kind, eSource: 1,
     nToastDurationMS: message.shown, bNewIndicator: false,
     data: {type: message.type, timestamp: message.at, rgunread: [], rgread: [], rollup_count: 1, item}},
    0);
  return {ok: true};
})()"""


class _State:
    def __init__(self):
        self.allowance, self.asked = Allowance(EACH, TOTAL), set()


def asked(host, pid):
    """True once this plugin has asked for a message since Framey started."""
    return host in _states and pid in _states[host].asked


def _plain(value, name, most):
    """One line of ordinary text. Steam reads a leading # as the name of one of its own texts."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise Refused("invalid_arguments", name + " must be text")
    kept = (c if c.isprintable() or c in JOINERS else " " for c in value[: most * 4])
    line = " ".join("".join(kept).split())
    if not line.strip(JOINERS + " "):
        return ""
    return ("\u2060" if line.startswith("#") else "") + line[:most]


def _words(host, pid, arg):
    title = _plain(arg.get("title"), "title", TITLE_MAX)
    body = _plain(arg.get("body"), "body", BODY_MAX)
    if not title and not body:
        raise Refused("invalid_arguments", "A message needs a title or a body")
    names = [fy_plugins.shown_name(host, m) for m in host.manifests() if m.get("id") == pid]
    name = _plain(names[0] if names and isinstance(names[0], str) else "", "name", NAME_MAX) or pid
    between = " " if title.endswith((".", "!", "?", ":")) else ": "
    # The name is free text, so "Steam" is possible: Framey's own words say where a message is from.
    return {
        "display_name": name + SIGNED,
        "body": between.join(part for part in (title, body) if part),
    }


async def send(host, pid, arg):
    """{"requested": True} once Steam has taken the message. Raises Refused."""
    if not isinstance(pid, str) or not host.enabled(pid):
        raise Refused("not_allowed", "This plugin cannot show messages right now")
    words = _words(host, pid, arg if isinstance(arg, dict) else {})
    state = _states.setdefault(host, _State())
    state.asked.add(pid)
    if pid in (host.settings().get("modules") or {}).get("quiet", ()):
        raise Refused("turned_off", "Messages from this plugin are turned off in Framey")
    number = next(_numbers)
    message = {
        "words": words,
        "id": "framey-%d" % number,
        "number": 1_000_000_000 + number,  # Far from the numbers that Steam gives its own.
        "at": int(time.time()),
        "kind": fy_platform.MESSAGE_KIND,
        "type": fy_platform.MESSAGE_TYPE,
        "shown": SHOWN_MS,
    }
    state.allowance.begin(pid)
    try:
        answer = await ask(host, SHOW, message)
    finally:
        state.allowance.end(pid)
    record = fy_platform.get(host)
    if answer["ok"] is True:
        record.worked("messages")
        return {"requested": True}
    if answer.get("code") == "messages_gone":
        record.failed("messages", "missing", "messages_gone")
        raise Refused("messages_gone", "This version of Steam does not take messages from Framey")
    raise Refused("steam_unavailable", "Steam cannot be asked right now")


async def hostcall(host, pid, arg):
    return await send(host, pid, arg)


async def _notify(host, arg=None):
    a = arg if isinstance(arg, dict) else {}
    try:
        return await send(host, a.get("pid"), a)
    except Refused as refused:
        return refused.reply()


METHODS = {"steam_notify": _notify}
