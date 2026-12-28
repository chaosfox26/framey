"""A stand-in GitHub and Framey host with made-up projects, shared by the maintenance tests."""
import base64
import email.message
import io
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_maint as fm

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "maint"
NOW = fm.parse_stamp("2026-10-09T00:00:00Z")
DAY = 86400
A, B, C = "a" * 40, "b" * 40, "c" * 40
SRC = "https://github.com/acme/widget"


def http_error(code, **headers):
    h = email.message.Message()
    body = headers.pop("body", "")
    for k, v in headers.items():
        h[k.replace("_", "-")] = str(v)
    return urllib.error.HTTPError("https://api.github.com/x", code, "x", h, io.BytesIO(body.encode()))


def iso(days_ago, now=NOW):
    return fm.fmt(now - int(days_ago * DAY))


def commit(sha, when, author=None):
    return {"sha": sha, "commit": {"committer": {"date": when}, "author": {"date": author or when}}}


def api_for(full="acme/widget", archived=False, fork=False, parent=None, commit_at="2026-09-01T00:00:00Z", release_at=None, plugin_text=None, sha=A):
    d = {"repos/" + full: {"full_name": full, "archived": archived, "fork": fork, "default_branch": "main", **({"parent": {"full_name": parent}} if parent else {})}}
    d["repos/%s/commits" % full] = [commit(sha, commit_at)] if commit_at else []
    d["repos/%s/releases/latest" % full] = {"tag_name": "v1.0.0", "published_at": release_at, "draft": False} if release_at else 404
    d["repos/%s/contents/plugin.json" % full] = {"text": plugin_text} if plugin_text is not None else 404
    return d


def decl_text(**m):
    return json.dumps({"id": "demo", "maintenance": m})


class FakeHost:
    def __init__(self, tmp, api=None, now=NOW):
        self.root = Path(tmp)
        self.CONF = self.root / "cfg" / "settings.json"
        self.api = dict(api or {})
        self.t, self.m, self.tick, self.delay = now, 1000.0, 0.0, 0.0
        self.calls, self.logs, self.plugins = [], [], {}
        self.lock = threading.Lock()
        self.active = self.peak = 0
        self.headers = []
        self.rnd = 0.5

    def now(self):
        return self.t

    def mono(self):
        return self.m

    def rand(self):
        return self.rnd

    def log(self, *a):
        self.logs.append(a)

    def plugin_dir(self, pid):
        return self.root / "plugins" / pid

    def manifest(self, d):
        return self.plugins.get(d.name)

    def manifests(self):
        return list(self.plugins.values())

    def add(self, pid, source=None, dot_source=None, **extra):
        m = {"id": pid, "name": pid.title(), "version": "1.0.0", **extra}
        if source is not None:
            m["source"] = source
        self.plugins[pid] = m
        d = self.plugin_dir(pid)
        d.mkdir(parents=True, exist_ok=True)
        if dot_source is not None:
            (d / ".source").write_text(dot_source)
        return m

    def fetch(self, url, headers=None, hosts=None, limit=5_000_000):
        with self.lock:
            self.calls.append(url)
            self.headers.append((headers, hosts, limit))
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            if self.delay:
                time.sleep(self.delay)
            self.m += self.tick
            return self.answer(url)
        finally:
            with self.lock:
                self.active -= 1

    def answer(self, url):
        rest = url[len("https://api.github.com/"):]
        path, _, query = rest.partition("?")
        params = urllib.parse.parse_qs(query)
        key = path + ("?path=" + params["path"][0] if path.endswith("/commits") and "path" in params else "")
        v = self.api.get(key, 404)
        if callable(v):
            v = v(url)
        if isinstance(v, BaseException):
            raise v
        if isinstance(v, int):
            raise http_error(v)
        if isinstance(v, dict) and "raw" in v:
            return v["raw"].encode()
        if isinstance(v, dict) and set(v) == {"text"}:
            b = base64.b64encode(v["text"].encode()).decode()
            b = "\n".join(b[i:i + 60] for i in range(0, len(b), 60)) + "\n"
            v = {"type": "file", "encoding": "base64", "content": b, "path": "plugin.json", "sha": "f" * 40}
        return json.dumps(v).encode()

    def calls_with(self, part):
        return [c for c in self.calls if part in c]

    def stored(self):
        return json.loads((self.CONF.parent / "maint.json").read_text())


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fm.BUSY["on"] = False
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = d.name
        self.h = FakeHost(d.name)

    def host(self, api=None, **kw):
        self.h.api.update(api or {})
        return self.h
