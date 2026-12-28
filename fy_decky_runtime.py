"""Fixed core broker for the independently installed Decky runtime.

No optional imports, downloads, executable package loads or state writes occur
on module import/status. Hash verification is integrity, not a signature claim.
"""

import asyncio
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import weakref

METADATA_URL = "https://raw.githubusercontent.com/chaosfox26/framey/main/decky-runtime-release.json"
HOSTS = (
    "raw.githubusercontent.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)
ARCHIVE_MAX, FILE_MAX, TOTAL_MAX, COUNT_MAX = 20_000_000, 5_000_000, 64_000_000, 512
STATE_MAX, MANIFEST_MAX = 8192, 262144
HEX = re.compile(r"[0-9a-f]{64}\Z")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?\Z")
PLATFORMS = frozenset(("linux-aarch64", "linux-x86_64"))
WORDS = dict(
    archive_digest="The Decky download was damaged or incomplete. Try again.",
    not_published="Decky support is not available for download yet.",
    download_size="The Decky download was larger than expected, so it was not used.",
    member_digest="Some Decky support files are damaged. Turn Decky support on to download them again. If it is on now, turn it off first.",
    manifest_digest="Some Decky support files are damaged. Turn Decky support on to download them again. If it is on now, turn it off first.",
    missing_file="Some Decky support files are missing. Turn Decky support on to download them again. If it is on now, turn it off first.",
    core_abi="This version of Decky support was made for a different Framey version.",
    runtime_platform="This version of Decky support does not work on this device.",
    runtime_missing="Decky support is not installed. Switch it on to download it.",
    runtime_disabled="Decky support is switched off.",
    state_unreadable="The saved Decky settings could not be read, so nothing was changed.",
    descriptor_retired="Decky support was changed or switched off, so this plugin has to start again.",
    stale_generation="Decky support was changed while this was running.",
    manager_unavailable="Part of Decky support is missing from Framey. Repair Framey to get it back.",
    runtime_abi="This copy of Decky support was made for another Framey. Turn Decky support on to download the right one.",
    release_version="The newest Decky support has a version number Framey cannot read, so nothing was changed.",
    download_busy="Earlier downloads are still ending. Try again in a minute.",
    download_unavailable="The part of Framey that downloads Decky support is missing. Repair Framey to get it back.",
    updater_unavailable="The Decky updater is missing. Repair Framey to get it back.",
)
UNKNOWN = "Decky support ran into a problem Framey has no words for: %s."
_STATES = weakref.WeakKeyDictionary()
_HOMES = {}  # The HOME a worker had when its descriptor first passed, by state file.
_VERIFIED = {}  # What verify_revision already hashed: manifest and file stamps.


class RuntimeError(ValueError):
    def __init__(self, code, message=None):
        self.code, self.message = code, str(message or WORDS.get(code) or UNKNOWN % code)[:300]
        super().__init__(self.message)


def _need(value, code):
    if not value:
        raise RuntimeError(code)


def _keys(value, names):
    _need(type(value) is dict and set(value) == set(names.split()), "closed_fields")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            _need(key not in result, "duplicate_json_key")
            result[key] = value
        return result

    def bad(_):
        raise RuntimeError("nonfinite_json")

    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise RuntimeError("bad_json", str(error)) from None


def _encoded(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf8")


def _read(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        meta = os.fstat(fd)
        _need(
            stat.S_ISREG(meta.st_mode)
            and meta.st_nlink == 1
            and meta.st_uid == os.getuid()
            and meta.st_size <= limit,
            "bounded_regular_file",
        )
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(meta.st_size + 1)  # Reading `limit` would reserve all of it.
        _need(len(raw) == meta.st_size and len(raw) <= limit, "file_changed")
        return raw
    finally:
        os.close(fd)


def _directory(path, create=False):
    path = Path(path)
    _need(path.is_absolute() and path == Path(os.path.normpath(path)), "absolute_owned_path")
    for parent in reversed((path, *path.parents)):
        if not parent.exists():
            _need(create, "missing_directory")
            parent.mkdir(mode=0o700)
        meta = parent.lstat()
        _need(stat.S_ISDIR(meta.st_mode), "directory_alias")
    _need(path.stat().st_uid == os.getuid(), "directory_owner")
    return path


def _relative(name):
    _need(
        type(name) is str and len(name) <= 240 and not name.startswith("/") and "\\" not in name,
        "relative_member",
    )
    parts = name.split("/")
    _need(
        all(p not in ("", ".", "..") and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", p) for p in parts),
        "relative_member",
    )
    return name


def _record(value):
    if value is None:
        return None
    _keys(value, "version archive_sha256 manifest_sha256 manager_api core_api compat_profile")
    _need(
        type(value["version"]) is str
        and len(value["version"]) <= 40
        and VERSION.fullmatch(value["version"]),
        "runtime_version",
    )
    _need(
        all(
            type(value[k]) is str and HEX.fullmatch(value[k])
            for k in ("archive_sha256", "manifest_sha256")
        ),
        "runtime_digest",
    )
    _need(
        all(type(value[k]) is int and value[k] == 1 for k in ("manager_api", "compat_profile"))
        # Saved as it was; verify_revision compares it with the Framey that is running.
        and type(value["core_api"]) is int
        and 0 < value["core_api"] < 2**31,
        "runtime_abi",
    )
    return dict(value)


def _default():
    return dict(schema=1, enabled=False, generation=0, installed=None, previous=None)


def _state_file(path):
    if not os.path.lexists(path):
        return _default()
    value = _json(_read(path, STATE_MAX))
    _keys(value, "schema enabled generation installed previous")
    _need(
        type(value["schema"]) is int and value["schema"] == 1 and type(value["enabled"]) is bool,
        "state_schema",
    )
    _need(
        type(value["generation"]) is int and 0 <= value["generation"] < 2**53 - 1,
        "state_generation",
    )
    value["installed"], value["previous"] = _record(value["installed"]), _record(value["previous"])
    _need(not value["enabled"] or value["installed"] is not None, "state_missing_revision")
    return value


def _platform_id():
    return (
        sys.platform
        + "-"
        + {"arm64": "aarch64", "AMD64": "x86_64"}.get(os.uname().machine, os.uname().machine)
    )


def _manifest(raw, platform, core_api):
    manifest = _json(raw)
    _keys(manifest, "schema version manager_api core_api compat_profile platform files")
    _need(type(manifest["schema"]) is int and manifest["schema"] == 1, "manifest_schema")
    _record(
        {k: manifest[k] for k in ("version", "manager_api", "core_api", "compat_profile")}
        | dict(archive_sha256="0" * 64, manifest_sha256="0" * 64)
    )
    _need(type(core_api) is int and manifest["core_api"] == core_api, "core_abi")
    targets = manifest["platform"]
    _need(
        type(targets) is list
        and targets
        and all(type(p) is str and p in PLATFORMS for p in targets)
        and len(set(targets)) == len(targets)
        and platform in targets,
        "runtime_platform",
    )
    files = manifest["files"]
    _need(
        type(files) is dict
        and 2 <= len(files) <= COUNT_MAX
        and {"runtime.py", "__init__.py"} <= set(files),
        "runtime_surface",
    )
    for name, digest in files.items():
        _relative(name)
        _need(
            name != "manifest.json" and type(digest) is str and HEX.fullmatch(digest),
            "member_digest",
        )
        _need(
            not name.endswith((".pyc", ".pth", ".so", ".pyd", ".dll", ".exe")),
            "runtime_source_only",
        )
    return manifest


def _stamp(meta):
    return (
        meta.st_dev,
        meta.st_ino,
        meta.st_mode,
        meta.st_nlink,
        meta.st_uid,
        meta.st_size,
        meta.st_mtime_ns,
        meta.st_ctime_ns,
    )


def verify_revision(root, manifest_sha256, *, platform=None, core_api=1, reread=False):
    """Verify the fixed source package, never import/execute it.

    Callers must obtain root from the core manager/parent descriptor, not plugin
    arguments. The complete directory closure is checked without following links.

    Every plugin call comes through here, so contents already hashed are not read again
    while Linux reports the file unchanged. Its change time (ctime) cannot be put back,
    and a file changed within the last second is always read, as its time may not differ yet.

    One small gap is left: a program that had a file open for writing through its own memory
    (mmap) before this check can change it afterwards, and Linux may note the new time late or
    not at all. Such a program already runs as the same user and could change Framey itself, so
    it gains nothing. `reread` closes the gap where it is cheap: each time Decky is switched on.
    """
    root = _directory(root)
    _need(type(manifest_sha256) is str and HEX.fullmatch(manifest_sha256), "manifest_digest")
    platform = platform or _platform_id()
    key = (str(root), manifest_sha256, platform, core_api)
    nothing = None, (), {}
    manifest, directories, known = nothing if reread else _VERIFIED.get(key, nothing)
    settled = time.time_ns() - 1_000_000_000
    seen, total = {}, 0

    def checked(path, relative, meta, digest):
        """The file's bytes if it had to be read, else None."""
        stamp = seen[relative] = _stamp(meta)
        if known.get(relative) == stamp:
            return None
        raw = _read(path, MANIFEST_MAX if relative == "manifest.json" else FILE_MAX)
        _need(
            _sha(raw) == digest,
            "manifest_digest" if relative == "manifest.json" else "member_digest",
        )
        return raw

    index = root / "manifest.json"
    raw = checked(index, "manifest.json", index.lstat(), manifest_sha256)
    if raw is not None:
        manifest = _manifest(raw, platform, core_api)
        directories = {str(p) for name in manifest["files"] for p in Path(name).parents} - {"."}
    prefix = len(str(root)) + 1
    for folder, names, leaves in os.walk(root, followlinks=False):
        for name in names + leaves:
            path = os.path.join(folder, name)
            relative = path[prefix:]
            meta = os.lstat(path)
            if stat.S_ISDIR(meta.st_mode):
                _need(relative in directories, "unexpected_directory")
                continue
            _need(stat.S_ISREG(meta.st_mode), "runtime_alias")
            _need(relative == "manifest.json" or relative in manifest["files"], "unexpected_file")
            total += meta.st_size
            _need(total <= TOTAL_MAX, "expanded_size")
            if relative != "manifest.json":
                checked(path, relative, meta, manifest["files"][relative])
    _need(set(seen) == set(manifest["files"]) | {"manifest.json"}, "missing_file")
    if len(_VERIFIED) >= 8:
        _VERIFIED.clear()
    _VERIFIED[key] = manifest, directories, {n: s for n, s in seen.items() if s[-1] < settled}
    return manifest


def _package():
    try:
        import fy_decky_package
    except Exception:
        raise RuntimeError("download_unavailable") from None
    return fy_decky_package


def verify_archive(data, metadata, *, platform=None, core_api=1):
    """Offline integrity/ABI/closure verification; no writes or executable imports."""
    package = _package()
    release, record = package.release(
        metadata if type(metadata) is bytes else _encoded(metadata), core_api
    )
    return package.unpack(data, release, record, platform or _platform_id(), core_api)[0]


async def _await(value):
    return await value if inspect.isawaitable(value) else value


def _get(host):
    state = _STATES.get(host)
    if state is None:
        state = _STATES[host] = _manager_module().Manager(host)
    return state


def _manager_module():
    try:
        import fy_decky_manager
    except Exception:
        raise RuntimeError("manager_unavailable") from None
    return fy_decky_manager


def __getattr__(name):
    if name == "_Manager":
        return _manager_module().Manager
    raise AttributeError(name)


def status(host):
    try:
        return _get(host).snapshot()
    except RuntimeError as error:  # Framey must still open when Decky support is broken.
        return dict(
            installed=False,
            enabled=False,
            requested_enabled=False,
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
    _need(state.enabled and handle is not None and current(host, handle), "runtime_disabled")
    verify_revision(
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
        raise RuntimeError("bad_request")
    if enabled:
        return await _get(host).enable(download=True)
    return await _disable_settled(host, remove=False)


async def resume(host):
    state = _get(host)
    return await state.enable(download=False) if state.data["enabled"] else state.snapshot()


async def _settled(operation):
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
    state = _get(host)
    preparation = state.begin_disable(remove=remove)  # Fence before the first await.
    return await _settled(state.disable(remove=remove, preparation=preparation))


async def remove(host):
    return await _disable_settled(host, remove=True)


async def shutdown(host):
    if host not in _STATES:
        return  # Decky support was never used, so there is nothing to end.
    await _settled(_get(host).shutdown())


def frontend(host):
    handle = acquire(host)
    source = handle.entry.frontend_bundle()
    _need(type(source) is str and len(source.encode("utf8")) <= FILE_MAX, "frontend_size")
    _need(current(host, handle), "stale_generation")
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


def validate_worker_descriptor(descriptor, *, home=None, platform=None, core_api=None):
    """Validate the parent-issued fixed runtime descriptor before worker imports.

    SDK callers never accept this object from plugin call arguments. The default
    HOME binding is the worker's owned environment; tests may supply owned HOME. It is read
    before any plugin code runs and then kept: some plugins point HOME at a Steam Deck's folder.
    """
    _keys(descriptor, "schema root manifest_sha256 generation version state_path")
    _need(type(descriptor["schema"]) is int and descriptor["schema"] == 1, "descriptor_schema")
    _need(
        type(descriptor["generation"]) is int and 0 <= descriptor["generation"] < 2**53 - 1,
        "descriptor_generation",
    )
    _need(
        all(
            type(descriptor[k]) is str for k in ("root", "manifest_sha256", "version", "state_path")
        ),
        "descriptor_fields",
    )
    if home is None:
        home = _HOMES.get(descriptor["state_path"]) or Path.home()
    home = _directory(Path(home))
    path = home / ".config/framey/decky-runtime.json"
    _need(descriptor["state_path"] == str(path), "descriptor_state_path")
    _HOMES[str(path)] = home
    _directory(path.parent)
    state = _state_file(path)
    record = state["installed"]
    _need(
        state["enabled"] and record is not None and state["generation"] == descriptor["generation"],
        "descriptor_retired",
    )
    _need(
        record["version"] == descriptor["version"]
        and record["manifest_sha256"] == descriptor["manifest_sha256"],
        "descriptor_revision",
    )
    root = home / ".local/share/framey/runtimes/decky/versions" / record["archive_sha256"]
    _need(descriptor["root"] == str(root), "descriptor_root")
    manifest = verify_revision(
        root,
        record["manifest_sha256"],
        platform=platform,
        core_api=record["core_api"] if core_api is None else core_api,
    )
    _need(manifest["version"] == record["version"], "descriptor_version")
    return manifest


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


async def _status(host, arg=None):
    try:
        _keys({} if arg is None else arg, "")
        return status(host)
    except RuntimeError as error:
        return dict(error=error.message, code="bad_request")


async def _enable(host, arg=None):
    try:
        _keys(arg, "enabled")
        _need(type(arg["enabled"]) is bool, "bad_request")
        return await set_enabled(host, arg["enabled"])
    except RuntimeError as error:
        return dict(error=error.message, code="bad_request")


async def update(host, arg=None):
    try:
        _keys(arg, "action")
        _need(arg["action"] in ("check", "install", "back"), "bad_request")
        state = _get(host)
    except RuntimeError as error:
        return dict(error=error.message, code="bad_request")
    try:
        import fy_decky_update
    except Exception:
        return dict(state.snapshot(), error=state.detail(RuntimeError("updater_unavailable")))
    return await fy_decky_update.run(state, arg["action"])


async def _remove(host, arg=None):
    try:
        _keys({} if arg is None else arg, "")
        return await remove(host)
    except RuntimeError as error:
        return dict(error=error.message, code="bad_request")


async def _frontend(host, arg=None):
    try:
        arg = {} if arg is None else arg
        _need(type(arg) is dict and not set(arg) - {"pid", "id"}, "bad_request")
        _need(
            all(
                type(value) is str and re.fullmatch("[a-z0-9_-]{1,32}", value)
                for value in arg.values()
            ),
            "bad_request",
        )
        _need(not ("pid" in arg and "id" in arg) or arg["pid"] == arg["id"], "bad_request")
        return frontend(host)
    except RuntimeError as error:
        return dict(error=error.message, code=error.code)


async def _code(host, arg, operation):
    state = _STATES.get(host)
    if operation == "revoke" and (state is None or state.handle is None):
        return {"revoked": True}  # The retired owner has already been fenced/drained.
    try:
        state = _get(host)
        handle = state.handle if operation == "revoke" else acquire(host)
    except RuntimeError as error:
        return dict(error=error.message, code=error.code)
    task = asyncio.current_task()
    state.calls.add(task)
    try:
        result = await handle.entry.code_dispatch(host, operation, arg)
        _need(current(host, handle) or operation == "revoke", "stale_generation")
        return result
    except asyncio.CancelledError:
        if not current(host, handle):
            return dict(error="Runtime generation retired", code="stale_generation")
        raise
    except RuntimeError as error:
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
)
