import asyncio
import collections
import contextlib
import functools
import importlib
import io
import json
import os
import pathlib
import re
import sys
import time

VERSION = "1.0.2"
API_GENERATION = API_VERSION = 1
NATIVE_CORE_LAYOUT = 1
ROOT = pathlib.Path(__file__).parent
PLUGINS = ROOT / "plugins"
STORE = ROOT / "store"
HOME = pathlib.Path.home()
CONF = HOME / ".config/framey/settings.json"
CDP = ("127.0.0.1", 8080)
SYSTEM = None  # Where SteamOS is. Only the real start says so: a Framey in a test must not switch anything.
ENTRIES, ENTRY_MAX, TOTAL_MAX, DEPTH = 2000, 5_000_000, 20_000_000, 8
ARCHIVE_MAX = 20_000_000  # The same as in fy_pkg: what the Store installs, an update must accept.

FETCH_S = 45
CORE_TOK = os.urandom(16).hex()
TOKS = {}
CALLER_EPOCH = 0
CALLER_GENERATIONS = collections.Counter()
STEAM_SURFACE_TARGETS = set()

LOADER = "https://github.com/chaosfox26/framey"
LOADER_REPO = tuple(LOADER.split("/")[3:5])
SHA = re.compile(r"[0-9a-f]{40}")
# Without these the window cannot open or nothing is started, so fy_rescue shows its card instead.
# fmt: off
ESSENTIAL = (
    "fy_names", "fy_cdp", "fy_config", "fy_plugins", "fy_access", "fy_calls", "fy_frontend", "fy_surface", "fy_session", "fy_startup",
)
# fmt: on
GITHUB = ("api.github.com", "github.com", "codeload.github.com")
NOT_FRAMEY = "There is something called %s here, and Framey did not make it or cannot tell that it did. Nothing was changed. Move or rename it, then try again."
STILL_THERE = "Plugins or store files are still in the folder of the previous version, so nothing was changed. Restart Framey, then try again."
GO_BACK = "The previous version is still here and it works. Choose Use previous version instead."
BAD_BACKUP = "The previous version is incomplete or does not start, so nothing was changed. Choose Repair Framey instead."
APP_BUSY = "The Framey App is installing Framey right now. Wait until it is done, then try again."
APP_WAIT = 2  # Seconds, and only when damaged: the App watches a start while it holds the lock.
HELD = ("plugins", "store")
TRIED = ".tried-build"  # Beside .version while Framey is a build that nobody accepted yet.
FIRST = ".aside-first"  # The released Framey App deletes .bak and .new at any time, but never this.
# fmt: off
MANIFEST = (
    "framey.py", "inject.js", "bar.js", "icon.svg",
    "core-files.txt", "fy_core_layout.py", "fy_names.py", "fy_startup.py", "fy_give_back.py", "fy_setup.py", "fy_way_in.py", "fy_way_out.py", "fy_rescue.py", "fy-rescue.js", "fy_doubt.py", "fy_steam_error.py", "fy_card_update.py", "fy_card_search.py",
    "fy_cdp.py", "fy_session.py", "fy_surface.py", "fy_frontend.py", "fy_access.py", "fy_admin.py", "fy_admin_entry.py", "fy_admin_wish.py", "fy_admin_window.py", "fy_admin_line.py", "fy_admin_settings.py", "fy_calls.py",
    "fy_config.py", "fy_state.py", "fy_plugins.py", "fy_old_plugins.py", "fy_old_backends.py", "fy_old_worker.py", "fy_install.py", "fy_jobs.py", "fy_store.py", "fy_files.py", "fy_reach.py", "fy_picked.py", "fy_choose.py", "fy-choose.js",
    "fy_backend_events.py", "fy_backend_farewell.py", "fy_backend_kin.py", "fy_backend_memory.py", "fy_backend_places.py", "fy_backend_process.py", "fy_backend_programs.py", "fy_backend_record.py", "fy_backend_requests.py", "fy_backend_room.py",
    "fy_backend_ready.py", "fy_backend_run.py", "fy_backend_pack.py", "fy_early.py", "fy_backend_rules.py", "fy_backend_split.py", "fy_backend_start.py", "fy_backend_talk.py",
    "fy_backends.py", "fy_supervisor.py", "fy_worker.py", "fy_worker_run.py", "fy_work.py", "fy_progress.py", "fy_proto.py", "fy_sdk.py", "fy_iso.py",
    "fy_net.py", "fy_large.py", "fy_turns.py", "fy_pieces.py", "fy_download.py", "fy_home_net.py", "fy_home_search.py", "fy_devices.py", "fy_home_ask.py", "fy_home_fetch.py", "fy_fetch.py", "fy_github.py", "fy_pkg.py", "fy_updates.py", "fy_protected.py", "fy_maint.py", "fy_catalog.py",
    "fy_catalog_compat.py", "fy_catalog_feed.py", "fy_search.py", "fy_catalog_format.py", "fy_receipts.py", "fy_catalog_install.py", "fy_catalog_job.py", "fy_catalog_notes.py", "fy_file_install.py", "fy_link_file.py", "fy_update_news.py",
    "fy_from_first.py", "first/framey.py.txt", "first/inject.js.txt", "first/bar.js.txt", "first/icon.svg.txt",
    "fy_unfinished_install.py", "fy_app_lock.py", "fy_old_service.py", "fy_first_minute.py", "fy_update_words.py", "fy_update_base.py", "fy_update_check.py",
    "fy_update_record.py", "fy_update_apply.py", "fy_update_keep.py", "fy_update_batch.py", "fy_update_sources.py",
    "fy_update_auto.py", "fy_update_companion.py", "fy_try_build.py", "fy_inside.py", "fy_inspector.py", "fy_react_tools.py",
    "fy_media.py", "fy_image.py", "fy_pictures.py", "fy_targets.py", "fy_browser.py", "fy_decky_manager.py", "fy_decky_package.py", "fy_decky_rules.py", "fy_decky_runtime.py", "fy_decky_update.py",
    "fy_rooms.py", "fy_steam.py", "fy_steam_data.py", "fy_steam_transport.py", "fy_steam_page.py", "fy_steam_places.py", "fy_links.py", "fy_steam_messages.py", "fy_message_box.py", "fy_steam_news.py",
    "fy_remote.py", "fy_headset.py", "fy_headset_ear.py", "fy_system_bus.py",
    "fy_panel.py", "fy_panel_window.py", "fy_panel_trouble.py", "fy_overlay.py", "fy_overlay_helper.py", "fy_overlay_browser.py", "fy_platform.py",
    "fy_dev.py", "fy_redact.py", "fy_redact_words.py", "fy_diag.py", "fy_report.py", "fy_test_report.py",
    "fy-registry.js", "fy-old-plugins.js", "fy-move.js", "fy-stick.js", "fy-shell.js", "fy-launcher.js",
    "fy-fit.js", "fy-home-kit.js", "fy-home-plugins.js", "fy-home-store.js", "fy-search.js", "fy-home-settings.js",
    "fy-api.js", "fy-notes.js", "fy-work.js", "fy-download.js", "fy-steam-asks.js", "fy-steam-news.js", "fy-headset.js", "fy-ui.js", "fy-ui-base.js", "fy-ui-layer.js", "fy-ui-choose.js", "fy-ui-text.js", "fy-ui-show.js", "fy-ui-rows.js", "fy-ui-look.js", "fy-ui-screen.js", "fy-ui-slide.js", "fy-ui-ask.js", "fy-ui-order.js", "fy-ui-color.js", "fy-ui-menu.js", "fy-ui-sections.js", "fy-pictures.js", "fy-pages.js", "fy-strings-en.js", "fy-words-home.js", "fy-optional.js", "fy-badge.js",
    "fy-home.js", "fy-home-file.js", "fy-home-remote.js", "fy-home-rights.js", "fy-home-back.js", "fy-home-background.js", "fy-news.js", "fy-modules.js", "fy-catalog.js", "fy-settings.js", "fy-report.js", "fy-picker.js", "fy-dev.js",
    "fy-page-kit.js", "fy-window-kit.js", "fy-page-results.js", "fy-versions.js",
    "fy-upstream.js", "fy-plugin-actions.js", "fy-plugins-window.js",
    "fy-settings-updates.js", "fy-settings-decky.js", "fy-settings-panel.js",
    "fy-settings-window.js", "fy-dev-window.js", "fy-try-build.js", "fy-inside.js", "fy-react-tools.js",
    "fy-store-data.js", "fy-store-job.js", "fy-store-view.js", "fy-store-panel.js", "fy-store-window.js", "fy-decky-store.js",
    "inside_steam/__init__.py", "inside_steam/answers.py", "inside_steam/calls.py", "inside_steam/careful.js",
    "inside_steam/change-part.js", "inside_steam/find-parts.js", "inside_steam/framey-room.js",
    "inside_steam/framey_plugins.py", "inside_steam/health.py", "inside_steam/home.py",
    "inside_steam/in_step.py", "inside_steam/layout-table.json", "inside_steam/layout.js", "inside_steam/left-behind.js",
    "inside_steam/line.py", "inside_steam/mistakes.js", "inside_steam/on-top.js",
    "inside_steam/own-pages.js", "inside_steam/own-windows.js", "inside_steam/page-changes.js", "inside_steam/page-entry.js", "inside_steam/page_code.py", "inside_steam/patch-list.js",
    "inside_steam/quiet-parts.js", "inside_steam/ready.py", "inside_steam/room-api.js", "inside_steam/pieces.js", "inside_steam/runs.js",
    "inside_steam/room-guards.js", "inside_steam/room-host.js", "inside_steam/room.js",
    "inside_steam/rooms.py", "inside_steam/shown.py", "inside_steam/steam-data.js",
    "inside_steam/steam-menus.js", "inside_steam/steam-tabs.js", "inside_steam/steam-windows.js", "inside_steam/whose.py",
    "inside_steam/window-scripts.js", "inside_steam/window-styles.js", "inside_steam/window_list.py", "inside_steam/window_scripts.py",
    "inside_steam/words.py",
    "fy_starters.py", "fy_guest.py", "fy_own.py", "fy_logs.py", "fy_plugin_names.py", "fy_hold.py", "fy_version_back.py", "fy_version_settings.py", "fy_versions.py", "fy_catalog_versions.py", "fy_place.py", "fy_switches.py", "fy_reopen.py", "fy_language.py", "fy-language.js", "fy-said.js", "fy-home-verdict.js",
    "fy-home-devices.js", "fy-guest.js", "fy-home-own.js", "fy-home-rename.js", "fy-home-versions.js", "fy-home-dev.js", "fy-home-logs.js",
    "words/de.json", "catalog/index.json",
    "catalog/frame-notes.json",
    "starters/cards.jsonl",
)
# fmt: on
LEGACY = MANIFEST[:4]
STAGE_MARK = b"framey-update-stage-v1\n"
SMOKE = """
import importlib.util as u, sys
s = u.spec_from_file_location("framey_smoke", sys.argv[1])
m = u.module_from_spec(s)
s.loader.exec_module(m)
bad = [n for n in m.MANIFEST if n.startswith("fy_") and n.endswith(".py") and not m.use(n[:-3])]
ok = callable(getattr(m, "main", None)) and isinstance(getattr(m, "VERSION", None), str)
print("framey-smoke-ok" if ok and not bad else "")
"""
LOCK = UPDATING = RESTART_AT = None
STARTED = False
LIVE = {}
TASKS, BG, NOTED = set(), set(), set()
WATCH, MODS = {}, {}
TAIL = collections.deque(maxlen=40)
SKIPPED = {}
CARD = CARD_TOKEN = DOUBT = UNREPAIRED = None
TOGGLES = collections.deque(maxlen=5)
CLICKS = {"untrusted": 0}
FAILS, LOGS = {}, {}
FLUSH = None
supervisor = updates = None
stopping = False
PANEL = False
UI_SURFACE = "main"
UI_RESTORE = None
SURFACES = {}
KEPT = {}
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
started_at = time.time()
now, mono, loop = time.time, time.monotonic, asyncio.get_running_loop


