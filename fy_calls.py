"""Page requests: which part answers each method, one change at a time."""

import asyncio
import time

EDIT = ("install", "add", "enable", "disable", "uninstall", "reload", "settings_repair")
UPDATED = ("update", "rollback", "retry", "ver_install", "repair", "batch_apply")
RELOAD = EDIT + ("finish", "catalog_install", "catalog_import")

PAGE_FORBIDDEN = ("file_roots", "safe", "channel")

BUSY = {"busy": True, "error": "Busy: another check or update is running"}
OWNER = {}
for _mod, _names in (
    ("fy_state", "state_get mod_order mod_sort mod_hide mod_freeze prefs_set"),
    (
        "fy_updates",
        "ver_list ver_install repair notes batch_plan batch_apply loader_check badge autocheck_status companion_fetch",
    ),
    ("fy_targets", "target_add target_remove"),
    ("fy_net", "fetch"),
    ("fy_files", "files_list"),
    ("fy_media", "resource"),
    ("fy_dev", "dev_set dev_status devtools_info"),
    ("fy_diag", "diag"),
    ("fy_report", "report_draft report_link report_open"),
    ("fy_browser", "open_url"),
    ("fy_steam", "steam_read"),
    (
        "fy_decky_runtime",
        "decky_code_issue decky_code_touch decky_code_revoke decky_runtime_frontend "
        "decky_runtime_status decky_runtime_enable decky_runtime_remove decky_runtime_update",
    ),
    ("fy_panel", "panel_status panel_mode panel_launch"),
    ("fy_maint", "maint_get maint_refresh maint_prefs"),
    (
        "fy_catalog",
        "catalog_list catalog_details catalog_install catalog_sources catalog_assess catalog_import "
        "catalog_job catalog_cancel",
    ),
):
    OWNER.update(dict.fromkeys(_names.split(), _mod))
LOCKED = frozenset(
    (
        "panel_mode",
        "panel_launch",
        "catalog_sources",
    )
)
# These wait for the internet first, one of them at a time. They hold the lock for changing
# plugins only while they change files: see fy_update_base.changing.
WAITING = frozenset(
    ("check", "loader_check", "update", "ver_install", "repair", "batch_apply", "companion_fetch")
)
DEV_OFF = {
    "dev_status": {"enabled": False, "hot": [], "exposure": {"state": "unknown", "addresses": []}}
}
# Methods that change plugins or Framey, and the function that does each.
JOBS = {
    "check": "do_check",
    "update": "do_update",
    "finish": "do_finish",
    "retry": "do_retry",
    "rollback": "do_rollback",
    "loader_update": "loader_update",
    "loader_done": "loader_done",
    "loader_roll": "loader_roll",
}
DECKY_OFF = "Enable Decky compatibility in Settings; legacy imports may need refreshing"


def mark(host, pid, what, msg, stage=None):
    host.FAILS[pid] = {
        "what": what,
        "msg": str(msg)[:300],
        "at": time.time(),
        **({"stage": stage} if stage else {}),
    }


async def report(host, arg):
    if (
        isinstance(arg, dict)
        and host.ok_id(arg.get("id"))
        and arg.get("what") in ("load", "render")
        and isinstance(arg.get("msg"), str)
    ):
        mark(host, arg["id"], arg["what"], arg["msg"])


def info(host, m):
    pid = m["id"]
    return {
        "commit": host.installed(pid)[:7],
        "nosource": host.source(m)[1],
        "pending": host.pending(pid),
        "held": host.held(pid),
        "compat": host.compat(m),
        "fail": host.FAILS.get(pid),
        "stuck": bool(host.supervisor and host.supervisor.stuck(pid)),
    }


async def reload_one(host, pid):
    m = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if not m:
        return {"error": "unknown plugin"}
    host.FAILS.pop(pid, None)
    await host.reload(pid)
    await host.page_reload(pid)
    return {"ok": True}


async def offer_repair(host, name):
    """The window needs this part to update Framey, so the repair card does it instead."""
    card = host.use("fy_rescue")
    if name in host.UPDATE_PAGE and card:
        await host.show_card(card.partly([name]))


async def delegate(host, method, arg):
    name = OWNER[method]
    if name == "fy_dev" and not host.dev_on():
        return DEV_OFF.get(method) or {"error": "Developer mode is off", "code": "dev_off"}
    mod = host.use(name)
    if not mod:
        await offer_repair(host, name)
        return {"error": name + " unavailable"}
    if (
        method == "prefs_set"
        and isinstance(arg, dict)
        and any(k in PAGE_FORBIDDEN or str(k).startswith("dev.") for k in arg)
    ):
        return {
            "error": "That setting is changed in a file in ~/.config/framey, not from the page",
            "code": "not_allowed",
        }
    if name == "fy_diag":
        media = host.MODS.get("fy_media")
        host.media = media.get() if media else None
    r = await (host.upd().METHODS if name == "fy_updates" else mod.METHODS)[method](host, arg)
    if name == "fy_diag" and isinstance(r, dict) and "error" not in r:
        r["untrusted_clicks"] = host.CLICKS["untrusted"]
    if isinstance(r, dict) and "error" not in r:
        if name == "fy_state" and isinstance(r.get("prefs"), dict):
            r["prefs"] = host.overlay(r["prefs"])
            r["safe"] = r["prefs"]["safe"]
        await host.settled(method, arg)
    return r


async def resync(host):
    if not host.dev_on() and host.MODS.get("fy_dev"):
        host.MODS["fy_dev"].shutdown(host)
    host.sync_watches()


