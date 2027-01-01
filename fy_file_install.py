"""Installs a plugin from a ZIP on the headset or behind a web link: says what is inside, and puts it in place.

Front door: file_places, file_look, link_look and file_install, all for Framey's own window. Of the files on
the headset only the picked one is opened. Nothing is installed that was not shown first: the reply of a look
names the exact content, and file_install refuses any other.

A Decky package goes the same way. What it is and how it goes in is known to Decky support alone, so that is asked.
"""

import asyncio
import hashlib
import hmac
import json
import os
import re
import stat
import unicodedata
import zipfile
import zlib
from pathlib import Path

import fy_catalog
import fy_files
import fy_hold
import fy_pkg
import fy_plugins
from fy_catalog_feed import finish
from fy_receipts import REPO, CatalogError
from fy_catalog_install import (
    ASIDE,
    CHECKOUT,
    frozen,
    naming_full_storage,
    only_aside,
    start_swapped,
    swap_in,
)
from fy_update_base import RECORDS
from fy_update_keep import standing_still

# What is offered, in this order: its name in ~/.config/user-dirs.dirs, and the usual folder. Only for this
# purpose: plugins keep to fy_files.roots, which has none of these.
PLACES = (
    ("downloads", "DOWNLOAD", "Downloads"),
    ("desktop", "DESKTOP", "Desktop"),
)
NO_PLACE = "There is no Downloads folder. Make one in your home folder, then try again."
NOT_THERE = "That file is not there any more. Choose it again."
NOT_ZIP = "This is not a ZIP file, or it is damaged. Download it again."
NOT_ZIP_LINK = "This link does not lead to a ZIP file. Copy the link of the download itself."
NO_LINKS = "Framey's part for web links is missing. Update or reinstall Framey."
NOT_PLUGIN = "There is no Framey plugin in this file. A plugin's ZIP has a plugin.json in it."
SEVERAL = (
    "There is more than one plugin in this ZIP. Framey adds one at a time, each from its own ZIP."
)
BAD_NAME = "This plugin has a name in it that Framey cannot use. Only its maker can change that."
FRAMEY = "This is Framey itself, not a plugin. Framey updates itself under Settings."
TOO_LARGE = (
    "This file is too large. A plugin may be up to 20 MB, and no file in it over 5 MB. "
    "One for Decky may be up to 100 MB."
)
LARGEST = 100_000_000  # As for a package from the Decky Store.
# The farthest from its end that a ZIP's list may be named: a comment of 65,536 bytes, and the 22 of the record.
LOOK_BACK = 65558
TOO_MANY = "There are too many files in this ZIP for a plugin, so Framey left it alone."
UNSAFE = "Something in this ZIP is not safe to unpack, so Framey left it alone."
CHANGED = "The file is not the one you just looked at. Look at it again before installing."
CONFIRM = "Look at the file before installing it."
DECKY_OFF = "This is a Decky plugin, and Decky support is off. Turn it on to add this one."
NOT_BUILT = (
    "This is only the source of a Decky plugin, without its finished page, so it cannot run. "
    "Look for a ZIP under Releases on its project page."
)
PROTECTED = "It needs administrator rights. The Framey app on your computer adds this one."
LINKED = "This plugin is linked to a folder of yours. Remove the link first."
PENDING = "An update of this plugin is waiting. Finish it or go back first, under Plugins."
FROZEN = "This plugin is set to stay on its version. Change that under Plugins first."
FAILED = "The file could not be installed. Nothing was changed."


def _folders(home):
    """Where the person's own folders are. Their names depend on the language of the headset."""
    try:
        with open(home / ".config/user-dirs.dirs", encoding="utf-8") as f:
            words = f.read(8192)
    except (OSError, ValueError):
        words = ""
    named = dict(re.findall(r'^XDG_(\w+)_DIR="\$HOME/([^"\n]+)"', words, re.M))
    return {key: home / named.get(name, usual) for key, name, usual in PLACES}


def places(host):
    home = Path(host.HOME)
    found = {k: p for k, p in _folders(home).items() if p.is_dir() and fy_files.allowed(p, home)}
    card = Path("/run/media") / home.name
    if card.is_dir() and fy_files.allowed(card, home):
        found["card"] = card
    return found


