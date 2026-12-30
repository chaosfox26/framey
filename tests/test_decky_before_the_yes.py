"""Nothing of a Decky plugin that works inside Steam runs before the person's yes, whatever happens in between.

Each case is one that got past the first version: Framey killed during an install, a reload in that moment, a
repaired settings file, a switch turned on while Decky support is off. Made-up plugins, the real service."""

import asyncio
import contextlib
import json
import sys
import types
import unittest
from unittest import mock

import test_decky_question as asking
import fy_rooms  # noqa: E402
import inside_steam
from decky_runtime import install, runtime, steam
from fy_receipts import CatalogError
from inside_steam import home, words

BACKEND = "import pathlib\npathlib.Path(__file__).with_name('RAN').write_text('x')\n\nasync def startup(ctx):\n    pass\n"
HARMLESS = "run()"


class Waiting(asking.Service):
    def answers(self):
        return self.fy.CONF.parent / "decky-rooms.json"

    def loads(self, pid="clock"):
        host = self.fy.host
        meta = self.fy.manifest(self.fy.PLUGINS / pid)
        said = {self.fy.may_load(meta), host.enabled(pid), host.backend_admitted(pid)}
        self.assertEqual(len(said), 1, "every door says the same")
        return said.pop()

    async def row(self, pid="clock"):
        return next(it for it in await self.fy.core("list", None) if it["id"] == pid)

    def program(self, folder):
        """Notes every program that Framey makes ready to run."""
        (folder / "backend.py").write_text(BACKEND)
        backends = self.fy.host.use("fy_backends")
        self.assertTrue(backends.sup(self.fy.host))
        made, real = [], self.fy.host.supervisor.register
        change = mock.patch.object(
            self.fy.host.supervisor,
            "register",
            lambda pid, *a, **k: (made.append(pid), real(pid, *a, **k))[1],
        )
        change.start()
        self.addCleanup(change.stop)
        return made

    async def next_start(self):
        """What a new Framey does with what lies on disk."""
        fy_rooms._ROOMS.pop(self.fy.host, None)
        await runtime.startup(self.fy.host)
        await self.fy.host.use("fy_backends").decky_runtime_start(self.fy.host)

    async def yes(self, pid="clock"):
        ask = (await self.fy.core("enable", pid))["ask"]
        return await self.fy.core("enable", {"id": pid, "yes": ask["answer"]})


