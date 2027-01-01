"""The cards that show what a plugin can do, and the plugin folder that is made from one.

A card is one file in `starters/`. What the person sees, what runs when they try it, and what
they get when they make a plugin from it are all that same file. An installed Framey reads them
from one file that holds them all, a line for each card: tools/pack_cards.py makes it.
"""

import json
import re

FOLDER = "starters"
FILE = FOLDER + "/cards.jsonl"
SCRIPT, PROGRAM = "main.js", "backend.py"
ID = re.compile(r"[a-z0-9-]{1,32}")


def _card(line):
    """The card on this line, or None if the line is damaged. A card without a script cannot run."""
    try:
        card = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(card, dict) or not ID.fullmatch(str(card.get("id"))):
        return None
    code = card.get("code")
    if not isinstance(code, dict) or not {SCRIPT} <= set(code) <= {SCRIPT, PROGRAM}:
        return None
    return card if all(isinstance(text, str) for text in code.values()) else None


def _packed(host):
    """The one file. In a git checkout it is made anew, so whoever changes a card sees it at once."""
    tool = host.ROOT / "tools/pack_cards.py"
    if (host.ROOT / ".git").exists() and tool.is_file():
        import runpy  # Only whoever changes Framey needs it, so no headset loads it.

        try:
            return runpy.run_path(str(tool))["pack"](host.ROOT / FOLDER)
        except Exception as error:  # A mistake in a card that is being written.
            host.log("the cards are those of %s, because of a mistake in one:" % FILE, error)
    try:
        return (host.ROOT / FILE).read_bytes()
    except OSError:
        return b""


def read(host):
    """(Every card with its code: {name in the plugin: its text}, whether none was damaged or lost.)"""
    lines = _packed(host).split(b"\n")
    end = lines.pop()  # Each line ends with \n, so something here is a line that was cut off.
    found = [_card(line) for line in lines]
    return [card for card in found if card], bool(found) and all(found) and not end


def cards(host):
    """Every card. A damaged one is left out."""
    return read(host)[0]


def write(host, folder, card, pid, name):
    """Fill an empty folder with a plugin of its own, made from this card."""
    about = {
        "id": pid,
        "name": name,
        "short": name.split(" ")[0],
        "version": "1.0.0",
        "api": host.API_GENERATION,
        "framey": {"min": host.VERSION},
        "platform": ["linux-aarch64", "linux-x86_64"],
    }
    code = next((c["code"] for c in cards(host) if c["id"] == card), None)
    if code is None:
        raise LookupError("no such card")
    code["plugin.json"] = json.dumps(about, indent=2, ensure_ascii=False) + "\n"
    for filename, text in code.items():
        with open(folder / filename, "x", encoding="utf-8") as f:
            f.write(text)
