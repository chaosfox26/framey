import json
import os
import pathlib
import re
import time

CONF = pathlib.Path.home() / ".config/frame-fan"
REQUEST = CONF / "fan.json"
SAVED = CONF / "fan-profiles.json"
APPLIED = pathlib.Path("/etc/frame-fan/fan/applied.json")
CONFIG = pathlib.Path("/etc/frame-fan/fan/deckard-config.yaml")
VALVE = pathlib.Path("/usr/share/deckard-fan-control")
# What the password step installs, and the override that is there while a custom profile is on.
PART = pathlib.Path("/etc/frame-fan/fan-apply.py")
WATCHER = pathlib.Path("/etc/systemd/system/frame-fan.path")
OVERRIDE = pathlib.Path("/etc/systemd/system/deckard-fan-control.service.d/frame-fan.conf")
KEEP = pathlib.Path("/etc/atomic-update.conf.d/frame-fan.conf")
# Where Linux shows which program the fan service is running.
UNIT = pathlib.Path("/usr/lib/systemd/system/deckard-fan-control.service")
SERVICE = pathlib.Path("/sys/fs/cgroup/system.slice/deckard-fan-control.service/cgroup.procs")
PROC = pathlib.Path("/proc")
TICKS = os.sysconf("SC_CLK_TCK")
STEADY = 10  # seconds a controller has to run before it counts as working
PATIENCE = 20  # seconds without a working controller before that is a fault
SWITCHING = 20  # seconds a new choice may take before it counts as not running
HOT = 95  # degrees C, the limit in Valve's config
DEFAULT = {"stock": True}
# The words fan-apply.py uses for why Valve's control had to take over. The page has a sentence for each.
REASONS = ("valve", "settings", "full", "files", "start", "stopped", "other")
BUILTIN = [
    {"name": "Stock", "stock": True},
    {"name": "Cool", "points": [[40, 32], [50, 38], [60, 47], [70, 58], [80, 78], [90, 98]]},
    {"name": "Cooler", "points": [[40, 36], [50, 45], [60, 56], [70, 68], [80, 80], [90, 98]]},
    {"name": "100%", "floor": 98, "ceil": 98, "t0": 30, "t1": 75, "s": 0},
]
SENSORS = (
    "cpu7_middle_thermal",
    "cpu0_thermal",
    "cpu1_thermal",
    "cpu2_bottom_thermal",
    "cpu3_bottom_thermal",
    "cpu4_bottom_thermal",
    "cpu5_bottom_thermal",
    "cpu6_bottom_thermal",
    "gpuss_0_thermal",
    "gpuss_1_thermal",
    "gpuss_2_thermal",
    "gpuss_3_thermal",
    "gpuss_4_thermal",
)


