"""A sealed, made-up headset with a real systemd of its own, to see what really happens when things break.

Inside it, /etc, Valve's folder, the fan and the sensors are made up, everything else is read-only, and
there is no network. Nothing outside can be reached, and the real fan service is never involved.
It uses this machine's own copy of Valve's controller. Run by test_every_failure.py.

Outside: play(NAME) returns what was seen. Inside: `box.py NAME` runs the scenario of that name.
"""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALVE = Path("/usr/share/deckard-fan-control")
UNIT = Path("/usr/lib/systemd/system/deckard-fan-control.service")
UNITS = Path("/etc/systemd/system")
OVERRIDES = UNITS / "deckard-fan-control.service.d"
OURS = Path("/etc/frame-fan")
HWMON = Path("/sys/class/hwmon")
FAN = HWMON / "hwmon0"
SENSORS = [
    "cpu7_middle",
    "cpu0",
    "cpu1",
    *("cpu%d_bottom" % n for n in range(2, 7)),
    *("gpuss_%d" % n for n in range(5)),
]
PACKAGE = Path("/run/package")
# What 1.0.1 left in /etc: no guard, no checks, and recovery only through its own script.
OLD_OVERRIDE = """[Unit]
OnFailure=frame-fan-stock.service
StartLimitIntervalSec=20
StartLimitBurst=10
[Service]
ExecStart=
ExecStart=/etc/frame-fan/fan/fancontrol.py --run
ExecStopPost=
ExecStopPost=/etc/frame-fan/fan/fancontrol.py --stop
"""
COOL = {"points": [[40, 32], [50, 38], [60, 47], [70, 58], [80, 78], [90, 98]]}
COOLER = {"points": [[40, 36], [50, 45], [60, 56], [70, 68], [80, 80], [90, 98]]}


def possible():
    return (
        UNIT.is_file() and VALVE.is_dir() and shutil.which("bwrap") and shutil.which("systemd-run")
    )


def definitions():
    """fan-apply.py without its lock, and with a short way to switch on a profile (STEPS)."""
    tree = ast.parse((ROOT / "fan-apply.py").read_text())
    keep = [
        node
        for node in tree.body
        if isinstance(node, (ast.Import, ast.FunctionDef))
        or (isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "").isupper())
    ]
    acts = [n for n in tree.body if isinstance(n, ast.If) and re.search("--stock|STARTING", ast.unparse(n.test))]
    # All that a request does, from reading it to the last line. The lock is left out.
    first = next(i for i, n in enumerate(tree.body) if "parse()" in ast.unparse(n) and isinstance(n, ast.Try))
    early = [n for n in acts if n in tree.body[:first]]
    return "\n".join(ast.unparse(ast.Module(body=part, type_ignores=[])) for part in (keep, [*early])) + STEPS + (
        ast.unparse(ast.Module(body=tree.body[first:], type_ignores=[]))
    )


STEPS = """
if "--guard" in sys.argv:
    raise SystemExit(write_guard())
"""


