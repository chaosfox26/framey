"""The plugin update buttons: check, update, keep, retry the protected step, restore."""

import asyncio
import random

NO_PROTECTED = {"error": "fy_protected unavailable"}
NO_UPDATES = {"error": "fy_updates unavailable"}


def rand():
    return random.random()


async def mark_current(host, pid, latest):
    if host.upd():
        await host.upd().record_checked({pid: {"state": "current", "latest": latest}})


def explained(host, e):
    """The words Update uses for the same problem, or this file's own if that part is missing."""
    words = host.use("fy_update_words")
    return words.explain(e)[0] if words else host.why(e)


def probe(host, m, g):
    try:
        found = host.upd().releases.newest(m, g)
    except Exception as e:
        return {"state": "error", "msg": explained(host, e)}
    return {**found, "known": bool(host.installed(m["id"]))}


def rel_probe(host, m, g):
    try:
        rel = host.release(g[0], g[1])
        tag = rel["tag"]
    except Exception as e:
        return {"state": "error", "msg": explained(host, e)}
    new = host.vkey(tag)
    if not new:
        return {"state": "error", "msg": "unrecognised release tag " + tag}
    have = host.version_of(m)
    r = {
        "state": "update" if not have or host.version_of({"version": tag}) > have else "current",
        "latest": tag,
        "known": True,
    }
    return {**r, "notes": rel["notes"]} if r["state"] == "update" else r


def look(host, m):
    g, msg = host.source(m)
    if not g:
        return {"state": "none", "msg": msg}
    if host.priv(m):
        return rel_probe(host, m, g)
    return probe(host, m, g) if host.upd() else {"state": "error", "msg": NO_UPDATES["error"]}


def update_event(method, arg, out):
    pid = arg.get("id") if isinstance(arg, dict) else arg
    pid = pid if isinstance(pid, str) else None
    rows = (
        out["results"]
        if isinstance(out.get("results"), list)
        else [
            {
                "id": pid,
                "state": "failed"
                if out.get("error")
                else ("current" if out.get("current") else "ok"),
                "to": out.get("version", ""),
                **({"error": out["error"]} if out.get("error") else {}),
            }
        ]
    )
    return {
        "method": method,
        "id": pid,
        "ok": sum(r.get("state") == "ok" for r in rows if isinstance(r, dict)),
        "failed": sum(r.get("state") == "failed" for r in rows if isinstance(r, dict)),
        "results": rows,
    }


async def after_update(host, method, arg, out):
    if "ok" in out:
        pids = [arg.get("id") if isinstance(arg, dict) else arg]
        if isinstance(out.get("results"), list):
            rows = [r for r in out["results"] if isinstance(r, dict)]
            pids = [r.get("id") for r in rows if r.get("state") == "ok"]
        await host.pages_reload(pids)
    if not (out.get("confirm") or out.get("busy")):
        await host.notify_page("_core", "update_result", update_event(method, arg, out))


async def maint_run(host, m, plugins, background):
    try:
        out = await (m.background(host, plugins) if background else m.check_all(host, plugins))
        if out:
            await host.notify_page("_core", "maint", {"ids": sorted(out)[:64]})
    except Exception as e:
        host.log("maintenance check failed:", e)


def maint_spawn(host, background=False):
    m = host.use("fy_maint")
    ps = [x for x in host.manifests() if host.source(x)[0]] if m else []
    if ps:
        host.spawn(maint_run(host, m, ps, background))


async def do_check(host, _):
    ms = host.manifests()
    checked = await asyncio.to_thread(lambda: {m["id"]: look(host, m) for m in ms})
    if host.upd():
        await host.upd().record_checked(checked)
    maint_spawn(host)
    return {"checked": checked}


async def do_update(host, pid):
    m = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if not m:
        return {"error": "unknown plugin"}
    dest = host.real(pid)
    if not dest:
        return {
            "error": "the link must point to a real folder inside your home, outside the loader folder"
        }
    if host.pending(pid):
        return {"error": "finish or roll back the pending update first"}
    g, msg = host.source(m)
    if not g:
        return {"error": msg}
    p = host.priv(m)
    if p:
        mod = host.use("fy_protected")
        return await mod.update(host, pid, m, p, g, dest) if mod else NO_PROTECTED
    return await host.upd().update(pid) if host.upd() else NO_UPDATES


async def do_finish(host, pid):
    d = host.real(pid) if host.ok_id(pid) else None
    if not d or not d.with_name(".old-" + d.name).is_dir():
        return {"error": "no pending update"}
    if host.pending(pid):
        return {"pending": host.pending(pid)}
    try:
        host.discard(d.with_name(".old-" + d.name))
    except OSError as e:
        return {"error": str(e)}
    await host.reload(pid)
    return {"ok": pid}


async def do_retry(host, pid):
    if not (host.ok_id(pid) and host.pending(pid)):
        return {"error": "nothing is waiting for the protected step"}
    mod = host.use("fy_protected")
    return await mod.settle(host, pid, "update") if mod else NO_PROTECTED


async def do_rollback(host, pid):
    d = host.real(pid) if host.ok_id(pid) else None
    if not d or not (host.pending(pid) or host.held(pid)):
        return {"error": "nothing to roll back"}
    p = host.priv(host.manifest(host.PLUGINS / pid))
    try:
        _, _, oldmeta = host.restore_ready(d)
        oldv = oldmeta.get("version", "")
        if p and not host.version_of(oldmeta):
            raise OSError("previous protected copy has no valid version")
    except OSError as e:
        return {"error": "roll back failed: " + str(e)}
    cur = host.marker(p) if p else ""
    if p and cur != oldv:
        mod = host.use("fy_protected")
        if not mod:
            return NO_PROTECTED
        err = await asyncio.to_thread(mod.run_helper, host, p, "rollback")
        if err:
            return {"error": "Roll back stopped: " + err}
        if host.marker(p) != oldv:
            return {
                "error": "Roll back stopped: the protected part reports %s, expected %s; user files were kept"
                % (host.marker(p) or "nothing", oldv)
            }
    # A link, and what has a part of the system, never stayed at a version by itself.
    part = None if p or d.parent != host.PLUGINS else host.use("fy_version_back")
    before = part and part.version_of(host, pid)
    if part and (why := await part.before_rollback(host, pid)):
        return {"error": why}
    try:
        host.restore(d)
    except OSError as e:
        if part:
            await host.reload(pid)
        return {"error": "roll back failed: " + (str(e) or "error")}
    if part:
        part.stay_if_older(host, pid, before)
    admin = host.use("fy_admin")
    if admin:
        try:
            await admin.settle(host, pid)
        except Exception as e:
            host.log("plugin", pid, "its part with administrator rights did not go back:", e)
    await host.reload(pid)
    return {"ok": pid}
