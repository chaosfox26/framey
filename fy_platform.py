"""The one place that knows what Framey expects from Steam, SteamVR and SteamOS.

Valve can change any of these names. After an update, look here first; see
docs/steamos-updates.md for how to check them.

Front door: the names below, `shared_page` to find Steam's shared page, and
`get(host)` for the record of what was found missing or changed.
"""

import re
import typing
import urllib.parse
from pathlib import Path

DEBUG_HOST, DEBUG_PORT = "127.0.0.1", 8080
PAGE_HOST = "steamloopback.host"
PAGE_ORIGIN = "https://" + PAGE_HOST
# Steam's shared page, today's title first. Decky Loader accepts the same four.
SHARED_TITLES = (
    "SharedJSContext",
    "Steam Shared Context presented by Valve™",
    "Steam",
    "SP",
)
OVERLAY_KEY = "vrOverlayKey"  # Steam puts it, with the window's name, in a window's address.
STEAM_OVERLAYS = "valve.steam.gamepadui."  # How the names of all of Steam's windows begin.
MAIN_OVERLAY = "valve.steam.gamepadui.main"
BAR_OVERLAY = "valve.steam.gamepadui.bar"
BAR_PICTURE = "avatar"  # Class of the picture in that bar; bar.js puts Framey's button beside it.
PANEL_OVERLAY = "framey.panel"  # Framey's own; listed here so the three stay distinct.

FOCUS_GETTERS = (
    "GetFocusedAppID",
    "GetFocusedWindowID",
    "GetFocusedOverlayAppID",
    "GetFocusedOverlayPID",
)
# Framey's name for each category, and Steam's name for it on an app record.
APP_CATEGORIES = {
    "steamDeckCategory": "steam_deck_compat_category",
    "steamOsCategory": "steam_os_compat_category",
    "steamMachineCategory": "steam_machine_compat_category",
    "steamFrameCategory": "steam_frame_compat_category",
}
# Names of objects inside Steam's pages. Page scripts write them as @NAME@.
PAGE_NAMES = {
    "PAGE_ORIGIN": PAGE_ORIGIN,
    "CLIENT": "SteamClient",
    "POPUP_MANAGER": "g_PopupManager",
    "POPUP_FACTORY": "CreatePopup",
    "WINDOW_KEY": "strVROverlayKey",
    "WINDOW_SHOW": "ShowWindow",
    "WINDOW_HIDE": "HideWindow",
    "WINDOW_CLOSE": "Close",
    "FOCUS_STORE": "FocusedAppWindowStore",
    "FOCUS_GETTERS": "[" + ",".join("'%s'" % name for name in FOCUS_GETTERS) + "]",
    "APP_STORE": "appStore",
    "APP_LIST": "allApps",
    "APP_LOOKUP": "GetAppOverviewByAppID",
    "DOWNLOADS_STORE": "downloadsStore",
    "DOWNLOADS": "m_DownloadItems",
    "DOWNLOADS_NOW": "m_DownloadOverview",
    "RUNNING": "RunningApps",
    "ADDRESSES": "URL",
    "RUN_ADDRESS": "ExecuteSteamURL",
    "WINDOWS_ROOT": "SteamUIStore",
    "WINDOWS": "WindowStore",
    "VR_WINDOW": "VRGamepadUIMainWindowInstance",
    "FLAT_WINDOW": "GamepadUIMainWindowInstance",
    "WINDOW_PAGES": "m_history",
    "PAGE_ADDRESS": "state?.url",  # The web page that is on show there.
    "GO_TO": "Navigate",
    "GO_BACK": "NavigateBack",
    "COLLECTIONS": "collectionStore",
    "COLLECTION_LOOKUP": "GetCollection",
    "MAIN_BROWSER": "BrowserWindow",
    "POWER_MENU": "OpenPowerMenu",
    "MENUS": "MenuStore",
    "LEFT_MENU": "OpenMainMenu",
    "CARD_PAGE": "OpenQuickAccessMenu",  # On the headset it only chooses the page of that card.
    "BAR_WINDOW": "VRDashboardBarWindow",
    "BAR_CARDS": "VRDashboardBarPopups",
    "CARD_HANDLE": "refBarPopupHandle",
    "CARD_CONTENT": "popupContents",
    "CARD_SIGN": "showHeaderAndFooter",  # Only what the quick access card shows is given this.
    "CARD_OPEN": "openPopup",
    "CARD_CLOSE": "closePopup",
    "CARD_FOCUS": "focusPopup",
    "CARD_IS_OPEN": "BPopupOpen",
    "DRAWN": "__reactFiber$",  # How React marks what it has drawn, and then some letters.
    "MESSAGE_STORE": "NotificationStore",
    "SHOW_MESSAGE": "ProcessNotification",
    "MESSAGE_LIST": "GetNotificationsInTray",
    "TAKE_FROM_LIST": "RemoveGroupFromTray",  # Each of Framey's messages is a group of its own.
    "MESSAGE_KINDS": "GetNotificationTargets",
    "INTO_LIST": "fnTray",  # Steam calls it with a new message and its list, before it asks whether to show it.
    "MESSAGE_SEEN": "rtMenuFirstViewed",  # Steam sets it on a message once somebody has looked at the list.
    "ERROR_BOX": "ErrorBoundary",
    "SETTINGS_STORE": "settingsStore",
    "VALVE_FLAG": "bIsValveEmail",
}
# Steam's numbers for a general message: in its own list of kinds, and in the one its servers use.
MESSAGE_KIND, MESSAGE_TYPE = 31, 10
# What Steam looks at when somebody presses a message, and what names the sound of a kind. Too ordinary as words to be
# among the names above.
MESSAGE_PRESSED, MESSAGE_SOUND = "read", "sound"