def play(name):
    with tempfile.TemporaryDirectory(prefix="fan-box-") as temp:
        base = Path(temp)
        for folder in ("units", "ours/fan", "hwmon", "user", "system", "keep", "sudoers", "package"):
            (base / folder).mkdir(parents=True)
        shutil.copytree(VALVE, base / "valve")
        shutil.copytree("/usr/lib/systemd/user", base / "user", symlinks=True, dirs_exist_ok=True)
        shutil.copy(UNIT, base / "system")
        (base / "user" / UNIT.name).symlink_to(UNIT)
        (base / "ours/fan-apply.py").write_text(definitions())
        library = (ROOT / "root-lib.sh").read_text()
        for script in ("root-lib.sh", "update-helper.sh", "uninstall-root.sh", "selftest-root.sh", "backend.py"):
            shutil.copy(ROOT / script, base / "package")
        shutil.copy(base / "ours/fan-apply.py", base / "package")
        for unit in ("frame-fan-stock.service", "frame-fan-boot.service"):
            made = r"cat > /etc/systemd/system/%s <<'EOT'\n(.*?)EOT\n" % re.escape(unit)
            (base / "units" / unit).write_text(re.search(made, library, re.S)[1])
        (base / "systemctl").write_text('#!/bin/sh\nexec /run/systemctl --user "$@"\n')
        (base / "systemctl").chmod(0o755)
        binds = {
            "units": "/etc/systemd/system",
            "ours": "/etc/frame-fan",
            "valve": VALVE,
            "hwmon": HWMON,
            "user": "/usr/lib/systemd/user",
            "system": UNIT.parent,
            "systemctl": "/usr/bin/systemctl",
            "keep": "/etc/atomic-update.conf.d",
            "sudoers": "/etc/sudoers.d",
            "package": PACKAGE,
        }
        box = [
            "bwrap",
            "--unshare-user",
            "--uid",
            "0",
            "--gid",
            "0",
            "--unshare-pid",
            "--unshare-net",
            "--unshare-cgroup",
            "--die-with-parent",
            "--ro-bind",
            "/",
            "/",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/run",
            "--dir",
            "/run/systemd/system",
            "--perms",
            "0700",
            "--dir",
            "/run/fan",
            "--ro-bind",
            "/usr/bin/systemctl",
            "/run/systemctl",
            "--tmpfs",
            "/tmp",
            "--tmpfs",
            "/home",
            "--ro-bind",
            str(Path(__file__).resolve()),
            "/run/box.py",
            "--bind",
            str(base / "units"),
            "/etc/systemd/user",
        ]
        for source, target in binds.items():
            box += ["--bind", str(base / source), str(target)]
        inside = "exec %s --bind /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup) /sys/fs/cgroup /usr/bin/python3 -B /run/box.py %s"
        inside = inside % (" ".join(box), name)
        done = subprocess.run(
            [
                "systemd-run",
                "--user",
                "--scope",
                "--quiet",
                "--collect",
                "-p",
                "Delegate=yes",
                "sh",
                "-c",
                inside,
            ],
            capture_output=True,
            text=True,
            timeout=240,
            check=False,
        )
        try:
            return json.loads(done.stdout.splitlines()[-1])
        except (IndexError, ValueError):
            raise RuntimeError(done.stdout[-2000:] + done.stderr[-3000:]) from None


# From here on: inside the box.


def controllers():
    """The start commands of the controllers that are running now."""
    found = []
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            words = (folder / "cmdline").read_text().split("\0")
        except OSError:
            continue
        script = next((w for w in words if w.endswith("/fancontrol.py")), "")
        if script and words[-2] not in ("--stop", script):
            found.append(("ours " if script.startswith("/etc/frame-fan") else "valve ") + words[-2])
    return found


def speed():
    try:
        return int((FAN / "pwm1").read_text())
    except (OSError, ValueError):
        return None