def interp(p, t):
    if t <= p[0][0]:
        return p[0][1]
    for (t0, v0), (t1, v1) in zip(p, p[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return p[-1][1]


def valid_points(p):
    ts, vs = [t for t, _ in p], [v for _, v in p]
    return (
        6 <= len(p) <= 7
        and all(25 <= t <= 90 for t in ts)
        and all(b - a >= 2 for a, b in zip(ts, ts[1:]))
        and all(30 <= v <= 98 for v in vs)
        and all(b >= a for a, b in zip(vs, vs[1:]))
        and interp(p, 80) >= 78
    )


def clean(a):
    try:
        if a.get("stock") is True:
            return {"stock": True}
        if "points" in a:
            p = [[int(t), int(v)] for t, v in a["points"]]
            return {"points": p} if valid_points(p) else None
        p = {k: int(a[k]) for k in ("floor", "ceil", "t0", "t1")}
        p["s"] = int(a.get("s", 0))
        if (
            30 <= p["floor"] <= p["ceil"] <= 98
            and 25 <= p["t0"]
            and p["t0"] + 5 <= p["t1"] <= 90
            and -100 <= p["s"] <= 100
        ):
            return p
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        pass


def write(path, data):
    CONF.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(data)
    os.replace(tmp, path)


def read_int(path):
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return None


def rpm(fan):
    """Turns a minute. The fan's sensor pulses more than once a turn; Valve's config says how often."""
    pulses = read_int(fan / "fan1_input")
    if pulses is None:
        return None
    try:
        config = (VALVE / "deckard-config.yaml").read_text()
    except (OSError, ValueError):
        config = ""
    scale = re.search(r"^fan_rpm_scale: *([1-9])\b", config, re.M)
    return pulses // (int(scale[1]) if scale else 2)


def hwmons():
    try:
        return list(pathlib.Path("/sys/class/hwmon").iterdir())
    except OSError:
        return []


def hwmon():
    for d in hwmons():
        try:
            if (d / "name").read_text().strip() == "slg4ax46073v":
                return d
        except (OSError, ValueError):
            pass


def hottest():
    best = None
    for d in hwmons():
        try:
            name = (d / "name").read_text().strip()
            if name in SENSORS:
                t = int((d / "temp1_input").read_text()) / 1000
                if best is None or t > best[0]:
                    best = (t, name)
        except (OSError, ValueError):
            pass
    if best:
        return best
    try:
        for z in pathlib.Path("/sys/class/thermal").glob("thermal_zone*"):
            try:
                name = (z / "type").read_text().strip()
                if name.startswith(("cpu", "gpuss")):
                    t = int((z / "temp").read_text()) / 1000
                    if best is None or t > best[0]:
                        best = (t, name)
            except (OSError, ValueError):
                pass
    except OSError:
        pass
    return best


def applied():
    try:
        a = json.loads(APPLIED.read_text())
    except (OSError, ValueError, OverflowError, RecursionError):
        return DEFAULT
    c = clean(a)
    if not c:
        return DEFAULT
    said = {k: a[k] for k in ("fallback", "error", "max") if isinstance(a.get(k), bool)}
    return {**c, **said, **({"reason": a["reason"]} if a.get("reason") in REASONS else {})}


def wanted():
    """The last choice of the person, or None while it may still be on its way. Without one, the record."""
    try:
        if time.time() - REQUEST.stat().st_mtime < SWITCHING:
            return None
        return clean(json.loads(REQUEST.read_text())) or applied()
    except (OSError, ValueError, OverflowError, RecursionError):
        return applied()


def running():
    """The profile our controller was given, read from its own config. {} when that cannot be told."""
    try:
        line = re.search(r"^ +(curve|ramp): (\[.*\])$", CONFIG.read_text(), re.M)
        values = json.loads(line[2])
        if line[1] == "curve":
            return clean({"points": values}) or {}
        floor, ceil, t0, t1, bend = values
        return (
            clean({"floor": floor, "ceil": ceil, "t0": t0, "t1": t1, "s": round(bend * 100)}) or {}
        )
    except (OSError, ValueError, TypeError, RecursionError):
        return {}


def active(who):
    """The profile in charge. Who really runs the fan counts for more than the record."""
    if who == "ours":
        return running()
    record = applied()
    return DEFAULT if who == "valve" and not record.get("stock") else record


def controller():
    """Who runs the fan ("ours", "valve", "none" or "unknown") and for how many seconds."""
    if not UNIT.exists():
        return "unknown", 0
    try:
        pids = SERVICE.read_text().split()
    except OSError:
        pids = []
    for pid in pids:
        try:
            words = (PROC / pid / "cmdline").read_text().split("\0")
            started = (PROC / pid / "stat").read_text().rpartition(")")[2].split()[19]
            up = float((PROC / "uptime").read_text().split()[0])
        except (OSError, ValueError, IndexError):
            continue
        script = next((w for w in words if w.endswith("/fancontrol.py")), "")
        if script and "--run" in words:
            who = "ours" if script.startswith("/etc/frame-fan/") else "valve"
            return who, up - int(started) / TICKS
    return "none", 0


class Watch:
    """Remembers since when no controller has been running steadily."""

    since = None

    def look(self):
        """Who runs the fan, and "ok", "settling" or "lost"."""
        who, age = controller()
        if who == "unknown" or age >= STEADY:
            self.since = None
            return who, "ok"
        now = time.monotonic()
        if self.since is None:
            self.since = now
        return who, "lost" if now - self.since > PATIENCE else "settling"


WATCH = Watch()


def installed():
    try:
        return PART.stat().st_size > 0 and WATCHER.exists()
    except OSError:
        return False


def override():
    """The override's text, or "" when Valve's own service is in charge."""
    try:
        return OVERRIDE.read_text()
    except (OSError, ValueError):
        return ""


def kept():
    """Does SteamOS keep our files through an update?"""
    try:
        return "/etc/frame-fan/**" in KEEP.read_text().split()
    except (OSError, ValueError):
        return False


def notices(who, health, steady, now, temp, pwm, speed):
    """Everything the person should know, worst first. The page has the words for each."""
    text = override()
    failed = steady and now.get("error")  # it did not restart then, but it runs now
    choice = wanted()
    stock = not choice or choice.get("stock") or now.get("fallback") or failed
    found = {
        "lost": health == "lost",
        "no_fan": pwm is None,
        "stopped": speed is not None and (pwm or 0) > 40 and speed < 250,
        "hot": temp is not None and temp >= HOT,
        "error": now.get("error") and not steady,
        "no_sensor": temp is None,
        "removed": not installed(),
        "unsupported": who == "unknown",
        "changed": installed() and who == "valve" and steady and not stock,
        "unclear": not now,
        "fallback": now.get("fallback") or failed,
        "max": now.get("max") is False,
        "old": installed() and bool(text) and "files.sha256" not in text and not kept(),
    }
    return [name for name, here in found.items() if here]


def custom():
    try:
        data = json.loads(SAVED.read_text())
    except (OSError, ValueError, OverflowError, RecursionError):
        return []
    if not isinstance(data, list):
        return []
    out = []
    for c in data:
        p = clean(c) if isinstance(c, dict) and isinstance(c.get("name"), str) else None
        if p and not p.get("stock") and c["name"]:
            out.append({"name": c["name"], **p})
    return out[:8]


def state():
    fan = hwmon()
    pwm = read_int(fan / "pwm1") if fan else None
    speed = rpm(fan) if fan else None
    hot = hottest()
    temp = round(hot[0], 1) if hot else None
    who, health = WATCH.look()
    now = active(who)
    found = notices(who, health, health == "ok" and who != "unknown", now, temp, pwm, speed)
    return {
        "rpm": speed,
        "pwm": pwm,
        "temp": temp,
        "zone": hot[1] if hot else None,
        "applied": now,
        "control": who,
        "settling": health == "settling",
        "notices": found,
        "profiles": BUILTIN + [{**p, "custom": True} for p in custom()],
    }


async def call(method, arg):
    if method == "set":
        req = clean(arg)
        if not req:
            return {"error": "out of range"}
        if not installed():
            return {"error": "not installed"}
        write(REQUEST, json.dumps(req))
    elif method == "save":
        p = clean(arg)
        name = str(arg.get("name", "")).strip()[:16] if p else ""
        if not p or p.get("stock") or not name:
            return {"error": "bad profile"}
        keep = [c for c in custom() if c["name"] != name]
        if len(keep) >= 8:
            return {"error": "profile limit reached"}
        write(SAVED, json.dumps(keep + [{"name": name, **p}]))
    elif method == "delete":
        write(SAVED, json.dumps([c for c in custom() if c["name"] != arg]))
    return state()
