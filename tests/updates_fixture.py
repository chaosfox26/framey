"""A stand-in Framey host with made-up plugins, shared by the update tests."""
import asyncio
import email.message
import importlib
import io
import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_state
import fy_updates as fu

SHA_A, SHA_B, SHA_C, SHA_D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
LOADER_SHA, LOADER_NEW = "1" * 40, "2" * 40


def http_error(code, remaining=None):
    h = email.message.Message()
    if remaining is not None:
        h["X-RateLimit-Remaining"] = remaining
    return urllib.error.HTTPError("https://api.github.com/x", code, "x", h, None)


def zip_of(files, top="repo-sha"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, c in files.items():
            z.writestr(top + "/" + n if top else n, c)
    return b.getvalue()


def rel_json(tag, pre=False, draft=False, body="notes", assets=None, published="2026-01-01T00:00:00Z"):
    return {"tag_name": tag, "prerelease": pre, "draft": draft, "body": body, "published_at": published, "html_url": "https://github.com/o/r/releases/tag/" + tag, "target_commitish": "main", "assets": assets or []}


def plugin_zip(pid, version, **extra):
    meta = {"id": pid, "name": pid.title(), "version": version, "short": "x", **extra}
    return zip_of({"plugin.json": json.dumps(meta), "main.js": "// " + version})


class Timer:
    def __init__(self, delay, cb):
        self.delay, self.cb, self.cancelled = delay, cb, False

    def cancel(self):
        self.cancelled = True


class TimerLoop:
    def __init__(self):
        self.real = asyncio.get_running_loop()
        self.timers = []

    def call_later(self, delay, cb):
        t = Timer(delay, cb)
        self.timers.append(t)
        return t

    def __getattr__(self, name):
        return getattr(self.real, name)


class FakeHost:
    def __init__(self, tmp):
        self.ROOT = Path(tmp) / "loader"
        self.TRIED = ".tried-build"
        self.PLUGINS = Path(tmp) / "plugins"
        self.HOME = Path(tmp) / "home"
        for d in (self.ROOT, self.PLUGINS, self.HOME):
            d.mkdir(parents=True, exist_ok=True)
        (self.ROOT / ".version").write_text(LOADER_SHA)
        self.VERSION, self.PLATFORM, self.API_GENERATION = "1.0.2", "linux-aarch64", 1
        self.pkg = None
        self.state = {"disabled": [], "modules": {"frozen": {}}, "prefs": {}, "updates": {}}
        self.clock, self.mono_clock, self.random = 1_000_000.0, 0.0, 0.5
        self.events, self.notices, self.reloads, self.logs, self.swaps = [], [], [], [], []
        self.api, self.shas, self.archives, self.releases = {}, {}, {}, {}
        self.api_calls, self.latest_calls = [], []
        self.attached_main = True
        self.fail_reload = set()
        self.archive_progress = None
        self.timer_loop = None
        self.fail_archive = set()
        self.fail_unpack = False
        self.fail_swap = False

    def log(self, *a):
        self.logs.append(a)

    NOT_FRAMEY = "There is something called %s here, and Framey did not make it."

    def use(self, name):
        try:
            return importlib.import_module(name)
        except ImportError:
            return None

    def entries(self, folder):
        return sorted(folder.iterdir()) if folder.is_dir() else []

    def rmtree(self, path):
        shutil.rmtree(path, ignore_errors=True)

    def _link(self, path):
        return path.is_symlink()

    def own_work(self, path):
        return (path / ".git").exists()

    def now(self):
        return self.clock

    def mono(self):
        return self.mono_clock

    def rand(self):
        return self.random

    def loop(self):
        return self.timer_loop or asyncio.get_running_loop()

    def settings(self):
        return json.loads(json.dumps(self.state))

    def save(self, s):
        # As the real settings file does it: what fy_state does not know is not kept.
        self.state = json.loads(json.dumps(fy_state.validate(s)[0]))

    def prefs(self, **kw):
        self.state.setdefault("prefs", {}).update(kw)

    def freeze(self, pid, version="1.0.0"):
        self.state["modules"]["frozen"][pid] = {"at": 1, "version": version}

    def plugin_dir(self, pid):
        return self.PLUGINS / pid

    def manifest(self, d):
        try:
            m = json.loads((Path(d) / "plugin.json").read_text())
        except Exception:
            return None
        m["id"] = Path(d).name
        return m

    def manifests(self):
        return [m for m in map(self.manifest, sorted(p for p in self.PLUGINS.iterdir() if not p.name.startswith("."))) if m]

    def real(self, pid):
        p = self.PLUGINS / pid
        return p if p.exists() else None

    def add(self, pid, version="1.0.0", sha=SHA_A, source="https://github.com/o/" + "r", **extra):
        d = self.PLUGINS / pid
        d.mkdir(parents=True, exist_ok=True)
        meta = {"name": pid.title(), "version": version, "short": "x", **extra}
        if source and "source" not in extra:
            (d / ".source").write_text(source)
        (d / "plugin.json").write_text(json.dumps(meta))
        (d / "main.js").write_text("// " + version)
        if sha:
            (d / ".version").write_text(sha)
        return d

    def source(self, m):
        raw = ""
        f = self.PLUGINS / m["id"] / ".source"
        if f.exists():
            raw = f.read_text().strip()
        raw = raw or m.get("source", "")
        if raw.startswith("https://github.com/"):
            o, r = raw.split("/")[3:5]
            return (o, r, "HEAD"), ""
        return None, "Automatic checking unavailable: no update source recorded"

    def gate(self, meta):
        return meta.get("_blocked", "")

    def fetch(self, url, headers=None, hosts=None, limit=5_000_000, progress=None):
        self.fetched = (url, headers, hosts, limit)
        data = self.assets[url]
        if progress and self.archive_progress is not False:
            progress(len(data) // 2, len(data))
            progress(len(data), len(data))
        return data

    def api_json(self, path):
        self.api_calls.append(path)
        if path not in self.api:
            raise http_error(404)
        v = self.api[path]
        if isinstance(v, Exception):
            raise v
        return json.loads(json.dumps(v))

    def release(self, owner, repo):
        v = self.releases.get((owner, repo))
        if isinstance(v, Exception):
            raise v
        return v

    def latest(self, owner, repo, ref):
        self.latest_calls.append((owner, repo, ref))
        v = self.shas.get((owner, repo, ref))
        if isinstance(v, Exception):
            raise v
        if v is None:
            raise http_error(404)
        return v

    def archive(self, owner, repo, sha, progress=None):
        if sha in self.fail_archive:
            raise http_error(500)
        data = self.archives[sha]
        if progress and self.archive_progress is not False:
            progress(len(data) // 2, len(data))
            progress(len(data), len(data))
        return data

    def vet(self, data):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return {"error": "not a zip"}
        infos = {i.filename: i for i in z.infolist() if not i.filename.endswith("/")}
        base = ""
        names = list(infos)
        if "plugin.json" not in names:
            tops = {n.split("/")[0] for n in names}
            if len(tops) != 1 or next(iter(tops)) + "/plugin.json" not in names:
                return {"error": "no plugin.json"}
            base = next(iter(tops)) + "/"
        meta = json.loads(z.read(base + "plugin.json"))
        return z, infos, base, meta.get("id"), meta

    def unpack(self, z, infos, base):
        def fill(stage):
            if self.fail_unpack:
                raise ValueError("zip too large unpacked")
            for n, i in infos.items():
                if n.startswith(base):
                    f = stage / n[len(base):]
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_bytes(z.read(i))

        return fill

    def stage_swap(self, pid, fill, dest=None, keep=False):
        dest = dest or self.PLUGINS / pid
        stage = dest.with_name(".stage-" + dest.name)
        old = dest.with_name(".old-" + dest.name)
        shutil.rmtree(stage, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)
        self.swaps.append(pid)
        try:
            fill(stage)
            if self.fail_swap:
                raise OSError("disk full")
            had = dest.exists()
            if had:
                dest.rename(old)
            try:
                stage.rename(dest)
            except OSError:
                if had:
                    old.rename(dest)
                raise
            if not keep:
                shutil.rmtree(old, ignore_errors=True)
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    def restore(self, dest):
        old, bad = dest.with_name(".old-" + dest.name), dest.with_name(".stage-" + dest.name)
        if not old.is_dir():
            raise OSError("no previous version to restore")
        shutil.rmtree(bad, ignore_errors=True)
        dest.rename(bad)
        old.rename(dest)
        shutil.rmtree(bad, ignore_errors=True)

    async def reload(self, pid=None):
        self.reloads.append(pid)
        if pid in self.fail_reload:
            self.fail_reload.discard(pid)
            raise RuntimeError("backend would not start")

    def attached(self, target):
        return self.attached_main and target == "main"

    async def notify_page(self, plugin, name, payload):
        self.notices.append((plugin, name, payload))

    reads = True  # Somebody sits before the window and reads each note at once.

    async def say_note(self, note, notice, read):
        await self.notify_page("_core", "notice", notice)
        if self.reads:
            read()

    async def progress(self, job, ev):
        self.events.append(ev)

    def stages(self, job=None):
        out = []
        for e in self.events:
            pair = (e["stage"], e["state"])
            if (job is None or e["job"] == job) and (not out or out[-1] != pair):
                out.append(pair)
        return out


def releases_path(page=1, per=10):
    return "o/r/releases?per_page=%d&page=%d" % (per, page)


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.host = FakeHost(self.tmp)
        self.up = fu.Updates(self.host)
        self.up.auto.SPACING = 0

    async def asyncSetUp(self):
        self.host.timer_loop = None


class InstallBase(Base):
    def setUp(self):
        super().setUp()
        h = self.host
        h.add("demo", "1.2.0", sha=SHA_A)
        (h.HOME / ".config/framey/plugins/demo").mkdir(parents=True)
        (h.HOME / ".config/framey/plugins/demo/settings.json").write_text("{}")
        (h.HOME / ".local/share/framey/demo").mkdir(parents=True)
        h.archives[SHA_B] = plugin_zip("demo", "1.3.0")
        h.archives[SHA_C] = plugin_zip("demo", "1.1.0")
        h.archives[SHA_A] = plugin_zip("demo", "1.2.0")
        h.shas[("o", "r", "v1.3.0")] = SHA_B
        h.shas[("o", "r", "v1.1.0")] = SHA_C
        h.shas[("o", "r", "v1.2.0")] = SHA_A
        h.shas[("o", "r", "HEAD")] = SHA_B

    def plugin_version(self, pid="demo"):
        return json.loads((self.host.PLUGINS / pid / "plugin.json").read_text())["version"]

    def tree(self):
        return sorted(str(p.relative_to(self.host.PLUGINS)) for p in self.host.PLUGINS.rglob("*"))