try:
    from fy_names import LENT, REQUIRED
except Exception:
    LENT, REQUIRED, MODS["fy_names"] = {}, {}, None


class Host:
    """What modules see: every name of this file, and one place to change shared state."""

    def __getattr__(self, name):
        return globals()[name] if name in globals() else __getattr__(name)

    def __setattr__(self, name, value):
        globals()[name] = value


host = Host()


def __getattr__(name):
    if name not in LENT:
        raise AttributeError(name)
    module = use(LENT[name])
    if module is None:
        raise AttributeError(LENT[name] + " unavailable")
    value = getattr(module, name)
    if isinstance(value, type) and hasattr(value, "host"):
        value = type(name, (value,), {"host": host})
    elif getattr(value, "__code__", None) and value.__code__.co_varnames[:1] == ("host",):
        value = functools.partial(value, host)
    globals()[name] = value
    return value


def log(*a):
    TAIL.append(" ".join(map(str, a))[:300])
    print(*a, file=sys.stderr, flush=True)


def rmtree(p):
    import shutil

    shutil.rmtree(p, ignore_errors=True)


def use(name):
    if name not in MODS:
        try:
            m = importlib.import_module(name)
            lent = [n for n in LENT if LENT[n] == name]
            missing = [n for n in (*REQUIRED.get(name, ()), *lent) if not hasattr(m, n)]
            if missing:
                raise ImportError("missing " + ", ".join(missing))
            MODS[name] = m
        except Exception as e:
            log(name, "unavailable:", e)
            MODS[name] = None
    return MODS[name]


