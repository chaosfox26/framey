"""Shared ground for the update modules: errors, version rules, progress and a read-only view of the host."""

import asyncio
import contextlib
import hashlib
import inspect
import json
import posixpath
import re

from fy_update_words import (
    BAD_LINK,
    CHANGED,
    CHECKOUT,
    FROZEN,
    LINKED_CHECKOUT,
    NO_SOURCE,
    PANEL_CHANGING,
    RESTARTING,
    REMOVED,
    RIGHT_UNKNOWN,
    UNKNOWN_PLUGIN,
    UpdateError,
    explain,
)

LOADER = ("chaosfox26", "framey")
NAME = re.compile(r"[a-z0-9_-]{1,32}")
TAG = re.compile(r"[A-Za-z0-9._-]{1,64}")
SHA = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
STAGES = ("check", "download", "verify", "unpack", "swap", "reload")
LABELS = {
    "check": "Checking",
    "download": "Downloading",
    "verify": "Verifying",
    "unpack": "Unpacking",
    "swap": "Installing",
    "reload": "Reloading",
    "protected": "Protected update",
}
CHANNELS = ("stable", "prerelease")
RECORDS = (".catalog.json", ".identity.json", ".source", ".version")


def _constant(name):
    raise ValueError(name)


def loads(data):
    return json.loads(data, parse_constant=_constant)


def parse_version(s):
    try:
        import fy_pkg

        return fy_pkg.parse_version(s)
    except Exception:
        return None


def compared(offered, here, branch=False):
    """How what is offered compares with the copy here: current, update or downgrade.

    Both are (version, commit). The same version is current too: a copy put in by hand does not
    know its commit. A BRANCH can bring other code under the same number, though. There a commit
    that is known, and is another one, is an update.
    """
    (version, commit), (own, mine) = offered, here
    new, cur = parse_version(version), parse_version(own)
    if commit == mine or (new and new == cur and not (branch and mine)):
        return "current"
    return "downgrade" if new and cur and new < cur else "update"


def is_pre(s):
    v = parse_version(s)
    return bool(v and v[1] == 0)


def check_digest(data, digest):
    if not digest:
        return "absent"
    algo, _, want = str(digest).partition(":")
    if algo != "sha256" or not HEX64.fullmatch(want.lower()):
        return "unsupported"
    return "verified" if hashlib.sha256(data).hexdigest() == want.lower() else "mismatch"


def valid_id(pid):
    return isinstance(pid, str) and bool(NAME.fullmatch(pid)) and pid != "_core"


def read_text(path, n=2048):
    try:
        with open(path, "rb") as h:
            return h.read(n).decode("utf-8", "replace").strip()
    except OSError:
        return ""


def clean_text(s, n):
    s = s if isinstance(s, str) else ""
    return "".join(c for c in s if c in "\n\t" or (c >= " " and c != "\x7f"))[:n]


def is_link(p):
    return p.is_symlink() or getattr(p, "is_junction", lambda: False)()


def right_reason(*metas):
    """Why a plugin that wants an administrator right is not updated here, or "". When nobody can tell, it is not."""
    try:
        import fy_pkg  # Not above: a damaged fy_pkg.py must not stop an update of Framey, which mends it.

        return fy_pkg.RIGHTS_BY_STORE if any(map(fy_pkg.right, metas)) else ""
    except Exception:
        return RIGHT_UNKNOWN


def is_protected(m):
    p = m.get("privileged") if isinstance(m, dict) else None
    return isinstance(p, dict) and all(
        isinstance(p.get(k), str) and posixpath.isabs(p[k]) for k in ("installed", "helper")
    )


def write_records(stage, source, version, identity):
    """Framey's own notes about a plugin. A package that ships its own copies is not believed.

    A package may bring decky-provenance.json. That is its author's own claim, never proof of
    where the files came from, so nothing here reads it.
    """
    # .version is replaced in one step. It is how Framey knows this folder after a power cut.
    fresh = stage / ".version.new"
    fresh.write_text(version)
    fresh.replace(stage / ".version")
    for name in RECORDS:
        if name != ".version":
            (stage / name).unlink(missing_ok=True)
    if source:
        (stage / ".source").write_text(source)
    (stage / ".identity.json").write_text(json.dumps(identity))


