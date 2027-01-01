"""Gives plugins that an earlier Decky package imported the wrapper files of today's package.

So a fix in wrapper.py also reaches plugins imported long ago. A plugin's own files, its settings
and the choice whether it is on are never written.
"""

import asyncio
from collections.abc import Mapping
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat

import fy_decky_runtime
import fy_pkg

from . import programs, wrapper
from .compat import decky_flags

LONGEST = 10  # Seconds for all. Everything about Decky has 30 when Framey starts.
PIECE = 65536
RECORD_MAX = 1 << 20
# What `texts` adds to the importer's answer in decky-provenance.json.
ADDED = (
    "asset_profile",
    "original_files",
    "left_out",
    "programs",
    "implementation",
    "react_dependency",
    "decky_loader_installed",
    "runtime",
    "framey_features",
    "framey_files",
)


class Changed(Exception):
    """The plugin's own files are no longer what the import put there."""


class _Unpacked(Mapping):
    """The plugin's own files in its folder, as the import recorded them."""

    def __init__(self, folder, recorded):
        self._folder, self._recorded = folder, recorded
        for name, digest in recorded.items():
            found = hashlib.sha256()
            with self._open(name) as stream:
                while piece := stream.read(PIECE):
                    found.update(piece)
            if found.hexdigest() != digest:
                raise Changed(name)

    def _open(self, name):
        return _open(self._folder, "vendor/decky/" + "/".join(fy_pkg._parts(name)))

    def __getitem__(self, name):
        if name not in self._recorded:
            raise KeyError(name)
        with self._open(name) as stream:
            return stream.read()

    def start(self, name, size):
        with self._open(name) as stream:
            return stream.read(size)

    def __iter__(self):
        return iter(self._recorded)

    def __len__(self):
        return len(self._recorded)


def _open(folder, name):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    try:
        number = os.open(name, flags, dir_fd=folder)
    except OSError as error:
        raise Changed(name) from error
    if not stat.S_ISREG(os.fstat(number).st_mode):
        os.close(number)
        raise Changed(name)
    return os.fdopen(number, "rb")


def _record(folder, name):
    with _open(folder, name) as stream:
        value = json.loads(stream.read(RECORD_MAX + 1)[:RECORD_MAX])
    if not isinstance(value, dict):
        raise ValueError(name + " is not a record")
    return value


def _put(folder, name, text):
    """Swap in one file through the open folder, whole and safe on the disk.

    The folder is never made: when the plugin has been removed, this fails with FileNotFoundError.
    """
    part = "." + name + ".new"
    try:
        os.unlink(part, dir_fd=folder)  # Left by a power cut.
    except FileNotFoundError:
        pass
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC
    with os.fdopen(os.open(part, flags, 0o644, dir_fd=folder), "w", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(part, name, src_dir_fd=folder, dst_dir_fd=folder)


def _is_still(path, folder):
    try:
        return os.path.samestat(os.lstat(path), os.fstat(folder))
    except FileNotFoundError:
        return False


def renew(path):
    """Give one imported plugin the files that this Decky package would write. Say what was done.

    "renewed", "same" (nothing to do, or no Decky plugin), "changed" (its own files are not as they
    came), "refused" (it could no longer be imported), "gone" (removed meanwhile, or a link) or
    "busy". Anything else that goes wrong is raised, and the next start tries again.
    """
    mark = wrapper.made_by()
    try:
        folder = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return "gone"
    try:
        marker = _record(folder, "plugin.json").get("decky_compat")
        if (
            not mark
            or not isinstance(marker, dict)
            or marker.get("wrapper_version") != 2
            or marker.get("made_by") == mark
        ):
            return "same"
        fcntl.flock(folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _renew(folder, Path(path), marker)
    except BlockingIOError:
        return "busy"
    except Changed:
        return "changed"
    except FileNotFoundError:
        if _is_still(path, folder):
            raise
        return "gone"
    finally:
        os.close(folder)


def _renew(folder, path, marker):
    record = _record(folder, "decky-provenance.json")
    if record["sha256"] != marker["sha256"]:
        raise Changed("decky-provenance.json")
    files = _Unpacked(folder, record["original_files"])
    copied = {"original_files": record["original_files"], "left_out": record.get("left_out", 0)}
    translated = False
    if "programs" in record:
        copied["programs"] = record["programs"]
        translated = any(row.get("translated") for row in record["programs"])
    report = {key: value for key, value in record.items() if key not in ADDED}
    asked = json.loads(files["plugin.json"])
    decision = decky_flags.decide(asked.get("flags", []), report["sha256"], asked.get("name"))
    if not decision["allowed"]:
        return "refused"
    # This gives nothing: a right counts only while the person's switch is on.
    report["administrator"] = decision["right"] if report["has_backend"] else ""
    report["note"] = programs.note(decision["note"], translated)
    new = wrapper.texts(report, files, path.name, copied)
    last = new.pop("plugin.json")
    for name, text in new.items():
        _put(folder, name, text)
    os.fsync(folder)
    _put(folder, "plugin.json", last)  # It holds the mark, so a power cut only means: once more.
    os.fsync(folder)
    return "renewed" if _is_still(path, folder) else "gone"


async def renew_all(host, each=None):
    """Renew what another Decky package imported. Return whether anything was written.

    It never keeps Decky from starting. What it does not reach in time waits for the next start,
    and works until then as it did. `each` renews one plugin, for a caller who has more to do with it.
    """
    folder = getattr(host, "PLUGINS", None)
    if folder is None or not Path(folder).is_dir():
        return False

    clock = asyncio.get_running_loop().time
    generation, end = fy_decky_runtime.status(host)["generation"], clock() + LONGEST
    renewed = False
    for path in sorted(Path(folder).iterdir()):
        if path.name.startswith("."):
            continue
        if fy_decky_runtime.status(host)["generation"] != generation:
            break  # Decky was switched off, or Framey is stopping.
        if clock() > end:
            host.log("Decky plugins: the rest get their new files at the next start")
            break
        try:
            outcome = await (each(path) if each else asyncio.to_thread(renew, path))
        except Exception as error:
            outcome = "failed: " + type(error).__name__
        renewed = renewed or outcome == "renewed"
        if outcome not in ("same", "gone"):
            host.log("Decky plugin", path.name, "- new files:", outcome)
    return renewed