def finite(c):
    raise ValueError(c)


def parse(s):
    try:
        v = json.loads(s, parse_constant=finite)
    except (TypeError, ValueError, RecursionError):
        return {}
    return v if isinstance(v, dict) else {}


def entries(p):
    try:
        return sorted(p.iterdir())
    except OSError:
        return []


def core_names(source, wire):
    """The files one Framey copy needs. MANIFEST alone decides if the layout checker is broken."""
    check = getattr(use("fy_core_layout"), "core_files", None)
    names = check(source, wire) if check else None
    return names if isinstance(names, tuple) else (*needs(source), "core-files.txt", "LICENSE")


def loader_ok(d):
    try:
        if _link(d):
            return False
        source = (d / "framey.py").read_bytes()
        compile(source, "framey.py", "exec")
        for name in core_names(source, (d / "core-files.txt").read_bytes()):
            path = d / name
            if not (path.is_file() and path.stat().st_size) or any(
                _link(part) for part in (path, *path.parents) if part != d.parent
            ):
                return False
    except (OSError, ValueError, SyntaxError, ImportError):
        return False
    return True


def own_work(path):
    """A git checkout may hold unsaved work, so Framey never deletes or replaces one."""
    return os.path.lexists(path / ".git")


def starts(copy):
    """Load every part of a copy in a process of its own. Nothing in it is started."""
    import subprocess

    try:
        out = subprocess.run(
            [sys.executable, "-I", "-B", "-c", SMOKE, str(copy / "framey.py")],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            check=True,
        )
    except (subprocess.SubprocessError, OSError):
        return False
    return out.stdout.rstrip().endswith(b"framey-smoke-ok")


