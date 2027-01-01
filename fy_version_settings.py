"""What becomes of a plugin's settings when its version changes, back and forward. They are never thrown away.

Makers number their versions as they like, so Framey does not guess which of two is newer. It keeps two rules instead:

1. A copy unless we know better. Before another version takes the place, the settings of now are laid in the copy of the
   version that goes, and get a folder of their own beside the plugin's settings, ID.settings-VERSION. No folder is made
   only when the very same package is put back, or for an ordinary update: the newest one of the list that the plugin came
   from, not picked by the person, with neither a smaller number nor a smaller data_version. See make_way.
2. One function gives settings up, and it looks first. See give_up. It deletes only what the plugin has now, or what lies in
   another folder already. Everything else gets a folder, by a rename, because the drive may be full.

The settings in a folder come back with the copy that they belong to, or with an update to that version or a later one, when
the two versions do not share their settings. Otherwise they stay there, and the plugin's page says so. The newest MOST
folders stay, and the one that waits: see tidy. That, "Delete its settings too" and Reset are the only ways to lose them.

Front door: still around any exchange of a plugin's files, or end before it; make_way before any version is put in place;
lay, laid, let_be, later, wait and drop for the copy that is set aside; note, named and belongs to look into it; bring,
put_back, keep_changes, arrived and tidy for fy_version_back; coming for the first start of an update; closed and carry for
files that Framey may not read; aside for the page; stay when a plugin is removed; purge when it goes with its settings, and
reset when a person threw them away.
"""

import asyncio
import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

import fy_hold
import fy_pkg
import fy_store
from fy_receipts import CatalogError, build_of
from fy_update_words import UpdateError

SETTINGS = ".framey-settings"  # In a copy that is set aside: NOTE, and the plugin's settings folder as "config".
NOTE = "note.json"
MOST = 10  # So many folders of one plugin stay.
# An ordinary update copies no more than this: a larger folder is no longer settings alone.
MOST_BYTES, MOST_FILES = 4_000_000, 400
# But where the version that comes may be an older one, or others wait to come back, a larger folder is copied too: a cache
# must not stand in their way. Beyond this nothing is changed, because that version might throw them away.
FAR_BYTES, FAR_FILES = 200_000_000, 20_000
NOT_COPIED = "Its settings of now could not be copied, so nothing was changed. They are too large, or the storage is full."
NOT_READ = "Its settings of now could not be copied, so nothing was changed. Framey may not read one of the files."
RUNS = "This plugin is just starting or stopping, so nothing was changed. Try again shortly."


def meta(folder):
    found = fy_store.read_json(Path(folder) / "plugin.json", None, 65536)
    return found if isinstance(found, dict) else {}


def data_version(folder):
    found = meta(folder).get("data_version")
    return found if type(found) is int and found >= 0 else 0


def _config(host, pid):
    return fy_store.dirs(pid, home=host.HOME).config


def _small(folder, bytes_, files):
    for root, _, names in os.walk(folder):
        for name in names:
            files -= 1
            bytes_ -= (Path(root) / name).lstat().st_size
            if bytes_ < 0 or files < 0:
                return False
    return True


def _special(folder, names):
    """Sockets and the like are not copied. A link is, as a link."""
    paths = [Path(folder) / name for name in names]
    return [p.name for p in paths if not (p.is_symlink() or p.is_file() or p.is_dir())]


def _copy(source, target, but=()):
    """Without a source the plugin had no settings, which is a state as good as any. `but`: these are left out."""

    def out(folder, names):
        return {*_special(folder, names), *(x for x in names if Path(folder) / x in but)}

    if Path(source).is_dir() and source not in but:
        shutil.copytree(source, target, symlinks=True, ignore=out)
    else:
        Path(target).mkdir(mode=0o700)


def closed(folder):
    """What Framey may not read in it. A program with administrator rights can make such a file."""
    if not os.path.isdir(folder):
        return []
    if not os.access(folder, os.R_OK | os.X_OK):
        return [Path(folder)]
    found = []
    for root, folders, files in os.walk(folder):
        for name in (*folders, *files):
            path = Path(root) / name
            plain = not path.is_symlink() and (path.is_dir() or path.is_file())
            if plain and not os.access(path, os.R_OK | (os.X_OK if path.is_dir() else 0)):
                found.append(path)
    return found