async def settled(host, method, arg):
    if method == "prefs_set" and isinstance(arg, dict) and "autocheck" in arg and host.upd():
        host.upd().arm_autocheck() if arg["autocheck"] is True else host.upd().disarm()
    if method in ("prefs_set", "target_add", "target_remove"):
        host.sync_watches()


async def core(host, method, arg):
    only_reads = method == "catalog_sources" and not arg
    changes = method in JOBS or method in LOCKED or method in EDIT or method in WAITING
    if changes and not only_reads:
        controller = getattr(host, "panel_controller", None)
        if controller is not None and controller.status().get("pending"):
            return BUSY
        host.LOCK = host.LOCK or asyncio.Lock()
        if host.LOCK.locked():
            return BUSY
        lock = host.LOCK
        if method in WAITING:
            lock = host.UPDATING = host.UPDATING or asyncio.Lock()
            if lock.locked():
                return BUSY
        async with lock:
            return await run(host, method, arg)
    return await run(host, method, arg)


async def toggle(host, arg):
    if isinstance(arg, dict) and "place" in arg:
        # Not a press: the button says that Steam's bar has no place for it.
        return await host.no_place(arg["place"]) if host.use("fy_way_in") else None
    t = host.mono()
    if len(host.TOGGLES) == 5 and t - host.TOGGLES[0] < 1:
        return None
    host.TOGGLES.append(t)
    if isinstance(arg, dict) and "anchor_x" in arg:
        return await host.launcher(arg["anchor_x"])
    sender = host.ui_sender()
    if sender:
        await sender("Runtime.evaluate", expression="Framey.toggle()")
    return None


async def show_panel(host, arg):
    a = arg if isinstance(arg, dict) else {"open": arg is True}
    if type(a.get("untrusted_clicks")) is int:
        host.CLICKS["untrusted"] = a["untrusted_clicks"]
    await host.panel(a.get("open") is True)


async def list_plugins(host, _):
    off, rows = host.settings()["disabled"], []
    for m in host.manifests():
        row = {**m, "enabled": m["id"] not in off}
        if host.decky_managed(m):
            allowed = host.runtime_allows(m)
            row["decky_runtime_available"] = allowed
            row["decky_runtime_reason"] = "" if allowed else DECKY_OFF
        folder = host.PLUGINS / m["id"]
        row["has_page"], row["linked"] = (folder / "main.js").is_file(), folder.is_symlink()
        rows.append({**row, **info(host, m)})
    return rows


async def loader_info(host, _):
    return {"commit": host.loader_sha()[:7], "kept": host.sib(".bak").is_dir()}


async def store_list(host, _):
    return host.catalog()


async def asset(host, _):
    return {"ok": True}


async def status(host, _):
    return {"settings_state": host.settings_state()}


async def settings_repair(host, _):
    st = host.use("fy_state")
    if not st:
        return {"ok": False, "error": "settings module unavailable"}
    r = st.repair(host.CONF)
    if r["ok"]:
        await host.reload()
    return r


def plugin_text(host, pid):
    """The part that keeps a plugin's words and log, or why it cannot be used."""
    st = host.use("fy_store")
    if not st:
        return None, {"error": "fy_store unavailable"}
    if not (host.ok_id(pid) and host.manifest(host.PLUGINS / pid)):
        return None, {"error": "unknown plugin"}
    return st, None


async def locale(host, arg):
    a = arg if isinstance(arg, dict) else {}
    st, bad = plugin_text(host, a.get("id"))
    return bad or {"strings": st.read_locale(host.PLUGINS / a["id"], a.get("lang"))}


async def plugin_log(host, arg):
    a = arg if isinstance(arg, dict) else {}
    pid = a.get("pid")
    st, bad = plugin_text(host, pid)
    if bad:
        return bad
    if pid not in host.LOGS:
        host.LOGS[pid] = st.Log(pid, host.dirs(pid).logs)
    known = a.get("level") in ("debug", "info", "warning", "error")
    getattr(host.LOGS[pid], a["level"] if known else "info")(str(a.get("msg"))[:2048])
    return None


async def switch(host, method, pid):
    if not host.ok_id(pid) or (method == "disable" and not host.manifest(host.PLUGINS / pid)):
        return {"error": "unknown plugin"}
    s = host.settings()
    off = set(s["disabled"])
    off.discard(pid) if method == "enable" else off.add(pid)
    s["disabled"] = sorted(off)
    host.save(s)
    host.FAILS.pop(pid, None)
    await host.reload(pid, method)
    return {"ok": True}


async def enable(host, pid):
    return await switch(host, "enable", pid)


async def disable(host, pid):
    return await switch(host, "disable", pid)


async def uninstall(host, arg):
    return await host.uninstall(arg)


async def install(host, arg):
    return await host.install(arg)


async def add(host, arg):
    return await host.add_from_store(arg)


async def reload_all(host, _):
    host.FAILS.clear()
    await host.reload(None, "reload")
    await resync(host)
    return {"ok": True}


HERE = {
    "toggle": toggle,
    "panel": show_panel,
    "fail": report,
    "reload_one": reload_one,
    "list": list_plugins,
    "loader": loader_info,
    "store": store_list,
    "asset": asset,
    "status": status,
    "settings_repair": settings_repair,
    "locale": locale,
    "log": plugin_log,
    "enable": enable,
    "disable": disable,
    "uninstall": uninstall,
    "install": install,
    "add": add,
    "reload": reload_all,
}


async def run(host, method, arg):
    if method in JOBS:
        return await getattr(host, JOBS[method])(arg)
    if method in OWNER:
        return await delegate(host, method, arg)
    if method in HERE:
        return await HERE[method](host, arg)
    return {"error": "unknown"}
