"""A made-up Decky plugin with the flag "root", shaped as those in Decky's store are, and a made-up store for it.

Its program is fetched from elsewhere and makes a network interface, which nobody may do without the right.
"""

import hashlib
import io
import json
import zipfile
from pathlib import Path

ID = "decky-31"
CDN = "https://cdn.tzatzikiweeb.moe/file/steam-deck-homebrew/versions/"
STORE = "https://plugins.deckbrew.xyz/plugins"
TOOL = "https://tools.example.com/join"
PROGRAM = b"""#!/usr/bin/env python3
import subprocess, sys
name = sys.argv[1]
made = subprocess.run(["ip", "link", "add", name, "type", "dummy"], capture_output=True, text=True)
print("joined " + name if made.returncode == 0 else "not joined: " + made.stderr.strip())
subprocess.run(["ip", "link", "del", name], capture_output=True)
"""
# A program that answers with one word, and says first on which port.
SERVE = """
import http.server, sys
class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(sys.argv[1].encode())
    def log_message(self, *said): pass
server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
print(server.server_port, flush=True)
server.serve_forever()
"""
HELPER = (
    "SERVE = %r\n" % SERVE
    + """
import os, pathlib, re, subprocess, sys, time
import decky, helpers
KEPT = pathlib.Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "kept"
def able(work):
    try: work(); return True
    except OSError: return False
class Plugin:
    async def join(self, name):
        return subprocess.run([decky.DECKY_PLUGIN_DIR + "/bin/join", name], capture_output=True, text=True).stdout.strip()
    async def keep(self, value): KEPT.write_text(value)
    async def serve(self):
        one = subprocess.Popen([sys.executable, "-I", "-c", SERVE, "its own"], stdout=subprocess.PIPE, text=True)
        return int(one.stdout.readline())
    async def crash(self): os._exit(9)
    async def hang(self, alone=False):
        # `alone`: nothing else in its program runs meanwhile, no other thread either.
        print("it hangs", file=sys.stderr, flush=True)
        re.match("(a+)+$", "a" * 60 + "b") if alone else time.sleep(3000)
    async def many(self, count, size):
        for x in range(count): (pathlib.Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / str(x)).write_bytes(b"x" * size)
    async def link(self, to): (pathlib.Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "link").symlink_to(to)
    async def shout(self, words):
        print(words, file=sys.stderr, flush=True)
        await decky.emit("shouted", words, 7)
    async def _uninstall(self): pathlib.Path("/var/made-up-store/tidied").write_text(str(os.getuid()))
    async def write(self, place, words): pathlib.Path(place).write_text(words)
    async def told(self):
        names = ("HOME", "USER", "DECKY_USER", "DECKY_USER_HOME", "DECKY_PLUGIN_SETTINGS_DIR",
                 "DECKY_PLUGIN_RUNTIME_DIR", "DECKY_PLUGIN_LOG_DIR", "DECKY_PLUGIN_DIR")
        assert all(getattr(decky, x) == os.environ[x] for x in names)
        assert all(os.path.isdir(os.environ[x]) for x in names[4:])
        return {**{x: os.environ[x] for x in names}, "user": helpers.get_user()}
    async def about(self, person):
        status = dict(x.split(":", 1) for x in open("/proc/self/status").read().splitlines())
        return {"version": VERSION, "pid": os.getpid(), "account": os.getuid(), "right": status["CapEff"].strip(),
                "kept": KEPT.read_text() if KEPT.exists() else None, "etc": able(lambda: open("/etc/made-up", "w")),
                "package": able(lambda: open("/var/lib/framey-admin/room/plugins/decky-31/now.json", "a")),
                "person": able(lambda: os.listdir(person))}
"""
)


OWN = "net-sample"  # The same, made for Framey itself.
OWN_FROM = "https://github.com/example/net-sample"
CATALOG = "https://raw.githubusercontent.com/chaosfox26/framey/main/catalog/index.json"
OWN_HELPER = """
import os, subprocess
import framey_api as fy
def count(to):
    return sum(range(to))
async def call(method, arg):
    if method == "join":
        made = subprocess.run(["ip", "link", "add", arg, "type", "dummy"])
        subprocess.run(["ip", "link", "del", arg], capture_output=True)
        return {"joined": made.returncode == 0}
    if method == "keep":
        fy.settings.set("kept", arg)
    return {"version": VERSION, "kept": fy.settings.get("kept"), "account": os.getuid()}
"""


def commit(version):
    return sha(version.encode())[:40]