def carry(source, config):
    """What Framey may not read has no copy, so it moves from `source`, which goes, into `config`. An OSError when it
    cannot. Then `source` must stay."""
    for path in closed(source):
        home = config / path.relative_to(source)
        if not os.path.lexists(home):
            home.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.rename(home)
        elif path == source:
            raise PermissionError(errno.EACCES, "not readable", str(path))


def note(folder):
    """What Framey wrote about the settings in a copy that was set aside, or {}."""
    found = fy_store.read_json(Path(folder) / SETTINGS / NOTE, None, 65536)
    return found if isinstance(found, dict) else {}


def _write(folder, found):
    fy_store.write_json_atomic(Path(folder) / SETTINGS / NOTE, found)


def elsewhere(host, pid):
    """A plugin that runs with administrator rights as a whole has its settings with the part for them."""
    admin = host.use("fy_admin")
    return bool(admin) and admin.has(host, pid) == admin.BACKEND


@contextlib.contextmanager
def _of_now(host, pid):
    """The folder with the settings of now. Those that lie with the part for administrator rights are fetched for this."""
    config = _config(host, pid)
    if not elsewhere(host, pid):
        yield config
        return
    room = config.with_name(".drop-_theirs")  # No plugin's name. The next start clears it away.
    shutil.rmtree(room, ignore_errors=True)
    try:
        room.mkdir(mode=0o700, parents=True)
        theirs = {x: str(room / x) for x in ("config", "data")}
        host.use("fy_admin").copy_settings(host, pid, theirs)
        yield room / "config"
    finally:
        shutil.rmtree(room, ignore_errors=True)


def lay(host, pid, folder, far=False, now=None):
    """Put the settings of now into the copy in `folder`; False when they are not there afterwards. One can still go back
    then, so nothing here is an error. `far`: also large ones. `now`: where they lie, if not in their place."""
    if note(folder).get("untried"):
        return False  # It never started, so those that lie there are still its own. See wait.
    place = Path(folder) / SETTINGS
    try:
        drop(host, pid, folder)
    except OSError as error:
        host.log("plugin", pid, "older settings stay beside the other version:", error)
        return False
    try:
        config = now or _config(host, pid)
        whole = bool(now) or not (elsewhere(host, pid) or config.is_symlink())
        far = far or waiting(host, pid)
        most = (FAR_BYTES, FAR_FILES) if far else (MOST_BYTES, MOST_FILES)
        if whole and config.is_dir() and not _small(config, *most):
            host.log("plugin", pid, "its settings are too large to keep beside the other version")
            whole = False
        place.mkdir(mode=0o700)
        if whole and config.is_dir():
            theirs = closed(config)
            if config in theirs:
                raise PermissionError(errno.EACCES, "not readable", str(config))
            _copy(config, place / "config", theirs)  # Those stay where they are. See carry.
        about = {"state": host.module_state(pid), "failed": pid in host.FAILS}
        about |= {"settings": whole, "held": fy_hold.held(host, pid)}
        # Last, so that half a copy never counts. An update of its own source: this is surely the older one of the two.
        _write(folder, {**about, "updated": fy_hold.updates(pid)})
        return whole
    except (OSError, ValueError, shutil.Error) as error:
        host.log("plugin", pid, "its settings were not kept beside the other version:", error)
        shutil.rmtree(place, ignore_errors=True)  # Half a copy.
        return False


def laid(folder):
    """Whether the settings of now lie in the copy in `folder`, after lay or make_way."""
    about = note(folder)
    return about.get("settings") is True and not about.get("untried")


def later(folder):
    """The person goes back from the version in `folder`, so it stays the newer one of the two, whatever its number says."""
    _write(folder, {**note(folder), "later": True})


def named(host, pid, folder):
    """The folder of settings that belongs to this copy and waits for it, or None."""
    name = note(folder).get("folder")
    if not isinstance(name, str) or not name.startswith(pid + ".settings-") or "/" in name:
        return None
    path = _config(host, pid).with_name(name)
    return path if path.is_dir() and not path.is_symlink() else None


