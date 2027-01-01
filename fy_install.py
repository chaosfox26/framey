"""Installing, replacing, restoring and removing a plugin folder, in steps a power cut cannot break."""

import asyncio
import contextlib
import json
import os
import pathlib
import re
import stat

UNSIGNED = (
    "This version wants a part that is installed as administrator. Framey only accepts that "
    "from a signed release, so nothing was changed."
)


NOT_KEPT = "Settings from an earlier version could not be kept, so nothing was changed. The storage may be damaged."
CHECKOUT = "%s is a git checkout. Framey never replaces or deletes one. Move it, then try again."


def spare(host, p):
    """Refuse a git checkout, wherever it is: it may hold unsaved work."""
    if host.own_work(p):
        raise OSError(CHECKOUT % p.name)


def claim(host, p):
    """Refuse a folder beside a linked plugin unless Framey's .version file shows it made it."""
    spare(host, p)
    folder = p.is_dir() and not host._link(p)
    spent = p.name.startswith((".stage-", ".drop-")) and folder and not host.entries(p)
    made = spent or folder and (p / ".version").is_file()
    if os.path.lexists(p) and p.parent != host.PLUGINS and not made:
        raise OSError(host.NOT_FRAMEY % p.name)


def own_copy(p):
    """Only stage_swap writes an empty .version file, on a person's own linked folder."""
    mark = p / ".version"
    return mark.is_file() and not mark.stat().st_size


def set_aside(host, p):
    """Give a folder beside a linked plugin a plain name instead of deleting it."""
    name = p.name.partition("-")[2] + ".before-framey"
    names = (name, *("%s-%d" % (name, n) for n in range(2, 1000)))
    free = next(q for q in map(p.with_name, names) if not os.path.lexists(q))
    ours = own_copy(p)
    p.rename(free)
    if ours:
        (free / ".version").unlink()
    host.log("an earlier copy of this plugin was kept as", free.name)


def remove(host, p):
    """Delete a folder of Framey's. The .version goes last, so a cut leaves one it still knows.

    Beside a linked plugin a person may have worked in any folder, so nothing there is deleted.
    """
    claim(host, p)
    if p.is_dir() and not host._link(p):
        give_up_settings(host, p)
        rest = [x for x in host.entries(p) if x.name != ".version"]
        if rest and p.parent != host.PLUGINS:
            return set_aside(host, p)
        for x in rest:
            if x.is_dir() and not host._link(x):
                host.rmtree(x)
            else:
                x.unlink(missing_ok=True)
    host.rmtree(p)


def give_up_settings(host, p):
    """A copy of a plugin goes. The settings that lie with it do not, unless the plugin has the very same or a folder has.
    An OSError when they cannot get a folder: then the copy must stay too. See rule 2 in fy_version_settings."""
    part = p.parent == host.PLUGINS and (p / ".framey-settings").is_dir()
    if part and (part := host.use("fy_version_settings")):
        pid = p.name.partition("-")[2].removesuffix(".kept") if p.name[0] == "." else p.name
        part.drop(host, pid, p)


def discard(host, old):
    """Forget a kept copy. It loses its name first, so a cut never leaves half of it to restore."""
    if not os.path.lexists(old):
        return
    if host._link(old):
        raise OSError("previous copy is a link")
    claim(host, old)
    if old.parent != host.PLUGINS:
        return remove(host, old)
    give_up_settings(host, old)  # While it still has its name.
    spent = old.with_name(".drop-" + old.name.partition("-")[2])
    remove(host, spent)
    old.rename(spent)
    remove(host, spent)


def tree_copy(a, b):
    import shutil

    shutil.copytree(a, b)