def _list(host, arg):
    found = places(host)
    if not found:
        raise fy_files.FileError("no_place", NO_PLACE)
    root = arg.get("root") or next(iter(found))
    out = fy_files.list_dir(found, root, arg.get("path") or "", exts=["zip"])
    names = {k: "Memory card or USB" if k == "card" else p.name for k, p in found.items()}
    return {**out, "roots": [{"id": k, "label": v} for k, v in names.items()]}


def _open(host, arg):
    """The picked file, open for reading, and what identifies its content."""
    found, place = places(host), arg.get("place")
    if not isinstance(place, str) or place not in found or not arg.get("path"):
        raise CatalogError("not_there", NOT_THERE)
    path = fy_files.safe_join(found[place], arg["path"])
    try:
        # A pipe with this name would otherwise wait for ever.
        file = open(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC), "rb")
    except OSError:
        raise CatalogError("not_there", NOT_THERE) from None
    try:
        facts = os.fstat(file.fileno())
        if not stat.S_ISREG(facts.st_mode):
            raise CatalogError("not_there", NOT_THERE)
        if facts.st_size > LARGEST:
            raise CatalogError("too_large", TOO_LARGE)
        return file, hashlib.file_digest(file, "sha256").hexdigest()
    except BaseException:
        file.close()
        raise


def _json(package, name):
    archive, infos, base = package
    try:
        with archive.open(infos[base + name]) as f:
            found = json.loads(f.read(65536))
    except (KeyError, ValueError, OSError, zipfile.BadZipFile, zlib.error):
        found = None
    return found if isinstance(found, dict) else {}


def _decky(file):
    """A Decky package: what it says about itself, or None for anything else. Its list was checked before."""
    with zipfile.ZipFile(file) as archive:
        infos = {i.filename: i for i in archive.infolist() if not i.is_dir()}
        tops = {name.partition("/")[0] + "/" for name in infos}
        base = "" if "plugin.json" in infos or len(tops) != 1 else tops.pop()
        about = _json((archive, infos, base), "plugin.json")
        version = _json((archive, infos, base), "package.json").get("version")
    program, page = (base + name in infos for name in ("main.py", "dist/index.js"))
    if "id" in about and base + "main.js" in infos:  # Framey's own kind, with a mistake in it.
        return None
    if not (program or page or about.get("name") and "id" not in about and "flags" in about):
        return None
    author = about.get("author")
    return {
        "format": "decky",
        "name": _clean(about.get("name")),
        "version": _clean(version, 40),
        "maker": _clean(author, 60) if isinstance(author, str) else "",
        "page": page,
        "eligible": page,
        "code": "" if page else "not_built",
        "reason": "" if page else NOT_BUILT,
    }


def _check_list(host, file):
    """Refuse a ZIP with too many files before its list is read. Python's reader takes in the whole list, and one
    of 20 MB takes 165 MB of memory. The number written in the ZIP can lie, so the entries are counted."""
    size = file.seek(0, 2)
    file.seek(max(0, size - LOOK_BACK))
    tail = file.read()
    at = len(tail) - 22
    if tail[max(0, at) :][:4] != b"PK\5\6" or tail[-2:] != b"\0\0":
        at = tail.rfind(b"PK\5\6")
    if at < 0 or len(tail) - at < 22:
        raise zipfile.BadZipFile("no list")
    end = size - len(tail) + at
    file.seek(max(0, end - 20))
    if file.read(4) == b"PK\6\7":  # The form for more than 65,535 files or 4 GB.
        raise CatalogError("unsafe", UNSAFE)
    place = end - int.from_bytes(tail[at + 12 : at + 16], "little")
    for count in range(host.ENTRIES + 1):
        if not 0 <= place < end:
            return
        file.seek(place)
        head = file.read(46)
        if len(head) < 46 or head[:4] != b"PK\1\2":
            return
        place += 46 + sum(int.from_bytes(head[k : k + 2], "little") for k in (28, 30, 32))
    raise CatalogError("unsafe", TOO_MANY)


