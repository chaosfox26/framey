"""Fixed ABI entry for a verified, generation-owned optional runtime package."""

import asyncio
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sys
import weakref

ABI = 1
# Decky support is downloaded apart from Framey, so a new one can meet an older Framey. This is the newest part of
# Framey that it cannot do without; when it comes to need a newer one, that one belongs here, and its version below.
NEWEST_NEED = "fy_early.py"
NEEDS_NEWER = "This Decky support needs Framey 1.1 or newer. Update Framey first, then try again."
_SERVICES = weakref.WeakKeyDictionary()
_JOBS = weakref.WeakKeyDictionary()
_CLOSING = weakref.WeakSet()
_LEASE = ContextVar("framey_optional_runtime_catalog_lease", default=None)
_CODE = None


def _rooms_ready():
    """May plugins work inside Steam at all? An older Framey does not have that part."""
    try:
        from inside_steam import ready

        return ready.READY
    except Exception:  # Missing, or damaged
        return False


def frontend_bundle():
    """Return the fixed verified factory expression, without loading vendor code."""
    from .compat import decky_flags

    root = Path(__file__).parent
    paths = (
        "compat/framey-view-props.js",
        "compat/framey-view.js",
        "compat/decky-assets.js",
        "compat/decky-navigation.js",
        "compat/decky-places.js",
        "compat/decky-menus.js",
        "compat/decky-sidebar.js",
        "compat/decky-modules.js",
        "compat/decky-bridge.js",
        "compat/decky-toasts.js",
        "compat/decky-files.js",
        "compat/decky-old-calls.js",
        "compat/decky-streams.js",
        "compat/decky-door.js",
        "compat/decky-routes.js",
        "compat/decky-dialogs.js",
        "compat/decky-names.js",
        "compat/decky-tabs.js",
        "compat/decky-fields.js",
        "compat/decky-reorder.js",
        "compat/decky-looks.js",
        "compat/decky-icon.js",
        "compat/decky-buttons.js",
        "compat/decky-controls.js",
        "compat/decky-world.js",
        "compat/decky-frame.js",
        "compat/decky-notice.js",
        "compat/decky-sleep.js",
        "compat/decky-place.js",
        "compat/decky-host.js",
        "frontend/known.js",
        "frontend/report.js",
        "frontend/check.js",
        "frontend/expect.js",
        "frontend/import.js",
        "frontend/store.js",
        "client.js",
    )
    source = "\n".join((root / name).read_text(encoding="utf-8") for name in paths)
    # The Store's page and the importer keep the same plugins out, from this one list.
    held = "const FRAMEY_DECKY_HELD = " + json.dumps(decky_flags.HELD) + ";\n"
    held += "const FRAMEY_DECKY_ROOMS = " + json.dumps(_rooms_ready()) + ";\n"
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
        known = (
            "list",
            "details",
            "assess",
            "import",
            "picture",
            "offered",
            "file_look",
            "file_import",
        )
        if operation not in known:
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


def before_start(sha256):
    """The words that go before the command of this package's helper, or ()."""
    from . import stand_ins

    return stand_ins.words(sha256)


class _BackendAdapter:
    def __init__(self, vendor_root, framey_api):
        from .compat import decky_backend, decky_calls, decky_flags, decky_log, decky_patches

        self._emit = getattr(framey_api, "_emit", None) or framey_api.events.emit
        self._bridge = decky_backend.DeckyBackend(
            vendor_root,
            framey_api.dirs.config,
            framey_api.dirs.data,
            framey_api.dirs.logs,
            logger=decky_log.plugin_logger(framey_api.PLUGIN, framey_api.log),
            emit=self._emit,
            patch_registry=decky_patches,
            flag_rules=decky_flags,
            program_started=getattr(framey_api, "_programs", None),
            # Only the part that starts a plugin as administrator names it: modules/administrator/units.py.
            account=os.environ.get("FRAMEY_ACCOUNT", ""),
            download=getattr(framey_api, "download", None),  # A Framey from before has none.
        )
        # Private to Framey. Long calls also work under a core that does not have it.
        self._work = decky_calls.Work(getattr(framey_api, "_busy", None))
        self._calls = decky_calls.DeckyCalls(self._invoke, self._work.part("calls"))
        self._jobs = decky_calls.OwnJobs(self._bridge.own_jobs, getattr(framey_api, "_jobs", None))
        self._folders = vendor_root, framey_api.dirs.data
        self._streams = self._door = None
        self._told = False

    async def _door_address(self):
        """The way of this plugin's page to its own programs. Most plugins never ask."""
        if self._door is None:
            from .compat import decky_door

            self._door = decky_door.Door(self._work.part("door"))
        return {"address": await self._door.address()}

    def _stream_address(self):
        """Where this plugin's page gets its large files. Most plugins never ask."""
        if self._streams is None:
            from .compat import decky_streams

            package, data = self._folders
            name = json.loads((package / "plugin.json").read_bytes())["name"]
            self._streams = decky_streams.Streams(name, package, data, self._work.part("streams"))
        return {"address": self._streams.address()}

    def _end_pages(self):
        for part in (self._streams, self._door):
            if part is not None:
                part.close()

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

    async def _tell_news(self):
        """Once in each run, with the first call, because then a page is open. See decky-host.js."""
        if not self._told:
            self._told = True
            if news := self._bridge.news():
                try:
                    await self._emit("decky.framey.news", news)
                except Exception:
                    pass  # The plugin's log has it too.

    async def call(self, method, envelope):
        if envelope == {"heard": True}:
            return self._bridge.heard()
        await self._tell_news()
        if envelope == {"streams": True}:
            return self._stream_address()
        if envelope == {"door": True}:
            return await self._door_address()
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
        self._end_pages()
        await self._calls.stop()
        await self._bridge.stop()

    async def uninstall(self):
        self._end_pages()
        await self._calls.stop()
        await self._bridge.stop(removed=True)


