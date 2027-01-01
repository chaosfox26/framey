"""A stand-in for Steam: a test browser with a made-up shared page. Never the real Steam, never port 8080.

StandIn(shape) as a context: `host()` is the little of Framey that rooms need, `ask(code)` puts a question of the
test's own over a line of its own, `serve(name, code)` puts a made-up plugin's file on a second address, as
Framey's file server does. Needs a Chromium from Playwright and React beside jsdom (FRAMEY_JSDOM); `missing()`
says what is not there, so that a test can say loudly that it did not run.
"""

import asyncio
import http.server
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import fy_cdp  # noqa: E402

REACT = "19.1.1"  # The version inside Steam on 2026-12-28.
HELPER = "var s=(e,t)=>()=>(t||(e((t={exports:{}}).exports,t,t.exports),e=null),t.exports);export{s as t};"
JSDEPS = Path(os.environ.get("FRAMEY_JSDOM") or "/nowhere") / "node_modules"


def browser():
    folders = (
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH"),
        JSDEPS.parent.name == "jsdeps" and JSDEPS.parent.parent / "pw/browsers",
    )
    for folder in filter(None, folders):
        for name in ("headless_shell", "chrome-headless-shell"):
            found = sorted(Path(folder).glob("chromium_headless_shell-*/*/" + name))
            if found:
                return found[-1]
    return None


def missing():
    """What this computer lacks for these tests, or an empty text."""
    try:
        version = json.loads((JSDEPS / "react/package.json").read_text())["version"]
    except (OSError, ValueError, KeyError):
        version = None
    if version != REACT:
        return "React %s is not beside jsdom" % REACT
    return "" if browser() else "no Chromium for tests"


def with_decky(service):
    """The host of the rooms with the part for Decky plugins, as rooms.py brings both for the first of these."""
    from decky_runtime.steam import decky_plugins
    from inside_steam import page_code

    return "(async () => { const said = await %s; %s?.learn(%s); return said; })()" % (
        page_code.install(service),
        "window.__frameyRooms",
        decky_plugins.script(),
    )


def _wrapped(package, name):
    """One of React's files, in the small wrapper that Steam's packer also uses."""
    code = (JSDEPS / package / "cjs" / name).read_text(encoding="utf-8")
    for want, give in (
        ("react", "reactPart()"),
        ("scheduler", "schedulerPart()"),
        ("react-dom", "domPart()"),
    ):
        code = code.replace('require("%s")' % want, give)
    return code


def pages(shape):
    """The files of the made-up page. A shape is one way in which Steam could have changed."""
    react = _wrapped("react", "react.production.js")
    if shape == "renamed react":
        react = react.replace("exports.createElement", "exports.makeElement")
    parts = (
        ("schedulerPart", _wrapped("scheduler", "scheduler.production.js")),
        ("reactPart", react),
        ("domPart", _wrapped("react-dom", "react-dom.production.js")),
    )
    chunk = 'import{t as wrap}from"./chunk~helper.js?contenthash=aa";' + "".join(
        "var %s=wrap((exports,module)=>{%s\n});" % part for part in parts
    )
    jsx = (
        'import{t as wrap}from"./chunk~helper.js?contenthash=aa";var n=wrap((exports,module)=>{%s\n});export{n as t};'
        % _wrapped("react", "react-jsx-runtime.production.js")
    )
    # Steam's own copy hands out createRoot and nothing else: no hydrateRoot, no version.
    client = (
        _wrapped("react-dom", "react-dom-client.production.js")
        + "\ndelete exports.hydrateRoot; delete exports.version;\n"
    )
    library = (
        (HERE / "steam_standin.js")
        .read_text(encoding="utf-8")
        .replace("{ REACT_CLIENT }", "{" + client + "}")
    )
    if shape == "no drawing part":
        library = library.replace("export { clientPart as ct, ", "export { ")
    twin = (
        "var twin=wrap((exports,module)=>{%s\n});" % _wrapped("react", "react.production.js")
        if shape == "two reacts"
        else ""
    )
    late = '<link rel="modulepreload" href="/chunk~late.js?contenthash=dd">'
    links = "".join(
        '<link rel="modulepreload" href="/chunk~%s.js?contenthash=%s">' % x
        for x in (("helper", "aa"), ("react", "bb"), ("jsx", "cc"))
    )
    page = (
        '<!doctype html><html><head><title>SharedJSContext</title><script>globalThis.CLSTAMP="1";window.standinShape=%s;</script>%s'
        '<script type="module" src="/library.js?contenthash=ee"></script>%s</head><body><div id="root"></div></body></html>'
        % (json.dumps(shape), links, late)
    )
    return {
        "/": page,
        "/library.js": library,
        "/chunk~helper.js": HELPER,
        "/chunk~jsx.js": jsx,
        "/chunk~late.js": "window.ranLate=true;export{};",
        "/chunk~react.js": chunk
        + twin
        + "export{reactPart as eo,domPart as $a,schedulerPart as sc%s};"
        % (",twin as tw" if twin else ""),
    }