class Place(typing.NamedTuple):
    # How Steam is asked for it: one of its own links, a page of its window ("/..."), or the name of a WAY.
    # {app}, {id} and {text} are what the plugin gave.
    address: str
    path: str = ""  # How the address of Steam's own page looks once it is there.
    app: bool = False  # Needs the number of a game.
    sign: str = ""  # What stands in Steam's files for as long as there is such a place.
    front: str = ""  # What opens without a game, where that is a place too.
    pages: typing.Mapping = {}  # Its pages by name: (address, path), or a number for the quick access card.
    gives: str = ""  # What it takes besides a game: "id" or "text".


def _by_link(*names, **others):
    """Pages of Steam's settings. `others`: where Steam's link has another name, or none and only a page."""
    links = {name: "steam://open/settings/" + name for name in names} | others
    return {name: (link, r"^/settings/%s(/|$)" % name) for name, link in links.items()}


def _by_path(root, *names):
    """Pages below one of Steam's own, by the names that Steam gives them, in small letters for us."""
    looks = "^" + re.escape(root).replace(r"\{app\}", "{app}")
    return {name.lower(): (root + name, looks + name + "(/|$)") for name in names}


STEAM_WEB = r"^/steamweb(/|$)"
STORE_SEARCH = "https://store.steampowered.com/search/?term={text}"
PROPERTY_PAGES = (
    "general compatibility updates localfiles language betas controller shortcut dlc workshop "
    "feedback privacy gamerecording customization performance"
).split()
# The only places in Steam a plugin can send the person to. Opening is all that any of them does.
PLACES = {
    "game": Place(
        "steam://open/library/details/{app}",
        r"^/library/app/{app}(/|$)",
        True,
        "open/library/details",
    ),
    "store": Place(
        "steam://store/{app}", STEAM_WEB, sign="open/storefront", front="steam://open/storefront"
    ),
    "library": Place(
        "steam://open/library",
        r"^/library(/home|/tab/[^/]*)?/?$",
        pages=_by_path(
            "/library/tab/", "AllGames", "Installed", "Favorites", "GreatOnFrame", "Collections"
        ),
    ),
    "downloads": Place(
        "steam://open/downloads", r"^/library/downloads(/|$)", sign="open/downloads"
    ),
    "settings": Place(
        "steam://open/settings",
        r"^/settings(/|$)",
        sign="open/settings",
        pages=_by_link(
            *"system storage bluetooth display power audio controller keyboard customization".split(),
            *"accessibility security notifications friends downloads cloud ingame".split(),
            *"compatibility family gamerecording home library store developer".split(),
            internet="steam://open/settings/network",
            remoteplay="/settings/remoteplay",
        ),
    ),
    "properties": Place(
        "/app/{app}/properties",
        r"^/app/{app}/properties(/|$)",
        True,
        "/properties",
        pages=_by_path("/app/{app}/properties/", *PROPERTY_PAGES),
    ),
    "achievements": Place(
        "/library/app/{app}/achievements/my/individual",
        r"^/library/app/{app}/achievements(/|$)",
        True,
        "/achievements/my/individual",
    ),
    "controller": Place(
        "/app/{app}/controllerconfigurator/main",
        r"^/app/{app}/controllerconfigurator(/|$)",
        True,
        "/controllerconfigurator",
    ),
    "collection": Place(
        "/library/collection/{id}", r"^/library/collection/", sign="/collection", gives="id"
    ),
    "collections": Place(
        "/library/collections", r"^/library/collections(/|$)", sign="/collections"
    ),
    "screenshots": Place("/media/grid", r"^/media(/|$)", sign="/media/grid"),
    "friends": Place("steam://url/SteamIDFriendsList", STEAM_WEB, sign="SteamIDFriendsList"),
    "invites": Place("/invites", r"^/invites(/|$)", sign="/invites"),
    "search": Place("steam://openurl/" + STORE_SEARCH, STEAM_WEB, sign="openurl", gives="text"),
    "quick": Place("card", pages={"settings": 4, "performance": 5, "help": 6, "batteries": 8}),
    "menu": Place("menu"),
    "power": Place("power"),
    "back": Place("back"),
    "plugin": Place(
        "plugin"
    ),  # Its own page in Framey's window, for a button that it has in Steam.
}

