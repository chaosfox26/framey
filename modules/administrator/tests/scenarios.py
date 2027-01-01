"""What happens on the pretend headset of box.py. Runs inside it, as administrator, one function a start.

The plugins are made up, and the fetching is a stand-in: the box has no network.
"""

import contextlib
import json
import os
import socket
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import made_up

FRAMEY = Path("/opt/framey")
MODULE = FRAMEY / "modules/administrator"
HOME = Path("/var/lib/framey-admin")
LARGE = Path("/home/.steamos/offload/var/lib")
UNITS = Path("/etc/systemd/system")
STORE = Path("/var/made-up-store")
NOWHERE = (
    os.environ["HOME"] + "/not-used"
)  # Framey says where files lie; the helper must not follow it.
SAY = """
import socket, sys
line = socket.socket(socket.AF_UNIX); line.settimeout(40); line.connect(sys.argv[1])
line.sendall(sys.argv[2].encode())
if sys.argv[3] == "end": line.shutdown(socket.SHUT_WR)
for answer in line.makefile(): print(answer, end="", flush=True)
"""


def same(found, wanted, what=""):
    if found != wanted:
        raise AssertionError("%s: found %r, not %r" % (what, found, wanted))


def soon(check, what, seconds=15):
    until = time.monotonic() + seconds
    while not check():
        if time.monotonic() > until:
            raise AssertionError("never happened: " + what)
        time.sleep(0.05)


def do(*words):
    return subprocess.run(words, capture_output=True, text=True, check=False)


def ask(**asked):
    """What the door answers a program of the person."""
    return say("/run/framey-admin.sock", asked)[-1]


def say(door, asked, end="go"):
    who = ("setpriv", "--reuid=steamos", "--regid=steamos", "--clear-groups")
    done = do(*who, sys.executable, "-I", "-c", SAY, door, json.dumps(asked) + "\n", end)
    if done.returncode:
        raise AssertionError(done.stderr)
    return [json.loads(x) for x in done.stdout.splitlines()]


def offer(version, right="backend", **more):
    made_up.Store(STORE).offer(version, right, **more)
    made_up.Store(STORE).offer_own(version, right)


class Helper:
    """One connection to the plugin's helper, as Framey has it."""

    def __init__(self):
        self.line = socket.socket(socket.AF_UNIX)
        self.line.settimeout(30)
        self.line.connect("/run/framey-admin/" + made_up.ID)
        self.read, self.number = self.line.makefile("rb"), 0
        self.read.readline()  # Whether it wants settings. There are none.
        self.line.sendall(b'{"files": []}\n')
        nowhere = {x: NOWHERE for x in ("config", "data", "runtime", "logs")}
        first = self.ask(op="startup", plugin=made_up.ID, file=NOWHERE + ".py", dirs=nowhere)
        if not first or not first["ok"]:
            raise AssertionError("the helper did not start: %r" % first)

    def ask(self, **message):
        self.number += 1
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.line.sendall(json.dumps({"id": self.number, **message}).encode() + b"\n")
            while line := self.read.readline():
                said = json.loads(line)
                if said.get("re") == self.number:
                    return said
        return None

    def call(self, method, *args):
        """None when the helper is gone."""
        said = self.ask(op="call", method=method, arg={"args": args, "legacy": False})
        return said and (said["result"]["value"] if said["ok"] else said)

    def close(self):
        self.read.close()
        self.line.close()


def placed():
    done = do(sys.executable, "-I", "-B", str(MODULE / "place.py"), "steamos")
    same(done.returncode, 0, done.stderr)
    wrong = do(sys.executable, "-I", "-B", str(MODULE / "place.py"), "nobody-there")
    same(wrong.returncode, 1)
    if "was not put in place: " not in wrong.stderr.splitlines()[-1]:
        raise AssertionError(wrong.stderr)
    # The internet is a folder, and the box has no journal.
    for file in (
        HOME / "part/fetch.py",
        HOME / "part/units.py",
        *UNITS.glob("framey-admin*@.service"),
    ):
        file.write_text(boxed(file.read_text()))
    do("systemctl", "daemon-reload")


