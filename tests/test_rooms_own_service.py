"""Plugins made for Framey with a part inside Steam ("steam": "steam.js"): the question, the yes, their rooms and their
events, through Framey's real service. The rooms themselves are a list here, so Steam's page is not touched."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import fy_rooms  # noqa: E402
import test_decky_question  # noqa: E402
import test_decky_rooms_in_step as in_step  # noqa: E402
from decky_runtime import runtime  # noqa: E402
from inside_steam import framey_plugins, home  # noqa: E402

PART = "Framey.register({ start(steam) { steam.game(box => box.append('made up')); } });"


class OwnPlugins(test_decky_question.Service):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.host = self.fy.host
        self.rooms = in_step.Kept(self.host, lambda pid: None)
        change = mock.patch.dict(fy_rooms._ROOMS, {self.host: self.rooms})
        change.start()
        self.addCleanup(change.stop)

    def own(self, code=PART, pid="lamp", steam="steam.js", backend="def call(method, arg): pass"):
        about = {"name": "Lamp", "steam": steam}
        return self.loader.plugin(pid, about, backend=backend, extra={"steam.js": code})

    async def settle(self):
        for _ in range(200):
            await asyncio.sleep(0.005)
            if not fy_rooms._JOBS.get(self.host):
                return
        self.fail("a job did not end")

    async def yes(self, pid="lamp"):
        ask = (await self.fy.core("enable", pid))["ask"]
        said = await self.fy.core("enable", {"id": pid, "yes": ask["answer"]})
        self.assertEqual(said, {"ok": True})
        await self.settle()
        return ask

    def loads(self, pid="lamp"):
        return self.host.may_load(self.host.manifest(self.host.plugin_dir(pid)))

    async def row(self, pid="lamp"):
        return next(it for it in await self.fy.core("list", None) if it["id"] == pid)

    async def test_nothing_of_it_runs_before_the_yes(self):
        self.own(PART + "SteamClient.Apps.x()")
        self.assertFalse(self.loads())
        row = await self.row()
        self.assertEqual(row["enabled"], False)
        self.assertIn("asks you first", row["question"])
        ask = await self.yes()
        self.assertEqual(ask["may"], "It may change Steam's pages, and use your games and your files.")
        self.assertTrue(self.loads())
        self.assertEqual(self.rooms.did, [("on", "lamp", True)])
        self.assertEqual(self.rooms._wanted["lamp"].kind, "framey")
        row = await self.row()
        self.assertEqual((row["enabled"], row["background"]), (True, True))
        self.assertNotIn("question", row)
        await self.fy.core("disable", "lamp")
        await self.settle()
        self.assertEqual(self.rooms.did[1:], [("off", "lamp", True)], "while it could still save")
        self.assertEqual(await self.fy.core("enable", "lamp"), {"ok": True}, "asked once")

    async def test_a_plugin_without_such_a_file_is_never_asked_about(self):
        for steam in (None, 5, "", "steam.css", "missing.js", "../lamp/steam.js", "/etc/steam.js", "a\\b.js"):
            with self.subTest(steam):
                self.own(steam=steam)
                self.assertTrue(self.loads())
                self.assertEqual(await self.fy.core("enable", "lamp"), {"ok": True})
        await self.settle()
        self.assertEqual(self.rooms.did, [])

    async def test_a_new_version_goes_on_unless_it_asks_for_more(self):
        self.own()
        await self.yes()
        self.own(PART + "// new")
        await self.fy.reload("lamp")
        await self.settle()
        self.assertTrue(self.loads())
        self.assertEqual([it[0] for it in self.rooms.did], ["on", "off", "on"])
        self.own(PART + "friendStore.x()")
        await self.fy.reload("lamp")
        await self.settle()
        self.assertFalse(self.loads())
        self.assertIn("more of Steam", (await self.row())["question"])
        self.assertEqual([it[0] for it in self.rooms.did[3:]], ["off"])

    async def test_another_plugin_with_its_name_is_asked_about_anew(self):
        self.own()
        await self.yes()
        self.fy.use("fy_install").forget_yes(self.host, "lamp")
        await self.fy.reload("lamp")
        await self.settle()
        self.assertFalse(self.loads())

    async def test_it_stays_when_decky_support_ends(self):
        self.own()
        self.decky()
        await self.yes()
        await self.yes("clock")
        self.rooms.did.clear()
        await runtime.shutdown(self.host)
        self.assertEqual([it[:2] for it in self.rooms.did], [("off", "clock")])
        runtime._CLOSING.discard(self.host)

    async def test_at_the_start_of_framey(self):
        self.own()
        await self.yes()
        self.rooms.did.clear()
        self.rooms._wanted.clear()
        self.own(PART + "// changed while Framey was off")
        with mock.patch.object(self.manager, "resume", new=mock.AsyncMock()):
            await self.host.start_parts()
        await self.settle()
        self.assertEqual(self.rooms.did, [("on", "lamp", False)])

    async def test_a_damaged_part_stops_no_other_plugin(self):
        self.own()
        self.loader.plugin("sun")
        for lost in ("ready", "rooms", "in_step"):

            def inside(name, lost=lost, real=fy_rooms._inside):
                if name == lost:
                    raise SyntaxError("made up")
                return real(name)

            with self.subTest(lost), mock.patch.object(fy_rooms, "_inside", inside):
                with mock.patch.dict(fy_rooms._ROOMS, clear=lost == "rooms"):
                    self.assertEqual(await self.fy.core("enable", "sun"), {"ok": True})
                    self.assertTrue(self.loads("sun"))
                    self.assertEqual(await self.fy.core("disable", "sun"), {"ok": True})
                    self.fy.use("fy_install").forget_yes(self.host, "sun")
                    await self.row()

    async def test_its_helper_is_heard_in_steam_and_in_the_window(self):
        self.own()
        await self.yes()
        heard, shown, surface = [], [], self.fy.use("fy_surface")

        async def emit_all(host, events, context):
            shown.extend(e["payload"] for e in events)

        with (
            mock.patch.object(self.rooms, "tell", lambda pid, name, what: heard.append(what)),
            mock.patch.object(surface, "ui_sender", lambda host: "open"),
            mock.patch.object(surface, "emit_all", emit_all),
        ):
            self.fy.sup()
            for number in range(5):
                self.fy.supervisor.events.put("lamp", "tick", number)
            await asyncio.sleep(0.4)
            self.rooms._open.clear()  # The room is gone for a while. The window does not wait for it.
            self.fy.supervisor.events.put("lamp", "tick", 5)
            await asyncio.sleep(0.4)
        self.assertEqual((heard, shown), ([*range(5)], [*range(6)]))

    async def test_what_goes_to_the_room(self):
        folder = self.own()
        said = await framey_plugins.opening(self.host, "lamp")
        self.assertEqual(said, {"name": "Lamp", "code": PART})
        (folder / "steam.js").write_text("/" * (framey_plugins.MOST + 1))
        with self.assertRaises(ValueError):
            await framey_plugins.opening(self.host, "lamp")
        (folder / "steam.js").unlink()
        (folder / "steam.js").symlink_to(folder / "main.js")
        self.assertIn(home.OTHER, home.look(folder, framey_plugins).uses)


if __name__ == "__main__":
    unittest.main()
