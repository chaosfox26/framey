"""Install one reviewed catalog plugin, or put everything back the way it was."""

import asyncio
import contextlib
import errno
import functools
import hashlib
import http.client
import inspect
import os
import shutil
import tempfile
from pathlib import Path

import fy_catalog_compat
import fy_pkg
import fy_store
from fy_catalog_feed import finish, settle
from fy_catalog_format import decode_json, encode_json
from fy_receipts import FRAMEYS, REPO, CatalogError, read_receipt
from fy_update_keep import KeptCopy, settings_along, standing_still
from fy_update_words import UpdateError

FAN_REPOSITORY = "https://github.com/chaosfox26/frame-fan"
NOTICES = (
    "LICENSE",
    "LICENSE.md",
    "LICENSE.txt",
    "COPYING",
    "NOTICE",
    "NOTICE.md",
    "THIRD_PARTY_NOTICES",
)
OTHER_RIGHTS = (
    "The package asks for other administrator rights than the Store names, so nothing was changed"
)
NO_SERVICE = "The package lacks the part that needs administrator rights, so nothing was changed"
NOT_RESTORED = (
    "The new version could not start, and the version you had could not be put back. "
    "Restart Framey, then choose Restore previous version in Plugins."
)
NOT_REMOVED = (
    "The plugin could not start, and its files could not be removed. Remove it in Plugins."
)
SETTINGS_NOT_RESTORED = (
    "The new version could not start. Its files were taken out again, "
    "but the settings could not be put back as they were."
)
REMOVED = (
    "This plugin was removed while its update was on the way, so the update was not installed."
)
ROLLED_BACK = (
    "The update did not start, so the version and settings you had are back. "
    "Other files it changed were not put back. Reason: "
)
OTHER_LIST = (
    "It came from another list and is updated from there. To take it from this one, remove it under "
    "Plugins first."
)
UNKNOWN_LIST = "Framey does not know which list it came from. Remove it under Plugins, then install it again from its list."
CHECKOUT = "This plugin's folder is your own Git project. Framey never replaces one."
ASIDE = "The version you had is kept aside. Restart Framey to bring it back."
STORAGE_FULL = (
    "The headset's storage is full. Nothing was changed. Free some space, then try again."
)


