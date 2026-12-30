"""Keeps, on disk, what a person said yes to and what went wrong, so that a restart forgets neither.

Whatever cannot be read counts as "nobody said yes", and as "something may still be in Steam's page"."""

import json
from pathlib import Path

import fy_store

NEAR = 600  # Two breaks of Steam's page within this many seconds are one too many.


def _when(value):
    return value if type(value) in (int, float) else None


def _this_start():
    """A name for the time since the headset was started, or "" where Linux does not tell."""
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        return ""


class Answers:
    def __init__(self, path, log=lambda *words: None):
        self.path, self._log = Path(path), log
        try:
            kept = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            kept = {}
        except (OSError, ValueError):
            kept = None
        whole = isinstance(kept, dict)
        kept = kept if whole else {}
        plugins = kept.get("plugins")
        self._plugins = {
            pid: it
            for pid, it in (plugins.items() if isinstance(plugins, dict) else ())
            if isinstance(it, dict) and isinstance(it.get("uses"), list)
        }
        scripts = kept.get("scripts")
        # Who asked to run its own code in Steam's windows, and what the person said. Apart from the yes above.
        self._scripts = {
            pid: it
            for pid, it in (scripts.items() if isinstance(scripts, dict) else ())
            if it in ("asked", "yes", "no", "hold")
        }
        left = kept.get("left")
        # Who may have left something in Steam's page since the headset was started
        self._left = (
            left
            if isinstance(left, dict)
            and left.get("since") == _this_start()
            and isinstance(left.get("plugins"), list)
            else {}
        )
        self.changes_off = _when(kept.get("changes_off"))
        self.rooms_off = kept.get("rooms_off") is True
        # Since when there have been rooms in Steam's page, also over its restarts, or None.
        self.in_page = _when(kept.get("in_page")) if whole else 0

    def _save(self):
        kept = {
            "version": 1,
            "plugins": self._plugins,
            "scripts": self._scripts,
            "changes_off": self.changes_off,
            "rooms_off": self.rooms_off,
            "in_page": self.in_page,
            "left": self._left,
        }
        try:
            fy_store.write_json_atomic(self.path, kept)
            return True
        except (OSError, ValueError) as problem:
            # A full disk must not end the watcher. This Framey still knows; the next one asks again.
            self._log("Decky rooms: could not save", self.path.name, type(problem).__name__)
            return False

    # ---------- a plugin ----------

    def agreed(self, plugin):
        """Yes, to this very code and to all that it asks for."""
        return not self.waits(plugin.id, plugin.code) and self._covers(plugin.id, plugin)

    def _covers(self, pid, found):
        if not found.uses:
            return True  # It asks for nothing of Steam, so nobody has to say yes.
        kept = self._plugins[pid]
        return set(found.uses) <= set(kept["uses"]) and (
            kept.get("helper") is True or not found.helper
        )

    def agree(self, plugin):
        self._plugins[plugin.id] = {
            "uses": sorted(set(plugin.uses)),
            "helper": bool(plugin.helper),
            "code": plugin.code,
        }
        self._save()

    def waits(self, pid, code):
        """Is there no answer about this code? Whatever is unknown was not asked yet, so it waits, switched off."""
        kept = self._plugins.get(pid)
        return kept is None or code not in (kept.get("code"), kept.get("next"))

    def said_yes(self, pid):
        """Was there a yes, perhaps to an older version? Then one that waits asks for more than that."""
        return bool(self._plugins.get(pid, {}).get("uses"))

    def carry_over(self, pid, code, found):
        """An update in place, from this code to what was `found` in its files. The yes counts for both if the new one
        asks for no more: until the files have changed places the old one is still there, and it may come back. What
        could not be read counts as more. Raises OSError when that cannot be kept."""
        if found.whole and not self.waits(pid, code) and self._covers(pid, found):
            self._plugins[pid].update(code=code, next=found.code, stays=found.stays)
            if not self._save():
                raise OSError("the answer could not be saved")

    def still_covers(self, pid, found):
        """New code of the same plugin was `found` in its place. Does the earlier yes go on, because it asks for no more?"""
        if found.whole and self.said_yes(pid) and self._covers(pid, found):
            self._plugins[pid].update(code=found.code, next=found.code, stays=found.stays)
            self._save()

    def allowed(self, pid, code):
        """What a yes to this code allows: (uses, helper)."""
        kept = self._plugins[pid] if not self.waits(pid, code) else {}
        return sorted(kept.get("uses", ())), kept.get("helper") is True

    def needs_no_question(self, pid, found):
        """This code asks for nothing of Steam."""
        if self.waits(pid, found.code):
            self._scripts.pop(pid, None)  # Other code, which nobody said was an update.
            self._plugins[pid] = {
                "uses": [],
                "helper": False,
                "code": found.code,
                "stays": found.stays,
            }
            self._save()

    def needs_no_room(self, pid, code):
        """Known from an earlier look at this very code: it asks for nothing of Steam and does nothing by itself."""
        kept = self._plugins[pid] if not self.waits(pid, code) else {"stays": True}
        return not kept.get("uses") and not kept.get("stays")

    def forget(self, pid):
        """Raises OSError when the disk does not take it, because an old yes must not come back."""
        known = [kept.pop(pid, None) for kept in (self._plugins, self._scripts)]
        if any(known) and not self._save():
            raise OSError("the answer could not be saved")

    def scripts(self, pid):
        """Its own code in Steam's windows: "" (it never asked), "asked", "yes", "no" or "hold"."""
        return self._scripts.get(pid, "")

    def set_scripts(self, pid, said):
        """Raises OSError when a yes or its end cannot be kept."""
        self._scripts[pid] = said
        if not self._save() and said in ("yes", "no"):
            raise OSError("the answer could not be saved")

    def why_off(self, pid):
        return self._plugins.get(pid, {}).get("off")

    def turned_off(self, pids, why):
        for pid in pids:
            if pid in self._plugins:
                self._plugins[pid]["off"] = why
        self._save()

    def turned_on(self, pid):
        """By a person: what went wrong before is forgiven."""
        kept = self._plugins[pid]
        if kept.pop("off", None) or kept.pop("no_changes", None):
            kept.pop("no_changes", None)
            self._save()

    def may_change_pages(self, pid):
        return self.changes_off is None and not self._plugins.get(pid, {}).get("no_changes")

    def no_changes(self, pid):
        if pid in self._plugins:
            self._plugins[pid]["no_changes"] = True
            self._save()

    # ---------- Steam's page ----------

    def may_leave(self, pid):
        """It works in Steam's pages from now on. What it puts there can outlive it, until the headset restarts."""
        if not self.may_have_left(pid):
            self._left = {"since": _this_start(), "plugins": [*self._left.get("plugins", []), pid]}
            self._save()

    def may_have_left(self, pid):
        return pid in self._left.get("plugins", ())

    def set_in_page(self, since):
        if self.in_page != since:
            self.in_page = since
            self._save()

    def lost_page(self, breaks, now):
        """Steam's page went away with rooms in it. `breaks(since)` tells how often it did. Twice within ten minutes
        takes the plugins' changes to its pages away, and twice more all rooms. If nobody can tell, once is enough."""
        count = breaks(max(now - NEAR, self.in_page or 0, self.changes_off or 0))
        if count is None or count >= 2:
            if self.changes_off is None:
                self.changes_off = now
            else:
                self.rooms_off = True
            self._save()

    def allow_again(self):
        """By a person, after Steam kept restarting."""
        self.changes_off, self.rooms_off = None, False
        self._save()
