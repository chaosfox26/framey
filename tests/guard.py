"""Keeps a test inside its own temporary folder and off the network.

`install()` adds a Python audit hook. It refuses, and remembers, any attempt to:
- reach another computer, look up a name, or connect to Steam's debugger on port 8080;
- write outside the temporary folder, or read the real home folder;
- use the throwaway home that `tests/run.py` gives a file: a test that needs a home makes
  its own. Only so does it also pass where nobody gives it one, as with plain `unittest`;
- run a program that changes the system, such as sudo or systemctl.

Remembering matters because Framey catches most errors: a refused call alone
would often go unnoticed. `tests/run.py` fails the test that made the attempt.

The hook sees this Python process only, not programs a test starts. Those are held by
the test room (offline.py): it refuses the same things, but a write that it refuses is
an ordinary error to the program and is not reported.
"""

import ipaddress
import os
import pathlib
import pwd
import socket
import sys
import tempfile
from shutil import which  # Its own copy: a test may put another one in shutil's place.

ROOT = pathlib.Path(__file__).resolve().parents[1]
STEAM_PORT = 8080
SYSTEM_PROGRAMS = frozenset(
    "sudo su pkexec systemctl loginctl systemd-run busctl steam steamos-update "
    "steamos-enable-sshd steamos-devkit-mode".split()
)
LOOKUPS = ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo")
WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# Audit event -> positions of (path, dir_fd) pairs that the call changes.
CHANGES = {
    "os.mkdir": ((0, 2),),
    "os.rmdir": ((0, 1),),
    "os.remove": ((0, 1),),
    "os.rename": ((0, 2), (1, 3)),
    "os.link": ((1, 3),),
    "os.symlink": ((1, 2),),
    "os.truncate": ((0, None),),
    "os.chmod": ((0, 2),),
    "os.chown": ((0, 3),),
    "os.utime": ((0, 3),),
}

refused = []
_installed = False


class Refused(RuntimeError):
    """A test tried to reach outside its own temporary folder."""


def _inside(path, folders):
    return any(path == folder or path.startswith(folder + "/") for folder in folders)


def _locate(path, dir_fd=None):
    """The real location a call would change, or None when it cannot be known."""
    if isinstance(path, int):
        return None
    path = os.fsdecode(path)
    if not os.path.isabs(path):
        try:
            base = os.readlink("/proc/self/fd/%d" % dir_fd) if (dir_fd or -1) >= 0 else os.getcwd()
        except OSError:
            return None
        path = os.path.join(base, path)
    # The last part may be a link that the call replaces rather than follows.
    parent, name = os.path.split(os.path.normpath(path))
    return os.path.join(os.path.realpath(parent), name)


def _refuse(what):
    refused.append(what)
    raise Refused("The test guard refused to " + what)


def _loopback(host):
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class _Rules:
    def __init__(self, folder, lent):
        home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
        self.home = (home,) if home != "/" else ()
        self.lent = (os.path.realpath(lent),) if lent else ()
        self.writable = (os.path.realpath(folder), "/dev", "/proc")
        tools = [sys.prefix, sys.base_prefix, sys.exec_prefix, *filter(os.path.isabs, sys.path)]
        # The test browser, jsdom and React are often in somebody's home.
        tools += filter(None, map(os.environ.get, ("PLAYWRIGHT_BROWSERS_PATH", "FRAMEY_JSDOM")))
        self.readable = self.writable + tuple(map(os.path.realpath, (ROOT, *tools)))

    def write(self, path, dir_fd=None):
        place = _locate(path, dir_fd)
        self.use_lent_home(place)
        if place and not _inside(place, self.writable):
            _refuse("change " + place)

    def read(self, path):
        place = _locate(path)
        self.use_lent_home(place)
        if place and _inside(place, self.home) and not _inside(place, self.readable):
            _refuse("read the real home folder: " + place)

    def use_lent_home(self, place):
        if place and _inside(place, self.lent):
            _refuse("use a home folder, and needs its own: " + place)

    def address(self, connection, address):
        if connection.family not in (socket.AF_INET, socket.AF_INET6):
            return
        if not _loopback(address[0]):
            _refuse("contact %s port %s" % address[:2])
        if address[1] == STEAM_PORT:
            _refuse("contact Steam's debugger on port %d" % STEAM_PORT)

    def program(self, executable, env=None, searched=False):
        """`searched`: a bare name is looked up in PATH. Otherwise the system takes it from the working folder."""
        asked = os.fsdecode(executable)
        name = os.path.basename(asked)
        if name not in SYSTEM_PROGRAMS:
            return
        places = [asked if "/" in asked else which(asked, path=os.pathsep.join(os.get_exec_path(env)))]
        if not searched:
            places.append(asked)
        for place in places:
            if not place or not _inside(os.path.abspath(place), self.writable) or self.starts_another(place):
                _refuse("run the system program " + name)

    def starts_another(self, place):
        """A link to the real one, or a file that cannot start: then the system goes on to the next folder of PATH."""
        real = os.path.realpath(place)
        if not _inside(real, self.writable):
            return os.path.basename(real) in SYSTEM_PROGRAMS
        try:
            with open(real, "rb") as file:
                first = file.readline(256)
        except FileNotFoundError:
            return False  # Named with its folder, and not there: nothing starts.
        except OSError:
            return True
        words = first[2:].split() if first.startswith(b"#!") else []
        return not words or not os.path.exists(words[0])

    def hook(self, event, args):
        if event == "open":
            path, mode, flags = args
            if isinstance(path, int):
                return
            if flags & WRITES:
                # os.open has no mode, and does not report the folder it is relative to.
                if mode is not None or os.path.isabs(path):
                    self.write(path)
            elif os.path.isabs(path):
                self.read(path)
        elif event in CHANGES:
            for path, folder in CHANGES[event]:
                self.write(args[path], None if folder is None else args[folder])
        elif event in ("os.listdir", "os.scandir"):
            if args[0] is not None and not isinstance(args[0], int):
                self.read(args[0])
        elif event in ("socket.connect", "socket.sendto"):
            self.address(args[0], args[-1])
        elif event in LOOKUPS:
            host = args[0][0] if event == "socket.getnameinfo" else args[0]
            if host is not None and not _loopback(host):
                _refuse("look up the network name %s" % host)
        elif event in ("subprocess.Popen", "os.posix_spawn", "os.exec"):
            popen = event == "subprocess.Popen"
            self.program(args[0], args[3] if popen else None, popen)


def install(folder=None, lent=None):
    """Guard this process until it ends. Only `folder`, or the temporary folder, may be written.

    `lent` is a home inside it that no test may use.
    """
    global _installed
    if not _installed:
        _installed = True
        sys.dont_write_bytecode = True  # Python's cache lies next to the code, so it would be refused.
        sys.addaudithook(_Rules(folder or tempfile.gettempdir(), lent).hook)


def active():
    return _installed


def take():
    """Return what was refused since the last call, and forget it."""
    found = refused[:]
    del refused[: len(found)]
    return found
