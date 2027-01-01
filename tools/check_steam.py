"""After a SteamOS or Steam update: are the things Framey relies on still in Steam's files?

Reads installed files only. It never connects to Steam and changes nothing. A name
that is present may still behave differently; a name that is missing needs a look.
"""

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_platform as platform  # noqa: E402
from decky_runtime.steam import style_names  # noqa: E402

FILE_MAX = 64 * 1024 * 1024
NOT_ALONE = (
    "network",
    "library",
)  # Pages of the settings whose names are part of others, or stand only in a link.
PAGE_NAMES = (
    *(
        # "Close" alone is an ordinary word; Steam's scripts name this one in full.
        "Window.Close" if key == "WINDOW_CLOSE" else name
        for key, name in platform.PAGE_NAMES.items()
        # "URL" is one too, and what Framey uses in it has a name of its own.
        if key not in ("FOCUS_GETTERS", "ADDRESSES", "DRAWN")
    ),
    *platform.FOCUS_GETTERS,
    *platform.APP_CATEGORIES.values(),
    *(place.sign for place in platform.PLACES.values() if place.sign),
    *("/" + page for page in platform.PLACES["settings"].pages if page not in NOT_ALONE),
    platform.SHARED_TITLES[0],
    platform.OVERLAY_KEY,
    platform.MAIN_OVERLAY,
    platform.BAR_OVERLAY,
)
NEXT = """
Something Framey needs has changed. Framey still opens inside Steam in most cases, and nothing
here needs repairing by hand. What to do now:
  1. Open Framey and look for an update in Settings.
  2. If there is none, send this output to whoever maintains Framey. It holds only version
     numbers and the names above, nothing personal.
  3. To fix it yourself, see "Where to fix it" in docs/steamos-updates.md."""


LAYOUT = ROOT / "inside_steam/layout-table.json"


def layout_names(table=None):
    """What rooms for Decky plugins look for in Steam's page, from the same table that they use."""
    table = table or json.loads(LAYOUT.read_text(encoding="utf-8"))
    names = set(table["started"])
    # Steam puts the address of a page together from pieces. The last one that is a word is in one piece.
    for address in table["pages"]:
        names.add("/" + [it for it in address.split("/") if it and not it.startswith(":")][-1])
    for part in table["drawn"].values():
        names |= {name for signs in part.values() if isinstance(signs, list) for name in signs}
    for part in table["parts"].values():
        places = part.get("in_files") or part.get("path", "").split(".")
        texts = part.get("text", {}).values()
        names |= {
            *places,
            *part.get("first_of", ()),
            *part.get("has", ()),
            *part.get("code", ()),
            *texts,
        } - {""}
    return tuple(sorted(names))


def style_lists(folder, table=None):
    """The signs of the lists of style names that Decky has ready, if exactly one list does not have them now."""
    table = table or json.loads(LAYOUT.read_text(encoding="utf-8"))
    lists = style_names.read(folder)
    return [sign for sign in table["styles"].values() if sum(sign in names for names in lists) != 1]


def sound_numbers(folder, table=None):
    """The first of Steam's sounds that has another number now. Plugins play them by number."""
    names = (table or json.loads(LAYOUT.read_text(encoding="utf-8")))["sounds"]
    for data in style_names.loaded(folder):
        if b".%s=0]" % names[0].encode() in data:
            return [
                name for n, name in enumerate(names) if b".%s=%d]" % (name.encode(), n) not in data
            ][:1]
    return names[:1]


def whole(name):
    """Match a name, but not a longer name that contains it."""
    return re.compile(rb"(?<![\w$])" + re.escape(name.encode()) + rb"(?![\w$])")


def read(path):
    try:
        return path.read_bytes() if path.stat().st_size <= FILE_MAX else b""
    except OSError:
        return b""


def pages(folder):
    """Return (number of scripts read, names not found). Stops once every name is found."""
    left = {name: whole(name) for name in (*PAGE_NAMES, *layout_names())}
    left[platform.BAR_PICTURE] = re.compile(
        rb"""className:[^{};]{0,120}["'`]%s["'`]""" % platform.BAR_PICTURE.encode()
    )
    count = -1  # index.html is not a script.
    for data in style_names.loaded(folder):
        count += 1
        # The plain look first: the exact one alone takes many times longer on 98 MB of scripts.
        left = {
            name: pattern
            for name, pattern in left.items()
            if name.encode() not in data or not pattern.search(data)
        }
        if not left and count:
            break
    return max(count, 0), sorted(left)


def check(root="/", home=None):
    """Return (what, found, detail) for each group of assumptions."""
    root = pathlib.Path(root)
    home = pathlib.Path(home or pathlib.Path.home())
    steam = home / ".local/share/Steam"
    scripts, gone = pages(steam / "steamui")
    own = set(PAGE_NAMES) | {platform.BAR_PICTURE}
    groups = (
        ("Names inside Steam's pages", [name for name in gone if name in own]),
        ("Names that rooms for Decky plugins need", [n for n in gone if n in layout_names()]),
        ("Style names for Decky plugins", style_lists(steam / "steamui")),
        ("Numbers of Steam's sounds", sound_numbers(steam / "steamui")),
    )
    library = root / platform.OVERLAY_LIBRARY.lstrip("/")
    interface = "FnTable:" + platform.OVERLAY_INTERFACE.decode()
    has_interface = whole(interface).search(read(library.with_name("vrclient.so")))
    return [
        ("Steam's page scripts", scripts > 0, "" if scripts else "index.html names none"),
        *(
            (what, scripts > 0 and not lost, ", ".join(lost) if scripts else "not checked")
            for what, lost in groups
        ),
        (
            "Steam's debug switch",
            (steam / ".cef-enable-remote-debugging").is_file(),
            ".cef-enable-remote-debugging",
        ),
        ("SteamVR's library", library.is_file(), library.name),
        ("SteamVR's window interface", bool(has_interface), interface),
        *(
            (what, (root / place.lstrip("/")).is_file(), place)
            for what, place in (
                ("Link opener", platform.LINK_OPENER),
                ("Remote access", platform.SSH_SERVICE),
                ("Turning remote access on", platform.SSH_TURN_ON),
            )
        ),
    ]


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(" ".join("%s=%s" % pair for pair in platform.versions().items()))
    results = check()
    for what, found, detail in results:
        print("%-8s %s%s" % ("ok" if found else "MISSING", what, ": " + detail if detail else ""))
    if all(found for _, found, _ in results):
        return 0
    print(NEXT)
    return 1


if __name__ == "__main__":
    sys.exit(main())
