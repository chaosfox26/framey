"""With any one of its files damaged, the version kept as a backup comes back."""

import pathlib
import shutil
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from fresh_fixture import PARTS, SMOKE_OK, FreshCase


class RestoreTests(FreshCase):
    async def test_the_previous_version_comes_back_with_any_part_damaged(self):
        def back_up(loader):
            bak = loader.root.with_name(loader.root.name + ".bak")
            shutil.copytree(loader.root, bak, ignore=shutil.ignore_patterns("plugins", "store"))
            (bak / "which").write_text("previous")

        # Loading a whole backup in its own process is tested in test_fy_card_in_use.
        whole = mock.patch("subprocess.run", return_value=SMOKE_OK)
        whole.start()
        self.addCleanup(whole.stop)
        for name in PARTS:
            with self.subTest(part=name):
                loader, finish = self.start_fresh(name, prepare=back_up)
                try:
                    fy = loader.fy
                    task = await self.running(fy)
                    if name[:-3] in fy.ESSENTIAL:
                        self.assertTrue(task.done(), "a restart is needed")
                    else:
                        self.assertFalse(task.done(), "Framey stopped")
                        reply = await fy.loader_roll(None)
                        self.assertEqual(reply, {"ok": "framey", "restart": True})
                    await self.end(task)
                    self.assertEqual((loader.root / "which").read_text(), "previous")
                    self.assertTrue((loader.plugins / "sample" / "plugin.json").is_file())
                finally:
                    await finish()


if __name__ == "__main__":
    unittest.main()