def boxed(text):
    stand_in = "sys.path.insert(0, %r)\nimport made_up\ndownload = made_up.Store(%r).download\n" % (
        str(MODULE / "tests"),
        str(STORE),
    )
    text = text.replace("download = internet\n", stand_in)
    return text.replace("StandardError=journal", "StandardError=append:/out/said")


def the_part_renews_itself():
    sys.path.insert(0, str(MODULE))
    import place

    framey = MODULE.parents[1]
    files = {str(x.relative_to(framey)): x.read_bytes() for x in place.files(framey).values()}
    for name in ("fetch.py", "units.py"):
        key = "modules/administrator/" + name
        files[key] = boxed(files[key].decode()).encode()
    store, now = made_up.Store(STORE), place.version(framey)
    placed()
    same(ask(do="version"), {"ok": True, "version": 1, "framey": now})
    installed()
    helper = Helper()
    helper.call("keep", "made-up settings")
    helper.close()
    store.offer_framey("0.9", files)
    same(ask(do="look"), {"ok": True, "renewed": False}, "never an older one")
    renewed = {
        "Framey's part for": "The newer part for",
        "Helper of the": "The newer helper of the",
    }
    renewed |= {
        "Fetches a Framey plugin": "The newer fetcher",
        "MaxConnections=4": "MaxConnections=5",
    }
    text = files["modules/administrator/units.py"].decode()
    for old, new in renewed.items():
        if old not in text:
            raise AssertionError(old)
        text = text.replace(old, new)
    files["modules/administrator/units.py"] = text.encode()
    store.offer_framey("98.0", files)
    same(ask(do="look"), {"ok": True, "renewed": True, "framey": "98.0"})
    same(ask(do="version")["framey"], "98.0")
    now = written()
    for new in renewed.values():
        if new not in "".join(now.values()):
            raise AssertionError("the old part wrote the service files: " + new)
    if "MaxConnections=5" not in do("systemctl", "show", "framey-admin.socket").stdout:
        raise AssertionError("the door was not opened anew")
    helper = Helper()
    same(seen(helper), ("1.0.0", "made-up settings"), "plugins stay as they are")
    helper.close()
    door, number = files["modules/administrator/door.py"], 0
    for broken in (b"raise SystemExit(3)\n", door.replace(b"def do_version", b"def do_nothing")):
        number += 1
        store.offer_framey("99.%d" % number, {**files, "modules/administrator/door.py": broken})
        same(ask(do="look"), {"error": "failed"})
        same(ask(do="look"), {"ok": True, "renewed": False}, "it is not fetched again at once")
        same(
            ask(do="version"),
            {"ok": True, "version": 1, "framey": "98.0"},
            "the one before is back",
        )
        same(written(), now, "with its own service files")
    store.offer_framey(
        "99.9", {"modules/administrator/place.py": files["modules/administrator/place.py"]}
    )
    same(ask(do="look"), {"error": "failed"}, "half a package")
    same(len(list(HOME.glob("part-*"))), 1, "nothing is left of what did not work")
    # As a power cut leaves it: the note that an exchange began, and service files that are not written yet.
    (HOME / "unfinished").touch()
    (UNITS / "framey-admin-fetch@.service").write_text("old\n")
    same(ask(do="version")["framey"], "98.0")
    same((written(), (HOME / "unfinished").exists()), (now, False), "the next start finished it")


def written():
    return {x.name: x.read_text() for x in UNITS.glob("framey-admin*")}


def installed(version="1.0.0"):
    offer(version)
    said = say("/run/framey-admin.sock", {"do": "fetch", "id": made_up.ID})
    same(said[-1], {"ok": True, "version": version}, "fetch")
    if not any("done" in x for x in said):
        raise AssertionError("nobody heard how far it was")
    same(ask(do="use", id=made_up.ID), {"ok": True, "version": version}, "use")


def seen(helper):
    about = helper.call("about", "/")
    return about["version"], about["kept"]


