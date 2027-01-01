"""Reads from a plugin's code what it asks for of Steam, and so where a Decky plugin runs: in a room inside Steam's page,
or in Framey's window as before. A plugin made for Framey has its room whenever it has a part for it.

Decided from the plugin's own code, never from its name. In doubt it is the window: nothing changes there.
A plugin that works while nobody looks at its page (`stays`) needs a room too: Framey's window ends it when it closes.
Not seen: a timer behind a page, which most pages have for themselves, and code that hides what it asks for."""

import re
from dataclasses import dataclass

PAGES, GAMES, ACCOUNT = "Steam's pages", "your games", "your account"
DEVICE, SETTINGS = "the headset", "settings"
WINDOWS = "Steam's windows"  # Its own program reaches into them, and Framey is not in between.
OTHER = "other parts of Steam"  # What its code asks for in a way that does not say which part.
ORDER = (PAGES, GAMES, ACCOUNT, DEVICE, SETTINGS, WINDOWS, OTHER)  # As the question lists them.

# Changing what Steam draws: Decky's own ways, and React's private mark on Steam's elements.
_CHANGES = re.compile(
    r"\b(?:addPatch|addGlobalComponent|afterPatch|beforePatch|replacePatch"
    r"|injectCssIntoTab)\s*\(|__reactFiber\b"
    r"|\btabsHook[\w$]*\??\.add\s*\("
)
# SteamClient.Apps, and also SteamClient alone, whose parts are then taken somewhere else. Not when the code only looks
# whether it is there: `typeof SteamClient`, `SteamClient && …`, `SteamClient !== undefined`.
# Restarting Steam sits among the calls about the account, but has nothing to do with it.
_CLIENT = re.compile(
    r"(?<!typeof )\bSteamClient\b(?!\s*(?:&&|[!=]==?))(?:\??\.(?!User\??\.StartRestart\b)(\w+))?"
)
_AREAS = {
    GAMES: "Apps GameSessions InstallFolder Downloads Screenshots Overlay Updates",
    ACCOUNT: "User Friends FriendSettings WebChat Auth Store StoreItems",
    DEVICE: "System Input",
    SETTINGS: "Settings",
}
# Steam's own lists, which it keeps in its page under these names.
_LISTS = {
    GAMES: "appStore appDetailsStore appInfoStore collectionStore downloadsStore MainRunningApp "
    "appAchievementProgressCache",
    ACCOUNT: "friendStore loginStore",
    DEVICE: "SystemNetworkStore SystemPerfStore SuspendResumeStore",
    SETTINGS: "settingsStore securitystore",
    OTHER: "SteamUIStore NotificationStore",
}
_AREA = {name: use for use, names in _AREAS.items() for name in names.split()}
_LIST = {name: use for use, names in _LISTS.items() for name in names.split()}
_STORES = re.compile(r"\b(%s)\b" % "|".join(_LIST))
# "App" alone is anybody's word. This is Steam's record of who is using it.
_PERSON = re.compile(r"\bApp\??\.(?:m_CurrentUser|GetCurrentUser)\b")
# Work for somebody who does not look at the page: a message, news from its helper, sound, and Decky's own word for a page
# that goes on. The browser's events are none: `window.addEventListener`.
_STAYS = re.compile(
    r"""\.toast\s*\(|(?:(?<![\w.$])|\b[sS]erver_?A(?:PI|pi)\.)addEventListener\s*\("""
    r"""|\bnew\s+(?:Audio|WebSocket)\b|\b(?:webkit)?AudioContext\b|\(\s*["']audio["']"""
    r"""|\bexecuteInTab\s*\("""  # Steam's windows can only be reached from a room. It is asked about at the call.
    r"""|\balwaysRender\s*:\s*(?:true\b|!0)"""
)
# Strings are matched first, so that a web address or "image/*" in one does not count as a comment. A comment starts
# only where one can: hiding code by mistake would be worse than reading a comment. Every branch takes at least what it
# has looked at, so that no file, however odd, takes long.
_COMMENTS = re.compile(
    r""""(?:[^"\\\n]|\\.)*"?|'(?:[^'\\\n]|\\.)*'?|`(?:[^`\\]|\\.)*`?"""
    r"""|(?P<comment>(?<![\w"'`*])/\*.*?(?:\*/|\Z)|(?:(?<=[\s;{}(),])|\A)//[^\n]*)""",
    re.DOTALL,
)


@dataclass(frozen=True)
class Home:
    steam: bool  # A room in Steam's page. False: Framey's window.
    uses: tuple = ()  # What of Steam its code asks for, in words. If there is anything, a person is asked.
    stays: bool = False  # Does it work while nobody looks at its page?
    helper: bool = False  # Has it a program of its own, which can open files?
    code: str = ""  # The mark of the code this was decided from: see shown.py
    whole: bool = (
        True  # False: some of its code could not be read, so nobody knows what that part asks for.
    )


def _without_comments(code):
    return _COMMENTS.sub(lambda found: " " if found["comment"] else found[0], code)


def choose(code, helper=False):
    code = _without_comments(code)
    found = {_LIST[name] for name in _STORES.findall(code)}
    if _CHANGES.search(code):
        found.add(PAGES)
    if _PERSON.search(code):
        found.add(ACCOUNT)
    found |= {_AREA.get(name, OTHER) for name in _CLIENT.findall(code)}
    uses = tuple(use for use in ORDER if use in found)
    stays = _STAYS.search(code) is not None
    return Home(bool(uses) or stays, uses, stays, helper)


def look(folder, kind):
    """The home of an installed plugin, and the mark of the code this was decided from. `kind`: decky_plugins.py or
    framey_plugins.py. Reads files, so call it from a thread. What nobody could read, or what lies outside its folder,
    must not count as harmless: it changes nothing about where the plugin runs, but it is asked about."""
    code = kind.read(folder)
    found = choose(code.scripts, code.program)
    uses = {*found.uses, *kind.ALWAYS, *(() if code.whole else (OTHER,))}
    if kind.reaches_windows(folder):
        uses.add(WINDOWS)
    uses = tuple(use for use in ORDER if use in uses)
    return Home(
        found.steam or bool(kind.ALWAYS), uses, found.stays, found.helper, code.mark, code.whole
    )