class BeforeTheYes(Waiting):
    async def test_a_plugin_that_nobody_was_asked_about_is_off(self):
        """So it is after a kill during an install, too: the files are there, and no answer is."""
        made = self.program(self.decky())
        self.assertFalse(self.loads())
        await self.next_start()
        await self.fy.reload(None)
        self.assertEqual(made, [])
        row = await self.row()
        self.assertEqual((row["enabled"], row["decky_runtime_available"]), (False, True))
        self.assertEqual(row["question"], words.WAITING["new"], "and its card says why")
        self.assertEqual(await self.yes(), {"ok": True})
        self.assertTrue(self.loads())
        self.assertEqual((await self.row())["enabled"], True)
        self.assertNotIn("question", await self.row())
        await self.next_start()
        self.assertTrue(self.loads(), "and the yes is kept")

    async def test_the_answer_is_open_before_the_files_are_there(self):
        """An older yes to the same plugin is forgotten first, also when Framey is killed right after."""
        folder = self.decky()
        await self.yes()
        await runtime.before_install(self.fy.host, "clock", folder)
        fy_rooms._ROOMS.pop(self.fy.host, None)
        self.assertFalse(self.loads())

    async def test_changed_code_waits_again_and_says_that_it_asks_for_more(self):
        folder = self.decky()
        await self.yes()
        (folder / "vendor/decky/dist/index.js").write_text("SteamClient.Apps.x(); SteamClient.User.y()")
        row = await self.row()
        self.assertEqual((row["enabled"], row["question"]), (False, words.WAITING["more"]))

    async def test_a_plugin_the_person_turned_off_has_no_question(self):
        self.decky()
        await self.fy.core("disable", "clock")
        self.assertNotIn("question", await self.row())

    async def test_an_install_starts_nothing_and_leaves_no_switch_behind(self):
        folder = self.decky()
        made = self.program(folder)
        there = folder.lstat()
        await runtime.before_install(self.fy.host, "clock", folder)
        await install._start(
            self.fy.host, "clock", folder, (there.st_dev, there.st_ino), lambda: None
        )
        self.assertEqual((folder.exists(), made, self.loads()), (True, [], False))
        self.assertEqual(self.fy.settings()["disabled"], [])
        self.decky(HARMLESS)
        await runtime.before_install(self.fy.host, "clock", folder)
        self.assertTrue(self.loads(), "a version that needs nothing of Steam is simply on")

    async def test_if_an_older_yes_cannot_be_forgotten_nothing_is_installed(self):
        folder = self.decky()
        await self.yes()
        with mock.patch("fy_store.write_json_atomic", side_effect=OSError(28, "full")):
            with self.assertRaises(OSError):
                await runtime.before_install(self.fy.host, "clock", folder)
        self.assertFalse(self.loads())

    @contextlib.contextmanager
    def damaged(self, lost, how):
        """As in a Framey that starts with this file of inside_steam/ missing or emptied."""
        with (
            mock.patch.dict(sys.modules),
            mock.patch.dict(vars(inside_steam)),
            mock.patch.dict(vars(steam)),
            mock.patch.dict(fy_rooms._ROOMS, clear=True),
        ):
            for name in [*sys.modules]:
                if name.startswith(("inside_steam.", "decky_runtime.steam.")) and name != "inside_steam.ready":
                    package, _, part = name.rpartition(".")
                    del sys.modules[name]
                    vars(sys.modules[package]).pop(part, None)
            name = "inside_steam." + lost
            sys.modules[name] = types.ModuleType(name) if how == "emptied" else None
            yield

    async def test_a_damaged_part_says_what_to_do_and_turns_nothing_on(self):
        self.decky()
        folder = self.decky(pid="sun")
        for lost in ("home", "answers", "shown"):
            for how in ("missing", "emptied"):
                with self.subTest(lost + " " + how), self.damaged(lost, how):
                    said = await self.fy.core("enable", "clock")
                    self.assertEqual(said, {"error": fy_rooms.DAMAGED})
                    self.assertIn("Repair", fy_rooms.DAMAGED)
                    self.assertFalse(self.loads())
                    for update in (False, True):
                        with self.assertRaises(CatalogError) as caught:
                            await runtime.before_install(self.fy.host, "sun", folder, update)
                        self.assertEqual(caught.exception.message, fy_rooms.DAMAGED)
                    self.assertFalse(self.loads("sun"))
                    self.assertIsNone(runtime.still_allowed(self.fy.host, "clock"))
        self.assertIn("ask", await self.fy.core("enable", "clock"), "whole again")

    async def test_repaired_settings_do_not_turn_it_on(self):
        self.decky()
        self.assertIn("ask", await self.fy.core("enable", "clock"))
        self.fy.CONF.write_text('{"disabled": ["clo')
        await self.fy.core("settings_repair", None)
        self.assertFalse(self.loads())

    async def test_a_lost_or_damaged_answer_file_means_not_yet_asked(self):
        self.decky()
        for damage in ("{", "[]", '{"plugins": {"clock": 1}}', None):
            with self.subTest(damage):
                fy_rooms._ROOMS.pop(self.fy.host, None)
                if not self.loads():
                    await self.yes()
                self.assertTrue(self.loads())
                self.answers().unlink() if damage is None else self.answers().write_text(damage)
                fy_rooms._ROOMS.pop(self.fy.host, None)
                self.assertFalse(self.loads())

    async def test_turned_on_while_decky_support_is_off(self):
        self.decky()
        with (
            mock.patch.object(self.manager, "handle_of", lambda host: None),
            mock.patch.object(self.manager, "allowed", lambda host, meta: False),
        ):
            await self.fy.core("enable", "clock")
        await self.next_start()
        self.assertFalse(self.loads())
        self.assertFalse(self.answers().exists() and "clock" in self.answers().read_text())

    async def test_more_than_was_agreed_to_waits_again_also_with_lost_settings(self):
        self.decky()
        await self.yes()
        await self.fy.core("disable", "clock")
        self.decky(asking.GAMES + ";friendStore.x")
        self.assertIn("ask", await self.fy.core("enable", "clock"))
        self.fy.CONF.write_text("{}")
        self.assertFalse(self.loads())

    async def test_plugins_from_before_that_need_nothing_of_steam_go_on_by_themselves(self):
        self.decky(HARMLESS, "lamp")
        self.decky(asking.GAMES)
        await self.next_start()
        self.assertEqual((self.loads("lamp"), self.loads()), (True, False))
        with mock.patch.object(home, "look", wraps=home.look) as look:
            await self.next_start()
        self.assertEqual([it.args[0].name for it in look.call_args_list], ["clock"], "read once")
        self.assertTrue(self.loads("lamp"))

    async def test_code_that_cannot_be_read_is_not_taken_for_harmless(self):
        self.decky()
        with mock.patch.object(home, "look", side_effect=OSError("made up")):
            await self.next_start()
            self.assertFalse(self.loads())
            with self.assertRaises(OSError):
                await self.fy.core("enable", "clock")
        self.assertFalse(self.loads())

    async def test_a_decky_part_that_cannot_tell_counts_as_not_yet_asked(self):
        self.decky()
        await self.yes()
        with mock.patch.object(fy_rooms, "_mark", side_effect=RuntimeError("made up")):
            self.assertFalse(self.loads())

    async def test_framey_s_own_plugins_never_wait(self):
        self.loader.plugin("sun")
        with mock.patch.object(fy_rooms, "waits", side_effect=AssertionError):
            self.assertTrue(self.loads("sun"))

    async def test_today_nobody_waits_and_nothing_is_kept(self):
        self.decky()
        with (
            mock.patch.object(asking.ready, "READY", False),
            mock.patch.object(home, "look", side_effect=AssertionError),
        ):
            await self.next_start()
            await runtime.before_install(self.fy.host, "clock", "/nowhere")
            self.assertTrue(self.loads())
            self.assertTrue((await self.row())["enabled"])
        self.assertFalse(self.answers().exists())


if __name__ == "__main__":
    unittest.main()
