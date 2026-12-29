"""Answers the questions of a file picker for a Decky plugin, inside that plugin's own helper.

Framey's service never offers the person's home folder to a page. The helper can open it anyway,
as on a Deck, so it lists the folders with the rights it already has and gives nobody new ones.
"""

import os
from pathlib import Path

DECK = os.path.join("/home", "deck")  # Many plugins have this written into them.
SHOWN = 500  # As many as Framey's picker shows.


class Fault(Exception):
    """A code and the words for the person."""


def _places(home):
    """The folders where the picker can start, by the name that the person sees."""
    found = {"Home": Path(home)}
    drives = Path("/run/media", Path(home).name)
    if drives.is_dir():
        found["Drives"] = drives
    return found


def _start(places, wanted):
    """Where in `places` the folder a plugin asks for is, or as near to it as exists."""
    home = str(places["Home"])
    if type(wanted) is str and "\0" not in wanted and wanted:
        if wanted == "~" or wanted.startswith("~/"):
            wanted = home + wanted[1:]
        elif (wanted + "/").startswith(DECK + "/") and not os.path.lexists(DECK):
            wanted = home + wanted[len(DECK) :]
        folder = os.path.realpath(wanted)
        while not os.path.isdir(folder):
            folder = os.path.dirname(folder)
        for name, place in places.items():
            base = os.path.realpath(place)
            if folder == base or folder.startswith(base + os.sep):
                return {"root": name, "path": folder[len(base) + 1 :]}
    return {"root": "Home", "path": ""}


def _inside(places, asked):
    """The folder or file that is meant, with links resolved, and never outside its place."""
    root, path = asked.get("root"), asked.get("path", "")
    if root not in places:
        raise Fault("bad_root", "That location is not available")
    if type(path) is not str or "\0" in path or ".." in path.split("/") or path.startswith("/"):
        raise Fault("bad_path", "That path is not valid")
    base = os.path.realpath(places[root])
    real = os.path.realpath(os.path.join(base, path))
    if real != base and not real.startswith(base + os.sep):
        raise Fault("outside_root", "That folder is outside this location")
    return real, os.path.join(places[root], path) if path else str(places[root])


def _entries(folder, asked):
    ends = tuple("." + str(end).lstrip(".").lower() for end in asked.get("exts") or ())
    for entry in os.scandir(folder):
        if entry.name.startswith(".") and asked.get("hidden") is not True:
            continue
        try:
            is_folder = entry.is_dir()
            kind = "dir" if is_folder else "file" if entry.is_file() else "other"
            size = entry.stat().st_size if kind == "file" else None
        except OSError:
            is_folder, kind, size = False, "other", None  # For example a link to nothing.
        if (
            is_folder
            or not asked.get("dirs_only")
            and (not ends or entry.name.lower().endswith(ends))
        ):
            yield {"name": entry.name, "type": kind, "size": size}


def _list(places, asked):
    """One folder, as Framey's picker expects it. Without a place: only which places there are."""
    if asked.get("root") is None:
        roots = [{"id": name, "label": name} for name in places]
        empty = {"root": "", "path": "", "parent": None, "entries": [], "truncated": False}
        return {**empty, "roots": roots}
    folder, _ = _inside(places, asked)
    try:
        found = sorted(
            _entries(folder, asked), key=lambda e: (e["type"] != "dir", e["name"].casefold())
        )
    except PermissionError:
        raise Fault("denied", "That folder cannot be opened") from None
    except OSError:
        raise Fault("not_found", "That folder was not found") from None
    path = asked.get("path", "")
    return {
        "root": asked["root"],
        "path": path,
        "parent": path.rpartition("/")[0] if path else None,
        "entries": found[:SHOWN],
        "truncated": len(found) > SHOWN,
    }


def answer(question, home):
    """One question of decky-files.js, with one of three names:

    {"start": folder} gives {"root", "path"}; {"list": {"root", "path", ...}} gives a folder as
    Framey's picker expects it; {"chosen": {"root", "path"}} gives {"path", "realpath"}.
    """
    places = _places(home)
    try:
        if "start" in question:
            return _start(places, question["start"])
        asked = question.get("list", question.get("chosen"))
        if not isinstance(asked, dict):
            raise Fault("bad_request", "That question is not known")
        if "list" in question:
            return _list(places, asked)
        real, shown = _inside(places, asked)
        return {"path": shown, "realpath": real}
    except Fault as fault:
        return {"error": fault.args[1], "code": fault.args[0]}