def _server(files, foreign):
    class Pages(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            at = self.path.split("?")[0]
            body = files.get("/" if at.startswith("/routes/") else at, "").encode()
            self.send_response(200 if body else 404)
            self.send_header(
                "Content-Type", "text/javascript" if at.endswith(".js") else "text/html"
            )
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if foreign:
                self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Host(types.SimpleNamespace):
    """Like Framey's own host: each one is itself, and may be the key of a list that forgets it."""

    __hash__ = object.__hash__

    @staticmethod
    def payload_max(text):
        return 256 << 10


class StandIn:
    def __init__(self, shape="usual", port=0):
        self.files, self.plugins, self.wanted_port = pages(shape), {}, port
        self.ready = (
            "!!window.steam" if shape == "slow start" else "!!window.steam?.ready && !!steam.text()"
        )

    def __enter__(self):
        self.folder = Path(tempfile.mkdtemp(prefix="standin-"))
        self.steam, self.framey = _server(self.files, False), _server(self.plugins, True)
        self.origin = "http://127.0.0.1:%d" % self.steam.server_port
        self.browser = subprocess.Popen(
            [
                str(browser()),
                "--remote-debugging-port=0",
                "--user-data-dir=%s" % self.folder,
                "--no-first-run",
                "--no-sandbox",
                "--disable-popup-blocking",
                # Otherwise it leaves out new addresses after 200 within 10 seconds, and a fast test stays on its page.
                "--disable-ipc-flooding-protection",
                "--disable-background-networking",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                self.origin + "/",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        end = time.monotonic() + 60
        while True:
            try:
                self.port = int((self.folder / "DevToolsActivePort").read_text().split()[0])
                if self.port == 8080:
                    raise RuntimeError("never Steam's port")
                if asyncio.run(self.asked(self.ready)):
                    return self
            except (OSError, ValueError, IndexError, LookupError, asyncio.TimeoutError):
                pass
            if time.monotonic() > end or self.browser.poll() is not None:
                self.__exit__()
                raise RuntimeError("the stand-in did not start")
            time.sleep(0.1)

    def __exit__(self, *_):
        try:
            os.killpg(self.browser.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.browser.wait()
        for server in (self.steam, self.framey):
            server.shutdown()
            server.server_close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def serve(self, name, code):
        self.plugins["/" + name] = code
        return "http://127.0.0.1:%d/%s" % (self.framey.server_port, name)

    def is_page(self, target):
        return target.get("type") == "page" and str(target.get("url", "")).startswith(
            self.origin + "/"
        )

    def host(self, **more):
        """The parts of Framey's host that a line to Steam's page needs, on this browser's port."""
        host = Host(
            CDP=("127.0.0.1", self.port), log=lambda *words: None, cdp_owner_ok=lambda: True, **more
        )
        host.WS = type("WS", (fy_cdp.WS,), {"host": host})
        host.tabs = lambda: fy_cdp.tabs(host)
        host.overlay_key = fy_cdp.overlay_key
        return host

    async def asked(self, code, limit=10):
        """A question of the test's own, over a line of its own that is closed again."""
        host = self.host()
        page = next(
            (
                p
                for p in await host.tabs()
                if self.is_page(p) and p.get("title") == "SharedJSContext"
            ),
            None,
        )
        if page is None:
            raise LookupError("no page yet")
        ws = await host.WS.open(page["webSocketDebuggerUrl"])
        try:
            await ws.send(
                {
                    "id": 1,
                    "method": "Runtime.evaluate",
                    "params": {"expression": code, "returnByValue": True, "awaitPromise": True},
                }
            )
            while True:
                said = json.loads(
                    await asyncio.wait_for(ws.recv(), limit) or '{"id": 1, "error": "closed"}'
                )
                if said.get("id") == 1:
                    break
        finally:
            await fy_cdp.close_writer(ws.w)
        result = said.get("result") or {}
        if "error" in said or result.get("exceptionDetails"):
            raise ValueError(json.dumps(said)[:600])
        return result.get("result", {}).get("value")

    def ask(self, code, limit=10):
        return asyncio.run(self.asked(code, limit))
