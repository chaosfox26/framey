"""One's own plugins, from the first press to "It's ready".

A plugin that is being made lives in `plugins/TEST/<id>`, where Framey loads nothing by itself.
It runs there as a guest (fy_guest) called `test-<id>`, with settings of its own. When it is
ready its folder moves to `plugins/<id>`, among the others.
"""

import json
import os
import re
import shutil
import tempfile
import unicodedata

import fy_guest
import fy_starters

ROOM = "TEST"
PREFIX = "test-"
NAME_MAX = 40
ID_MAX = 32 - len(PREFIX)
LOG_MAX = 12_000
LINE_MAX = 90

NAME = "Give it a name first, up to 40 letters."
TAKEN = "You already have a plugin with that name."
NOT_SAVED = "It could not be saved. The headset may be full. Nothing was changed."
GONE = "This plugin is not in the test room any more."
PAUSED = "Plugins are turned off right now. Start them again first."
UNREADABLE = "Framey cannot read this plugin's plugin.json."
NO_PAGE = {
    "error": "This file is missing or cannot be read. It is what your plugin shows.",
    "code": "damaged",
    "file": "main.js",
}
BUSY_NAME = "Another plugin is called %s. Change the name of one of the two first."
NO_LOG = "Nothing has been written yet."
NOT_READ = "The log cannot be read, because a part of Framey is missing."
# How a plugin gets into the Store. The release changes experimental to main, as in fy_catalog.py.
GUIDE = "https://github.com/chaosfox26/framey/blob/experimental/docs/get-listed.md"


def _room(host):
    return host.PLUGINS / ROOM


def _find(host, pid):
    """The folder of one's own plugin, or None. A name that is not an id finds nothing."""
    if not (isinstance(pid, str) and len(pid) <= ID_MAX and host.ok_id(pid)):
        return None
    folder = _room(host) / pid
    return folder if folder.is_dir() and not folder.is_symlink() else None


