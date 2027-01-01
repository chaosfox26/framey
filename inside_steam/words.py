"""Every sentence a person reads about plugins that work inside Steam. Plain facts, and always a way out."""

import functools
import json
from pathlib import Path

from .home import ORDER, OTHER, PAGES, WINDOWS

WHY = {
    "not ready": "Plugins that work inside Steam are not switched on in this version of Framey yet.",
    "without plugins": "Framey is running without plugins. Go back to normal first.",
    "no page": "Steam is not ready yet. Try again in a moment.",
    "no answer": "Steam does not answer right now. Try again in a moment.",
    "damaged": "Framey's part for plugins inside Steam is damaged. Repair Framey to get it back.",
    "restart": "Steam needs a restart to recover. Then turn {name} on again.",
    "steam changed": "Steam has changed, and Framey does not know the new version yet. "
    "Plugins that work inside Steam stay off until Framey is updated. Everything else works.",
    "rooms off": "Steam kept restarting while plugins worked inside it, so Framey keeps them all off. Turn them on one at a time.",
    "did not start": "{name} did not start.",
    "lacks": "{name} needs `{part}`, a part of React that Steam does not have.",
    "unwatched": "Framey could not keep watch over Steam, so {name} is off.",
    "froze": "{name} froze Steam, so Framey turned it off.",
    "stuck": "Steam was stuck. Framey could not tell why, so it turned off every plugin that works inside Steam. "
    "Turn them on one at a time.",
    "kept failing": "{name} kept failing in Steam's pages, so Framey took its changes there away. The rest of it still works.",
}
# In Framey's window, in the place of a plugin's panel.
PANEL = {
    "shown": "",
    "": "This plugin is starting inside Steam.",
    "no panel": "This plugin has no page of its own. It works inside Steam.",
    "no place": "Steam could not draw this page here. Close Framey and open it again.",
    "off": "This plugin does not run inside Steam right now.",
}
# A plugin's own code in Steam's windows, on its card in Framey: what is so now, and what one press does.
SCRIPTS = {
    "asked": "It wants to run its own code in Steam's windows. It waits for your answer.",
    "yes": "It may run its own code in Steam's windows. What that changed there stays until the headset restarts.",
    "no": "It may not run its own code in Steam's windows.",
    "hold": "Steam stopped working soon after this plugin ran its own code there. It may not do that until you say yes again.",
}
CHANGED = {  # (its pages, its windows)
    (False, False): "",
    (True, False): "change Steam's pages",
    (False, True): "change Steam's windows",
    (True, True): "change Steam's pages and windows",
}
UNSEEN = "Framey cannot see or undo that, and it can reach your login."
MOST = 6  # Of Steam's pages, on the card of one plugin
LEFT = "Restart the headset to clear what it may have left."
WAITING = {
    "new": "It works inside Steam, so Framey asks you first. Nothing of it runs until you answer.",
    "more": "Its new version asks for more of Steam than you said yes to. It is off until you answer.",
}
STEAM = {
    "restart": "Steam needs a restart to recover.",
    "silent": "Steam does not answer. Framey has stopped nothing.",
    "changes off": "Steam restarted twice within ten minutes, so plugins may not change its pages for now.",
}


@functools.cache
def _pages():
    table = Path(__file__).parent / "layout-table.json"
    return json.loads(table.read_text(encoding="utf-8"))["pages"]


UNENDED = (
    3  # So often something of a plugin did not end before its card says so. Once can be chance.
)


def changes(room):
    """What a room said of Steam's pages, for the plugin's card: {"changes", "lacks"}, each a list of names out of
    layout-table.json that the window has words for. An address without such a name stays as it is. "goes_on" is added when something of
    the plugin did not end when a page closed, again and again, so it may run many times by now. Or None."""
    said = {
        way: [_pages().get(at, at[:40]) for at in room["pages"][way][:MOST]]
        for way in ("changes", "lacks")
    }
    if room["menu"]:
        said["changes"].append("menu")
    if room["failures"].get("goodbye", 0) >= UNENDED:
        said["goes_on"] = True
    return said if any(said.values()) else None