def storage_full(error):
    """Whether a full disk is behind error, also when it was reported as something else."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if getattr(error, "errno", None) in (errno.ENOSPC, errno.EDQUOT):
            return True
        # Copying a folder gathers its failures as plain text.
        if isinstance(error, shutil.Error) and "[Errno %d]" % errno.ENOSPC in str(error):
            return True
        error = error.__cause__ or error.__context__
    return False


@contextlib.contextmanager
def naming_full_storage():
    """Wrap the steps before a plugin is in place, so a full disk is never called damage."""
    try:
        yield
    except Exception as error:
        if storage_full(error):
            raise CatalogError("storage_full", STORAGE_FULL) from error
        raise


def work_folder(host):
    """A folder to prepare a plugin in, deleted afterwards.

    Every start of Framey deletes the .stage- folders among its plugins, and only Framey
    makes those, so one left by a power cut goes too.
    """
    folder = Path(host.PLUGINS)
    if folder.is_symlink() and not folder.is_dir():
        text = "Your plugins folder is a link to a place that is not there now. Bring it back, then try again."
        raise CatalogError("plugins_away", text)
    folder.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(prefix=".stage-work.", dir=host.PLUGINS)


def _pending(host, pid):
    return getattr(host, "pending", lambda _: None)(pid)


def only_aside(host, pid):
    """Undoing an update failed, so the working version is still .old-NAME. The next start puts it back."""
    dest = Path(host.PLUGINS) / pid
    return not os.path.lexists(dest) and os.path.lexists(dest.with_name(".old-" + pid))


def _hold():
    """Not above: the part for administrator rights brings this file, and needs nothing of that one."""
    import fy_hold

    return fy_hold


def frozen(host, pid):
    """Also for Decky support and for files, which ask here."""
    return _hold().frozen(host, pid)


def installed_state(host, entry, decision):
    """What is installed for a listed plugin, and why it cannot be installed (or "").

    entry names its own list under "list". Only the list that a plugin came from has updates for it.
    A version that the person chose may be older, or the same one again: see fy_hold.
    """
    pid = entry["id"]
    chosen = _hold().chosen(pid)
    dest = Path(host.PLUGINS) / pid
    installed = os.path.lexists(dest)
    linked = dest.is_symlink() or getattr(dest, "is_junction", lambda: False)()
    readable = installed and not linked
    receipt = read_receipt(dest) if readable else None
    ours = not receipt or receipt["list"] == entry.get("list", FRAMEYS)
    managed = bool(
        receipt
        and ours
        and receipt["id"] == pid
        and all(receipt["source"][k] == entry["source"][k] for k in ("repository", "path"))
    )
    newer = bool(managed and receipt["source"].get("commit") != entry["source"].get("commit"))
    existing = fy_store.read_json(dest / "plugin.json", {}, 65536) if readable else {}
    current = fy_pkg.parse_version(existing.get("version")) if isinstance(existing, dict) else None
    candidate = fy_pkg.parse_version(entry.get("version"))
    reason = ""
    if (
        entry["kind"] == "setup"
        or pid == "fan"
        or entry["source"]["repository"].casefold() == FAN_REPOSITORY
    ):
        reason = "Requires Framey App signed privileged setup"
    elif decision["state"] == "incompatible":
        reason = decision["msg"]
    elif linked:
        reason = "This module is linked; manage it from Modules"
    elif installed and (not isinstance(existing, dict) or "privileged" in existing):
        reason = "Use the module's protected update action"
    elif installed and not ours:
        reason = OTHER_LIST if receipt["named"] else UNKNOWN_LIST
    elif installed and frozen(host, pid):
        reason = "Unfreeze this module from Modules before updating"
    elif installed and not chosen and current and candidate and candidate < current:
        reason = "A newer version is installed"
    elif only_aside(host, pid):
        reason = ASIDE
    elif installed and getattr(host, "own_work", lambda _: False)(dest):
        reason = CHECKOUT
    elif installed and _pending(host, pid):
        reason = "Keep or restore the previous version from Modules first"
    elif installed and not newer and not chosen:
        reason = "Already installed; manage it from Modules"
    return {
        "installed": installed,
        "linked": linked,
        "eligible": not reason,
        "reason": reason,
        "catalog_managed": managed,
        "update_available": newer,
    }


def _reason(host, error):
    if isinstance(error, http.client.HTTPException):
        return "the connection was lost"
    explain = getattr(host, "why", str)
    return explain(error) or type(error).__name__


async def _download(host, row, job):
    source, artifact = row["source"], row.get("artifact")
    owner, repo = REPO.fullmatch(source["repository"]).groups()
    try:
        measured = "progress" in inspect.signature(host.archive).parameters
    except (TypeError, ValueError):
        measured = False
    watch = {"progress": job.measure} if measured else {}
    try:
        data = await job.wait(
            asyncio.to_thread(host.archive, owner, repo, source["commit"], **watch)
        )
    except CatalogError:
        raise
    except Exception as error:
        raise CatalogError(
            "download_failed", "The plugin could not be downloaded: " + _reason(host, error)
        )
    if not isinstance(data, bytes) or len(data) > fy_pkg.ARCHIVE_MAX:
        raise CatalogError("bad_archive", "Package archive is not valid or is too large")
    if artifact and (
        len(data) != artifact["size"] or hashlib.sha256(data).hexdigest() != artifact["sha256"]
    ):
        raise CatalogError("digest_mismatch", "Package does not match the catalog hash and size")
    return data


async def _unpack(host, row, data, extracted):
    """Unpack a download and check that it really is the reviewed plugin."""
    pid, folder = row["id"], row["source"]["path"]
    try:
        await asyncio.to_thread(fy_pkg.safe_extract_zip, data, extracted, preserve_exec=True)
    except (fy_pkg.PkgError, OSError) as error:
        raise CatalogError("bad_archive", "The package could not be unpacked: " + str(error))
    package = extracted.joinpath(*folder.split("/")) if folder else extracted
    if not package.is_dir() or package.is_symlink():
        raise CatalogError("bad_package", "The selected package directory is missing")
    try:
        manifest = decode_json(await asyncio.to_thread((package / "plugin.json").read_bytes), 65536)
    except OSError:
        raise CatalogError("bad_package", "The selected package has no plugin manifest")
    if (
        not isinstance(manifest, dict)
        or manifest.get("id") != pid
        or manifest.get("version") != row["version"]
    ):
        raise CatalogError(
            "identity_mismatch",
            "Package identity or version does not match the reviewed catalog entry",
        )
    if not fy_pkg.normalize_manifest(manifest)["ok"]:
        raise CatalogError("bad_package", "The package manifest is not valid")
    if "privileged" in manifest or pid == "fan":
        raise CatalogError("protected", "Use Framey App for protected components")
    asks = row.get("administrator", "")
    service = asks["service"] if isinstance(asks, dict) else ""
    if fy_pkg.right(manifest) != ("" if service else asks):
        raise CatalogError("identity_mismatch", OTHER_RIGHTS)
    if service and not (package / service).is_file():
        raise CatalogError("identity_mismatch", NO_SERVICE)
    decision = fy_catalog_compat.decide(manifest, host)
    if decision["state"] == "incompatible":
        raise CatalogError("incompatible", decision["msg"])
    if not (package / "main.js").is_file() and not (package / "backend.py").is_file():
        raise CatalogError("bad_package", "The package has no frontend or backend")
    if folder:
        for name in NOTICES:
            notice = extracted / name
            if notice.is_file() and not (package / name).exists():
                shutil.copy2(notice, package / name)
    return package, manifest


def _check_destination(host, row, update):
    """Things can change during a download, so look at the installed plugin once more."""
    pid = row["id"]
    dest = Path(host.PLUGINS) / pid
    if update and not os.path.lexists(dest):
        raise CatalogError("removed", REMOVED)
    now = installed_state(host, row, fy_catalog_compat.decide(row, host))
    if not now["eligible"]:
        raise CatalogError("not_eligible", now["reason"])


def _record_origin(row, package, manifest):
    """Replace anything the package claims about its origin with what was actually fetched."""
    source, artifact = row["source"], row.get("artifact")
    for name in (".source", ".version", ".identity.json", ".catalog.json"):
        (package / name).unlink(missing_ok=True)
    canonical = source["repository"] + "/tree/" + source["commit"]
    manifest["source"] = canonical
    if source["path"]:
        manifest["source_path"] = source["path"]
    else:
        manifest.pop("source_path", None)
    (package / "plugin.json").write_text(encode_json(manifest) + "\n")
    (package / ".source").write_text(canonical + "\n")
    (package / ".version").write_text(source["commit"] + "\n")
    fy_pkg.write_identity(
        package,
        fy_pkg.identity(
            "commit",
            source=source["repository"],
            commit=source["commit"],
            digest=artifact["sha256"] if artifact else None,
        ),
    )
    fy_store.write_json_atomic(
        package / ".catalog.json",
        {
            "v": 1,
            "id": row["id"],
            "source": source,
            "identity": row["identity"],
            "list": row.get("list", FRAMEYS),
            # For the card, and for its switch "Administrator rights".
            **{key: row[key] for key in ("administrator", "supported") if row.get(key)},
        },
        8192,
    )


class _Settings:
    """A plugin's saved settings as they were before a new version could touch them.

    Framey's plugin service also keeps a copy, but only when the version number changes.
    """

    def __init__(self, host, pid):
        self.path = fy_store.dirs(pid, home=host.HOME).config / "settings.json"
        self.raw, self.taken = None, False

    def _read(self):
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    def take(self):
        self.raw, self.taken = self._read(), True

    def put_back(self):
        if not self.taken or self._read() == self.raw:
            return
        if self.raw is None:
            self.path.unlink()
            return
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix=".settings.json.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(self.raw)
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, self.path)
        except BaseException:
            Path(name).unlink(missing_ok=True)
            raise


async def _stop(host, pid):
    """Stop the plugin's program, so it cannot save anything while files are changed."""
    supervisor = getattr(host, "supervisor", None)
    if supervisor and pid in supervisor.status():
        await settle(supervisor.stop(pid, "reload"))


