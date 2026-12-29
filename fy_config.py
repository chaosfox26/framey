"""Framey's settings: what the person chose, and the files that only they can change."""

import json
import os


def conf_file(host, name):
    f = host.CONF.parent / name
    if not f.is_file():
        return None
    try:
        j = (
            json.loads(host.read(f, 4097) or "{}", parse_constant=host.finite)
            if f.stat().st_size <= 4096
            else None
        )
    except (OSError, ValueError, RecursionError):
        j = None
    if isinstance(j, dict):
        host.NOTED.discard(name)
        return j
    if name not in host.NOTED:
        host.NOTED.add(name)
        host.log(name, "could not be read, so none of its choices are used; check its spelling")
    return {}


def trust(host):
    st, dev, cfg = (
        host.use("fy_state"),
        conf_file(host, "developer"),
        conf_file(host, "loader.json") or {},
    )
    out = {
        "safe": (host.CONF.parent / "safe").is_file(),
        "dev": dev is not None,
        "channel": "stable",
        "file_roots": [],
        "targets": {},
    }
    for field, key, src in (
        ("targets", "dev.targets", dev or {}),
        ("channel", "channel", cfg),
        ("file_roots", "file_roots", cfg),
    ):
        v, bad = st.PREF_F[key](src[field]) if st and field in src else (None, True)
        if not bad:
            out[field] = v
    return out


def overlay(host, p):
    t = trust(host)
    p = p if isinstance(p, dict) else {}
    dev = p.get("dev") if isinstance(p.get("dev"), dict) else {}
    return {
        **p,
        "safe": t["safe"],
        "channel": t["channel"],
        "file_roots": t["file_roots"],
        "dev": {**dev, "enabled": t["dev"], "targets": t["targets"]},
    }


def settings(host):
    st = host.use("fy_state")
    if st:
        s = st.load(host.CONF)
    else:
        try:
            s = json.loads(host.CONF.read_text())
        except Exception:
            s = None
        s = s if isinstance(s, dict) else {}
        off = s.get("disabled")
        s = {
            **s,
            "disabled": [x for x in off if isinstance(x, str)] if isinstance(off, list) else [],
        }
    s["prefs"] = overlay(host, s.get("prefs"))
    return s


def unreadable(host):
    st = host.use("fy_state")
    if st:
        bad = st.broken(host.CONF)
    else:
        try:
            host.CONF.read_bytes() if host.CONF.exists() else None
            bad = False
        except OSError:
            bad = True
    if bad and "settings" not in host.NOTED:
        host.NOTED.add("settings")
        host.log("settings.json could not be read or parsed; no plugins are injected until it is")
    return bad


def settings_state(host):
    st = host.use("fy_state")
    if st:
        return st.state(host.CONF)
    return "unreadable" if unreadable(host) else "ok"


def save(host, s):
    host.invalidate_callers()
    host.steam_revoke_targets()
    st = host.use("fy_state")
    if st:
        return st.save(host.CONF, s)
    try:
        host.CONF.read_bytes() if host.CONF.exists() else None
    except OSError:
        raise RuntimeError("unreadable: settings could not be read; not overwriting them") from None
    host.CONF.parent.mkdir(parents=True, exist_ok=True)
    tmp = host.CONF.with_name(host.CONF.name + ".tmp")
    tmp.write_text(json.dumps(s))
    os.replace(tmp, host.CONF)


def pref(host, key, default=None):
    return (host.settings().get("prefs") or {}).get(key, default)


def safe(host):
    return pref(host, "safe") is True


def isolation(host):
    m = host.use("fy_iso")
    return m.mode(conf_file(host, "loader.json"), host.CONF.parent / "isolation") if m else False


def dev_on(host):
    return (pref(host, "dev") or {}).get("enabled") is True


def module_state(host, pid):
    return host.use("fy_state").module_state(host.settings(), pid)


def set_module_state(host, pid, rec):
    s = host.settings()
    host.use("fy_state").set_module_state(s, pid, rec)
    host.save(s)


def forget(host, pid, keep):
    """Drop what is known about a removed plugin.

    With KEEP, what the person set up stays for when they install it again: its place in the
    list, whether it is hidden, and its record of which version its saved data belongs to.
    """
    st = host.use("fy_state")
    s = host.settings()
    if st:
        st.forget_module(s, pid, keep)
    s["disabled"] = [x for x in s["disabled"] if x != pid]
    host.save(s)
