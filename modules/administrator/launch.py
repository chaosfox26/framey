"""Starts one plugin's helper from the checked package: its whole backend, as administrator.

It unpacks the package into the helper's own folder on disk, and then becomes Framey's ordinary worker program. The
connection to Framey is its input and output. Where files lie is said here, not by Framey.
"""

import fcntl
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

PART = Path(__file__).resolve().parent
sys.path.insert(0, str(PART))
import fy_admin_settings  # noqa: E402
import fy_pkg  # noqa: E402
import fy_worker  # noqa: E402

GOODBYE = 8  # Seconds. The ordinary end takes up to 5: see op_unload in fy_worker.py.
UNPACKED = "unpacked.json"  # What the unpacked folder was made from. It is written last.


def made_from(plugin):
    """What decides about the unpacked files: the package in use, and the version of this part."""
    about = json.loads((PART.parent / "room/plugins" / plugin / "now.json").read_text())
    return {"about": about, "part": PART.name}


def is_there(plugin, cache):
    """Whether it was unpacked before. What a plugin changed in its own folder stays then, as in Decky Loader."""
    try:
        return json.loads((cache / UNPACKED).read_text()) == made_from(plugin)
    except (OSError, ValueError):
        return False


def unpack(plugin, cache, config):
    """Make the plugin's folder anew from the files that are in use."""
    kept, wanted = PART.parent / "room/plugins" / plugin, made_from(plugin)
    about = wanted["about"]
    files = {name: kept / sha for sha, name in about["files"].items()}
    folder, brought = cache / "plugin", cache / "brought"
    (cache / UNPACKED).unlink(missing_ok=True)
    for old in (folder, brought):
        shutil.rmtree(old, ignore_errors=True)
    if "path" in about:
        made_for_framey(plugin, about, files["package.zip"], brought, folder)
    else:
        made_for_decky(plugin, about, files, brought, folder, config)
    shutil.rmtree(brought, ignore_errors=True)
    os.sync()  # After a power cut the note must not speak of files that never reached the disk.
    (cache / UNPACKED).write_text(json.dumps(wanted))


def made_for_decky(plugin, about, files, brought, folder, config):
    from decky_runtime import importer, programs

    brought.mkdir()
    package, copies = files.pop("package.zip"), {}
    for number, (name, file) in enumerate(files.items()):
        copies[name] = brought / str(number)
        shutil.copyfile(file, copies[name])
    report = importer.import_plugin(package, about["package"], folder, plugin, copies)
    programs.link_settings(folder, report["programs"], config)


def made_for_framey(plugin, about, package, brought, folder):
    fy_pkg.safe_extract_zip(package.read_bytes(), brought, preserve_exec=True)
    (brought / about["path"]).rename(folder)
    meta = json.loads((folder / "plugin.json").read_text())
    told = (meta.get("id"), meta.get("version"), fy_pkg.right(meta))
    if not fy_pkg.normalize_manifest(meta)["ok"] or told != (
        plugin,
        about["version"],
        about["right"],
    ):
        raise ValueError("the package is not the plugin that the Store names")


class Helper(fy_worker.Worker):
    folder = places = None

    def __init__(self, *words):
        super().__init__(*words)
        # Its limit is the one of its service: see units.py.
        self.limits_configured = self.limits_applied = True

    def read(self, fd):
        """Beside the plugin's own work, so that one that hangs ends too. Framey can end only its own end of the line.

        Code that lets nothing else run at all is ended from outside: see do_rest in door.py.
        """
        super().read(fd)
        time.sleep(GOODBYE)
        fy_worker.leave(0)

    def init(self, message):
        meta = json.loads((self.folder / "plugin.json").read_text())
        wanted, decky = message.get("meta") or {}, meta.get("decky_compat")
        said = (wanted.get("decky_compat") or {}).get("sha256") if decky else wanted.get("version")
        if said not in (None, decky["sha256"] if decky else meta["version"]):
            raise fy_worker.failure(
                "other_version",
                "Its two parts are not the same version. Update the plugin",
                "import",
            )
        runtime = dict(message.get("runtime") or {})
        if decky:
            # Decky support comes with this part, in one checked piece, and not from the person's folders.
            self.sdk_module.validate_decky_runtime_descriptor = lambda descriptor: None
            runtime["decky_runtime"] = {"root": str(PART / "decky_runtime")}
        file = str(self.folder / "backend.py")
        super().init(
            {**message, "meta": meta, "file": file, "dirs": self.places, "runtime": runtime}
        )


def main(plugin):
    state, cache = (Path(os.environ[x]).resolve() for x in ("STATE_DIRECTORY", "CACHE_DIRECTORY"))
    for folder in (state, cache):
        folder.mkdir(parents=True, exist_ok=True)
    turn = open(cache / "turn", "w")  # An earlier helper that is still ending goes first.
    fcntl.flock(turn, fcntl.LOCK_EX)
    os.set_inheritable(turn.fileno(), False)
    places = {name: str(state / name) for name in ("config", "data", "logs")}
    places["runtime"] = str(cache / "runtime")
    # Without a buffer of its own: what comes after the greeting is for the worker program.
    with open(os.dup(0), "r+b", buffering=0) as line:
        if not fy_admin_settings.greet(fy_admin_settings.Line(line), places, take_errors):
            return
    for folder in places.values():
        Path(folder).mkdir(exist_ok=True)
    if not is_there(plugin, cache):
        unpack_apart(plugin, cache, places["config"])
    Helper.folder, Helper.places = cache / "plugin", places
    os.chdir(state)
    # An administrator may start sudo and the like, and Linux refuses that to a program that can gain nothing.
    fy_worker.main(Helper, guard=lambda: (True, None))


def take_errors():
    """Print to where Framey keeps this plugin's log, when Framey sent that along: see fy_admin_line.py."""
    with socket.socket(fileno=os.dup(0)) as line:
        # Only looked at, so that the words stay for who reads next. socket.recv_fds() would take them.
        _, brought, _, _ = line.recvmsg(1, socket.CMSG_SPACE(4), socket.MSG_PEEK)
    for level, kind, data in brought:
        if (level, kind, len(data)) == (socket.SOL_SOCKET, socket.SCM_RIGHTS, 4):
            file = int.from_bytes(data, sys.byteorder)
            os.dup2(file, 2)
            os.close(file)


def unpack_apart(plugin, cache, config):
    """In a program of its own, so that the helper does not keep the memory this takes."""
    words = [sys.executable, "-I", "-B", str(PART / "launch.py"), plugin, str(cache), config]
    subprocess.run(words, check=True, stdin=subprocess.DEVNULL, stdout=2)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        unpack(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        main(sys.argv[1])