# Steam's link has another name for this one.
PLACES["settings"].pages["network"] = PLACES["settings"].pages["internet"]

# The same places as Decky plugins write them: a page of Steam's own, or a link. Whatever is not here is refused.
_APP = r"(?P<appId>[1-9][0-9]{0,9})"
ADDRESSES = tuple(
    (re.compile("(?:%s)/?" % pattern.replace("APP", _APP)), name)
    for pattern, name in (
        (r"steam://(?:open/library|nav/games)/details/APP", "game"),
        (r"/library/app/APP", "game"),
        (r"steam://store/APP", "store"),
        (r"steam://(?:store|open/storefront|url/StoreFrontPage)", "store"),
        (r"steam://(?:open/library|open/games|nav/games)|/library(?:/home)?", "library"),
        (r"/library/tab/(?P<page>\w+)", "library"),
        (r"steam://(?:open|nav)/downloads|/library/downloads", "downloads"),
        (r"(?:steam:/(?:/open)?)?/settings(?:/(?P<page>\w+))?", "settings"),
        (r"/app/APP/properties(?:/(?P<page>\w+))?", "properties"),
        (r"/library/app/APP/achievements(?:/my(?:/individual)?)?", "achievements"),
        (r"steam://currentcontrollerconfig/APP", "controller"),
        (r"/app/APP/controllerconfigurator(?:/main)?", "controller"),
        (r"/library/collection/(?P<id>[^/?#]+)", "collection"),
        (r"/library/collections", "collections"),
        (r"steam://open/screenshots|/media(?:/grid)?", "screenshots"),
        (r"steam://(?:open/friends|url/SteamIDFriendsList)", "friends"),
        (r"/invites", "invites"),
    )
)

# A web page, whose address follows. Steam shows its own sites in the first place and all others in the second.
WEB_PAGE = Place("steam://openurl/", r"^/(steamweb|externalweb)(/|$)")

OVERLAY_LIBRARY = "/opt/steamvr/bin/linuxarm64/libopenvr_api.so"
# The slot numbers belong to exactly this version. Never change one without the other.
OVERLAY_INTERFACE = b"IVROverlay_027"
OVERLAY_SLOTS = {
    "find": 0,
    "key": 3,
    "flag": 10,
    "set_width": 21,
    "width": 22,
    "transform": 32,
    "show": 41,
    "hide": 42,
    "visible": 43,
    "coordinates": 44,
    "mouse_scale": 49,
    "dashboard": 66,
}

