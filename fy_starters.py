"""The cards that show what a plugin can do, and the plugin folder that is made from one.

A card is one file in `starters/`. What the person sees, what runs when they try it, and what
they get when they make a plugin from it are all that same file.
"""

import json
import re

FOLDER = "starters"
SCRIPT, PROGRAM = "main.js", "backend.py"
ID = re.compile(r"[a-z0-9-]{1,32}")


def _index(host):
    try:
        rows = json.loads((host.ROOT / FOLDER / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in rows if isinstance(r, dict) and ID.fullmatch(str(r.get("id")))]


def files(host, card):
    """{name in the plugin: its text} for one card. A card without a script cannot run."""
    found = {}
    for name, source in ((SCRIPT, card + ".js"), (PROGRAM, card + ".py")):
        try:
            found[name] = (host.ROOT / FOLDER / source).read_text(encoding="utf-8")
        except FileNotFoundError:
            pass
    return found


def cards(host):
    """Every card, with its code. One whose file cannot be read is left out, not shown broken."""
    out = []
    for row in _index(host):
        try:
            code = files(host, row["id"])
        except (OSError, ValueError):
            continue
        if SCRIPT in code:
            out.append({**row, "code": code})
    return out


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
    code = files(host, card)
    if SCRIPT not in code:
        raise LookupError("no such card")
    code["plugin.json"] = json.dumps(about, indent=2, ensure_ascii=False) + "\n"
    for filename, text in code.items():
        with open(folder / filename, "x", encoding="utf-8") as f:
            f.write(text)
