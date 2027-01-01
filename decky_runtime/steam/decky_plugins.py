"""Decky plugins, as one kind of plugin in rooms (see framey_plugins.py for the other): which files are its code, what their
rooms need beside the rest, and the address on this computer from which a room takes that code, as long as it needs it.

The plugin's own file and what the import found out about it stand in the main.js that Framey wrote (wrapper.py)."""

import asyncio
import json
import os
import re
from pathlib import Path

from .. import code, own_files, wrapper
from . import style_names
from ..compat import steam_door
from inside_steam import page_code
from inside_steam.shown import SCRIPTS, digest

HERE = Path(__file__).parent
# What Framey's window uses for Decky plugins too. There runtime.py joins them, with a drawing library of Framey's own.
COMPAT = (
    "assets navigation places menus sidebar bridge toasts files streams door routes dialogs names tabs fields reorder looks icon "
    "buttons controls frame world notice old-calls host"
).split()
ONLY_ROOMS = "part-views room-pages kept-page decky-room".split()

HELPER = 10  # Seconds. As long as Framey gives a helper to start.


# Framey's own, see wrapper.py: its window runs the first, and the second starts the program.
STARTED = ("main.js", "backend.py")
ALWAYS = ()  # What such a plugin asks for is read from its code alone.


def _files(package, dist):
    """(name, path, whether it lies in the plugin's own folder); a path of None is something that cannot be looked into."""
    lost = []
    for top in (package, *([dist] if dist.is_symlink() else [])):
        for at, folders, names in os.walk(top, onerror=lambda problem: lost.append(problem)):
            folders[:] = sorted(name for name in folders if name != "__pycache__")
            here = Path(at)
            for name in folders:
                if (here / name).is_symlink():
                    yield (here / name).relative_to(package).as_posix(), None, False
            for name in sorted(names):
                path = here / name
                if path.suffix == ".py" or path.suffix in SCRIPTS and here.is_relative_to(dist):
                    yield path.relative_to(package).as_posix(), path, not path.is_symlink()
    if lost:
        yield "", None, False


def _all_files(package, dist):
    for name in STARTED:
        path = package.parent.parent / name
        if os.path.lexists(path):
            yield "../../" + name, path, not path.is_symlink()
    yield from _files(package, dist)


def read(folder):
    """All of its code. Reads files, so call it from a thread where that matters."""
    package = Path(folder).resolve() / "vendor" / "decky"
    dist = package / "dist"
    whole = package.resolve() == package and (dist / "index.js").is_file()
    # What a plugin asks for is read from its own scripts. main.js holds a copy of them among Framey's words.
    return digest(
        _all_files(package, dist),
        whole,
        (package / "main.py").is_file(),
        asks=lambda name: not name.startswith("../"),
    )


def reaches_windows(folder):
    """Whether its program works on Steam's windows by itself, past the room. Not known counts as yes."""
    try:
        return steam_door.installed(Path(folder).resolve() / "vendor" / "decky")
    except OSError:
        return True


def main_files(folder):
    """What tells from outside that its code is another one."""
    package = Path(folder) / "vendor" / "decky"
    main = (package / "dist" / "index.js", package / "main.py")
    return (package, package / "dist", *main, *(Path(folder) / it for it in STARTED))


def script():
    """What brings this kind into Steam's page: a value for the host's learn()."""
    paths = [HERE.parent / "compat" / ("decky-%s.js" % name) for name in COMPAT]
    paths += [page_code.HERE / "find-parts.js"]
    paths += [HERE / (name + ".js") for name in ONLY_ROOMS]
    # The names of Steam's styles go as text: each room makes its own objects of it.
    lists = json.dumps(style_names.lists())
    return page_code.joined(
        paths, "return { decky: given => createFrameyDeckyRoom(given, %s) };" % lists
    )


async def _large_files(host, pid):
    """Where this plugin's files are served, or "". Then the plugin says itself what is missing."""
    try:
        asked = host.backend(pid, "framey_streams", {"streams": True})
        return (await asyncio.wait_for(asked, HELPER)).get("address") or ""
    except Exception:
        return ""


async def opening(host, pid):
    """What room-host.js needs to open this plugin's room. Raises ValueError or OSError."""
    try:
        return await _opening(host, pid)
    except (code.CodeError, code.fy_code_http.ModuleError) as problem:
        raise ValueError(problem.code) from None


async def _opening(host, pid):
    main = host.plugin_dir(pid) / "main.js"
    about = wrapper.descriptor(await asyncio.to_thread(main.read_text, encoding="utf-8"))
    text, several = about.pop("source"), about.pop("moduleGraph", None)
    if several is True or isinstance(several, dict) and several.get("required") is True:
        text = None
    elif about["format"] not in ("esm", "modern"):
        # An older kind of file, which is no module: its last value is the plugin.
        text = "export default (0, eval)(%s);\n" % json.dumps(text)
    if text:
        text = own_files.in_text(text, about["name"], about.get("assets"))
    if text and about.get("streams"):
        address = await _large_files(host, pid)
        text = text.replace(wrapper.DECKY, address + "/plugins/") if address else text
    return {
        "url": await code.for_room(host, pid, text),
        "format": "esm",
        **{
            name: about[name]
            for name in ("name", "apiVersion", "rpcResultVersion", "streams", "door", "assets")
            if about.get(name)
        },
    }


def end(host, pid, all_read=False):
    code.end_room(host, pid, all_read)


NEED_ROOMS = set("567D")  # Of the steps in known.js: what a plugin gets from its room


def judged(digest, rooms):
    """What the Store says about exactly this package, from the Store's own table: "should", "tried", "later" or "never". "" for a
    package that nobody has judged, and for one that only waited for `rooms` while there are some: nobody has seen it work."""
    table = (HERE.parent / "frontend" / "known.js").read_text(encoding="utf-8")
    line = re.search(r"^%s (\S+)" % re.escape(digest[:12].lower()), table, re.M)
    if not line or len(digest) < 12:
        return ""
    needs = line[1]
    if said := re.fullmatch(r"(ok|tried|later)(D?)", needs):
        if said[2] and not rooms:
            return "later"  # Somebody tried it, but it is let in only where Framey can ask.
        return "should" if said[1] == "ok" else said[1]
    elsewhere = table.partition("FRAMEY_DECKY_ELSEWHERE = ")[2].partition("}")[0]
    if re.search(r"^\t%s: " % needs[0], elsewhere, re.M):
        return "never"
    built = set(re.search(r'FRAMEY_DECKY_BUILT = "(\w*)"', table)[1])
    if set(needs) - (built | NEED_ROOMS if rooms else built):
        return "later"
    return "" if NEED_ROOMS & set(needs) else "should"