def loader_stage_owned(path):
    """Ours if the folder is empty or its marker is ours, even one cut short by power loss."""
    try:
        if _link(path) or own_work(path):
            return False
        if any(os.path.lexists(path / name) for name in HELD):
            return False  # A person's copy. Framey takes both out of its own leftovers first.
        empty = not any(path.iterdir())
        return empty or STAGE_MARK.startswith((path / ".framey-stage").read_bytes())
    except OSError:
        return False


def mark_stage(path):
    with (path / ".framey-stage").open("wb") as f:
        f.write(STAGE_MARK)
        f.flush()
        os.fsync(f.fileno())


def unmark(path):
    """The Framey in use has no mark, so a copy that a person makes of it has none either."""
    try:
        for name in (".framey-stage", ".framey-traded"):
            (path / name).unlink(missing_ok=True)
    except OSError as e:
        log("a mark was left in", path.name + ":", e)


def clear_stage(path):
    """Delete a folder of ours, but never plugins or a store, also if they arrive meanwhile.
    Its marks go last, so a cut leaves one Framey still knows."""
    marks = (".framey-stage", ".version", TRIED)
    if any(os.path.lexists(path / name) for name in HELD):
        return log(path.name, "holds plugins or a store, so it was kept")
    for p in entries(path):
        if p.name in marks or p.name in HELD:
            continue
        if p.is_dir() and not _link(p):
            rmtree(p)
        else:
            p.unlink(missing_ok=True)
    if all(p.name in marks for p in entries(path)):
        for name in marks[1:]:  # So that ours is the very last, in whatever order rmtree works.
            (path / name).unlink(missing_ok=True)
        rmtree(path)


def mark_backup(path, known=False):
    """Framey made this copy, so it may delete it later even if a cut leaves only half of it."""
    if not own_work(path) and (known or not made(path)):
        try:
            mark_stage(path)
        except OSError as e:
            log(path.name, "could not be marked as Framey's, so it may stay:", e)


def damaged():
    """The modules Framey's window cannot open without, if they do not load."""
    return [name for name in ESSENTIAL if use(name) is None]


def app_kept_out(wait=0):
    """The Framey App's lock, as fy_app_lock.held gives it. Without that part it cannot be checked:
    then a copy may be moved, or a missing folder would stop every repair, but never deleted.
    """
    part = use("fy_app_lock")
    return part.held(host, wait) if part else contextlib.nullcontext()


def leftovers(held=True):
    """Only the stage, if the lock could not be checked: an older copy may then be in use."""
    L = ROOT.resolve()
    names = (sib(".new"), *(L.parent.glob(L.name + ".aside*") if held else ()))
    return [p for p in names if os.path.lexists(p)]


def clear(stages):
    """Delete those that are ours. What cannot be deleted stays, in nobody's way."""
    for stage in stages:
        try:
            if loader_stage_owned(stage):
                clear_stage(stage)
            else:
                log("loader recovery kept unrecognised staging folder:", stage.name)
        except OSError as e:
            log(stage.name, "could not be deleted:", e)


def heal_loader():
    """Repair Framey's own folder. True means the files under this process were replaced."""
    L, bak, unfinished = ROOT.resolve(), sib(".bak"), use("fy_unfinished_install")
    if unfinished:
        unfinished.finish_resets(CONF.parent / "plugins", log)
    if not (bak.is_dir() or sib(".next").is_dir() or leftovers()):
        unmark(L)
        return False
    for wait in (0, APP_WAIT):
        with app_kept_out(wait) as held:
            if held is not False:
                return heal(L, bak, held, unfinished)
        if loader_ok(L) and not damaged():
            log("the Framey App is still installing, so the older copies were left alone")
            return False
    raise OSError(APP_BUSY)


def heal(L, bak, held, unfinished):
    new, note, first = sib(".new"), L / ".framey-traded", sib(FIRST)
    if note.is_file() and new.is_dir() and note.read_bytes() == b"%d" % new.lstat().st_ino:
        carry(new, L)  # The power went while an update was put in place.
        # Remains, or a damaged Framey that was repaired, never take the place of a copy that works.
        (put_away if loader_ok(bak) and not loader_ok(new) else keep_replaced)(new, held)
    if (first / ".framey-stage").is_file():
        carry(first, L)  # The power went on the way back to 1.0.1.
        if unfinished:  # The App may have put a plugin in place before this start.
            unfinished.part_ways(L, first, made, functools.partial(put_away, first, held), log)
            clash(first, L)  # Drops a folder that has become empty.
    unmark(L)
    whole, both, restored = loader_ok(L), clash(L, bak), False
    if bak.is_dir() and (not whole or damaged()):
        if own_work(L):
            log("Framey is damaged, but its folder is a git checkout, so it was left as it is")
        elif not both and loader_ok(bak) and starts(bak):
            back(L, bak, held)
            restored, whole = True, loader_ok(L)
    # After back(), which refuses to work once both Framey and its backup hold plugins.
    fetched = unfinished and unfinished.bring_back(L, sib(".next"), bak, held, log)
    if bak.is_dir():
        # Also into a damaged Framey: while the backup holds them, nothing can replace it.
        if not fetched:
            carry(bak, L)
        _link(L / "plugins") or (L / "plugins").mkdir(exist_ok=True)
    if unfinished and held:
        unfinished.part_ways(L, bak, made_backup, functools.partial(drop_bad_backup, held), log)
    clear(leftovers() if whole and held else ())
    return restored