STEAMVR_PROGRAM = "vrserver"  # The program that runs for as long as SteamVR does.
STEAM_PROGRAM = "steam"  # The same for Steam. When only its pages break, it goes on.

LINK_OPENER = "/usr/bin/xdg-open"
# Where programs say what they open. SteamOS's own entry for web links only installs a browser: it leads to APP_SHOP.
PROGRAMS = (
    "/usr/share/applications",
    "/usr/local/share/applications",
    "/var/lib/flatpak/exports/share/applications",
    "~/.local/share/flatpak/exports/share/applications",
    "~/.local/share/applications",
)
OPENS_WEB, APP_SHOP = "x-scheme-handler/https", "appstream://"

# Remote access, which is SSH. fy_remote.py looks at these and starts the last one.
SSH_SERVICE = "/usr/lib/systemd/system/sshd.service"
SSH_STARTS = (
    "/etc/systemd/system/multi-user.target.wants/sshd.service"  # It starts with the headset.
)
SSH_RUNS = (
    "/run/systemd/units/invocation:sshd.service"  # systemd keeps one such link for all that runs.
)
SYSTEMCTL = "/usr/bin/systemctl"
DEVELOPER_MODE = (
    "/etc/steamos-devkit-enabled"  # Steam's switch was turned on some day, and not off since.
)
SSH_TURN_ON = "/usr/bin/steamos-polkit-helpers/steamos-enable-sshd"


def page_script(source):
    """Fill Steam's names into a script written with @NAME@ placeholders."""
    for name, value in PAGE_NAMES.items():
        source = source.replace("@" + name + "@", value)
    return source


def has_browser(folders=PROGRAMS):
    """Is there a program on this headset that opens web pages?"""
    for folder in folders:
        try:
            entries = list(Path(folder).expanduser().glob("*.desktop"))
        except (OSError, RuntimeError):
            continue
        for entry in entries:
            try:
                text = entry.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if OPENS_WEB in text and APP_SHOP not in text:
                return True
    return False


class Check(typing.NamedTuple):
    what: str  # Named in the log and the report.
    without: str  # Told to the person using Framey.


CHECKS = {
    "debugger": Check(
        "Steam's debug port", "Framey cannot reach Steam. Restart Steam to try again."
    ),
    "main_page": Check("Steam's main page", "Framey cannot find Steam's main window."),
    "shared_page": Check("Steam's shared page", "Framey could not ask Steam for a window."),
    "popup": Check("Steam's window maker", "Steam changed how it opens windows."),
    "focus": Check(
        "Steam's record of the app in front", "Framey cannot tell which app is in front."
    ),
    "steam_data": Check("Steam's app list", "Plugins cannot read app details from Steam."),
    "steam_news": Check(
        "Steam's word on downloads and running games",
        "Plugins cannot tell when a download is done or a game starts.",
    ),
    "overlay_library": Check("SteamVR's library", "A SteamVR file is missing or has moved."),
    "overlay_interface": Check(
        "SteamVR's window interface", "SteamVR changed how it shows windows in the headset."
    ),
    "steamvr": Check("the SteamVR connection", "Framey cannot connect to SteamVR."),
    "steam_window": Check("Steam's window in SteamVR", "Framey cannot find Steam's window."),
    "menu": Check(
        "SteamVR's word that Steam's menu is open", "SteamVR says that Steam's menu is closed."
    ),
    "bar_page": Check(
        "Steam's bottom bar", "Framey's button is missing because Steam's bottom bar has changed."
    ),
    "bar_place": Check(
        "the place for Framey's button in Steam's bottom bar",
        "Framey's button is not in its usual place because Steam's bottom bar has changed.",
    ),
    "own_window": Check("Framey's own window", "Framey's window could not open."),
    "own_page": Check(
        "Framey's page in its own window", "Framey's page did not load in its own window."
    ),
    "places": Check(
        "Steam's way to its own places", "Plugins cannot open a game or a page in Steam."
    ),
    "messages": Check("Steam's messages", "Plugins cannot show messages in Steam."),
    "links": Check("SteamOS's link opener", "SteamOS cannot open web links for Framey."),
}