def prefs_of(s):
    p = s.get("prefs")
    return p if isinstance(p, dict) else {}


def frozen_in(s):
    m = s.get("modules")
    f = m.get("frozen") if isinstance(m, dict) else None
    return f if isinstance(f, dict) else {}


def disabled_in(s):
    d = s.get("disabled")
    return {x for x in d if isinstance(x, str)} if isinstance(d, list) else set()


def as_update_error(e, stage=None):
    if isinstance(e, UpdateError):
        e.stage = stage or e.stage
        return e
    said, detail = explain(e)
    return UpdateError("failed", said, stage, detail)


def safe(fn):
    """Turns every error into a reply the window can show, and logs the technical part."""

    async def run(self, *a, **k):
        try:
            return await fn(self, *a, **k)
        except Exception as e:
            err = as_update_error(e)
            if err.detail:
                self.host.log("update problem:", err.code, err.stage or "", err.detail)
            more = {"stage": err.stage, "detail": err.detail}
            return {
                "error": err.message,
                "code": err.code,
                **{k: v for k, v in more.items() if v},
            }

    run.__name__ = fn.__name__
    return run


class Job:
    def __init__(self, host, n, pid, names):
        self.host, self.n, self.pid, self.names = host, n, pid, names
        self.loop = host.loop()
        self.counted, self.done, self.total, self.last = False, 0, 0, -1e9

    def measured(self):
        if self.counted and self.total and self.total > 0:
            return {"done": min(self.done, self.total), "total": self.total}
        return None

    async def emit(self, stage, state, error=None, measured=None):
        ev = {
            "job": self.n,
            "id": self.pid,
            "stage": stage,
            "index": self.names.index(stage) + 1,
            "total": len(self.names),
            "label": LABELS[stage],
            "state": state,
            "measured": measured,
            "error": error,
        }
        try:
            await self.host.progress(self.n, ev)
        except Exception as e:
            self.host.log("progress event failed:", e)

    def emit_sync(self, stage, state, error=None):
        try:
            asyncio.run_coroutine_threadsafe(self.emit(stage, state, error), self.loop).result(5)
        except Exception:
            pass

    def progress(self, done, total=None):
        self.counted, self.done, self.total = True, done, total if isinstance(total, int) else 0
        now = self.host.mono()
        if self.total and now - self.last >= 0.5:
            self.last = now
            try:
                asyncio.run_coroutine_threadsafe(
                    self.emit("download", "running", None, self.measured()), self.loop
                ).result(5)
            except Exception:
                pass


async def finish_transaction(coro):
    task = asyncio.ensure_future(coro)
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.cancelled():
                raise
            cancelled = True
    result = task.result()
    if cancelled:
        raise asyncio.CancelledError
    return result


@contextlib.asynccontextmanager
async def changing(host):
    """Hold the one lock for changing plugins. Downloads stay outside it, so they block nobody.

    Look at the plugin again inside, with Context.still: it may have changed meanwhile.
    """
    import fy_calls

    host.LOCK = getattr(host, "LOCK", None) or asyncio.Lock()
    async with host.LOCK:
        why = await fy_calls.window_still(host)
        if why:
            raise UpdateError("busy", RESTARTING if why == "restarting" else PANEL_CHANGING)
        yield