def recover_linked(host, pid, live):
    """The same beside a linked plugin, where a person's own folders are left as they are."""

    old, hold = live.with_name(".old-" + live.name), live.with_name(".hold-" + live.name)

    def take_hold():
        """An update that was cut off set the earlier copy aside under this name."""
        if os.path.lexists(hold):
            claim(host, hold)
            if live.exists():
                discard(host, old)
            if not os.path.lexists(old):
                hold.rename(old)

    def put_back():
        if os.path.lexists(old) and not live.exists():
            claim(host, old)
            old.rename(live)
        elif old.exists() and not host.pending(pid) and not held(host, pid):
            discard(host, old)

    def clear(name):
        remove(host, live.with_name(name % live.name))

    steps = (
        lambda: clear(".stage-%s"),
        lambda: clear(".stage-%s.kept"),
        lambda: clear(".drop-%s"),
        take_hold,
        put_back,
    )
    for step in steps:
        try:
            step()
        except OSError as e:
            host.log("recover", pid, "left a folder alone:", e)


def only_copy(host, pid):
    """The Framey App makes room for a link by renaming a person's own folder to .old-NAME."""
    return host._link(host.PLUGINS / pid) or not os.path.lexists(host.PLUGINS / pid)


def recover_plugins(host):
    """Put every interrupted plugin swap back into one whole copy."""

    def usable(path, pid):
        if host._link(path) or not path.is_dir():
            return False
        try:
            meta = json.loads((path / "plugin.json").read_text())
            return host.valid(meta) and meta.get("id", pid) == pid
        except (OSError, ValueError, TypeError):
            return False

    ids = {
        p.name.partition("-")[2]
        for p in host.entries(host.PLUGINS)
        if p.name.startswith((".old-", ".hold-"))
    }
    ids |= {
        p.name[len(".stage-") : -len(".kept")]
        for p in host.entries(host.PLUGINS)
        if p.name.startswith(".stage-") and p.name.endswith(".kept")
    }
    for pid in sorted(ids):
        if not host.ok_id(pid) or host._link(host.PLUGINS / pid):
            continue
        live, old, hold, spare = (
            host.PLUGINS / pid,
            host.PLUGINS / (".old-" + pid),
            host.PLUGINS / (".hold-" + pid),
            host.PLUGINS / (".stage-" + pid + ".kept"),
        )
        try:
            if not os.path.lexists(live):
                if usable(old, pid):
                    old.rename(live)
                elif usable(hold, pid) and not os.path.lexists(old):
                    hold.rename(live)
            if live.is_dir() and usable(hold, pid):
                if host._link(old):
                    host.log("recover", old.name, "refused: link")
                    continue
                discard(host, old)
                hold.rename(old)
            elif live.is_dir() and usable(spare, pid) and not os.path.lexists(old):
                spare.rename(old)  # Cut off before the installed version became the copy to keep.
        except OSError as e:
            host.log("recover", pid, "failed:", e)
    for p in host.entries(host.PLUGINS):
        kind, _, pid = p.name.partition("-")
        try:
            if kind in (".old", ".hold") and host._link(p):
                host.log("recover", p.name, "refused: link")
            elif (
                kind == ".old"
                and host.ok_id(pid)
                and not os.path.lexists(host.PLUGINS / pid)
                and (p / "plugin.json").is_file()
            ):
                p.rename(host.PLUGINS / pid)
            elif (
                kind == ".hold"
                and host.ok_id(pid)
                and not os.path.lexists(host.PLUGINS / (".old-" + pid))
            ):
                p.rename(host.PLUGINS / (".old-" + pid))
            elif (
                kind == ".old"
                and host.ok_id(pid)
                and (only_copy(host, pid) or host.pending(pid) or held(host, pid))
            ):
                continue
            elif kind == ".old":
                discard(host, p)
            elif kind in (".stage", ".drop"):
                remove(host, p)
            elif host.ok_id(p.name) and p.is_symlink() and real(host, p.name, False):
                recover_linked(host, p.name, real(host, p.name, False))
        except Exception as e:
            host.log("recover", p.name, "failed:", e)


