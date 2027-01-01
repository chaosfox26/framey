"""Opens a named place in Steam for a plugin: a game, the store, a page of the settings, a collection.

Front door: METHODS, and for a press on one of Steam's messages `check`, `open_place` and `own_page`. The
places themselves are in fy_platform.py, as PLACES. A Decky plugin gives the address that it has; it is looked up there, and one that is not there is refused. The page only asks
after the person's own press, see fy-steam-asks.js; here are the other checks.
"""

import urllib.parse
import weakref

import fy_platform
from fy_steam_page import Allowance, Refused, ask

APP_ID_MAX = 4294967295
WAIT_MS = 2500  # How long to look whether Steam's page changed.
TEXT_MAX = 200
ADDRESS_MAX = 1024

_allowances = weakref.WeakKeyDictionary()
_visits = weakref.WeakKeyDictionary()  # host -> (plugin, the visit in Steam that it began)

OPEN = """(async () => {
  const asked = CONFIG;
  if (location.origin !== '@PAGE_ORIGIN@') return {ok: false, code: 'steam_unavailable'};
  const root = window.@WINDOWS_ROOT@;
  const main = () => root.@WINDOWS@.@VR_WINDOW@ || root.@WINDOWS@.@FLAT_WINDOW@;
  const can = (what, name) => what && typeof what[name] === 'function';
  const pause = time => new Promise(resolve => setTimeout(resolve, time));
  const look = () => {
    try {
      const pages = main().@WINDOW_PAGES@;
      const {pathname, key} = pages.location;
      return typeof pathname === 'string' ? {path: pathname, key, web: pages.location.@PAGE_ADDRESS@} : null;
    } catch {
      return null;
    }
  };
  /* The quick access card is known by what it shows. Its button and this open it the same way. */
  const card = () => {
    const bar = main().@BAR_WINDOW@, page = bar.document;
    const drawn = [...page.querySelectorAll('*')].find(it => Object.keys(it).some(key => key.startsWith('@DRAWN@')));
    let top = drawn[Object.keys(drawn).find(key => key.startsWith('@DRAWN@'))];
    while (top.return) top = top.return;
    const left = [top];
    for (let seen = 0; left.length && seen < 20000; seen++) {
      const part = left.pop(), given = part.memoizedProps;
      if (given?.@CARD_HANDLE@ && given.@CARD_CONTENT@?.props?.@CARD_SIGN@ === false) return given.@CARD_HANDLE@.current;
      if (part.sibling) left.push(part.sibling);
      if (part.child) left.push(part.child);
    }
  };
  /* Each gives back what opens the place, or nothing when this Steam does not have it. */
  const ways = {
    link() {
      const links = window.@CLIENT@ && window.@CLIENT@.@ADDRESSES@;
      return can(links, '@RUN_ADDRESS@') && (() => links.@RUN_ADDRESS@(asked.address));
    },
    page: () => can(main(), '@GO_TO@') && (() => {
      main().@BAR_CARDS@?.forEach?.(it => it.@CARD_CLOSE@?.());
      main().@GO_TO@(asked.address);
    }),
    back: () => can(main(), '@GO_BACK@') && (() => main().@GO_BACK@()),
    menu: () => can(main().@MENUS@, '@LEFT_MENU@') && (() => main().@MENUS@.@LEFT_MENU@()),
    power: () => can(root, '@POWER_MENU@') && (() => {
      const {@MAIN_BROWSER@: its} = main();
      root.@POWER_MENU@(its.document.documentElement);
    }),
    card() {
      const it = card();
      return can(it, '@CARD_OPEN@') && (() => {
        if (asked.tab !== undefined) main().@MENUS@.@CARD_PAGE@(asked.tab);
        it.@CARD_OPEN@();
        it.@CARD_FOCUS@?.();
        return it;
      });
    },
  };
  let open;
  try {
    open = ways[asked.way]();
  } catch (error) {
    if (asked.way === 'link') throw error;
  }
  if (!open) return {ok: false, code: 'place_gone'};
  if (asked.installed) {
    const games = window.@APP_STORE@;
    if (can(games, '@APP_LOOKUP@') && !games.@APP_LOOKUP@(asked.appId)) return {ok: false, code: 'not_in_library'};
  }
  if (asked.collection) {
    const all = window.@COLLECTIONS@;
    if (can(all, '@COLLECTION_LOOKUP@') && !all.@COLLECTION_LOOKUP@(asked.collection)) return {ok: false, code: 'not_in_library'};
  }
  const before = look(), end = Date.now() + asked.wait;
  if (asked.from !== undefined && before?.key !== asked.from) return {ok: false, code: 'moved_on'};
  const done = await open();
  if (asked.way === 'card') {
    await pause(200);
    return {ok: true, opened: can(done, '@CARD_IS_OPEN@') ? done.@CARD_IS_OPEN@() === true : null};
  }
  if (!asked.path) return {ok: true, opened: null};
  const expected = new RegExp(asked.path);
  /* All web pages are in one place, so there it must be another visit than before, or the very page that was asked for. */
  const there = now => {
    const moved = !before || now.path !== before.path || (asked.way === 'back' && now.key !== before.key);
    if (asked.way === 'back') return moved;
    if (asked.exact) return expected.test(now.path);
    if (!asked.web) return moved || expected.test(now.path);
    return expected.test(now.path) && (moved || now.key !== before.key || now.web !== before.web || now.web === asked.web);
  };
  for (;;) {
    let now = look();
    if (now === null) return {ok: true, opened: null};
    if (there(now)) {
      await pause(asked.settle || 0); // Steam may go on from there by itself, for example to the first page of its settings.
      now = look() || now;
      return {ok: true, opened: true, visit: now.key !== before?.key ? now.key : undefined};
    }
    if (Date.now() >= end) {
      const elsewhere = asked.exact && before && now.path !== before.path;
      return elsewhere ? {ok: false, code: 'no_such_page'} : {ok: true, opened: false};
    }
    await pause(100);
  }
})()"""

