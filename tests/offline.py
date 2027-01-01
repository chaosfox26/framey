"""The one room that checks, and any tool that starts a copy of Framey, run in.

    python3 -I tests/offline.py COMMAND...

Whatever the command starts stays in the room, and ends with it, also when the
program that opened the room dies:
- Its network is its own. No other computer and no real Steam can be reached.
- Neither can programs outside, by a socket or pipe on disk, a socket with only a
  name (as SteamVR has), or shared memory. The gaps, all on disk outside /tmp and /run:
  a socket or pipe made after the room has opened, and a socket that was made with a
  relative path or renamed since, because Linux does not tell where that one is.
- Its /dev holds harmless devices only: no camera, microphone or controller.
- The whole disk is read-only, except /tmp, which holds a throwaway home and
  temporary folder. These are kept on disk, in test-results.
- Programs that change the system, such as systemctl and sudo, are stand-ins.
- /run, with the desktop session, and ~/.steam are empty.
- When memory runs out, Linux ends the room before it ends Steam.

The command fails when it takes too long, looks for Steam, runs such a program,
or leaves files or programs behind. A write that the disk refuses is not reported
by itself: the command sees an ordinary error.

A program that opens rooms gives its own number in FRAMEY_ROOM_OPENER. Without it, a
room whose opener dies in the first instant ends only when its time is up.

From Python: `enter` runs a command in a room, `inside` says whether this
program is already in one. This file needs nothing else from Framey.
"""

import argparse
import contextlib
import ctypes
import fcntl
import os
import pathlib
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time

STEAM = ("127.0.0.1", 8080)
NAME = "framey-test-room"  # What the room's own disks are called, which `inside` looks for.
SYSTEM_PROGRAMS = (
    "sudo su pkexec systemctl loginctl systemd-run busctl dbus-send gdbus reboot poweroff shutdown "
    "steam steamos-update"
).split()
PATIENCE = 2  # seconds for programs to end after the command has
LIMIT = 400  # seconds for the command itself
ABANDONED = 60  # seconds before a box that nobody holds is removed
MARK = ".framey-test-room"  # The file by which a room knows its own box.
MARK_TEXT = "Made by a Framey test room, which will delete this folder:\n%s\n"

# The caller's other settings are dropped, so nothing leads back to the desktop session or Steam.
# FONTCONFIG_FILE says which letters a browser draws with, and TZ where the clock stands: tools can ask for those of
# another machine.
KEPT = ("PATH", "LANG", "LC_ALL", "TERM", "CI", "PLAYWRIGHT_BROWSERS_PATH", "FONTCONFIG_FILE", "TZ")
KEPT_PREFIX = "FRAMEY_"
DEPTH = "FRAMEY_ROOMS"  # How many rooms this is in. A mistake must not open them without end.
DEEPEST = 3
OPENER = "FRAMEY_ROOM_OPENER"  # The number of the program that opens a room, if it says so.
TOO_LONG = 124  # The exit code when time ran out, as the program `timeout` has it.
ROOT = pathlib.Path(__file__).resolve().parents[1]

DEVICES = ("null", "zero", "full", "random", "urandom")
REFUSED = "/tmp/refused"
# `sudo -n true` only asks whether it would be allowed. The answer is no.
STAND_IN = """#!/bin/sh
[ "${0##*/} $*" = "sudo -n true" ] && exit 1
echo "${0##*/} $*" >> "%s"
echo "This is a test room: ${0##*/} was not run" >&2
exit 1
"""

# From Linux's headers.
SET_FLAGS, UP_AND_RUNNING = 0x8914, 0x41
MS_NOSUID, MS_NODEV, MS_BIND, MS_MOVE, MS_REC = 0x2, 0x4, 0x1000, 0x2000, 0x4000
MOUNT_SETATTR, HERE, RECURSIVE, READ_ONLY, PRIVATE = 442, -100, 0x8000, 0x1, 1 << 18
RULES_CREATE, RULES_APPLY = 444, 446  # Landlock, by which a program limits itself.
RULES_FOR_NAMES = 6  # The first version of it that knows sockets with only a name.
DIE_WITH_PARENT = 1
STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)