def running():
    return do(
        "systemctl", "list-units", "--plain", "--no-legend", "framey-admin*@*.service"
    ).stdout.split("\n")[:-1]


CHARGER = Path("/sys/class/power_supply/pm8550b-charger")
GAUGE = Path("/sys/class/power_supply/max1720x_bat_7-36")
SETTINGS = Path(os.environ["HOME"]) / ".config/frame-battery/limit.json"
LIMITER = Path("/var/lib/frame-battery/limiter.py")
TOLD = Path("/run/frame-battery/status.json")


def charger(level=82):
    """A made-up charger that is plugged in, a battery, and the level at which this person wants the pause."""
    for folder, files in (
        (CHARGER, {"online": 1, "charging_pause": 0, "status": "Charging"}),
        (GAUGE, {"capacity": level, "status": "Charging"}),
    ):
        folder.mkdir(parents=True, exist_ok=True)
        for name, value in files.items():
            (folder / name).write_text("%s\n" % value)
    Path("/var/log").mkdir(exist_ok=True)
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps({"enabled": True, "pause": 80, "resume": 70}))


def pauses():
    return (CHARGER / "charging_pause").read_text().strip() == "1"


def limiters():
    """How many of them run."""
    found = do("pgrep", "-f", "frame-battery/limiter.py").stdout.split()
    return len(found)


def unit_state(what):
    return do("systemctl", what, "frame-battery.service").stdout.strip()


def battery_on(**more):
    made_up.offer_battery(made_up.Store(STORE), **more)
    said = say("/run/framey-admin.sock", {"do": "fetch", "id": made_up.BATTERY})[-1]
    same("error" in said, False, said)
    return ask(do="use", id=made_up.BATTERY)


def battery_limit_as_its_maker_wrote_it():
    placed()
    charger()
    same(battery_on(), {"ok": True, "version": "0.3.4"})
    same(ask(do="keep", id=made_up.BATTERY), {"ok": True})
    soon(pauses, "it pauses the charging at the chosen level")
    soon(TOLD.exists, "its page can read how it is")
    original = made_up.BATTERY_FILES / "root/limiter.py"
    same(LIMITER.read_bytes(), original.read_bytes(), "unchanged")
    text = (UNITS / "frame-battery.service").read_text()
    wanted = (made_up.BATTERY_FILES / "root/frame-battery.service").read_text()
    same(text, wanted.replace("@CONFIG@", str(SETTINGS)), "its own unit file")
    same((limiters(), unit_state("is-enabled")), (1, "enabled"))
    names = "MemoryMax,NoNewPrivileges,ProtectHome"
    shown = do("systemctl", "show", "frame-battery.service", "-p", names).stdout
    wanted = "MemoryMax=41943040 NoNewPrivileges=yes ProtectHome=read-only"
    same(set(shown.split()), set(wanted.split()), "the limits of its maker")

    # Its maker's own uninstaller takes the same service away. The part says so, and "use" brings it back.
    same(ask(do="list")["plugins"][made_up.BATTERY]["there"], True)
    do("systemctl", "disable", "--now", "frame-battery.service")
    (UNITS / "frame-battery.service").unlink()
    LIMITER.unlink()
    do("systemctl", "daemon-reload")
    same((pauses(), ask(do="list")["plugins"][made_up.BATTERY]["there"]), (False, False))
    same(ask(do="use", id=made_up.BATTERY), {"ok": True, "version": "0.3.4"})
    soon(pauses, "it pauses again")
    same((limiters(), unit_state("is-enabled")), (1, "enabled"))

    # The plugin is turned off, and on again.
    same(ask(do="rest", id=made_up.BATTERY), {"ok": True})
    same((pauses(), limiters(), TOLD.exists()), (False, 0, False), "off gives the charging back")
    same(unit_state("is-enabled"), "disabled")
    same(ask(do="list")["plugins"][made_up.BATTERY]["rests"], True)
    same(ask(do="wake", id=made_up.BATTERY), {"ok": True})
    soon(pauses, "it pauses again")

    # An update, and one that does not start.
    same(battery_on(version="0.3.5"), {"ok": True, "version": "0.3.5"})
    same(ask(do="keep", id=made_up.BATTERY), {"ok": True})
    soon(pauses, "it pauses after the update")
    same(limiters(), 1)
    broken = b"import sys\nsys.exit(3)\n"
    same(battery_on(version="0.3.6", limiter=broken), {"error": "not_started"})
    same(ask(do="undo", id=made_up.BATTERY), {"ok": True, "version": "0.3.5"})
    soon(pauses, "the version from before runs again")
    same((limiters(), LIMITER.read_bytes()), (1, original.read_bytes()))

    # The switch goes off.
    same(ask(do="remove", id=made_up.BATTERY), {"ok": True})
    same((pauses(), limiters(), TOLD.exists()), (False, 0, False))
    same((UNITS / "frame-battery.service").exists(), False)
    same(LIMITER.parent.exists(), False, "nothing of it stays where it ran")
    same(SETTINGS.exists(), True, "the person's settings stay")