def _copies(host, pid):
    """Where the copy from before lies: in its place, or in one of the two that fy_update_keep gives it during an update."""
    live = Path(host.PLUGINS) / pid
    return [live.with_name(n % pid) for n in (".old-%s", ".hold-%s", ".stage-%s.kept")]


def waiting(host, pid, copies=None):
    """(copy, folder) of the settings that belong to the copy from before, or None."""
    found = ((copy, named(host, pid, copy)) for copy in copies or _copies(host, pid))
    return next((both for both in found if both[1]), None)


def belongs(copy, live):
    """Whether the settings that lie with `copy` come back with it. Otherwise it goes on with those of the version in `live`."""
    return bool(note(copy).get("went")) or data_version(copy) != data_version(live)


def _others(host, pid):
    config = _config(host, pid)
    found = config.parent.glob(pid + ".settings-*") if config.parent.is_dir() else ()
    return [p for p in found if p.is_dir() and not p.is_symlink()]


def aside(host, pid):
    """The newest folder of settings that no copy brings back any more, as a person writes it, and how many more there are.
    "" without any."""
    found = _others(host, pid)
    if found and (waits := waiting(host, pid)):
        found = [p for p in found if p != waits[1]]
    if not found:
        return ""
    newest = max(found, key=lambda p: p.stat().st_ctime_ns)
    more = " (+%d)" % (len(found) - 1) if len(found) > 1 else ""
    return "~/" + str(newest.relative_to(Path(host.HOME))) + more


def purge(host, pid):
    """The person deletes the plugin's settings. Returns the names of folders that could not be deleted."""
    for path in _others(host, pid):
        shutil.rmtree(path, ignore_errors=True)
    return [p.name for p in _others(host, pid)]


def _files(folder):
    """{path in it: how large}, without reading any."""
    paths = Path(folder).rglob("*") if Path(folder).is_dir() else ()
    return {
        str(p.relative_to(folder)): p.lstat().st_size if p.is_file() or p.is_symlink() else -1
        for p in paths
    }


def _content(folder):
    """The same for two folders with the same files in them. "" without any."""
    if not _files(folder):
        return ""
    found = hashlib.sha256()
    for path in sorted(Path(folder).rglob("*")):
        data = b""
        if path.is_symlink():
            data = os.fsencode(os.readlink(path))
        elif path.is_file():
            with path.open("rb") as file:
                data = hashlib.file_digest(file, "sha256").digest()
        found.update(repr((str(path.relative_to(folder)), data)).encode())
    return found.hexdigest()


def _same(one, other):
    """Whether two folders hold the same. What cannot be read cannot be compared, so it counts as different."""
    try:
        if closed(one) or closed(other) or _files(one) != _files(other):
            return False
        return _content(one) == _content(other)
    except OSError:
        return False


def _twin(host, pid, source):
    """A folder beside the plugin's settings that holds the same as `source`, or None."""
    return next((p for p in _others(host, pid) if p != source and _same(p, source)), None)


def _free(host, pid, version):
    """A name that no folder has yet."""
    version = re.sub(r"[^0-9A-Za-z.+-]", "", str(version or ""))[:40]
    name = "%s.settings-%s" % (pid, version or "before")
    names = (name, *("%s-%d" % (name, n) for n in range(2, 1000)))
    config = _config(host, pid)
    config.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return next(p for p in map(config.with_name, names) if not os.path.lexists(p))


def give_up(host, pid, path, version=""):
    """The settings in `path` lie with a copy that goes, or in a folder that nobody waits for any more. This is the one place
    that deletes such settings, and only those that the plugin has now, or that lie in another folder too.

    Otherwise a folder stays where it is, and the others get one: of the plugin's `version`, by a rename. Returns that
    folder, or None. An OSError when they cannot get one. Then they are where they were."""
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        return None
    empty = not closed(path) and not any(path.iterdir())
    if empty or _same(path, _config(host, pid)) or _twin(host, pid, path):
        shutil.rmtree(path, ignore_errors=True)
        return None
    if path in _others(host, pid):
        return path
    free = _free(host, pid, version)
    try:
        path.rename(free)
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        _copied(host, pid, path, free)  # The plugins lie on another drive.
        shutil.rmtree(path, ignore_errors=True)
    return free


