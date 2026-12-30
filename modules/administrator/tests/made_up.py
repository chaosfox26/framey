"""A made-up plugin that needs the network right, shaped as those in Decky's store are, and a made-up store for it.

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
LIST = "https://raw.githubusercontent.com/chaosfox26/framey/main/decky_runtime/compat/reviewed.json"
TOOL = "https://tools.example.com/join"
PROGRAM = b"""#!/usr/bin/env python3
import subprocess, sys
name = sys.argv[1]
made = subprocess.run(["ip", "link", "add", name, "type", "dummy"], capture_output=True, text=True)
print("joined " + name if made.returncode == 0 else "not joined: " + made.stderr.strip())
subprocess.run(["ip", "link", "del", name], capture_output=True)
"""
HELPER = """
import os, pathlib, subprocess
import decky
KEPT = pathlib.Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "kept"
def able(work):
    try: work(); return True
    except OSError: return False
class Plugin:
    async def join(self, name):
        return subprocess.run([decky.DECKY_PLUGIN_DIR + "/bin/join", name], capture_output=True, text=True).stdout.strip()
    async def keep(self, value): KEPT.write_text(value)
    async def crash(self): os._exit(9)
    async def about(self, person):
        status = dict(x.split(":", 1) for x in open("/proc/self/status").read().splitlines())
        return {"version": VERSION, "pid": os.getpid(), "account": os.getuid(), "right": status["CapEff"].strip(),
                "kept": KEPT.read_text() if KEPT.exists() else None, "etc": able(lambda: open("/etc/made-up", "w")),
                "package": able(lambda: open("/var/lib/framey-admin/plugins/decky-31/now.json", "a")),
                "person": able(lambda: os.listdir(person))}
"""


OWN = "net-sample"  # The same, made for Framey itself.
OWN_FROM = "https://github.com/example/net-sample"
CATALOG = "https://raw.githubusercontent.com/chaosfox26/framey/main/catalog/index.json"
OWN_HELPER = """
import os, subprocess
import framey_api as fy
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


def own_package(version, right="network"):
    needs = {"backend": {"administrator": right}, "framey": {"min": "1.1"}} if right else {}
    meta = {"id": OWN, "name": "Net sample", "version": version, **needs}
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        top = "net-sample-%s/" % commit(version)
        archive.writestr(top + "README.md", "Not part of the plugin")
        archive.writestr(top + "plugin/plugin.json", json.dumps(meta))
        archive.writestr(top + "plugin/backend.py", "VERSION = %r\n" % version + OWN_HELPER)
    return packed.getvalue()


def own_list(version, right="network"):
    needs = {"administrator": right, "framey": {"min": "1.1"}} if right else {}
    source = {"repository": OWN_FROM, "commit": commit(version), "path": "plugin"}
    entry = {"id": OWN, "name": "Net sample", "version": version, "source": source, **needs}
    return json.dumps({"schema": 1, "name": "Made up", "plugins": [entry]}).encode()


def own_address(version):
    return "%s/archive/%s.zip" % (OWN_FROM, commit(version))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(version, program=PROGRAM, right="network"):
    named = [{"name": "join", "url": TOOL, "sha256hash": sha(program)}]
    files = {
        "plugin.json": json.dumps(
            {"name": "Original fixture", "flags": ["root"] if right else [], "api_version": 2}
        ),
        "package.json": json.dumps({"version": version, "type": "module", "remote_binary": named}),
        "dist/index.js": 'export default () => ({content: "Its page"});',
        "main.py": "VERSION = %r\n" % version + HELPER,
        "LICENSE": "Made up\n",
    }
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr("original/" + name, text)
    return packed.getvalue()


def reviewed(*packages, right="network"):
    entry = {
        "name": "Original fixture",
        "reason": "Made up.",
        "note": "Administrator rights: made up.",
        "administrator": right,
    }
    return json.dumps({"schema": 1, "packages": {sha(data): entry for data in packages}}).encode()


class Store:
    """{address: bytes} as files in a folder. download() stands in for the internet."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(exist_ok=True)

    def put(self, url, data):
        (self.folder / sha(url.encode())).write_bytes(data)

    def offer(self, version, right="network", program=PROGRAM):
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
        self.put(LIST, reviewed(*[data] if right else [], right=right))
        self.put(TOOL, PROGRAM)
        return data

    def offer_own(self, version, right="network"):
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
