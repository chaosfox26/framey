"""Some Decky plugins update themselves. In Framey a plugin's files come from the Store and were checked there, so such a
plugin keeps the files it has, and is told why. All plugins here are made up."""

import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from decky_runtime.compat import decky_backend, decky_flags  # noqa: E402

HELPER = """
import os, shutil, subprocess
HERE = os.path.dirname(os.path.realpath(__file__))
def tried(what):
    try:
        what()
        return ""
    except Exception as error:
        return str(error)
class Plugin:
    async def update(self, coming):
        copied = lambda: shutil.copyfile(coming, os.path.join(HERE, "main.py"))
        linked = lambda: os.symlink(coming, os.path.join(HERE, "py_modules"))
        return [tried(it) for it in (
            copied, linked,
            lambda: os.remove(os.path.join(HERE, "main.py")),
            lambda: os.replace(coming, os.path.join(HERE, "dist", "index.js")),
            lambda: os.makedirs(os.path.join(HERE, "new", "folder")),
            lambda: open(os.path.join(HERE, "main.py"), "ab"),
            lambda: os.chmod(os.path.join(HERE, "main.py"), 0),
            lambda: shutil.rmtree(HERE),
        )]
    async def keep(self, folder):
        with open(os.path.join(HERE, "main.py")) as own: start = own.read(9)
        with open(os.path.join(folder, "kept"), "w") as file: file.write("kept")
        os.remove(os.path.join(folder, "kept"))
        return start
"""


class OwnUpdates(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()

    async def started(self, name):
        root = self.base / name.casefold()
        (root / "dist").mkdir(parents=True)
        (root / "plugin.json").write_text(json.dumps({"name": name, "flags": [], "api_version": 1}))
        (root / "main.py").write_text(textwrap.dedent(HELPER))
        (root / "dist/index.js").write_text("its page")
        dirs = (
            self.base / name.casefold().replace("a", "b") / it for it in ("config", "data", "logs")
        )
        backend = decky_backend.DeckyBackend(root, *dirs, flag_rules=decky_flags)
        self.addAsyncCleanup(backend.stop)
        await backend.start()
        coming = self.base / "coming.py"
        coming.write_text("another version")
        return root, backend, str(coming)

    def files(self, root):
        return {str(x.relative_to(root)): x.read_bytes() for x in root.rglob("*") if x.is_file()}

    async def test_one_that_is_known_for_it_keeps_its_files_and_hears_why(self):
        root, backend, coming = await self.started("VARTA")
        before, mode = self.files(root), os.stat(root / "main.py").st_mode
        said = await backend.call("update", [coming])
        self.assertEqual([it for it in said if "Framey brings this plugin's updates" not in it], [])
        self.assertEqual((self.files(root), os.stat(root / "main.py").st_mode), (before, mode))
        self.assertEqual(
            await backend.call("keep", [str(self.base)]), "\nimport o", "all else works"
        )

    async def test_others_may_write_in_their_folder_as_in_decky_loader(self):
        root, backend, coming = await self.started("Example")
        self.assertEqual((await backend.call("update", [coming]))[0], "")
        self.assertFalse((root / "main.py").exists())

    async def test_after_its_end_the_folder_is_free_for_framey(self):
        root, backend, _ = await self.started("VARTA")
        await backend.stop()
        (root / "main.py").unlink()


if __name__ == "__main__":
    unittest.main()
