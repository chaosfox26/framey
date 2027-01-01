"""Plugin workers: start, call, check and stop the program behind each plugin."""

import asyncio
from functools import partial

import fy_pkg

# What a plugin's own process loads of Framey. It would start without the last two, but a plugin that
# uses them would then fail and be blamed for that.
PROGRAM = ("fy_worker.py", "fy_proto.py", "fy_sdk.py", "fy_store.py")
FOR_1_0 = ("fy_old_worker.py", "fy_old_plugins.py")  # And these for a plugin made for Framey 1.0.
DAMAGED = "Framey itself is damaged, so this plugin cannot run. Repair Framey first."


def hostcall(host, module):
    """What a plugin worker may ask Framey for, answered by the part that owns it."""

    async def run(pid, arg):
        m = host.use(module)
        if not m:
            missing = RuntimeError(module + " unavailable")
            missing.code = "unavailable"
            raise missing
        return await m.hostcall(host, pid, arg)

    return run


def program_whole(host, meta):
    """Can Framey run this plugin's program? If not, none is started: its crash would count as the plugin's.
    Framey may have loaded some of these files long ago, so they are read, again after each change."""
    startup = host.use("fy_startup")
    if not startup:
        return True  # Nothing here can tell.
    names = PROGRAM + (FOR_1_0 if host.for_1_0(meta) else ())
    seen = host.program_seen = getattr(host, "program_seen", {})
    bad = []
    for name in names:
        now = host.use("fy_frontend").stamp(host, name)
        if name not in seen or seen[name][0] != now:
            seen[name] = now, startup.reads_whole(host, name)
            if not seen[name][1]:
                bad.append(name)
    if bad:
        host.spawn(startup.name_damaged(host, bad))
    return all(seen[name][1] for name in names)


def sup(host):
    m = host.use("fy_supervisor")
    if m and host.supervisor is None:
        host.hostcalls = {
            "fetch": hostcall(host, "fy_net"),
            "files": hostcall(host, "fy_files"),
            "resource": hostcall(host, "fy_media"),
            "steam_message": hostcall(host, "fy_steam_messages"),
            "headset": hostcall(host, "fy_headset"),
        }
        host.supervisor = m.Supervisor(host)
    return host.supervisor


async def own_files(host, pid):
    """Framey itself serves the files of a Decky plugin. When it cannot, the plugin's helper is asked, as before."""
    part = host.MODS.get("fy_decky_runtime")
    try:
        return await part.files(host, pid) if hasattr(part, "files") else None
    except Exception as problem:
        host.log("Framey does not serve the files of", pid, "itself:", problem)
        return None


def allowed(host, pid):
    """The plugin's manifest, or None without one. It fails when this plugin's program may not run now."""
    meta = host.manifest(host.plugin_dir(pid)) if host.ok_id(pid) else None
    if meta and not host.runtime_allows(meta):
        raise LookupError("backend not loaded")
    return meta


async def backend(host, pid, method, arg, taker=None):
    if method == "framey_streams" and allowed(host, pid) and (served := await own_files(host, pid)):
        return served

    def call(s, meta):
        return s.call(pid, method, arg, *([taker] if host.for_1_0(meta) else []))

    return await asked(host, pid, call)


async def run(host, pid, name, args, one):
    """A function of its backend.py, for as long as it takes. `one`: see fy_backend_run."""

    def call(s, _):
        if not s.runs:
            raise RuntimeError("fy_backend_run unavailable")
        return s.runs.run(pid, name, args, one)

    return await asked(host, pid, call)


async def asked(host, pid, call):
    """What `call(supervisor, manifest)` gives, if this plugin's program may run. Its card says when that failed."""
    meta = allowed(host, pid)
    s = sup(host)
    if not s:
        raise RuntimeError("fy_supervisor unavailable")
    if not program_whole(host, meta):
        raise RuntimeError(DAMAGED)
    try:
        r = await call(s, meta)
    except host.use("fy_supervisor").BackendError as e:
        if getattr(e, "of_function", False):
            raise  # The program itself is fine.
        if e.code == "no_backend":
            missing = LookupError("backend not loaded")
            missing.code = e.code
            raise missing from None
        host.mark(pid, "backend", e, e.stage)
        raise
    if host.FAILS.get(pid, {}).get("what") == "backend":
        del host.FAILS[pid]
    if early := host.use("fy_early"):
        early.used(host, pid)
    return r