async def _undo(host, pid, dest, updated, settings):
    """Bring back the version and settings from before; the message says so if that fails."""
    problem = NOT_RESTORED if updated else NOT_REMOVED
    try:
        await _stop(host, pid)
        await asyncio.to_thread(host.restore if updated else shutil.rmtree, dest)
        problem = SETTINGS_NOT_RESTORED
        await asyncio.to_thread(settings.put_back)
    except Exception as error:
        getattr(host, "log", lambda *_: None)("catalog: undoing", pid, "failed:", error)
        raise CatalogError("restore_failed", problem) from error
    finally:
        await settle(host.reload(pid))


async def _start_or_undo(host, pid, dest, updated):
    """Load the new files; if they do not start, bring back what was there before."""
    settings = _Settings(host, pid)
    try:
        await _stop(host, pid)
        await asyncio.to_thread(settings.take)
        async with settings_along(host, pid):
            await settle(host.reload(pid))
            check = getattr(host, "backend_check", None)
            failure = await settle(check(pid)) if check else ""
            if failure:
                raise CatalogError("load_failed", failure)
    except Exception as error:
        await _undo(host, pid, dest, updated, settings)
        if not updated:
            raise
        known = isinstance(error, CatalogError)
        reason = error.message if known else _reason(host, error)
        raise CatalogError(error.code if known else "load_failed", ROLLED_BACK + reason) from error