def own_package(version, right="backend"):
    needs = {"backend": {"administrator": right}, "framey": {"min": "1.1"}} if right else {}
    meta = {"id": OWN, "name": "Net sample", "version": version, **needs}
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        top = "net-sample-%s/" % commit(version)
        archive.writestr(top + "README.md", "Not part of the plugin")
        archive.writestr(top + "plugin/plugin.json", json.dumps(meta))
        archive.writestr(top + "plugin/backend.py", "VERSION = %r\n" % version + OWN_HELPER)
    return packed.getvalue()


def own_list(version, right="backend"):
    needs = {"administrator": right, "framey": {"min": "1.1"}} if right else {}
    source = {"repository": OWN_FROM, "commit": commit(version), "path": "plugin"}
    entry = {"id": OWN, "name": "Net sample", "version": version, "source": source, **needs}
    return json.dumps({"schema": 1, "name": "Made up", "plugins": [entry]}).encode()


def own_address(version):
    return "%s/archive/%s.zip" % (OWN_FROM, commit(version))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(version, program=PROGRAM, right="backend", before=""):
    named = [{"name": "join", "url": TOOL, "sha256hash": sha(program)}]
    files = {
        "plugin.json": json.dumps(
            {"name": "Original fixture", "flags": ["root"] if right else [], "api_version": 2}
        ),
        "package.json": json.dumps({"version": version, "type": "module", "remote_binary": named}),
        "dist/index.js": 'export default () => ({content: "Its page"});',
        "main.py": before + "VERSION = %r\n" % version + HELPER,
        "LICENSE": "Made up\n",
    }
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr("original/" + name, text)
    return packed.getvalue()


class Store:
    """{address: bytes} as files in a folder. download() stands in for the internet."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(exist_ok=True)

    def put(self, url, data):
        (self.folder / sha(url.encode())).write_bytes(data)

    def offer(self, version, right="backend", program=PROGRAM):
        """The newest version now; the one before it is still named."""
        data = package(version, program, right)
        old = self.folder / "rows"
        before = json.loads(old.read_text()) if old.exists() else []
        rows = [{"name": version, "hash": sha(data)}, *(x for x in before if x["name"] != version)]
        old.write_text(json.dumps(rows))
        self.put(
            STORE, json.dumps([{"id": 31, "name": "Original fixture", "versions": rows}]).encode()
        )
        self.put(CDN + sha(data) + ".zip", data)
        self.put(TOOL, PROGRAM)
        return data

    def offer_own(self, version, right="backend"):
        data = own_package(version, right)
        self.put(own_address(version), data)
        self.put(CATALOG, own_list(version, right))
        return data

    def offer_framey(self, version, files):
        """Framey's newest package on main. `files`: {name: bytes}, without the version, which is set here."""
        head = commit("framey" + version)
        self.put("https://api.github.com/repos/chaosfox26/framey/commits/main", head.encode())
        core = b'VERSION = "%s"\n' % version.encode()
        raw = "https://raw.githubusercontent.com/chaosfox26/framey/%s/framey.py" % head
        self.put(raw, core)
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in {**files, "framey.py": core}.items():
                archive.writestr("framey-%s/%s" % (head, name), data)
        self.put("https://github.com/chaosfox26/framey/archive/%s.zip" % head, packed.getvalue())

    async def download(self, url, file, progress=None):
        import fy_net

        found = self.folder / sha(url.encode())
        if not found.exists():
            raise fy_net.NetError("network", "The connection failed")
        data = found.read_bytes()
        file.write_bytes(data)
        if progress:
            progress(len(data), len(data))


BATTERY = "battery"  # The real one of its maker, unchanged: see battery-limit.json and box.py.
BATTERY_FILES = Path("/var/battery-limit")


def offer_battery(store, version="0.3.4", limiter=None):
    """Framey's own list as it is, with the package that it names. Another version is made up from the same files."""
    listed = json.loads((Path(__file__).resolve().parents[3] / "catalog/index.json").read_text())
    entry = next(x for x in listed["plugins"] if x["id"] == BATTERY)
    files = {
        x.relative_to(BATTERY_FILES).as_posix(): x.read_bytes()
        for x in BATTERY_FILES.rglob("*")
        if x.is_file()
    }
    if version != entry["version"]:
        entry["version"], entry["source"]["commit"] = version, commit(version)
        files["plugin.json"] = files["plugin.json"].replace(b"0.3.4", version.encode())
    if limiter:
        files["root/limiter.py"] = limiter
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr("frame-battery-%s/%s" % (entry["source"]["commit"], name), data)
    address = "%s/archive/%s.zip" % (entry["source"]["repository"], entry["source"]["commit"])
    store.put(address, packed.getvalue())
    store.put(CATALOG, json.dumps(listed).encode())
