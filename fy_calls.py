"""Page requests: which part answers each method, one change at a time."""

import asyncio
import contextlib
import json
import os
import time

import fy_plugins

EDIT = ("install", "add", "enable", "disable", "uninstall", "reload", "settings_repair")
UPDATED = ("update", "rollback", "retry", "ver_install", "repair", "batch_apply")
RELOAD = EDIT + (
    "finish",
    "catalog_install",
    "catalog_import",
    "file_install",
    "versions_take",
    "versions_back",
    "dev_mode",
    "own_ready",
    "language_set",
)

PAGE_FORBIDDEN = ("file_roots", "safe", "channel")

TURN_WAIT = 20.0  # Seconds a press waits for the window or another change. The page waits for longer than that.
RESTART_WAIT = (
    60.0  # Seconds after which a restart that did not happen no longer holds anything up.
)
BUSY = {"busy": True, "error": "Busy: another check or update is running"}
RESTARTING = {
    "busy": True,
    "error": "Framey is restarting, so nothing was changed. Try again in a few seconds.",
}
OWNER = {}
for _mod, _names in (
    ("fy_state", "state_get mod_order mod_sort mod_hide mod_quiet mod_freeze prefs_set"),
    ("fy_plugin_names", "mod_name"),
    ("fy_versions", "versions_list versions_take versions_back"),
    ("fy_early", "mod_background"),
    (
        "fy_updates",
        "ver_list ver_install repair notes batch_plan batch_apply loader_check badge autocheck_status companion_fetch",
    ),
    ("fy_try_build", "build_look build_try"),
    ("fy_inside", "inside_look inside_set"),
    ("fy_inspector", "inspect_look inspect_set"),
    ("fy_targets", "target_add target_remove"),
    ("fy_net", "fetch"),
    ("fy_download", "download_answer download_stop"),
    ("fy_work", "work work_stop"),
    ("fy_files", "files_list"),
    ("fy_picked", "files_own files_read files_write files_kept files_drop"),
    ("fy_choose", "files_choose choose_look choose_take choose_leave"),
    ("fy_media", "resource"),
    ("fy_pictures", "picture decky_icon"),
    ("fy_dev", "dev_set dev_status devtools_info"),
    ("fy_diag", "diag"),
    ("fy_guest", "try_cards try_start try_stop try_alive"),
    ("fy_switches", "dev_mode start_plain"),
    ("fy_remote", "remote_state remote_on remote_seen"),
    ("fy_admin_window", "admin_on admin_off admin_state"),
    ("fy_language", "language_list language_set"),
    (
        "fy_own",
        "own_make own_list own_start own_fresh own_watch own_log own_line own_ready own_guide own_remove",
    ),
    ("fy_logs", "log_list log_read"),
    ("fy_report", "report_draft report_link report_open"),
    ("fy_browser", "open_url"),
    ("fy_steam", "steam_read"),
    ("fy_steam_places", "steam_open"),
    ("fy_steam_messages", "steam_notify"),
    ("fy_steam_news", "steam_news"),
    ("fy_headset", "headset_state headset_listen headset_heard headset_play"),
    (
        "fy_decky_runtime",
        "decky_code_issue decky_code_touch decky_code_revoke decky_room decky_scripts "
        "decky_runtime_frontend decky_runtime_status decky_runtime_enable decky_runtime_remove decky_runtime_update",
    ),
    ("fy_panel", "panel_status panel_mode panel_launch"),
    ("fy_reopen", "window_page"),
    ("fy_maint", "maint_get maint_refresh maint_prefs"),
    (
        "fy_catalog",
        "catalog_list catalog_details catalog_install catalog_sources catalog_assess catalog_import "
        "catalog_job catalog_cancel",
    ),
    ("fy_update_news", "update_news"),
    ("fy_file_install", "file_places file_look link_look file_install"),
    (
        "fy_home_ask",
        "home_ask home_search home_look home_answer home_list home_forget home_state",
    ),
):
    OWNER.update(dict.fromkeys(_names.split(), _mod))