def swap_in(host, pid, fill, job):
    """Put what fill writes in the plugin's place. The version from before stays beside it, so one can go back."""
    dest = Path(host.PLUGINS) / pid
    updated = dest.exists()
    kept = KeptCopy(host, dest)

    def whole(stage):
        fill(stage)
        job.commit()
        kept.release()

    try:
        kept.set_aside()
        host.stage_swap(pid, whole, keep=True)
    except BaseException as error:
        kept.settle()
        if isinstance(error, UpdateError):
            raise CatalogError(error.code, error.message) from error
        raise
    return dest, updated, kept


async def start_swapped(host, pid, swapped, job):
    """Start what swap_in put in place. If it fails, both versions from before are back."""
    dest, updated, kept = swapped
    try:
        job.stage("start")
        await _start_or_undo(host, pid, dest, updated)
    finally:
        await asyncio.to_thread(kept.settle)
    return updated


async def _put_in_place(host, row, data, job, update):
    """Unpack, check and swap in a download."""
    with work_folder(host) as temporary:
        package, manifest = await _unpack(host, row, data, Path(temporary) / "tree")
        _check_destination(host, row, update)
        _record_origin(row, package, manifest)
        job.stage("install")
        copy = functools.partial(shutil.copytree, package)
        async with standing_still(host, row["id"]):
            return await asyncio.to_thread(swap_in, host, row["id"], copy, job)


def _with_rights(host):
    """The part that gives plugins administrator rights and takes them away, or None."""
    return host.use("fy_admin") if hasattr(host, "use") else None


async def fetch_along(host, pid, asks, package, job):
    """For a plugin whose switch "Administrator rights" is on: that part fetches the same package for itself."""
    admin, choice = _with_rights(host), _hold().chosen(pid)
    if admin and admin.moves_along(host, pid, asks):
        await job.wait(admin.ready(host))
        try:
            await job.wait(admin.fetch(host, pid, package, job.measure))
        except CatalogError as error:
            if not choice or error.code != "administrator_other_version":
                raise
            # That part takes only the newest one. This one goes in without the right.
            choice.rights = False


def moved_along(host, pid, asks):
    """Around a change of a plugin's files: its part with administrator rights changes along."""
    admin, choice = _with_rights(host), _hold().chosen(pid)
    if choice and not choice.rights:
        asks = ""
    return admin.swap(host, pid, asks) if admin else contextlib.nullcontext()


async def _change(host, row, data, job, update):
    async with moved_along(host, row["id"], row.get("administrator", "")):
        with naming_full_storage():
            swapped = await _put_in_place(host, row, data, job, update)
        return await start_swapped(host, row["id"], swapped, job)


async def install_package(host, row, job, update):
    """Download, check, swap in and start the plugin a person reviewed as row.

    update says the plugin was there when they asked. If it is gone when its turn comes, they
    removed it meanwhile, and it stays removed.

    Only the change itself holds the lock that installs, removals and switches share, so a
    slow server holds up nothing else.
    """
    pid = row["id"]
    job.stage("download")
    data = await _download(host, row, job)
    await fetch_along(host, pid, row.get("administrator", ""), row["source"]["commit"], job)
    job.stage("verify")
    async with job.changing():
        with _hold().updating(pid):  # Its list calls it the newest one, unless the person chose it.
            updated = await finish(_change(host, row, data, job, update))
    return {
        "ok": pid,
        "version": row["version"],
        "commit": row["source"]["commit"],
        "updated": updated,
    }