libc = ctypes.CDLL(None, use_errno=True)


def inside():
    """Whether this program runs in a room. No setting or variable can pretend so."""
    mounts = pathlib.Path("/proc/self/mountinfo")
    return mounts.is_file() and " - tmpfs %s " % NAME in mounts.read_text()


def _check(result):
    if result:
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number))


def _mount(what, where, kind=None, flags=0, options=None):
    where, kind, options = os.fsencode(where), kind and kind.encode(), options and options.encode()
    _check(libc.mount(os.fsencode(what), where, kind, ctypes.c_ulong(flags), options))


def _change_mounts(where, add=0, remove=0, how=0):
    wanted = struct.pack("4Q", add, remove, PRIVATE, 0)
    place = os.fsencode(where)
    _check(libc.syscall(MOUNT_SETATTR, HERE, place, how, wanted, len(wanted)))


def _own_namespaces():
    user, group = os.getuid(), os.getgid()
    system = os.CLONE_NEWNET | os.CLONE_NEWIPC | os.CLONE_NEWNS | os.CLONE_NEWPID
    os.unshare(os.CLONE_NEWUSER | system)
    pathlib.Path("/proc/self/setgroups").write_text("deny")
    pathlib.Path("/proc/self/uid_map").write_text("%d %d 1" % (user, user))
    pathlib.Path("/proc/self/gid_map").write_text("%d %d 1" % (group, group))


def _close_network():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as any_socket:
        fcntl.ioctl(any_socket, SET_FLAGS, struct.pack("16sH14x", b"lo", UP_AND_RUNNING))


def _outside_name():
    """A made-up socket with only a name, by which a room can tell whether it is closed to them."""
    server = socket.socket(socket.AF_UNIX)
    server.bind("")  # Linux picks a free name.
    server.listen()
    return server


def _close_names(outside):
    """Refuse sockets that have only a name, unless a program in the room made them.

    Some kernels, SteamOS's among them, let a private network reach those outside. Landlock
    stops that, where it is new enough. What counts is the attempt at the end, on any kernel.
    """
    if libc.syscall(RULES_CREATE, None, 0, 1) >= RULES_FOR_NAMES:
        wanted = struct.pack("3Q", 0, 0, 1)
        rules = libc.syscall(RULES_CREATE, wanted, len(wanted), 0)
        _check(rules < 0)
        _check(libc.syscall(RULES_APPLY, rules, 0))
    with socket.socket(socket.AF_UNIX) as visitor:
        if not visitor.connect_ex(outside.getsockname()):
            raise OSError("programs outside, such as SteamVR, would be in reach")


def _doors():
    """The sockets and pipes on disk that programs have open, which a read-only disk leaves usable."""
    rows = [row.split(None, 7) for row in pathlib.Path("/proc/net/unix").read_text().splitlines()]
    found = {row[7] for row in rows if len(row) == 8 and row[7].startswith("/")}
    for link in pathlib.Path("/proc").glob("[0-9]*/fd/*"):
        with contextlib.suppress(OSError):  # It has just been closed, or is somebody else's.
            path = os.readlink(link)
            if path.startswith("/") and stat.S_ISFIFO(os.stat(path).st_mode):
                found.add(path)
    return found


def _close_doors(doors):
    for door in doors:
        if os.path.exists(door):
            with contextlib.suppress(FileNotFoundError):  # Its program has just removed it.
                _mount("/dev/full", door, flags=MS_BIND)  # It answers nobody and refuses writes.


def _needed_from(top, writable):
    """The folders in the old /tmp or /run that the command cannot do without."""
    folders = dict.fromkeys([*writable, os.getcwd(), str(ROOT), sys.prefix])
    return [folder for folder in folders if folder.startswith(top)]


