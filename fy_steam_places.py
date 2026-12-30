"""Opens a named place in Steam for a plugin: a game, the store, the library, downloads, settings.

Front door: METHODS. The addresses themselves are in fy_platform.py, as PLACES. The page only asks
after the person's own press, see fy-steam-asks.js; here are the other checks.
"""

import weakref

import fy_platform
from fy_steam_page import Allowance, Refused, ask

APP_ID_MAX = 4294967295
WAIT_MS = 2500  # How long to look whether Steam's page changed.

_allowances = weakref.WeakKeyDictionary()

OPEN = """(async () => {
  const asked = CONFIG;
  if (location.origin !== '@PAGE_ORIGIN@') return {ok: false, code: 'steam_unavailable'};
  const addresses = window.@CLIENT@ && window.@CLIENT@.@ADDRESSES@;
  if (!addresses || typeof addresses.@RUN_ADDRESS@ !== 'function') return {ok: false, code: 'place_gone'};
  if (asked.installed) {
    const games = window.@APP_STORE@;
    if (games && typeof games.@APP_LOOKUP@ === 'function' && !games.@APP_LOOKUP@(asked.appId))
      return {ok: false, code: 'not_in_library'};
  }
  const look = () => {
    try {
      const all = window.@WINDOWS_ROOT@.@WINDOWS@;
      const pages = (all.@VR_WINDOW@ || all.@FLAT_WINDOW@).@WINDOW_PAGES@;
      const {pathname, key} = pages.location;
      return typeof pathname === 'string' ? {path: pathname, key, web: pages.location.@PAGE_ADDRESS@} : null;
    } catch {
      return null;
    }
  };
  const before = look(), expected = new RegExp(asked.path), end = Date.now() + asked.wait;
  /* All web pages are in one place, so there it must be another visit than before, or the very page that was asked for. */
  const there = now => {
    const moved = !before || now.path !== before.path;
    if (!asked.web) return moved || expected.test(now.path);
    return expected.test(now.path) && (moved || now.key !== before.key || now.web !== before.web || now.web === asked.web);
  };
  await addresses.@RUN_ADDRESS@(asked.address);
  for (;;) {
    const now = look();
    if (now === null) return {ok: true, opened: null};
    if (there(now)) return {ok: true, opened: true};
    if (Date.now() >= end) return {ok: true, opened: false};
    await new Promise(resolve => setTimeout(resolve, 100));
  }
})()"""

WORDS = {
    "place_gone": "This version of Steam does not let Framey open its places",
    "not_in_library": "That game is not in this Steam library",
}


def _wanted(arg):
    name, app = arg.get("place"), arg.get("appId")
    place = fy_platform.PLACES.get(name) if isinstance(name, str) else None
    if not place:
        raise Refused("bad_place", "The places are " + ", ".join(fy_platform.PLACES))
    if place.app and not (type(app) is int and 1 <= app <= APP_ID_MAX):
        raise Refused("invalid_arguments", 'The place "%s" needs the appId of a game' % name)
    number = app if place.app else 0
    return {
        "address": place.address.replace("{app}", str(number)),
        "path": place.path.replace("{app}", str(number)),
        "installed": name == "game",
        "appId": number,
        "wait": WAIT_MS,
    }


async def open_place(host, arg=None):
    a = arg if isinstance(arg, dict) else {}
    pid = a.get("pid")
    try:
        if not isinstance(pid, str) or not host.enabled(pid):
            raise Refused("not_allowed", "This plugin cannot open places in Steam right now")
        wanted = _wanted(a)
        allowance = _allowances.setdefault(host, Allowance([(4, 10)], [(12, 10)]))
        allowance.begin(pid)
        try:
            answer = await ask(host, OPEN, wanted)
        finally:
            allowance.end(pid)
    except Refused as refused:
        return refused.reply()
    record = fy_platform.get(host)
    if answer["ok"] is True:
        record.worked("places")
        return {"opened": answer.get("opened") if type(answer.get("opened")) is bool else None}
    code = answer.get("code")
    if code == "place_gone":
        record.failed("places", "missing", code)
    if code in WORDS:
        return {"error": WORDS[code], "code": code}
    return {"error": "Steam cannot be asked right now", "code": "steam_unavailable"}


METHODS = {"steam_open": open_place}
