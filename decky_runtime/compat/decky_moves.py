"""Moves a Decky plugin's older files to where the plugin looks for them now, so that nothing is lost.

Decky's migrate_settings, migrate_runtime, migrate_logs and migrate_any end here, once there is something to move.
Front door: Mover.move(target, source) gives the new place, or "" when nothing was moved.

Everything it finds is copied first, to `older-files` in the plugin's data. Then each file gets its new place by a
rename, which needs no space and happens whole or not at all. Where two have the same name, the newer one stays and the
other goes to `older-files`. moves.json there says what was begun, so a start that was cut off is finished by the next.
Only _give_up deletes a file, and only after it has read the same content elsewhere. Folders go only when empty.
Why each case is as it is: assessment/design/decky-old-ways.md.
"""

import filecmp
import json
import os
import shutil
import stat
import time
from pathlib import Path

KEPT = "older-files"
NOTES, NEWS = "moves.json", "news.txt"
DECKY_HOME = "decky-home"  # As decky_backend.py names it.
# A plugin has ten seconds to start, and this happens in them. What is more gets its new place without a copy.
MOST_BYTES, MOST_FILES = 200_000_000, 1_000
SPARE = 50_000_000  # Bytes that a copy leaves free on the drive.
MOST_COPIES = 20  # For a plugin that fills its old place anew all the time. Nothing here is ever deleted by itself.
# Folders of the home that many programs share. One folder in them can be a plugin's; they themselves cannot.
SHARED = (
    ".config .local .local/share .local/state .local/bin .cache .var .var/app homebrew homebrew/plugins "
    "homebrew/settings homebrew/data homebrew/logs homebrew/services homebrew/themes Desktop Documents Downloads "
    "Music Pictures Public Templates Videos Games"
).split()
# Never a Decky plugin's, with all that is in them: Framey, Steam, and keys.
CLOSED = (
    "framey .config/framey .local/share/framey .local/state/framey .config/frame-fan frame-fan "
    ".steam .local/share/Steam .var/app/com.valvesoftware.Steam .ssh .gnupg .pki .password-store "
    ".local/share/keyrings .config/systemd .local/share/systemd"
).split()
TEMPORARY = ("/tmp", "/var/tmp")
FRAMEYS_LOGS = ("plugin.log", "worker.err")


def free(folder):
    return shutil.disk_usage(folder).free


def same_drive(one, other):
    return os.lstat(one).st_dev == os.stat(other).st_dev


def within(path, folder):
    return path == folder or folder in path.parents


def holds_nothing(file):
    """Whether a settings file says nothing yet, as SettingsManager makes one."""
    try:
        if file.stat().st_size > 16:
            return False
        return file.read_bytes().strip() in (b"", b"{}", b"[]", b"null")
    except OSError:
        return False


def plain(path):
    """A file or folder, but no link."""
    mode = path.lstat().st_mode
    return stat.S_ISREG(mode) or stat.S_ISDIR(mode)


def content(path):
    """(bytes, files, a mark that changes with any of them) of a file or a whole folder, without following a link."""
    size, seen = 0, []
    for file in everything(path):
        info = file.lstat()
        if not stat.S_ISDIR(info.st_mode):
            size += info.st_size
            seen.append([str(file.relative_to(path)), info.st_size, info.st_mtime_ns])
    return size, len(seen), sorted(seen)


def everything(path):
    yield path
    if path.is_dir() and not path.is_symlink():
        for entry in sorted(path.iterdir()):
            yield from everything(entry)


def unused(path):
    """This path, or the next one with a number, that nothing has yet."""
    number, found = 1, path
    while os.path.lexists(found):
        number += 1
        found = path.with_name("%s (%d)" % (path.name, number))
    return found


def copy(source, target, sync=False):
    """A file, link or folder. A file is there whole or not at all, and what is there already stays."""
    if source.is_symlink():
        if not os.path.lexists(target):
            os.symlink(os.readlink(source), target)
    elif source.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        for entry in sorted(source.iterdir()):
            copy(entry, target / entry.name, sync)
        shutil.copystat(source, target)
        target.chmod(target.stat().st_mode | stat.S_IRWXU)  # Or nobody could move what is in it.
    elif source.is_file() and not (target.is_file() and same(source, target)):
        part = unused(target.with_name(".part-" + target.name[:200]))
        try:
            shutil.copy2(source, part, follow_symlinks=False)
            if sync:
                with open(part, "rb") as written:
                    os.fsync(written.fileno())
            os.replace(part, target)
        except OSError:
            part.unlink(missing_ok=True)
            raise


def same(one, other):
    if one.is_symlink() or other.is_symlink():
        both = one.is_symlink() and other.is_symlink()
        return both and os.readlink(one) == os.readlink(other)
    return filecmp.cmp(one, other, shallow=False)


