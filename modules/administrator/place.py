"""Puts the administrator's part into its folder and opens its door. The Framey App runs it, as administrator:

python3 -I -B place.py ACCOUNT

It lies inside Framey's own checked package and copies from there. Run again, it renews the part and leaves the
plugins and their settings as they are. If the new one does not work, the one before it is put back.

The part renews itself the same way: see do_look in door.py. For that, `place.py --list` names the files. `place.py --units ACCOUNT`
writes the service files of the part it lies in.

Front door: files, version, newer, place for the App, put, unfinished, finish and away for the part itself.
"""

import json
import os
import pwd
import re
import secrets
import shutil
import socket
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import units  # noqa: E402
from asked import Refused  # noqa: E402
from shelf import Shelf  # noqa: E402

FOLDER = "part-"  # What each version of the part lies in.
NOTE = "unfinished"  # There while one version takes the place of another.

OWN = (
    "asked.py",
    "shelf.py",
    "units.py",
    "service.py",
    "door.py",
    "fetch.py",
    "launch.py",
    "place.py",
)
# What the fetcher and a helper need to run. They lie beside framey.py; Decky support comes as a whole.
CORE = (
    "fy_admin_entry.py fy_admin_settings.py fy_backend_kin.py fy_worker.py fy_worker_run.py fy_proto.py fy_sdk.py fy_store.py fy_give_back.py fy_catalog.py fy_catalog_compat.py fy_catalog_feed.py "
    "fy_catalog_format.py fy_catalog_install.py fy_catalog_job.py fy_fetch.py fy_net.py fy_pkg.py fy_receipts.py "
    "fy_update_keep.py fy_update_words.py inside_steam/ready.py"
).split()


# The part runs only plugins' helpers, and these are not for them. .gitattributes leaves them out of what people download.
NOT_HERE = ("decky_runtime/steam/", "decky_runtime/runtime-version.json")


def files(framey):
    """{name in the part: where it comes from}."""
    decky = [x for x in (framey / "decky_runtime").rglob("*") if x.suffix in (".py", ".json")]
    found = {x: HERE / x for x in OWN} | {x: framey / x for x in CORE}
    found |= {str(x.relative_to(framey)): x for x in decky}
    return {name: x for name, x in found.items() if not name.startswith(NOT_HERE)}


def version(framey):
    """What framey.py calls itself, read and never run."""
    found = re.search(r'^VERSION = "([0-9.]{1,20})"', (framey / "framey.py").read_text(), re.M)
    return found.group(1) if found else ""


def newer(one, than):
    """Whether it is a later version. Anything that is no plain version is not."""
    known = re.compile(r"[0-9]{1,6}(\.[0-9]{1,6}){1,3}")
    if not known.fullmatch(one or "") or not known.fullmatch(than or ""):
        return False
    one, than = ([*map(int, x.split(".")), 0, 0][:4] for x in (one, than))
    return one > than


def loads(part):
    """Each program loads with all it needs. Loading starts nothing."""
    look = "import runpy, sys; [runpy.run_path(x, run_name='looked_at') for x in sys.argv[1:]]"
    programs = [str(part / x) for x in ("door.py", "fetch.py", "launch.py")]
    _run(sys.executable, "-I", "-B", "-c", look, *programs)


def answers(home):
    with socket.socket(socket.AF_UNIX) as line:
        line.settimeout(30)
        line.connect(units.DOOR_AT)
        line.sendall(b'{"do": "version"}\n')
        with line.makefile("rb") as said:
            if json.loads(said.readline()).get("ok") is not True:
                raise ValueError("the door does not answer")


def _run(*words):
    subprocess.run(words, check=True, stdin=subprocess.DEVNULL, stdout=2, timeout=60)


def place(account, framey, home=units.HOME, systemd=None):
    from door import Door

    home.mkdir(mode=0o755, exist_ok=True)
    try:
        with Door(home).alone():
            put(account, files(framey), version(framey), home, systemd)
    except Refused:
        raise ValueError("another change is still going on. Try again in a minute.") from None