def _close_disk(box, home, writable):
    os.unshare(os.CLONE_NEWNS)  # The program outside still has to remove the box.
    for folder in (box, *writable):
        _mount(folder, folder, flags=MS_BIND)
    _change_mounts("/", add=READ_ONLY, how=RECURSIVE)
    for folder in (box, *writable):
        _change_mounts(folder, remove=READ_ONLY)
    for hidden in (home / ".steam", home / ".cache/ibus"):
        if os.path.isdir(hidden):
            _mount(NAME, os.path.realpath(hidden), "tmpfs", MS_NOSUID | MS_NODEV)
    _own_top_folder(box, _needed_from(("/tmp/", "/run/"), writable))
    _mount("proc", "/proc", "proc", MS_NOSUID | MS_NODEV)


def _mounted_on_demand():
    """Folders that the system mounts when they are used. A room must not make it do that."""
    rows = pathlib.Path("/proc/self/mountinfo").read_text().splitlines()
    return {row.split()[4] for row in rows if " - autofs " in row}


def _own_devices(new):
    """Fill an empty /dev. Terminals opened in the room are its own too."""
    for name in DEVICES:
        pathlib.Path(new, name).touch()
        _mount("/dev/" + name, new + "/" + name, flags=MS_BIND)
    for name in ("shm", "pts"):
        os.mkdir(new + "/" + name)
    _mount(NAME, new + "/shm", "tmpfs", MS_NOSUID | MS_NODEV)
    _mount("devpts", new + "/pts", "devpts", MS_NOSUID, "newinstance,ptmxmode=0666")
    os.symlink("pts/ptmx", new + "/ptmx")
    os.symlink("/proc/self/fd", new + "/fd")
    for number, name in enumerate(("stdin", "stdout", "stderr")):
        os.symlink("fd/%d" % number, new + "/" + name)


def _own_top_folder(box, needed):
    """Replace / by one that belongs to the person, with the same things but the box as /tmp.

    /dev is the room's own, and /run holds only what is needed from there.

    Root is shown as nobody here, because a room may know only one user. Fan Control
    trusts a folder only when root or the person owns every folder above it.
    """
    here, left_out = os.getcwd(), _mounted_on_demand()
    # The new one is built over the old /tmp. What is needed from there is opened first.
    places = {"/tmp": box, **{folder: folder for folder in needed}}
    opened = {place: os.open(folder, os.O_PATH) for place, folder in places.items()}
    new = "/tmp"
    _mount(NAME, new, "tmpfs", MS_NOSUID | MS_NODEV, "mode=0755")
    for entry in list(os.scandir("/")):
        if entry.is_symlink():
            os.symlink(os.readlink(entry.path), new + entry.path)
        elif entry.path not in (*left_out, "/tmp", "/run", "/dev") and entry.is_dir():
            os.mkdir(new + entry.path)
            _mount(entry.path, new + entry.path, flags=MS_BIND | MS_REC)
    os.mkdir(new + "/run")
    os.mkdir(new + "/dev")
    _own_devices(new + "/dev")
    for place, number in opened.items():
        os.makedirs(new + place, exist_ok=True)
        _mount("/proc/self/fd/%d" % number, new + place, flags=MS_BIND | MS_REC)
        os.close(number)
    _change_mounts(new, add=READ_ONLY)
    os.chdir(new)
    _mount(".", "/", flags=MS_MOVE)
    os.chroot(".")
    os.chdir(here)


def _replace_system_programs():
    stand_in = pathlib.Path("/tmp/stand-in")
    stand_in.write_text(STAND_IN % REFUSED)
    stand_in.chmod(0o755)
    found = {shutil.which(name, path="/usr/bin:/usr/sbin:/bin") for name in SYSTEM_PROGRAMS}
    for program in {os.path.realpath(path) for path in found if path}:
        _mount(stand_in, program, flags=MS_BIND)


def _watch_steams_port(visits):
    listener = socket.create_server(STEAM)

    def wait():
        while True:
            visitor, _ = listener.accept()
            visits.append(visitor)
            visitor.close()

    threading.Thread(target=wait, daemon=True).start()