def _several(file):
    """Whether two folders at its top are plugins."""
    with zipfile.ZipFile(file) as archive:
        names = [name.split("/") for name in archive.namelist()]
    return len({x[0] for x in names if len(x) == 2 and x[1] == "plugin.json"}) > 1


def _refused(host, file, said):
    """The short verdict of the shared package check, in words for a person."""
    if said == "not a zip":
        return CatalogError("not_a_zip", NOT_ZIP)
    if "zip over" in said or "too large" in said:
        return CatalogError("too_large", TOO_LARGE)
    if said == "no plugin.json" and not isinstance(host.open_package(file, "framey.py"), dict):
        return CatalogError("framey", FRAMEY)
    if "unsafe" in said or "ambiguous" in said:
        return CatalogError("unsafe", UNSAFE)
    if said == "no plugin.json" and _several(file):
        return CatalogError("several", SEVERAL)
    if said == "bad plugin id" and _json(host.open_package(file, "plugin.json"), "plugin.json").get(
        "id"
    ):
        return CatalogError("bad_name", BAD_NAME)
    if said.endswith("."):  # Already a sentence for a person.
        return CatalogError("refused", said)
    return CatalogError("not_a_plugin", NOT_PLUGIN)


def _blocked(host, pid, meta):
    """Why this plugin cannot go in now, as (code, words), or None."""
    live = host.PLUGINS / pid
    now = host.manifest(live) if os.path.lexists(live) else None
    if "privileged" in meta or "privileged" in (now or {}) or pid == "fan":
        return "protected", PROTECTED
    if fy_pkg.right(meta) or fy_pkg.right(now):
        return "administrator", fy_pkg.RIGHTS_BY_STORE
    unfit = _in_the_way(host, pid) or host.gate(meta)
    return ("incompatible", unfit) if isinstance(unfit, str) and unfit else unfit or None


def _in_the_way(host, pid):
    """What about the plugin that is here has to be settled first, as (code, words), or None. For both kinds."""
    live = host.PLUGINS / pid
    if live.is_symlink():
        return "linked", LINKED
    if host.own_work(live):
        return "checkout", CHECKOUT
    if host.pending(pid):
        return "pending", PENDING
    if only_aside(host, pid):
        return "aside", ASIDE
    if live.is_dir() and frozen(host, pid):
        return "frozen", FROZEN
    return None


def _clean(value, most=80):
    """Words from a file on one line, without characters that hide something or turn the direction of writing."""
    words = " ".join(str(value or "").split())
    return "".join(c for c in words if not unicodedata.category(c).startswith("C"))[:most].strip()


def _makers(meta):
    """Who a plugin says it is by: the name it gives, and the owner of its project. Nobody has checked either."""
    source = meta.get("source")
    known = REPO.match(source) if isinstance(source, str) else None
    author = meta.get("author")
    return [
        x
        for x in (_clean(author, 60) if isinstance(author, str) else "", known[1] if known else "")
        if x
    ]


def _replaces(host, now, meta, pid):
    """The installed plugin that would go, when this is another one with the same id and not a version of it."""
    if not now:
        return ""
    maker, ours, theirs = _clean(now.get("name")) or pid, _makers(now), _makers(meta)
    name = _clean(fy_plugins.trusted_name(host, now)) or pid
    if ours and theirs and not {x.casefold() for x in ours} & {x.casefold() for x in theirs}:
        return "%s by %s" % (name, ours[0])
    return name if maker.casefold() != _clean(meta.get("name")).casefold() else ""


