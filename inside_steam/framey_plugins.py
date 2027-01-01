"""Plugins made for Framey, as one kind of plugin in rooms (see decky_plugins.py for the other). Their part inside Steam is
one file of their folder, named in plugin.json: "steam": "steam.js". It goes to the room as text, and framey-room.js,
which every page has, begins it."""

import asyncio
import json
import os
from pathlib import Path

from .home import PAGES
from .shown import SCRIPTS, digest

MOST = 256 << 10  # Bytes of that file
ALWAYS = (PAGES,)  # That is what the file is for.


def _part(folder):
    """The name of that file in the plugin's folder. fy_rooms.part() has looked at it. Raises OSError or ValueError."""
    about = json.loads((Path(folder) / "plugin.json").read_text(encoding="utf-8"))
    name = about.get("steam") if isinstance(about, dict) else None
    if not isinstance(name, str):
        raise ValueError("this plugin has no part inside Steam")
    return name


def _files(folder):
    lost = []
    for at, folders, names in os.walk(folder, onerror=lost.append):
        folders[:] = sorted(
            it for it in folders if it not in ("__pycache__", ".git", "node_modules")
        )
        here = Path(at)
        for name in sorted(names):
            path = here / name
            if path.suffix == ".py" or path.suffix in SCRIPTS:
                yield path.relative_to(folder).as_posix(), path, not path.is_symlink()
    if lost:
        yield "", None, False


def read(folder):
    """All of its code. What it asks for of Steam is read from its part inside Steam: the rest cannot reach that."""
    folder = Path(folder).resolve()
    part = _part(folder)
    return digest(
        _files(folder), (folder / part).is_file(), (folder / "backend.py").is_file(), part.__eq__
    )


def reaches_windows(folder):
    """Whether its program works on Steam's windows by itself. Nobody has looked for that in one made for Framey."""
    return False


def main_files(folder):
    """What tells from outside that its code is another one."""
    return [Path(folder) / it for it in ("plugin.json", _part(folder), "main.js", "backend.py")]


def script():
    return ""


def _text(folder):
    path = Path(folder) / _part(folder)
    if path.stat().st_size > MOST:
        raise ValueError("steam.js is over 256 KB")
    return path.read_text(encoding="utf-8")


async def opening(host, pid):
    """What room-host.js needs to open this plugin's room. Raises ValueError or OSError."""
    folder = host.plugin_dir(pid)
    name = (host.manifest(folder) or {}).get("name", pid)
    return {"name": name, "code": await asyncio.to_thread(_text, folder)}


def end(host, pid, all_read=False):
    pass