class Problem(typing.NamedTuple):
    check: str
    state: str  # "missing" or "changed"; empty when it is ordinary and not worth a log line.
    lasting: bool = False  # True when trying again cannot help until something is updated.
    why: str = ""  # Told to the person, when it says more than the check's own words.

    @property
    def words(self):
        return self.why or CHECKS[self.check].without


# Why Framey's own window could not open or stay open, by the code of each failure.
WINDOW_PROBLEMS = {
    "debugger_unavailable": Problem("debugger", "missing"),
    "endpoint_unavailable": Problem("debugger", "changed"),
    "debugger_reply_failed": Problem(
        "debugger", "changed", why="Framey did not understand Steam's answer."
    ),
    "context_unavailable": Problem("shared_page", "missing"),
    "context_changed": Problem("shared_page", "changed"),
    "timeout": Problem("shared_page", "missing", why="Steam did not answer in time."),
    "target_context_unavailable": Problem("focus", "missing"),
    "page_loading": Problem("popup", "", why="Steam is still starting. Press again in a moment."),
    "factory_unavailable": Problem("popup", "missing", lasting=True),
    "window_api_unavailable": Problem("popup", "changed", lasting=True),
    "creation_failed": Problem("popup", "changed", why="Steam did not make Framey's window."),
    "window_command_failed": Problem(
        "popup", "changed", why="Steam could not open or close Framey's window."
    ),
    "library_unavailable": Problem("overlay_library", "missing", lasting=True),
    "interface_unavailable": Problem("overlay_interface", "changed", lasting=True),
    "steamvr_unavailable": Problem("steamvr", "missing"),
    "steamvr_silent": Problem("steamvr", "missing", why="SteamVR did not answer."),
    "steam_window_unavailable": Problem("steam_window", "missing"),
    "menu_closed": Problem("menu", "missing"),
    "window_not_listed": Problem(
        "own_window", "missing", why="SteamVR did not show Framey's window."
    ),
    "window_not_shown": Problem(
        "own_window", "missing", why="Framey's window opened but did not appear."
    ),
    "window_not_hidden": Problem("own_window", "changed", why="Framey's window did not close."),
    "window_lost": Problem("own_window", "missing", why="Framey's window closed by itself."),
    "popup_missing": Problem("own_window", "missing", why="Framey's window closed by itself."),
    "window_refused": Problem(
        "own_window", "changed", why="SteamVR could not show Framey's window."
    ),
    "ownership_conflict": Problem(
        "own_window", "changed", why="Something else has the place of Framey's window."
    ),
    "layout_conflict": Problem(
        "own_window", "", why="Framey is still closing. Press again in a moment."
    ),
    "popup_busy": Problem(
        "own_window", "", why="Framey is still closing. Press again in a moment."
    ),
    "popup_closing": Problem(
        "own_window", "", why="Framey is still closing. Press again in a moment."
    ),
    "page_not_loaded": Problem("own_page", "missing"),
    "main_page_silent": Problem("main_page", "missing"),
    "settings_not_saved": Problem(
        "own_window", "missing", why="Framey could not save its settings."
    ),
    "unexpected": Problem("own_window", "missing"),
}
CODE = re.compile(r"[a-z_]{1,40}\Z")
LOG_REPEATS = 3
VERSION = re.compile(r"[A-Za-z0-9._-]{1,40}\Z")
FILE_MAX = 65536


def steam_page(target):
    """True for a page served by Steam's own interface, on its exact address."""
    if not isinstance(target, dict) or target.get("type") != "page":
        return False
    raw = target.get("url")
    if not isinstance(raw, str) or len(raw) > 4096 or any(ord(c) < 32 for c in raw):
        return False
    try:
        url = urllib.parse.urlsplit(raw)
    except ValueError:
        return False
    return url.scheme == "https" and url.netloc == PAGE_HOST