def _read(host, file):
    """The package behind an open file: what vet() gives, and what a person should know about it."""
    try:
        _check_list(host, file)
        found = host.vet(file)
        said = found["error"] if isinstance(found, dict) else ""
        # Decky support checks all of it once more, by the limits for its packages.
        decky = _decky(file) if said and "unsafe" not in said and "ambiguous" not in said else None
    except CatalogError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError, RuntimeError):
        if file.seek(0, 2) > host.ARCHIVE_MAX:
            raise CatalogError("too_large", TOO_LARGE) from None
        raise CatalogError("not_a_zip", NOT_ZIP) from None
    if decky:
        return None, decky
    if said:
        raise _refused(host, file, said)
    _, infos, base, pid, meta = found
    page, program = (base + name in infos for name in ("main.js", "backend.py"))
    if any(len(part.encode()) > 255 for path in infos for part in path.split("/")):
        raise CatalogError("unsafe", UNSAFE)
    now = host.manifest(host.PLUGINS / pid)
    ours, theirs = (fy_pkg.parse_version(m.get("version")) for m in (now or {}, meta))
    blocked = _blocked(host, pid, meta)
    companions = meta.get("companions")
    return found, {
        "format": "framey",
        "id": pid,
        **{k: _clean(meta.get(k)) for k in ("name", "version")},
        "description": str(meta.get("description") or meta.get("short") or "")[:400],
        "maker": next(iter(_makers(meta)), ""),
        "replaces": _replaces(host, now, meta, pid),
        "page": page,
        "program": program,
        "downloads": len(companions) if isinstance(companions, list) else 0,
        **{k: meta[k] for k in ("api", "framey", "platform") if k in meta},
        "compat": host.compat(meta),
        "installed": (now.get("version") or "an unnamed version") if now else "",
        "older": bool(ours and theirs and theirs < ours),
        "eligible": not blocked,
        "code": blocked[0] if blocked else "",
        "reason": blocked[1] if blocked else "",
    }


async def _opened(host, arg, identity=None):
    """The chosen file, from a folder or from a link, and its SHA-256."""
    if "link" not in arg:
        return await asyncio.to_thread(_open, host, arg)
    links = host.use("fy_link_file")
    if not links:
        raise CatalogError("no_links", NO_LINKS)
    return await links.opened(host, arg["link"], identity)


async def _look(host, arg):
    file, identity = await _opened(host, arg)
    with file:
        try:
            _, facts = await asyncio.to_thread(_read, host, file)
        except CatalogError as error:
            if error.code == "not_a_zip" and "link" in arg:
                raise CatalogError(error.code, NOT_ZIP_LINK) from None
            raise
        if facts["format"] == "decky" and facts["eligible"]:
            facts.update(await _look_at_decky(host, file, identity))
    return {**facts, "identity": identity}


async def _look_at_decky(host, file, identity):
    """What Decky support says about this package, or that it is off, and whether it may start by itself for this: it
    may, unless the person turned it off or removed it. The page of the Decky Store goes by the same rule."""
    runtime = host.use("fy_decky_runtime")
    status = await runtime.METHODS["decky_runtime_status"](host, {}) if runtime else {}
    if not status.get("enabled"):
        problem = (status.get("error") or {}) if isinstance(status.get("error"), dict) else {}
        theirs = status.get("installed") and not status.get("resting") or status.get("plugins_wait")
        return {
            "eligible": False,
            "code": "decky_off",
            "reason": problem.get("message") or DECKY_OFF,
            "starts": not (theirs or problem),
        }
    try:
        seen = await fy_catalog.decky_file(host, "file_look", {"file": file, "hash": identity})
    except CatalogError as error:
        if error.code != "decky_old":
            raise
        return {"eligible": False, "code": error.code, "reason": error.message}
    seen.update(name=_clean(seen["name"]), version=_clean(seen["version"], 40))
    seen["maker"], seen["replaces"] = _clean(seen["maker"], 60), _clean(seen["replaces"], 150)
    if not seen["eligible"]:
        return {**seen, "code": "decky_unfit"}
    blocked = _in_the_way(host, seen["id"])
    if blocked:
        return {**seen, "eligible": False, "code": blocked[0], "reason": blocked[1]}
    return {**seen, "code": ""}


