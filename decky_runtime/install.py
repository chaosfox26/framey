"""Put an imported Decky plugin in place as a new Framey plugin, or leave nothing behind."""

import asyncio
import contextlib
import os
import shutil
import tempfile
from pathlib import Path

import fy_store
from fy_catalog import CatalogError, naming_full_storage, settle, work_folder

from .importer import ImportError as DeckyImportError
from .importer import import_plugin

NOT_STARTED = "The imported plugin could not start. Framey's log has the reason"


def check_destination(host, pid):
    """Refuse to import over anything that is already there; returns the new folder's path."""
    dest = Path(host.PLUGINS) / pid
    if any(path.is_symlink() for path in (dest.parent, *dest.parent.parents)):
        raise CatalogError("linked_output", "The plugin directory cannot contain symbolic links")
    if getattr(host, "pending", lambda _: None)(pid):
        raise CatalogError("pending", "Finish the pending module operation before importing")
    if dest.is_dir() and not dest.is_symlink():
        # A power cut just before the final step leaves this folder empty. Only an empty one goes.
        with contextlib.suppress(OSError):
            dest.rmdir()
    if any(
        os.path.lexists(path)
        for path in (dest, dest.with_name(".stage-" + pid), dest.with_name(".old-" + pid))
    ):
        raise CatalogError(
            "existing_output", "Import requires a new module; existing files were kept"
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


async def _put_in_place(host, data, receipt, check, job):
    """Wrap and swap in a verified package; returns the new folder and its identity on disk."""
    pid = receipt["id"]
    with work_folder(host) as temporary:
        package = Path(temporary) / "package"
        try:
            report = await asyncio.to_thread(import_plugin, data, receipt["hash"], package, pid)
        except DeckyImportError as error:
            raise CatalogError(error.code, str(error))
        if report["version"] != receipt["version"]:
            raise CatalogError(
                "identity_mismatch",
                "The package version does not match the selected catalog version",
            )
        fy_store.write_json_atomic(package / ".catalog.json", receipt, 8192)
        check()
        dest = check_destination(host, pid)
        job.stage("install")

        def fill(stage):
            check()
            # new_only reserves the stage before invoking this callback.
            shutil.copytree(package, stage, dirs_exist_ok=True)
            check()
            job.commit()

        return dest, await asyncio.to_thread(host.stage_swap, pid, fill, keep=True, new_only=True)


async def _start(host, pid, dest, installed, check):
    """Load the new plugin; if it does not start, remove exactly what was put there."""
    try:
        check()
        current = dest.lstat()
        if (current.st_dev, current.st_ino) != installed:
            raise CatalogError("load_failed", "The imported module changed before loading")
        await settle(host.reload(pid))
        check()
        health = getattr(host, "backend_check", None)
        failure = await settle(health(pid)) if health else ""
        if failure:
            # The plugin's own words can hold private details, so they go only to the log.
            getattr(host, "log", lambda *_: None)("import", pid, "did not start:", failure)
            raise CatalogError("load_failed", NOT_STARTED)
        current = dest.lstat()
        if (current.st_dev, current.st_ino) != installed:
            raise CatalogError("load_failed", "The imported module changed while loading")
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


async def install_import(host, data, receipt, check, job):
    """Wrap a verified package, put it in place and start it; undo all of it on any failure.

    check raises when Decky support was switched off meanwhile. The receipt is saved
    beside the plugin and says exactly which reviewed version it came from.
    """
    check()
    job.stage("verify")
    pid = receipt["id"]
    with naming_full_storage():
        dest, installed = await _put_in_place(host, data, receipt, check, job)
    job.stage("start")
    await _start(host, pid, dest, installed, check)
    return {
        "ok": pid,
        "version": receipt["version"],
        "hash": receipt["hash"],
        "profile": 1,
        "experimental": True,
        "runtime_verified": False,
        "updated": False,
    }