def _link(p):
    return p.is_symlink() or getattr(p, "is_junction", lambda: False)()


def recover():
    """Finish what an interrupted swap left behind. True means Framey's own files were replaced."""
    global UNREPAIRED
    try:
        if heal_loader():
            return True  # The start that follows does the rest.
    except Exception as e:
        log("recover loader failed:", e)
        UNREPAIRED = "Framey could not repair itself when it started: %s." % (
            str(e).rstrip(".") or type(e).__name__
        )
    try:
        # Only an interrupted install leaves such names, and a linked plugin keeps them elsewhere.
        if any(p.name.startswith(".") or _link(p) for p in entries(PLUGINS)):
            host.recover_plugins()
    except Exception as e:
        log("recover plugins failed:", e)
    return False


def spawn(coro):
    t = asyncio.create_task(coro)
    BG.add(t)
    t.add_done_callback(BG.discard)
    t.add_done_callback(lambda f: f.cancelled() or f.exception())
    return t


def upd():
    part = use("fy_updates")
    return part.shared(host) if part else None


PINS = {}


def fetch(url, headers=None, hosts=None, limit=5_000_000, progress=None, to=None):
    part = use("fy_fetch")
    if part:
        return part.fetch(host, url, headers, hosts, limit, progress, to)
    data = plain_fetch(url, headers, limit)
    if to is None:
        return data
    to.write(data)
    return to


async def download(fn, *a):
    part = use("fy_fetch")
    return await (part.download if part else asyncio.to_thread)(fn, *a)


def plain_fetch(url, headers, limit):
    """Only from GitHub, and only while fy_fetch is broken: enough to download its replacement."""
    import urllib.request

    def allowed(address):
        parts = urllib.parse.urlsplit(address)
        return parts.scheme == "https" and parts.hostname in GITHUB

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not allowed(newurl):
                raise OSError("redirected to a host that is not allowed")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    end, data = time.monotonic() + FETCH_S, b""
    if not allowed(url):
        raise OSError("fy_fetch unavailable")
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.build_opener(Stay).open(request, timeout=10) as r:
        while chunk := r.read1(65536):
            data += chunk
            if len(data) > limit:
                raise ValueError("download too large")
            if time.monotonic() > end:
                raise TimeoutError("download too slow")
        if r.length:
            raise ValueError("download incomplete: the connection closed early")
    return data


async def sync_disk():
    n = use("fy_net")
    if n:
        await n.sync_disk()


