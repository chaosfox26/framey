"""Open and close somebody's plugin where it can reach nothing: the one check that runs its code.

`opened(package, pid)` starts tools/look_inside.py in the closed room of tests/offline.py: no network, no Steam, a
read-only disk. The home folders are taken away there as well, so that the code can read nothing of the person's.
It gives {"end", "names"} or, when it could not be tried, {"end": "not_run", "why"}. It never starts the plugin elsewhere.
"""

import ctypes
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
LIMIT = 150  # Seconds for all of it.
MOST = 8  # Of the things that are told.
NAME = "framey-look"
BIND, REC, PRIVATE = 0x1000, 0x4000, 0x40000
SEEN = "FRAMEY-LOOK "  # As in tools/look_inside.py.
NO_ROOM = "This computer does not allow a room"
HOMES = ("/home", "/root", "/mnt", "/media")  # Empty in the room, but for what is needed.


def _mount(source, target, kind, flags, data=None):
    libc = ctypes.CDLL(None, use_errno=True)
    words = [None if x is None else os.fsencode(x) for x in (source, target, kind)]
    if libc.mount(*words, flags, None if data is None else data.encode()):
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number), target)


def _python():
    """What this Python needs to start again, if it is among the folders that _hide empties. Never the whole folder: it
    can be the home folder itself, or ~/.local."""
    own = [os.path.realpath(folder) for folder in (sys.prefix, sys.base_prefix)]
    tops = tuple(
        os.path.realpath(top) + "/" for top in HOMES
    )  # On SteamOS /mnt leads to another folder.
    parts = [
        os.path.join(folder, part)
        for folder in own
        if folder.startswith(tops)
        for part in ("bin", "lib", "lib64", "pyvenv.cfg")
    ]
    return list(dict.fromkeys(os.path.realpath(part) for part in parts if os.path.exists(part)))


def _hide(kept):
    """Inside the room: only these folders and files are left of the home folders."""
    user, group = os.getuid(), os.getgid()
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNS)
    for name, text in (("setgroups", "deny"), ("uid_map", "%d %d 1" % (user, user)), ("gid_map", "%d %d 1" % (group, group))):  # fmt: skip
        pathlib.Path("/proc/self", name).write_text(text)
    _mount(None, "/", None, REC | PRIVATE)
    held = [(folder, os.open(folder, os.O_PATH)) for folder in kept]
    for homes in HOMES:
        if os.path.isdir(homes):
            _mount(NAME, homes, "tmpfs", 0, "mode=755,size=64m")
    for folder, number in held:
        if os.path.isdir("/proc/self/fd/%d" % number):
            os.makedirs(folder, exist_ok=True)
        elif not os.path.exists(folder):
            os.makedirs(os.path.dirname(folder), exist_ok=True)
            pathlib.Path(folder).touch()
        _mount("/proc/self/fd/%d" % number, folder, None, BIND | REC)
        os.close(number)
    os.chdir("/tmp")


def _browser():
    """Where node and jsdom are, or None. `npm ci` in this folder brings jsdom."""
    node = shutil.which("node")
    jsdom = pathlib.Path(os.environ.get("FRAMEY_JSDOM") or ROOT)
    if not node or not (jsdom / "node_modules/jsdom").is_dir():
        return None
    return os.path.realpath(node), os.path.realpath(jsdom)


def _told(said):
    """What was seen, and what the room itself says about it."""
    seen = {}
    for line in said.splitlines():
        if line.startswith(SEEN):
            seen = json.loads(line[len(SEEN) :])
    if NO_ROOM in said or not seen.get("started"):
        return {"end": "not_run", "why": "room"}
    faults = seen["faults"]
    if not seen["done"]:
        faults = [*faults, "it hung or ended after: " + (seen["steps"] or ["start"])[-1]]
    faults += [line[9:] for line in said.splitlines() if line.startswith("STRAYED: ")]
    names = [" ".join(name.split())[:200] for name in [*faults, *seen["notes"]]][:MOST]
    return {"end": "fault" if faults else "note" if names else "fine", "names": names}


def opened(package, pid, limit=LIMIT):
    found = _browser()
    if not found:
        return {"end": "not_run", "why": "browser"}
    node, jsdom = found
    with tempfile.TemporaryDirectory(prefix=NAME + "-") as out:
        out = os.path.realpath(out)
        copy = out + "/package"
        shutil.copytree(
            package, copy
        )  # The room has a /tmp of its own, and the original stays as it is.
        kept = [str(ROOT), os.path.dirname(node), jsdom, out, *_python()]
        # In the room there are no links to a kept folder. The name of the program itself stays: a venv needs it.
        folder, program = os.path.split(sys.executable)
        python = os.path.join(os.path.realpath(folder), program)
        run = subprocess.run(
            [
                python, "-I", str(ROOT / "tests/offline.py"), "--untidy", "--writable", out, "--limit", str(limit),
                python, "-I", __file__, *kept, "--",
                python, "-B", str(ROOT / "tools/look_inside.py"), copy, pid, node, jsdom,
            ],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", check=False,
        )  # fmt: skip
        if os.environ.get("FRAMEY_LOOK_SAYS"):  # For whoever mends this tool.
            print(run.stdout, file=sys.stderr)
        return _told(run.stdout)


if __name__ == "__main__":
    end = sys.argv.index("--")
    _hide([os.path.realpath(folder) for folder in sys.argv[1:end]])
    os.execv(sys.argv[end + 1], sys.argv[end + 1 :])
