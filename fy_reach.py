"""What a file or folder that a person picks for a plugin may be, and the way to it on the disk.

    of(host, mine)           a Reach with this Framey's own folders closed, but for what the asking plugin owns there
    reach.closed(path)       never for a plugin: keys, sign-in files, Framey itself, other plugins
    reach.system(path)       belongs to the system: only to read
    reach.refusal(path, …)   why this one cannot be picked, or None
    reach.look(folder, …)    what is in a folder, without what is closed
    hold(path, flags)        opens it from folder to folder and never through a link
    card(path)               the number of the drive that this is on, or ""

Every path here is a real one, as os.path.realpath gives it. Capital and small letters count as the same when
something is closed, because some drives and game folders see them so.
"""

import contextlib
import fnmatch
import os
import stat
from pathlib import Path

DRIVES = "/run/media"
# Where people hang in drives of their own. SteamOS has the first as a link.
MOUNTS = ("/mnt", "/media")
NUMBERS = "/dev/disk/by-uuid"
# Of the system, nothing that shows other programs at work or leads around these rules.
NEVER = ("/proc", "/sys", "/dev", "/run", "/root", "/var/lib/systemd/coredump")
STEAMS = (
    ".local/share/Steam",
    ".steam/steam",
    ".steam/root",
    ".steam/debian-installation",
    ".var/app/com.valvesoftware.Steam/.local/share/Steam",
)
FLATPAK_BROWSERS = (
    "org.mozilla.firefox io.gitlab.librewolf-community net.waterfox.waterfox app.zen_browser.zen "
    "org.chromium.Chromium com.google.Chrome com.google.ChromeDev com.brave.Browser com.microsoft.Edge "
    "com.vivaldi.Vivaldi com.opera.Opera io.github.ungoogled_software.ungoogled_chromium "
    "org.torproject.torbrowser-launcher org.kde.falkon org.gnome.Epiphany"
).split()
FLATPAK_PASSWORDS = (
    "com.bitwarden.desktop org.keepassxc.KeePassXC com.onepassword.OnePassword me.proton.Pass "
    "org.gnome.World.Secrets com.belmoussaoui.Authenticator"
).split()
# In the home folder. The last part may hold a "*".
FRAMEY = ".config/framey .config/frame-fan .local/share/framey .local/state/framey"
KEYS = (
    ".ssh .gnupg .pki .password-store .local/share/keyrings .local/share/kwalletd .local/share/kwallet* "
    ".config/kwallet* .config/keepassxc .cache/keepassxc .config/Bitwarden .config/1Password .netrc "
    ".git-credentials .config/git/credentials .config/gh .config/gcloud .config/rclone .aws .azure .kube "
    ".docker .npmrc .pypirc .claude .claude.json* .codex .gemini .*_history .Xauthority .ICEauthority"
)
BROWSERS = (
    ".mozilla .config/mozilla .cache/mozilla .librewolf .config/librewolf .waterfox .zen .config/zen "
    ".config/chromium* .cache/chromium .config/google-chrome* .cache/google-chrome* .config/BraveSoftware "
    ".config/microsoft-edge* .config/vivaldi* .config/opera* .local/share/falkon .local/share/epiphany "
    "snap/firefox snap/chromium"
)
PRIVATE = (
    *(FRAMEY + " " + KEYS + " " + BROWSERS).split(),
    *(".var/app/" + name for name in (*FLATPAK_BROWSERS, *FLATPAK_PASSWORDS)),
    # Where Steam keeps who is signed in.
    ".steam/registry.vdf",
    ".steam/steam.token",
    ".var/app/com.valvesoftware.Steam/.steam/registry.vdf",
    ".var/app/com.valvesoftware.Steam/.steam/steam.token",
    *(steam + "/" + name for steam in STEAMS for name in ("config", "local.vdf", "ssfn*")),
)
MOST = 10000  # Entries of one folder that are handed out. With more, a part of the name finds the others.
FOLLOW_NOTHING = os.O_NOFOLLOW | os.O_CLOEXEC


