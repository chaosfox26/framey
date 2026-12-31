import errno
import fcntl
import glob
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time

REQUEST = "/home/steamos/.config/frame-fan/fan.json"
CONFIG = "/etc/frame-fan/fan/deckard-config.yaml"
APPLIED = "/etc/frame-fan/fan/applied.json"
CONTROL = "/etc/frame-fan/fan/fancontrol.py"
SUMS = "/etc/frame-fan/fan/files.sha256"
VALVE = "/usr/share/deckard-fan-control"
VALVE_UNIT = "/usr/lib/systemd/system/deckard-fan-control.service"
STOCK = "/usr/share/deckard-fan-control/deckard-config.yaml"
STOCK_CONTROL = "/usr/share/deckard-fan-control/fancontrol.py"
LOCK = "/run/frame-fan.lock"
# Run once at each start of the headset, to bring the chosen profile back if it is not there.
STARTING = "--start" in sys.argv
STAMP = "/run/frame-fan.stamp"
READ = []  # The choice as it was read last.
OVERRIDES = "/etc/systemd/system/deckard-fan-control.service.d"
# systemd reads these in this order. SteamOS updates keep both, but may remove /etc/frame-fan.
GUARD = OVERRIDES + "/frame-fan-guard.conf"
DROPIN = OVERRIDES + "/frame-fan.conf"
# Why Valve's control had to take over. Only one of these words is written down, never the text of the
# error, which can hold private paths. backend.py has the same list, and main.js has the sentences.
REASONS = ("valve", "settings", "full", "files", "start", "stopped", "late", "other")
# Shell that writes full speed and checks it. It needs no file of ours. In a unit, $$ means $.
FULL = (
    "for i in 1 2 3 4 5; do for d in /sys/class/hwmon/*; do"
    ' read -r n < $$d/name && [ "$$n" = slg4ax46073v ] && echo 98 > $$d/pwm1 && read -r n < $$d/pwm1 && [ "$$n" = 98 ] && exit 0;'
    ' done; sleep 0.2; done 2>/dev/null; echo "Fan Control: could not set full speed"'
)
# Shell that ends a controller which has not both read and written anything for 10 seconds. Valve's own
# cannot say that it is well, so this looks from outside, at the counters Linux keeps for each program.
WATCH = (
    "p=$$MAINPID; { n=0; a=; b=; while sleep 2 &&"
    " { read -r _; read -r _; read -r _ r; read -r _ w; } < /proc/$$p/io; do"
    ' if [ "$$r" != "$$a" ] && [ "$$w" != "$$b" ]; then a=$$r; b=$$w; n=0; else n=$$((n+1)); fi;'
    ' if [ $$n -ge 5 ]; then echo "Fan Control: the controller hangs, so it is ended"; kill -9 $$p; exit; fi;'
    " done; } &"
)
# Always there while Fan Control is installed, also with Stock. Valve's own start command stays.
# Type=simple, because systemd refuses Restart=always for some other types. The + gives the write to
# the fan full rights, whatever limits Valve may put on the service one day.
GUARD_UNIT = """# Made by Fan Control. Full speed whenever the controller stops, and never stop trying to start it.
[Unit]
StartLimitIntervalSec=0
[Service]
Type=simple
Restart=always
RestartSec=1s
RestartSteps=6
RestartMaxDelaySec=60s
TimeoutStopSec=5s
ExecStartPost=-+/bin/sh -c '%s'
ExecStopPost=
ExecStopPost=+/bin/sh -c '%s'
""" % (WATCH, FULL)
# Only there while a custom profile is on. LIST_SUM is the checksum of files.sha256. If any file is
# not as it was, this removes itself, and Valve's own service and the guard are what is left. The fan is
# at full speed before that check. Our controller has to say every 10 seconds that it is well (REPORT).
UNIT = """[Unit]
OnFailure=frame-fan-stock.service
StartLimitIntervalSec=20
StartLimitBurst=10
[Service]
Restart=always
RestartSec=1s
RestartSteps=0
RestartMaxDelaySec=infinity
NotifyAccess=main
WatchdogSec=10s
WatchdogSignal=SIGKILL
ExecStart=
ExecStart=/bin/sh -c '(%s); echo "LIST_SUM  %s" | /usr/bin/sha256sum --check --strict --status && /usr/bin/sha256sum --check --strict --status %s && exec %s --run; echo "Fan Control: a file changed, going back to the controller from Valve"; rm -f %s; /usr/bin/systemctl daemon-reload; exit 1'
ExecStopPost=
ExecStopPost=+/bin/sh -c '%s'
""" % (FULL, SUMS, SUMS, CONTROL, DROPIN, FULL)

