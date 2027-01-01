"""A mistake in one of the files for plugins inside Steam: those plugins wait, the file is named, and none is blamed."""

import shutil
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import rooms_case
from inside_steam import page_code, words

LAMP = "Framey.register({ start() {} });"


class BrokenFileTests(rooms_case.RoomsCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "inside_steam"
        folder.mkdir()
        for path in page_code.files():
            shutil.copy(path, folder / path.relative_to(page_code.HERE))
        self.enterContext(mock.patch.object(page_code, "HERE", folder))
        self.named = []

        async def name_damaged(host, names):
            self.named += names

        self.rooms.host.use = {"fy_startup": types.SimpleNamespace(name_damaged=name_damaged)}.get

    async def test_each_file_that_is_no_script_is_named_and_a_whole_one_works_again(self):
        listed = {
            "inside_steam/" + it.name
            for it in Path(page_code.__file__).parent.iterdir()
            if it.suffix in (".js", ".json")
        }
        sent = {page_code.named(it) for it in page_code.files()}
        self.assertEqual(sent, listed | {"fy-headset.js", "fy-steam-news.js"})
        for path in page_code.files():
            whole = path.read_text()
            for kind, text in (
                ("does not parse", "this is (not code\n"),
                ("empty", ""),
                ("missing", None),
            ):
                with self.subTest(file=path.name, kind=kind):
                    self.named.clear()
                    path.unlink() if text is None else path.write_text(text)
                    said = await self.on("lamp", LAMP, kind="framey")
                    self.assertEqual(said.get("code"), "damaged", said)
                    self.assertEqual(self.named, [page_code.named(path)])
                    self.assertIsNone(self.off("lamp"), "it is not the plugin's fault")
                    self.assertIsNone(self.rooms.answers.in_page)
            path.write_text(whole)
        self.assertEqual(await self.on("lamp", LAMP, kind="framey"), {"on": True})
        self.assertIn("Repair Framey", words.why("damaged"))

    async def test_a_page_that_reloads_makes_no_file_damaged(self):
        """The line gives the same error for a script that is refused and for a page that is not there to be asked."""

        class Reloading:
            async def run(self, *_):
                raise ValueError("Steam's page refused or failed")

        with self.assertRaises(ValueError):
            await self.rooms._damaged(Reloading())
        self.assertEqual(self.named, [])


if __name__ == "__main__":
    unittest.main()