class Unreachable(Exception):
    """`code`: gone, not_dir, unreadable or private."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def under(path, base):
    return path == base or path.startswith(base.rstrip("/") + "/")


def kind_of(error):
    if isinstance(error, PermissionError):
        return "unreadable"
    return "not_dir" if isinstance(error, NotADirectoryError) else "gone"


def hold(path, flags=os.O_RDONLY):
    """A file descriptor of this real path. A link anywhere on the way is an OSError, and a pipe does not wait.
    A folder on the way need not be one that can be listed, as for every other program."""
    parts = Path(path).parts
    at = os.open(parts[0], os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in parts[1:-1]:
            deeper = os.open(part, os.O_PATH | os.O_DIRECTORY | FOLLOW_NOTHING, dir_fd=at)
            os.close(at)
            at = deeper
        if len(parts) == 1:
            return os.dup(at)
        return os.open(parts[-1], flags | FOLLOW_NOTHING | os.O_NONBLOCK, dir_fd=at)
    finally:
        os.close(at)


def card(path):
    """Another card can have the same name, and so the same folder. Its number is its own, and everybody may read it."""
    try:
        drive = os.stat(path).st_dev
        numbers = os.listdir(NUMBERS)
    except OSError:
        return ""
    for number in numbers:
        with contextlib.suppress(OSError):
            if os.stat(os.path.join(NUMBERS, number)).st_rdev == drive:
                return number
    return ""


def of(host, mine=()):
    """Everything of this Framey is closed: its programs with the plugins in them, older copies beside them, and the
    folders of plugins that are only linked. `mine`: folders in there that belong to the plugin that asks."""
    root = Path(host.ROOT)
    own = [root, Path(host.CONF).parent, *root.parent.glob(root.name + ".*")]
    try:
        own += [plugin for plugin in Path(host.PLUGINS).iterdir() if plugin.is_symlink()]
    except OSError:
        pass
    return Reach(host.HOME, own, DRIVES, mine)


class Reach:
    def __init__(self, home, own=(), drives=DRIVES, mine=()):
        self.home, self.drives = os.path.realpath(home), os.path.realpath(drives)
        self.mounts = tuple(dict.fromkeys((*MOUNTS, *map(os.path.realpath, MOUNTS))))
        # A plugin could put a link in the place of its folder, and that would open what it leads to.
        self._mine = [os.path.realpath(x) for x in mine if not os.path.islink(x)]
        self._shut, self._like = set(), {}
        for place in (*NEVER, *own, *(os.path.join(self.home, name) for name in PRIVATE)):
            folder, name = os.path.split(str(place))
            if "*" in name:
                like = self._like.setdefault(folder.casefold(), [])
                like.append(name.casefold())
                continue
            self._shut.add(str(place).casefold())
            real = os.path.realpath(place)
            if not under(self.home, real):  # A link to the home folder closes no more than itself.
                self._shut.add(real.casefold())

    def _shuts(self, folder, name):
        """Both in small letters."""
        return os.path.join(folder, name) in self._shut or any(
            fnmatch.fnmatchcase(name, like) for like in self._like.get(folder, ())
        )

    def closed(self, path):
        if any(under(path, base) for base in self._mine):
            return False
        if under(path, self.drives):
            path = os.path.relpath(path, self.drives)
            at = self.drives.casefold()
            if path == ".":
                return False
        else:
            at, path = "/", path.lstrip("/")
        for name in path.casefold().split("/"):
            if name and self._shuts(at, name):
                return True
            at = os.path.join(at, name)
        return False

    def own(self, path):
        """In the person's home or on a drive."""
        return any(under(path, base) for base in (self.home, self.drives, *self.mounts))

    def system(self, path):
        return not self.own(path) and not under(self.home, path) and path != "/"

    def refusal(self, path, change=False):
        """private, too_wide, home_to_change, system or None. A whole drive is one folder, all drives are not."""
        if self.closed(path):
            return "private"
        every = (
            self.drives,
            os.path.join(self.drives, os.path.basename(self.home)),
            *self.mounts,
        )
        if path in every or (path != self.home and under(self.home, path)):
            return "too_wide"
        if change and path == self.home:
            return "home_to_change"
        return "system" if change and self.system(path) else None

    def nearest(self, path):
        """The folder itself, or the first one above it that can be opened."""
        path = os.path.realpath(path)
        while True:
            if not self.closed(path):
                try:
                    os.close(hold(path, os.O_RDONLY | os.O_DIRECTORY))
                    return path
                except OSError:
                    pass
            if path == "/":
                raise Unreachable("unreadable")
            path = os.path.dirname(path)

    def _kind(self, folder, small, entry):
        """dir, file or None for what is not shown: closed, a link to nothing, a pipe."""
        if self._shuts(small, entry.name.casefold()):
            return None
        try:
            if entry.is_symlink():
                real = os.path.realpath(os.path.join(folder, entry.name))
                if self.closed(real):
                    return None
                mode = os.stat(real).st_mode
                return "dir" if stat.S_ISDIR(mode) else "file" if stat.S_ISREG(mode) else None
            return "dir" if entry.is_dir() else "file" if entry.is_file() else None
        except OSError:
            return None

    def look(self, folder, hidden=False, dirs_only=False, ends=(), find="", names=None):
        """{"entries": [{name, type, size, mtime}], "more": bool, "left": how many are there and not shown}

        `ends`: only files whose names end so. `names`: only these, for files that were picked one by one."""
        if self.closed(folder):
            raise Unreachable("private")
        found, left, small, find = [], 0, folder.casefold(), find.casefold()
        try:
            at = hold(folder, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with os.scandir(at) as entries:
                    for entry in entries:
                        name = entry.name
                        if names is not None and name not in names:
                            continue
                        if find and find not in name.casefold():
                            continue
                        shown = hidden or not name.startswith(".")
                        kind = self._kind(folder, small, entry) if shown else None
                        if kind == "file" and (
                            dirs_only or (ends and not name.casefold().endswith(ends))
                        ):
                            kind = None
                        if kind is None:
                            left += 1
                        else:
                            found.append((kind != "dir", name.casefold(), name, kind))
                found.sort()
                rows = [self._row(at, name, kind) for _, _, name, kind in found[:MOST]]
            finally:
                os.close(at)
        except OSError as error:
            raise Unreachable(kind_of(error)) from None
        return {"entries": rows, "more": len(found) > MOST, "left": left}

    @staticmethod
    def _row(at, name, kind):
        try:
            facts = os.stat(name, dir_fd=at)
        except OSError:  # Gone in this moment.
            return {"name": name, "type": kind, "size": None, "mtime": None}
        size = facts.st_size if kind == "file" else None
        return {"name": name, "type": kind, "size": size, "mtime": int(facts.st_mtime)}