def why(code, name="This plugin", part=""):
    return WHY[code].format(name=name, part=part)


def _may(asks, start="It may"):
    """For example: It may change Steam's pages, and use your games and your files. With a program that reaches further:
    It may change Steam's pages and windows, and use your games. Or: It may change Steam's windows, and use your files.
    From four on, "your" is said once, so that the whole list has room: your games, account, headset and files."""
    uses = [use for use in asks if use not in (PAGES, WINDOWS)]
    if len(uses) > 3:
        uses.sort(key=lambda use: use == OTHER)  # At the end, where nothing seems to belong to it.
        if uses[0].startswith("your "):
            uses[1:] = [use.removeprefix("your ").removeprefix("the ") for use in uses[1:]]
    listed = " and ".join(filter(None, [", ".join(uses[:-1]), *uses[-1:]]))
    changed = CHANGED[PAGES in asks, WINDOWS in asks]
    parts = [changed] * bool(changed) + ["use " + listed] * bool(uses)
    return "%s %s." % (start, ", and ".join(parts))


def still_allowed(uses, helper):
    """On the page of an update: what an earlier yes allows, so that it is not forgotten. The same in three lengths, the
    longest first: a long name leaves less room, and all of it stands under "All details". The shortest is, for example:
    It may still change Steam's windows, and more."""
    asks = [use for use in ORDER if use in uses] + ["your files"] * helper
    all_of_it, first = _may(asks, "It may still"), _may(asks[:1], "It may still")
    return [
        all_of_it + " If Framey finds that it wants more, it waits for your yes.",
        all_of_it,
        first if len(asks) == 1 else first[:-1] + ", and more.",
    ]


def _more(uses, several):
    """What the line above it cannot say in few words."""
    if WINDOWS in uses:
        if OTHER in uses:
            return "Your login and other parts of Steam too. Framey cannot undo it."
        return UNSEEN
    if OTHER in uses and several:
        return "Other parts of Steam too. Nothing limits it."
    return "Nothing stops it from doing more in Steam."


def script_question(name):
    """Before a plugin may run its own code in Steam's windows. In the shape of question()."""
    return {
        "title": name,
        "trust": "Only allow it if you trust its maker",
        "may": "It runs its own code in Steam's windows.",
        "more": UNSEEN,
        "out": [
            ["good", "Without it, the rest of the plugin works"],
            ["undo", "Take it back any time where you were asked"],
            ["update", "Changes may stay until the headset restarts"],
            ["sliders", "Settings, Advanced: Start without plugins"],
        ],
        "yes": "Yes, allow it",
        "no": "Not now",
        "answer": "own code in Steam's windows",
    }


def question(plugin):
    """The one question before a plugin's first time inside Steam. The window shows it on one screen without scrolling:
    "may" has two lines there, and everything else one."""
    asks = (*plugin.uses, *(["your files"] if plugin.helper else []))
    return {
        "title": plugin.name,
        "trust": "Only turn it on if you trust its maker",
        # The line below names "other parts of Steam".
        "may": _may([use for use in asks if use != OTHER or len(asks) == 1]),
        "more": _more(plugin.uses, len(asks) > 1),
        "out": [
            # The whole promise: code that a plugin leaves in Steam cannot be taken out, and while Steam is stuck, so is
            # Framey's window.
            ["good", "Framey tries to end a freeze of Steam"],
            ["update", "Steam stays stuck? Restart the headset"],
            ["undo", "Turn it off any time on the first screen"],
            ["update", "Changes may stay until the headset restarts"],
            ["sliders", "Settings, Advanced: Start without plugins"],
        ],
        "yes": "Yes, turn it on",
        "no": "Not now",
        # Comes back with the yes, so that a yes counts only for what was shown.
        "answer": "|".join([*asks, *([plugin.code] if plugin.code else [])]),
        "elsewhere": "%s works inside Steam, so Framey asks first. Turn it on from Framey's first screen."
        % plugin.name,
    }