def its_own_installer_was_first():
    """What the maker's install.sh leaves behind, written out here because that script is never run."""
    placed()
    charger()
    LIMITER.parent.mkdir()
    LIMITER.write_bytes((made_up.BATTERY_FILES / "root/limiter.py").read_bytes())
    unit = (made_up.BATTERY_FILES / "root/frame-battery.service").read_text()
    (UNITS / "frame-battery.service").write_text(unit.replace("@CONFIG@", str(SETTINGS)))
    do("systemctl", "daemon-reload")
    do("systemctl", "enable", "--now", "frame-battery.service")
    soon(pauses, "the one of its own installer runs")
    same(battery_on(), {"ok": True, "version": "0.3.4"})
    same(ask(do="keep", id=made_up.BATTERY), {"ok": True})
    soon(pauses, "ours runs")
    same(limiters(), 1, "never twice")


def battery_limit_after_a_restart():
    charger()  # The box forgets the home folder, and its charger is a file that does not notice the restart.
    soon(pauses, "it starts with the headset")
    same(limiters(), 1)
    goodbye = str(MODULE.parents[1] / "fy_admin.py")
    who = ("setpriv", "--reuid=steamos", "--regid=steamos", "--clear-groups")
    done = do(*who, sys.executable, "-I", "-B", goodbye, "leave")
    same((done.returncode, done.stderr), (0, ""))
    same((pauses(), limiters(), LIMITER.parent.exists()), (False, 0, False), "Framey is gone")
    same(sorted(map(str, UNITS.rglob("*battery*"))), [])


def battery_limit_through_framey():
    charger()
    the_whole_way_through_framey("Battery")


def bad_days():
    the_whole_way_through_framey("BadDays")
    return [x for x in Path("/out/framey").read_text().splitlines() if "MEASURED" in x]


def the_whole_way_through_framey(which="Way"):
    placed()
    # The home folder of the box, which is empty and gone at the end.
    home = Path(os.environ["HOME"])
    for place in (home, *home.rglob("*")):
        shutil.chown(place, "steamos", "steamos")
    offer("0.0.1")
    who = ("setpriv", "--reuid=steamos", "--regid=steamos", "--clear-groups")
    STORE.chmod(0o777)
    with open("/out/framey", "w") as out:
        run = subprocess.Popen(
            [*who, sys.executable, "-B", str(MODULE / "tests/as_framey.py"), which],
            stdout=out,
            stderr=out,
        )
        while run.poll() is None:
            if (STORE / "next").exists():
                asked = json.loads((STORE / "next").read_text())
                if asked[0] == made_up.BATTERY:
                    made_up.offer_battery(made_up.Store(STORE))
                else:
                    offer(*asked)
                (STORE / "next").unlink()
            time.sleep(0.05)
    same(run.returncode, 0, Path("/out/framey").read_text()[-6000:])


