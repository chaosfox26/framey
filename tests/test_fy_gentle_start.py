"""Framey leaves Steam's pages in peace while they do not answer, and says so when they do again.

On 31 December 2026 Framey started while Steam's pages were silent for 18 seconds. It asked them again every five
seconds and sent a script that makes a window, although nothing had answered yet.
"""

import asyncio
import json
import re
import sys
import types

import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_overlay_browser
import fy_panel_window
import jharness as H
import test_fy_overlay_browser as browser
import test_fy_panel as fakes
from test_fy_session_recovery import TAB

LARGE = 1000  # Letters. Every question Framey asks a page is shorter, and every part it brings is longer.


class Clock:
    """fy_session's asyncio, in which five seconds pass at once and every pause is written down."""

    def __init__(self):
        self.pauses, self.ticks = [], 0

    def __getattr__(self, name):
        return getattr(asyncio, name)

    async def sleep(self, seconds):
        self.pauses.append(seconds)
        self.ticks += seconds == 5
        await asyncio.sleep(0.01)


class Silent(H.Page):
    """Takes everything and answers when it is told to."""

    async def send(self, obj):
        self.sent.append(obj)

    def asked(self):
        """The number of each question whether Framey is there."""
        return [
            o["id"]
            for o in self.sent
            if o["params"].get("expression", "").startswith("typeof window.")
        ]

    def answer(self, number, value):
        self.q.put_nowait(json.dumps({"id": number, "result": {"result": {"value": value}}}))


class Quick(Silent):
    async def send(self, obj):
        await super().send(obj)
        if obj["id"] in self.asked():
            self.answer(obj["id"], "object")


class Renewed(Quick):
    """Its first question is asked in a world that is gone when the answer comes."""

    def __init__(self, worlds):
        super().__init__()
        self.worlds = worlds

    async def send(self, obj):
        first = not self.asked()
        await super().send(obj)
        if first and self.asked():
            self.worlds[0].epoch += 1


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.session = self.fy.use("fy_session")
        self.addCleanup(setattr, self.session, "asyncio", asyncio)
        self.clock = self.session.asyncio = Clock()

        async def tabs():
            return [TAB]

        self.fy.tabs = tabs
        self.fy.mono = lambda: 1000 + 5.01 * self.clock.ticks  # A real pause is always a little longer.

    async def attach(self, page, surface="none"):
        async def open_page(cls, url):
            return page

        page.fy = self.fy
        self.fy.WS.open = classmethod(open_page)
        self.fy.UI_SURFACE = surface  # "none": Framey's own window is not in this page.
        probe = "typeof window.__framey_targets"
        task = asyncio.create_task(
            self.fy.session("main", TAB, lambda: self.fy.main_code("main"), probe, lambda url: True)
        )

        async def stop():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        self.addAsyncCleanup(stop)
        self.assertTrue(await H.settle(lambda: page.asked(), 3))
        return task

    def lines(self):
        return self.loader.errors.getvalue()


class ASilentPage(Case):
    async def test_it_is_asked_less_and_less_often(self):
        page, at = Silent(), []
        real = page.send

        async def send(obj):
            before = len(page.asked())
            await real(obj)
            if len(page.asked()) > before:
                at.append(self.clock.ticks)

        page.send = send
        task = await self.attach(page)
        page.abort = lambda: page.q.put_nowait(None)
        self.assertTrue(await H.settle(task.done, 5), "after 35 seconds Framey begins anew")
        gaps = [later - sooner for sooner, later in zip(at, at[1:])]
        self.assertGreaterEqual(len(at), 3, at)
        self.assertEqual(gaps, sorted(set(gaps)), "each pause is longer than the one before")

    async def test_a_late_answer_to_an_earlier_question_counts(self):
        page = Silent()
        task = await self.attach(page)
        self.assertTrue(await H.settle(lambda: len(page.asked()) > 1, 3))
        first = page.asked()[0]
        page.answer(first, "object")
        ticks = self.clock.ticks
        self.assertTrue(await H.settle(lambda: self.clock.ticks > ticks + 5, 3) and not task.done())

    async def test_nothing_large_goes_in_before_the_first_answer(self):
        self.fy.targets = self.fy.use("fy_targets").Targets(self.fy.host)
        await self.fy.targets.add_css("sample", "main", "look", "a{color:red}" * 400)
        page = Silent()
        await self.attach(page)
        large = lambda: [o for o in page.sent if len(json.dumps(o)) > LARGE]
        self.assertTrue(await H.settle(lambda: len(page.asked()) > 1, 3))
        await self.fy.targets.add_css("sample", "main", "more", "b{color:red}" * 400)
        self.assertEqual(large(), [])
        page.answer(page.asked()[-1], "object")  # Something of a Framey before is still in it.
        self.assertTrue(await H.settle(large, 3), "after the answer it comes")
        self.assertIn("a{color:red}", json.dumps(large()))
        self.assertIn("b{color:red}", json.dumps(large()))


    async def test_what_plugins_put_in_meanwhile_arrives_once_and_in_order(self):
        """Also of a plugin made for Framey 1.0: they all go this way. What was taken out again does not come."""
        targets = self.fy.targets = self.fy.use("fy_targets").Targets(self.fy.host)
        await targets.add_js("sample", "main", "first", "window.made_up_1=1")
        page = Silent()
        await self.attach(page)
        await targets.add_js("sample", "main", "second", "window.made_up_2=1")
        await targets.add_js("sample", "main", "gone", "window.made_up_3=1")
        await targets.add_js("other", "main", "third", "window.made_up_4=1")
        await targets.remove("sample", "main", "gone")
        self.assertNotIn("made_up", json.dumps(page.sent))
        page.answer(page.asked()[-1], "undefined")
        self.assertTrue(await H.settle(lambda: len(page.asked()) > 1, 3))
        page.answer(page.asked()[-1], "object")
        ticks = self.clock.ticks
        self.assertTrue(await H.settle(lambda: self.clock.ticks > ticks + 1, 3))
        self.assertEqual(re.findall(r"made_up_\d", json.dumps(page.sent)), ["made_up_1", "made_up_2", "made_up_4"])


