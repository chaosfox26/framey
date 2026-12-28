"""With any one of its files missing or damaged, Framey starts, says so and updates itself."""

import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from fresh_fixture import MODULES, PARTS, SMOKE_OK, FreshCase


class UpdateTests(FreshCase):
    async def test_framey_runs_says_what_is_wrong_and_updates_with_any_part_broken(self):
        for name in PARTS:
            for kind in ("missing", "damaged") if name in MODULES else ("damaged",):
                with self.subTest(part=name, kind=kind):
                    loader, finish = self.start_fresh(name, kind)
                    try:
                        fy = loader.fy
                        task = await self.running(fy)
                        self.assertFalse(task.done(), "Framey stopped")
                        if name in MODULES:
                            fy.use(name[:-3])
                            self.assertIn(name[:-3], loader.errors.getvalue())
                        if name[:-3] in fy.ESSENTIAL:
                            self.assertIn("window cannot open", loader.errors.getvalue())
                        with mock.patch("subprocess.run", return_value=SMOKE_OK):
                            reply = await fy.loader_update({"repair": True, "confirm": True})
                        self.assertEqual(reply, {"ok": "framey", "tag": "v9.0.0", "restart": True})
                        self.assertEqual(
                            (loader.root / name).read_text(), (H.REPO / name).read_text()
                        )
                        self.assertTrue((loader.plugins / "sample" / "plugin.json").is_file())
                        await self.end(task)
                    finally:
                        await finish()


if __name__ == "__main__":
    unittest.main()
