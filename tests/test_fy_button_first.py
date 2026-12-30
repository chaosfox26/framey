"""Framey's button appears first and works, whatever else is still starting."""

import asyncio
import types
import unittest
from unittest import mock

import test_fy_way_in as way
from test_fy_way_in import H, WayInCase

BAR = {"url": way.STEAM + "?vrOverlayKey=valve.steam.gamepadui.bar"}


class SlowStartTests(WayInCase):
    """Decky takes for ever to start."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.own_window()
        program = "async def call(m, a):\n    return 1\n"
        self.loader.plugin("sample", {"api": 1}, main=None, backend=program)
        # Without a plugin of Decky its support would rest, and take no time at all.
        self.loader.plugin("deck-lamp", {"api": 1, "decky_compat": {"profile": 1}}, main="")
        self.pages.append(dict(BAR, id="bar", webSocketDebuggerUrl="ws://made-up/bar"))
        self.cut = []

        async def resume(host):
            try:
                await asyncio.Event().wait()
            finally:
                self.cut.append("decky")

        async def shutdown(host):
            pass

        self.fy.MODS["fy_decky_runtime"] = types.SimpleNamespace(
            resume=resume,
            shutdown=shutdown,
            allowed=lambda *a: False,
            status=lambda host: {"enabled": False},
        )
        signals = []
        with mock.patch.object(
            asyncio.get_running_loop(),
            "add_signal_handler",
            lambda name, call: signals.append(call),
        ):
            self.running = asyncio.ensure_future(self.fy.main())
            await asyncio.sleep(0.05)
        self.addCleanup(self.running.cancel)
        self.stop = signals[0]

    def bar(self):
        return any(
            "FYBar" in text for page in self.sent_to if page.name == "bar" for text in page.exprs()
        )

    async def test_the_button_is_there_and_opens_framey(self):
        self.assertTrue(await H.settle(self.bar, 2))
        self.assertEqual(self.cut, [], "Decky is still starting")
        reply = await asyncio.wait_for(self.fy.core("toggle", {"anchor_x": 0.5}), 10)
        self.assertFalse(reply.get("error"), reply)
        self.assertEqual((self.fy.UI_SURFACE, self.fy.PANEL), ("panel", True))

    async def test_after_a_restart_from_the_window_it_opens_again_by_itself(self):
        self.assertTrue(await H.settle(self.bar, 2))
        with mock.patch.object(self.fy.use("fy_reopen"), "PATIENCE", 0.3):  # Decky never ends here.
            reply = await asyncio.wait_for(self.fy.core("toggle", {"again": True, "anchor_x": 0.5}), 10)
        self.assertFalse(reply.get("error"), reply)
        self.assertEqual((self.fy.UI_SURFACE, self.fy.PANEL), ("panel", True))

    async def test_broken_rooms_keep_no_event_from_the_window(self):
        def broken(*_):
            raise RuntimeError("made up")

        rooms = types.SimpleNamespace(shutdown=self.fy.MODS["fy_decky_runtime"].shutdown)
        surface = self.fy.use("fy_surface")
        self.assertTrue(await H.settle(lambda: self.fy.supervisor, 2))
        self.fy.MODS["fy_rooms"] = rooms
        self.assertEqual(surface.inside_steam(self.fy.host), [], "one that cannot say it at all")
        rooms.only_there = broken
        self.assertEqual(surface.inside_steam(self.fy.host), [])
        rooms.only_there = rooms.hearing = lambda host: ["sample"]
        rooms.tell = broken
        events, lines = self.fy.supervisor.events, []

        def send(times):
            for _ in range(times):
                events.put("sample", "made-up", 1, 0)
                surface.flush(self.fy.host)
            self.assertFalse(events.pending(["sample"]))
            return len([it for it in lines if "do not reach" in it])

        with mock.patch.object(self.fy, "log", lambda *words: lines.append(" ".join(map(str, words)))):
            self.assertEqual(send(5), 1, "one line, not one for each event")
            rooms.tell = lambda *_: None
            send(1)
            rooms.tell = broken
            self.assertEqual(send(5), 2, "it had worked again")

    async def test_plugin_programs_run_while_decky_is_still_starting(self):
        self.assertTrue(await H.settle(lambda: self.fy.supervisor, 2))
        self.assertIn("sample", self.fy.supervisor.status())
        self.assertEqual(self.cut, [], "Decky is still starting")

    async def test_a_stop_does_not_wait_for_it(self):
        self.assertTrue(await H.settle(self.bar, 2))
        page = next(page for page in self.sent_to if page.name == "bar")
        before = len(page.exprs())
        self.stop()
        await asyncio.wait_for(self.running, 2)
        self.assertIn(self.fy.WIPE_BAR, page.exprs()[before:], "the button is taken away")
        self.assertEqual(self.cut, ["decky"])


if __name__ == "__main__":
    unittest.main()
