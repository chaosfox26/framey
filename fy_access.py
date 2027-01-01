"""Who may call what: page tokens, plugin permission checks and caller identity."""

import json
import os
import urllib.parse

SCOPED = frozenset(
    (
        "fetch",
        "files_list",
        "files_choose",
        "files_own",
        "files_read",
        "files_write",
        "resource",
        "log",
        "work",
        "locale",
        "target_add",
        "target_remove",
        "open_url",
        "steam_read",
        "home_state",
        "steam_open",
        "steam_notify",
        "steam_news",
        "headset_state",
        "headset_listen",
        "headset_heard",
        "decky_code_issue",
        "decky_code_touch",
        "decky_code_revoke",
        "decky_icon",
        "decky_room",
    )
)


NOAUTH = {"error": "not authorized"}
PAYLOAD_IN = 256 << 10  # One message from the page, in characters.


def decky_managed(meta):
    return "decky_compat" in meta or meta.get("_framey_decky_managed") is True


def waits(host, meta):
    """Has nobody said yes to this plugin yet, although it works inside Steam and so needs a yes?"""
    if not (decky_managed(meta) or "steam" in meta):
        return False
    rooms = host.use("fy_rooms")
    return bool(rooms and rooms.waits(host, meta))


def runtime_allows(host, meta):
    """May anything of this plugin run, as far as Decky support and the question about Steam are concerned? Every path that loads one asks here."""
    if meta.get("_framey_name_taken"):
        return False
    if not decky_managed(meta):
        return not waits(host, meta)
    service = host.use("fy_decky_runtime")
    return bool(service and service.allowed(host, meta) and not waits(host, meta))


def may_load(host, meta):
    """The one rule for loading a plugin's page or backend, on every path that does it."""
    return (
        not (host.safe() or host.unreadable())
        and meta["id"] not in host.settings()["disabled"]
        and runtime_allows(host, meta)
    )


def enabled(host, pid):
    if not host.ok_id(pid) or pid in host.settings()["disabled"]:
        return False
    meta = host.manifest(host.plugin_dir(pid))
    return bool(meta and runtime_allows(host, meta))


def invalidate_callers(host, pid=None):
    """Retire caller generations synchronously before their handles can change."""
    if pid is None:
        host.CALLER_EPOCH += 1
        host.CALLER_GENERATIONS.clear()
    else:
        host.CALLER_GENERATIONS[pid] += 1
    for name in ("fy_steam", "fy_decky_runtime", "fy_headset"):
        service = host.MODS.get(name)
        if service and hasattr(service, "invalidate"):
            service.invalidate(host, pid)


def renew_caller(host, pid):
    """A plugin that keeps its key was reloaded. What was granted before stays revoked, and so does what its page asked
    meanwhile, but from now on it may ask again: with the same key it would look like the caller that was refused."""
    host.CALLER_GENERATIONS[pid] += 1


def steam_revoke_targets(host):
    service = host.MODS.get("fy_steam")
    if service:
        service.invalidate_targets(host)


def caller_identity(host, pid):
    """Private identity only; never return this lease through RPC or diagnostics."""
    try:
        if not host.ok_id(pid) or not host.enabled(pid):
            return None
        tokens = tuple(sorted(t for t, owner in host.TOKS.items() if owner == pid))
        root = host.plugin_dir(pid)
        meta = host.manifest(root)
        if not tokens or not meta:
            return None
        stats = []
        for path in (root, root / "plugin.json", root / "main.js"):
            current = path.stat()
            stats.append((current.st_dev, current.st_ino, current.st_mtime_ns, current.st_size))
        return (
            host.CALLER_EPOCH,
            host.CALLER_GENERATIONS[pid],
            tokens,
            json.dumps(meta, sort_keys=True, separators=(",", ":"), allow_nan=False),
            tuple(stats),
        )
    except (OSError, TypeError, ValueError):
        return None


def steam_caller(host, pid):
    return host.caller_identity(pid)


