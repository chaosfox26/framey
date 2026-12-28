"""Plugin workers: start, call, check and stop the program behind each plugin."""

import asyncio


def hostcall(host, module):
    """What a plugin worker may ask Framey for, answered by the part that owns it."""

    async def run(pid, arg):
        m = host.use(module)
        if not m:
            raise RuntimeError(module + " unavailable")
        return await m.hostcall(host, pid, arg)

    return run


def sup(host):
    m = host.use("fy_supervisor")
    if m and host.supervisor is None:
        host.hostcalls = {
            "fetch": hostcall(host, "fy_net"),
            "files": hostcall(host, "fy_files"),
            "resource": hostcall(host, "fy_media"),
        }
        host.supervisor = m.Supervisor(host)
    return host.supervisor


async def backend(host, pid, method, arg):
    meta = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if meta and not host.runtime_allows(meta):
        raise LookupError("backend not loaded")
    s = sup(host)
    if not s:
        raise RuntimeError("fy_supervisor unavailable")
    try:
        r = await s.call(pid, method, arg)
    except host.use("fy_supervisor").BackendError as e:
        if e.code == "no_backend":
            missing = LookupError("backend not loaded")
            missing.code = e.code
            raise missing from None
        host.mark(pid, "backend", e, e.stage)
        raise
    if host.FAILS.get(pid, {}).get("what") == "backend":
        del host.FAILS[pid]
    return r


async def backend_check(host, pid):
    meta = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if meta and not host.runtime_allows(meta):
        return "Decky compatibility is unavailable"
    if not (host.supervisor and pid in host.supervisor.status()):
        return ""
    try:
        await host.supervisor.call(pid, "__ping__", None)
    except host.use("fy_supervisor").BackendError as e:
        return e.message if e.stage or e.code in ("failed", "start", "spawn", "exit") else ""
    except Exception:
        return ""
    return ""


def backend_runtime(host, pid):
    meta = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if not meta or not host.decky_managed(meta):
        return None
    service = host.use("fy_decky_runtime")
    if not service or not service.allowed(host, meta):
        raise RuntimeError("Decky compatibility is unavailable")
    return service.worker_descriptor(host)


async def decky_runtime_stop(host):
    ids = [m["id"] for m in host.manifests() if host.decky_managed(m)]
    for pid in ids:
        host.drop_tok(pid)
    service = host.use("fy_decky_runtime")
    state = service.status(host) if service else {"enabled": False}

    async def stop_worker(pid):
        await host.supervisor.stop(pid, "disable")
        host.supervisor.forget(pid)

    invalidation = (
        "function(s,ids){if(this.optionalRuntime)this.optionalRuntime.invalidate(s);"
        "for(const id of ids)this.dispose(id);return true}"
    )
    cleanup = [refresh_decky_surfaces(host, invalidation, [state, ids], reload=True)]
    if host.supervisor:
        cleanup.extend(stop_worker(pid) for pid in ids)
    cleanup.extend(drop(host, pid) for pid in ids)
    outcomes = await asyncio.gather(*cleanup, return_exceptions=True)
    for outcome in outcomes:
        if isinstance(outcome, BaseException):
            raise outcome


async def refresh_decky_surfaces(host, function, args, reload=False):
    """Tell open panels. Tokens are already retired here, so a silent one cannot block the switch."""

    async def refresh(name, sender):
        try:
            if await asyncio.wait_for(sender.query(function, args), 2) is True:
                return
            why = "not acknowledged"
        except Exception as e:
            why = str(e) or type(e).__name__
        if host.LIVE.get(name) is sender and sender.core:
            host.log(name, "did not take the Decky runtime state:", why)
            if reload:
                sender.close()

    await asyncio.gather(
        *(
            refresh(name, sender)
            for name, sender in tuple(host.LIVE.items())
            if getattr(sender, "ui", False) and getattr(sender, "core", None)
        )
    )


async def decky_runtime_start(host):
    service = host.use("fy_decky_runtime")
    if not service:
        return
    state = service.status(host)
    await refresh_decky_surfaces(
        host,
        "function(s){if(this.optionalRuntime)this.optionalRuntime.invalidate(s);return true}",
        [state],
    )
    for meta in host.manifests():
        pid = meta["id"]
        if not (host.decky_managed(meta) and host.may_load(meta)):
            continue
        try:
            load_backends(host, pid)
            if (host.PLUGINS / pid / "main.js").exists():
                await host.load_plugin(*host.plugin_args(meta), pid=pid)
        except Exception as e:
            host.log("decky plugin", pid, "failed:", e)
            host.mark(pid, "load", e)


def load_backends(host, only=None):
    if host.safe() or host.unreadable():
        return
    for m in host.manifests():
        if (
            only in (None, m["id"])
            and host.may_load(m)
            and (host.PLUGINS / m["id"] / "backend.py").exists()
            and sup(host)
        ):
            host.supervisor.register(m["id"], host.PLUGINS / m["id"], m)


async def drop(host, only):
    t = getattr(host, "targets", None)
    if t:
        await (t.remove_plugin(only) if only else t.remove_all())
        host.sync_watches()
    media = host.MODS.get("fy_media")
    if media:
        for pid in [only] if only else [m["id"] for m in host.manifests()]:
            media.get().revoke_plugin(pid)


async def reload(host, only=None, reason="reload"):
    if reason in ("disable", "uninstall") and only:
        host.drop_tok(only)
    else:
        host.invalidate_callers(only)
    if host.supervisor:
        store = host.use("fy_store")

        async def end(pid):
            # In one step: a page that calls in between would start the old program again.
            await host.supervisor.stop(pid, reason)
            host.supervisor.forget(pid)
            if store:
                store.clean_tmp(host.dirs(pid).runtime)

        ids = [k for k in host.supervisor.status() if only in (None, k)]
        await asyncio.gather(*(end(k) for k in ids))
    await drop(host, only)
    load_backends(host, only)