def addr_check(host, url):
    n = host.use("fy_net")
    if not n:
        raise ValueError("fy_net unavailable")
    _, h, port, _ = n._target(url, False)
    n._resolve(h, port, None)


def pin(host, url):
    n = host.use("fy_net")
    if not n:
        raise ValueError("fy_net unavailable")
    _, h, port, _ = n._target(url, False)
    host.PINS[(h, port)] = n._resolve(h, port, None)


async def install(host, url):
    if not str(url).startswith("https://"):
        return {"error": "https links only"}
    try:
        await asyncio.to_thread(host.pin, url)
        data = await asyncio.to_thread(host.fetch, url)
    except Exception as e:
        return {"error": getattr(e, "message", None) or str(e)}
    finally:
        host.PINS.clear()
    return await install_zip(host, data)


def fix_identity(host, stage):
    f, p = stage / ".identity.json", host.use("fy_pkg")
    try:
        j = json.loads(f.read_text())
        if p and isinstance(j, dict) and j.get("v") != 1:
            p.write_identity(
                stage, p.identity(j.get("kind"), j.get("source"), j.get("tag"), j.get("commit"))
            )
    except FileNotFoundError:
        pass
    except Exception:
        f.unlink(missing_ok=True)


def check_icon(host, pid, stage):
    """Say in the log why a plugin's own picture will not be shown. It never stops an install."""
    try:
        problem = host.use("fy_pictures").icon_problem(
            stage, host.parse(host.read(stage / "plugin.json", 65536))
        )
        if problem:
            host.log("plugin", pid + ":", problem)
    except Exception as e:
        host.log("the picture of", pid, "was not checked:", e)


def stage_swap(host, pid, fill, dest=None, keep=False, new_only=False):
    dest = dest or host.PLUGINS / pid
    stage = dest.with_name(".stage-" + dest.name)
    old = dest.with_name(".old-" + dest.name)
    if new_only:

        def occupied():
            return any(os.path.lexists(path) for path in (dest, stage, old))

        def owned(path, identity):
            try:
                current = path.lstat()
                return (current.st_dev, current.st_ino) == identity
            except FileNotFoundError:
                return False

        if occupied() or host.pending(pid):
            raise OSError("new module staging path is occupied")
        stage.mkdir()
        current = stage.lstat()
        stage_identity = (current.st_dev, current.st_ino)
        reserved = None
        try:
            fill(stage)
            make_way(host, pid, stage)
            if (
                not owned(stage, stage_identity)
                or os.path.lexists(dest)
                or os.path.lexists(old)
                or host.pending(pid)
            ):
                raise OSError("new module paths changed during staging")
            if hasattr(os, "sync"):
                os.sync()
            if host.pending(pid):
                raise OSError("new module operation became pending")
            # Reserve exclusively, so even an empty directory introduced during staging is kept.
            dest.mkdir()
            current = dest.lstat()
            reserved = (current.st_dev, current.st_ino)
            if (
                not owned(stage, stage_identity)
                or not owned(dest, reserved)
                or os.path.lexists(old)
            ):
                raise OSError("new module paths changed during staging")
            stage.rename(dest)
            reserved = None
        finally:
            if owned(stage, stage_identity):
                host.rmtree(stage)
            if reserved is not None and owned(dest, reserved):
                dest.rmdir()
        arrived(host, pid)
        return stage_identity
    spare(host, dest)
    for path in (stage, old, dest.with_name(".drop-" + dest.name)):
        claim(host, path)
    remove(host, stage)
    try:
        fill(stage)
        host.rmtree(stage / ".git")  # A Store copy may be a checkout. The plugin is not one.
        fix_identity(host, stage)
        check_icon(host, pid, stage)
        had = dest.exists()
        if dest.parent == host.PLUGINS:
            make_way(host, pid, stage, dest if had else None)
        if hasattr(os, "sync"):
            os.sync()
        discard(host, old)
        if had:
            if dest.parent != host.PLUGINS and not (dest / ".version").is_file():
                (dest / ".version").touch()  # Marks it as a person's own copy: see own_copy.
            dest.rename(old)
        try:
            stage.rename(dest)
        except OSError:
            if had:
                old.rename(dest)
            raise
        arrived(host, pid, dest if had else None)
        if not keep:
            discard(host, old)
    finally:
        host.rmtree(stage)


