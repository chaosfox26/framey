"""The checked files of each plugin, as the administrator's part keeps them. Nothing in here is unpacked or started.

plugins/ID/now.json names the package in use, before.json the one before it, and next.json one that was fetched
and waits. undo.json says what was there before an exchange that nobody has confirmed yet. The files lie beside
them under their fingerprint. Each note is written after its files and replaced in one step, so a power cut leaves
the old version or the new one, never half of one.

Front door: Shelf, with now, all, put, take, use, undo, confirm, keep, restore and remove.
"""

import hashlib
import json
import os
import shutil
from pathlib import Path

from asked import Refused

BLOCK = 1 << 20


class Shelf:
    def __init__(self, folder):
        self.folder = Path(folder)

    def now(self, plugin, which="now"):
        """{"version", "right", "files": {fingerprint: name}, …} or None."""
        try:
            found = json.loads((self.folder / plugin / (which + ".json")).read_text())
        except (OSError, ValueError):
            return None
        whole = isinstance(found, dict) and isinstance(found.get("files"), dict)
        return (
            found
            if whole and all((self.folder / plugin / x).is_file() for x in found["files"])
            else None
        )

    def all(self):
        names = sorted(x.name for x in self.folder.iterdir()) if self.folder.is_dir() else []
        return {name: about for name in names if (about := self.now(name))}

    def put(self, plugin, about, files):
        """Lay a new version aside for use(). `files`: {fingerprint: (name, blocks of bytes)}."""
        place = self.folder / plugin
        place.mkdir(mode=0o755, parents=True, exist_ok=True)
        try:
            for wanted, (_name, blocks) in files.items():
                self._keep(place / wanted, blocks, wanted)
            new = {**about, "files": {wanted: name for wanted, (name, _) in files.items()}}
            self._write(place / "next.json", new)
        finally:
            self._tidy(place)
        return new

    def take(self, coming, plugin):
        """Move what another shelf laid aside to this one."""
        new, place = coming.now(plugin, "next"), self.folder / plugin
        place.mkdir(mode=0o755, parents=True, exist_ok=True)
        for file in new["files"]:
            os.replace(coming.folder / plugin / file, place / file)
        self._write(place / "next.json", new)
        self._tidy(place)

    def use(self, plugin, settings=False):
        """The version laid aside becomes the one in use, and that one the one before. Asked twice, it does nothing.

        `settings`: whether there is a copy of the settings, which undo() has to know.
        """
        new, old, before = (self.now(plugin, x) for x in ("next", "now", "before"))
        place = self.folder / plugin
        if new is None:
            if old is None:
                raise Refused("nothing_fetched")
            return old
        files = {**(before or {"files": {}})["files"], **(old or {"files": {}})["files"]}
        undo = {"now": old, "before": before, "settings": settings, "files": files}
        self._write(place / "undo.json", undo)
        if old and old["files"] != new["files"]:
            self._write(place / "before.json", old)
        os.replace(place / "next.json", place / "now.json")
        self._settle(place)
        self._tidy(place)
        return new

    def undo(self, plugin):
        """Everything as it was before an exchange that failed. None when nothing was there."""
        was, place = self.now(plugin, "undo"), self.folder / plugin
        if was is None:
            return self.now(plugin)
        if was["now"] is None:
            self.remove(plugin)
            return None
        self._write(place / "now.json", was["now"])
        if was["before"]:
            self._write(place / "before.json", was["before"])
        else:
            (place / "before.json").unlink(missing_ok=True)
        self.keep(plugin)
        return was["now"]

    def confirm(self, plugin):
        """There is no way back any more before the last exchange."""
        place = self.folder / plugin
        (place / "undo.json").unlink(missing_ok=True)
        if place.is_dir():
            self._settle(place)

    def keep(self, plugin):
        """The exchange is confirmed, and what was fetched and never used goes."""
        place = self.folder / plugin
        (place / "next.json").unlink(missing_ok=True)
        self.confirm(plugin)
        if place.is_dir():
            self._tidy(place)

    def restore(self, plugin):
        """Back to the version before; the one in use takes its place."""
        old, new = self.now(plugin, "before"), self.now(plugin)
        if old is None:
            raise Refused("nothing_before")
        place = self.folder / plugin
        self._write(place / "now.json", old)
        if new:
            self._write(place / "before.json", new)
        return old

    def remove(self, plugin):
        shutil.rmtree(self.folder / plugin, ignore_errors=True)
        if (self.folder / plugin).exists():
            raise Refused("not_removed")

    def _keep(self, path, blocks, wanted):
        part, seen = path.with_name("new"), hashlib.sha256()
        with open(part, "wb") as f:
            for block in blocks:
                seen.update(block)
                f.write(block)
            f.flush()
            os.fsync(f.fileno())
        if seen.hexdigest() != wanted:
            raise Refused("fingerprint")
        os.chmod(part, 0o644)
        os.replace(part, path)

    def _write(self, path, value):
        part = path.with_name("new")
        with open(part, "w") as f:
            json.dump(value, f)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(part, 0o644)
        os.replace(part, path)
        self._settle(path.parent)

    def _settle(self, place):
        folder = os.open(place, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)

    def _tidy(self, place):
        """Only what one of the versions names stays."""
        kept = {"now.json", "before.json", "next.json", "undo.json"}
        for which in ("now", "before", "next", "undo"):
            kept.update((self.now(place.name, which) or {"files": ()})["files"])
        for old in place.iterdir():
            if old.name not in kept:
                old.unlink()
        if not any(place.iterdir()):
            place.rmdir()
