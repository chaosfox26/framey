"""Put a newly imported Decky plugin in place. If it does not start, it leaves nothing behind.

update.py changes one that is there to another version.
"""

import asyncio
import contextlib
import os
import shutil
import tempfile
from pathlib import Path

import fy_store
from fy_catalog import CatalogError, naming_full_storage, settle, work_folder

from . import programs, runtime
from .importer import ImportError as DeckyImportError
from .importer import import_plugin
from .package import place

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

    with naming_full_storage():
        return dest, await asyncio.to_thread(host.stage_swap, pid, fill, keep=True, new_only=True)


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
