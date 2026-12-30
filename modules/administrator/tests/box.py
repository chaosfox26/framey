"""A sealed box with a whole pretend headset: a real systemd as its first program, and made-up /etc and /var.

In the box we look like the administrator, and there is a second person, steamos. Outside we are nobody
special: Linux itself keeps every write inside. There is no network and none of the real services.
What is on the made-up disk stays from one start to the next.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEY = HERE.parents[2]
TARGETS = (
    *(
        "sysinit",
        "basic",
        "sockets",
        "multi-user",
        "shutdown",
        "umount",
        "final",
        "exit",
        "slices",
        "paths",
    ),
    *("timers", "local-fs", "sleep"),
)
PERSON = str(
    Path.home()
)  # the made-up home folder in the box has the same name as the real one, and is empty
LARGE = "/home/.steamos/offload/var/lib"
FROM_ETC = ("passwd", "group", "ld.so.cache", "nsswitch.conf")


def possible():
    """Whether this computer has what the box needs."""
    programs = ("bwrap", "systemd-run", "unshare", "newuidmap", "newgidmap", "setpriv")
    if not all(map(shutil.which, programs)) or not Path("/usr/lib/systemd/systemd").exists():
        return False
    return "\nsteamos:" in Path("/etc/passwd").read_text()


def battery_limit():
    """{name: bytes} of the real Battery Limit, from a clone of its maker's project, or None without one.

    FRAMEY_BATTERY_LIMIT names the folder of the clone. battery-limit.json says which commit, and what each file
    has to be, so nothing else is ever run.
    """
    known, clone = (
        json.loads((HERE / "battery-limit.json").read_text()),
        os.environ.get("FRAMEY_BATTERY_LIMIT"),
    )
    if not clone:
        return None
    files = {}
    for name, wanted in known["sha256"].items():
        show = ["git", "-C", clone, "show", known["commit"] + ":" + name]
        files[name] = subprocess.run(show, check=True, capture_output=True).stdout
        if hashlib.sha256(files[name]).hexdigest() != wanted:
            raise AssertionError(name + " is not the maker's own file")
    return files


class Headset:
    """The made-up disk and hardware. Each `start` is one start of the headset."""

    def __init__(self, large=True):
        """`large`: whether this SteamOS has a folder on the large disk for what is large in /var/lib."""
        self.temp = tempfile.TemporaryDirectory(prefix="admin-box-")
        base = Path(self.temp.name)
        self.etc, self.var, self.sys = base / "etc", base / "var", base / "sys"
        self.lib, self.out = base / "lib", base / "out"
        self.large = base / "large" if large else None
        for folder in (self.etc, self.var / "lib", self.var / "cache", self.lib, self.out):
            folder.mkdir(parents=True)
        (self.var / "tmp").mkdir()
        (self.var / "tmp").chmod(0o1777)
        if large:
            self.large.mkdir()
        for name in TARGETS:
            shutil.copy("/usr/lib/systemd/system/%s.target" % name, self.lib)
        (self.sys / "fs/cgroup").mkdir(parents=True)

    def bring(self, files):
        for name, data in files.items():
            file = self.var / "battery-limit" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)

    def close(self):
        # Some files belong to the accounts of the box, which only the box may delete.
        inside = [
            "unshare",
            "--user",
            "--map-root-user",
            "--map-auto",
            "rm",
            "-rf",
            "--",
            *map(str, Path(self.temp.name).iterdir()),
        ]
        subprocess.run(inside, check=True)
        self.temp.cleanup()

    def start(self, scenario):
        """Start the headset, run one function of scenarios.py in it, and switch it off."""
        for old in self.out.iterdir():
            old.unlink()
        binds = {
            self.etc: "/etc/systemd/system",
            self.var: "/var",
            self.sys: "/sys",
            self.out: "/out",
        }
        if self.large:
            binds[self.large] = str(LARGE)
        box = [
            *("bwrap", "--unshare-pid", "--as-pid-1", "--unshare-net", "--unshare-cgroup", "--unshare-ipc"),
            *("--unshare-uts", "--die-with-parent", "--cap-add", "ALL", "--clearenv", "--setenv", "container", "box"),
            *("--setenv", "PATH", "/usr/bin", "--setenv", "HOME", PERSON, "--tmpfs", "/", "--ro-bind", "/usr", "/usr"),
            *(word for name in ("bin", "sbin", "lib", "lib64") for word in ("--symlink", "usr/bin" if "bin" in name else "usr/lib", "/" + name)),
            *("--dev", "/dev", "--proc", "/proc", "--tmpfs", "/run", "--perms", "1777", "--tmpfs", "/tmp"),
            *("--perms", "0755", "--dir", "/opt", "--dir", PERSON),
            *("--perms", "0755", "--dir", "/etc", "--perms", "0755", "--dir", "/etc/systemd"),
            *(word for name in FROM_ETC for word in ("--ro-bind", "/etc/" + name, "/etc/" + name)),
            *("--ro-bind", str(self.lib), "/usr/lib/systemd/system"),
            # Everybody may look into them, as on a real SteamOS.
            *(word for x in reversed(Path(LARGE).parents[:-2]) if self.large for word in ("--perms", "0755", "--dir", str(x))),
            *(word for here, there in binds.items() for word in ("--bind", str(here), there)),
            *("--ro-bind", str(FRAMEY), "/opt/framey"),
        ]  # fmt: skip
        first = (
            "(sleep 0.2; exec /usr/bin/python3 -B /opt/framey/modules/administrator/tests/scenarios.py %s) & exec /usr/lib/systemd/systemd"
            % scenario
        )
        first += " --system --unit=multi-user.target --log-target=console --log-level=warning --show-status=no"
        # The box gets its own part of the control groups, which systemd needs. The shell knows its name.
        words = " ".join(map(_quoted, box))
        words += " --bind /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup) /sys/fs/cgroup"
        inside = "mount --make-rprivate / && exec %s /bin/sh -c %s" % (words, _quoted(first))
        scope = "admin-box-%s.scope" % uuid.uuid4().hex
        with (self.out / "log").open("w") as log:
            running = subprocess.Popen(
                [
                    *(
                        "systemd-run",
                        "--user",
                        "--scope",
                        "--quiet",
                        "--collect",
                        "--unit=" + scope,
                    ),
                    *(
                        "-p",
                        "Delegate=yes",
                        "unshare",
                        "--user",
                        "--map-root-user",
                        "--map-auto",
                        "--mount",
                    ),
                    *("sh", "-c", inside),
                ],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
            )
            try:
                until = time.monotonic() + 300
                while not (self.out / "answer").exists():
                    if running.poll() is not None or time.monotonic() > until:
                        break
                    time.sleep(0.05)
            finally:
                subprocess.run(
                    ["systemctl", "--user", "kill", "--signal=KILL", scope],
                    capture_output=True,
                    check=False,
                )
                running.wait(20)
        said = (self.out / "log").read_text(errors="replace")[-6000:]
        if not (self.out / "answer").exists():
            raise AssertionError("the box ended without an answer:\n" + said)
        answer = json.loads((self.out / "answer").read_text())
        if answer["wrong"]:
            raise AssertionError(answer["wrong"] + "\nThe box said:\n" + said)
        return answer["result"]


def _quoted(word):
    return "'" + word.replace("'", "'\\''") + "'"


if __name__ == "__main__":
    print("possible" if possible() else "not possible", file=sys.stderr)
