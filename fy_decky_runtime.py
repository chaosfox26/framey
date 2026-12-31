"""The service's front door to the independently installed Decky runtime.

No optional imports, downloads, executable package loads or state writes occur
on module import/status. fy_decky_rules judges what is on disk. fy_decky_manager
switches the runtime on and off, and is loaded only when it is needed.
"""

import asyncio
import re
import weakref

import fy_decky_rules as rules
import fy_plugins

# Others ask for these here. A test that replaces one must do so in fy_decky_rules, where it is used.
METADATA_URL, RuntimeError = rules.METADATA_URL, rules.RuntimeError
verify_revision, validate_worker_descriptor = (
    rules.verify_revision,
    rules.validate_worker_descriptor,
)

_STATES = weakref.WeakKeyDictionary()


def download_part():
    try:
        import fy_decky_package
    except Exception:
        raise rules.RuntimeError("download_unavailable") from None
    return fy_decky_package


def verify_archive(data, metadata, *, platform=None, core_api=1):
    """Offline integrity/ABI/closure verification; no writes or executable imports."""
    package = download_part()
    release, record = package.release(
        metadata if type(metadata) is bytes else rules.to_json(metadata), core_api
    )
    return package.unpack(data, release, record, platform or rules.this_platform(), core_api)[0]


def _get(host):
    state = _STATES.get(host)
    if state is None:
        state = _STATES[host] = _manager_module().Manager(host)
    return state


def _manager_module():
    try:
        import fy_decky_manager
    except Exception:
        raise rules.RuntimeError("manager_unavailable") from None
    return fy_decky_manager


def __getattr__(name):
    if name == "_Manager":
        return _manager_module().Manager
    raise AttributeError(name)


def status(host):
    try:
        return _get(host).snapshot()
    except rules.RuntimeError as error:  # Framey must still open when Decky support is broken.
        return dict(
            installed=False,
            enabled=False,
            requested_enabled=False,
            resting=False,
            version=None,
            previous_version=None,
            generation=0,
            phase="error",
            error=dict(code=error.code, message=error.message),
        )


def allowed(host, manifest):
    managed = type(manifest) is dict and (
        "decky_compat" in manifest or manifest.get("_framey_decky_managed") is True
    )
    marker = manifest.get("decky_compat") if type(manifest) is dict else None
    paired = (
        type(marker) is dict
        and type(marker.get("runtime_abi")) is int
        and marker["runtime_abi"] == 1
        and type(marker.get("wrapper_version")) is int
        and marker["wrapper_version"] == 2
    )
    return not managed or paired and _get(host).enabled


def acquire(host):
    state = _get(host)
    handle = state.handle
    rules.need(state.enabled and handle is not None and current(host, handle), "runtime_disabled")
    rules.verify_revision(
        handle.root,
        handle.record["manifest_sha256"],
        platform=host.PLATFORM,
        core_api=host.API_GENERATION,
    )
    return handle


def current(host, handle):
    state = _get(host)
    return (
        handle is not None
        and state.enabled
        and state.handle is handle
        and handle._owner() is state
        and handle._nonce == state.nonce
        and handle.generation == state.data["generation"]
    )


async def set_enabled(host, enabled):
    if type(enabled) is not bool:
        raise rules.RuntimeError("bad_request")
    if enabled:
        return await _get(host).enable(download=True)
    return await _disable_settled(host, remove=False)


async def resume(host):
    state = _get(host)
    return await state.enable(download=False) if state.data["enabled"] else state.snapshot()


async def settled(operation):
    job = asyncio.create_task(operation)
    cancelled = False
    while not job.done():
        try:
            await asyncio.shield(job)
        except asyncio.CancelledError:
            cancelled = True
    result = job.result()
    if cancelled:
        raise asyncio.CancelledError
    return result