def put(account, sources, number, home=units.HOME, systemd=None):
    """Exchange the part for these files, {name: where it lies}. What does not work is taken back.

    Each version lies in a folder of its own, and the link "part" names the one that counts. So there is a whole part
    at any moment, also after a power cut. A note says that an exchange was not finished: see finish(). The version
    before stays until the next exchange, because a helper that still runs from it may load one more file.
    """
    pwd.getpwnam(account)
    systemd = systemd or units.Units()
    home.mkdir(mode=0o755, exist_ok=True)
    home.chmod(0o755)
    make_room(home)
    _tidy(home)
    new = home / (FOLDER + secrets.token_hex(4))
    new.mkdir(mode=0o755)
    for name, source in sources.items():
        (new / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, new / name)
    (new / "framey-version").write_text(number + "\n")
    units.write(home / "account", account + "\n")
    before = os.readlink(home / "part") if (home / "part").is_symlink() else ""
    try:
        loads(new)
        (home / NOTE).touch()
        os.sync()
        _point(home, new.name)
        own_units(home, account)
        answers(home)
    except Exception:
        try:
            _back(home, before, account, systemd)
        except Exception as error:  # The first reason is the one to say.
            print("framey-admin: the way back failed too:", error, file=sys.stderr)
        raise
    _done(home)


def make_room(home):
    """One folder for all that can be large, under the same name everywhere: packages, settings and unpacked plugins.

    It leads to the large disk where SteamOS has a folder for that. This is decided once, when the part is first put in
    place, so nothing is ever looked for in the wrong one of two places.
    """
    room = home / units.ROOM
    if room.is_dir():
        return
    room.unlink(missing_ok=True)
    if not units.LARGE.is_dir():
        room.mkdir(mode=0o755)
        return
    there = units.LARGE / home.name
    there.mkdir(mode=0o755, exist_ok=True)
    # From a part that SteamOS has lost since. The settings stay, but every plugin begins without rights.
    for old in ("plugins", "coming", "cache"):
        shutil.rmtree(there / old, ignore_errors=True)
    room.symlink_to(there)


def away(home):
    """Everything of the part but its service files."""
    room = home / units.ROOM
    if room.is_symlink():
        shutil.rmtree(os.readlink(room), ignore_errors=True)
        if room.exists():
            return  # The link says where the rest is.
    shutil.rmtree(home, ignore_errors=True)


def _done(home):
    os.sync()
    (home / NOTE).unlink(missing_ok=True)


def _back(home, before, account, systemd):
    """The version before counts again. Without one, nothing of this part stays."""
    if before:
        _point(home, before)
        # When this fails, the note stays, and finish() tries again.
        own_units(home, account)
        _done(home)
        return _tidy(home)
    try:
        for door in (units.FETCH, units.DOOR):
            systemd.drop(door)
    finally:  # Also when systemctl is what failed.
        for door in (units.FETCH, units.DOOR):
            systemd.erase(door)
        if not any((home / units.ROOM / x).is_dir() for x in ("plugins", "kept")):
            away(home)


def _point(home, name):
    link = home / "part.link"
    link.unlink(missing_ok=True)
    link.symlink_to(name)
    os.replace(link, home / "part")
    os.sync()


def unfinished(home):
    return (home / NOTE).exists()


def _tidy(home):
    """Away with every version but the one that counts."""
    part = home / "part"
    now = os.readlink(part) if part.is_symlink() else ""
    for folder in home.glob(FOLDER + "*"):
        if folder.name != now:
            shutil.rmtree(folder, ignore_errors=True)


def own_units(home, account):
    """The part that counts now writes its own service files. A version that is placed over keeps to this command."""
    _run(sys.executable, "-I", "-B", str(home / "part/place.py"), "--units", account)


def write_units(account, home=units.HOME, systemd=None):
    """This part's own service files: for its doors, and for each plugin that has a helper."""
    systemd, shelf = systemd or units.Units(), Shelf(home / units.ROOM / "plugins")
    systemd.put(units.fetcher() | units.door(account))
    for folder in sorted(shelf.folder.iterdir()) if shelf.folder.is_dir() else ():
        now, file = shelf.now(folder.name), systemd.folder / (units.name(folder.name) + ".socket")
        if now and file.exists():
            systemd.put(units.helper(folder.name, account))


def finish(home, systemd=None):
    """After a power cut in an exchange: the part that counts writes its service files."""
    write_units((home / "account").read_text().strip(), home, systemd)
    _done(home)


if __name__ == "__main__":
    os.umask(0o022)
    if sys.argv[1] == "--list":
        print(json.dumps({name: str(x) for name, x in files(HERE.parents[1]).items()}))
    elif sys.argv[1] == "--units":
        write_units(sys.argv[2], HERE.parent)
    else:
        try:
            place(sys.argv[1], HERE.parents[1])
        except Exception as error:  # The Framey App shows the last line to the person.
            reason = str(error).splitlines()[-1:] or [type(error).__name__]
            sys.exit("The part for administrator rights was not put in place: " + reason[0])
