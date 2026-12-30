"""Decide whether a Decky plugin may come in: by its flags, and by Framey's own two lists.

decide() is the front door; only the Store's page also gets HELD, notes() and rights(). A listed package was read
by a person, who found that it does its work without administrator rights, or which one right it needs
("administrator" in the list). Nothing here gives that right: modules/administrator does, after a yes.
"""

import json
import re
from pathlib import Path

LIST = Path(__file__).with_name("reviewed.json")
LIST_MAX = 65536
# Plugins kept out for now because of what they do, by name, so that a new version is kept out
# too. The Store's page gets this same list (frontend_bundle). Take one out when somebody has
# shown on a Frame that it does no harm.
HELD = {
    "muradeck": "It changes the picture of the whole screen, to correct a fault of one Steam Deck "
    "screen. Nobody has tried that on this headset",
    "quick user switcher": "It closes Steam by force and changes its sign-in files. Nobody has "
    "tried that on this headset",
    "autoflatpaks": "Framey does not run it for now. It needs another look first",
    "deckyparty file manager": "It opens your whole home folder to everybody on your network. It "
    "needs another look first",
    "decky lsfg-vk": "It changes how games draw, with parts made for PCs. Nobody has tried that on "
    "this headset",
    "decky-spoofdpi": "Steam has no internet while its program is not running",
}
# "debug" reloads a plugin its author edits. Decky looks only for exactly "root", so "_root"
# has always meant an ordinary user, and nothing reads the other two.
HARMLESS = frozenset(("debug", "_debug", "_root", "global-dfl"))
RIGHTS = ("network",)  # As in modules/administrator/units.py.
_SHA = re.compile(r"[0-9a-f]{64}\Z")


def _answer(code, note="", right=""):
    allowed = code in ("ok", "reviewed", "administrator")
    return {"allowed": allowed, "code": code, "note": note, "right": right}


def _quoted(value):
    """Words from a package, short and on one line, so they cannot disguise the sentence."""
    text = "".join(character if character.isprintable() else "?" for character in str(value))
    return '"' + (text if len(text) <= 60 else text[:57] + "...") + '"'


def _packages():
    """Framey's list by fingerprint. A list that cannot be read lets nobody in."""
    try:
        with LIST.open("rb") as stream:
            raw = stream.read(LIST_MAX + 1)
        value = json.loads(raw) if len(raw) <= LIST_MAX else None
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(value, dict) or value.get("schema") != 1:
        return {}
    packages = value.get("packages")
    return packages if isinstance(packages, dict) else {}


def notes():
    """What the person has to know about each listed package, by its fingerprint."""
    answers = {sha256: _reviewed(sha256) for sha256 in _packages()}
    return {sha256: answer["note"] for sha256, answer in answers.items() if answer["allowed"]}


def rights():
    """Which right a listed package needs, by its fingerprint. Only packages that need one."""
    answers = {sha256: _reviewed(sha256) for sha256 in _packages()}
    return {sha256: answer["right"] for sha256, answer in answers.items() if answer["right"]}


def _reviewed(sha256):
    """The answer for a package that asks for administrator rights."""
    packages = _packages()
    if not isinstance(sha256, str) or not _SHA.match(sha256) or sha256 not in packages:
        return _answer("root", "It asks for administrator rights, which Framey does not give")
    entry = packages[sha256]
    note = entry.get("note") if isinstance(entry, dict) else None
    if not isinstance(note, str) or not note:
        return _answer("bad_review", "Framey's list has something it cannot use for this package")
    right = entry.get("administrator", "")
    if not right:
        return _answer("reviewed", note)
    if right not in RIGHTS:
        return _answer("root", "It asks for administrator rights that Framey cannot give yet")
    return _answer("administrator", note, right)


def decide(flags, sha256="", name=""):
    """May a package with these flags, this fingerprint and this name be used?

    Returns "allowed", a fixed "code", a "note" for the person (when refused: the reason), and the "right" that
    it needs as administrator, or "".
    """
    held = HELD.get(" ".join(name.split()).casefold()) if isinstance(name, str) else None
    if held:
        return _answer("held", "Not yet: " + held)
    if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
        return _answer("bad_flags", "Its list of special requests is damaged")
    for flag in flags:
        if flag != "root" and flag not in HARMLESS:
            return _answer("unknown_flag", "It asks for something Framey lacks: " + _quoted(flag))
    return _reviewed(sha256) if "root" in flags else _answer("ok")