def it_runs_as_administrator_and_is_told_what_decky_loader_tells():
    placed()
    same(ask(do="version")["version"], 1)
    installed()
    soon(lambda: not running(), "the door rests")
    helper = Helper()
    about = helper.call("about", os.environ["HOME"])
    number = about.pop("pid")
    ours = dict(x.split(":", 1) for x in Path("/proc/self/status").read_text().splitlines())
    wanted = {
        "version": "1.0.0",
        "account": 0,
        "right": ours["CapEff"].strip(),  # Every right that the administrator of this box has.
        "kept": None,
        "etc": True,
        "package": True,
        "person": True,
    }
    same(about, wanted)
    home, own = os.environ["HOME"], str(LARGE / "framey-admin/%s" / made_up.ID)
    wanted = {
        "HOME": "/root",
        "USER": "root",
        "DECKY_USER": "steamos",
        "DECKY_USER_HOME": home,
        "DECKY_PLUGIN_SETTINGS_DIR": own % "kept" + "/config",
        "DECKY_PLUGIN_RUNTIME_DIR": own % "kept" + "/data",
        "DECKY_PLUGIN_LOG_DIR": own % "kept" + "/logs",
        "DECKY_PLUGIN_DIR": own % "cache" + "/plugin/vendor/decky",
        "user": "steamos",
    }
    same(helper.call("told"), wanted, "as Decky Loader tells such a plugin")
    helper.call("write", home + "/made-up", "for the person")
    same(Path(home, "made-up").stat().st_uid, 0, "it writes as the administrator")
    same(helper.call("join", "made-up"), "joined made-up")
    shown = do("systemctl", "show", running()[0].split()[0], "-p", "MemoryMax,DynamicUser").stdout
    same(set(shown.split()), {"MemoryMax=1073741824", "DynamicUser=no"})
    helper.close()
    soon(
        lambda: not os.path.exists("/proc/%d" % number) and not running(),
        "the helper ends with the connection",
    )


def answer(address):
    """(number, words) of what the person's own programs get there, as the plugin's page would."""
    look = "import sys, urllib.request as u, urllib.error as e\ntry: r = u.urlopen(sys.argv[1], timeout=20)\nexcept e.HTTPError as x: r = x\nprint(r.status, r.read().decode())"
    who = ("setpriv", "--reuid=steamos", "--regid=steamos", "--clear-groups")
    done = do(*who, sys.executable, "-I", "-c", look, address)
    same(done.returncode, 0, done.stderr)
    number, _, words = done.stdout.strip().partition(" ")
    return int(number), words


def its_page_reaches_its_own_program_and_no_other():
    placed()
    installed()
    other = subprocess.Popen(
        [sys.executable, "-I", "-c", made_up.SERVE, "somebody else"],
        stdout=subprocess.PIPE,
        text=True,
    )
    foreign = int(other.stdout.readline())
    same(answer("http://127.0.0.1:%d/" % foreign), (200, "somebody else"), "it does answer")
    helper = Helper()
    own = helper.call("serve")
    said = helper.ask(op="call", method="", arg={"door": True})
    same(said["ok"], True, "the helper opens the door: %r" % said)
    door = said["result"]["address"]
    same(answer("%s/%d/" % (door, own)), (200, "its own"))
    same(answer("%s/%d/" % (door, foreign)), (403, ""), "of somebody else")
    helper.close()
    other.kill()
    other.wait()


def an_update_keeps_the_settings_and_can_be_undone():
    placed()
    installed("1.0.0")
    helper = Helper()
    helper.call("keep", "made-up settings")
    offer("2.0.0")
    same(say("/run/framey-admin.sock", {"do": "fetch", "id": made_up.ID})[-1]["version"], "2.0.0")
    same(helper.call("about", "/")["version"], "1.0.0", "fetching alone changes nothing")
    helper.close()
    for step, version in (("undo", "1.0.0"), ("keep", None)):
        same(ask(do="use", id=made_up.ID), {"ok": True, "version": "2.0.0"})
        helper = Helper()
        same(seen(helper), ("2.0.0", "made-up settings"))
        if version:
            helper.call("keep", "changed by the version that is given up")
        helper.close()
        same(ask(do=step, id=made_up.ID), {"ok": True, **({"version": version} if version else {})})
        if version:
            helper = Helper()
            same(seen(helper), (version, "made-up settings"))
            helper.close()
            same(ask(do="fetch", id=made_up.ID)["version"], "2.0.0")
    same(ask(do="restore", id=made_up.ID), {"ok": True, "version": "1.0.0"})
    helper = Helper()
    same(seen(helper), ("1.0.0", "made-up settings"))
    helper.close()