INTERP = """    def custom(self, t):
        if self.ramp:
            f, c, t0, t1, k = self.ramp
            x = min(max((t - t0) / (t1 - t0), 0), 1)
            return round(f + (c - f) * ((1 - k) * x + k * x * x))
        p = self.curve
        if t <= p[0][0]:
            return p[0][1]
        for (t0, v0), (t1, v1) in zip(p, p[1:]):
            if t <= t1:
                return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
        return p[-1][1]

"""
# Tells systemd that all is well, once a round, and only if this round really read every sensor and the
# fan is about as fast as asked, or faster. The fan's chip rounds: asked for 59, it says 60.
REPORT = """    @staticmethod
    def report(fan, devices):
        import socket
        # What was read while starting is still marked in the first round, so that one never counts.
        read = [d.really_read for d in devices] if hasattr(fan, "first_round") else []
        fan.first_round = "over"
        for d in devices:
            d.really_read = False
        try:
            with open(fan.fan_path + "pwm1") as f:
                follows = int(f.read()) >= int(fan.fc_speed) - 3
            place = os.environ.get("NOTIFY_SOCKET", "")
            if place and follows and read and all(read):
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                    s.sendto(b"WATCHDOG=1", place.replace("@", "\\0", 1) if place[0] == "@" else place)
        except (OSError, ValueError) as e:
            print("Fan Control: this round does not count: {}".format(e))

"""
EDITS = [
    (
        "        self.set_speed(self.min_speed)\n",
        "        self.set_speed(self.max_speed)\n        self._reset_hysteresis()\n",
    ),
    (
        "        self.fan_max_speed = fan_max_speed\n",
        '        self.fan_max_speed = fan_max_speed\n        self.curve = config.get("curve")\n        self.ramp = config.get("ramp")\n        self.read_failures = 0\n        self.measured_temp = self.max_temp\n        self.at_limit = False\n        self.really_read = False\n',
    ),
    (
        "                    self.n_poll_requests = 0\n",
        "                    self.n_poll_requests = 0\n                    self.read_failures = 0\n                    self.really_read = temp < 255\n",
    ),
    (
        "                print('An exception occurred when attempting to read temp: {}'.format(e))\n",
        "                print('An exception occurred when attempting to read temp: {}'.format(e))\n                self.read_failures += 1\n                if self.read_failures > 20:\n                    raise SystemExit('temperature unreadable')\n",
    ),
    (
        "self.control_output = max(self.controller.output, 0)",
        "out = self.custom(self.control_temp)\n            self.control_output = max(out, 78) if max(self.control_temp, self.measured_temp) >= 80 else out\n            self.at_limit = False",
    ),
    (
        "        elif self.control_output != self.fan_max_speed:\n",
        "        elif not self.at_limit or self.control_output != self.fan_max_speed:\n            self.at_limit = True\n",
    ),
    (
        "    # update this to include hysteresis\n",
        INTERP + REPORT + "    # update this to include hysteresis\n",
    ),
    (
        "            self.fan.set_speed(max_output)\n",
        "            self.fan.set_speed(max_output)\n            Device.report(self.fan, self.devices)\n",
    ),
]