def shared_page(targets):
    """The one page that can open windows for Framey, or None if absent or unclear."""
    # Steam's own windows share its titles and its /routes/ address. Only they carry this key.
    pages = [page for page in targets if steam_page(page) and OVERLAY_KEY not in page["url"]]
    for title in SHARED_TITLES:
        found = [page for page in pages if page.get("title") == title]
        if title != SHARED_TITLES[0]:
            # The other titles are common words, so the address must match as well.
            found = [
                page
                for page in found
                if urllib.parse.urlsplit(page["url"]).path.startswith(("/routes/", "/index.html"))
            ]
        if found:
            return found[0] if len(found) == 1 else None
    return None


def steamvr_started(proc="/proc"):
    """A mark that is new each time SteamVR starts, or None while it is off. Takes about 5 ms."""
    return _started(STEAMVR_PROGRAM, proc)


def steam_started(proc="/proc"):
    """The same for Steam itself."""
    return _started(STEAM_PROGRAM, proc)


def _started(program, proc):
    try:
        for folder in Path(proc).iterdir():
            if not folder.name.isdigit():
                continue
            try:
                if (folder / "comm").read_text() == program + "\n":
                    after_name = (folder / "stat").read_text().rpartition(")")[2].split()
                    return folder.name + "-" + after_name[19]  # When it began.
            except (OSError, ValueError, IndexError):
                pass  # It has just ended.
    except OSError:
        pass
    return None


def _field(path, pattern):
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            match = re.search(pattern, file.read(FILE_MAX), re.M)
    except OSError:
        return None
    value = match[1] if match else ""
    return value if VERSION.match(value) else None


def versions(root="/", home=None):
    """Version numbers only: enough to tell which update changed something."""
    root, home = Path(root), Path(home or Path.home())
    release = root / "etc/os-release"
    try:
        manifests = sorted(
            (home / ".local/share/Steam/package").glob("steam_client_*.manifest"),
            key=lambda path: path.stat().st_mtime,
        )
    except OSError:
        manifests = []
    found = {
        "steamos": _field(release, r'^VERSION_ID="?([^"\n]*)'),
        "build": _field(release, r'^BUILD_ID="?([^"\n]*)'),
        "variant": _field(release, r'^VARIANT_ID="?([^"\n]*)'),
        "steamvr": _field(root / "opt/steamvr/bin/version.txt", r"^(\S+)"),
        "steam": _field(manifests[-1], r'"version"\s+"([^"]*)"') if manifests else None,
    }
    return {name: value for name, value in found.items() if value}


class Record:
    """What Framey last found of each thing it needs. Holds names and numbers only."""

    def __init__(self, host):
        self._host = host
        self._found = {}
        self._logged = {}

    def worked(self, *names):
        for name in names:
            if name not in CHECKS:
                continue
            before = self._found.get(name)
            self._found[name] = {"state": "ok"}
            if before and before["state"] != "ok":
                self._log(name, "ok", "")

    def failed(self, name, state, code):
        if name not in CHECKS or state not in ("missing", "changed"):
            return
        code = code if isinstance(code, str) and CODE.match(code) else "unknown"
        before, now = self._found.get(name), {"state": state, "code": code}
        self._found[name] = now
        if before != now:
            self._log(name, state, code)

    def problems(self):
        """Current problems, in words for the person using Framey."""
        return [
            {"check": name, "state": found["state"], "message": CHECKS[name].without}
            for name, found in self._found.items()
            if found["state"] != "ok"
        ]

    def report(self):
        """For diagnostics: versions, and the last result of each check that ran."""
        return {
            "versions": versions(),
            "checks": {name: dict(found) for name, found in self._found.items()},
        }

    def _log(self, name, state, code):
        seen = self._logged[name, state, code] = self._logged.get((name, state, code), 0) + 1
        if seen > LOG_REPEATS:
            return
        try:
            self._host.log(
                "steam check %s: %s %s%s"
                % (name, CHECKS[name].what, state, " (%s)" % code if code else ""),
                " ".join("%s=%s" % pair for pair in versions().items()),
            )
        except Exception:
            pass


def get(host):
    record = getattr(host, "steam_record", None)
    if record is None:
        record = host.steam_record = Record(host)
    return record
