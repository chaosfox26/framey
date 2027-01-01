"""What is in the plugins folder: each plugin's description, source, version and data folders."""

import json
import os
import re
import urllib.parse

NAME = re.compile(r"[a-z0-9_-]{1,32}")
RESERVED_IDS = frozenset(
    ("_core", "core", "modules", "settings", "store", "discover", "developer", "dev", "decky-store")
)
NAME_TAKEN = (
    'This plugin has the same name as a part of Framey, "%s", so it cannot run. Its files are kept.'
)
ZERO = (0, 0, 0, 0)
MACHINE = {"amd64": "x86_64", "arm64": "aarch64"}


def ok_id(x):
    """Whether a folder of this name can be a plugin. Whether it may run is up to `manifest`, see `name_taken`."""
    return isinstance(x, str) and bool(NAME.fullmatch(x)) and x != "_core"


def name_taken(host, name, meta):
    """Why a plugin cannot run under this name, or an empty text. `meta` is plugin.json as its maker wrote it."""
    old = host.use("fy_old_plugins")
    if name not in RESERVED_IDS or old and old.may_keep(name, meta):
        return ""
    return NAME_TAKEN % name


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


def guest(host, pid):
    """The plugin that is only being tried, if it has this id. See fy_guest."""
    found = getattr(host, "GUEST", None)
    return found if found and found.pid == pid else None


def manifest(host, d):
    if not host.ok_id(d.name):
        return None
    try:
        m = json.loads((d / "plugin.json").read_text())
        if not valid(m):
            raise ValueError("plugin.json is not a valid manifest")
    except FileNotFoundError:  # It is being installed or removed just now.
        return None
    except Exception as e:
        host.log("skipping plugin", d.name, e)
        return None
    trying = getattr(host, "GUEST", None)
    trying = trying if trying and trying.folder == d else None
    old = host.use("fy_old_plugins")
    m["_framey_name_taken"] = name_taken(host, d.name, m)
    m["_framey_1_0"] = bool(old and not trying and old.made_for_1_0(m))
    m["id"] = trying.pid if trying else d.name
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
                    m["_framey_1_0"] = False
                    m["_framey_name_taken"] = NAME_TAKEN % d.name if d.name in RESERVED_IDS else ""
        except (OSError, ValueError):
            pass
    m.setdefault("name", d.name)
    dv = m.get("data_version")
    m["data_version"] = dv if type(dv) is int and dv >= 0 else 0
    return m


def _given_names(host):
    """The names that the person gave. None without the part that checks them, or without readable settings."""
    try:
        return host.settings()["modules"]["names"] if host.use("fy_state") else {}
    except Exception:
        return {}


def own_names(host, metas=None):
    """{id: name} for the plugins that the person gave a name of their own, as it is shown. For what names a plugin on
    this headset. `manifest` gives the maker's name, and so logs, reports, the Store and the plugin itself have that."""
    if not _given_names(host):
        return {}
    rows = [(m["id"], m.get("name")) for m in metas or host.manifests()]
    return host.use("fy_state").shown_names(rows, host.settings())


def maker_name(meta):
    return meta.get("name") or meta["id"]


def shown_name(host, meta):
    return own_names(host).get(meta["id"]) or maker_name(meta)


def trusted_name(host, meta):
    """For questions about trust, rights and installing: the maker's name first, so no plugin hides behind another.
    One that calls itself what the person calls another plugin has its id beside it."""
    if not _given_names(host):
        return maker_name(meta)
    row = (meta["id"], meta.get("name"))
    said = host.use("fy_state").trusted_names([row], host.settings())
    return said.get(meta["id"]) or maker_name(meta)


OWN_FIELDS = ("own_name", "maker_name")  # Only Framey says these, never a plugin.json.


def list_row(host, meta, own):
    """A plugin as Framey's window lists it. `own` is what own_names gave. Only a plugin with a name of the person's own
    has the fields that say so, and who made it."""
    row = {k: v for k, v in meta.items() if k not in OWN_FIELDS}
    if meta["id"] not in own:
        return row
    author, source = meta.get("author"), meta.get("source")
    project = host.gh(source) if isinstance(source, str) else None
    return {
        **row,
        "name": own[meta["id"]],
        "own_name": _given_names(host)[meta["id"]],
        "maker_name": maker_name(meta),
        "maker": author if isinstance(author, str) and author else project[0] if project else "",
    }


def for_1_0(host, meta):
    """Whether this plugin was made for Framey 1.0. `manifest` has asked fy_old_plugins, which owns the rule."""
    return bool(meta) and meta.get("_framey_1_0") is True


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
    trying = guest(host, pid)
    return trying.folder if trying else host.PLUGINS / pid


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
    done, part = store.purge(host.dirs(pid)), host.use("fy_version_settings")
    left = part.purge(host, pid) if part else []
    return {**done, "failed": [*done["failed"], *({"name": x, "reason": "error"} for x in left)]}


def installed(host, pid):
    v = host.read(host.PLUGINS / pid / ".version", 64)
    return v if host.SHA.fullmatch(v) else ""


def source(host, m):
    receipt = host.PLUGINS / m["id"] / ".catalog.json"
    if os.path.lexists(receipt):
        receipts = host.use("fy_receipts")
        decky = receipts and receipts.read_decky_receipt(receipt.parent)
        if decky and not decky["list"]:
            return None, "It came from a file. A newer file brings a newer version."
        return None, "It came from a list, so its other versions stand under Versions on its page."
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
    taken = m.get("_framey_name_taken") if isinstance(m, dict) else None
    if taken:
        return {"state": "incompatible", "badge": "name", "msg": taken, "reasons": [taken]}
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