def _none_gone(now, then):
    """Whether each file and each setting of `then` is still in `now`, whatever it says today. A person changes settings; a
    version that throws them away, at its start or later, leaves some out."""
    if not _files(then).keys() <= _files(now).keys():
        return False
    one, other = (fy_store.read_json(x / "settings.json", None, MOST_BYTES) for x in (now, then))
    return not isinstance(other, dict) or isinstance(one, dict) and other.keys() <= one.keys()


def drop(host, pid, folder):
    """The settings that lie in the copy in `folder` mean nothing any more: that copy goes, or is the installed one now."""
    about, place = note(folder), Path(folder) / SETTINGS
    # Half a copy has no note. And whoever went on with them after an ordinary update has them, or changed them since.
    went_on = about.get("taken_over") and fy_hold.updates(pid)
    if about and not (went_on and _none_gone(_config(host, pid), place / "config")):
        try:
            give_up(host, pid, place / "config", meta(folder).get("version"))
        except OSError:
            _write(folder, {"settings": False})  # They lie there, but are not those of now.
            raise
    shutil.rmtree(place, ignore_errors=True)


def tidy(host, pid):
    """Only the newest folders stay, and the one that waits to come back. Call it when a change has worked."""
    waits = (waiting(host, pid) or [None, None])[1]
    found = sorted(_others(host, pid), key=lambda p: p.stat().st_ctime_ns, reverse=True)
    for path in [p for p in found if p != waits][MOST:]:
        shutil.rmtree(path, ignore_errors=True)


def _by_number(one, other):
    """Whether version `one` is older than `other`, or None when the numbers do not say it. Makers forget to change them."""
    one, other = fy_pkg.parse_version(one), fy_pkg.parse_version(other)
    return one < other if one and other and one != other else None


def _very_same(new, live):
    """Whether it is the same package, put back clean."""
    return bool(build_of(new)) and build_of(new) == build_of(live) or _same(new, live)


def _ordinary(pid, new, live):
    """Whether it is an update as its own source offers it, and nothing says that it is an older version."""
    known = _by_number(*(meta(x).get("version") for x in (new, live)))
    return fy_hold.updates(pid) and not known and data_version(new) >= data_version(live)


def _copied(host, pid, source, free):
    """`source` becomes the folder `free`, whole or not at all."""
    half = _config(host, pid).with_name(".drop-" + pid)  # The next start clears this away.
    shutil.rmtree(half, ignore_errors=True)
    try:
        _copy(source, half)
        os.sync()
        half.rename(free)
    except (OSError, shutil.Error):
        shutil.rmtree(half, ignore_errors=True)
        raise


def _give_room(host, pid, source, version):
    """The settings in `source`, of the plugin's `version`, get a folder of their own, or have one already. None when
    there are none."""
    if source == _config(host, pid) and (theirs := closed(source)):
        return _move_out(host, pid, theirs, version)
    if not Path(source).is_dir() or not any(Path(source).iterdir()):
        return None
    if twin := _twin(host, pid, source):
        os.utime(twin)  # It counts as new again: see tidy.
        return twin
    if not _small(source, FAR_BYTES, FAR_FILES):
        raise OSError("too large")
    free = _free(host, pid, version)
    _copied(host, pid, source, free)
    return free


def _move_out(host, pid, theirs, version):
    """What Framey may not read cannot be copied. So the settings as they are become the folder, by a rename, and the plugin
    goes on with a copy of the rest. It could not read those files either."""
    config, half = _config(host, pid), _config(host, pid).with_name(".drop-" + pid)
    if config.is_symlink():
        raise PermissionError(errno.EACCES, "not readable", str(theirs[0]))
    if not _small(config, FAR_BYTES, FAR_FILES):
        raise OSError("too large")
    shutil.rmtree(half, ignore_errors=True)
    free = _free(host, pid, version)
    try:
        _copy(config, half, theirs)
        os.sync()
        config.rename(free)
    except (OSError, shutil.Error):
        shutil.rmtree(half, ignore_errors=True)
        raise
    try:
        half.rename(config)
    except OSError:
        free.rename(config)
        raise
    host.log("plugin", pid, "files that Framey may not read are kept in", free.name)
    return free