class AListThatDoesNotCome(Case):
    async def pauses(self, *ends):
        """What happens at each try to find the page, one after the other, and the pause after each."""
        ends, over = iter(ends), asyncio.Event()

        async def tabs():
            end = next(ends, None)
            if end is None:
                over.set()
                await asyncio.Event().wait()
            if isinstance(end, Exception):
                raise end
            return []

        self.fy.tabs = tabs
        task = asyncio.create_task(
            self.session.keep_attached(self.fy.host, "main", lambda url: True, None, "")
        )
        self.addAsyncCleanup(asyncio.gather, task, return_exceptions=True)
        self.addCleanup(task.cancel)
        await asyncio.wait_for(over.wait(), 3)
        return self.clock.pauses

    async def test_the_pauses_grow_while_steam_is_silent_and_not_when_it_is_not_there(self):
        ends = [TimeoutError()] * 5
        self.assertEqual((await self.pauses(*ends))[:4], [5, 10, 15, 15])

    async def test_a_steam_that_is_not_there_is_looked_for_as_before(self):
        self.assertEqual((await self.pauses(*[ConnectionRefusedError()] * 4))[:3], [5, 5, 5])

    async def test_when_a_silent_steam_was_ended_the_new_one_is_found_as_fast_as_before(self):
        """Steam hangs, somebody restarts it. Framey's button must not wait 15 seconds more for that."""
        gone = [OSError("the port is not owned by this user"), ConnectionRefusedError()]  # What fy_cdp says then.
        ends = [TimeoutError()] * 3 + gone + [TimeoutError()]
        self.assertEqual((await self.pauses(*ends))[:6], [5, 10, 15, 5, 5, 5])

    async def test_a_damaged_part_for_the_window_does_not_keep_framey_out_of_steam(self):
        """The file can be read and run, but its end is missing. Only the line in the log needs it here."""
        name = "fy_panel_window"
        self.addCleanup(sys.modules.__setitem__, name, fy_panel_window)
        self.addCleanup(self.fy.MODS.pop, name, None)
        self.fy.MODS.pop(name, None)
        sys.modules[name] = types.ModuleType(name)
        came = asyncio.Event()

        async def session(*_):
            came.set()

        self.fy.session = session
        clock = iter(range(0, 1000, 20))
        self.fy.mono = lambda: next(clock)
        ends, page = iter([TimeoutError(), TimeoutError()]), dict(TAB)

        async def tabs():
            for end in ends:
                raise end
            return [page]

        self.fy.tabs = tabs
        task = asyncio.create_task(
            self.session.keep_attached(self.fy.host, "main", lambda url: True, None, "")
        )
        self.addAsyncCleanup(asyncio.gather, task, return_exceptions=True)
        self.addCleanup(task.cancel)
        await asyncio.wait_for(came.wait(), 2)

    async def test_after_an_answer_the_pauses_are_short_again(self):
        ends = [TimeoutError(), TimeoutError(), "found", TimeoutError()]
        self.assertEqual((await self.pauses(*ends))[:4], [5, 10, 5, 5])


