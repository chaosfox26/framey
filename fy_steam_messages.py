"""Shows a plugin's message as one of Steam's own, so it is seen while Framey is closed.

Front door: METHODS for the plugin's page, `hostcall` for its Python, `asked` for the plugin list, and `again` and `take_out`
for fy_message_box.py, which remembers messages and knows what a press on one means. Without that part a message arrives all
the same. The person can turn messages off for each plugin; that choice is kept by fy_state.py. Steam's own settings for
messages still apply, so an accepted message is not always a visible one.
"""

import asyncio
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
# As long as Steam shows its own, and the longest that a plugin can have.
SHOWN_MS, SHOWN_MOST = 5000, 15000
SOUNDS = range(1, 64)  # Steam's sounds have numbers. It plays none for one that it does not know.
EACH = [(3, 60), (20, 3600)]
TOTAL = [(6, 60)]
LATER = ". Framey keeps the message and puts it into Steam's list when Steam is back"
LISTED = 5  # So many of one plugin stand in Steam's list, the newest ones.

_states = weakref.WeakKeyDictionary()
# Steam knows a message by its number, also after Framey has restarted. So these never begin at the same one again.
_numbers = itertools.count(int(time.time()) % 900_000_000)

# Without bCritical the person's own settings decide. "read" keeps a press from telling Steam's servers about a message
# they do not know. Steam looks at it in that very moment, and never otherwise: so that is how Framey hears of the press.
# It is passed on by the call that Framey's button in the bar has, so nothing here waits or asks again and again.
SHOW = """(async () => {
  const asked = CONFIG;
  if (location.origin !== '@PAGE_ORIGIN@') return {ok: false, code: 'steam_unavailable'};
  const store = window.@MESSAGE_STORE@;
  if (!store || typeof store.@SHOW_MESSAGE@ !== 'function') return {ok: false, code: 'messages_gone'};
  const attempt = work => { try { return work(); } catch {} };
  const PRESS = /^(click|(pointer|mouse|touch|key)(down|up|end)|vgp_on(ok|action|buttondown|buttonup))$/;
  const tell = message => {
    const root = attempt(() => window.@WINDOWS_ROOT@.@WINDOWS@), main = root && (root.@VR_WINDOW@ || root.@FLAT_WINDOW@);
    for (const name of ['@BAR_WINDOW@', '@MAIN_BROWSER@']) {
      const {fyCall} = attempt(() => main[name]) || {};
      if (typeof fyCall !== 'function') continue;
      return void fyCall(JSON.stringify({id: 0, plugin: '_core', method: 'toggle', arg: message}));
    }
  };
  /* Steam makes a copy of every plain object that it shows. One of a kind of its own it keeps, and what is below with it. */
  class Message {}
  const make = it => {
    const item = Object.assign(new Message(), {notification_type: it.type, notification_id: it.id, viewed: 0,
                                               timestamp: it.at, body_data: JSON.stringify(it.words)});
    let last;  // One press is one event, however often Steam looks during it.
    Object.defineProperty(item, it.pressed, {enumerable: true, get() {
      const press = window.event;
      if (it.key && press && press !== last && PRESS.test(press.type)) attempt(() => tell({message: it.key, plugin: it.plugin}));
      last = press;
      return true;
    }});
    const message = Object.assign(new Message(), {notificationID: it.number, rtCreated: it.at, eType: it.kind, eSource: 1,
      nToastDurationMS: it.shown, bNewIndicator: true, frameysPlugin: it.plugin, frameysSound: it.sound,
      data: {type: it.type, timestamp: it.at, rgunread: [], rgread: [], rollup_count: 1, item}});
    let seen;
    Object.defineProperty(message, '@MESSAGE_SEEN@', {enumerable: true, get: () => seen, set(at) {
      if (it.key && !seen) attempt(() => tell({message: it.key, seen: true}));
      seen = at;
    }});
    return message;
  };
  /* The newest stands first. Of one plugin only a few stay, so that it cannot push away what others have said. */
  const intoList = (message, list) => {
    const first = group => group?.notifications?.[0] || {};
    list.filter(group => first(group).frameysPlugin === message.frameysPlugin).slice(asked.listed - 1)
      .forEach(old => list.splice(list.indexOf(old), 1));
    const at = list.findIndex(group => !(first(group).rtCreated > message.rtCreated));
    list.splice(at < 0 ? list.length : at, 0, {eType: message.eType, notifications: [message]});
  };
  /* Steam looks up the sound by the kind of a message. So where one wants another sound or none, that kind asks the
     message first; for all others the answer stays what it was. */
  const listen = it => {
    const kind = attempt(() => store.@MESSAGE_KINDS@()[it.kind]);
    if (!kind || kind.frameysSounds) return;
    const usual = kind[it.sounds];
    kind[it.sounds] = (how, message) => message?.frameysSound ?? (typeof usual === 'function' ? usual(how, message) : usual);
    kind.frameysSounds = true;
  };
  const show = async it => {
    if (typeof it.sound === 'number') attempt(() => listen(it));
    await store.@SHOW_MESSAGE@({showToast: it.popup, eFeature: 0, toastDurationMS: it.shown, @INTO_LIST@: intoList}, make(it), 0);
  };
  if (!asked.again) {
    await show(asked);
    return {ok: true};
  }
  const list = attempt(() => store.@MESSAGE_LIST@()[0]);
  if (!Array.isArray(list)) return {ok: false, code: 'no_list'};
  const there = new Set(list.flatMap(group => group.notifications || []).map(it => it.notificationID));
  for (const it of asked.again) if (!there.has(it.number)) await show(it);
  return {ok: true};
})()"""


