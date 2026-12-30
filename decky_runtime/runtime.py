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
_ROOMS = weakref.WeakKeyDictionary()
_LEASE = ContextVar("framey_optional_runtime_catalog_lease", default=None)
_CODE = None


def frontend_bundle():
    """Return the fixed verified factory expression, without loading vendor code."""
    from .compat import decky_flags
    from .steam import ready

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
        "compat/decky-streams.js",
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
        "compat/decky-place.js",
        "compat/decky-host.js",
        "frontend/known.js",
        "frontend/store.js",
        "client.js",
    )
    source = "\n".join((root / name).read_text(encoding="utf-8") for name in paths)
    # The Store's page and the importer keep the same plugins out, from this one list.
    held = "const FRAMEY_DECKY_HELD = " + json.dumps(decky_flags.HELD) + ";\n"
    held += "const FRAMEY_DECKY_ROOMS = " + json.dumps(ready.READY) + ";\n"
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
            emit=getattr(framey_api, "_emit", None) or framey_api.events.emit,
            patch_registry=decky_patches,
            flag_rules=decky_flags,
        )
        # Private to Framey. Long calls also work under a core that does not have it.
        self._work = decky_calls.Work(getattr(framey_api, "_busy", None))
        self._calls = decky_calls.DeckyCalls(self._invoke, self._work.part("calls"))
        self._jobs = decky_calls.OwnJobs(self._bridge.own_jobs, getattr(framey_api, "_jobs", None))
        self._folders = vendor_root, framey_api.dirs.data
        self._streams = None

    def _stream_address(self):
        """Where this plugin's page gets its large files. Most plugins never ask."""
        if self._streams is None:
            from .compat import decky_streams

            package, data = self._folders
            name = json.loads((package / "plugin.json").read_bytes())["name"]
            self._streams = decky_streams.Streams(name, package, data, self._work.part("streams"))
        return {"address": self._streams.address()}

    def _end_streams(self):
        if self._streams is not None:
            self._streams.close()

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
        if envelope == {"streams": True}:
            return self._stream_address()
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
        self._end_streams()
        await self._calls.stop()
        await self._bridge.stop()

    async def uninstall(self):
        self._end_streams()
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


def rooms(host):
    """The front door for plugins inside Steam's page. Nothing of it is loaded before somebody asks for it."""
    from .steam.rooms import Rooms

    if host not in _ROOMS:

        def news(pid):
            host.tell_page(
                pid, "decky_room"
            )  # Framey's window asks again for the panel, if it shows this plugin.
            host.events_ready()  # Some of its helper's events may have come before its room was open.

        _ROOMS[host] = Rooms(host, news=news)
    return _ROOMS[host]


def waits(host, pid):
    """Must this plugin stay off because nobody has said yes to the code that lies there now? The loader asks this before
    it loads anything of a Decky plugin. Unknown means yes: see steam/answers.py and steam/shown.py."""
    from .steam import ready

    if not ready.READY:
        return False
    from .steam import shown

    return rooms(host).answers.waits(pid, shown.mark(host.plugin_dir(pid)))


def why_waiting(host, pid):
    """The same in words, for the list of plugins."""
    from .steam import words

    return words.WAITING["more" if rooms(host).answers.said_yes(pid) else "new"]


async def _in_steam(host, pid, name, folder):
    """The plugin as the rooms know it, if its code asks for Steam. Otherwise None, and it need not wait any more."""
    from .steam import home
    from .steam.rooms import Plugin

    found = await asyncio.to_thread(home.look, folder)
    if found.uses:
        return Plugin(pid, name, found.uses, found.helper, None, found.code)
    rooms(host).answers.needs_no_question(pid, found.code)
    return None


async def question(host, pid, name, folder, answer=None):
    """What a person must be asked before this plugin is turned on, or None. `answer` is their yes."""
    from .steam import ready

    if not ready.READY:
        return None
    plugin = await _in_steam(host, pid, name, folder)
    return rooms(host).ask(plugin, answer) if plugin else None


def may_have_left(host, pid):
    """For the card of a plugin that is off: how to clear Steam of what it changed there, or ""."""
    from .steam import ready

    return rooms(host).may_have_left(pid) if ready.READY else ""


def still_allowed(host, pid):
    """For the page of an update: what the person said yes to for the version that is there, or None."""
    from .steam import ready

    if not ready.READY:
        return None
    from .steam import shown, words

    uses, helper = rooms(host).answers.allowed(pid, shown.mark(host.plugin_dir(pid)))
    return words.still_allowed(uses, helper) if uses else None


def forget_yes(host, pid):
    """Something else comes in this plugin's place, or it is removed. Raises OSError when that cannot be kept."""
    from .steam import ready

    if ready.READY:
        rooms(host).answers.forget(pid)