class Context:
    """What the update modules may ask about the host. It never changes anything."""

    def __init__(self, host):
        self.host = host
        self.jobs = 0

    def pref(self, key, default=None):
        return prefs_of(self.host.settings()).get(key, default)

    def channel(self, c=None):
        c = c if c in CHANNELS else self.pref("channel", "stable")
        return "prerelease" if c == "prerelease" and self.dev() else "stable"

    def tests_framey(self):
        """The choice in Settings > Updates. It is about Framey only; plugins follow plugin_channel()."""
        return self.pref("test_versions") is True

    def plugin_channel(self):
        """For plugins: their own switch in Settings > Updates, or what a maker wrote in the files."""
        return "prerelease" if self.pref("test_plugins") is True else self.channel()

    def loader_channel(self, c=None):
        return "prerelease" if c is None and self.tests_framey() else self.channel(c)

    def dev(self):
        d = self.pref("dev")
        return isinstance(d, dict) and d.get("enabled") is True

    def label(self, prerelease):
        return ("Testing build" if self.dev() else "Prerelease") if prerelease else ""

    def job(self, pid, names):
        self.jobs += 1
        return Job(self.host, self.jobs, pid, names)

    def sha(self, pid):
        v = read_text(self.host.plugin_dir(pid) / ".version", 64)
        return v if SHA.fullmatch(v) else ""

    def loader_sha(self):
        v = read_text(self.host.ROOT / ".version", 64)
        return v if SHA.fullmatch(v) else ""

    def loader_state(self, cand):
        """How a published Framey compares with this one.

        The desktop app installs the newest main, which may be some commits after the release of
        the same version, so those commits are no update. A build that somebody tries has a version
        number too, but it is not that version: there every other commit counts.
        """
        tried = (self.host.ROOT / self.host.TRIED).exists()
        here = self.host.VERSION, self.loader_sha() or (tried and "unknown")
        return compared((cand["tag"], cand["commit"]), here, branch=tried)

    def plugin_state(self, m, version, commit):
        """The same for a plugin, whose project offers the newest code of a branch."""
        return compared((version, commit), (m.get("version", ""), self.sha(m["id"])), branch=True)

    def plugin(self, pid):
        host = self.host
        m = host.manifest(host.plugin_dir(pid)) if valid_id(pid) else None
        if not m:
            raise UpdateError("unknown_plugin", UNKNOWN_PLUGIN)
        dest = host.real(pid)
        if not dest:
            raise UpdateError("bad_link", BAD_LINK)
        g, msg = host.source(m)
        if not g:
            raise UpdateError("no_source", msg or NO_SOURCE)
        return m, dest, g

    def record(self, pid):
        """What Framey noted about the installed copy; a different note means another copy."""
        return read_text(self.host.plugin_dir(pid) / ".version", 64)

    def require_no_checkout(self, pid, dest):
        """A git checkout may hold unsaved work. Say so before the download, not after it."""
        if (dest / ".git").exists() or is_link(dest / ".git"):
            linked = is_link(self.host.plugin_dir(pid))
            raise UpdateError("checkout", LINKED_CHECKOUT if linked else CHECKOUT)

    def still(self, m, dest, record, frozen_ok=False):
        """Refuse when the plugin is no longer the one this download was started for."""
        pid = m["id"]
        now = self.host.manifest(self.host.plugin_dir(pid))
        if not now:
            raise UpdateError("removed", REMOVED)
        same = now.get("version") == m.get("version") and self.record(pid) == record
        if not same or self.host.real(pid) != dest:
            raise UpdateError("changed", CHANGED)
        self.require_no_checkout(pid, dest)
        if not frozen_ok:
            self.require_unfrozen(m)

    def require_unfrozen(self, m):
        if self.frozen(m["id"]):
            raise UpdateError("frozen", FROZEN)

    def frozen(self, pid):
        """Not while the person chooses a version for this very plugin: see fy_hold."""
        try:
            import fy_hold  # Not above: a damaged part must not stop an update of Framey, which mends it.
        except Exception:
            return pid in frozen_in(self.host.settings())
        return fy_hold.frozen(self.host, pid)

    def pending(self, m, dest):
        fn = getattr(self.host, "pending", None)
        if fn:
            return bool(fn(m["id"]))
        return is_protected(m) and dest.with_name(".old-" + dest.name).is_dir()

    async def run(self, job, stage, fn, *a):
        away = getattr(self.host, "download", asyncio.to_thread)
        await job.emit(stage, "running")
        try:
            r = await (fn(*a) if inspect.iscoroutinefunction(fn) else away(fn, *a))
        except Exception as e:
            err = as_update_error(e, stage)
            await job.emit(stage, "fail", err.message)
            raise err
        await job.emit(stage, "ok", None, job.measured() if stage == "download" else None)
        return r