# The list of a removed plugin's messages, taken out by Steam's own way, so that the list on the screen follows.
TAKE_OUT = """(() => {
  const store = location.origin === '@PAGE_ORIGIN@' && window.@MESSAGE_STORE@;
  if (!store || !store.@TAKE_FROM_LIST@ || !store.@MESSAGE_LIST@) return {ok: false};
  const theirs = group => group?.notifications?.[0]?.frameysPlugin === CONFIG.plugin;
  store.@MESSAGE_LIST@()[0].filter(theirs).forEach(group => store.@TAKE_FROM_LIST@(group));
  return {ok: true};
})()"""


class _State:
    def __init__(self):
        self.allowance, self.asked = Allowance(EACH, TOTAL), set()


def asked(host, pid):
    """True once this plugin has asked for a message since Framey started."""
    return host in _states and pid in _states[host].asked


def turned_off(host, pid):
    return pid in (host.settings().get("modules") or {}).get("quiet", ())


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


def _how(arg):
    """How it comes: with a pop-up or only into the list, with which sound, for how long."""
    popup, sound, shown = (arg.get(name) for name in ("popup", "sound", "duration"))
    if popup not in (None, True, False):
        raise Refused("invalid_arguments", "popup must be true or false")
    if isinstance(sound, bool):
        sound = None if sound else 0
    elif sound is not None and not (type(sound) is int and sound in SOUNDS):
        raise Refused("invalid_arguments", "sound must be true, false or the number of a sound")
    if shown is None:
        shown = SHOWN_MS
    elif type(shown) not in (int, float) or not shown > 0:
        raise Refused("invalid_arguments", "duration must be a number of milliseconds")
    how = {"popup": popup is not False, "shown": int(min(max(shown, 1000), SHOWN_MOST))}
    return how if sound is None else {**how, "sound": sound}


async def _image(host, pid, name):
    """The picture that a message shows: the file that its plugin names, a picture that its page has painted, or its own
    icon. What is no small picture is left out, because the words matter more. Never an address."""
    pictures = host.use("fy_pictures")
    if not pictures:
        return ""
    if name:
        try:
            return await asyncio.to_thread(pictures.for_message, host.plugin_dir(pid), name)
        except ValueError as error:
            shown = "its painted picture" if name.startswith("data:") else name[:100]
            host.log("plugin", pid, "message without", shown + ":", str(error))
    return (await pictures.picture(host, {"plugin": pid})).get("url", "")


def _for_steam(pid, number, at, words, **how):
    return {
        "words": words,
        "id": "framey-%d" % number,
        "number": 1_000_000_000 + number,  # Far from the numbers that Steam gives its own.
        "at": at,
        "plugin": pid,
        "kind": fy_platform.MESSAGE_KIND,
        "type": fy_platform.MESSAGE_TYPE,
        "pressed": fy_platform.MESSAGE_PRESSED,
        "sounds": fy_platform.MESSAGE_SOUND,
        "listed": LISTED,
        **how,
    }