async def _disable_settled(host, *, remove):
    state, rooms = _get(host), host.use("fy_rooms")
    inside = rooms.only_there(host) if rooms else []
    # Fence before the first await. Only what runs inside Steam goes before that: it may still save something, and after
    # the fence its helper answers nobody.
    preparation = None if inside else state.begin_disable(remove=remove)

    async def work():
        if inside:
            await rooms.leave(host, only=rooms.DECKY)
        return await state.disable(remove=remove, preparation=preparation)

    return await settled(work())


async def remove(host):
    return await _disable_settled(host, remove=True)


async def shutdown(host):
    if host not in _STATES:
        return  # Decky support was never used, so there is nothing to end.
    await settled(_get(host).shutdown())


def frontend(host):
    handle = acquire(host)
    source = handle.entry.frontend_bundle()
    rules.need(
        type(source) is str and len(source.encode("utf8")) <= rules.FILE_MAX, "frontend_size"
    )
    rules.need(current(host, handle), "stale_generation")
    return dict(abi=1, generation=handle.generation, version=handle.version, source=source)


def worker_descriptor(host):
    handle = acquire(host)
    return dict(
        schema=1,
        root=str(handle.root),
        manifest_sha256=handle.record["manifest_sha256"],
        generation=handle.generation,
        version=handle.version,
        state_path=str(_get(host).path),
    )


def before_start(host, manifest):
    """The words that go before the command of this plugin's helper. Most plugins need none: ()."""
    marker = manifest.get("decky_compat") if type(manifest) is dict else None
    sha256 = marker.get("sha256") if type(marker) is dict else None
    if type(sha256) is not str or not rules.HEX.match(sha256) or not _get(host).enabled:
        return ()
    ask = getattr(acquire(host).entry, "before_start", None)  # An older package has none.
    return tuple(ask(sha256)) if ask else ()


def handle_of(host):
    """The Decky part that is loaded now, or None."""
    state = _STATES.get(host)
    return state.handle if state else None


def why_late(host, pid):
    """In words, if this plugin's helper has to wait for its first use. Else an empty text."""
    handle = handle_of(host)
    ask = (
        getattr(handle.entry, "why_late", None) if handle else None
    )  # An older Decky part has none.
    try:
        return ask(host, pid) if ask else ""
    except Exception:
        return ""


async def _asked(host, name, *what, other=None):
    """What the loaded Decky part says to this, or `other` if there is none, or an older one."""
    handle = handle_of(host)
    ask = getattr(handle.entry, name, None) if handle else None
    return await ask(host, *what) if ask else other


async def follow(host, pid=None):
    """After this plugin, or all, were loaded anew or taken away: helpers with work of their own may start."""
    try:
        await _asked(host, "follow", pid)
    except Exception as problem:
        host.log("Decky helpers did not start:", type(problem).__name__)


async def _room(host, arg=None):
    """From the page of a plugin that may run inside Steam. The gate has put the plugin's own id in."""
    arg, rooms = arg if isinstance(arg, dict) else {}, host.use("fy_rooms")
    if not rooms:
        return {"room": False}
    return await rooms.panel(host, arg.get("pid"), arg.get("place"))


async def _scripts(host, arg=None):
    """From Framey's own window only: the question about that, or the person's answer to it. After a yes the plugin starts
    anew, because many ask only once, at their start."""
    pid, answer = (
        (arg.get(it) for it in ("id", "answer")) if isinstance(arg, dict) else (None, None)
    )
    meta = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if not meta or not host.decky_managed(meta):
        return {"error": "unknown plugin"}
    rooms = host.use("fy_rooms")
    if not rooms:
        return {"error": "The part for plugins inside Steam is missing"}
    said = await rooms.scripts_answer(host, pid, fy_plugins.trusted_name(host, meta), answer)
    if said.pop("again", False):
        await host.reload(pid)
        await host.page_reload(pid)
    return said


