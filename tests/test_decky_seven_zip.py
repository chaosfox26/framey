"""`7z`, which Decky plugins find on a Steam Deck and not on this headset. Framey lends one that asks bsdtar.

bsdtar is made up here: it says what it was asked, so this also runs where there is none.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from decky_runtime.compat import decky_backend  # noqa: E402

SAYS = '#!/bin/sh\necho "in $PWD"\nprintf "%s\\n" "$@"\n'
HELPER = """
import subprocess
class Plugin:
    async def unpack(self, *words):
        run = subprocess.run(["7z", *words], capture_output=True, text=True)
        return [run.returncode, run.stdout.split("\\n")[:-1], run.stderr]
"""


class SevenZip(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.system = self.base / "system"
        self.system.mkdir()
        (self.system / "sh").symlink_to("/bin/sh")
        (self.system / "mkdir").symlink_to("/bin/mkdir")
        self.program("bsdtar", SAYS)
        change = mock.patch.dict(os.environ, {"PATH": str(self.system)})
        change.start()
        self.addCleanup(change.stop)

    def program(self, name, text):
        (self.system / name).write_text(text)
        (self.system / name).chmod(0o755)

    async def started(self, helper=HELPER):
        root = self.base / "original"
        root.mkdir()
        (root / "plugin.json").write_text(
            json.dumps({"name": "Example", "flags": [], "api_version": 1})
        )
        (root / "main.py").write_text(helper)
        backend = decky_backend.DeckyBackend(
            root, *(self.base / n for n in ("config", "data", "logs"))
        )
        self.addAsyncCleanup(backend.stop)
        await backend.start()
        return backend

    async def test_it_unpacks_into_the_folder_that_is_asked_for(self):
        backend, out = await self.started(), self.base / "a new/folder"
        code, said, _ = await backend.call("unpack", ["x", "-y", "-o" + str(out), "/made up/it.7z"])
        self.assertEqual((code, said[1:]), (0, ["-xf", "/made up/it.7z", "-C", str(out)]))
        self.assertTrue(out.is_dir())

    async def test_it_unpacks_without_the_folders_inside(self):
        backend = await self.started()
        code, said, _ = await backend.call("unpack", ["-y", "e", "./setup.exe"])
        self.assertEqual((code, said[1:]), (0, ["-xf", "./setup.exe", "-C", ".", "-s", "|.*/||"]))

    async def test_what_it_cannot_do_it_says(self):
        backend = await self.started()
        for words in (
            ["a", "new.7z", "file"],
            ["x", "-pword", "it.7z"],
            ["x"],
            ["x", "it.7z", "one-file"],
            [],
        ):
            code, said, error = await backend.call("unpack", words)
            self.assertEqual((code, said), (7, []), words)
            self.assertIn("Framey's 7z", error)

    async def test_the_headset_s_own_comes_first(self):
        self.program("7z", "#!/bin/sh\necho its own\n")
        backend = await self.started()
        self.assertEqual((await backend.call("unpack", ["x"]))[1], ["its own"])

    async def test_nothing_is_lent_to_a_plugin_that_does_not_name_it_or_without_bsdtar(self):
        backend = await self.started("class Plugin:\n    pass\n")
        self.assertEqual(os.environ["PATH"], str(self.system))
        await backend.stop()
        (self.system / "bsdtar").unlink()
        (self.base / "original/main.py").write_text(HELPER)
        backend = decky_backend.DeckyBackend(
            *(self.base / n for n in ("original", "config", "data", "logs"))
        )
        await backend.start()
        self.assertEqual(os.environ["PATH"], str(self.system))
        await backend.stop()

    async def test_the_way_to_it_ends_with_the_helper(self):
        backend = await self.started()
        self.assertNotEqual(os.environ["PATH"], str(self.system))
        await backend.stop()
        self.assertEqual(os.environ["PATH"], str(self.system))


if __name__ == "__main__":
    unittest.main()