def _others():
    """The other programs in the room, by their command. This one is number 1."""
    found = []
    for entry in os.listdir("/proc"):
        if entry.isdigit() and entry != "1":
            program = pathlib.Path("/proc", entry)
            try:
                name, state = program.joinpath("stat").read_text().split("(", 1)[1].rsplit(")", 1)
                command = program.joinpath("cmdline").read_bytes()
            except OSError:
                continue
            if state.split()[0] not in "ZX":  # Those have ended.
                command = command.replace(b"\0", b" ").decode(errors="replace").strip()
                found.append(command[:200] or name)  # One that is just starting has no command yet.
    return found


def _run(command, environment):
    """Run the command as number 1 in the room, which every orphan is handed to."""
    main = subprocess.Popen(command, env=environment)  # Kept, or Python would wait for it itself.
    while main.returncode is None:
        ended, status = os.wait()
        if ended == main.pid:
            main.returncode = os.waitstatus_to_exitcode(status)
    code = main.returncode
    patience = time.monotonic() + PATIENCE
    while _others() and time.monotonic() < patience:
        time.sleep(0.05)
    return code if code >= 0 else 128 - code


def _in_the_room(command, box, home, writable, environment, opener, doors, outside):
    # When this process ends, for any reason, Linux ends every other program in the room.
    libc.prctl(DIE_WITH_PARENT, signal.SIGKILL)
    if select.select([opener], [], [], 0)[0]:  # The end of this pipe: it died before that line.
        return 1
    try:
        pathlib.Path("/proc/self/oom_score_adj").write_text("1000")
        _close_network()
        _close_disk(box, home, writable)
        _close_doors(doors)
        _replace_system_programs()
        _close_names(outside)
        os.closerange(3, os.sysconf("SC_OPEN_MAX"))  # Such as the box, as it is outside.
    except OSError as error:
        print("This computer does not allow a room for tests: %s" % error)
        return 1
    visits = []
    _watch_steams_port(visits)
    code = _run(command, environment)
    problems = ["left a program running: " + command for command in _others()]
    if visits:
        problems.append("contacted port 8080, where the real Steam listens")
    if os.path.isfile(REFUSED):
        lines = pathlib.Path(REFUSED).read_text().splitlines()
        problems += ["ran the system program " + line for line in lines]
    return _report(problems) or code


def _report(problems):
    for problem in dict.fromkeys(problems):
        print("STRAYED: " + problem)
    return 1 if problems else 0


def _left_behind(box, writable):
    own = {box / name for name in ("home", "tmp", "run", "stand-in", "refused", MARK)}
    for folder in _needed_from("/tmp/", writable):
        place = box / pathlib.PurePath(folder).relative_to("/tmp")
        own.update((place, *place.parents))
    left = [path for path in sorted(box.rglob("*")) if path not in own]
    left = [path for path in left if path.relative_to(box).parts[0] != "cache"]
    if not left:
        return []
    return ["left %d files or folders behind, such as %s" % (len(left), left[0].relative_to(box))]


def _remove(box):
    for path, _, _ in os.walk(box):
        os.chmod(path, 0o700)
    shutil.rmtree(box)


