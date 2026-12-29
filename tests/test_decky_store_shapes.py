"""Made-up twins of the store plugins that need nothing Framey lacks: are they let in?

Each twin copies only a package's outline, as read from the store on 28 December 2026: its
files, sizes, flags, metadata, and what its Python part imports and does when it starts. No
code of a real plugin is used here, and passing says nothing about what the plugin then does.
"""

import hashlib
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import test_decky_backend_limits as limits
from decky_runtime import importer

PLAIN = "class Plugin:\n    async def ping(self):\n        return True\n"
LIFECYCLE = PLAIN + (
    "    async def _main(self):\n        pass\n    async def _unload(self):\n        pass\n"
)
MEDIA_KEYS = """
from getpass import getpass
from linecache import cache
import os, shutil, subprocess, sys
import decky_plugin
class Plugin:
    folder: str = ""
    async def _main(self):
        print(f"[Example] UID: {os.getuid()}")
        sys.stdout.flush()
        self.folder = os.path.join(decky_plugin.DECKY_PLUGIN_RUNTIME_DIR, "cache")
        link = os.path.join(decky_plugin.DECKY_USER_HOME, ".local/share/Steam/steamui/images/x")
        if os.path.exists(self.folder):
            shutil.rmtree(self.folder)
        os.makedirs(self.folder)
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if not os.path.exists(link):
            os.symlink(self.folder, link, True)
    async def ping(self):
        return os.path.isdir(self.folder)
"""
OWN_FOLDERS = """
import logging, os, sys
from pathlib import Path
logging.basicConfig(filename=os.devnull, filemode="w+", force=True)
here = Path(__file__).parent.resolve()
for folder in ("./", "sound", "bus", "lib"):
    sys.path.append(str(here.joinpath(folder)))
os.environ["XDG_RUNTIME_DIR"], os.environ["HOME"] = "/run/user/1000", "/nowhere/deck"
import sound
import bus
class Plugin:
    async def _main(self):
        logging.info("Loaded")
    async def _unload(self):
        logging.info("Unloading")
    async def ping(self):
        return bus.READY and sound.READY
"""
CLASS_OBJECT = """
from typing import List, Optional
from terminal import Terminal
import decky
class Plugin:
    terminal = Terminal()
    async def _main(self):
        pass
    async def _unload(self):
        pass
    async def _migration(self):
        pass
    async def ping(self):
        return self.terminal.ready
"""
CONSTRUCTOR = """
import os
import decky
class Plugin:
    def __init__(self):
        self.style = "box"
    async def _main(self):
        decky.logger.info("Ready")
    async def ping(self):
        return self.style == "box"
"""
SETTINGS_FILE = """
import asyncio, json, os, random, socket, ssl, time, traceback, urllib.request
from concurrent.futures import ThreadPoolExecutor
import decky_plugin
FILE = os.path.join(decky_plugin.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
class Plugin:
    settings: dict = {}
    async def _main(self):
        self.settings = {"every": 120}
        if os.path.exists(FILE):
            self.settings.update(json.load(open(FILE)))
        decky_plugin.logger.info("Ready")
    async def ping(self):
        return self.settings["every"] == 120
"""
HELPERS = """
import asyncio, json, logging, os, re, shutil
from asyncio.subprocess import Process
import decky
from settings import SettingsManager
from helpers import get_user_id
class Plugin:
    async def _main(self):
        folder = decky.DECKY_PLUGIN_SETTINGS_DIR
        self.saved = SettingsManager(name="settings", settings_directory=folder)
        self.filters = [re.compile(x) for x in self.saved.getSetting("filters", [])]
        self.runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{get_user_id()}"
    async def ping(self):
        return bool(self.runtime) and self.filters == []
"""
BUNDLED = {"bus/bus.py": 273_289, "bus/README": 30_504, "bus/.gitignore": 22, "sound/sound.py": 90}
BUNDLED.update({f"lib/x/{kind}/part{n}.py": 9_000 for kind in ("dom", "sax") for n in range(9)})

# What it is like: (api_version, dist/index.js bytes, Python part, other files and their sizes)
MAP, PICTURE = "dist/index.js.map", "dist/assets/default-de70c8a5.png"
SHAPES = {
    "vibrantDeck": (None, 83_906, PLAIN, {}),
    "Volume Mixer": (None, 10_229, OWN_FOLDERS, BUNDLED),
    "Volume Boost": (None, 12_778, PLAIN, {}),
    "MusicControl": (None, 38_087, MEDIA_KEYS, {PICTURE: 2_682}),
    "Music Control": (None, 38_023, MEDIA_KEYS, {PICTURE: 2_682}),
    "BT Wake Control": (1, 12_781, LIFECYCLE, {MAP: 23_000}),
    "Decky Terminal": (
        1,
        345_845,
        CLASS_OBJECT,
        {MAP: 2_251_428, "py_modules/terminal/__init__.py": 5_442},
    ),
    "Speed Test": (1, 40_868, None, {MAP: 1_482_746}),
    "Crosshair": (1, 12_727, CONSTRUCTOR, {MAP: 1_432_335}),
    "Steam Status": (
        2,
        1_500_174,
        SETTINGS_FILE,
        {MAP: 3_616_152, "dist/tsconfig.tsbuildinfo": 111_818},
    ),
    "Mixer": (1, 15_115, HELPERS, {MAP: 3_261_873}),
}
CONTENTS = {
    "bus/bus.py": "READY = True\n",
    "sound/sound.py": "READY = True\n",
    "py_modules/terminal/__init__.py": "class Terminal:\n    ready = True\n",
}


def twin(name):
    api, size, backend, others = SHAPES[name]
    flags = ["debug"] if name == "Speed Test" else []
    about = {"name": name, "author": "Example", "flags": flags, "publish": {"tags": []}}
    package = {"version": "1.2.1-1" if name == "Volume Mixer" else "1.2.3", "dependencies": {}}
    if api is not None:
        about["api_version"], package["type"] = api, "module"
    files = {
        "LICENSE": b"x" * 1500,
        "README.md": b"x" * 800,
        "plugin.json": json.dumps(about).encode(),
        "package.json": json.dumps(package).encode(),
        "dist/index.js": b"export default () => ({});\n".ljust(size, b"/"),
    }
    if backend is not None:
        files["main.py"] = backend.encode()
    for path, length in others.items():
        files[path] = CONTENTS.get(path, "").encode().ljust(length, b"#")
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            archive.writestr("Example/" + path, data)
    return raw.getvalue(), hashlib.sha256(raw.getvalue()).hexdigest(), files


class StoreShapes(limits.ImportedCase):
    async def test_every_twin_is_let_in_and_its_python_part_starts(self):
        for number, name in enumerate(SHAPES):
            with self.subTest(name):
                raw, sha, files = twin(name)
                report = importer.inspect_package(raw, sha)
                self.assertEqual((report["eligible"], report["reasons"]), (True, []))
                pid = f"decky-{number + 1}"
                self.install_archive(pid, raw, sha)
                kept = self.root / pid / "vendor/decky"
                self.assertEqual(
                    {p.relative_to(kept).as_posix() for p in kept.rglob("*") if p.is_file()},
                    set(files) - {"dist/index.js.map"},  # Left out on purpose: nobody needs it.
                )
                if "main.py" in files:
                    legacy = SHAPES[name][0] is None
                    asked = {"args": {} if legacy else [], "legacy": legacy}
                    reply = await self.supervisor.call(pid, "ping", asked)
                    self.assertIs(reply["value"], True)
                await self.supervisor.stop(pid)


if __name__ == "__main__":
    unittest.main()