async def backend_check(host, pid):
    meta = host.manifest(host.plugin_dir(pid)) if host.ok_id(pid) else None
    if meta and host.waits(meta):
        return ""  # It is off until the person has answered, so there is nothing to check.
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
    meta = host.manifest(host.plugin_dir(pid)) if host.ok_id(pid) else None
    if not meta or not host.decky_managed(meta):
        return None
    service = host.use("fy_decky_runtime")
    if not service or not service.allowed(host, meta):
        raise RuntimeError("Decky compatibility is unavailable")
    return service.worker_descriptor(host)


def backend_before(host, pid):
    """The words that go before the command that starts a plugin's program: () for nearly all."""
    meta = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    decky = bool(meta) and host.decky_managed(meta)
    if decky or fy_pkg.right(
        meta
    ):  # No other program can run with rights. A service of its own is apart from it.
        admin = host.use("fy_admin")
        if admin and (words := admin.before_start(host, pid)):
            return words
    if not decky:
        return ()
    try:
        return host.use("fy_decky_runtime").before_start(host, meta)
    except Exception:
        return ()  # The start itself asks for Decky support next, and says what is wrong with it.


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
    if rooms := host.use("fy_rooms"):
        await rooms.follow(host, only=rooms.DECKY)
    if early := host.use("fy_early"):
        early.want(host)


def load_backends(host, only=None):
    if host.safe() or host.unreadable():
        return
    for m in host.manifests():
        if only in (None, m["id"]):
            load_backend(host, m)


def load_backend(host, meta):
    """Make one plugin's program known, so that a call can start it. One that runs is left alone."""
    folder = host.plugin_dir(meta["id"])
    if host.may_load(meta) and (folder / "backend.py").exists() and sup(host):
        host.supervisor.register(meta["id"], folder, meta)


async def drop(host, only, done=()):
    """Take back what plugins put into Steam's pages, and the file links of all but `done`."""
    t = getattr(host, "targets", None)
    if t:
        await (t.remove_plugin(only) if only else t.remove_all())
        host.sync_watches()
    media = host.MODS.get("fy_media")
    if media:
        for pid in [only] if only else [m["id"] for m in host.manifests()]:
            if pid not in done:
                media.get().revoke_plugin(pid)


async def reload(host, only=None, reason="reload"):
    await _reload(host, only, reason)
    if only and reason in ("enable", "disable", "uninstall"):
        try:
            host.switched(only)
        except Exception as problem:  # What was asked for is done. The card in Steam turns plugins off this way too.
            host.log("Framey's window was not told:", type(problem).__name__)


async def _reload(host, only, reason):
    rooms = host.use("fy_rooms")
    if rooms:
        await rooms.leave(host, only)
    if reason in ("disable", "uninstall") and only:
        host.drop_tok(only)
        return await begin_again(host, only, reason)
    host.invalidate_callers(only)
    try:
        await begin_again(host, only, reason)
    finally:
        if only:
            host.renew_caller(only)


async def begin_again(host, only, reason):
    """The part of a reload after the old callers were refused: ends the programs and loads them anew."""
    rooms = host.use("fy_rooms")
    if rooms:
        # Its files may be new, and then nobody has said yes to them.
        try:
            await rooms.look_again(host, only)
        except Exception as problem:  # Then whatever is new waits.
            host.log("plugins could not be looked at:", type(problem).__name__)
    ids = [k for k in host.supervisor.status() if only in (None, k)] if host.supervisor else []

    def clean(pid):
        if works := getattr(host, "works", None):
            works.forget(pid)
        store, media = host.use("fy_store"), host.MODS.get("fy_media")
        if store:
            store.clean_tmp(host.dirs(pid).runtime)
        if media:
            media.get().revoke_plugin(pid)  # now, because later links belong to the new program

    async def end(pid):
        # In one step: a page that calls in between would start the old program again.
        if reason == "update" or not host.supervisor.let_go(pid, reason):
            await host.supervisor.stop(pid, reason)
            host.supervisor.forget(pid)
        clean(pid)

    def again(pid):
        clean(pid)
        folder = host.PLUGINS / pid
        meta = host.manifest(folder) if (folder / "backend.py").exists() else None
        if meta:
            load_backend(host, meta)

    if only:  # nothing starts before this is done: an update may still have settings to move
        for pid in ids:
            await end(pid)
    else:  # no plugin waits for a slower one
        slow = [k for k in ids if not host.supervisor.let_go(k, reason)]
        for k in set(ids) - set(slow):
            again(k)
        await asyncio.gather(*(host.supervisor.renew(k, reason, partial(again, k)) for k in slow))
    await drop(host, only, ids)
    load_backends(host, only)
    if rooms:
        await rooms.follow(host, only)
    if early := host.use("fy_early"):
        early.want(host, only)