SETTLE_MS = 150
WORDS = {
    "place_gone": "This version of Steam does not let Framey open its places",
    "not_in_library": "That game is not in this Steam library",
    "no_such_page": "Steam has no such page on this headset",
    "moved_on": "Steam is no longer at the place that this plugin opened, so it stays where it is",
}
NO_COLLECTION = "That collection is not in this Steam library"
WAYS = (
    "back",
    "card",
    "menu",
    "power",
    "plugin",
)  # What is no address. Everything else is a link or a page.


def _looked_up(address):
    """The place that a Decky plugin means with this address of Steam's."""
    if isinstance(address, str) and len(address) <= ADDRESS_MAX:
        for pattern, name in fy_platform.ADDRESSES:
            found = pattern.fullmatch(address)
            if found:
                asked = {key: value for key, value in found.groupdict().items() if value}
                if "appId" in asked:
                    asked["appId"] = int(asked["appId"])
                if "id" in asked:
                    asked["id"] = urllib.parse.unquote(asked["id"])
                return {"place": name, **asked}
    raise Refused(
        "bad_place", "Framey does not open this address of Steam's: %s" % str(address)[:80]
    )


def _wanted(arg):
    if arg.get("address") is not None:
        arg = {**_looked_up(arg["address"]), "pid": arg.get("pid")}
    name, app, page = arg.get("place"), arg.get("appId"), arg.get("page")
    place = fy_platform.PLACES.get(name) if isinstance(name, str) else None
    if not place:
        raise Refused("bad_place", "The places are " + ", ".join(fy_platform.PLACES))
    address, path = place.address, place.path
    if app is None and place.front:
        address, app = place.front, 0
    elif "{app}" not in address:
        app = 0
    elif not (type(app) is int and 1 <= app <= APP_ID_MAX):
        raise Refused("invalid_arguments", 'The place "%s" needs the appId of a game' % name)
    wanted = {"installed": place.app, "appId": app, "wait": WAIT_MS, "settle": SETTLE_MS}
    if page is not None and place.pages:
        known = place.pages.get(page.lower()) if isinstance(page, str) else None
        if known is None:
            raise Refused(
                "bad_place", 'The pages of "%s" are %s' % (name, ", ".join(sorted(place.pages)))
            )
        if place.address == "card":
            wanted["tab"] = known
        else:
            address, path = known
            wanted["exact"] = True
    text = arg.get(place.gives) if place.gives else ""
    if place.gives and not (isinstance(text, str) and 0 < len(text.strip()) <= TEXT_MAX):
        raise Refused("invalid_arguments", 'The place "%s" needs the %s' % (name, place.gives))
    if place.gives == "id":
        wanted["collection"] = text
    try:
        text = urllib.parse.quote(text, safe="")
    except UnicodeEncodeError:
        raise Refused("invalid_arguments", "This text cannot be part of an address") from None
    address = address.replace("{app}", str(app)).replace("{%s}" % (place.gives or "-"), text)
    link = address.removeprefix(fy_platform.WEB_PAGE.address)
    if link != address:
        wanted["web"] = link
    way = address if address in WAYS else "page" if address.startswith("/") else "link"
    path = "." if way == "back" else path.replace("{app}", str(app))
    return {**wanted, "way": way, "address": address, "path": path}