def _refused(host, pid, error, folder=None):
    host.log("plugin", pid, "its settings of now got no folder of their own:", error)
    if isinstance(error, CatalogError):  # The part for administrator rights says what to do.
        return UpdateError(error.code, error.message)
    read = not closed(folder or _config(host, pid))
    return UpdateError("not_copied", NOT_COPIED if read else NOT_READ)


def _make_room(host, pid, live):
    """The settings of now get a folder of their own, and are laid in the copy in `live`. Raises UpdateError, with nothing
    changed, when they cannot be copied."""
    config, untried = _config(host, pid), note(live).get("untried")
    there, folder = _others(host, pid), None
    waits = (waiting(host, pid) or [None, None])[1]
    try:
        with _of_now(host, pid) as now:
            # Without a folder there are none, which is a state too. See _copy.
            folder = _give_room(host, pid, now, meta(live).get("version"))
            here = lay(host, pid, live, True, None if now == config else now)
            if not (here or untried or config.is_symlink()):
                raise OSError("not laid beside the copy")  # The log says why.
        if folder and here and folder != waits:
            _write(live, {**note(live), "folder": folder.name})
    except (OSError, ValueError, shutil.Error) as error:
        refused = _refused(host, pid, error, folder)
        with contextlib.suppress(OSError):
            if folder and folder not in there and closed(folder):
                _replace(config, folder, False, move=True)  # See _move_out.
            elif folder and folder not in there:
                give_up(host, pid, folder)
            if not untried:
                drop(host, pid, live)
        raise refused from error


def make_way(host, pid, new, live=None):
    """Rule 1. Before the version in `new` takes the place of `live`, whichever way it came: the settings of now are laid in
    the copy in `live`, and have a folder of their own unless we know better. Without `live` the plugin was removed, and its
    settings stayed. Raises UpdateError with nothing changed."""
    if host.priv(meta(live or new)):
        if live:  # With a part of the system it goes its own way: see own_way in fy_version_back.
            lay(host, pid, live)
    elif not live:
        _after_removal(host, pid, new)
    elif _ordinary(pid, new, live) or _very_same(new, live):
        lay(host, pid, live)
    elif _may_write(host, pid):
        raise UpdateError("busy", RUNS)
    else:
        _make_room(host, pid, live)


def _package(folder):
    """The same for the same package, however often it is installed."""
    return hashlib.sha256(repr(build_of(folder) or _content(folder)).encode()).hexdigest()


def stay(host, pid, live):
    """The plugin in `live` is about to be removed, and its settings stay, also those that lie with its copies. Returns what
    to give set_module_state afterwards. An OSError when they cannot stay."""
    for copy in (live, *_copies(host, pid)):
        drop(host, pid, copy)
    tidy(host, pid)
    try:
        return {"gone": _package(live)}
    except OSError:
        return {}


def _after_removal(host, pid, new):
    """No copy of the plugin is there, so nothing could be laid in it, and a folder is all that keeps them."""
    known = {**host.module_state(pid)}
    gone, was = known.pop("gone", ""), known.get("ver")
    try:
        if gone != _package(new):
            _give_room(host, pid, _config(host, pid), was)
    except (OSError, shutil.Error) as error:
        # As with an update, very large ones do not stand in the way of a version that is not older.
        if not fy_hold.updates(pid) or _by_number(meta(new).get("version"), was):
            raise _refused(host, pid, error) from error
        host.log("plugin", pid, "its settings from before got no folder:", error)
    if gone:  # It counts once: what comes later was made by this package.
        host.set_module_state(pid, known)


