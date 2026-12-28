"""What is in the plugins folder: each plugin's description, source, version and data folders."""

import json
import os
import re
import urllib.parse

NAME = re.compile(r"[a-z0-9_-]{1,32}")
RESERVED_IDS = frozenset(
    ("_core", "core", "modules", "settings", "store", "discover", "developer", "dev", "decky-store")
)
ZERO = (0, 0, 0, 0)
MACHINE = {"amd64": "x86_64", "arm64": "aarch64"}


def ok_id(x):
    return isinstance(x, str) and bool(NAME.fullmatch(x)) and x not in RESERVED_IDS


def gh(src):
    u = urllib.parse.urlsplit(src.strip())
    p = [urllib.parse.unquote(x) for x in u.path.split("/") if x]
    if (
        u.scheme != "https"
        or u.netloc.lower() != "github.com"
        or len(p) < 2
        or (len(p) > 2 and p[2] != "tree")
    ):
        return None
    if p[1].endswith(".git"):
        p[1] = p[1][:-4]
    ref = p[3:]
    if all(re.fullmatch(r"[A-Za-z0-9._-]+", x) and x not in (".", "..") for x in p[:2] + ref):
        return p[0], p[1], "/".join(ref) or "HEAD"


def platform_name():
    if hasattr(os, "uname"):
        m = os.uname().machine.lower()
    else:
        m = os.environ.get("PROCESSOR_ARCHITECTURE", "").lower()
    return "linux-" + MACHINE.get(m, m)


PLATFORM = platform_name()


def valid(m):
    return isinstance(m, dict) and all(
        isinstance(m.get(k, ""), str) for k in ("name", "version", "short")
    )


def manifest(host, d):
    if not host.ok_id(d.name):
        return None
    try:
        m = json.loads((d / "plugin.json").read_text())
        if not valid(m):
            raise ValueError("plugin.json is not a valid manifest")
    except Exception as e:
        host.log("skipping plugin", d.name, e)
        return None
    m["id"] = d.name
    for record_name in (".catalog.json", "decky-provenance.json"):
        record_path = d / record_name
        try:
            if not host._link(record_path) and record_path.is_file():
                raw = host.read(record_path, 524289)
                record = host.parse(raw) if len(raw.encode("utf-8")) <= 524288 else {}
                if isinstance(record, dict) and (
                    record.get("format") == "decky"
                    or isinstance(record.get("original_files"), dict)
                    and isinstance(record.get("sha256"), str)
                ):
                    m["_framey_decky_managed"] = True
        except (OSError, ValueError):
            pass
    m.setdefault("name", d.name)
    dv = m.get("data_version")
    m["data_version"] = dv if type(dv) is int and dv >= 0 else 0
    return m


def manifests(host):
    return [m for m in map(host.manifest, host.entries(host.PLUGINS)) if m]


def catalog(host):
    return [
        {
            "id": m["id"],
            "name": m["name"],
            "version": m.get("version", ""),
            "installed": os.path.lexists(host.PLUGINS / m["id"]),
            "linked": (host.PLUGINS / m["id"]).is_symlink(),
        }
        for m in map(host.manifest, host.entries(host.STORE))
        if m
    ]


def plugin_dir(host, pid):
    return host.PLUGINS / pid


def dirs(host, pid):
    return host.use("fy_store").dirs(pid, home=host.HOME)


def snapshot_settings(host, pid):
    return host.use("fy_store").snapshot_settings(host.dirs(pid).config)


def drop_snapshot(host, pid):
    host.use("fy_store").drop_snapshot(host.dirs(pid).config)


def restore_snapshot(host, pid):
    return host.use("fy_store").restore_snapshot(host.dirs(pid).config)


def purge(host, pid):
    store = host.use("fy_store")
    if not store:
        raise RuntimeError("fy_store unavailable")
    return store.purge(host.dirs(pid))


def installed(host, pid):
    v = host.read(host.PLUGINS / pid / ".version", 64)
    return v if host.SHA.fullmatch(v) else ""


def source(host, m):
    receipt = host.PLUGINS / m["id"] / ".catalog.json"
    if os.path.lexists(receipt):
        return None, "Pinned catalog package: manage updates and repairs in Store"
    found = [
        x
        for x in (host.read(host.PLUGINS / m["id"] / ".source"), m.get("source"))
        if isinstance(x, str) and x.strip()
    ]
    for x in found:
        g = host.gh(x)
        if g:
            return g, ""
    return None, "Automatic checking unavailable: " + (
        "the recorded source is not a GitHub repository link"
        if found
        else "no update source recorded"
    )


def compat(host, m):
    p = host.use("fy_pkg")
    return p.decide(m, host.VERSION, host.PLATFORM) if p and isinstance(m, dict) else None


def gate(host, m):
    p = host.use("fy_pkg")
    if not p:
        return "fy_pkg unavailable"
    d = p.decide(m, host.VERSION, host.PLATFORM)
    return d["msg"] if d["state"] == "incompatible" else ""


def version_of(host, m):
    p = host.use("fy_pkg")
    return p.parse_version(m.get("version", "")) if p else None


def vkey(host, s):
    p = host.use("fy_pkg")
    v = p.parse_version(s) if p else None
    return v[0] if v is not None and not v.prerelease else None