def steam_target_allowed(host, tab):
    """Select existing Steam pages, never Framey or developer injection surfaces."""
    try:
        if (
            not isinstance(tab, dict)
            or tab.get("type") != "page"
            or not isinstance(tab.get("id"), str)
            or not tab["id"]
            or tab["id"] in host.STEAM_SURFACE_TARGETS
            or len(host.STEAM_SURFACE_TARGETS) >= 4096
            or not host.cdp_owner_ok()
        ):
            return False
        url = tab.get("url")
        if not isinstance(url, str) or len(url) > 8192 or not url.isprintable():
            return False
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "steamloopback.host":
            return False
        steam = host.use("fy_platform")
        if (
            not steam
            or any(
                host.overlay_key(url, key)
                for key in (steam.MAIN_OVERLAY, steam.BAR_OVERLAY, steam.PANEL_OVERLAY)
            )
            or any(getattr(sender, "target_id", None) == tab["id"] for sender in host.LIVE.values())
        ):
            return False
        dev = host.settings().get("prefs", {}).get("dev", {})
        if isinstance(dev, dict) and dev.get("enabled") is True:
            parts = dev.get("targets")
            if not isinstance(parts, dict):
                return False
            if any(isinstance(part, str) and part and part in url for part in parts.values()):
                return False
        return True
    except (OSError, TypeError, ValueError, AttributeError):
        return False


def same(a, b):
    d = len(a) ^ len(b)
    for x, y in zip(a.encode(), b.encode()):
        d |= x ^ y
    return d == 0


def backend_admitted(host, pid):
    meta = host.manifest(host.plugin_dir(pid)) if host.ok_id(pid) else None
    if not meta or not runtime_allows(host, meta):
        return False
    return host.use("fy_backends").program_whole(host, meta)


def drop_tok(host, pid):
    invalidate_callers(host, pid)
    for t in [t for t, p in host.TOKS.items() if p == pid]:
        del host.TOKS[t]


def new_tok(host, pid):
    drop_tok(host, pid)
    host.TOKS[tok := os.urandom(16).hex()] = pid
    return tok


def page_root_ok(host, a):
    m = host.use("fy_files")
    root = a.get("root")
    if not m or (root is not None and not isinstance(root, str)):
        return False
    return (
        root is None
        or root == "data"
        or m.picked(host, root) is not None  # It looks by itself whether this plugin may.
        or root in set(m.roots(host.HOME, None, host.pref("file_roots", []))) - {"home", "media"}
    )


def payload_max(host, payload):
    """How long one message from the page may be. Plugins made for 1.0 may send what 1.0 took."""
    if len(payload) <= PAYLOAD_IN:
        return PAYLOAD_IN
    old = host.use("fy_old_plugins")
    return max(PAYLOAD_IN, old.message_max(host, payload) if old else 0)


def request(host, payload):
    return (
        host.parse(payload)
        if isinstance(payload, str) and len(payload) <= payload_max(host, payload)
        else {}
    )


def authorize(host, req):
    method, t = req.get("method"), req.get("t")
    if not isinstance(t, str):
        return method == "toggle", req.get("arg")
    if same(t, host.CORE_TOK):
        return method not in SCOPED, req.get("arg")
    pid = host.TOKS.get(t)
    if pid and host.enabled(pid) and (method in SCOPED or method == "decky_runtime_frontend"):
        a = {**(req.get("arg") if isinstance(req.get("arg"), dict) else {}), "pid": pid, "id": pid}
        return method != "files_list" or page_root_ok(host, a), a
    return method == "toggle", req.get("arg")


def backend_ok(host, req):
    t, pid = req.get("t"), req.get("plugin")
    if not isinstance(pid, str):
        return False
    if t is None and host.ok_id(pid) and host.enabled(pid):
        return host.for_1_0(host.manifest(host.PLUGINS / pid))  # 1.0 had no keys.
    if not isinstance(t, str):
        return False
    return host.enabled(pid) and (same(t, host.CORE_TOK) or host.TOKS.get(t) == pid)
