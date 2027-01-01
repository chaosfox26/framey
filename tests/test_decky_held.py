"""Decky plugins Framey keeps out for now, because of what they do and not of a missing part.

Every package here is made up. Only the names are those of real plugins; no code of theirs is used.
"""

import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE / "fixtures" / "j")]
import jharness
from test_decky_flags import HELPER, Packages
from test_fy_decky_import_flow import ImportCase, decky, original_package

from decky_runtime import runtime
from decky_runtime.compat import decky_flags

HELD = {
    "Quick User Switcher": "sign in to Steam again",
    "MuraDeck": "whole screen", "Web Browser": "a window of Steam's own",
    "AutoFlatpaks": "another look",
    "DeckyParty File Manager": "all of your home folder",
    "Decky LSFG-VK": "Lossless Scaling",
    "Decky-SpoofDPI": "no internet",
}
SIMILAR = ("Quick User Switcher Lite", "User Switcher", "Mura Deck", "MuraDeck 2", "Quick")


def manifest(name, **more):
    return json.dumps({"name": name, "flags": [], "api_version": 1, **more})


class HeldPackageTests(Packages):
    def named(self, name, flags=(), version="1.0.0", **more):
        files = {
            "plugin.json": manifest(name, flags=list(flags), **more),
            "package.json": json.dumps({"version": version, "type": "module"}),
        }
        return self.package([], files)

    def test_every_version_is_refused_with_the_reason_and_as_not_yet(self):
        for name, words in HELD.items():
            for flags, version in (([], "1.0.0"), (["_root"], "9.4.1"), (["debug"], "2.0.0")):
                with self.subTest(name=name, version=version):
                    said = self.refused(*self.named(name, flags, version))
                    self.assertIn(words, said)
                    self.assertTrue(said.startswith("Not yet: "), said)
                    self.assertNotIn("never", said)
                    self.assertLess(len(said), 200)

    def test_other_capitals_or_spaces_are_the_same_plugin(self):
        for name in ("muradeck", " MuraDeck ", "QUICK  USER\tSWITCHER"):
            with self.subTest(name=name):
                self.assertIn("Not yet", self.refused(*self.named(name)))

    def test_framey_own_list_cannot_let_one_in(self):
        data, sha = self.named("MuraDeck", ["root"])
        self.review(sha)
        self.assertIn("Not yet", self.refused(data, sha))

    async def test_an_ordinary_plugin_with_a_similar_name_gets_in_and_starts(self):
        for index, name in enumerate(SIMILAR):
            with self.subTest(name=name):
                folder = self.bring_in(*self.named(name, ["_root"]), name=f"similar-{index}")
                backend = self.backend(folder)
                await backend.start()
                self.assertIs(await backend.call("ping", []), True)
                await backend.stop()

    async def test_the_helper_of_a_ready_wrapped_copy_does_not_start(self):
        for index, name in enumerate(HELD):
            with self.subTest(name=name):
                ran = self.base / f"ran-{index}"
                helper = f"open({str(ran)!r}, 'w').close()\n" + HELPER
                data, sha = self.package([], {"main.py": helper})
                folder = self.bring_in(data, sha, name=f"wrapped-{index}")
                (folder / "vendor/decky/plugin.json").write_text(manifest(name))
                backend = self.backend(folder)
                with self.assertRaisesRegex(ValueError, "Not yet"):
                    await backend.start()
                await backend.stop()
                self.assertFalse(ran.exists())


class HeldInTheStoreTests(ImportCase):
    async def bring(self, name):
        data = original_package(extra={"plugin.json": manifest(name, flags=["_root"])})
        sha = self.hashes["1.0.0"] = hashlib.sha256(data).hexdigest()
        self.feed[0]["name"] = name
        self.feed[0]["versions"][1]["hash"] = sha
        self.archives[decky.CDN + sha + ".zip"] = data
        return await self.invoke(await self.selection())

    async def refused_here(self, name):
        result = await self.bring(name)
        self.assertEqual(result.get("code"), "unsupported_profile", result)
        self.assertIn(HELD[name], result["error"])
        self.assertIn("Not yet", result["error"])
        self.assertFalse(self.destination().exists())
        self.assertEqual(self.host.reloads, [])

    async def test_the_store_refuses_the_first_and_leaves_nothing(self):
        await self.refused_here("Quick User Switcher")

    async def test_the_store_refuses_the_second_and_leaves_nothing(self):
        await self.refused_here("MuraDeck")

    async def test_the_store_lets_a_similar_name_in(self):
        self.assertEqual((await self.bring("MuraDeck 2")).get("ok"), "decky-31")


class HeldByLinkAndFileTests(unittest.IsolatedAsyncioTestCase):
    """Both hand their bytes to install_zip, which takes no plain Decky package at all."""

    async def asyncSetUp(self):
        self.loader = jharness.Loader()
        self.addAsyncCleanup(self.loader.close)

    async def test_a_link_or_a_file_brings_neither_in(self):
        for name in HELD:
            for own in ({}, {"id": "decky-made-up"}):
                with self.subTest(name=name, own=own):
                    data = original_package(extra={"plugin.json": manifest(name, **own)})
                    self.assertIn("error", await self.loader.fy.install_zip(data))
                    self.assertEqual(list(self.loader.plugins.glob("*decky*")), [])


class OneListTests(unittest.TestCase):
    def test_the_store_page_gets_every_note_of_the_reviewed_packages(self):
        listed = json.loads(decky_flags.LIST.read_text(encoding="utf-8"))["packages"]
        notes = {sha256: entry["note"] for sha256, entry in listed.items()}
        self.assertEqual(decky_flags.notes(), notes)
        line = "const FRAMEY_DECKY_NOTES = " + json.dumps(notes) + ";"
        self.assertEqual(runtime.frontend_bundle().count(line), 1)
        for sha256, note in notes.items():
            with self.subTest(
                note=note
            ):  # What can happen, and what to do; short enough to be read.
                self.assertLessEqual(len(note), 125)
                self.assertEqual(note.count(". ") + note.endswith("."), 2)

    def test_the_importer_and_the_store_page_read_the_same_list(self):
        self.assertEqual(set(decky_flags.HELD), {name.casefold() for name in HELD})
        line = "const FRAMEY_DECKY_HELD = " + json.dumps(decky_flags.HELD) + ";"
        self.assertEqual(runtime.frontend_bundle().count(line), 1)
        changed = {"made up": "It is made up"}
        with mock.patch.object(decky_flags, "HELD", changed):
            self.assertIn(json.dumps(changed), runtime.frontend_bundle())
            self.assertFalse(decky_flags.decide([], name="Made Up")["allowed"])
            self.assertTrue(decky_flags.decide([], name="MuraDeck")["allowed"])


if __name__ == "__main__":
    unittest.main()
