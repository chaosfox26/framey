"""Keeps a plugin's one earlier copy safe while another version is put in place."""

import contextlib

from fy_receipts import build_of
from fy_update_words import UpdateError


def settings_along(host, pid, **more):
    """Around the first start of an update: settings that wait for this version come along. See fy_version_settings."""
    part = host.use("fy_version_settings") if hasattr(host, "use") else None
    return part.coming(host, pid, **more) if part else contextlib.nullcontext()


def settings_reset(host, pid):
    """The person threw the settings away, and it worked."""
    if hasattr(host, "use") and (part := host.use("fy_version_settings")):
        part.reset(host, pid)


def standing_still(host, pid):
    """Around the exchange of its files: its program has ended, so that no start of it meets those of another version."""
    part = host.use("fy_version_settings") if hasattr(host, "use") else None
    return part.still(host, pid) if part else contextlib.nullcontext()


class KeptCopy:
    """The swap in framey.py empties .old-NAME first, so the earlier copy waits elsewhere.

    .hold-NAME: a start after a power cut puts it back as .old-NAME.
    .stage-NAME.kept: the new version is complete, so such a start clears it away, unless
    the installed one had not become .old-NAME yet.

    A linked plugin has the person's own folders beside it, so nothing there is touched
    unless it carries Framey's .version file. fy_install.py owns that rule and the delete that
    a power cut cannot turn into a folder Framey no longer knows.
    """

    def __init__(self, host, dest):
        self.host, self.log = host, host.log
        self.dest = dest
        self.claimed = False
        self.stage = dest.with_name(".stage-" + dest.name)
        self.old = dest.with_name(".old-" + dest.name)
        self.hold = dest.with_name(".hold-" + dest.name)
        self.spare = dest.with_name(".stage-" + dest.name + ".kept")
        self.owner = host.use("fy_install")

    def _folder(self, path):
        return path.is_dir() and not self.host._link(path)

    def claim(self):
        """Refuse every name this swap would use if Framey did not make what is there."""
        for path in (self.stage, self.old, self.hold, self.spare):
            try:
                self.owner.claim(self.host, path)
            except OSError as e:
                raise UpdateError("not_framey", str(e)) from None
        self.claimed = True

    def set_aside(self):
        self.claim()
        if self._folder(self.hold):
            self.owner.discard(self.host, self.old)
        elif self._folder(self.old):
            self.old.rename(self.hold)

    def release(self):
        """Call once the new version is fully written: the installed one becomes the copy to keep.

        Not when it is the very same one. It may be damaged, so the earlier copy stays the one to go back to.
        """
        if build_of(self.stage) and build_of(self.stage) == build_of(self.dest):
            return
        if self._folder(self.hold):
            self.owner.remove(self.host, self.spare)
            self.hold.rename(self.spare)

    def settle(self):
        """Call when the swap is over, however it ended."""
        if not self.claimed:
            return
        if not self.dest.exists():
            # Even undoing failed, so .old-NAME is the working version. The next start puts it back.
            self.log("the plugin folder is missing; its copies were left for the next start")
            return
        try:
            if self._folder(self.hold):
                self.owner.discard(self.host, self.old)
                self.hold.rename(self.old)
            elif self._folder(self.spare):
                if self.old.exists():
                    self.owner.remove(self.host, self.spare)
                else:
                    self.spare.rename(self.old)
        except OSError as e:
            self.log("the earlier copy was left in its waiting place:", e)