class Headset:
    def __init__(self):
        self.log = []
        self.sensor("slg4ax46073v", FAN, pwm1=44, fan1_input=12000)
        for number, name in enumerate(SENSORS, 1):
            self.sensor(name + "_thermal", HWMON / ("hwmon%d" % number), temp1_input=60000)
        for number, register in enumerate(("10", "12", "1a"), 20):
            rail = self.sensor(
                "max34417",
                HWMON / ("hwmon%d" % number),
                **{"power%d_input" % n: 2000000 for n in range(1, 5)},
            )
            (HWMON / ("node@" + register)).mkdir()
            (rail / "of_node").symlink_to(HWMON / ("node@" + register))

    @staticmethod
    def sensor(name, folder, **files):
        folder.mkdir()
        (folder / "name").write_text(name + "\n")
        for key, value in files.items():
            (folder / key).write_text("%d\n" % value)
        return folder

    def heat(self, degrees):
        for path in HWMON.glob("*/temp1_input"):
            path.write_text("%d\n" % (degrees * 1000))

    def boot(self):
        env = {**os.environ, "XDG_RUNTIME_DIR": "/run/fan", "PATH": "/usr/bin"}
        os.environ.update(env)
        with open("/run/log", "a") as log:
            subprocess.Popen(
                ["/usr/lib/systemd/systemd", "--user", "--log-target=console"],
                stdout=log,
                stderr=log,
            )
        for _ in range(100):
            if Path("/run/fan/systemd/private").exists():
                break
            time.sleep(0.1)
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        while True:
            now = (speed(), controllers())
            if not self.log or self.log[-1][1:] != now:
                self.log.append((time.monotonic(), *now))
            time.sleep(0.03)

    def do(self, *words):
        done = subprocess.run(words, capture_output=True, text=True, check=False)
        with open("/run/log", "a") as log:
            log.write(
                "%s: %d %s" % (" ".join(words)[:80], done.returncode, done.stderr[-800:]) + "\n"
            )
        return done

    def install(self, profile=COOL):
        """What an install and a choice on the page leave behind."""
        self.do("python3", str(OURS / "fan-apply.py"), "--guard")
        if profile:
            ask_for(profile)
            self.do("python3", str(OURS / "fan-apply.py"))
        else:
            self.do("systemctl", "daemon-reload")
            self.do("systemctl", "restart", "deckard-fan-control")
        self.settle(profile and "ours --run" or "valve --run")

    def settle(self, want, seconds=45):
        """Wait until this controller has been running for 3 seconds. How long that took, or None."""
        start, since = time.monotonic(), None
        while time.monotonic() - start < seconds:
            since = (since or time.monotonic()) if controllers() == [want] else None
            if since and time.monotonic() - since > 3:
                return round(since - start, 1)
            time.sleep(0.05)
        return None

    def crash(self):
        self.began = time.monotonic()
        # Only the controller: a kill of the whole service would also hit the command that sets full speed.
        self.do('systemctl', 'kill', '--kill-whom=main', '-s', 'SIGKILL', 'deckard-fan-control')

    def reboot(self):
        """The service stops, the fan loses its speed, and the service starts from what is on disk."""
        self.do('systemctl', 'stop', 'deckard-fan-control')
        self.do('systemctl', 'daemon-reload')
        self.do('systemctl', 'reset-failed')
        (FAN / 'pwm1').write_text('44\n')
        self.began = time.monotonic()
        self.do('systemctl', 'start', 'deckard-fan-control')

    def start(self, want):
        """The headset starts: the fan service, then the check for the chosen profile. What came of it?"""
        self.log.clear()
        self.reboot()
        self.do('systemctl', 'start', 'frame-fan-boot.service')
        first = None
        for _ in range(400):
            first = first or next(iter(controllers()), None)
            state = self.do('systemctl', 'is-active', 'frame-fan-boot.service').stdout.strip()
            if state != 'active':
                break
            time.sleep(0.1)
        settled = self.settle(want)
        done = self.seen()
        config = (OURS / 'fan/deckard-config.yaml').read_text() if (OURS / 'fan').is_dir() else ''
        return {
            'first': first, 'then': done['who'], 'settled': settled is not None, 'low_alone': done['low_alone'],
            'reason': done['reason'], 'cooler': json.dumps(COOLER['points']) in config,
            'service': state,
        }

    def seen_after(self, want, seconds=45, **more):
        after = self.settle(want, seconds)
        return self.seen(valve_after=after, **more)

    def reason(self):
        try:
            return json.loads((OURS / "fan/applied.json").read_text()).get("reason")
        except (OSError, ValueError):
            return None

    def seen(self, **more):
        """What the fan did since crash(): who runs it, and the worst while nobody did."""
        now = time.monotonic()
        steps = [(max(t, self.began), s, who) for t, s, who in self.log]
        ends = [t for t, _, _ in steps[1:]] + [now]
        low = full = alone = 0.0
        for (start, fan, who), end in zip(steps, ends):
            took = max(0, end - start)
            full += took * (fan == 98)
            alone += took * (not who)
            low = max(low, took if not who and fan != 98 else 0)
        props = self.do(
            "systemctl", "show", "deckard-fan-control", "-p", "ActiveState", "-p", "NRestarts"
        ).stdout
        return {
            "who": controllers(),
            "speed": speed(),
            "low_alone": round(low, 2),
            "alone": round(alone, 1),
            "full": round(full / (now - self.began), 2),
            "service": dict(line.split("=") for line in props.split()),
            "overrides": sorted(p.name for p in OVERRIDES.glob("*.conf")),
            "reason": self.reason(),
            **more,
        }


def damaged_controller(h, keep=0):
    h.install()
    path = OURS / "fan/fancontrol.py"
    path.write_text(path.read_text()[:keep])
    h.reboot()
    return h.seen_after("valve --run")


def cut_off_controller(h):
    """Everything up to the last part, which starts the control loop."""
    return damaged_controller(h, (VALVE / "fancontrol.py").read_text().index("# main\n"))


def sensor_gone_while_hot(h):
    h.install()
    h.heat(88)
    time.sleep(3)
    shutil.rmtree(HWMON / "hwmon5")
    h.crash()
    time.sleep(45)
    return h.seen()