def failures_change_nothing():
    placed()
    installed()
    offer("2.0.0", program=b"#!/bin/sh\necho another\n")
    same(ask(do="fetch", id=made_up.ID), {"error": "fingerprint"})
    offer("2.0.0", right="")
    same(ask(do="fetch", id=made_up.ID), {"error": "not_yet"})
    same(ask(do="use", id=made_up.ID), {"ok": True, "version": "1.0.0"})
    same(ask(do="fetch", id="decky-32"), {"error": "withdrawn"})
    same(ask(do="use", id="decky-32"), {"error": "nothing_fetched"})
    same(ask(do="other"), {"error": "bad_request"})
    helper = Helper()
    same(helper.call("crash"), None)
    helper.close()
    helper = Helper()
    same(helper.call("about", "/")["version"], "1.0.0", "it starts again after a crash")
    helper.close()


def after_a_restart():
    helper = Helper()
    same(seen(helper), ("1.0.0", "made-up settings"))
    helper.close()
    placed()  # The App again: the plugin and its settings stay.
    helper = Helper()
    same(seen(helper)[1], "made-up settings")
    helper.close()


def without_a_large_disk():
    """A SteamOS without that folder: all of it stays in /var, and works and goes the same way."""
    same(LARGE.exists(), False)
    remove_and_leave()


def remove_and_leave():
    before = set(map(str, UNITS.rglob("*")))
    placed()
    installed()
    helper = Helper()
    helper.call("keep", "made-up settings")
    same(ask(do="forget", id=made_up.ID), {"error": "in_use"})
    same(ask(do="remove", id=made_up.ID), {"ok": True})
    same(helper.call("about", "/"), None, "the helper ended")
    same(ask(do="list")["plugins"], {})
    installed()
    helper = Helper()
    same(seen(helper)[1], "made-up settings", "settings stay after Remove")
    small = sum(x.stat().st_size for x in Path("/var/cache").rglob("*") if x.is_file())
    same(small, 0, "nothing in the small /var/cache")
    same((HOME / "room").is_symlink(), LARGE.exists(), "the large things are on the large disk")
    goodbye = str(MODULE.parents[1] / "fy_admin.py")
    who = ("setpriv", "--reuid=steamos", "--regid=steamos", "--clear-groups")
    done = do(*who, sys.executable, "-I", "-B", goodbye, "leave")
    same((done.returncode, done.stderr), (0, ""))
    same(
        {x for x in map(str, UNITS.rglob("*")) if not x.endswith("sockets.target.wants")} - before,
        set(),
    )
    soon(lambda: not running(), "the part itself ends after its answer")
    left = [
        str(x)
        for place in ("/var/lib", "/var/cache", "/run", "/var/tmp", "/home/.steamos")
        for x in Path(place).rglob("*framey*")
    ]
    same(
        left,
        ["/run/framey-admin"],
        "nothing stays but SteamOS's own empty folder, until the next start",
    )
    same(os.listdir(left[0]), [])
    same(running(), [])


if __name__ == "__main__":
    wrong = result = None
    try:
        soon(
            lambda: do("systemctl", "is-active", "sockets.target").stdout.strip() == "active",
            "the headset started",
        )
        result = globals()[sys.argv[1]]()
    except BaseException:
        wrong = traceback.format_exc()
        wrong += do("systemctl", "status", "--all", "--no-pager", "framey-admin*").stdout
        with contextlib.suppress(OSError):
            wrong += "The parts said:\n" + Path("/out/said").read_text()
    with contextlib.suppress(OSError):
        Path("/out/new").write_text(json.dumps({"wrong": wrong, "result": result}))
        os.rename("/out/new", "/out/answer")