LOCKED = frozenset(
    (
        "panel_mode",
        "panel_launch",
        "catalog_sources",
        "dev_mode",
        "start_plain",
        "own_make",
        "own_ready",
        "own_remove",
        "remote_on",
        "language_set",
        "admin_off",
    )
)
# These wait for the internet first, one of them at a time. They hold the lock for changing
# plugins only while they change files: see fy_update_base.changing.
WAITING = frozenset(
    (
        "check",
        "loader_check",
        "update",
        "ver_install",
        "repair",
        "batch_apply",
        "companion_fetch",
        "build_try",
        "admin_on",
        "versions_take",
        "versions_back",
    )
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
# Without these the window opens, but its own Update button cannot be reached.
UPDATE_PAGE = ("fy_state", "fy_updates")
REPAIR = "Framey cannot open. Press Repair Framey on the card in Steam."
NO_REASON = "render failed"  # What fy-shell.js says of a page that did not open.
NO_CARD = "Framey cannot open. Repair it with the Framey App."
AGAIN = "Framey could not open. Press again in a moment."
SOMEBODY = "It was turned on or off in Framey meanwhile, and that counts."
DECKY_OFF = "Enable Decky compatibility in Settings; legacy imports may need refreshing"


def page_place(host, details):
    part = host.use("fy_place")
    return part.of_page(details) if part else None


def mark(host, pid, what, msg, stage=None, place=None):
    """Remember why a plugin failed. place is the file and line in it, if that is known."""
    part = host.use("fy_place") if what == "backend" else None
    if part:
        place = part.of_program(msg, getattr(msg, "trace", None), host.plugin_dir(pid))
    host.FAILS[pid] = {
        "what": what,
        "msg": str(msg)[:300],
        "at": time.time(),
        **({"stage": stage} if stage else {}),
        **(place or {}),
    }
    if host.guest(pid):  # Its page is on the screen now, and says so there.
        news = {"id": pid, "msg": str(msg)[:300], **(place or {})}
        host.spawn(host.notify_page("_core", "guest", news))


async def report(host, arg):
    if (
        isinstance(arg, dict)
        and host.ok_id(arg.get("id"))
        and arg.get("what") in ("load", "render")
        and isinstance(arg.get("msg"), str)
    ):
        pid, words = arg["id"], " ".join(arg["msg"][:300].split())
        known = host.FAILS.get(pid, {}).get("what")
        if not words:  # Its page was opened again, and well.
            if known == "render":
                del host.FAILS[pid]
            return
        if words == NO_REASON and known == "render":
            return  # The page itself has already said why.
        if known != "backend":  # Otherwise its Python part ended first, and that is the reason.
            mark(host, pid, arg["what"], words)
        host.log("The page of", pid, "stopped working:", words)


def kept(host, pid):
    """The other version that lies here, for "Go back". Without that part one can still open the page of versions."""
    part = host.use("fy_version_back") if host.held(pid) else None
    return part.kept(host, pid) if part else None


def aside(host, pid):
    """The folder of settings from another version that nothing brings back by itself, or ""."""
    part = host.use("fy_version_settings")
    return part.aside(host, pid) if part else ""


def info(host, m):
    pid = m["id"]
    messages = host.MODS.get("fy_steam_messages")  # Not loaded: no plugin has sent one yet.
    box = host.MODS.get("fy_message_box")  # The same, or none is kept from before.
    picked = os.path.lexists(host.CONF.parent / "picked.json") and host.use("fy_picked")
    return {
        "messages": bool(messages and messages.asked(host, pid) or box and box.has_any(host, pid)),
        "picked": bool(picked and picked.has_any(host, pid)),
        "commit": host.installed(pid)[:7],
        "nosource": host.source(m)[1],
        "pending": host.pending(pid),
        "held": host.held(pid),
        "kept": kept(host, pid),
        "own_way": host._link(host.PLUGINS / pid) or bool(host.priv(m)),  # See fy_version_back.
        "aside": aside(host, pid),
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
    if name in UPDATE_PAGE and card:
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
    if not host.dev_on() and host.MODS.get("fy_inside"):
        await host.MODS["fy_inside"].end(host)
    if not host.dev_on() and host.MODS.get("fy_inspector"):
        host.MODS["fy_inspector"].end(host)
    host.sync_watches()


async def settled(host, method, arg):
    if method == "prefs_set" and isinstance(arg, dict) and "autocheck" in arg and host.upd():
        if arg["autocheck"] is True:
            host.upd().arm_autocheck()
        else:
            host.upd().disarm()
            await host.upd().record.forget()
    supervisor = getattr(host, "supervisor", None)
    if method == "prefs_set" and "workers_max" in arg and supervisor:
        supervisor.room_changed()
    if method in ("prefs_set", "target_add", "target_remove"):
        host.sync_watches()


@contextlib.asynccontextmanager
async def my_turn(host):
    """Hold the lock for changing plugins while Framey's window stands still. Gives None, or why it is not to be.

    A press on a switch right after the window has opened, or while something is installed, must not be lost. Presses
    wait in a line, so the last one also has the last word.
    """
    host.LOCK = host.LOCK or asyncio.Lock()
    end = asyncio.get_running_loop().time() + TURN_WAIT
    try:
        await asyncio.wait_for(host.LOCK.acquire(), TURN_WAIT)
    except asyncio.TimeoutError:
        yield BUSY
        return
    try:
        yield {None: None, "restarting": RESTARTING, "moving": BUSY}[await window_still(host, end)]
    finally:
        host.LOCK.release()


async def window_still(host, end=None):
    """Wait while Framey's window opens or moves, for TURN_WAIT seconds if no end is given.

    Gives None once plugins may change, "moving" when the time is up, or "restarting" at once. Whoever waits here
    holds the lock for changing plugins, so the window must never need that lock.
    """
    clock = asyncio.get_running_loop().time
    end = clock() + TURN_WAIT if end is None else end
    controller = getattr(host, "panel_controller", None)
    while not restarting(host):
        if controller is None or not controller.status().get("pending"):
            return None
        if clock() >= end:
            return "moving"
        await asyncio.sleep(0.05)
    return "restarting"


def restarting(host):
    """Is Framey about to restart? What begins now would be cut off in the middle."""
    began = getattr(host, "RESTART_AT", None)
    return began is not None and host.mono() - began < RESTART_WAIT


async def before_restart(host):
    """The page gets its answer first, and a change that still runs may finish. No new one begins."""
    await asyncio.sleep(1)
    if host.LOCK is not None:
        try:
            await asyncio.wait_for(host.LOCK.acquire(), TURN_WAIT)
            host.LOCK.release()
        except asyncio.TimeoutError:
            pass
    reopen = host.use("fy_reopen")
    if reopen:
        await reopen.before_restart(host)


async def core(host, method, arg):
    only_reads = method == "catalog_sources" and not arg
    changes = method in JOBS or method in LOCKED or method in EDIT or method in WAITING
    if not changes or only_reads:
        return await run(host, method, arg)
    waits = method in WAITING
    if waits and host.UPDATING and host.UPDATING.locked():
        return BUSY
    async with my_turn(host) as refused:
        if refused or not waits:
            return refused or await change(host, method, arg)
    host.UPDATING = host.UPDATING or asyncio.Lock()
    if host.UPDATING.locked():
        return BUSY
    async with host.UPDATING:
        return await change(host, method, arg)


async def change(host, method, arg):
    out = await run(host, method, arg)
    if isinstance(out, dict) and out.get("restart"):
        host.RESTART_AT = host.mono()
    return out


async def toggle(host, arg):
    if isinstance(arg, dict) and "message" in arg:
        # A press on a plugin's message in Steam, not on the button.
        box = host.use("fy_message_box")
        return box.pressed(host, arg) if box else None
    if isinstance(arg, dict) and "place" in arg:
        # Not a press: the button says that Steam's bar has no place for it.
        return await host.no_place(arg["place"]) if host.use("fy_way_in") else None
    t = host.mono()
    if len(host.TOGGLES) == 5 and t - host.TOGGLES[0] < 1:
        return None
    host.TOGGLES.append(t)
    if (
        isinstance(arg, dict) and "again" in arg
    ):  # No press: Framey has restarted, and its window was open.
        reopen = host.use("fy_reopen")
        if not reopen:
            return None
        return await reopen.again(host, press, arg.get("anchor_x"), arg.get("page"))
    if isinstance(arg, dict) and "anchor_x" in arg:
        doubt = host.use("fy_doubt")
        try:
            if doubt:
                doubt.pressed(host, arg.get("made"))
        except Exception as e:  # This part only helps. Framey opens without it.
            host.log("presses are not counted:", str(e) or type(e).__name__)
        return await press(host, arg["anchor_x"])
    sender = host.ui_sender()
    if sender:
        await sender("Runtime.evaluate", expression="Framey.toggle()")
    return None


async def bring_card_back(host):
    """Also after "Later", which was the answer before this press. True if the card can be drawn."""
    await host.send("main", "delete window.FYRescueLater")
    return await host.draw_card()


async def press(host, anchor_x, **how):
    """Open Framey, or say at the button why not. The button waits for no answer, so an error is lost. `how`: as
    toggle_launcher in fy_panel.py has it."""
    try:
        if host.use("fy_way_in"):
            return await host.launcher(anchor_x, **how)
        return await host.use("fy_panel").get(host).toggle_launcher(anchor_x, **how)
    except Exception as e:
        host.log("a press could not open Framey:", str(e) or type(e).__name__)
    words = NO_CARD if host.CARD else AGAIN
    if host.CARD:  # Steam's main page may be gone or stuck. The button must speak all the same.
        try:
            if await asyncio.wait_for(bring_card_back(host), 2):
                words = REPAIR
        except Exception as e:
            host.log("repair card:", str(e) or type(e).__name__)
    await host.send(
        "bar", "window.FYBar&&FYBar.say&&FYBar.say(%s)" % json.dumps(host.spoken(words))
    )
    return {"error": words}


async def show_panel(host, arg):
    a = arg if isinstance(arg, dict) else {"open": arg is True}
    if type(a.get("untrusted_clicks")) is int:
        host.CLICKS["untrusted"] = a["untrusted_clicks"]
    await host.panel(a.get("open") is True)


async def closed(host, ids):
    """Which of these plugins, all from Framey's own list, that list calls closed. Nobody is asked."""
    catalog = host.use("fy_catalog") if ids else None  # Not even loaded without such a plugin.
    try:
        return ids & await catalog.closed_here(host) if catalog else set()
    except Exception as e:  # An extra: the page is there without it.
        host.log("closed projects cannot be shown:", str(e) or type(e).__name__)
        return set()


async def list_plugins(host, _):
    off, rows, ours = host.settings()["disabled"], [], set()
    # Each may be broken. Then the rows say less, and the list is still there.
    pictures, receipts = host.use("fy_pictures"), host.use("fy_receipts")
    rights, early = host.use("fy_admin_window"), host.use("fy_early")
    rooms, startup, metas = host.use("fy_rooms"), host.use("fy_startup"), host.manifests()
    way_out = host.use("fy_way_out")
    if shown := getattr(host, "shown", None):
        shown.look()  # A window that was just opened knows nothing of what goes on.
    if startup:
        await startup.wake_decky(host, metas)
    renamed = fy_plugins.own_names(host, metas)
    for m in metas:
        row = {**fy_plugins.list_row(host, m, renamed), "enabled": m["id"] not in off}
        waits = host.waits(m)  # For the person's yes. Until then it is off.
        if rooms and (host.decky_managed(m) or "steam" in m):
            if waits and row["enabled"]:
                # Off by itself, not by the person. So the window says why.
                row["question"] = rooms.why_waiting(host, m["id"])
            row["enabled"] = row["enabled"] and not waits
            row["left"] = "" if row["enabled"] else rooms.may_have_left(host, m["id"])
            if row["enabled"] and m["id"] in rooms.hearing(host):
                row["background"] = (
                    True  # It runs inside Steam, so it goes on while Framey's window is closed.
                )
                row["in_steam"] = rooms.changes(host, m["id"])
            # Also while it is off: a yes can be taken back at any time.
            if own := rooms.scripts(host, m["id"]):
                row["scripts"] = own
        row["broke"] = way_out.why_off(host, m["id"]) if way_out and not row["enabled"] else ""
        if host.decky_managed(m):
            row["judged"] = await rooms.judged(host, m) if rooms else ""
            allowed = waits or host.runtime_allows(m)
            row["decky_runtime_available"] = allowed
            row["decky_runtime_reason"] = "" if allowed else DECKY_OFF
            if pictures and (icon := pictures.drawn(host, m)):
                row["icon"] = icon
        if early and row["enabled"] and (works := early.works(host, m)):
            row["works"] = works  # May it work in the background, and what that takes.
            if late := early.why(host, m):
                row["late"] = late
        # Said by Framey, whatever the plugin writes about itself.
        row["administrator"] = rights.card(host, m["id"]) if rights else None
        origin = receipts and receipts.read_receipt(host.PLUGINS / m["id"])
        row["supported"] = bool(origin and origin["supported"])
        if origin and "url" not in origin["list"]:
            ours.add(m["id"])
        folder = host.PLUGINS / m["id"]
        row["has_page"], row["linked"] = (folder / "main.js").is_file(), folder.is_symlink()
        row["page"] = host.page_state(m["id"])
        row["has_backend"] = (folder / "backend.py").is_file()
        rows.append({**row, **info(host, m)})
    gone = await closed(host, ours)
    for row in rows:
        row["archived"] = row["id"] in gone
    return rows


async def loader_info(host, _):
    now, part = {"commit": host.loader_sha()[:7], "kept": host.sib(".bak").is_dir()}, host.first()
    tries = host.use("fy_try_build")
    build = tries.trying(host) if tries else None
    return {
        **now,
        **({"first": part.VERSION} if part else {}),
        **({"trying": build} if build else {}),
    }


async def store_list(host, _):
    return host.catalog()


async def asset(host, arg):
    name = arg.get("name") if isinstance(arg, dict) else None
    if isinstance(name, str):
        await host.send_family(name)
    return {"ok": True}


async def status(host, _):
    part = host.use("fy_setup")
    wrong = part.wrong(host) if part else []
    rights = host.use("fy_admin_window")
    if rights:
        host.spawn(rights.go_on(host))
    return {
        "settings_state": host.settings_state(),
        **({"setup": wrong} if wrong else {}),
    }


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
    if not (host.ok_id(pid) and host.manifest(host.plugin_dir(pid))):
        return None, {"error": "unknown plugin"}
    return st, None


async def locale(host, arg):
    a = arg if isinstance(arg, dict) else {}
    st, bad = plugin_text(host, a.get("id"))
    return bad or {"strings": st.read_locale(host.plugin_dir(a["id"]), a.get("lang"))}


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


async def switch(host, method, pid, card=False):
    """card: not a person's press but that of fy_card_update, which has a note about each plugin that it turns off and on.
    A person's press takes the note away, so theirs is the last word."""
    if not host.ok_id(pid) or (method == "disable" and not host.manifest(host.PLUGINS / pid)):
        return {"error": "unknown plugin"}
    rooms = host.use("fy_rooms") if method == "disable" else None
    if rooms:
        await rooms.leave(host, pid)  # While it is still on, so that it can save something.
    s = host.settings()
    notes = s.get("card_update")
    notes = notes if isinstance(notes, dict) else {}
    if card and pid not in notes:
        return {"error": SOMEBODY}
    if not card:
        notes.pop(pid, None)
    off = set(s["disabled"])
    off.discard(pid) if method == "enable" else off.add(pid)
    s["disabled"] = sorted(off)
    host.save(s)
    host.FAILS.pop(pid, None)
    await host.reload(pid, method)
    # An older version that came back while the plugin was off starts now for the first time.
    came_back = method == "enable" and (host.PLUGINS / pid / ".framey-settings").is_dir()
    if came_back and (part := host.use("fy_version_back")):
        await part.first_start(host, pid)
    rights = host.use("fy_admin_window")
    wrong = await rights.followed(host, pid, method == "enable") if rights else ""
    return {"error": wrong} if wrong else {"ok": True}


async def enable(host, arg):
    """Turn a plugin on. One that works inside Steam has a question first ("ask"), and stays off until the answer, which comes
    as {"id", "yes"}. A page that knows no questions shows "error"."""
    a = arg if isinstance(arg, dict) else {"id": arg}
    pid = a.get("id")
    meta = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if meta and (rooms := host.use("fy_rooms")):
        ask = await rooms.question(host, meta, a.get("yes"))
        if ask and "error" in ask:
            return ask
        if ask:
            return {"error": ask["elsewhere"], "ask": ask}
    return await switch(host, "enable", pid, a.get("card") is True)


async def disable(host, arg):
    a = arg if isinstance(arg, dict) else {"id": arg}
    return await switch(host, "disable", a.get("id"), a.get("card") is True)


async def note_read(host, note):
    return await host.note_read(note)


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
    "note_read": note_read,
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
