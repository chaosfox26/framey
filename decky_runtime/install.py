"""Put a newly imported Decky plugin in place. If it does not start, it leaves nothing behind.

update.py changes one that is there to another version. look_at and from_file are for a package that a person brought
as a file or by a link: they find out which plugin it is, and then it goes the same way as one from the Store.
"""

import asyncio
import contextlib
import hashlib
import os
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

import fy_net
import fy_pkg
import fy_store
from fy_catalog import CatalogError, current_job, naming_full_storage, settle, work_folder
from fy_update_words import UpdateError

from . import importer, programs, runtime
from .feed import SOURCES
from .importer import ImportError as DeckyImportError
from .importer import import_plugin
from .package import place

FILE = {
    "id": "decky_file"
}  # The source of a plugin that is in none of the lists. See fy_receipts.py.
LIST_WAIT = 10  # Seconds for Decky's list. A slow server must not hold up a file that lies here.

NOT_STARTED = "The plugin could not start. Framey's log has the reason"


def check_destination(host, pid):
    """Refuse to import over anything that is already there; returns the new folder's path."""
    dest = Path(host.PLUGINS) / pid
    if any(path.is_symlink() for path in (dest.parent, *dest.parent.parents)):
        raise CatalogError("linked_output", "The plugin directory cannot contain symbolic links")
    if getattr(host, "pending", lambda _: None)(pid):
        raise CatalogError("pending", "Finish the change that is waiting for this plugin first")
    if dest.is_dir() and not dest.is_symlink():
        # A power cut just before the final step leaves this folder empty. Only an empty one goes.
        with contextlib.suppress(OSError):
            dest.rmdir()
    if any(
        os.path.lexists(path)
        for path in (dest, dest.with_name(".stage-" + pid), dest.with_name(".old-" + pid))
    ):
        raise CatalogError(
            "existing_output", "A plugin with this name is already here; existing files were kept"
        )
    return dest


def _discard_owned_import(dest, identity):
    """Capture before deleting, and retain any ambiguous capture for recovery."""
    try:
        current = dest.lstat()
        if (current.st_dev, current.st_ino) != identity:
            return False, None
        quarantine = Path(tempfile.mkdtemp(prefix=".framey-decky-rollback-", dir=dest.parent))
    except OSError:
        return False, None
    captured = quarantine / "package"
    detached, recovery = False, None
    try:
        # A replacement can arrive after lstat. Verify the object actually captured by rename.
        dest.rename(captured)
        current = captured.lstat()
        if (current.st_dev, current.st_ino) == identity:
            detached = True
            shutil.rmtree(captured)
    except OSError:
        pass
    finally:
        try:
            quarantine.rmdir()
        except OSError:
            # Never recursively clean an unexpected or only partially removed capture.
            recovery = quarantine.name
    return detached, recovery


async def prepare(host, folder, data, receipt, brought=None):
    """Wrap a verified package for Framey, in a work folder; returns where it is."""
    package = Path(folder) / "package"
    with naming_full_storage():
        try:
            report = await asyncio.to_thread(
                import_plugin, data, receipt["hash"], package, receipt["id"], brought
            )
        except DeckyImportError as error:
            raise CatalogError(error.code, str(error))
        if report["version"] != receipt["version"]:
            raise CatalogError(
                "identity_mismatch",
                "The package version does not match the selected catalog version",
            )
        config = fy_store.dirs(receipt["id"], home=host.HOME).config
        programs.link_settings(package, report["programs"], config)
        fy_store.write_json_atomic(package / ".catalog.json", receipt, 8192)
    return package


async def _put_in_place(host, pid, package, check, job):
    """Swap in a prepared package; returns its folder and its identity on disk."""
    check()
    dest = check_destination(host, pid)
    with naming_full_storage():
        await runtime.before_install(host, pid, package)
    check()
    job.stage("install")

    def fill(stage):
        check()
        place(package, stage)
        check()
        job.commit()

    try:
        with naming_full_storage():
            swap = asyncio.to_thread(host.stage_swap, pid, fill, keep=True, new_only=True)
            return dest, await swap
    except UpdateError as error:  # Settings of a newer version are here, and could not be copied.
        raise CatalogError(error.code, error.message) from error


async def why_not(host, pid, ran_without=False):
    """ "" when the plugin started. Its own words can hold private details, so only the log gets them.

    One without the administrator rights it asks for may be unable to start. That is no reason to take it off again,
    unless the version from before ran without them.
    """
    health = getattr(host, "backend_check", None)
    failure = await settle(health(pid)) if health else ""
    if failure:
        getattr(host, "log", lambda *_: None)("import", pid, "did not start:", failure)
    return NOT_STARTED if failure and (ran_without or not lacks_rights(host, pid)) else ""