def make_way(host, pid, stage, dest=None):
    """The settings of now stay with the copy in `dest`. See rule 1 in fy_version_settings."""
    if part := host.use("fy_version_settings"):
        part.make_way(host, pid, stage, dest)


def guard(host, path):
    p = host.use("fy_pkg")
    if p:
        p.replace_guard(path)


def restore_ready(host, dest):
    old, bad = dest.with_name(".old-" + dest.name), dest.with_name(".stage-" + dest.name)
    if not dest.is_dir() or host._link(dest) or not old.is_dir():
        raise OSError("no previous version to restore")
    if host._link(old):
        raise OSError("previous copy is a link")
    try:
        meta = json.loads((old / "plugin.json").read_text())
    except (OSError, ValueError, TypeError):
        raise OSError("previous copy has no valid manifest") from None
    if not host.valid(meta):
        raise OSError("previous copy has no valid manifest")
    if os.path.lexists(bad) and (
        host._link(bad) or bad.parent != host.PLUGINS and not (bad / ".version").is_file()
    ):
        raise OSError("unrecognised staging folder: " + bad.name)
    claim(host, old)
    claim(host, dest)
    return old, bad, meta


def restore(host, dest):
    old, bad, _ = restore_ready(host, dest)
    remove(host, bad)
    dest.rename(bad)
    try:
        old.rename(dest)
    except OSError:
        bad.rename(dest)
        raise
    if own_copy(dest):
        (dest / ".version").unlink()
    for copy, done in ((dest, give_up_settings), (bad, remove)):
        try:
            done(host, copy)
        except OSError as e:
            # The version is back all the same. The next start looks at the other copy again.
            host.log("restore", dest.name, "left something beside it:", e)


def vet(host, data, loader=False):
    p = host.use("fy_pkg")
    if p:
        try:
            p.zip_list_ok(data)  # Before Python reads the list: a long one takes all memory.
        except p.PkgError as e:
            return {"error": str(e)}
    package = host.open_package(data, "framey.py" if loader else "plugin.json")
    if isinstance(package, dict):
        return package
    z, infos, base = package
    if loader:
        return z, infos, base, None, None
    try:
        with z.open(base + "plugin.json") as f:
            raw = f.read(65537)
    except Exception:
        raw = b""
    if len(raw) > 65536:
        return {"error": "plugin.json over 64 KB"}
    try:
        meta = json.loads(raw)
    except Exception:
        meta = None
    pid = meta.get("id") if host.valid(meta) else None
    if not host.ok_id(pid):
        return {"error": "bad plugin id"}
    taken = host.name_taken(pid, meta)
    if taken:
        return {"error": taken.replace(" Its files are kept.", "")}
    native_entry = any(base + f in infos for f in ("main.js", "backend.py"))
    decky_layout = "api_version" in meta or any(
        base + f in infos for f in ("main.py", "dist/index.js")
    )
    if decky_layout and (
        not native_entry
        or "api_version" in meta
        and (type(meta.get("api")) is not int or meta["api"] < 1)
    ):
        return {
            "error": "This is a Decky plugin. It needs a Framey port before it can run on this headset",
            "code": "unsupported_format",
        }
    return z, infos, base, pid, meta