def closed_door(original_root):
    """Refuses a helper that reaches into Steam while Framey cannot ask. Once it can, nothing starts before the yes."""
    from .compat import steam_door

    if not steam_door.framey_asks() and steam_door.installed(original_root):
        raise ValueError(steam_door.NOTE)


def backend_adapter(original_root, fy, *, profile=1, rpc_result_version=1):
    """Core supplies an admitted original root; construction imports no vendor code."""
    if type(profile) is not int or profile != 1:
        raise ValueError("Unsupported compatibility profile")
    if type(rpc_result_version) is not int or rpc_result_version != 1:
        raise ValueError("Unsupported compatibility result version")
    closed_door(Path(original_root))
    return _BackendAdapter(Path(original_root), fy)


async def files(host, pid):
    """Where the page of this plugin finds the plugin's own files, or None."""
    from . import own_files

    return own_files.address(host, pid)


async def icon(host, package):
    """The icon that the text of this package describes, as an SVG, or b""."""
    from . import icon_text

    return await asyncio.to_thread(icon_text.draw, package)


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


async def before_install(host, pid, folder, update=False):
    """Before a new plugin's files are put in place: does the yes that was there still count? See fy_rooms.py."""
    if front := host.use("fy_rooms"):
        await front.before_install(host, pid, folder, update)


def still_allowed(host, pid):
    front = host.use("fy_rooms")
    return front.still_allowed(host, pid) if front else None


def kind_of_room():
    """What is particular to Decky plugins inside Steam, for fy_rooms.py."""
    from .steam import decky_plugins

    return decky_plugins


def starts_early():
    """May helpers start with the headset, as in Decky? fy_early does it. It came together with the rooms, and is switched
    on for people together with them."""
    return _rooms_ready()


async def _renew(host):
    """Today's files around plugins from an earlier version. Framey itself writes main.js and backend.py anew there, and
    the plugin stays the same, so a yes to it stays too. Each is kept before the next plugin is written, because Framey
    may end at any moment."""
    from . import renewal

    front = host.use("fy_rooms")
    asks = bool(front and front.ready())

    def mark(path):
        from inside_steam import shown

        from .steam import decky_plugins

        return shown.mark(path, decky_plugins)

    async def keeping_the_yes(path):
        if not (path / "vendor" / "decky").is_dir():
            return await asyncio.to_thread(renewal.renew, path)
        before = await asyncio.to_thread(mark, path)
        outcome = await asyncio.to_thread(renewal.renew, path)
        try:
            if outcome == "renewed" and await asyncio.to_thread(mark, path) != before:
                await front.carry_over(host, path.name, before, path)
        except OSError as problem:
            host.log(
                "decky plugin", path.name, "the answer could not be kept:", type(problem).__name__
            )
        return outcome

    if asks:
        from inside_steam import shown

        shown.again()
    if await renewal.renew_all(host, keeping_the_yes if asks else None):
        _give_back_memory()


async def _ask_again(host):
    if front := host.use("fy_rooms"):
        await front.look_again(host, only=front.DECKY)


async def startup(host):
    """Before Decky goes on, and before any of its plugins starts: today's files around plugins from an earlier version,
    then which of them must wait for an answer. Decky goes on when one of these fails: a plugin then keeps the files it
    has, and one whose answer is not known stays off (`waits` in fy_rooms.py)."""
    # By the list of its files, because a part that is only damaged is no reason to stop.
    if NEWEST_NEED not in getattr(host, "MANIFEST", (NEWEST_NEED,)):
        raise ValueError(NEEDS_NEWER)  # Framey then takes back the Decky support that it had.
    for step in (_renew, _ask_again):
        try:
            await step(host)
        except Exception as problem:
            host.log("decky plugins at the start:", str(problem) or type(problem).__name__)


async def shutdown(host):
    _CLOSING.add(host)
    if served := sys.modules.get(__package__ + ".own_files"):
        served.shutdown(host)
    # First: Steam's page must come back clean, whatever fails after it.
    if front := getattr(host, "MODS", {}).get("fy_rooms"):
        await front.leave(host, only=front.DECKY)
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
