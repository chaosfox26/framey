"""How the person left the switch "Administrator rights" of each plugin. An update, a restart or a missing part of
Framey does not change it.

Front door: on(host, pid), wrong(host, pid), known(host) and turn(host, pid, on, wrong).
"""

import fy_store

FILE = "administrator-on.json"


def _file(host):
    return host.CONF.parent / FILE


def known(host):
    """{plugin: {"on", "wrong"}}, or None when the file is there and cannot be read: then nobody knows what they wanted."""
    kept = fy_store.read_json(_file(host), None, 65536)
    if not isinstance(kept, dict):
        return None if _file(host).exists() else {}
    return {
        pid: {"on": x.get("on") is True, "wrong": str(x.get("wrong") or "")}
        for pid, x in kept.items()
        if host.ok_id(pid) and isinstance(x, dict)
    }


def _of(host, pid):
    return (known(host) or {}).get(pid, {"on": False, "wrong": ""})


def on(host, pid):
    return _of(host, pid)["on"]


def wrong(host, pid):
    """Why the last press did not do it, or ""."""
    return _of(host, pid)["wrong"]


def turn(host, pid, on, wrong=""):
    """Off and without a reason is the same as never touched, so nothing is kept then."""
    before = known(host) or {}
    now = {**before, pid: {"on": on, "wrong": wrong}}
    if not on and not wrong:
        del now[pid]
    if now != before or known(host) is None:
        fy_store.write_json_atomic(_file(host), now)