def _way_back(host, pid, anywhere):
    """What `back` may leave: the place that this plugin opened. A plugin inside Steam goes back from anywhere."""
    if anywhere is True:
        return {}
    who, visit = _visits.get(host, (None, None))
    if who != pid:
        raise Refused("moved_on", WORDS["moved_on"])
    return {"from": visit}


def check(place):
    """Raises Refused if a plugin's message could not lead to this place."""
    if _wanted(place)["way"] == "back":
        raise Refused("bad_place", "A message cannot lead back")


async def own_page(host, route):
    """Framey's window with this page, mostly a plugin's, which may run inside Steam while the window is closed."""
    panel = host.use("fy_panel").get(host)
    if not host.PANEL:
        await panel.toggle_launcher(whole=True)
    answer = await panel.launch(route)
    if panel.status()["pending"]:
        await panel.apply_pending()
    if answer.get("error"):
        raise Refused("steam_unavailable", answer["error"])
    return {"opened": panel.status()["visible"] is True}


async def open_place(host, arg=None):
    a = arg if isinstance(arg, dict) else {}
    pid = a.get("pid")
    try:
        if not isinstance(pid, str) or not host.enabled(pid):
            raise Refused("not_allowed", "This plugin cannot open places in Steam right now")
        wanted = _wanted(a)
        if wanted["way"] == "back":
            wanted |= _way_back(host, pid, a.get("anywhere"))
        allowance = _allowances.setdefault(host, Allowance([(4, 10)], [(12, 10)]))
        allowance.begin(pid)
        try:
            if wanted["way"] == "plugin":
                return await own_page(host, pid)
            answer = await ask(host, OPEN, wanted)
        finally:
            allowance.end(pid)
    except Refused as refused:
        return refused.reply()
    record = fy_platform.get(host)
    if answer["ok"] is True:
        record.worked("places")
        visit = answer.get("visit")
        if wanted["way"] == "back" or answer.get("opened"):
            _visits.pop(host, None)
        if wanted["way"] != "back" and isinstance(visit, str) and len(visit) <= 64:
            _visits[host] = (pid, visit)
        return {"opened": answer.get("opened") if type(answer.get("opened")) is bool else None}
    code = answer.get("code")
    if code == "place_gone" and wanted["way"] in ("link", "page"):
        record.failed("places", "missing", code)
    if code in WORDS:
        words = NO_COLLECTION if wanted.get("collection") else WORDS[code]
        # For the plugin a page that is not there is a place that is gone. Only the first is no fault of Framey's.
        return {"error": words, "code": "place_gone" if code == "no_such_page" else code}
    return {"error": "Steam cannot be asked right now", "code": "steam_unavailable"}


METHODS = {"steam_open": open_place}