class Stays(Exception):
    """Why something is not moved, in words for the plugin's log."""


class Mover:
    def __init__(self, own, homes, log, fresh=(), began=0.0):
        """own: the plugin's config, data and logs folders. homes: the person's, and that of this program.
        fresh: those of `own` that held nothing when this start `began`, so what was made in them since are defaults."""
        self.config, self.data, self.logs = (Path(folder).resolve() for folder in own)
        self.homes = [Path(home).resolve() for home in homes]
        self.fresh = [Path(folder).resolve() for folder in fresh]
        self.began, self.log = began, log
        self.kept = self.data / KEPT
        self.news = ""

    def move(self, target, source):
        """Never fails: a plugin must start also when its older files cannot be moved."""
        source, target = Path(os.path.abspath(source)), Path(os.path.abspath(target))
        try:
            return self._move(target, source)
        except Stays as why:
            self.log.warning("Older files stay where they are, in %s: %s", self.short(source), why)
        except (OSError, ValueError) as problem:
            why = problem.strerror if isinstance(problem, OSError) else None
            self.log.error(
                "Older files could not be moved, and stay where they are, in %s: %s",
                self.short(source),
                why or type(problem).__name__,
            )
        return ""

    def _move(self, target, source):
        target, linked = target.resolve(), source.is_symlink()
        source = source.parent.resolve() / source.name
        real = source.resolve()
        for place in {source, real}:
            self._may_take(place)
        if not any(within(target, folder) for folder in (self.config, self.data, self.logs)):
            raise Stays("the plugin names a new place outside of its own folders")
        folder = real.is_dir()
        goal = target if folder else target / source.name
        if goal == real:
            return str(goal)
        if within(target, real):
            raise Stays("the new place is inside the old one")

        notes = self._notes()
        size, files, mark = content(real)
        if not files:
            return ""  # Only empty folders.
        mine = [n for n in notes if (n["from"], n["to"]) == (str(source), str(target))]
        if any(note.get("left") == mark for note in mine):
            return ""  # It could not be taken away from there, and is unchanged since it was moved.
        note = next((n for n in mine if not n["done"]), None)
        target.mkdir(parents=True, exist_ok=True)
        apart = linked or not same_drive(real, target)
        against = ""  # Why there will be no copy.
        if size > MOST_BYTES or files > MOST_FILES:
            against = "they are too large for one"
        elif size * (1 if linked or not apart else 2) + SPARE > free(self.data):
            against = "the drive is too full"
        elif len(notes) >= MOST_COPIES and not apart:
            against = "there are %d already" % MOST_COPIES
        if apart and against:
            raise Stays("they would have to be copied, but " + against)
        if note is None:
            ours = source.name.startswith((NOTES, NEWS))
            name = unused(self.kept / (("old " if ours else "") + source.name)).name
            note = {"from": str(source), "to": str(target), "kept": name, "done": False}
            # Seconds: a file in the new place that is younger was made by the plugin itself, as a default.
            fresh = any(within(target, folder) for folder in self.fresh)
            note["defaults_since"] = self.began if fresh else None
            note["defaults_until"] = time.time()  # What a person changes later is no default.
            notes.append(note)
        note["copied"] = not against
        self._write(notes)
        kept = self.kept / note["kept"]
        try:
            self._carry_out(real, goal, kept, note, linked)
            if linked:
                os.replace(source, unused(self.kept / (source.name + " - link")))
        except OSError as problem:
            # The plugin goes on, so from here on its own files are no longer mere defaults.
            note["defaults_since"] = None
            self._write(notes)
            self.log.error(
                "Moving older files from %s stopped: %s. The rest is still there, and the next start goes on.",
                self.short(source),
                problem.strerror or type(problem).__name__,
            )
            return str(goal)
        note["done"] = True
        if os.path.lexists(source):
            note["left"] = content(real)[2]
        self._write(notes)
        self._say(source, goal, against)
        return str(goal)

    def _carry_out(self, real, goal, kept, note, linked):
        if note["copied"]:
            copy(real, kept)
        if linked:  # What the link leads to stays, so the copy of it is what gets the new place.
            real = unused(self.kept / ".on-its-way")
            copy(kept, real)
        self._place(real, goal, kept, note)

    def _place(self, source, goal, kept, note):
        """One file or folder to its new place."""
        if self._frameys(goal):
            self._set_aside(source, kept)
        elif not os.path.lexists(goal):
            self._bring(source, goal)
        elif source.is_dir() and goal.is_dir() and plain(source) and plain(goal):
            for entry in sorted(source.iterdir()):
                self._place(entry, goal / entry.name, kept / entry.name, note)
            self._empty(source)
        elif self._counts(source, goal, note):
            self._bring(goal, self._beside(kept, " - replaced"))
            self._bring(source, goal)
        else:
            self._set_aside(source, kept)

    def _set_aside(self, source, kept):
        """It does not get its new place, because something better is there."""
        self._bring(source, kept if self._may_cover(source, kept) else self._beside(kept, ""))

    def _counts(self, source, goal, note):
        """Whether the older file takes the place of the one that is there."""
        if not (source.is_file() and goal.is_file() and plain(source) and plain(goal)):
            return False
        if holds_nothing(source):
            return False
        since, made = note.get("defaults_since"), goal.stat().st_mtime
        # Made by the start that wrote the note, which may have been cut off, or by this one.
        default = since is not None and (
            since <= made <= note.get("defaults_until", since) or made >= self.began
        )
        if holds_nothing(goal) or default:
            return True
        return source.stat().st_mtime > made

    def _frameys(self, goal):
        """A name that Framey itself uses in the plugin's folders."""
        if goal.parent == self.logs:
            return goal.name.startswith(FRAMEYS_LOGS)
        return goal in (self.kept, self.data / DECKY_HOME)

    @staticmethod
    def _may_cover(source, kept):
        """Its own copy is there already, or nothing is."""
        return not os.path.lexists(kept) or (
            not (source.is_dir() or kept.is_dir()) and same(source, kept)
        )

    @staticmethod
    def _beside(kept, ending):
        kept.parent.mkdir(parents=True, exist_ok=True)
        return unused(kept.with_name(kept.name + ending))

    def _bring(self, source, goal):
        """To a place where nothing lies, or the same. By a rename; where that cannot be, by a copy."""
        goal.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(source, goal)
        except OSError:
            copy(source, goal, sync=True)
            self._give_up(source, goal)

    def _give_up(self, source, twin):
        """The only thing here that deletes. It looks first whether the same lies in the other place.

        What may not be deleted stays; moves.json then says that it was moved."""
        if source.is_dir() and not source.is_symlink():
            for entry in sorted(source.iterdir()):
                self._give_up(entry, twin / entry.name)
            self._empty(source)
        elif os.path.lexists(twin) and same(source, twin):
            try:
                source.unlink()
            except OSError:
                pass

    @staticmethod
    def _empty(folder):
        try:
            folder.rmdir()  # Only an empty one goes.
        except OSError:
            pass

    def _may_take(self, source):
        if source in (self.config, self.data, self.logs, self.data / DECKY_HOME):
            raise Stays("this is the plugin's own folder")
        if within(source, self.kept):
            raise Stays("this is where Framey keeps them")
        if any(within(source, folder) for folder in (self.config, self.data, self.logs)):
            return
        homes = [home for home in self.homes if home in source.parents]
        temporary = any(Path(folder) in source.parents for folder in TEMPORARY)
        if not homes and not temporary:
            raise Stays("this is not a place for a plugin's files")
        closed, shared = (
            # Also by their real place, because ~/.config or one of them may be a link.
            {
                place
                for home in self.homes
                for name in names
                for place in (home / name, (home / name).resolve())
            }
            for names in (CLOSED, SHARED)
        )
        whole = [*closed, *self.homes, self.config, self.data, self.logs]
        if (
            source in shared
            or any(within(source, folder) for folder in closed)
            or any(source in folder.parents for folder in whole if os.path.lexists(folder))
        ):
            raise Stays("this belongs to others too, not only to this plugin")

    def _notes(self):
        try:
            found = json.loads((self.kept / NOTES).read_bytes())["moves"]
            return [note for note in found if {"from", "to", "kept", "done"} <= {*note}]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def _write(self, notes):
        self.kept.mkdir(parents=True, exist_ok=True)
        said = {
            "about": "Older files that this plugin asked Framey to move. You may delete this folder.",
            "moves": notes,
        }
        part = self.kept / (NOTES + ".part")
        part.write_text(json.dumps(said, indent=1))
        os.replace(part, self.kept / NOTES)

    def _say(self, source, goal, against):
        copy = "A copy is in %s." % self.short(self.kept)
        without = "There is no copy: %s." % against
        self.log.info(
            "Older files moved from %s to %s. %s",
            self.short(source),
            self.short(goal),
            without if against else copy,
        )
        if against and copy not in self.news:
            copy = without
        self.news = "This plugin's older files were moved to their new place. " + copy
        (self.kept / NEWS).write_text(self.news)

    def short(self, path):
        """~ is the person's own home. That of an administrator's plugin is another folder, and is named in full."""
        home = self.homes[0]
        return "~/" + str(path.relative_to(home)) if within(path, home) else str(path)
