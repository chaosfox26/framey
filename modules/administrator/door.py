"""The administrator's part itself: answers one request at the door, then ends.

SteamOS starts it for each connection, with the connection as its input and output. An answer is lines of JSON;
the last one has "ok" or "error". Hanging up while something is fetched stops the fetching.
"""

import contextlib
import fcntl
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import units
from asked import LINE_MAX, Refused, read
from service import Services
from shelf import BLOCK, Shelf

VERSION = 1
SILENT = 60  # Seconds without a word from the fetcher.
PATIENCE = 60  # Seconds that a change waits for the one before it.
SPARE = 32 << 20
# A file of this part, inside its folder.
NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*){0,7}")
FAILED = "failed-version"  # The renewal that did not work last.
COPY = ".before-"  # No plugin's name begins with a dot.


class Door:
    def __init__(self, home=units.HOME, say=None, systemd=None):
        self.home = Path(home)
        self.large = self.home / units.ROOM
        self.shelf = Shelf(self.large / "plugins")
        # Settings and data of the helpers, and what is made anew for them.
        self.kept, self.cache = self.large / "kept", self.large / "cache"
        self.units = systemd or units.Units()
        self.services = Services(self.home, self.units)
        self.say = say or (lambda value: print(json.dumps(value), flush=True))

    def answer(self, line):
        try:
            asked = read(line)
            work = getattr(self, "do_" + asked.pop("do"))
            if work in (self.do_version, self.do_list, self.do_log, self.do_fetch, self.do_look):
                return {"ok": True, **work(**asked)}
            with self.alone():
                return {"ok": True, **work(**asked)}
        except Refused as error:
            return error.answer()
        except (BrokenPipeError, ConnectionResetError):
            raise
        except OSError as error:
            full = error.errno in (28, 122)  # No space left, or none left for this account.
            print("framey-admin:", error, file=sys.stderr)
            return {"error": "full" if full else "failed"}
        except (subprocess.SubprocessError, ValueError) as error:
            print("framey-admin:", error, file=sys.stderr)
            return {"error": "failed"}

    @contextlib.contextmanager
    def alone(self, name="lock", patience=PATIENCE):
        """One change at a time. The next one waits, so that Remove never leaves a right behind."""
        end = time.monotonic() + patience
        with open(self.home / name, "w") as lock:
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= end:
                        raise Refused("busy") from None
                    time.sleep(0.1)
            yield

    def settle(self):
        """Finish an exchange of this part that a power cut broke off. While one is going on, this leaves it alone."""
        import place

        if not place.unfinished(self.home):
            return
        with contextlib.suppress(Refused), self.alone(patience=0):
            place.finish(self.home, self.units)

    def do_version(self):
        return {"version": VERSION, "framey": self.framey()}

    def framey(self):
        """The version of Framey that this part came with."""
        file = self.home / "part/framey-version"
        return file.read_text().strip() if file.exists() else ""

    def do_list(self):
        from fy_admin_entry import SERVICE

        def about(plugin, which):
            found = self.shelf.now(plugin, which)
            return found and {key: found.get(key) for key in ("version", "right", "package")}

        def undone(plugin):
            was = self.shelf.now(plugin, "undo")
            return was and {"package": (was["now"] or {}).get("package")}

        def all_of(plugin):
            found = {one: about(plugin, one) for one in which}
            service = found["now"] and found["now"]["right"] == SERVICE
            return {
                **found,
                "undo": undone(plugin),
                "rests": self.services.resting(plugin),
                "there": self.services.whole(plugin) if service else None,
            }

        folder = self.shelf.folder
        names = sorted(x.name for x in folder.iterdir()) if folder.is_dir() else []
        which = ("now", "next", "before")
        return {"plugins": {x: all_of(x) for x in names}}

    def do_fetch(self, id):  # noqa: A002
        """Only one is fetched at a time, but other changes need not wait for it."""
        from fy_admin_entry import BACKEND, SERVICE

        coming = Shelf(self.large / "coming")
        with self.alone("fetching", 0):
            shutil.rmtree(coming.folder, ignore_errors=True)
            try:
                with self.fetching({"id": id}) as stream:
                    about = self.heard(stream)
                    if about.get("right") not in (BACKEND, SERVICE):
                        raise Refused("not_yet")
                    files = about.pop("files")
                    self.room(sum(x["size"] for x in files))
                    named = {
                        x["sha256"]: (x["name"], self.blocks(stream, x["size"])) for x in files
                    }
                    coming.put(id, about, named)
                with self.alone():
                    self.shelf.take(coming, id)
            finally:
                shutil.rmtree(coming.folder, ignore_errors=True)
        return {"version": about["version"]}

    def do_look(self):
        """Renew this part from Framey's newest package. Whoever asks names nothing, and it never becomes older."""
        import place

        coming = Shelf(self.large / "coming")
        with self.alone("fetching", 0):
            shutil.rmtree(coming.folder, ignore_errors=True)
            try:
                with self.fetching({"newer_than": self.newest_tried()}) as stream:
                    about = self.heard(stream)
                    files = about.pop("files")
                    names = {x["name"]: x["sha256"] for x in files}
                    if not place.newer(about["version"], self.framey() or "0.0"):
                        raise Refused("failed")
                    if not set(place.OWN) <= set(names) or not all(map(NAME.fullmatch, names)):
                        raise Refused("failed")
                    self.room(sum(x["size"] for x in files))
                    for x in files:
                        blocks = self.blocks(stream, x["size"])
                        coming.put(x["sha256"], {}, {x["sha256"]: (x["name"], blocks)})
                sources = {name: coming.folder / sha / sha for name, sha in names.items()}
                with self.alone():
                    try:
                        place.put(self.account(), sources, about["version"], self.home, self.units)
                    except Exception:
                        units.write(self.home / FAILED, about["version"] + "\n")
                        os.utime(self.home / FAILED)
                        raise
            except Refused as error:
                if error.code == "newest":
                    return {"renewed": False}
                raise
            finally:
                shutil.rmtree(coming.folder, ignore_errors=True)
        return {"renewed": True, "framey": about["version"]}

    def newest_tried(self):
        """This version, or a newer one that did not work: for a day, that one is not fetched again."""
        import place

        now, file = self.framey() or "0.0", self.home / FAILED
        if not file.exists() or not 0 <= time.time() - file.stat().st_mtime < 86400:
            return now
        failed = file.read_text().strip()
        return failed if place.newer(failed, now) else now

    def room(self, size):
        if size + SPARE > shutil.disk_usage(self.large).free:
            raise Refused("full")

    @contextlib.contextmanager
    def fetching(self, wanted):
        """The connection to the fetcher, which ends when it is closed."""
        with socket.socket(socket.AF_UNIX) as line:
            line.settimeout(SILENT)
            line.connect(units.FETCH_DOOR)
            line.sendall(json.dumps(wanted).encode() + b"\n")
            with line.makefile("rb") as stream:
                yield stream

    def heard(self, stream):
        """Pass on how far it is, until the fetcher names what it brings."""
        while line := stream.readline(1 << 16):
            said = json.loads(line)
            if "error" in said:
                raise Refused(
                    said["error"], **{k: v for k, v in said.items() if k in ("needs", "name")}
                )
            if "files" in said:
                return said
            self.say(said)
        raise Refused("failed")

    def blocks(self, stream, size):
        while size:
            block = stream.read(min(size, BLOCK))
            if not block:
                raise Refused("failed")
            size -= len(block)
            yield block

    def do_use(self, id):  # noqa: A002
        """Framey has ended the helper. Its settings are copied first, for the way back."""
        if self.shelf.now(id, "next"):
            self.units.end(units.name(id))
            self.exchange(id)
        return self.opened(id, self.shelf.use(id))

    def exchange(self, plugin):
        settings, copy = self.kept / plugin, self.kept / (COPY + plugin)
        self.shelf.confirm(
            plugin
        )  # Else a copy that breaks off could be taken for the one of an earlier exchange.
        shutil.rmtree(copy, ignore_errors=True)
        if settings.is_dir():
            sizes = (
                os.lstat(os.path.join(f, x)).st_size
                for f, _, names in os.walk(settings)
                for x in names
            )
            self.room(sum(sizes))
            # It keeps the owners, and follows no link.
            subprocess.run(["cp", "-a", "--", settings, copy], check=True, timeout=300)
        self.shelf.use(plugin, copy.is_dir())

    def do_undo(self, id):  # noqa: A002
        """An update did not work: the version from before, with its settings as they were."""
        was = self.shelf.now(id, "undo")
        if was:
            self.units.end(units.name(id))
            copy = self.kept / (COPY + id)
            if copy.is_dir() or not was["settings"]:  # Else a power cut came after this step.
                shutil.rmtree(self.kept / id, ignore_errors=True)
            if copy.is_dir():
                copy.rename(self.kept / id)
        if self.shelf.undo(id) is None:
            return self.do_remove(id)
        return self.opened(id, self.shelf.now(id))

    def do_keep(self, id):  # noqa: A002
        """The update works, or what was fetched is not wanted any more."""
        self.shelf.keep(id)
        shutil.rmtree(self.kept / (COPY + id), ignore_errors=True)
        return {}

    def do_restore(self, id):  # noqa: A002
        self.units.end(units.name(id))
        return self.opened(id, self.shelf.restore(id))

    def opened(self, plugin, now):
        from fy_admin_entry import SERVICE

        if now["right"] == SERVICE:
            self.close(plugin)
            package = next(sha for sha, name in now["files"].items() if name == "package.zip")
            file = self.shelf.folder / plugin / package
            self.services.put(plugin, now, file, self.account())
        else:
            self.services.drop(plugin)
            self.units.put(units.helper(plugin, self.account()))
        return {"version": now["version"]}

    def close(self, plugin):
        """No helper of this plugin any more, if there was one."""
        if (self.units.folder / (units.name(plugin) + ".socket")).exists():
            self.units.rest(units.name(plugin))
        self.units.drop(units.name(plugin))

    def do_rest(self, id):  # noqa: A002
        """The plugin is turned off, or its helper has to go. That one ends with Framey's line to it, unless it hangs."""
        self.services.rest(id)
        self.units.end(units.name(id))
        return {}

    def do_wake(self, id):  # noqa: A002
        self.services.wake(id)
        return {}

    def account(self):
        return (self.home / "account").read_text().strip()

    def do_remove(self, id):  # noqa: A002
        self.services.drop(id)
        self.close(id)
        self.shelf.remove(id)
        for left in (
            self.cache / id,
            self.kept / (COPY + id),
        ):  # Unpacked again at every start, and the way back.
            shutil.rmtree(left, ignore_errors=True)
        return {}

    def do_forget(self, id):  # noqa: A002
        """The settings and data of a plugin that is not in use any more."""
        if self.shelf.now(id):
            raise Refused("in_use")
        self.services.forget(id)
        for place in (self.kept, self.cache):
            shutil.rmtree(place / id, ignore_errors=True)
            if (place / id).exists():
                raise Refused("not_removed")
        return {}

    def do_log(self, id):  # noqa: A002
        unit = self.services.name(id) or units.name(id) + "@*"
        words = ["journalctl", "-q", "-o", "cat", "-n", "200", "-u", unit + ".service"]
        done = subprocess.run(
            words, capture_output=True, text=True, errors="replace", timeout=20, check=True
        )
        return {"log": done.stdout[-32768:]}

    def do_leave(self):
        """Take away every plugin with its settings, and then this part itself."""
        import place

        places = (self.shelf.folder, self.kept, self.cache)
        for plugin in sorted(
            x
            for x in {
                *(x.name for one in places if one.is_dir() for x in one.iterdir()),
                *self.services.known(),
            }
            if not x.startswith(".")
        ):
            self.do_remove(plugin)
            self.do_forget(plugin)
        self.units.drop(units.FETCH)
        self.units.drop(units.DOOR)
        place.away(self.home)
        if self.home.exists():
            raise Refused("not_removed")
        return {}


if __name__ == "__main__":
    door = Door()
    try:
        door.settle()
    except Exception as error:  # What was asked is answered all the same.
        print("framey-admin: not finished:", error, file=sys.stderr)
    try:
        door.say(door.answer(sys.stdin.buffer.readline(LINE_MAX + 1)))
    except (BrokenPipeError, ConnectionResetError):
        os._exit(0)