def _replace(config, source, copied, move=False, leave=shutil.rmtree):
    """`source` becomes the settings folder: a copy of it, or with `move` that very folder, which needs no room. What was there
    goes to `leave`, whose answer comes back. A start of Framey after a cut finishes or undoes this: see finish_resets in
    fy_unfinished_install. `copied`: Decky's update has a whole copy under that name already, which stays."""
    room, reset = (config.with_name(x + config.name) for x in (".drop-", ".reset-"))
    shutil.rmtree(room, ignore_errors=True)
    if not copied:
        shutil.rmtree(reset, ignore_errors=True)
    room.mkdir(mode=0o700, parents=True)
    move = move and source.stat().st_dev == room.stat().st_dev
    coming, going = source if move else room / "coming", room / "going" if copied else reset
    try:
        if not move:
            _copy(source, coming)
        os.sync()
    except (OSError, shutil.Error):
        shutil.rmtree(room, ignore_errors=True)  # Half a copy only takes room.
        raise
    if os.path.lexists(config):
        config.rename(going)
    try:
        coming.rename(config)
    except OSError:
        if os.path.lexists(going):
            going.rename(config)
        raise
    try:
        return leave(going) if os.path.lexists(going) else None
    finally:
        shutil.rmtree(room, ignore_errors=True)


def _state(host, pid, copy):
    """What Framey knew about the data goes with the settings."""
    state = note(copy).get("state")
    if isinstance(state, dict) and state:
        host.set_module_state(pid, state)


def bring(host, pid, copy, laid, copied=False, spoiled=False):
    """The settings that belong to `copy` become the plugin's. Those of now were laid into the copy `laid` before.
    `spoiled`: what lies in their place was written by a version that did not start, so nobody has ever used it."""
    source = named(host, pid, copy) or Path(copy) / SETTINGS / "config"
    version = meta(laid).get("version")

    def leave(going):
        return shutil.rmtree(going) if spoiled else give_up(host, pid, going, version)

    folder = _replace(_config(host, pid), source, copied, leave=leave)
    if Path(laid).is_dir():  # The person may have given that copy up since.
        about = {"folder": folder.name} if folder else {}
        _write(laid, {**about, **note(laid), "went": True})
    _state(host, pid, copy)


def put_back(host, pid, laid, copied=False):
    """Undo bring, or what a version that did not start has changed: all is as it was when lay ran. Settings that are as they
    were stay where they are. What that version wrote goes: nobody has ever used it."""
    if note(laid).get("settings") is not True:
        return
    config, folder = _config(host, pid), named(host, pid, laid)
    source = folder or Path(laid) / SETTINGS / "config"

    def leave(going):
        try:
            carry(going, config)
        except OSError:
            return give_up(host, pid, going, "unread")
        return shutil.rmtree(going)

    if not _same(config, source):
        _replace(config, source, copied, move=True, leave=leave)
    _state(host, pid, laid)
    arrived(host, pid, laid)


def arrived(host, pid, copy):
    """The plugin has started. What waited for this copy is the plugin's again, or stays in its folder."""
    if folder := named(host, pid, copy):
        give_up(host, pid, folder)


def let_be(host, pid, live):
    """The change did not happen. `live` stays, with the settings it has."""
    if not note(live).get("untried"):
        arrived(host, pid, live)
        drop(host, pid, live)


def wait(live):
    """`live` came back while the plugin is off, with the newer settings. Whether it needs its own shows its first start."""
    _write(live, {**note(live), "untried": True})


def _may_write(host, pid):
    """Whether the plugin's program runs, may start, or has not ended yet."""
    supervisor = getattr(host, "supervisor", None)
    return bool(supervisor) and bool(pid in supervisor.status() or supervisor.lingers(pid))


async def end(host, pid, reason="update"):
    """End the plugin's program, so that it cannot save anything in between. Forgotten, nothing starts it before the next
    reload. Returns whether there was one."""
    supervisor = getattr(host, "supervisor", None)
    was = bool(supervisor) and pid in supervisor.status()
    if was:
        await supervisor.stop(pid, reason)
        supervisor.forget(pid)
    if supervisor:
        await supervisor.gone(pid)  # One from before a restart may still say goodbye.
    if elsewhere(host, pid):
        await host.use("fy_admin").rest(host, pid)
    return was


@contextlib.asynccontextmanager
async def still(host, pid):
    """Around the exchange of a plugin's files. When that fails, its program runs again. It hears "reload", as ever."""
    was = await end(host, pid, "reload")
    try:
        yield
    except BaseException:
        if was:
            await host.reload(pid)
        raise