class TheWindow(unittest.IsolatedAsyncioTestCase):
    async def test_a_page_that_does_not_answer_a_small_question_is_not_told_to_make_a_window(self):
        fake = browser.host(browser.Socket(block=True))
        with mock.patch.object(fy_overlay_browser, "DEADLINE", 0.05):
            adapter = fy_overlay_browser.OverlayBrowser(fake)
            self.assertEqual((await adapter.ensure())["code"], "timeout")
        self.assertEqual(len(fake.socket.sent), 1)
        self.assertLess(len(json.dumps(fake.socket.sent[0])), 200)
        self.assertTrue(adapter.untouched)

    async def test_a_look_at_a_silent_page_is_small_too(self):
        fake = browser.host(browser.Socket(block=True))
        with mock.patch.object(fy_overlay_browser, "DEADLINE", 0.05):
            self.assertIs((await fy_overlay_browser.OverlayBrowser(fake).probe())["ok"], False)
        self.assertLess(len(json.dumps(fake.socket.sent)), 200)

    async def test_what_was_never_made_is_not_closed(self):
        host, asked = fakes.FakeHost(), []

        class Never(fakes.FakeBrowser):
            untouched = True

        steam = Never(asked)
        steam.failure = "ensure"
        window = fy_panel_window.Window(host, lambda enabled: fakes.FakeNative([]), lambda _: steam)
        with self.assertRaises(fy_panel_window.Failure):
            await window.make()
        window.put_away()
        await window.let_go()
        self.assertEqual(asked, [("browser", "ensure")])


class ItIsNoticed(Case):
    def steam(self, **said):
        async def probe(_):
            return {"ok": True, "available": True, **said}

        part = self.fy.use("fy_panel_window").fy_overlay_browser.OverlayBrowser
        self.addCleanup(setattr, part, "probe", part.probe)
        part.probe = probe

    def told(self):
        return [
            line
            for line in self.lines().splitlines()
            if "answer again" in line or "went away" in line
        ]

    async def test_one_line_when_a_silent_page_answers_again(self):
        self.steam(closed=22.4)
        page = Silent()
        await self.attach(page)
        self.assertTrue(await H.settle(lambda: len(page.asked()) > 2, 3))
        page.answer(page.asked()[0], "object")
        self.assertTrue(await H.settle(self.told, 3), self.lines())
        self.assertRegex(
            self.told()[0], r"Steam's pages answer again after \d+ seconds.*22 seconds ago"
        )
        await asyncio.sleep(0.1)
        self.assertEqual(len(self.told()), 1)

    async def test_a_page_that_answers_as_it_should_is_no_news(self):
        self.steam(closed=1)
        page = Quick()
        await self.attach(page)
        self.assertTrue(await H.settle(lambda: self.clock.ticks > 6, 3))
        self.assertEqual(self.told(), [])

    async def test_an_answer_out_of_a_world_that_was_renewed_is_no_silence(self):
        class Iso:
            """fy_iso's stand-in: the world changes once, between a question and its answer."""

            on = held = dead = injected = False
            ctx, epoch = 7, 0

            def __init__(self, *_):
                worlds.append(self)

            async def start(self):
                self.on = True
                return True

            async def renew(self):
                return True

            def event(self, message):
                pass

            def seen(self, value):
                return "ok"

        worlds, use = [], self.fy.host.use
        part = types.SimpleNamespace(Iso=Iso, wanted=lambda raw: True)
        self.fy.host.use = lambda name: part if name == "fy_iso" else use(name)
        self.fy.host.isolation = lambda: "auto"
        self.steam(closed=1)
        page = Renewed(worlds)
        await self.attach(page, surface="main")
        self.assertTrue(await H.settle(lambda: self.clock.ticks > 12, 3))
        self.assertGreater(len(page.asked()), 8, "the next look asks again")
        self.assertEqual(self.told(), [])

    async def test_a_window_that_went_without_being_closed(self):
        part = self.fy.use("fy_panel_window")
        self.steam(closed=16.2)
        part.RETRIES, was = (0, 0), part.RETRIES
        self.addCleanup(setattr, part, "RETRIES", was)
        self.fy.use("fy_panel").get(self.fy.host)._window.went_away()
        self.assertTrue(await H.settle(self.told, 3), self.lines())
        self.assertIn("16 seconds ago", self.told()[0])

    async def test_both_at_once_are_one_line_and_an_unknown_time_is_said(self):
        part = self.fy.use("fy_panel_window")
        self.steam()
        await asyncio.gather(*(part.steam_answers(self.fy.host, 18) for _ in range(3)))
        self.assertEqual(len(self.told()), 1)
        self.assertIn("closed none", self.told()[0])


if __name__ == "__main__":
    unittest.main()