def our_controller_crashes_once(h):
    h.install()
    h.crash()
    while controllers() != ['valve --run'] and time.monotonic() - h.began < 20:
        time.sleep(0.02)
    since = time.monotonic()
    while not h.reason() and time.monotonic() - since < 20:
        time.sleep(0.02)
    told, steady = round(time.monotonic() - since, 2), h.settle('valve --run')
    after = None if steady is None else round(since - h.began + steady, 1)
    return h.seen(valve_after=after, reason_after=told)


def ends_cleanly_with_the_right_files(h):
    """All checksums are right, and still our controller ends at once as if all was well."""
    h.install()
    listed, override = OURS / 'fan/files.sha256', OVERRIDES / 'frame-fan.conf'
    old = hashlib.sha256(listed.read_bytes()).hexdigest()
    (OURS / 'fan/fancontrol.py').write_text('#!/usr/bin/python3\n')
    names = [line.split('  ')[1] for line in listed.read_text().splitlines()]
    listed.write_text(''.join('%s  %s\n' % (hashlib.sha256(Path(n).read_bytes()).hexdigest(), n) for n in names))
    override.write_text(override.read_text().replace(old, hashlib.sha256(listed.read_bytes()).hexdigest()))
    h.reboot()
    return h.seen_after('valve --run', 90)


def stock_and_a_sensor_gone(h):
    h.install(None)
    h.heat(88)
    shutil.rmtree(HWMON / 'hwmon5')
    h.crash()
    time.sleep(45)
    return h.seen()


def sensor_comes_back(h):
    h.install()
    (HWMON / "hwmon5").rename("/sys/class/hwmon/gone")
    (HWMON / "gone/name").write_text("gone\n")
    h.crash()
    time.sleep(35)
    before = h.seen()
    (HWMON / "gone/name").write_text("cpu3_bottom_thermal\n")
    return h.seen(before=before, back_after=h.settle("valve --run", 90))


def new_start_command(h):
    h.install()
    for path in (VALVE / "fancontrol.py", UNIT):
        path.write_text(path.read_text().replace("--run", "--start"))
    h.do("systemctl", "daemon-reload")
    h.reboot()
    return h.seen_after("valve --start")


def new_program(h, program=None):
    """SteamOS gives its controller another name, or (program) one that never touches the fan."""
    h.install()
    old, new = VALVE / "fancontrol.py", VALVE / "fan-daemon.py"
    new.write_text(program or old.read_text())
    new.chmod(0o755)
    old.unlink()
    UNIT.write_text(UNIT.read_text().replace("/fancontrol.py", "/fan-daemon.py"))
    h.reboot()
    h.do("systemctl", "start", "--no-block", "frame-fan-boot.service")
    sys.path.insert(0, str(PACKAGE))
    import backend

    backend.WATCHER = UNITS / "frame-fan-boot.service"  # frame-fan.path is not in the box
    for rail in HWMON.glob("*/power*_input"):
        rail.write_text("14000000\n")  # a game; with little power Valve's own keeps the fan slow in the heat
    backend.SERVICE = Path("/sys/fs/cgroup/app.slice/deckard-fan-control.service/cgroup.procs")
    return backend


def watch_page(backend, seen, degrees, seconds):
    """What the page is told, whenever that changes."""
    for _ in range(seconds):
        time.sleep(1)
        state = backend.state()
        now = [degrees, state["control"], state["notices"], state["applied"].get("reason")]
        if not seen or seen[-1][:4] != now:
            seen.append([*now, state["pwm"]])


def renamed_program(h, program=None, hot=94):
    """SteamOS gives its controller another name, or (program) one that never touches the fan."""
    backend, seen = new_program(h, program), []
    for degrees, seconds in ((60, 24), (hot, 24), (60, 6)):
        h.heat(degrees)
        watch_page(backend, seen, degrees, seconds)
    return {"seen": seen, "active": h.do("systemctl", "is-active", "deckard-fan-control").stdout.strip()}


def trying_profiles_with_a_new_program(h):
    """None of them can fit, so each choice ends with Valve's renamed controller started again."""
    backend, seen = new_program(h), []
    watch_page(backend, seen, 60, 12)
    for choice in (COOL, COOLER) * 4:
        ask_for(choice)
        chosen = subprocess.Popen(["python3", str(OURS / "fan-apply.py")], stderr=subprocess.DEVNULL)
        watch_page(backend, seen, 60, 8)
        chosen.wait()
    watch_page(backend, seen, 60, 30)
    return {"seen": seen}