def lacks_rights(host, pid):
    """It asks for administrator rights, and its switch is off."""
    admin = _admin(host)
    return bool(admin and admin.asks(host, pid) and not admin.has(host, pid))


async def runs_without_rights(host, pid):
    """Also for a version that never asked for any."""
    admin = _admin(host)
    return not (admin and admin.has(host, pid)) and not await why_not(host, pid, True)


def _admin(host):
    use = getattr(host, "use", None)
    return use("fy_admin") if use else None


async def _start(host, pid, dest, installed, check):
    """Load the new plugin; if it does not start, remove exactly what was put there."""
    try:
        check()
        current = dest.lstat()
        if (current.st_dev, current.st_ino) != installed:
            raise CatalogError("load_failed", "The plugin's files changed before it was loaded")
        await settle(host.reload(pid))
        check()
        failure = await why_not(host, pid)
        if failure:
            raise CatalogError("load_failed", failure)
        current = dest.lstat()
        if (current.st_dev, current.st_ino) != installed:
            raise CatalogError("load_failed", "The plugin's files changed while it was loading")
    except Exception as error:
        detached, recovery = await asyncio.to_thread(_discard_owned_import, dest, installed)
        if detached:
            try:
                check()
                await settle(host.reload(pid))
            except Exception:
                pass
        message = error.message if isinstance(error, CatalogError) else NOT_STARTED
        if recovery:
            message += "; files were kept for recovery in plugins/" + recovery + "/package"
        raise CatalogError("load_failed", message)


def result(receipt, updated):
    return {
        "ok": receipt["id"],
        "version": receipt["version"],
        "hash": receipt["hash"],
        "profile": 1,
        "experimental": True,
        "runtime_verified": False,
        "updated": updated,
    }


async def install_import(host, data, receipt, check, job, brought=None):
    """Wrap a verified package, put it in place and start it; undo all of it on any failure.

    check raises when Decky support was switched off meanwhile. The receipt is saved
    beside the plugin and says exactly which reviewed version it came from. brought: the programs
    that were fetched for it, by path.
    """
    check()
    job.stage("verify")
    pid = receipt["id"]
    with work_folder(host) as temporary:
        package = await prepare(host, temporary, data, receipt, brought)
        dest, installed = await _put_in_place(host, pid, package, check, job)
    job.stage("start")
    await _start(host, pid, dest, installed, check)
    return result(receipt, updated=False)


def _plain(words):
    return " ".join(words.split()).casefold() if isinstance(words, str) else ""


def _same(one, other):
    return _plain(one) == other


def _installed(host, name):
    """The receipt of the imported plugin with this name, or None. Decky knows a plugin by its name, too."""
    from .update import from_receipt

    for folder in sorted(Path(host.PLUGINS).iterdir()):
        if folder.name.startswith(".") or folder.is_symlink():
            continue
        receipt = from_receipt(folder, folder.name)
        if not receipt:
            continue
        # Receipts from the first test versions hold no name.
        named = receipt.get("name") or _said(folder, "name")
        if _same(named, name):
            return {**receipt, "name": named}
    return None


def _said(folder, what):
    """What the package that an installed plugin was made of says about itself."""
    about = fy_store.read_json(folder / "vendor/decky/plugin.json", {}, 65536)
    return about.get(what) if isinstance(about, dict) else None


def _replaces(host, here, author):
    """The plugin that would go, when the new one says it is by somebody else: 'NAME by MAKER'. Else ""."""
    theirs = _said(Path(host.PLUGINS) / here["id"], "author") if here else None
    other = _plain(theirs) and _plain(author) and _plain(theirs) != _plain(author)
    return "%s by %s" % (here["name"], theirs.strip()) if other else ""


async def _listed(service, name):
    """What Decky's ordinary list has under this name, or None: also when the list cannot be read now."""
    try:
        asked = service._catalog({"source": "decky_stable"})
        catalog, _ = await asyncio.wait_for(asked, LIST_WAIT)
    except (CatalogError, OSError, asyncio.TimeoutError, fy_net.NetError):
        return None
    return next((x for x in catalog["plugins"] if _same(x["name"], name)), None)


