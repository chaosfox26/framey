"""Rooms follow what is turned on in Framey: the whole way through Framey's real service, with made-up plugins. The
rooms themselves are a list here, so Steam's page is not touched."""

import asyncio
import pathlib
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from decky_runtime import runtime  # noqa: E402
from decky_runtime.steam import ready, rooms  # noqa: E402
from test_decky_question import Service  # noqa: E402


class Kept(rooms.Rooms):
    """Real answers and refusals, and no page."""

    def __init__(self, host, news):
        super().__init__(host, news=news, ready=True)
        self.did, self.panels = [], []

    async def turn_on(self, plugin, person=True):
        said = self._refused(plugin, person)
        if not said:
            self.did.append(("on", plugin.id, person))
            self._wanted[plugin.id] = plugin
            self._open.add(plugin.id)
        return said or {"on": True}

    async def turn_off(self, pid):
        if self._wanted.pop(pid, None):
            self.did.append(("off", pid, self.host.enabled(pid)))

    async def show(self, pid, place):
        self.panels.append((pid, place))
        return ""


class InStep(Service):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.told = []
        self.rooms = Kept(self.fy.host, self.told.append)
        change = mock.patch.dict(runtime._ROOMS, {self.fy.host: self.rooms})
        change.start()
        self.addCleanup(change.stop)

    async def settle(self):
        for _ in range(200):
            await asyncio.sleep(0.005)
            if not runtime._JOBS.get(self.fy.host):
                return
        self.fail("a job did not end")

    async def on(self, pid="clock"):
        ask = await self.fy.core("enable", pid)
        if "ask" in ask:
            ask = await self.fy.core("enable", {"id": pid, "yes": ask["ask"]["answer"]})
        self.assertEqual(ask, {"ok": True})
        await self.settle()

    async def test_on_off_and_loaded_anew(self):
        self.decky()
        await self.on()
        self.assertEqual(self.rooms.did, [("on", "clock", True)])
        await self.fy.core("disable", "clock")
        await self.settle()
        self.assertEqual(
            self.rooms.did[1:], [("off", "clock", True)], "it left while it could still save"
        )
        await self.on()
        await self.fy.reload("clock")
        await self.settle()
        self.assertEqual([it[0] for it in self.rooms.did[2:]], ["on", "off", "on"])
        await self.fy.reload()
        await self.settle()
        self.assertEqual(self.rooms.did[5:], [("off", "clock", True), ("on", "clock", False)])

    async def test_a_removed_plugin_leaves_steam_first(self):
        self.decky()
        await self.on()
        self.assertEqual((await self.fy.core("uninstall", "clock")).get("ok"), True)
        await self.settle()
        self.assertEqual(self.rooms.did[1:], [("off", "clock", True)])

    async def test_nothing_opens_without_a_yes_or_a_need(self):
        self.decky()  # On, but nobody has been asked.
        self.decky("run()", "lamp")
        await self.fy.reload()
        await self.settle()
        self.assertEqual(self.rooms.did, [])

    async def test_while_rooms_are_not_ready_nothing_is_done(self):
        self.decky()
        await self.on()
        self.rooms.did.clear()
        with mock.patch.object(ready, "READY", False), mock.patch.dict(runtime._ROOMS, clear=True):
            await self.fy.reload()
            await self.settle()
            self.assertEqual(self.fy.host in runtime._ROOMS, False)
            self.assertEqual(await runtime.panel(self.fy.host, "clock", "0" * 16), {"room": False})
            self.assertIn("FRAMEY_DECKY_ROOMS = false", runtime.frontend_bundle())
        self.assertIn("FRAMEY_DECKY_ROOMS = true", runtime.frontend_bundle())

    async def test_an_older_decky_part_is_left_alone(self):
        self.decky("run()")
        entry = SimpleNamespace(waits=lambda host, pid: False)
        with mock.patch.object(
            self.manager, "handle_of", lambda host: SimpleNamespace(entry=entry)
        ):
            await self.fy.reload("clock")
            token = self.fy.new_tok("clock")
            said = await self.asks(token, {"place": "0" * 16})
        self.assertEqual(said, {"room": False})

    async def asks(self, token, arg):
        allowed, arg = self.fy.authorize({"method": "decky_room", "t": token, "arg": arg})
        self.assertTrue(allowed)
        return await self.fy.core("decky_room", arg)

    async def test_the_window_shows_the_panel_of_its_own_plugin_only(self):
        self.decky()
        self.decky("run()", "lamp")
        await self.on()
        await self.on("lamp")
        token, mark = self.fy.new_tok("clock"), "0123456789abcdef"
        self.assertEqual(
            await self.asks(token, {"place": mark, "pid": "lamp"}), {"room": True, "why": ""}
        )
        self.assertEqual(await self.asks(token, {"place": ""}), {"room": True, "why": ""})
        self.assertEqual(self.rooms.panels, [("clock", mark), ("clock", "")])
        for wrong in ("']", mark + "\n", 5, None, mark * 2):
            self.assertIn("error", await self.asks(token, {"place": wrong}), repr(wrong))
        self.assertEqual(len(self.rooms.panels), 2)
        self.assertEqual(await self.asks(self.fy.new_tok("lamp"), {"place": mark}), {"room": False})

    async def test_events_of_a_helper_go_into_steam_also_with_framey_s_window_closed(self):
        self.decky()
        self.decky("run()", "lamp")
        await self.on()
        await self.on("lamp")
        heard = []
        with mock.patch.object(self.rooms, "tell", lambda *what: heard.append(what)):
            self.fy.sup()
            events = self.fy.supervisor.events
            events.put("lamp", "tick", 0)
            for number in range(12):
                events.put("clock", "tick", number)
            await asyncio.sleep(0.4)
        self.assertEqual(heard, [("clock", "tick", number) for number in range(12)])
        self.assertEqual(events.pending(), 1, "the other plugin's waits for the window")
        self.fy.use("fy_session").clear_events(self.fy.host)
        self.assertEqual(events.pending(), 0)

    async def test_with_the_window_open_each_hears_all_of_its_own_and_in_order(self):
        self.decky()
        self.decky("run()", "lamp")
        await self.on()
        await self.on("lamp")
        heard, shown, surface = [], [], self.fy.use("fy_surface")

        async def emit_all(host, events, context):
            shown.extend((e["plugin"], e["payload"]) for e in events)

        with (
            mock.patch.object(self.rooms, "tell", lambda pid, name, what: heard.append(what)),
            mock.patch.object(surface, "ui_sender", lambda host: "open"),
            mock.patch.object(surface, "emit_all", emit_all),
        ):
            self.fy.sup()
            for pid in ("clock", "lamp"):  # The clock's are the older ones, so the window would come to them first.
                for number in range(100):
                    self.fy.supervisor.events.put(pid, "tick", number)
            await asyncio.sleep(1)
        self.assertEqual(heard, [*range(100)])
        self.assertEqual(shown, [("lamp", number) for number in range(100)])

    async def test_events_wait_until_the_room_is_open(self):
        self.decky()
        await self.on()
        heard = []
        for name, begin, ready in (
            ("on its way", self.rooms._open.clear, lambda: self.rooms._open.add("clock")),
            (
                "starting",
                lambda: self.rooms._stops.update(clock=asyncio.Event()),
                self.rooms._stops.clear,
            ),
        ):
            with (
                self.subTest(name),
                mock.patch.object(self.rooms, "tell", lambda pid, name, what: heard.append(what)),
            ):
                begin()
                self.fy.sup()
                events = self.fy.supervisor.events
                events.put("clock", "tick", 1)
                await asyncio.sleep(0.25)
                self.assertEqual((heard, events.pending()), ([], 1))
                self.assertIsNone(self.fy.host.FLUSH, "nothing looks again and again meanwhile")
                ready()
                self.fy.host.events_ready()  # What `news` in runtime.py does.
                await asyncio.sleep(0.25)
                self.assertEqual((heard, events.pending()), ([1], 0))
                heard.clear()


if __name__ == "__main__":
    unittest.main()