async def before_install(host, pid, folder, update=False):
    """Before a new plugin's files are put in place. A yes to an older one does not count, so from here on it waits,
    unless its code asks for nothing of Steam. For an `update` of the same plugin the yes stays while the new version
    asks for no more. Raises OSError when that cannot be kept; then do not install."""
    from .steam import ready

    if ready.READY and update:
        from .steam import home, shown

        # Read anew: the kept mark can miss a change by hand.
        now = await asyncio.to_thread(shown.read, host.plugin_dir(pid))
        found = await asyncio.to_thread(home.look, folder)
        rooms(host).answers.carry_over(pid, now.mark, found)
    elif ready.READY:
        forget_yes(host, pid)
        await _in_steam(host, pid, "", folder)


async def look_again(host, pid=None):
    """Before this plugin, or all of them, are loaded: their files may be new. Those that need nothing of Steam go on by
    themselves. The others wait for an answer."""
    from .steam import ready

    if not ready.READY:
        return
    from .steam import shown

    shown.again()
    for meta in host.manifests():
        if pid in (None, meta["id"]) and host.decky_managed(meta) and waits(host, meta["id"]):
            try:
                await _in_steam(host, meta["id"], "", host.plugin_dir(meta["id"]))
            except OSError as problem:
                host.log("decky plugin", meta["id"], "could not be read:", type(problem).__name__)


async def follow(host, pid=None):
    """This plugin, or all of them, were loaded anew, or taken away. Rooms take their time, so nobody waits for them."""
    from .steam import ready

    if not ready.READY or host in _CLOSING:
        return
    from .steam import in_step, shown

    async def look(meta):
        name, folder = meta["id"], host.plugin_dir(meta["id"])
        answers, mark = rooms(host).answers, shown.mark(folder)
        if not answers.waits(name, mark) and not answers.allowed(name, mark)[0]:
            return None  # Read before: it needs nothing of Steam.
        return await _in_steam(host, name, meta["name"], folder)

    _job(host, in_step.follow(host, rooms(host), look, pid))


async def leave(host, pid=None):
    """Before this plugin's helper ends, or everybody's."""
    if host in _ROOMS:
        from .steam import in_step

        await in_step.leave(_ROOMS[host], pid)


async def panel(host, pid, place):
    """Framey's window shows this plugin's page: {"room": True, "why": words or ""}, or {"room": False}."""
    if host not in _ROOMS:
        return {"room": False}
    from .steam import in_step

    return await in_step.panel(host, _ROOMS[host], pid, place)


def in_steam(host):
    """The plugins that run inside Steam, or will as soon as their rooms are open. Events of their helpers go there."""
    return _ROOMS[host].on() if host in _ROOMS else []


def hearing(host):
    """Those of them whose rooms are open."""
    return _ROOMS[host].hearing() if host in _ROOMS else []


def tell(host, pid, name, payload):
    if host in _ROOMS:
        _ROOMS[host].tell(pid, name, payload)


def _job(host, work):
    jobs = _JOBS.setdefault(host, set())
    job = asyncio.ensure_future(work)
    jobs.add(job)

    def done(it):
        jobs.discard(it)
        if not it.cancelled() and it.exception():
            host.log("Decky rooms:", type(it.exception()).__name__)

    job.add_done_callback(done)


async def _renew(host):
    """Today's files around plugins from an earlier version. Framey itself writes main.js and backend.py anew there, and
    the plugin stays the same, so a yes to it stays too. Each is kept before the next plugin is written, because Framey
    may end at any moment."""
    from . import renewal
    from .steam import ready

    async def keeping_the_yes(path):
        if not (path / "vendor" / "decky").is_dir():
            return await asyncio.to_thread(renewal.renew, path)
        mark = await asyncio.to_thread(shown.mark, path)
        outcome = await asyncio.to_thread(renewal.renew, path)
        try:
            if outcome == "renewed" and await asyncio.to_thread(shown.mark, path) != mark:
                found = await asyncio.to_thread(home.look, path)
                rooms(host).answers.carry_over(path.name, mark, found)
        except OSError as problem:
            host.log(
                "decky plugin", path.name, "the answer could not be kept:", type(problem).__name__
            )
        return outcome

    if ready.READY:
        from .steam import home, shown

        shown.again()
    if await renewal.renew_all(host, keeping_the_yes if ready.READY else None):
        _give_back_memory()


async def startup(host):
    """Before Decky goes on, and before any of its plugins starts: today's files around plugins from an earlier version,
    then which of them must wait for an answer. If a Framey before this one ended without a goodbye, what it left in
    Steam's page is taken out too; nothing waits for that."""
    await _renew(host)
    if (Path(host.CONF).parent / "decky-rooms.json").is_file():
        _job(host, rooms(host).clear_left())
    await look_again(host)


async def shutdown(host):
    _CLOSING.add(host)
    if (
        host in _ROOMS
    ):  # First, and for itself: Steam's page must come back clean, whatever fails after it.
        try:
            await _ROOMS.pop(host).close()
        except Exception as problem:
            host.log("Decky rooms: closing failed:", type(problem).__name__)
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