def new_program_does_nothing(h):
    return renamed_program(h, "#!/usr/bin/python3\nimport time\nwhile True:\n    time.sleep(1)\n")


def new_program_ignores_the_fan(h):
    """It sets the fan once and stays busy with other things, so the guard has no reason to end it."""
    busy = "    open('/proc/uptime').read()\n    print('busy', flush=True)\n    time.sleep(1)\n"
    once = "open('%s/pwm1', 'w').write('40')\n" % FAN
    return renamed_program(h, "#!/usr/bin/python3\nimport time\n" + once + "while True:\n" + busy, 97)


def everything_of_ours_gone(h):
    h.install()
    for path in OURS.iterdir():
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    (UNITS / "frame-fan-stock.service").unlink()
    h.reboot()
    return h.seen_after("valve --run")


def recovery_script_empty(h):
    """Our controller passes every check but cannot run, and fan-apply.py is empty."""
    h.install()
    (OURS / "fan-apply.py").write_text("")
    shutil.rmtree(HWMON / "hwmon5")
    h.crash()
    time.sleep(35)
    h.sensor("cpu3_bottom_thermal", HWMON / "hwmon5", temp1_input=60000)
    return h.seen_after("valve --run", 90)


def stock_controller_exits_cleanly(h):
    h.install(None)
    good = (VALVE / "fancontrol.py").read_text()
    (VALVE / "fancontrol.py").write_text("#!/usr/bin/python3\n")
    h.crash()
    time.sleep(20)
    before = h.seen()
    (VALVE / "fancontrol.py").write_text(good)
    return h.seen_after("valve --run", 90, before=before)


def ask_for(profile):
    """What the page writes when a profile is chosen, in the place where fan-apply.py looks."""
    place = Path(re.search(r"^REQUEST = '(.*)'$", (PACKAGE / "fan-apply.py").read_text(), re.M)[1])
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(json.dumps(profile))


def app_install(h):
    """The library steps of install-root.sh, on the made-up /etc, as the App makes root run them."""
    h.began = time.monotonic()
    done = h.do("bash", "-c", "set -e; . %s/root-lib.sh; ff_install %s; ff_marker 9.9.9" % (PACKAGE, PACKAGE))
    version = OURS / ".version"
    return h.seen(
        code=done.returncode,
        version=version.read_text().strip() if version.exists() else "",
        path=h.do("systemctl", "is-active", "frame-fan.path").stdout.strip(),
    )


def presses_in_a_row(h):
    """The system part as installed, so that the page's file is followed by systemd itself."""
    ask_for(COOL)
    app_install(h)
    h.settle("ours --run")
    full = {"points": [[t, 98] for t in (40, 50, 60, 70, 80, 90)]}
    stock, seen = {"stock": True}, {}
    for name, choices in {
        "another profile": (COOLER, full),
        "a profile after Valve's own": (stock, COOL),
        "Valve's own after a profile": (COOLER, stock),
        "three": (COOL, COOLER, full),
        "back to the first": (COOLER, full, COOLER),
        "slowly, each during the switch before": (COOL, stock, COOLER),
    }.items():
        h.log.clear()
        h.began = time.monotonic()
        for choice in choices:
            ask_for(choice)
            time.sleep(3.5 if "slowly" in name else 1.2)
        for _ in range(60):  # Until nothing is being switched any more.
            time.sleep(0.5)
            if h.do("systemctl", "is-active", "frame-fan.service").stdout.strip() == "inactive":
                break
        applied = json.loads((OURS / "fan/applied.json").read_text())
        seen[name] = {"right": applied == choices[-1], "applied": applied, "who": controllers(), "low_alone": h.seen()["low_alone"]}
    return {"seen": seen}


def app_moves_on_from_101(h):
    """1.0.1 runs a profile. The system part is replaced while its page is still there."""
    ask_for(COOL)
    h.install()
    (OVERRIDES / "frame-fan-guard.conf").unlink()
    (OURS / "fan/files.sha256").unlink()
    (OVERRIDES / "frame-fan.conf").write_text(OLD_OVERRIDE)
    h.do("systemctl", "daemon-reload")
    h.do("systemctl", "restart", "deckard-fan-control")
    before = h.settle("ours --run")
    return {**app_install(h), "old_ran": before is not None}