def _lock(box):
    """Mark the box as in use for as long as this process lives. Return None if it already is."""
    number = os.open(box, os.O_RDONLY)
    try:
        fcntl.flock(number, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return number
    except OSError:
        os.close(number)
        return None


def _is_a_box(folder):
    """Whether a room made this very folder. A name proves nothing, and neither does a copy."""
    mark = folder / MARK
    return mark.is_file() and mark.read_text() == MARK_TEXT % folder


def _clear_abandoned(base):
    """Remove the boxes of rooms that were killed before they could do so, and nothing else."""
    for box in base.glob("room-*"):
        try:
            old = time.time() - box.stat().st_mtime > ABANDONED
            if old and _is_a_box(box) and _lock(box) is not None:
                _remove(box)
        except (OSError, ValueError):
            continue  # Another room was faster, or it is something else.


def _make_box():
    """On disk when possible, because on SteamOS /tmp is memory that Steam needs."""
    base = pathlib.Path(os.environ.get("FRAMEY_ROOM_FOLDER") or ROOT / "test-results")
    try:
        base.mkdir(exist_ok=True)
        base = base.resolve()
        _clear_abandoned(base)
        box = tempfile.mkdtemp(prefix="room-", dir=base)
    except OSError:  # Read-only, such as in another room.
        box = tempfile.mkdtemp(prefix="room-")
    box = pathlib.Path(box).resolve()
    _lock(box)
    (box / MARK).write_text(MARK_TEXT % box)
    return box


def _environment(box, home, limit):
    kept = {k: v for k, v in os.environ.items() if k in KEPT or k.startswith(KEPT_PREFIX)}
    kept.pop(OPENER, None)  # It is about this room, not one that the command opens.
    places = {"HOME": "home", "TMPDIR": "tmp", "XDG_RUNTIME_DIR": "run", "XDG_CACHE_HOME": "cache"}
    for name in places.values():
        (box / name).mkdir(mode=0o700)
    return {
        "PLAYWRIGHT_BROWSERS_PATH": str(home / ".cache/ms-playwright"),
        **kept,
        **{variable: "/tmp/" + name for variable, name in places.items()},
        "NODE_COMPILE_CACHE": "/tmp/cache/node",
        "FRAMEY_TEST_LIMIT": str(max(limit - 5, 1)),
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        DEPTH: str(int(os.environ.get(DEPTH, 0)) + 1),
    }


def _out_of_time(*_):
    raise TimeoutError


def _open(command, box, home, writable, environment):
    """Start the room's first process. Return its number."""
    doors, outside = _doors(), _outside_name()
    _own_namespaces()
    sys.stdout.flush()
    opener, held = os.pipe()  # `held` closes when this process ends.
    room = os.fork()
    if room:
        os.close(opener)
        return room
    os.close(held)
    code = 1
    try:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, STOPS)
        code = _in_the_room(command, box, home, writable, environment, opener, doors, outside)
    except KeyboardInterrupt:
        pass
    except BaseException:
        sys.excepthook(*sys.exc_info())
    finally:
        sys.stdout.flush()
        os._exit(code)


def enter(command, writable=(), tidy=True, limit=LIMIT):
    """Run a command in a room of its own. Return its exit code, 1 when it strayed, or TOO_LONG."""
    if int(os.environ.get(DEPTH, 0)) >= DEEPEST:
        raise SystemExit("Refused to open a room inside %d others" % DEEPEST)
    home = pathlib.Path.home()
    writable = [os.path.realpath(folder) for folder in writable]
    libc.prctl(DIE_WITH_PARENT, signal.SIGTERM)
    if int(os.environ.get(OPENER, os.getppid())) != os.getppid():
        return 1  # The program that wanted this room died before the line above.
    for number in STOPS:
        signal.signal(number, signal.default_int_handler)
    signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)  # Until it is known what to clean up.
    signal.signal(signal.SIGALRM, _out_of_time)
    box, room = _make_box(), None
    try:
        environment = _environment(box, home, limit)
        room = _open(command, box, home, writable, environment)
        signal.alarm(limit)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, STOPS)
        code = os.waitstatus_to_exitcode(os.waitpid(room, 0)[1])
        room = None
        return _report(_left_behind(box, writable)) if tidy and not code else code
    except OSError as error:
        if isinstance(error, TimeoutError):
            print("TIMED OUT: still running after %d seconds" % limit)
            return TOO_LONG
        print("This computer does not allow a room for tests: %s" % error)
        print("On Ubuntu: sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0")
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
        signal.alarm(0)
        if room:
            os.kill(room, signal.SIGKILL)
            os.waitpid(room, 0)
        _remove(box)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--writable", action="append", default=[], metavar="FOLDER")
    parser.add_argument("--untidy", action="store_true", help="files may be left behind")
    parser.add_argument("--limit", type=int, default=LIMIT, metavar="SECONDS")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.command:
        parser.error("name the command to run")
    return enter(args.command, args.writable, not args.untidy, args.limit)


if __name__ == "__main__":
    raise SystemExit(main())
