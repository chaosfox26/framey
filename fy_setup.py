"""Unusual setups: plugins kept in another folder, and how much is written to the logs.

Everything here has a usual value. A wrong one is named to the person, and Framey starts with the usual one.
"""

import json
import os
import re

LEVELS = ("debug", "info", "warning", "error")
LEVEL = "FRAMEY_LOG_LEVEL"  # Plugins' programs hear it this way; fy_store reads it.
FILE = "loader.json"
INSIDE = "Your plugins are in Framey's own folder, behind a link, and Framey replaces that folder. So nothing was changed. Move them to another place first."
MOVED = ("plugins", "store")  # An update takes these two along. Everything else is replaced.


def inside_itself(root):
    """Are plugins or a store really in Framey's own folder, or in a copy of it, behind a link?

    Framey and the Framey App delete such copies later. Only a link can lead there: framey.py takes
    the folders themselves along.
    """
    ours = re.compile(re.escape(root.name) + r"(\.(bak|new|next|aside.*))?")
    try:
        plugins = list((root / "plugins").iterdir())
    except OSError:
        plugins = []
    for link in [*(root / name for name in MOVED), *plugins]:
        try:
            end = link.resolve() if link.is_symlink() else root / "plugins"
            top, *rest = end.relative_to(root.parent).parts or [""]
        except (OSError, RuntimeError, ValueError):
            continue
        if ours.fullmatch(top) and not (top == root.name and rest and rest[0] in MOVED):
            return True
    return False


def left_in(root, link):
    """The older copy of Framey that has what LINK leads to, after a repair put the copy aside."""
    try:
        there = link.resolve().relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return None
    copies = sorted(root.parent.glob(root.name + ".*"))
    return next((c / there for c in copies if there.parts and (c / there).is_dir()), None)


def refusal(root):
    """The answer to whoever wants to replace Framey's folder now. Empty when nothing is in the way."""
    return {"error": INSIDE} if inside_itself(root) else {}


def unreadable(host):
    """conf_file() gives an empty answer for a damaged file, which looks like an empty file."""
    file = host.CONF.parent / FILE
    if not file.is_file() or host.conf_file(FILE):
        return False
    if not os.access(file, os.R_OK):
        return True
    try:
        return json.loads(host.read(file, 4097) or "{}") != {}
    except (ValueError, RecursionError):
        return True


def wrong(host):
    """What cannot be used as it is, in words for the window. An empty list is the usual case."""
    found = []
    if unreadable(host):
        may = os.access(host.CONF.parent / FILE, os.R_OK)
        text = "Framey %s read %s, so none of its choices are used."
        text = text % ("cannot" if may else "may not", FILE) + (
            " Look for a missing comma or quote." if may else ""
        )
        found.append({"key": "file", "text": text})
    settings = host.conf_file(FILE) or {}
    if "log_level" in settings and settings["log_level"] not in LEVELS:
        text = "log_level in %s must be debug, info, warning or error. Framey uses debug, the usual one."
        found.append({"key": "log_level", "text": text % FILE})
    root = host.ROOT.resolve()
    lost = host.PLUGINS.is_symlink() and not host.PLUGINS.is_dir()
    kept = left_in(root, host.PLUGINS) if lost else None
    if kept:
        text = "Your plugins are safe in %s, next to the framey folder. A repair put them aside, because they were in Framey's own folder. Move them to another place, make the link again and restart Framey."
        text = text % kept.relative_to(root.parent)
        found.append({"key": "inside", "text": text})
    elif lost:
        text = "Your plugins folder is a link to %s, which is not there now. Your plugins come back with it, after Framey starts again."
        found.append({"key": "folder", "text": text % os.readlink(host.PLUGINS)[:200]})
    elif host.PLUGINS.is_dir() and not os.access(host.PLUGINS, os.R_OK | os.X_OK):
        text = "Framey may not read your plugins folder, so it shows no plugins. Give yourself the right to read it."
        found.append({"key": "folder", "text": text})
    if not kept and inside_itself(root):
        text = "Your plugins are in Framey's own folder, behind a link. Every update replaces that folder, so Framey does not update until you move them to another place and make the link again."
        found.append({"key": "inside", "text": text})
    return found


def read_setup(host):
    """Once at the start, before the programs of plugins start."""
    level = (host.conf_file(FILE) or {}).get("log_level")
    if level in LEVELS:
        os.environ[LEVEL] = level
    for one in wrong(host):
        host.log("setup:", one["text"])