def _name(folder):
    try:
        found = json.loads((folder / "plugin.json").read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        found = None
    return found if isinstance(found, str) and found else folder.name


def _id(name):
    """Letters without their accents, small, with - between the words."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[: ID_MAX - 3].strip("-")


def _allowed(host, pid):
    """Only plugins made for Framey 1.0 keep a name that one of Framey's own pages took later."""
    return host.ok_id(pid) and pid not in host.RESERVED_IDS


def _free(host, pid):
    places = (host.PLUGINS / pid, _room(host) / pid, host.PLUGINS / (PREFIX + pid))
    return _allowed(host, pid) and not any(os.path.lexists(p) for p in places)


def _another(host, name, pid):
    """A name like this one that is still free."""
    if not _allowed(host, pid):
        return "My " + name
    words = re.sub(r" \d+$", "", name)
    base = _id(words) or pid
    number = next(n for n in range(2, 1000) if _free(host, "%s-%d" % (base, n)))
    return "%s %d" % (words[: NAME_MAX - 4], number)


async def own_make(host, arg):
    arg = arg if isinstance(arg, dict) else {}
    name = arg.get("name")
    name = " ".join(name.split()) if isinstance(name, str) else ""
    if not name or len(name) > NAME_MAX or not name.isprintable():
        return {"error": NAME, "code": "name"}
    pid = _id(name)
    if not pid:  # A name in letters that an id cannot have. The plugin still carries the name.
        pid = next(
            p
            for p in ("my-plugin", *("my-plugin-%d" % n for n in range(2, 1000)))
            if _free(host, p)
        )
    if not _free(host, pid):
        return {"error": TAKEN, "code": "taken", "try": _another(host, name, pid)}
    folder = _room(host) / pid
    made = None
    try:
        _room(host).mkdir(parents=True, exist_ok=True)
        made = _room(host) / os.path.basename(tempfile.mkdtemp(prefix=".stage-", dir=_room(host)))
        fy_starters.write(host, made, arg.get("card"), pid, name)
        made.chmod(0o755)
        made.rename(folder)
    except LookupError:
        shutil.rmtree(made, ignore_errors=True)
        return {"error": fy_guest.GONE, "code": "no_card"}
    except OSError as e:
        host.log("a new plugin could not be written:", e)
        if made:
            shutil.rmtree(made, ignore_errors=True)
        return {"error": NOT_SAVED, "code": "not_saved"}
    return {"ok": True, **_about(host, folder)}


def _about(host, folder):
    path = str(folder)
    home = str(host.HOME)
    if path.startswith(home + "/"):
        path = "~" + path[len(home) :]
    return {"id": folder.name, "name": _name(folder), "path": path}


async def own_list(host, _=None):
    folders = [_find(host, p.name) for p in host.entries(_room(host))]
    # Inside Steam's page nothing can end a plugin that hangs (see fy_guest), and the window says so.
    return {"plugins": [_about(host, f) for f in folders if f], "inside": host.ui_name() != "panel"}


def _damaged(folder):
    """Why its plugin.json cannot be read, and on which line."""
    try:
        json.loads((folder / "plugin.json").read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return {"error": e.msg, "code": "damaged", "file": "plugin.json", "line": e.lineno}
    except (OSError, ValueError):
        pass
    return {"error": UNREADABLE, "code": "damaged"}


async def _start(host, pid, fresh):
    folder = _find(host, pid)
    if not folder:
        return {"error": GONE, "code": "gone"}
    if host.safe() or host.unreadable():
        return {"error": PAUSED, "code": "paused"}
    guest = fy_guest.Guest(PREFIX + pid, folder)
    if os.path.lexists(host.PLUGINS / guest.pid):
        return {"error": BUSY_NAME % guest.pid, "code": "taken"}
    if fy_guest.no_page(folder):
        return dict(NO_PAGE)
    if fresh:
        await fy_guest.stop(host)
        host.purge(guest.pid)
    if not await fy_guest.run(host, guest):
        return _damaged(folder)
    return {"id": guest.pid, "name": _name(folder)}


async def own_start(host, pid):
    return await _start(host, pid, False)


async def own_fresh(host, pid):
    return await _start(host, pid, True)


async def own_watch(host, on):
    """Load it again each time one of its files is saved, for as long as it is open."""
    if type(on) is not bool:
        return {"error": "Say on or off", "code": "bad_value"}
    return fy_guest.watch(host, on)


async def own_log(host, pid):
    if not _find(host, pid):
        return {"error": GONE, "code": "gone"}
    reader = host.use("fy_logs")
    if not reader:
        return {"error": NOT_READ, "code": "not_read"}
    logs = host.dirs(PREFIX + pid).logs
    parts = []
    for name in reader.FILES.values():
        try:
            words = reader.end(logs / name, LOG_MAX // 2).strip()
        except OSError:
            continue
        if words:
            parts.append(name + "\n" + words)
    words = "\n\n".join(parts).replace(str(_room(host) / pid) + "/", "")
    return {"text": words.replace(str(host.HOME), "~") or NO_LOG}


async def own_line(host, arg):
    """One line of one of its files, to show where a mistake is. Anything else gives nothing."""
    arg = arg if isinstance(arg, dict) else {}
    folder, name, number = _find(host, arg.get("id")), arg.get("file"), arg.get("line")
    text = ""
    known = isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-]+\.(js|py|json)", name)
    if folder and known and type(number) is int and number > 0:
        try:
            lines = (folder / name).read_text(encoding="utf-8").splitlines()
            text = lines[number - 1].strip()[:LINE_MAX]
        except (OSError, ValueError, IndexError):
            pass
    return {"text": text}


async def own_ready(host, arg):
    arg = arg if isinstance(arg, dict) else {}
    pid = arg.get("id")
    folder = _find(host, pid)
    if not folder:
        return {"error": GONE, "code": "gone"}
    if not host.manifest(folder):
        return _damaged(folder)
    if fy_guest.no_page(folder):
        return dict(NO_PAGE)
    if os.path.lexists(host.PLUGINS / pid):
        return {"error": BUSY_NAME % pid, "code": "taken"}
    await fy_guest.stop(host)
    name = _name(folder)
    try:
        folder.rename(host.PLUGINS / pid)
    except OSError as e:
        host.log("a finished plugin could not be moved:", e)
        return {"error": NOT_SAVED, "code": "not_saved"}
    installs = host.use("fy_install")
    if installs:
        installs.arrived(host, pid)
    if arg.get("keep") is True:
        _hand_over(host, pid)
    host.purge(PREFIX + pid)
    settings = host.settings()
    if pid in settings["disabled"]:
        settings["disabled"] = [x for x in settings["disabled"] if x != pid]
        host.save(settings)
    await host.reload(pid, "enable")
    return {"ok": True, "id": pid, "name": name}


def _hand_over(host, pid):
    """Its settings and files from the test room, unless there are some under that name already."""
    old, new = host.dirs(PREFIX + pid), host.dirs(pid)
    for source, target in ((old.config, new.config), (old.data, new.data)):
        if source and target and source.is_dir() and not os.path.lexists(target):
            target.parent.mkdir(parents=True, exist_ok=True)
            source.rename(target)


async def own_guide(host, _=None):
    """Opens GUIDE on the headset. The address comes back too: a computer is easier to read on."""
    report = host.use("fy_report")
    where = await report.browse(host, GUIDE) if report else ""
    return {"address": GUIDE, "opened": where in ("steam", "browser"), "in_steam": where == "steam"}


async def own_remove(host, pid):
    folder = _find(host, pid)
    if not folder:
        return {"error": GONE, "code": "gone"}
    await fy_guest.stop(host)
    try:
        shutil.rmtree(folder)
    except OSError as e:
        host.log("a plugin in the test room could not be removed:", e)
        return {"error": "Not all of it could be removed.", "code": "not_saved"}
    host.purge(PREFIX + pid)
    return {"ok": True}


METHODS = {
    f.__name__: f
    for f in (
        own_make,
        own_list,
        own_start,
        own_fresh,
        own_watch,
        own_log,
        own_line,
        own_ready,
        own_guide,
        own_remove,
    )
}
