"""Decide whether a Decky plugin may come in, by its flags, and whether it asks for administrator rights.

decide() and right() are the front door; only the Store's page also gets HELD and notes(). A plugin with the flag "root"
comes in like any other and runs without these rights. Its card has a switch for them, off at first: see fy_admin.py.
"""

import json
from pathlib import Path

# What a person who read these packages has to tell whoever installs one. It lets nobody in and keeps nobody out.
LIST = Path(__file__).with_name("reviewed.json")
LIST_MAX = 65536
# Plugins kept out for now because of what they do, by name, so that a new version is kept out
# too. The Store's page gets this same list (frontend_bundle). Take one out when somebody has
# shown on a Frame that it does no harm.
HELD = {
    "muradeck": "It changes the picture of the whole screen, to correct a fault of one Steam Deck "
    "screen. Nobody has tried that on this headset",
    # Tried with made-up files on 31 December 2026: cut off between emptying and writing, the list is empty.
    "quick user switcher": "To switch, it empties Steam's list of accounts and writes it anew. If the headset "
    "stops in that moment, everybody on it has to sign in to Steam again",
    # Its helper starts (steam/injector.py is for it). In a room, steam-data.js refuses CreateBrowserView.
    "web browser": "It shows websites in a window of Steam's own. Framey cannot give a plugin such a window yet, and "
    "without it nothing opens",
    "autoflatpaks": "Framey does not run it for now. It needs another look first",
    "deckyparty file manager": "While it is on, whoever on your network has its password can read, "
    "change and delete all of your home folder. It needs another look first",
    "decky lsfg-vk": "It adds pictures between those of a game, with a part made for PCs and the program "
    "Lossless Scaling. Nobody has tried that on this headset",
    "decky-spoofdpi": "Steam has no internet while its program is not running",
}
# These bring new files of their own over those that Framey checked. In Framey they keep the files they have.
RENEW_THEMSELVES = frozenset(("varta",))
# "debug" reloads a plugin its author edits. Decky looks only for exactly "root", so "_root"
# has always meant an ordinary user, and nothing reads the other two.
HARMLESS = frozenset(("debug", "_debug", "_root", "global-dfl"))
RIGHT = "backend"  # Its whole backend, as in Decky Loader. The word of fy_admin_entry.py.


def _answer(code, note="", right=""):
    return {"allowed": code in ("ok", "administrator"), "code": code, "note": note, "right": right}


def _plain(name):
    return " ".join(name.split()).casefold() if isinstance(name, str) else ""


def renews_itself(name):
    return _plain(name) in RENEW_THEMSELVES


def _quoted(value):
    """Words from a package, short and on one line, so they cannot disguise the sentence."""
    text = "".join(character if character.isprintable() else "?" for character in str(value))
    return '"' + (text if len(text) <= 60 else text[:57] + "...") + '"'


def notes():
    """What the person has to know about each package that somebody read, by its fingerprint."""
    try:
        with LIST.open("rb") as stream:
            raw = stream.read(LIST_MAX + 1)
        value = json.loads(raw) if len(raw) <= LIST_MAX else {}
        packages = value["packages"] if value["schema"] == 1 else {}
        found = {sha256: entry["note"] for sha256, entry in packages.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}
    return {sha256: note for sha256, note in found.items() if isinstance(note, str) and note}


def right(flags):
    """The right that a package with these flags asks for, or "". Decky Loader reads the same flag."""
    return RIGHT if isinstance(flags, list) and "root" in flags else ""


def decide(flags, sha256="", name=""):
    """May a package with these flags, this fingerprint and this name be used?

    Returns "allowed", a fixed "code", a "note" for the person (when refused: the reason), and the "right" that
    it asks for, or "".
    """
    held = HELD.get(_plain(name))
    if held:
        return _answer("held", "Not yet: " + held)
    if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
        return _answer("bad_flags", "Its list of special requests is damaged")
    for flag in flags:
        if flag != "root" and flag not in HARMLESS:
            return _answer("unknown_flag", "It asks for something Framey lacks: " + _quoted(flag))
    asks = right(flags)
    if not asks:
        return _answer("ok")
    return _answer("administrator", notes().get(sha256, "") if sha256 else "", asks)
