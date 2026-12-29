"""Fixed ABI entry for a verified, generation-owned optional runtime package."""

import asyncio
from contextvars import ContextVar
import json
from pathlib import Path
import weakref

ABI = 1
_SERVICES = weakref.WeakKeyDictionary()
_JOBS = weakref.WeakKeyDictionary()
_CLOSING = weakref.WeakSet()
_LEASE = ContextVar("framey_optional_runtime_catalog_lease", default=None)
_CODE = None


def frontend_bundle():
    """Return the fixed verified factory expression, without loading vendor code."""
    from .compat import decky_flags

    root = Path(__file__).parent
    paths = (
        "compat/framey-view.js",
        "compat/decky-assets.js",
        "compat/decky-navigation.js",
        "compat/decky-menus.js",
        "compat/decky-sidebar.js",
        "compat/decky-modules.js",
        "compat/decky-bridge.js",
        "compat/decky-toasts.js",
        "compat/decky-files.js",
        "compat/decky-routes.js",
        "compat/decky-dialogs.js",
        "compat/decky-names.js",
        "compat/decky-tabs.js",
        "compat/decky-fields.js",
        "compat/decky-reorder.js",
        "compat/decky-controls.js",
        "compat/decky-frame.js",
        "compat/decky-host.js",
        "frontend/known.js",
        "frontend/store.js",
        "client.js",
    )
    source = "\n".join((root / name).read_text(encoding="utf-8") for name in paths)
    # The Store's page and the importer keep the same plugins out, from this one list.
    held = "const FRAMEY_DECKY_HELD = " + json.dumps(decky_flags.HELD) + ";\n"
    held += "const FRAMEY_DECKY_NOTES = " + json.dumps(decky_flags.notes()) + ";\n"
    return "(function(){\n" + held + source + "\nreturn createFrameyDeckyProvider();\n})"


def _current(host):
    import fy_decky_runtime
    from fy_catalog import CatalogError

    lease = _LEASE.get()
    if not fy_decky_runtime.current(host, lease) or host in _CLOSING:
        raise CatalogError("runtime_unavailable", "Decky compatibility is disabled or unavailable")


async def catalog_dispatch(
    host, operation, arg, lease, *, fetcher=None, archive_fetcher=None, install_lock=None
):
    """Dispatch only a core-admitted catalog generation, with no caller factories."""
    token = _LEASE.set(lease)
    task = asyncio.current_task()
    jobs = None
    try:
        _current(host)
        jobs = _JOBS.setdefault(host, set())
        jobs.add(task)
        from .catalog import CatalogService, SOURCES

        if operation == "sources":
            return [dict(source) for source in SOURCES.values()]
        if operation not in ("list", "details", "assess", "import", "picture"):
            raise ValueError("Unknown compatibility catalog operation")
        service = _SERVICES.get(host)
        if service is None:
            service = _SERVICES[host] = CatalogService(
                host,
                fetcher=fetcher,
                archive_fetcher=archive_fetcher,
                install_lock=install_lock,
                current=lambda: _current(host),
            )
        method = "import_decky" if operation == "import" else operation
        value = await getattr(service, method)(arg)
        _current(host)
        return value
    finally:
        if jobs is not None:
            jobs.discard(task)
        _LEASE.reset(token)


def _give_back_memory():
    """Return what loading used but nothing needs. Python alone keeps it for the process's life."""
    import ctypes
    import gc

    gc.collect()
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (AttributeError, OSError):
        pass  # Not every C library has it; the plugin works the same without.


async def startup(host):
    """Before Decky goes on, and before any of its plugins starts."""
    from . import renewal

    if await renewal.renew_all(host):
        _give_back_memory()


def before_start(sha256):
    """The words that go before the command of this package's helper, or ()."""
    from . import stand_ins

    return stand_ins.words(sha256)


class _BackendAdapter:
    def __init__(self, vendor_root, framey_api):
        from .compat import decky_backend, decky_calls, decky_flags, decky_log, decky_patches

        self._bridge = decky_backend.DeckyBackend(
            vendor_root,
            framey_api.dirs.config,
            framey_api.dirs.data,
            framey_api.dirs.logs,
            logger=decky_log.plugin_logger(framey_api.PLUGIN, framey_api.log),
            emit=framey_api.events.emit,
            patch_registry=decky_patches,
            flag_rules=decky_flags,
        )
        # Private to Framey. Long calls also work under a core that does not have it.
        self._calls = decky_calls.DeckyCalls(self._invoke, getattr(framey_api, "_busy", None))
        self._jobs = decky_calls.OwnJobs(self._bridge.own_jobs, getattr(framey_api, "_jobs", None))

    async def start(self):
        result = await self._bridge.start()
        self._jobs.look()
        _give_back_memory()
        return result

    async def _invoke(self, method, args, legacy):
        try:
            return await self._bridge.call(method, args, legacy)
        finally:
            self._jobs.look()

    async def call(self, method, envelope):
        if type(envelope) is dict and set(envelope) == {"files"}:
            from .compat import decky_files

            return await asyncio.to_thread(decky_files.answer, envelope["files"], Path.home())
        if type(envelope) is dict and set(envelope) == {"ticket"}:
            return await self._calls.collect(envelope["ticket"])
        if (
            type(envelope) is not dict
            or set(envelope) != {"args", "legacy"}
            or type(envelope["legacy"]) is not bool
        ):
            raise ValueError("A compatibility call envelope is required")
        return await self._calls.start(method, envelope["args"], envelope["legacy"])

    async def stop(self):
        await self._calls.stop()
        await self._bridge.stop()

    async def uninstall(self):
        await self._calls.stop()
        await self._bridge.stop(removed=True)


def closed_door(original_root):
    from .compat import steam_door

    if steam_door.installed(original_root):
        raise ValueError(steam_door.NOTE)


def backend_adapter(original_root, fy, *, profile=1, rpc_result_version=1):
    """Core supplies an admitted original root; construction imports no vendor code."""
    if type(profile) is not int or profile != 1:
        raise ValueError("Unsupported compatibility profile")
    if type(rpc_result_version) is not int or rpc_result_version != 1:
        raise ValueError("Unsupported compatibility result version")
    closed_door(Path(original_root))
    return _BackendAdapter(Path(original_root), fy)


async def code_dispatch(host, operation, arg=None):
    global _CODE
    from . import code

    _CODE = code
    methods = {
        "issue": code.decky_code_issue,
        "touch": code.decky_code_touch,
        "revoke": code.decky_code_revoke,
    }
    if operation not in methods:
        raise ValueError("Unknown compatibility code operation")
    return await methods[operation](host, arg)


def invalidate(host, pid=None):
    if _CODE is not None:
        _CODE.invalidate(host, pid)


async def shutdown(host):
    _CLOSING.add(host)
    jobs = tuple(task for task in _JOBS.pop(host, ()) if task is not asyncio.current_task())
    for task in jobs:
        task.cancel()
    service = _SERVICES.pop(host, None)
    if service is not None:
        tasks = list(service.refreshes.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    if jobs:
        await asyncio.gather(*jobs, return_exceptions=True)
    if _CODE is not None and host in _CODE._STATES:
        await _CODE.shutdown(host)