def write(path, data, mode=0o644):
    with open(path + ".tmp", "w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(path + ".tmp", mode)
    os.replace(path + ".tmp", path)


def sub(pat, rep, text, n=1):
    text, k = re.subn(pat, rep, text, flags=re.M)
    if not k or k != n:
        raise ValueError(pat)
    return text


def patched():
    with open(STOCK_CONTROL) as f:
        src = f.read()
    for old, new in EDITS:
        if src.count(old) != 1:
            raise ValueError(old)
        src = src.replace(old, new)
    compile(src, CONTROL, "exec")
    return src


def valve_parts(folder):
    """The files Valve's controller is made of."""
    return sorted(n for n in os.listdir(folder) if n.endswith(".py") or n == "deckard-config.yaml")


def file_sums():
    """What sha256sum --check needs to tell whether any file is not as it was when our controller was made."""
    ours = os.path.dirname(CONTROL)
    out = ""
    for path in [VALVE_UNIT] + [
        os.path.join(folder, n) for folder in (VALVE, ours) for n in valve_parts(VALVE)
    ]:
        with open(path, "rb") as f:
            out += "%s  %s\n" % (hashlib.sha256(f.read()).hexdigest(), path)
    return out


def copy_helpers():
    """Valve's other modules, such as PID.py, must come from the same version as the controller."""
    for name in valve_parts(VALVE):
        if name not in ("fancontrol.py", "deckard-config.yaml"):
            with open(os.path.join(VALVE, name)) as f:
                write(os.path.join(os.path.dirname(CONTROL), name), f.read())


def interp(p, t):
    if t <= p[0][0]:
        return p[0][1]
    for (t0, v0), (t1, v1) in zip(p, p[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return p[-1][1]


def valid_points(p):
    if not 6 <= len(p) <= 7:
        return False
    ts, vs = [t for t, _ in p], [v for _, v in p]
    return (
        all(25 <= t <= 90 for t in ts)
        and all(b - a >= 2 for a, b in zip(ts, ts[1:]))
        and all(30 <= v <= 98 for v in vs)
        and all(b >= a for a, b in zip(vs, vs[1:]))
        and interp(p, 80) >= 78
    )


def read_request():
    fd = os.open(REQUEST, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError
        data = os.read(fd, 65537)
    finally:
        os.close(fd)
    if len(data) > 65536:
        raise ValueError
    READ[:] = [data]
    return json.loads(data)


def chosen_again():
    """Somebody chose something else while the last choice was being switched on. systemd does not start
    this program a second time while it runs, so it starts itself again. Every way it ends leads here."""
    before, times = READ[:], int(os.environ.get("FRAME_FAN_AGAIN", "0"))
    try:
        read_request()
    except Exception:  # Whatever is wrong with that file, the choice that runs is right.
        return
    if before and READ != before and times < 20:
        os.environ["FRAME_FAN_AGAIN"] = str(times + 1)
        say("something else was chosen meanwhile")
        os.execv(sys.executable, [sys.executable, *sys.argv])


def sc(*args, **kw):
    return subprocess.run(["systemctl", *args], timeout=30, **kw)


def status():
    return sc(
        "show",
        "-p",
        "ActiveState",
        "-p",
        "NRestarts",
        "deckard-fan-control",
        capture_output=True,
        text=True,
    ).stdout


def restart(record=None):
    """Restart the fan service and watch it for 3 seconds. The record of a fallback is written in between:
    after the fan has a controller, but before the wait, in case the headset is switched off meanwhile."""
    sc("reset-failed", "deckard-fan-control")
    sc("restart", "deckard-fan-control", check=True)
    before = status()
    if record:
        try:
            write(APPLIED, json.dumps(record))
        except OSError as error:
            print("reason not written yet: %s" % error, file=sys.stderr, flush=True)
    time.sleep(3)
    after = status()
    if before != after or "ActiveState=active" not in after:
        raise RuntimeError


def max_fan():
    for _ in range(5):
        for d in glob.glob("/sys/class/hwmon/*"):
            try:
                with open(d + "/name") as f:
                    if f.read().strip() != "slg4ax46073v":
                        continue
                with open(d + "/pwm1", "w") as f:
                    f.write("98")
                with open(d + "/pwm1") as f:
                    if int(f.read()) == 98:
                        return True
            except (OSError, ValueError):
                pass
        time.sleep(0.2)
    return False


def write_guard():
    os.makedirs(OVERRIDES, exist_ok=True)
    write(GUARD, GUARD_UNIT)


def last_resort():
    """Valve's controller does not stay up. Leave the fan at full speed, whatever else happens."""
    try:
        shown = sc(
            "show", "-p", "DropInPaths", "deckard-fan-control", capture_output=True, text=True
        )
        if GUARD not in shown.stdout:
            # Without the guard each new try would turn the fan down and leave it there.
            sc("stop", "deckard-fan-control")
    except (OSError, subprocess.SubprocessError):
        pass
    if not max_fan():
        print("maximum fan write failed", file=sys.stderr, flush=True)


def invalidate_stamp():
    try:
        os.unlink(STAMP)
    except FileNotFoundError:
        pass


def say(text):
    """For the log. A log that cannot be written must never stop a fallback."""
    try:
        print(text, file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass


def reason_for(error):
    gone = error.filename if isinstance(error, FileNotFoundError) else ""
    if str(gone).startswith((VALVE + "/", VALVE_UNIT)):
        return "valve"  # a new SteamOS has it under another name
    if isinstance(error, OSError):
        return "full" if error.errno in (errno.ENOSPC, errno.EDQUOT) else "files"
    if isinstance(error, (RuntimeError, subprocess.SubprocessError)):
        return "start"
    if isinstance(error, (ValueError, SyntaxError)):
        return "valve"  # Valve's controller or config is not what our changes were made for
    return "other"


def recorded_reason():
    """The reason of a fallback that has already happened, so that recovery does not replace it."""
    try:
        with open(APPLIED) as f:
            record = json.loads(f.read())
        return record["reason"] if record["fallback"] and record["reason"] in REASONS else None
    except Exception:
        return None


def cannot(reason):
    """The chosen profile cannot be switched on at this start. Say why, and leave the fan service alone."""
    if recorded_reason() != reason:
        say("the chosen profile is not switched on, reason: %s" % reason)
        write(APPLIED, json.dumps({"stock": True, "fallback": True, "reason": reason}))


def go_stock(fallback, reason=None):
    rec = {"stock": True, **({"fallback": True} if fallback else {})}
    if fallback and reason in REASONS:
        rec["reason"] = reason
        say("back to the controller from Valve, reason: %s" % reason)
    try:
        invalidate_stamp()
        try:
            write_guard()
        except OSError as error:
            print("guard not written: %s" % error, file=sys.stderr, flush=True)
        if os.path.exists(DROPIN):
            os.remove(DROPIN)
        sc("daemon-reload", check=True)
        if not max_fan():
            rec["max"] = False
            print("maximum fan write failed", file=sys.stderr, flush=True)
        restart(rec if fallback else None)
    except Exception:
        last_resort()
        write(APPLIED, json.dumps({**rec, "error": True}))
        raise
    write(APPLIED, json.dumps(rec))
    raise SystemExit(0)


def controller_runs(seconds=60):
    """Wait until a controller runs, so that the file check before its start is over.

    A new SteamOS may give Valve's controller another name, so any other main program of the service
    counts after 10 seconds. The file check never takes that long.
    """
    main = since = None
    for _ in range(seconds * 2):
        try:
            shown = sc(
                "show", "-p", "MainPID", "--value", "deckard-fan-control", capture_output=True
            )
            pid = int(shown.stdout or 0)
            if pid != main:
                main, since = pid, time.monotonic()
            with open("/proc/%d/cmdline" % pid, "rb") as f:
                if any(word.endswith(b"/fancontrol.py") for word in f.read().split(b"\0")):
                    return True
            if pid and time.monotonic() - since >= 10:
                return True
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        time.sleep(0.5)
    return False


def in_place(request):
    """Is this profile switched on, and is every file still as it was then?"""
    try:
        with open(APPLIED) as f:
            record = json.loads(f.read())
        with open(SUMS) as f:
            sums = f.read()
        with open(DROPIN) as f:
            override = f.read()
        listed = hashlib.sha256(sums.encode()).hexdigest() in override
        return record == request and listed and sums == file_sums()
    except (OSError, ValueError):
        return False


def build(param, f, c):
    """Our controller and its config, made from Valve's. Changes nothing."""
    ctl = patched()
    with open(STOCK) as stock_file:
        text = stock_file.read()
    subs = {
        "fan_min_speed": f,
        "fan_charging_min_speed": min(f + 5, c),
        "fan_max_speed": 98,
        "fan_hysteresis": 6,
    }
    for setting_name, v in subs.items():
        text = sub(r"^%s: .*$" % setting_name, "%s: %s" % (setting_name, v), text)
    text = sub(
        r"^( +)T_threshold: [0-9.]+$",
        lambda m: m[0] + "\n" + m[1] + param,
        text,
        len(re.findall(r"^ +type: ", text, re.M)),
    )
    return ctl, text


def switch(param, f, c):
    """Build our controller, start it and check that it keeps running."""
    invalidate_stamp()
    ctl, text = build(param, f, c)
    copy_helpers()
    write(CONTROL, ctl, 0o755)
    write(CONFIG, text)
    sums = file_sums()
    write(SUMS, sums)
    write_guard()
    write(DROPIN, UNIT.replace("LIST_SUM", hashlib.sha256(sums.encode()).hexdigest()))
    sc("daemon-reload", check=True)
    restart()


if STARTING and not os.path.exists(REQUEST):
    raise SystemExit(0)  # nobody has chosen anything yet
if STARTING and not controller_runs():
    # Nothing to compare or restart now. With an override, the page sees by itself what runs.
    try:
        if not os.path.exists(DROPIN) and read_request().get("stock") is not True:
            cannot("late")
    except (OSError, ValueError, AttributeError):
        pass
    raise SystemExit("no controller is running, so the profile is not changed now")

if not os.environ.get("FRAME_FAN_LOCKED"):
    lock = os.fdopen(os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "a")
    os.fchmod(lock.fileno(), 0o600)
    for _ in range(600):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            time.sleep(0.1)
    else:
        if "--stock" not in sys.argv:
            raise SystemExit(1)

if "--guard" in sys.argv:
    write_guard()
    raise SystemExit(0)

if "--stock" in sys.argv:
    go_stock(True, recorded_reason() or "".join(sys.argv[sys.argv.index("--stock") + 1 :][:1]))

if not os.path.isdir(os.path.dirname(CONFIG)):
    raise SystemExit(0)


def parse():
    try:
        req = read_request()
        if req.get("stock") is True:
            if STARTING and not os.path.exists(DROPIN):
                raise SystemExit(0)
            go_stock(False)
        if "points" in req:
            pts = [[int(t), int(v)] for t, v in req["points"]]
            if not valid_points(pts):
                raise ValueError
            req = {"points": pts}
            f, c = pts[0][1], pts[-1][1]
            param = "curve: " + json.dumps(pts)
        else:
            f, c, t0, t1 = (int(req[k]) for k in ("floor", "ceil", "t0", "t1"))
            s = int(req.get("s", 0))
            if not (30 <= f <= c <= 98 and 25 <= t0 and t0 + 5 <= t1 <= 90 and -100 <= s <= 100):
                raise ValueError
            req = {"floor": f, "ceil": c, "t0": t0, "t1": t1, "s": s}
            param = "ramp: " + json.dumps([f, c, t0, t1, s / 100])
    except Exception:
        raise SystemExit(1)
    return req, param, f, c


try:
    req, param, f, c = parse()
    if STARTING and in_place(req):
        raise SystemExit(0)
    if STARTING and not os.path.exists(DROPIN):
        try:
            build(param, f, c)
        except Exception as error:
            # Valve's controller runs already, so leave it alone. The next start tries again.
            cannot(reason_for(error))
            raise SystemExit(0)
    request_key = json.dumps(req, sort_keys=True)
    try:
        with open(STAMP) as stamp_file:
            stamp_t, stamp_key = stamp_file.read().split(" ", 1)
        age = time.time() - float(stamp_t)
    except (OSError, ValueError):
        age, stamp_key = 1e9, ""
    if request_key == stamp_key and 0 <= age < 5:
        print("skipped: identical request applied %.1f s ago" % age, file=sys.stderr)
        raise SystemExit(0)
    if request_key != stamp_key and 0 <= age < 2:
        time.sleep(2 - age)
        req, param, f, c = parse()
        request_key = json.dumps(req, sort_keys=True)

    try:
        switch(param, f, c)
    except Exception as error:
        go_stock(True, reason_for(error))
    write(APPLIED, json.dumps(req))
    write(STAMP, "%f %s" % (time.time(), request_key))
finally:
    chosen_again()