def invalidate(host, pid=None):
    state = _STATES.get(host)
    if state is None or state.handle is None:
        return
    callback = getattr(state.handle.entry, "invalidate", None)
    if callback:
        try:
            callback(host, pid)
        except Exception as error:
            state.enabled, state.phase, state.error = False, "error", state.detail(error)


def _plugins_wait(host, state):
    """Were plugins kept when the person removed Decky support, that would start as soon as it is back?"""
    if state["installed"] or state["requested_enabled"] or state["error"]:
        return False
    off = host.settings()["disabled"]
    return any(host.decky_managed(meta) and meta["id"] not in off for meta in host.manifests())


async def _status(host, arg=None):
    try:
        rules.only_fields({} if arg is None else arg, "")
        state = status(host)
        return dict(state, plugins_wait=_plugins_wait(host, state))
    except rules.RuntimeError as error:
        return dict(error=error.message, code="bad_request")


async def _enable(host, arg=None):
    try:
        rules.only_fields(arg, "enabled")
        rules.need(type(arg["enabled"]) is bool, "bad_request")
        return await set_enabled(host, arg["enabled"])
    except rules.RuntimeError as error:
        return dict(error=error.message, code="bad_request")


async def update(host, arg=None):
    try:
        rules.only_fields(arg, "action")
        rules.need(arg["action"] in ("check", "install", "back"), "bad_request")
        state = _get(host)
    except rules.RuntimeError as error:
        return dict(error=error.message, code="bad_request")
    try:
        import fy_decky_update
    except Exception:
        return dict(state.snapshot(), error=state.detail(rules.RuntimeError("updater_unavailable")))
    return await fy_decky_update.run(state, arg["action"])


async def _remove(host, arg=None):
    try:
        rules.only_fields({} if arg is None else arg, "")
        return await remove(host)
    except rules.RuntimeError as error:
        return dict(error=error.message, code="bad_request")


async def _frontend(host, arg=None):
    try:
        arg = {} if arg is None else arg
        rules.need(type(arg) is dict and not set(arg) - {"pid", "id"}, "bad_request")
        rules.need(
            all(
                type(value) is str and re.fullmatch("[a-z0-9_-]{1,32}", value)
                for value in arg.values()
            ),
            "bad_request",
        )
        rules.need(not ("pid" in arg and "id" in arg) or arg["pid"] == arg["id"], "bad_request")
        return frontend(host)
    except rules.RuntimeError as error:
        return dict(error=error.message, code=error.code)


async def _code(host, arg, operation):
    state = _STATES.get(host)
    if operation == "revoke" and (state is None or state.handle is None):
        return {"revoked": True}  # The retired owner has already been fenced/drained.
    try:
        state = _get(host)
        handle = state.handle if operation == "revoke" else acquire(host)
    except rules.RuntimeError as error:
        return dict(error=error.message, code=error.code)
    task = asyncio.current_task()
    state.calls.add(task)
    try:
        result = await handle.entry.code_dispatch(host, operation, arg)
        rules.need(current(host, handle) or operation == "revoke", "stale_generation")
        return result
    except asyncio.CancelledError:
        if not current(host, handle):
            return dict(error="Runtime generation retired", code="stale_generation")
        raise
    except rules.RuntimeError as error:
        return dict(error=error.message, code=error.code)
    finally:
        state.calls.discard(task)


async def _issue(host, arg=None):
    return await _code(host, arg, "issue")


async def _touch(host, arg=None):
    return await _code(host, arg, "touch")


async def _revoke(host, arg=None):
    return await _code(host, arg, "revoke")


METHODS = dict(
    decky_runtime_status=_status,
    decky_runtime_enable=_enable,
    decky_runtime_remove=_remove,
    decky_runtime_update=update,
    decky_runtime_frontend=_frontend,
    decky_code_issue=_issue,
    decky_code_touch=_touch,
    decky_code_revoke=_revoke,
    decky_room=_room,
    decky_scripts=_scripts,
)
