"""Installing over a plugin, and asking whether it has an update, by the same rules as Update."""

import json
import pathlib
import shutil
import sys
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

PROTECTED = {"installed": "/etc/made-up/.version", "helper": "/etc/made-up/helper"}


def full(*args, **kwargs):
    raise OSError(28, "No space left on device")


class InstallTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.live = self.loader.plugin("sample", {"version": "2.0.0"})

    def package(self, files=None, **manifest):
        meta = {"id": "sample", "name": "Sample", "version": "3.0.0", **manifest}
        return H.mkzip({"plugin.json": json.dumps(meta), "main.js": "new", **(files or {})})

    def keep(self):
        old = self.loader.plugins / ".old-sample"
        shutil.copytree(self.live, old)
        return old

    async def test_a_zip_that_cannot_be_unpacked_keeps_the_previous_version(self):
        old = self.keep()
        data = bytearray(self.package(files={"big.txt": "x" * 5000}))
        at = data.index(b"big.txt") + len("big.txt")
        data[at + 2] ^= 0xFF
        self.assertIn("error", await self.fy.install_zip(bytes(data)))
        self.assertTrue((old / "main.js").is_file())
        self.assertEqual((self.live / "main.js").read_text(), "1")

    async def test_a_store_install_on_a_full_disk_keeps_the_previous_version(self):
        old = self.keep()
        shutil.copytree(self.live, self.loader.root / "store" / "sample")
        real, shutil.copytree = shutil.copytree, full
        self.addCleanup(setattr, shutil, "copytree", real)
        self.assertIn("No space left", (await self.loader.core("add", "sample"))["error"])
        self.assertTrue((old / "main.js").is_file())

    async def test_a_zip_cannot_bring_a_catalog_record(self):
        data = self.package(files={".catalog.json": "{}"})
        self.assertEqual(await self.fy.install_zip(data), {"ok": "sample"})
        self.assertEqual((self.live / "main.js").read_text(), "new")
        self.assertFalse((self.live / ".catalog.json").exists())

    async def test_a_zip_cannot_turn_a_plugin_into_a_protected_one(self):
        reply = await self.fy.install_zip(self.package(privileged=PROTECTED))
        self.assertIn("administrator", reply["error"])
        self.assertEqual((self.live / "main.js").read_text(), "1")

    async def test_a_store_copy_cannot_turn_a_plugin_into_a_protected_one(self):
        store = self.loader.root / "store" / "sample"
        shutil.copytree(self.live, store)
        meta = {"id": "sample", "name": "Sample", "privileged": PROTECTED}
        (store / "plugin.json").write_text(json.dumps(meta))
        self.assertIn("administrator", (await self.loader.core("add", "sample"))["error"])

    async def test_a_package_may_hold_2000_files_but_not_more(self):
        many = {"assets/%d.txt" % n: "" for n in range(1998)}
        self.assertEqual(await self.fy.install_zip(self.package(files=many)), {"ok": "sample"})
        self.assertIn("error", await self.fy.install_zip(self.package(files={**many, "x": ""})))

    async def test_a_new_protected_plugin_can_still_be_installed(self):
        data = H.mkzip(
            {
                "plugin.json": json.dumps({"id": "other", "name": "O", "privileged": PROTECTED}),
                "main.js": "1",
            }
        )
        self.assertEqual(await self.fy.install_zip(data), {"ok": "other"})


class UpdateQuestionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy

    async def test_a_newer_prerelease_is_not_offered_an_older_release(self):
        meta = {
            "version": "1.2.0-rc.1",
            "source": "https://github.com/o/a",
            "privileged": PROTECTED,
        }
        self.loader.plugin("sample", meta)
        for tag, state in (("v1.1.0", "current"), ("v1.2.0", "update")):
            with self.subTest(tag=tag):
                self.loader.net.json("o/a/releases/latest", {"tag_name": tag, "body": ""})
                checked = (await self.loader.core("check"))["checked"]["sample"]
                self.assertEqual((checked["state"], checked["latest"]), (state, tag))

    async def test_update_says_so_when_the_updates_part_is_broken(self):
        self.loader.plugin("sample", {"source": "https://github.com/o/a"})
        self.fy.MODS["fy_updates"] = None
        reply = await self.loader.core("update", "sample")
        self.assertEqual(reply, {"error": "fy_updates unavailable"})
        found = (await self.loader.core("check"))["checked"]["sample"]
        self.assertEqual(found, {"state": "error", "msg": "fy_updates unavailable"})

    async def test_a_check_explains_a_problem_in_the_same_words_as_an_update(self):
        self.loader.plugin("sample", {"source": "https://github.com/o/a"})
        self.fy.MODS["fy_update_words"] = types.SimpleNamespace(
            explain=lambda e: ("GitHub could not find this.", "HTTP %d" % e.code)
        )
        checked = (await self.loader.core("check"))["checked"]["sample"]
        self.assertEqual(checked, {"state": "error", "msg": "GitHub could not find this."})

    async def test_a_check_still_explains_a_problem_without_those_words(self):
        self.loader.plugin("sample", {"source": "https://github.com/o/a"})
        self.fy.MODS["fy_update_words"] = None
        checked = (await self.loader.core("check"))["checked"]["sample"]
        self.assertIn("not found on GitHub", checked["msg"])


if __name__ == "__main__":
    unittest.main()