def unpack(host, z, infos, base):
    def fill(stage):
        total = 0
        for n, i in infos.items():
            if n.startswith(base):
                f = stage / n[len(base) :]
                if stage.resolve() not in f.resolve().parents:
                    raise ValueError("zip has unsafe paths")
                f.parent.mkdir(parents=True, exist_ok=True)
                size = 0
                with z.open(i) as src, f.open("wb") as out:
                    while chunk := src.read(65536):
                        size += len(chunk)
                        total += len(chunk)
                        if size > host.ENTRY_MAX or total > host.TOTAL_MAX:
                            raise ValueError("zip too large unpacked")
                        out.write(chunk)
                if i.external_attr >> 16 & 0o100:
                    f.chmod(0o755)

    return fill


def refusal(host, pid, meta):
    """Why this copy may not replace the installed plugin, or an empty text."""
    bad = host.gate(meta)
    if bad:
        return bad
    live = host.PLUGINS / pid
    if live.is_symlink():
        return "that plugin is linked, remove the link first"
    if host.pending(pid):
        return "finish or roll back the pending update first"
    if priv(meta) and live.is_dir() and not priv(host.manifest(live)):
        return UNSIGNED
    return ""


def forget_yes(host, pid):
    """A yes was for the plugin that was there, not for its name."""
    rooms = host.use("fy_rooms")
    if rooms:
        rooms.forget_yes(host, pid)


async def swap_in(host, pid, fill):
    part = None if priv(host.manifest(host.PLUGINS / pid)) else host.use("fy_version_settings")
    try:
        forget_yes(host, pid)
        async with part.still(host, pid) if part else contextlib.nullcontext():
            await asyncio.to_thread(host.stage_swap, pid, fill)
    except Exception as e:
        return {"error": str(e) or "install failed"}
    await host.reload(pid)
    return {"ok": pid}


async def install_zip(host, data):
    v = vet(host, data)
    if isinstance(v, dict):
        return v
    z, infos, base, pid, meta = v
    bad = refusal(host, pid, meta)
    if bad:
        return {"error": bad}

    def fill(stage):
        unpack(host, z, infos, base)(stage)
        # Framey's own record of a Store package; a zip must not pretend to be one.
        (stage / ".catalog.json").unlink(missing_ok=True)

    return await swap_in(host, pid, fill)


async def add_from_store(host, pid):
    copy = host.STORE / pid if host.ok_id(pid) else None
    meta = host.manifest(copy) if copy and copy.is_dir() else None
    if not meta:
        return {"error": "not in store"}
    bad = refusal(host, pid, meta)
    if bad:
        return {"error": bad}
    return await swap_in(host, pid, lambda stage: tree_copy(copy, stage))


def real(host, pid, need=True):
    p = host.PLUGINS / pid
    if not p.is_symlink():
        return p
    t = pathlib.Path(os.path.realpath(p))
    h, r = host.HOME.resolve(), host.ROOT.resolve()
    if (
        h in t.parents
        and t != r
        and r not in t.parents
        and t not in r.parents
        and (t.is_dir() or not need)
    ):
        return t


def priv(m):
    p = m.get("privileged") if m else None
    if isinstance(p, dict) and all(
        isinstance(p.get(k), str) and os.path.isabs(p[k]) for k in ("installed", "helper")
    ):
        return p


