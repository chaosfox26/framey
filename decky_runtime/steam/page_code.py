"""The script that Framey puts into Steam's page with the first room: its files, in the order they need."""

import json
from pathlib import Path

HERE = Path(__file__).parent
# What Framey's window uses for Decky plugins too. There runtime.py joins them, with a drawing library of Framey's own.
COMPAT = (
    "assets navigation menus sidebar bridge toasts files streams routes dialogs names tabs fields reorder looks icon "
    "buttons controls frame world notice host"
).split()
ROOMS = (
    "find-parts layout careful patch-list page-changes room-guards steam-data room-api room-pages room room-host"
).split()


def files():
    return [HERE.parent / "compat" / ("decky-%s.js" % name) for name in COMPAT] + [
        HERE / (name + ".js") for name in ROOMS
    ]


def install(service, door="", more="{}"):
    """`service`: the number of this Framey. `door`: the name of the function that takes messages for calls.py."""
    table = (HERE / "layout-table.json").read_text(encoding="utf-8")
    code = "\n".join(path.read_text(encoding="utf-8") for path in files())
    return "(() => {\n%s\nreturn installFrameyRooms(%s, %s, { door: %s, ...%s });\n})()" % (
        code,
        json.dumps(service),
        table,
        json.dumps(door),
        more,
    )
