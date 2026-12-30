"""The scripts that Framey puts into Steam's page: with the first room the host and all that rooms share, and with the
first plugin of a kind what only that kind needs. Each is its files, in the order they need."""

import json
from pathlib import Path

HERE = Path(__file__).parent
ROOMS = (
    "find-parts layout mistakes careful patch-list change-part page-changes steam-tabs on-top steam-windows "
    "window-styles window-scripts quiet-parts room-guards steam-data room-api framey-room room room-host"
).split()
# Strict: otherwise a plugin's function could ask who called it, and so get at Framey's, and Steam's window.
STRICT = '(() => {\n"use strict";\n%s\n%s\n})()'


def joined(paths, then):
    return STRICT % ("\n".join(path.read_text(encoding="utf-8") for path in paths), then)


def install(service, door="", more="{}"):
    """`service`: the number of this Framey. `door`: the name of the function that takes messages for calls.py."""
    table = (HERE / "layout-table.json").read_text(encoding="utf-8")
    return joined(
        [HERE / (name + ".js") for name in ROOMS],
        "return installFrameyRooms(%s, %s, { door: %s, ...%s });"
        % (json.dumps(service), table, json.dumps(door), more),
    )