def _bring_along(host, pid, copy, copied):
    """The update goes on without them too, and then they stay in their folder."""
    before = _copies(host, pid)[0]
    if not laid(before):
        return
    try:
        bring(host, pid, copy, before, copied)
    except (OSError, ValueError, shutil.Error) as error:
        host.log("plugin", pid, "its settings from before did not come along:", error)
        _try_back(host, pid, before, copied)


def _try_back(host, pid, before, copied):
    """What cannot be put back stays in its folder, and the page names that. It must not hide why this was needed."""
    try:
        put_back(host, pid, before, copied)
    except Exception as error:
        host.log("plugin", pid, "its settings could not be put back:", error)


async def _undone(host, pid, before, copied):
    """The program of the version that did not start ends first, so that it writes nothing more."""
    try:
        await end(host, pid)
    except Exception as error:
        host.log("plugin", pid, "did not end:", error)
    await asyncio.to_thread(_try_back, host, pid, before, copied)


def keep_changes(host, pid, before):
    """Something that Framey did not start may have saved more since make_way. It gets a folder too, and today's stay."""
    if not _same(_config(host, pid), before / SETTINGS / "config"):
        _give_room(host, pid, _config(host, pid), meta(before).get("version"))


def _still_holds(now, then):
    """Whether nothing of `then` is missing in `now`. A settings file may have gained something."""
    for name in _files(then) if not closed(then) else ("?",):
        one, other = now / name, then / name
        if other.is_dir() and not other.is_symlink():
            continue
        try:
            if one.is_symlink() or other.is_symlink():
                return os.readlink(one) == os.readlink(other)
            if one.read_bytes() == other.read_bytes():
                continue
            new, old = json.loads(one.read_bytes()), json.loads(other.read_bytes())
        except (OSError, ValueError):
            return False
        if not (isinstance(new, dict) and isinstance(old, dict) and {**new, **old} == new):
            return False
    return True


def _waits_for(host, pid):
    """(copy, whether its settings come) when some wait for the version that is in place now or an earlier one, or None.
    What waits for a copy that is older than the version before this change stays there: those of now are the newer ones."""
    live, (before, *others) = Path(host.PLUGINS) / pid, _copies(host, pid)
    copy = (waiting(host, pid, others) or [None])[0]
    if not copy:
        return None
    was, new, theirs = (fy_pkg.parse_version(meta(x).get("version")) for x in (before, live, copy))
    fits = was and new and theirs and was < theirs <= new
    return (copy, belongs(copy, before)) if fits else None


@contextlib.asynccontextmanager
async def coming(host, pid, copied=False):
    """Around the first start of another version that is in place. When it fails, the settings are as they were before.

    It starts with the settings of now. But after going back, those of the newer version wait, and they come before this
    start when it is that version or a later one. `copied`: see _replace."""
    before, live = _copies(host, pid)[0], Path(host.PLUGINS) / pid
    if live.is_symlink() or elsewhere(host, pid):
        yield  # What the part for administrator rights has is not changed here.
        return
    waits = await asyncio.to_thread(_waits_for, host, pid)
    if waits or named(host, pid, before):
        await end(host, pid)
    if named(host, pid, before):
        await asyncio.to_thread(keep_changes, host, pid, before)
    if waits and waits[1]:
        await asyncio.to_thread(_bring_along, host, pid, waits[0], copied)
    try:
        yield
    except (Exception, asyncio.CancelledError):
        if laid(before):
            await _undone(host, pid, before, copied)
        raise
    await asyncio.to_thread(_worked, host, pid, before, waits and waits[0])


def _worked(host, pid, before, copy):
    """It has started. Nothing here may undo that."""
    try:
        if copy:
            arrived(host, pid, copy)
        # One that is off has done nothing with them yet.
        ran = pid not in host.settings()["disabled"]
        if ran and laid(before) and _still_holds(_config(host, pid), before / SETTINGS / "config"):
            _write(before, {**note(before), "taken_over": True})
        tidy(host, pid)
    except Exception as error:
        host.log("plugin", pid, "its folders of settings were not looked through:", error)


def reset(host, pid):
    """The person threw the settings away. So those of a moment ago do not stay beside the version from before either."""
    before = _copies(host, pid)[0]
    for path in (named(host, pid, before), before / SETTINGS):
        if path:
            shutil.rmtree(path, ignore_errors=True)