def open_package(data, key):
    """A zip, as bytes or an open file, whose every path and size is safe, with KEY at its top:
    (zip, entries, top folder)."""
    import zipfile

    file = data if hasattr(data, "seek") else io.BytesIO(data)
    if file.seek(0, 2) > ARCHIVE_MAX:
        return {"error": "zip over %d MB" % (ARCHIVE_MAX // 1_000_000)}
    try:
        z = zipfile.ZipFile(file)
    except zipfile.BadZipFile:
        return {"error": "not a zip"}
    if any(i.orig_filename != i.filename for i in z.infolist()):
        return {"error": "zip has ambiguous entry names"}
    infos = {i.filename: i for i in z.infolist() if not i.filename.endswith("/")}
    names = list(infos)
    if len(z.infolist()) > ENTRIES or any(
        n.startswith("/")
        or "\\" in n
        or len(n.split("/")) > DEPTH
        or any(x in ("", ".", "..") for x in n.split("/"))
        for n in names
    ):
        return {"error": "zip has unsafe paths or too many files"}
    sizes = [i.file_size for i in infos.values()]
    if max(sizes, default=0) > ENTRY_MAX or sum(sizes) > TOTAL_MAX:
        return {"error": "zip too large unpacked"}
    base = ""
    if key not in names:
        tops = {n.split("/")[0] for n in names}
        if len(tops) != 1 or next(iter(tops)) + "/" + key not in names:
            return {"error": "no " + key}
        base = next(iter(tops)) + "/"
    return z, infos, base


def read(f, n=2048):
    try:
        with open(f, "rb") as h:
            return h.read(n).decode("utf-8", "replace").strip()
    except OSError:
        return ""


def newest():
    """Framey's own newest release: its tag and commit. A repair cannot rely on fy_github."""
    at, agent = "https://api.github.com/repos/%s/%s/" % LOADER_REPO, {"User-Agent": "Framey"}
    tag = parse(fetch(at + "releases/latest", agent)).get("tag_name")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", str(tag)):
        raise ValueError("unexpected reply from GitHub")
    sha = fetch(at + "commits/" + tag, {**agent, "Accept": "application/vnd.github.sha"})
    sha = sha.decode("ascii", "replace").strip()
    if not SHA.fullmatch(sha):
        raise ValueError("unexpected reply from GitHub")
    return tag, sha


def archive(owner, repo, sha, progress=None, to=None):
    url = "https://github.com/%s/%s/archive/%s.zip" % (owner, repo, sha)
    return fetch(url, {"User-Agent": "Framey"}, None, ARCHIVE_MAX, progress, to)


def why(e):
    part = use("fy_github")
    return part.why(e) if part else str(e) or type(e).__name__


def loader_sha():
    v = read(ROOT / ".version", 64)
    return v if SHA.fullmatch(v) else ""


def sib(sfx):
    L = ROOT.resolve()
    return L.with_name(L.name + sfx)


def emptied(folder):
    """rmdir removes only an empty folder, never a link or anything a person has in it."""
    try:
        folder.rmdir()
    except OSError:
        return False
    return True


def clash(L, bak):
    """True when both hold plugins or a store. An empty folder on either side gives way."""
    both = [k for k in HELD if os.path.lexists(L / k) and os.path.lexists(bak / k)]
    if own_work(bak):
        return bool(both)
    return any([not (emptied(bak / k) or emptied(L / k)) for k in both])


def carry(source, target):
    """Plugins and store move along in one rename each, unless the target has its own."""
    for k in HELD:
        if os.path.lexists(source / k) and (emptied(target / k) or not os.path.lexists(target / k)):
            (source / k).rename(target / k)


def inside_itself():
    """Why nothing may replace this folder, if plugins are in it behind a link. None: cannot tell."""
    part = use("fy_setup")
    return part.refusal(ROOT.resolve()) if part else None


def back(L, bak, held=None):
    """Put the backup in Framey's place, with the plugins. The caller holds the App's lock."""
    if clash(L, bak):
        raise OSError("loader and backup both hold plugins or store; not rolling back")
    kind = ".aside" if inside_itself() == {} else ".before-framey"
    carry(L, bak)
    aside = put_away(L, kind == ".aside" and made(L), kind) if L.exists() else None
    try:
        bak.rename(L)
    except OSError:
        if aside:
            aside.rename(L)
        carry(bak, L)
        raise
    unmark(L)
    if aside:
        carry(aside, L)  # An older App knows no lock, and may have moved them back meanwhile.
        clear([aside] if held else ())


def needs(src):
    import ast

    try:
        for n in ast.parse(src).body:
            if isinstance(n, ast.Assign) and any(
                getattr(t, "id", "") == "MANIFEST" for t in n.targets
            ):
                v = ast.literal_eval(n.value)
                if isinstance(v, (tuple, list)) and all(isinstance(x, str) for x in v):
                    return v
    except (SyntaxError, ValueError):
        pass
    return LEGACY


def made(path):
    """Framey put this copy here: it has our version file or marker, and it is not a checkout."""
    if _link(path) or own_work(path) or not path.is_dir():
        return False
    return (path / ".version").is_file() or loader_stage_owned(path)


def made_backup(bak):
    """A person may use the same name for a copy of their own, and that is not ours to delete."""
    return made(bak) or bak.is_dir() and not own_work(bak) and loader_ok(bak)


def drop_bad_backup(held=None):
    """Make room if the backup holds plugins that Framey has too. True if it works: use it instead."""
    bak = sib(".bak")
    if not made_backup(bak):
        return None
    if any(os.path.lexists(bak / k) and not (ROOT / k).exists() for k in HELD):
        return loader_ok(bak)  # A start brings these back into Framey. It says why if it cannot.
    if not clash(ROOT, bak) and loader_ok(bak) and starts(bak):
        return True
    if any(os.path.lexists(bak / k) for k in HELD):
        put_away(bak, held)


def keep_replaced(old, held):
    """The copy just replaced becomes the backup, unless it was only tried. Returns where an older one went."""
    bak, gone = sib(".bak"), None
    if old == sib(".new") and (old / TRIED).is_file() and loader_ok(bak):
        return put_away(old, held) and None
    if os.path.lexists(bak):
        gone = put_away(bak, held and ((bak / ".version").is_file() or not entries(bak)))
    try:
        old.rename(bak)
    except OSError:
        if gone:
            gone.rename(bak)
        raise
    mark_backup(bak)
    return gone


def put_away(copy, may_go, kind=".before-framey"):
    """Rename a copy, and return its new path. If it may go, clear() deletes it later."""
    may_go = may_go and not any(os.path.lexists(copy / k) for k in HELD)
    if may_go:
        mark_backup(copy, True)
        kind = ".aside"
    names = (sib(kind + (n and "-%d" % n or "")) for n in range(1000))
    gone = next(p for p in names if not os.path.lexists(p))
    copy.rename(gone)
    if not may_go:
        log("a copy that Framey may not delete was kept as", gone.name)
    return gone


def no_room():
    """Why Framey cannot be replaced now, if so."""
    if os.path.lexists(sib(".new")) and not loader_stage_owned(sib(".new")):
        return {"error": "Framey staging folder is occupied; existing files were kept"}
    return bak_busy()


def bak_busy():
    bak = sib(".bak")
    if os.path.lexists(bak) and not made_backup(bak):
        return {"error": NOT_FRAMEY % bak.name}
    if any(os.path.lexists(bak / name) for name in HELD):
        return {"error": STILL_THERE}
    return inside_itself() or None


async def loader_step(job, stage, state, error=None, measured=None):
    if job:
        await job.emit(stage, state, error, measured)


async def install_loader(tag, sha, repair=False, tried=False):
    L, new, bak, was = ROOT.resolve(), sib(".new"), sib(".bak"), loader_sha()
    if no_room():
        return no_room()
    u = None if repair else upd()
    job = u._job("_loader", use("fy_updates").STAGES) if u else None
    await loader_step(job, "check", "ok")
    try:
        if sha == was and not repair:
            return {"current": True}
        await loader_step(job, "download", "running")
        data = await download(archive, *LOADER_REPO, sha, job.progress if job else None)
    except Exception as e:
        await loader_step(job, "download", "fail", why(e))
        return {"error": why(e)}
    await loader_step(job, "download", "ok", job.measured() if job else None)
    await loader_step(job, "verify", "running")
    v = open_package(data, "framey.py")
    if isinstance(v, dict):
        await loader_step(job, "verify", "fail", v.get("error"))
        return v
    await loader_step(job, "verify", "ok")
    z, infos, base = v

    def fill(stage):
        if base + ".framey-stage" in infos:
            raise ValueError("package uses a reserved staging marker")
        if base + "core-files.txt" not in infos:
            raise ValueError("it is too old for this. Versions and notes has the way back")
        source = z.read(infos[base + "framey.py"])
        for name in core_names(source, z.read(infos[base + "core-files.txt"])):
            info = infos.get(base + name)
            if info is None:
                raise ValueError("the core package has no " + name)
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(z.read(info))
            if name.endswith(".py"):
                compile(z.read(info), name, "exec")
        (stage / ".version").write_text(sha)
        if tried:
            (stage / TRIED).write_text(tag)
        if not starts(stage):
            raise ValueError("the new loader does not start")

    with app_kept_out() as held:
        # The App may have worked during the download, so look again.
        bad = {"error": APP_BUSY} if held is False else no_room()
        if not bad and loader_sha() != was:
            bad = {"error": "Framey was changed meanwhile; check for updates again"}
        if bad:
            await loader_step(job, "unpack", "fail", bad["error"])
            return bad
        at = "unpack"
        try:
            await loader_step(job, "unpack", "running")
            clear(leftovers(held))
            new.mkdir(mode=0o700)
            mark_stage(new)
            work = asyncio.get_running_loop().run_in_executor(None, fill, new)
            try:
                await asyncio.shield(work)
            finally:  # Being stopped does not stop the thread, and it would make the folder again.
                await asyncio.wait([work])
            await sync_disk()
            await loader_step(job, "unpack", "ok")
            at = "swap"
            await loader_step(job, "swap", "running")
            part = use("fy_unfinished_install")
            old = new if part and part.trade_places(L, new) else bak
            if old == bak and tried and (L / TRIED).is_file():
                raise ValueError("Roll back first, then try this one")
            # Only without that trade can a power cut leave no Framey, until the App tidies up.
            gone = keep_replaced(L, held) if old == bak else None
            try:
                if old == bak:
                    new.rename(L)
                carry(old, L)
                _link(L / "plugins") or (L / "plugins").mkdir(exist_ok=True)
                if old == new:
                    await sync_disk()
                    keep_replaced(new, held)
            except Exception:
                back(L, old, held)
                if gone:
                    gone.rename(bak)
                raise
            unmark(L)
            await loader_step(job, "swap", "ok")
        except Exception as e:
            await loader_step(job, at, "fail", str(e) or type(e).__name__)
            return {"error": "Framey update not applied: " + (str(e) or type(e).__name__)}
        finally:
            clear(leftovers(held))
    await loader_step(job, "reload", "ok")
    return {"ok": "framey", "tag": tag, "restart": True}


async def loader_update(arg):
    candidate = arg.get("candidate") if isinstance(arg, dict) else None
    if candidate is not None and not (
        isinstance(candidate, dict)
        and isinstance(candidate.get("tag"), str)
        and SHA.fullmatch(str(candidate.get("commit")))
    ):
        return {"error": "Invalid Framey release selection; check for updates again"}
    repair = isinstance(arg, dict) and arg.get("repair") is True
    if repair and not inside_itself():
        with app_kept_out() as held:
            if held is False:
                return {"error": APP_BUSY}
            if await asyncio.to_thread(drop_bad_backup, held):
                return {"error": GO_BACK}
    u = None if repair or not use("fy_github") else upd()
    if bak_busy():
        return bak_busy()
    try:
        if u:
            found = await u.loader_pick(isinstance(arg, dict) and arg.get("confirm") is True)
            if "commit" not in found:
                return found
            tag, sha = found["tag"], found["commit"]
        else:
            tag, sha = await asyncio.to_thread(newest)
    except Exception as e:
        return {"error": why(e)}
    if candidate is not None and (candidate["tag"], candidate["commit"]) != (tag, sha):
        return {"error": "Framey release changed; check for updates again"}
    return await install_loader(tag, sha, repair)


async def loader_done(_):
    """Must stay in this file: after a repair, the running Framey still has the damaged parts."""
    bak = sib(".bak")
    if not bak.is_dir():
        return {"error": "nothing to finish"}
    with app_kept_out() as held:
        if held is False:
            return {"error": APP_BUSY}
        if bak_busy():
            return bak_busy()
        put_away(bak, held)
        clear(leftovers() if held else ())
    return {"ok": True}


def kept_works():
    """If framey.bak is whole. Reading it takes 0.1 s, so the answer is kept until that copy changes."""
    bak = sib(".bak")
    try:
        looks = [(p.stat().st_ino, p.stat().st_ctime_ns) for p in (bak, bak / "framey.py")]
    except OSError:
        return False
    if KEPT.get("looks") != looks:
        KEPT.update(looks=looks, works=loader_ok(bak))
    return KEPT["works"]


def first():
    """The part that brings 1.0.1 back, if it can. A working copy of a newer Framey comes before it."""
    part = use("fy_from_first")
    return part if part and part.whole(ROOT) and not kept_works() else None


async def loader_roll(which):
    """Go back to the copy in framey.bak, or to 1.0.1 if WHICH is "first"."""
    bak = sib(".bak")
    old = first() if which == "first" and not loader_ok(bak) else None
    if not old and (which == "first" or not bak.is_dir()):
        return {"error": "nothing to roll back"}
    with app_kept_out() as held:
        if held is False or inside_itself():
            return inside_itself() or {"error": APP_BUSY}
        if not old and not (loader_ok(bak) and await asyncio.to_thread(starts, bak)):
            return {"error": BAD_BACKUP}
        try:
            if old:
                bak = sib(FIRST)
                await asyncio.to_thread(old.lay_beside, host, bak, held)
                await sync_disk()
            back(ROOT.resolve(), bak, held)
        except OSError as e:
            clear([bak] if old and os.path.lexists(bak) else ())
            return {"error": "roll back failed: " + (str(e) or "error")}
    return {"ok": "framey", "restart": True}


def restart():
    import subprocess

    quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
    command = ["systemctl", "--user", "restart", "framey.service"]
    subprocess.Popen(command, start_new_session=True, **quiet)


async def rescue(broken, stop):
    """Without its window Framey still runs: it says why in Steam and offers a repair there."""
    log("Framey's window cannot open; damaged:", ", ".join(broken))
    card = use("fy_rescue")
    await (card.run_until(host, broken, stop) if card else stop.wait())


async def start_rest(stop):
    """Everything but the button. Without a window, the repair card says so in Steam."""
    try:
        await host.start_parts()
    except Exception as e:
        log("startup failed:", e)
        host.UNREPAIRED = UNREPAIRED or "Framey could not start completely: %s." % e
    try:
        host.start_surface_watches()
    except Exception as e:
        log("the window could not be started:", str(e) or type(e).__name__)
        await rescue(["fy_surface"], stop)
        stop.set()


async def main():
    import signal

    global stopping
    if recover():
        # This process still holds modules of the copy that was just replaced.
        log("Framey was damaged and its previous version is back; starting again")
        return
    stop = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set)
    lost = damaged()
    # The window opens without fy_startup too. That is better than waiting for a card that cannot come.
    if lost and (lost != ["fy_startup"] or ((card := use("fy_rescue")) and card.readable(host))):
        return await rescue(lost, stop)
    # Without fy_startup a normal stop could not clear the count of failed starts, so nothing is counted.
    minute = None if lost else use("fy_first_minute")
    if minute and await minute.went_back(host):
        return  # 1.0.1 starts next.
    # The button comes first. Whatever else is slow to start, or fails, cannot hold it back.
    button = asyncio.ensure_future(
        host.watch(
            "bar",
            lambda u: host.overlay_key(u, "valve.steam.gamepadui.bar"),
            host.bar_code,
            "typeof window.FYBar",
        )
    )
    rest = asyncio.ensure_future(start_rest(stop))
    try:
        await stop.wait()
    finally:
        stopping = True
        rest.cancel()
        try:
            await host.down()  # Clears Steam's pages, so the button's connection ends after it.
        except Exception as e:
            log("shutdown failed:", str(e)[:200])
        tasks = [button, *TASKS, *BG]
        for task in tasks:
            task.cancel()
        try:
            await asyncio.wait_for(asyncio.gather(rest, *tasks, return_exceptions=True), 3)
        except asyncio.TimeoutError:
            log("shutdown task cleanup timed out")


def main_entry():
    host.SYSTEM = pathlib.Path("/")
    with contextlib.suppress(Exception):  # Missing or damaged: Framey starts all the same.
        use("fy_give_back").keep_small()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(main())
    loop.close()
    for stream in (sys.stdout, sys.stderr):
        stream.flush()
    os._exit(0)


if __name__ == "__main__":
    main_entry()
