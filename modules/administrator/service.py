"""A plugin's own service of SteamOS: put in place, started, stopped and taken away as its maker wrote it.

The checked package holds the service file and, beside it, what that file starts. The service keeps its maker's name
and limits. Only the words that the Store's entry names are filled in. So a service that somebody set up with the
maker's own installer has the same name, and this takes its place: it never runs twice.

A note for each plugin says what was put where, so that exactly this goes again.

Front door: Services, with put, rest, wake, drop, forget, resting and whole.
"""

import json
import os
import pwd
import re
import shutil
import tempfile
import time
from pathlib import Path

import units
from asked import Refused

SETTLES = 2  # Seconds that a new service has to stay up.
PLAIN = re.compile(r"/[A-Za-z0-9_./-]+")
STEAMOS = Path("/usr/lib/systemd/system")


class Services:
    def __init__(self, home, systemd, top="/"):
        self.notes, self.units, self.top = Path(home) / "services", systemd, Path(top)

    def _note(self, plugin):
        try:
            return json.loads((self.notes / plugin).read_text())
        except (OSError, ValueError):
            return None

    def _keep(self, plugin, note):
        self.notes.mkdir(mode=0o755, exist_ok=True)
        units.write(self.notes / plugin, json.dumps(note) + "\n")

    def _live(self, plugin):
        """The note of a service that is in place. One that was taken away leaves its note for forget()."""
        note = self._note(plugin)
        return note if note and not note.get("gone") else None

    def _folder(self, name):
        return self.top / "var/lib" / name

    def name(self, plugin):
        return (self._live(plugin) or {}).get("name", "")

    def resting(self, plugin):
        return bool((self._live(plugin) or {}).get("rests"))

    def whole(self, plugin):
        """Whether it was put in place to the end and is there still. A power cut or its maker's own uninstaller
        can come in between."""
        note = self._live(plugin) or {}
        return bool(note.get("whole") and self._file(note["name"]).exists())

    def _file(self, name):
        return self.units.folder / (name + ".service")

    def put(self, plugin, about, package, account):
        """Put this version in place and start it, unless the plugin is turned off."""
        import fy_admin_entry

        try:
            fy_admin_entry.check(about.get("service"))
        except ValueError:
            raise Refused("not_yet") from None
        name, before = fy_admin_entry.unit(about["service"]), self._live(plugin)
        if (STEAMOS / (name + ".service")).exists() or self._is_anothers(plugin, name):
            raise Refused("not_yet")
        # Some of SteamOS's folders there have no service of their name. forget() would delete such a one.
        if (
            os.path.lexists(self._folder(name))
            and not self._file(name).exists()
            and (self._note(plugin) or {}).get("name") != name
        ):
            raise Refused("not_yet")
        if before and before["name"] != name:
            self.drop(plugin)
            before = None
        rests = bool(before and before["rests"])
        with tempfile.TemporaryDirectory(dir=self.notes.parent / units.ROOM) as room:
            text, files = _unpacked(about, package, Path(room) / "tree", account)
            # Noted first: after a power cut, everything that was put anywhere can still be found.
            left = set((before or {"files": []})["files"]) - set(files)
            self._keep(plugin, {"name": name, "files": sorted({*files, *left}), "rests": rests})
            self._lay(name, files)
        for old in left:
            (self._folder(name) / old).unlink(missing_ok=True)
        units.write(self.units.folder / (name + ".service"), text)
        note = {"name": name, "files": sorted(files), "rests": rests}
        self._keep(plugin, note)
        self.units.ask("daemon-reload")
        if not rests:
            self._start(name)
        self._keep(plugin, {**note, "whole": True})

    def _is_anothers(self, plugin, name):
        others = self.notes.iterdir() if self.notes.is_dir() else ()
        return any(self.name(x.name) == name for x in others if x.name != plugin)

    def _lay(self, name, files):
        folder = self._folder(name)
        if folder.is_symlink():
            raise Refused("failed")
        for inside, source in files.items():
            target = folder / inside
            target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            new = target.with_name(target.name + ".new")
            shutil.copyfile(source, new)
            new.chmod(0o755 if os.access(source, os.X_OK) else 0o644)
            os.replace(new, target)

    def _start(self, name):
        self.units.ask("enable", name + ".service")
        self.units.ask("restart", name + ".service")
        end = time.monotonic() + SETTLES
        while True:
            said = self.units.about(name + ".service", "ActiveState", "NRestarts", "Result")
            late = time.monotonic() >= end
            if (said["Result"], said["NRestarts"]) != ("success", "0"):
                raise Refused("not_started")
            if late and said["ActiveState"] not in ("active", "inactive"):
                raise Refused("not_started")
            if late:
                return
            time.sleep(0.1)

    def rest(self, plugin):
        """The plugin is turned off: its service stops, and does not start with the headset either."""
        note = self._live(plugin)
        if note:
            self._stop(note["name"])  # First, so that a full disk does not keep it running.
            self._keep(plugin, {**note, "rests": True})

    def wake(self, plugin):
        note = self._live(plugin)
        if note:
            self._keep(plugin, {**note, "rests": False})
            self._start(note["name"])

    def _stop(self, name):
        """Its maker's own steps after the end run too. What it left in /run would say that it still runs."""
        if (self.units.folder / (name + ".service")).exists():
            self.units.ask("disable", "--now", name + ".service")
            for place in self.units.about(name + ".service", "RuntimeDirectory")[
                "RuntimeDirectory"
            ].split():
                shutil.rmtree(self.top / "run" / place, ignore_errors=True)

    def drop(self, plugin):
        """Take the service away. What it has written itself stays until forget()."""
        note = self._live(plugin)
        if not note:
            return
        name = note["name"]
        self._stop(name)
        for file in (name + ".service", "multi-user.target.wants/%s.service" % name):
            (self.units.folder / file).unlink(missing_ok=True)
        folder = self._folder(name)
        for inside in note["files"]:
            (folder / inside).unlink(missing_ok=True)
        for place, _, _ in os.walk(folder, topdown=False):
            if not os.listdir(place):
                os.rmdir(place)
        self.units.ask("daemon-reload")
        self._keep(plugin, {"name": name, "files": [], "rests": False, "gone": True})

    def forget(self, plugin):
        """The settings go too: what a service of this name keeps, by the usual places of SteamOS."""
        note = self._note(plugin)
        if not note:
            return
        self.drop(plugin)
        name = note["name"]
        (self.notes / plugin).unlink(missing_ok=True)
        if (self.units.folder / (name + ".service")).exists():
            return  # Set up again since then, with its maker's own installer.
        for place in ("var/lib/%s", "var/cache/%s", "var/log/%s", "var/log/%s.log"):
            left = self.top / (place % name)
            if left.is_dir() and not left.is_symlink():
                shutil.rmtree(left, ignore_errors=True)
            else:
                left.unlink(missing_ok=True)

    def known(self):
        return sorted(x.name for x in self.notes.iterdir()) if self.notes.is_dir() else []


def _unpacked(about, package, folder, account):
    """The text of the service file, and {name: file} of what goes beside it."""
    import fy_pkg

    try:
        fy_pkg.safe_extract_zip(package.read_bytes(), folder, preserve_exec=True)
        file = folder / about.get("path", "") / about["service"]["service"]
        text = file.read_text()
    except (fy_pkg.PkgError, OSError, ValueError):
        raise Refused("failed") from None
    home = pwd.getpwnam(account).pw_dir
    if not PLAIN.fullmatch(home):
        raise Refused("failed")
    for word, place in about["service"].get("words", {}).items():
        text = text.replace(word, home + place[1:])
    beside = {
        x.relative_to(file.parent).as_posix(): x
        for x in sorted(file.parent.rglob("*"))
        if x.is_file() and x != file
    }
    return text, beside