async def _with_image(host, pid, words, name):
    try:
        image = await _image(host, pid, name)
    except Exception as error:  # A part of Framey that is broken takes no words away.
        host.log("plugin", pid, "message without a picture:", type(error).__name__)
        image = ""
    return {**words, "image": image} if image else words


async def _wait_for_steam(host, box, kept):
    if box:
        await box.keep(host, kept, box.WAITS)


async def send(host, pid, arg):
    """{"requested": True} once Steam has taken the message. Raises Refused."""
    if not isinstance(pid, str) or not host.enabled(pid):
        raise Refused("not_allowed", "This plugin cannot show messages right now")
    arg = arg if isinstance(arg, dict) else {}
    words, how, name = _words(host, pid, arg), _how(arg), arg.get("picture")
    if name is not None and not isinstance(name, str):
        raise Refused("invalid_arguments", "picture must be the name of a file")
    box = host.use("fy_message_box")
    kept = box.new(host, pid, arg) if box else {}
    state = _states.setdefault(host, _State())
    state.asked.add(pid)
    if turned_off(host, pid):
        raise Refused("turned_off", "Messages from this plugin are turned off in Framey")
    number, at = next(_numbers), int(time.time())
    kept |= {"number": number, "at": at, "words": words}
    if name and not name.startswith("data:"):
        kept["picture"] = name
    state.allowance.begin(pid)
    try:
        whole = await _with_image(host, pid, words, name)
        answer = await ask(
            host, SHOW, _for_steam(pid, number, at, whole, key=kept.get("key"), **how)
        )
        failed = None if answer["ok"] is True else answer.get("code")
    except Refused as refused:
        await _wait_for_steam(host, box, kept)
        raise Refused(refused.code, refused.message + (LATER if box else "")) from None
    finally:
        state.allowance.end(pid)
    record = fy_platform.get(host)
    if not failed:
        record.worked("messages")
        if box:
            await box.keep(host, kept, box.LISTED)
        return {"requested": True}
    if failed == "messages_gone":
        record.failed("messages", "missing", "messages_gone")
        if box and arg.get("seen") is not True:  # Framey's window has shown it already.
            await box.keep(host, kept, box.FOR_WINDOW)
        raise Refused("messages_gone", "This version of Steam does not take messages from Framey")
    await _wait_for_steam(host, box, kept)
    raise Refused("steam_unavailable", "Steam cannot be asked right now" + (LATER if box else ""))


async def again(host, kept):
    """Puts these into Steam's list where they are missing, without a pop-up or a sound. False if Steam cannot do that."""
    how = {"popup": False, "shown": SHOWN_MS}
    messages = [
        _for_steam(
            it["pid"],
            it["number"],
            it["at"],
            await _with_image(host, it["pid"], it["words"], it.get("picture")),
            key=it["key"],
            **how,
        )
        for it in sorted(kept, key=lambda it: it["number"])
    ]
    answer = await ask(host, SHOW, {"again": messages, "listed": LISTED})
    return answer["ok"] is True


async def take_out(host, pid):
    """The plugin is removed: a press on what it had said would lead nowhere."""
    try:
        if (await ask(host, TAKE_OUT, {"plugin": pid}))["ok"] is True:
            return
        why = "this version of Steam does not let Framey take them out"
    except Refused as refused:  # A Steam that is away comes back with an empty list.
        why = refused.message
    host.log("plugin", pid, "is removed, and its messages stay in Steam's list:", why)


async def hostcall(host, pid, arg):
    return await send(host, pid, arg)


async def _notify(host, arg=None):
    a = arg if isinstance(arg, dict) else {}
    if "heard" in a:  # Its page has got word of a press, and does what the plugin wants.
        box = host.use("fy_message_box")
        return {"ok": bool(box and box.heard(host, a.get("pid"), a["heard"]))}
    try:
        return await send(host, a.get("pid"), a)
    except Refused as refused:
        return refused.reply()


METHODS = {"steam_notify": _notify}