def app_installs_for_the_first_time(h):
    """No page, no request, nothing of ours: Valve's controller runs before and after."""
    shutil.rmtree(OURS / "fan")
    h.do("systemctl", "restart", "deckard-fan-control")
    h.settle("valve --run")
    return app_install(h)


def app_install_cannot_start_the_profile(h):
    """From 1.0.1, but the profile cannot be built for this SteamOS: Valve's must take over."""
    path = VALVE / "fancontrol.py"
    path.write_text(path.read_text().replace("self.set_speed(self.min_speed)", "self.set_speed( self.min_speed)"))
    ask_for(COOL)
    h.do("systemctl", "restart", "deckard-fan-control")
    h.settle("valve --run")
    return app_install(h)


def hang(h, want):
    """The controller stands still while the chip gets hot. After how long was the fan at full speed?"""
    h.began = time.monotonic()
    h.do("systemctl", "kill", "--kill-whom=main", "-s", "SIGSTOP", "deckard-fan-control")
    h.heat(94)
    while speed() != 98 and time.monotonic() - h.began < 30:
        time.sleep(0.02)
    full_after = round(time.monotonic() - h.began, 1)
    return h.seen_after(want, full_after=full_after)


def our_controller_hangs(h):
    h.install()
    return hang(h, "valve --run")


def stock_controller_hangs(h):
    h.install(None)
    return hang(h, "valve --run")


def nothing_hangs(h):
    """40 seconds of ordinary work with a profile, and with Stock."""
    quiet = {}
    for name, profile in (("ours", COOL), ("valve", None)):
        h.install(profile) if profile else h.do("python3", str(OURS / "fan-apply.py"), "--stock")
        h.settle(name + " --run")
        before = h.do("systemctl", "show", "-p", "MainPID", "-p", "NRestarts", "deckard-fan-control").stdout
        time.sleep(40)
        after = h.do("systemctl", "show", "-p", "MainPID", "-p", "NRestarts", "deckard-fan-control").stdout
        quiet[name] = before == after and controllers() == [name + " --run"]
    h.began = time.monotonic()
    return h.seen(quiet=quiet)


def starts_after_updates(h):
    """One start of the headset after another, each time with something else changed."""
    script, valve = VALVE / "fancontrol.py", (VALVE / "fancontrol.py").read_text()
    seen = {}
    h.install()
    seen["nothing changed"] = h.start("ours --run")
    script.write_text(valve + "# one more comment\n")
    seen["valve changed a comment"] = h.start("ours --run")
    script.write_text(valve.replace("self.set_speed(self.min_speed)", "self.set_speed( self.min_speed)"))
    seen["our changes no longer fit"] = h.start("valve --run")
    seen["and the next start"] = h.start("valve --run")
    script.write_text(valve + "# fits again\n")
    seen["a later update fits again"] = h.start("ours --run")
    ask_for(COOLER)  # chosen on the other system: only the home folder is shared by both
    seen["rolled back"] = h.start("ours --run")
    ask_for({"stock": True})
    seen["rolled back, stock was chosen"] = h.start("valve --run")
    return {"seen": seen}


def power_cut_while_moving(h):
    """From 1.0.1: the override and the old folder are gone, the new files are there, nothing is applied yet."""
    ask_for(COOL)
    shutil.rmtree(OURS / "fan")
    (OURS / "fan").mkdir()
    h.do("python3", str(OURS / "fan-apply.py"), "--guard")
    return {"seen": {"power cut": h.start("ours --run")}}


def stopped_by_hand(h):
    h.install()
    h.began = time.monotonic()
    h.do("systemctl", "stop", "deckard-fan-control")
    time.sleep(3)
    return h.seen()


if __name__ == "__main__":
    headset = Headset()
    headset.boot()
    outcome = globals()[sys.argv[1]](headset)
    outcome["log"] = Path("/run/log").read_text().splitlines()[-25:]
    outcome["log"] += ["%.2f %s %s" % (t - headset.log[0][0], s, who) for t, s, who in headset.log][
        -60:
    ]
    print(json.dumps(outcome))
    sys.stdout.flush()
    os._exit(0)
