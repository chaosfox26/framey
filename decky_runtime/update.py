"""Change an imported Decky plugin to another version, newer or older.

The old program ends first, then its settings are copied, and only then the files change. If the new
version does not start, the old one and its settings come back.
"""

import asyncio
import contextlib
import os
import shutil
from pathlib import Path

import fy_pkg
import fy_store
from fy_catalog import CatalogError, naming_full_storage, settle, work_folder
from fy_catalog_install import NOT_RESTORED, ROLLED_BACK, frozen
from fy_update_keep import KeptCopy, settings_along
from fy_version_settings import carry, closed
from fy_update_words import UpdateError

from . import runtime
from .install import NOT_STARTED, prepare, result, runs_without_rights, why_not
from .package import need_room, place

SETTINGS_FOLDER = "~/.config/framey/plugins/"
BACK_WITHOUT_SETTINGS = "The new version did not start, and the version you had is back."
SETTINGS_LOST = " Its settings could not be put back as they were."
SETTINGS_KEPT = " They are kept in " + SETTINGS_FOLDER
SETTINGS_FOR_NOW = " A copy is in " + SETTINGS_FOLDER + "%s, but only until Framey starts again."


def from_receipt(folder, pid):
    """The receipt of an import, or {} when Framey did not import what is in this folder."""
    receipt = fy_store.read_json(folder / ".catalog.json", {}, 8192)
    ours = isinstance(receipt, dict) and (receipt.get("format"), receipt.get("id")) == (
        "decky",
        pid,
    )
    return receipt if ours else {}


def same_plugin(receipt, source, name):
    """Whether this list means the plugin that is installed. Two lists may use the same number."""
    # Receipts from before this check hold no name.
    return receipt.get("source") == source and receipt.get("name", name) == name


def check_update(host, pid, source, name):
    """Refuse to change anything but this very plugin, imported by Framey; returns its folder."""
    dest = Path(host.PLUGINS) / pid
    if any(path.is_symlink() for path in (dest, *dest.parents)):
        raise CatalogError("linked_output", "This plugin is linked. Framey leaves its files alone")
    if not dest.is_dir():
        raise CatalogError("not_installed", "This plugin is not on this headset any more")
    receipt = from_receipt(dest, pid)
    if not receipt:
        raise CatalogError(
            "existing_output", "This plugin did not come from Decky's store; its files were kept"
        )
    if not same_plugin(receipt, source, name):
        raise CatalogError(
            "another_plugin",
            "The plugin you have came from another list or has another name, so Framey did not "
            "replace it. To have this one, remove yours under Plugins first",
        )
    if frozen(host, pid):
        raise CatalogError("frozen", "You froze its version. Unfreeze it under Plugins first")
    if getattr(host, "pending", lambda _: None)(pid):
        raise CatalogError(
            "pending", "Its last update is not settled. Keep it or go back under Plugins first"
        )
    return dest


class _Settings:
    """A copy of all settings, made while there is room. Putting it back only changes names.

    .reset-NAME and .drop-NAME: a start after a power cut puts the first back if the settings are
    missing, and clears both away. finish_resets in fy_unfinished_install owns that rule.
    """

    def __init__(self, folder):
        self.folder, self.taken = folder, False
        self.copy = folder.with_name(".reset-" + folder.name)
        self.gone = folder.with_name(".drop-" + folder.name)

    def check(self):
        """Refuse before anything is stopped."""
        if self.folder.is_symlink():
            raise CatalogError(
                "linked_settings",
                "This plugin's settings folder is a link, so Framey cannot keep a copy of it. "
                "Nothing was changed",
            )
        if self.folder.is_dir():
            size = 0
            for path in self.folder.rglob("*"):
                with contextlib.suppress(FileNotFoundError):  # The plugin still runs.
                    size += path.lstat().st_size
            need_room(self.folder, size, "update")

    def take(self):
        def special(folder, names):
            paths = (Path(folder) / name for name in names)
            odd = {p for p in paths if not (p.is_symlink() or p.is_file() or p.is_dir())}
            return [name for name in names if Path(folder) / name in odd | theirs]

        theirs = set(closed(self.folder))  # Framey may not read those. They stay, see put_back.
        self.taken = True
        shutil.rmtree(self.copy, ignore_errors=True)
        if self.folder.is_dir():
            shutil.copytree(self.folder, self.copy, symlinks=True, ignore=special)

    def put_back(self):
        shutil.rmtree(self.gone, ignore_errors=True)
        if self.folder.exists():
            self.folder.rename(self.gone)
        if self.copy.exists():
            self.copy.rename(self.folder)
        if self.gone.exists():
            carry(self.gone, self.folder)
        shutil.rmtree(self.gone, ignore_errors=True)

    def keep(self):
        """Give a copy that could not be put back a name that no start clears away; "" without one."""
        if not self.copy.exists():
            return ""
        self.taken = False
        name = self.folder.name + ".before-update"
        names = (name, *("%s-%d" % (name, n) for n in range(2, 1000)))
        free = next(q for q in map(self.copy.with_name, names) if not os.path.lexists(q))
        self.copy.rename(free)
        return free.name

    def forget(self):
        if self.taken:
            shutil.rmtree(self.copy, ignore_errors=True)