def _new_id(host, name):
    """A folder name for a plugin that no list knows. It never looks like one of the Store's, which are numbers."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    pid = "decky-" + words
    if len(pid) <= 32 and re.search("[a-z]", words) and not os.path.lexists(host.PLUGINS / pid):
        return pid
    mark = "p" + hashlib.sha256(name.encode()).hexdigest()[:6]
    return "-".join(filter(None, ("decky", words[:18].strip("-"), mark)))


async def _whose(service, seen):
    """Which plugin this package is: the installed one with its name, else the one in Decky's list, else a new one.

    A plugin keeps the source it has, so that its Store goes on offering what is newer there."""
    host, name = service.host, " ".join(seen["name"].split()).casefold()
    here, row = await asyncio.to_thread(_installed, host, name), await _listed(service, name)
    hashes = [x["hash"] for x in row["versions"]] if row else []
    found = {
        "here": here,
        "listed": ("same" if seen["sha256"] in hashes else "name") if row else "",
    }
    if here:
        keep = {k: here.get(k) or "" for k in ("id", "name", "author")}
        return {**found, **keep, "source": here["source"], "hashes": hashes}
    if row:
        source = dict(SOURCES["decky_stable"])
        return {
            **found,
            **{k: row[k] for k in ("id", "name", "author")},
            "source": source,
            "hashes": hashes,
        }
    author = seen["author"] if isinstance(seen["author"], str) else ""
    new = {"id": _new_id(host, name), "name": seen["name"], "author": author[:120]}
    return {**found, **new, "source": dict(FILE), "hashes": []}


async def _seen(file, digest):
    try:
        return await asyncio.to_thread(importer.look, file, digest)
    except DeckyImportError as error:
        raise CatalogError(error.code, str(error)) from error


async def look_at(service, file, digest):
    """What a person should know of this package before it goes in. Nothing in it is run, and nothing is changed."""
    seen = await _seen(file, digest)
    if not isinstance(seen["name"], str):
        raise CatalogError("bad_package", seen["reasons"][0] + ".")
    whose = await _whose(service, seen)
    had = whose["here"].get("version", "") if whose["here"] else ""
    ours, theirs = (fy_pkg.parse_version(x) for x in (had, seen["version"]))
    needs, admin = seen["programs"]["needs"], _admin(service.host)
    return {
        "id": whose["id"],
        "name": seen["name"],
        "version": seen["version"] or "",
        "maker": seen["author"] if isinstance(seen["author"], str) else "",
        "program": seen["has_backend"],
        "installed": had,
        "replaces": await asyncio.to_thread(_replaces, service.host, whose["here"], seen["author"]),
        "older": bool(ours and theirs and theirs < ours),
        "listed": whose["listed"],
        "administrator": seen["administrator"],
        # The part for them fetches its own copy, and only the newest of the list: modules/administrator/fetch.py.
        "rights_here": whose["source"].get("id") == "decky_stable"
        and whose["hashes"][:1] == [seen["sha256"]],
        "rights_on": bool(admin and whose["here"] and admin.has(service.host, whose["id"])),
        "programs": {
            "needs": [{k: x[k] for k in ("name", "host", "bytes", "sha256")} for x in needs],
            "words": seen["programs"]["words"],
        },
        "note": seen["note"],
        "lacks": seen["lacks"],
        "eligible": seen["eligible"],
        "reason": ". ".join(seen["reasons"]) + "." if seen["reasons"] else "",
    }


async def from_file(service, file, digest, agreed):
    """Put it in place, new or over the version that is here. agreed: the fingerprints of the programs to fetch."""
    from .update import check_update

    host, job = service.host, current_job()
    seen = await _seen(file, digest)
    if not seen["eligible"]:
        raise CatalogError("unsupported_profile", ". ".join(seen["reasons"]) + ".")
    whose = await _whose(service, seen)
    update, source = bool(whose["here"]), whose["source"]
    if update:
        check_update(host, whose["id"], source, whose["name"])
    else:
        check_destination(host, whose["id"])
    record = {k: whose[k] for k in ("id", "name", "author")}
    record["versions"] = [{"hash": x} for x in whose["hashes"] or [digest]]
    chosen = {"artifact": "", "name": seen["version"], "hash": digest}
    arg = {"identity": "", "version_identity": "", "update": update, "programs": agreed}
    try:
        with naming_full_storage():
            work = work_folder(host)
        with work as folder:
            return await service.bring(file, source, record, chosen, arg, job, folder)
    except (OSError, fy_net.NetError) as error:
        raise CatalogError(
            "import_failed", "The package could not be installed; existing files were kept"
        ) from error
