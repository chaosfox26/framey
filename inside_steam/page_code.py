"""The scripts that Framey puts into Steam's page: with the first room the host and all that rooms share, and with the
first plugin of a kind what only that kind needs. Each is its files, in the order they need."""

import json
from pathlib import Path

HERE = Path(__file__).parent
TABLE = "layout-table.json"
ROOMS = (
    "find-parts layout mistakes careful patch-list change-part page-entry own-pages page-changes steam-tabs steam-menus on-top steam-windows "
    "window-styles left-behind window-scripts own-windows quiet-parts room-guards steam-data pieces runs ../fy-headset ../fy-steam-news "
    "room-api framey-room room room-host"
).split()
# Strict: otherwise a plugin's function could ask who called it, and so get at Framey's, and Steam's window.
STRICT = '(() => {\n"use strict";\n%s\n%s\n})()'


def joined(paths, then):
    texts = [path.read_text(encoding="utf-8") for path in paths]
    if not all(map(str.strip, texts)):
        raise ValueError(
            "an empty file"
        )  # Otherwise it would only be missed later, in the middle of a plugin's work.
    return STRICT % ("\n".join(texts), then)


def files():
    return [*(HERE / (name + ".js") for name in ROOMS), HERE / TABLE]


def named(path):
    """As the card for repairs names it: from Framey's own folder, for one of them lies outside this one."""
    return path.resolve().relative_to(HERE.resolve().parent).as_posix()


def checks():
    """For each of these files, its name and a script that only parses it. An empty one is no script either."""
    for path in files():
        text = path.read_text(encoding="utf-8", errors="replace")
        body = text if path.suffix == ".js" else "return %s" % text
        # Without the last brackets it is a function that nobody calls.
        yield named(path), (STRICT % (body, "")).removesuffix("()") if text.strip() else "("


def install(service, door="", more="{}"):
    """`service`: the number of this Framey. `door`: the name of the function that takes messages for calls.py."""
    *scripts, table = files()
    table = table.read_text(encoding="utf-8")
    return joined(
        scripts,
        "return installFrameyRooms(%s, %s, { door: %s, ...%s });"
        % (json.dumps(service), table, json.dumps(door), more),
    )