def root_ok(st, kind):
    return kind(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022


def trusted(host, path):
    try:
        return host.root_ok(os.lstat(path), stat.S_ISREG) and host.root_ok(
            os.lstat(os.path.dirname(path)), stat.S_ISDIR
        )
    except OSError:
        return False


def marker(host, p):
    return host.read(p["installed"], 64) if trusted(host, p["installed"]) else ""


def pending(host, pid):
    d = real(host, pid)
    m = host.manifest(host.PLUGINS / pid) if d else None
    p = priv(m)
    if not p or not d.with_name(".old-" + d.name).is_dir():
        return None
    v = m.get("version", "")
    return None if v and host.marker(p) == v else {"installed": p["installed"]}


def held(host, pid):
    d = real(host, pid)
    old = d.with_name(".old-" + d.name) if d else None
    if not old or not (old / "plugin.json").is_file():
        return False
    return old.parent == host.PLUGINS or (old / ".version").is_file()


SOURCE_MAX = 1 << 20
CLEANS_UP = {  # Decky's is a method, Framey's a function of the file. A Decky plugin has both files.
    "vendor/decky/main.py": re.compile(
        rb"^[ \t]+(async[ \t]+)?def[ \t]+_uninstall\b", re.MULTILINE
    ),
    "backend.py": re.compile(rb"^(async[ \t]+)?def[ \t]+uninstall\b", re.MULTILINE),
}


def _cleans_up(folder):
    """Whether a plugin's helper has something to do when the plugin is removed. Read, never run."""
    for name, hook in CLEANS_UP.items():
        try:
            with open(folder / name, "rb") as source:
                return hook.search(source.read(SOURCE_MAX)) is not None
        except OSError:
            continue
    return False


def _untidied(pid, said, cleans_up, why):
    """What a person must know about a clean-up that did not run or failed, or ""."""
    hook, error = said.get("hook", "skipped"), said.get("error")
    if hook != "failed" and (hook != "skipped" or not cleans_up):
        return ""
    if error:
        return "%s was removed, but could not tidy up after itself: %s" % (pid, error)
    return (
        "%s was removed, but it did not tidy up after itself, because %s. What it changed "
        "outside its own folder may still be there. To let it tidy up, add it again, turn it on "
        "and then remove it." % (pid, why)
    )


def fit_devices(host, pid, meta=None):
    """Takes back the devices at home that this plugin.json does not ask for. Without one: all, so that the
    next plugin of this name must ask again, also when the settings of this one are kept."""
    if os.path.lexists(host.CONF.parent / "home-devices.json"):
        kept, asks = host.use("fy_devices"), host.use("fy_home_ask")
        if kept is None or asks is None:
            raise RuntimeError("that part of Framey is missing")
        kept, asked = kept.of(host), asks.declared(meta)
        if not asked:
            return kept.forget(pid)
        for device in kept.listed(pid):
            if device["key"] not in asked:
                kept.forget(pid, device["key"])


def forget_messages(host, pid):
    """What it said through Steam, also what still stands in Steam's list: a press on that would lead nowhere."""
    if os.path.lexists(host.CONF.parent / "messages.json"):
        part = host.use("fy_message_box")
        if part is None:
            raise RuntimeError("that part of Framey is missing")
        part.forget(host, pid)


def forget_starts(host, pid):
    """How it started, and with which code Steam's page held. A part that is missing uses its notes for nothing."""
    for name, file in (("fy_early", "early.json"), ("fy_way_out", "steam-page.json")):
        part = os.path.lexists(host.CONF.parent / file) and host.use(name)
        if part:
            part.forget(host, pid)


def forget_picked(host, pid):
    """The next plugin of this name must ask for its files anew, also when the settings of this one are kept."""
    if os.path.lexists(host.CONF.parent / "picked.json"):
        part = host.use("fy_picked")
        if part is None:
            raise RuntimeError("that part of Framey is missing")
        part.of(host).forget(pid)


def arrived(host, pid, folder=None):
    """A plugin is in its place. `folder`: it replaced one of the same name, and may keep what both ask for."""
    try:
        fit_devices(host, pid, folder and host.manifest(folder))
    except Exception as e:
        # The plugin still goes in. A device it does not ask for is refused at each request as well.
        why = type(e).__name__
        host.log("plugin", pid, "its devices at home were not looked through:", why)
    if not folder:
        try:
            forget_picked(host, pid)
        except Exception as e:
            host.log(
                "plugin", pid, "what an earlier one could open was not forgotten:", type(e).__name__
            )


def settings_stay(host, pid):
    """The plugin goes and its settings stay, also those that lie with its copies. What to note about it afterwards."""
    live, part = host.PLUGINS / pid, host.use("fy_version_settings")
    if not part or live.is_symlink() or priv(host.manifest(live)):
        return {}
    return part.stay(host, pid, live)


async def uninstall(host, arg):
    a = arg if isinstance(arg, dict) else {"id": arg}
    pid, wipe, left, warnings = a.get("id"), a.get("purge") is True, [], []
    if not host.ok_id(pid):
        return {"error": "unknown plugin"}
    p = host.PLUGINS / pid
    try:
        for name in ("", ".old-", ".stage-"):
            if name or not p.is_symlink():
                spare(host, host.PLUGINS / (name + pid))
    except OSError as e:
        return {"error": str(e)}
    rooms = host.use("fy_rooms")
    if rooms:
        await rooms.leave(host, pid)
    try:
        gone = {} if wipe else await asyncio.to_thread(settings_stay, host, pid)
    except OSError as e:
        host.log("uninstall", pid, "settings that lie with its copies got no folder:", e)
        return {"error": NOT_KEPT}
    # Plugins from the time of 1.0 had no clean-up, whatever their functions are called.
    old = host.for_1_0(host.manifest(p))
    said, cleans_up = {}, not old and await asyncio.to_thread(_cleans_up, p)
    if host.supervisor:
        said = await host.supervisor.uninstall(pid, wipe, do_purge=False)
    admin = host.use("fy_admin")
    right = admin and admin.concerns(host, pid)
    rights = host.use("fy_admin_window")
    own = rights and rights.own_service(host, pid)
    store = host.use("fy_store")
    if store:
        store.discard_held(host.PLUGINS, pid)
    p.unlink() if p.is_symlink() else host.rmtree(p)
    if os.path.lexists(p):
        return {"error": "could not remove " + pid}
    why = "it was off" if host.supervisor else "a part of Framey is missing"
    if untidied := _untidied(pid, said, cleans_up, why):
        warnings.append(untidied)
        host.log(untidied)
    if right:
        try:
            if behind := await admin.leaves(host, pid, wipe):
                warnings.append(
                    "%s was removed, but the settings from its time with administrator rights stay with that part: %s"
                    % (pid, behind)
                )
        except Exception as e:
            warnings.append(
                "%s was removed, but its part with administrator rights could not be: %s"
                % (pid, str(e).removesuffix(admin.NOTHING))
            )
            host.log(warnings[-1])
    if own:
        warnings.append(
            "%s was removed. Its own installer had also set up %s.service with administrator rights. "
            "That still runs, and its own uninstaller removes it" % (pid, own)
        )
    pictures = host.use("fy_pictures")
    steps = (
        "answer",
        "data",
        "settings",
        "icon",
        "messages",
        "devices at home",
        "files",
        "starts",
        "administrator switch",
    )
    for step in steps:
        try:
            if step == "administrator switch" and rights:
                rights.gone(host, pid)
            if step == "answer":
                forget_yes(host, pid)
            elif step == "settings":
                host.forget(pid, not wipe)
                if gone and host.dirs(pid).config.is_dir():
                    host.set_module_state(pid, {**host.module_state(pid), **gone})
            elif step == "icon":
                if pictures:
                    pictures.forget(host, pid)
            elif step == "messages":
                forget_messages(host, pid)
            elif step == "devices at home":
                fit_devices(host, pid)
            elif step == "files":
                forget_picked(host, pid)
            elif step == "starts":
                forget_starts(host, pid)
            elif wipe:
                left = host.purge(pid)["failed"]
        except Exception as e:
            warnings.append("%s was removed, but its %s could not be: %s" % (pid, step, e))
            host.log(warnings[-1])
    host.FAILS.pop(pid, None)
    await host.reload(pid, "uninstall")
    out = {"ok": True}
    if left:
        out["purge_failed"] = left
    if warnings:
        out["warning"] = "; ".join(warnings)
    return out