async def _look_at_link(host, arg):
    """A page on GitHub is enough. A plugin for Framey is its source. One for Decky has to be built, and its maker puts
    that on a release."""
    link, links = arg.get("link"), host.use("fy_link_file")
    found = links.project(link) if links else None
    if not found:
        return await _look(host, {"link": link})
    source, seen, problem = links.source_of(found), None, None
    if not found["release"]:
        try:
            seen = await _look(host, {"link": source})
        except CatalogError as error:
            if error.code == "link_failed":
                raise
            problem = error  # The release may have what the source does not show.
        if seen and seen["format"] != "decky":
            return seen
    files = await links.packages(host, found)
    chosen = links.clear(files, found["repo"])
    if chosen:
        return {**await _look(host, {"link": chosen["link"]}), "link": chosen["link"]}
    if files:
        return {"format": "choice", "name": found["repo"], "files": files}
    if problem:
        raise problem
    return seen or {**await _look(host, {"link": source}), "link": source}


def _swap(host, package, job):
    archive, infos, base, pid, _ = package

    def fill(stage):
        host.unpack(archive, infos, base)(stage)
        # Framey's own notes on which copy this is go: a file cannot vouch for itself. ".source" stays. It names
        # the maker's project, as plugin.json can, and updates need it.
        for name in RECORDS:
            if name != ".source":
                (stage / name).unlink(missing_ok=True)

    try:
        return swap_in(host, pid, fill, job)
    except Exception as error:
        if type(error) in (zipfile.BadZipFile, zlib.error, ValueError):
            raise CatalogError("not_a_zip", NOT_ZIP) from error
        raise


async def _change(host, package, job):
    pid, meta = package[3], package[4]
    blocked = _blocked(host, pid, meta)  # Things can change while another install is ending.
    if blocked:
        raise CatalogError(*blocked)
    job.stage("install")
    with naming_full_storage():
        host.use("fy_install").forget_yes(host, pid)
        async with standing_still(host, pid):
            swapped = await asyncio.to_thread(_swap, host, package, job)
    updated = await start_swapped(host, pid, swapped, job)
    if host.upd():
        host.upd().record.replaced(pid)
    return {"ok": pid, "version": meta.get("version", ""), "updated": updated}


async def _install_decky(host, file, identity, pid, programs):
    """The person chose this very package, so it goes in although the Store has another one, also an older one. Its
    administrator rights stay behind when the part for them cannot have the same package."""
    import fy_version_back  # As in fy_catalog.py.

    before = fy_version_back.version_of(host, pid)
    arg = {"file": file, "hash": identity, "programs": programs}
    with fy_catalog.jobs(host).track(pid, "import") as job, fy_hold.choosing(pid):
        done = await fy_catalog.decky_file(host, "file_import", arg)
    fy_version_back.stay_if_older(host, pid, before)
    return {**done, "job": job.number}


async def _install(host, arg):
    wanted = arg.get("identity")
    if arg.get("confirm") is not True or not isinstance(wanted, str) or not wanted.isascii():
        raise CatalogError("confirmation_required", CONFIRM)
    file, identity = await _opened(host, arg, wanted)
    with file:
        if not hmac.compare_digest(wanted, identity):
            raise CatalogError("changed", CHANGED)
        package, facts = await asyncio.to_thread(_read, host, file)
        if facts["format"] == "decky" and facts["eligible"]:
            facts = await _look_at_decky(host, file, identity)
        if not facts["eligible"]:
            raise CatalogError(facts["code"], facts["reason"])
        if package is None:
            done = await _install_decky(host, file, identity, facts["id"], arg.get("programs"))
            if "link" in arg:
                host.use("fy_link_file").forget(host)
            return done
        with fy_catalog.jobs(host).track(facts["id"], "install") as job:
            job.listen()
            job.stage("verify")
            async with job.changing():
                done = await finish(_change(host, package, job))
        if "link" in arg:
            host.use("fy_link_file").forget(host)
        return {**done, "job": job.number}


def _method(run):
    async def answer(host, arg):
        try:
            return await run(host, arg if isinstance(arg, dict) else {})
        except (CatalogError, fy_files.FileError) as error:
            return {"error": error.message, "code": error.code}
        except Exception as error:
            host.log("a plugin from a file:", type(error).__name__, error)
            return {"error": FAILED, "code": "file_failed"}

    return answer


METHODS = {
    "file_places": _method(lambda host, arg: asyncio.to_thread(_list, host, arg)),
    "file_look": _method(_look),
    "link_look": _method(_look_at_link),
    "file_install": _method(_install),
}