async def _end(host, pid):
    """End the plugin's program. Forgotten, no page can start it again before the next reload."""
    supervisor = getattr(host, "supervisor", None)
    if supervisor and pid in supervisor.status():
        await settle(supervisor.stop(pid, "update"))
        supervisor.forget(pid)


def _swap(host, pid, package, kept, check, job):
    def fill(stage):
        check()
        place(package, stage)
        check()
        job.commit()
        kept.release()

    try:
        kept.set_aside()
        host.stage_swap(pid, fill, keep=True)
    except UpdateError as error:
        raise CatalogError(error.code, error.message) from error


async def _go_back(host, pid, dest, settings, log):
    """Bring back the settings, then the version; returns what could not be done, or ""."""
    words, lost = "", ""
    try:
        await _end(host, pid)
        await asyncio.to_thread(settings.put_back)
    except Exception as error:
        log("import", pid, "settings not put back:", error)
        lost = SETTINGS_LOST
        try:
            name = await asyncio.to_thread(settings.keep)
            lost += SETTINGS_KEPT + name if name else ""
        except OSError as problem:
            log("import", pid, "the copy of its settings stays in", settings.copy.name, problem)
            lost += SETTINGS_FOR_NOW % settings.copy.name
        words = BACK_WITHOUT_SETTINGS
    try:
        await asyncio.to_thread(host.restore, dest)
    except Exception as error:
        log("import", pid, "version not put back:", error)
        words = NOT_RESTORED
    return words + lost


async def _change(host, dest, package, check, job):
    """Everything that a failure must undo. The version from before stays beside the new one."""
    pid, log = dest.name, getattr(host, "log", lambda *_: None)
    settings = _Settings(fy_store.dirs(pid, home=host.HOME).config)
    await asyncio.to_thread(settings.check)
    with naming_full_storage():
        # Does a yes to the version that is still there count for the new one? If not, that one waits.
        await runtime.before_install(host, pid, package, update=True)
    asks = fy_pkg.right(fy_store.read_json(package / "plugin.json", None, 1 << 20))
    ran_without = bool(asks) and await runs_without_rights(host, pid)
    # Up to here nothing was stopped or changed.
    kept, changed = KeptCopy(host, dest), False
    try:
        with naming_full_storage():
            await _end(host, pid)
            await asyncio.to_thread(settings.take)
            await asyncio.to_thread(_swap, host, pid, package, kept, check, job)
        changed = True
        job.stage("start")
        check()
        async with settings_along(host, pid, copied=True):
            await settle(host.reload(pid))
            check()
            failure = await why_not(host, pid, ran_without)
            if failure:
                raise CatalogError("load_failed", failure)
    except Exception as error:
        problem = await _go_back(host, pid, dest, settings, log) if changed else ""
        try:
            await settle(host.reload(pid))
        except Exception as again:
            log("import", pid, "did not start again:", again)
        if not changed:
            raise
        if problem:
            raise CatalogError("restore_failed", problem) from error
        known = isinstance(error, CatalogError)
        reason = error.message if known else NOT_STARTED
        raise CatalogError(error.code if known else "load_failed", ROLLED_BACK + reason) from error
    finally:
        await asyncio.to_thread(kept.settle)
        await asyncio.to_thread(settings.forget)


async def install_update(host, data, receipt, check, job, brought=None):
    """Wrap a verified package and let it take the place of the version that is there.

    check, receipt and brought: as for install_import.
    """
    check()
    job.stage("verify")
    with work_folder(host) as temporary:
        package = await prepare(host, temporary, data, receipt, brought)
        check()
        dest = check_update(host, receipt["id"], receipt["source"], receipt["name"])
        job.stage("install")
        await _change(host, dest, package, check, job)
    return result(receipt, updated=True)
