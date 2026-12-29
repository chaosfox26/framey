"""Removing a plugin whose clean-up did not run, or failed, says so. In the real service."""

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/fixtures/j")]
import jharness
from decky_runtime import importer
from optional_backend_fixture import install_runtime, package_files
from test_decky_backend_limits import archive
from test_decky_uninstall import plugin

OWN = """
async def call(method, arg):
    return "hello"
"""
OWN_HOOK = """
async def uninstall(ctx):
    %s
"""
BROKEN = "raise RuntimeError('made up fault at the start')\n"


class Removal(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = jharness.Loader()
        self.fy = self.loader.fy
        self.addCleanup(os.environ.__setitem__, "HOME", os.environ["HOME"])
        os.environ["HOME"] = str(self.loader.home)

    async def asyncTearDown(self):
        await self.loader.close()

    def noted(self):
        file = Path(self.loader.home, "noted")
        return file.read_text().split() if file.exists() else []

    async def decky(self, pid="decky-1", **what):
        install_runtime(self.loader.home, package_files())
        self.decks = self.fy.use("fy_decky_runtime")
        self.assertTrue((await self.decks.resume(self.fy.host))["enabled"])
        raw, sha = archive(plugin(**what))
        importer.import_plugin(raw, sha, Path(self.fy.PLUGINS) / pid, pid)
        await self.fy.core("reload", pid)
        self.fy.load_backends()
        await self.fy.decky_runtime_start()
        await self.fy.supervisor.call(pid, "ping", {"args": [], "legacy": False})

    async def own(self, backend, made_for=1):
        """A plugin made for Framey; without `made_for` it is one from the time of Framey 1.0."""
        self.loader.plugin("mine", {"api": made_for} if made_for else {}, backend=backend)
        await self.fy.core("reload", "mine")

    async def remove(self, pid="decky-1"):
        reply = await self.fy.core("uninstall", {"id": pid})
        self.assertTrue(reply.get("ok"), reply)
        self.assertFalse((Path(self.fy.PLUGINS) / pid).exists())
        return reply.get("warning", "")

    async def test_the_usual_removal_tidies_up_and_says_nothing(self):
        await self.decky()
        self.assertEqual((await self.remove(), self.noted().count("uninstall")), ("", 1))

    async def test_one_that_was_turned_off_first_is_not_started_and_the_person_is_told(self):
        await self.decky()
        await self.fy.core("disable", "decky-1")
        said = await self.remove()
        self.assertNotIn("uninstall", self.noted())
        self.assertRegex(said, "did not tidy up")
        self.assertRegex(said, "turned? on|turn it on")

    async def test_so_is_one_that_goes_while_decky_support_is_off(self):
        await self.decky()
        await self.decks.set_enabled(self.fy.host, False)
        self.assertRegex(await self.remove(), "did not tidy up")

    async def test_a_clean_up_that_fails_is_told_with_its_reason(self):
        await self.decky(more="raise OSError('could not put the made up setting back')")
        self.assertRegex(await self.remove(), "could not tidy up.*made up setting")

    async def test_one_without_a_clean_up_never_worries_anybody(self):
        await self.decky(hook="")
        await self.fy.core("disable", "decky-1")
        self.assertEqual(await self.remove(), "")

    async def test_an_ordinary_function_with_such_a_name_is_no_clean_up(self):
        await self.decky(hook="async def uninstall(self, name):\n        return name")
        await self.fy.core("disable", "decky-1")
        self.assertEqual(await self.remove(), "")
        await self.own(OWN + "\ndef _uninstall():\n    pass\n\nclass App:\n    def uninstall(self):\n        pass\n")
        await self.fy.core("disable", "mine")
        self.assertEqual(await self.remove("mine"), "")

    async def test_plugins_made_for_framey_are_told_the_same_way(self):
        await self.own(OWN + OWN_HOOK % "raise OSError('made up')")
        self.assertRegex(await self.remove("mine"), "could not tidy up.*made up")
        await self.own(OWN + OWN_HOOK % "pass")
        await self.fy.core("disable", "mine")
        self.assertRegex(await self.remove("mine"), "did not tidy up")

    async def test_a_broken_plugin_without_a_clean_up_goes_without_a_word(self):
        await self.own(BROKEN + OWN)
        self.assertEqual(await self.remove("mine"), "")

    async def test_a_broken_plugin_that_has_one_says_that_it_did_not_run(self):
        await self.own(BROKEN + OWN + OWN_HOOK % "pass")
        self.assertRegex(await self.remove("mine"), "tidy up")

    async def test_one_made_for_1_0_never_had_a_clean_up_so_nothing_is_missed(self):
        await self.own(OWN + OWN_HOOK % "return 1", made_for=None)
        self.assertTrue(self.fy.for_1_0(self.fy.manifest(self.fy.PLUGINS / "mine")))
        await self.fy.core("disable", "mine")
        self.assertEqual(await self.remove("mine"), "")


if __name__ == "__main__":
    unittest.main()
