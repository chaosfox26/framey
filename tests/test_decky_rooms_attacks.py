"""Rooms under attack: what the first review of them made happen, and must not happen again.

Made-up plugins, on the stand-in for Steam in a real browser. Three things matter most: no innocent plugin is
blamed, Steam's own work is never cut, and nothing of a plugin outlives its room."""

import asyncio
import dataclasses
import json
import os
import signal
import socket
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from decky_runtime.steam import answers, home  # noqa: E402
from rooms_case import CALM, HEAD, RoomsCase, health, loops  # noqa: E402

HOST_AND_FRAMES = "[!!window.__frameyRooms, document.querySelectorAll('iframe').length]"
ROOMS = "window.__frameyRooms?.state().rooms.map(r => [r.id, r.state])"
IDLE = "\nexport default () => ({});"
BUSY = "{ let s = 0; for (let i = 0; i < %d; i++) s += i; return s; }"


class Attacked(RoomsCase):
    async def alive(self, code="1", limit=5):
        try:
            return await self.ask(code, limit)
        except (asyncio.TimeoutError, TimeoutError):
            return "FROZEN"


class WhoseCode(Attacked):
    def browser_pages(self):
        for it in Path("/proc").iterdir():
            try:
                if (
                    it.name.isdigit()
                    and os.getpgid(int(it.name)) == self.steam.browser.pid
                    and b"--type=renderer" in (it / "cmdline").read_bytes()
                ):
                    yield int(it.name)
            except OSError:
                pass

    async def pause_the_browser(self, seconds):
        pages = list(self.browser_pages())
        self.assertTrue(pages)
        for it in pages:
            os.kill(it, signal.SIGSTOP)
        await asyncio.sleep(seconds)
        for it in pages:
            os.kill(it, signal.SIGCONT)

    async def test_a_page_that_only_paused_blames_nobody(self):
        """After the pause the halt takes hold in the next code that runs: often a plugin's timer."""
        await self.on(
            "ticker",
            HEAD + "setInterval(() => { steam.ticks = (steam.ticks || 0) + 1; }, 10);" + IDLE,
        )
        for turn in range(12):
            await asyncio.sleep(0.3 + turn * 0.05)
            self.rooms._watcher.soon()
            await asyncio.sleep(0.02)
            await self.pause_the_browser(0.9 + turn * 0.1)
            await asyncio.sleep(1)
            self.assertIsNone(self.off("ticker"), "pause %d" % turn)

    async def test_the_one_that_loops_is_named_and_not_the_one_it_keeps_calling(self):
        for work in (2000, 3000000):  # The second is nearly always in the innocent one's code.
            with self.subTest(work):
                await self.on(
                    "innocent",
                    HEAD
                    + "const old = () => 1; steam.work = () => old() + (() => %s)();"
                    % (BUSY % work)
                    + IDLE,
                )
                await self.on("guilty", loops("setTimeout(() => { for (;;) steam.work(); }, 300);"))
                await self.gone("guilty")
                self.assertEqual((self.off("innocent"), self.off("guilty")), (None, "froze"))
                self.assertEqual(self.rooms.state()["open"], ["innocent"])

    async def test_a_search_in_text_without_end_is_a_loop_too(self):
        """Here no line of the plugin runs over and over: the browser itself is busy for it."""
        await self.on("calm", CALM)
        await self.on(
            "search", loops("setTimeout(() => /^(a+)+$/.test('a'.repeat(60) + '!'), 300);")
        )
        await self.gone("search")
        self.assertEqual((self.off("search"), self.off("calm")), ("froze", None))

    async def test_when_it_is_not_certain_nobody_is_named_and_all_go(self):
        """The browser calls the innocent one for the guilty one, so no halt can tell the two apart."""
        await self.on("innocent", HEAD + "steam.work = () => %s;" % (BUSY % 200000) + IDLE)
        await self.on(
            "guilty",
            loops("setTimeout(() => { Array.from({ length: 1e9 }, steam.work); }, 300);"),
        )
        await self.gone("innocent")
        self.assertEqual((self.off("innocent"), self.off("guilty")), ("stuck", "stuck"))
        self.assertEqual(await self.alive(), 1)

    async def test_a_plugin_that_steams_own_endless_loop_calls_is_not_named(self):
        """Steam's code goes round in circles and calls this plugin each time. Its code always comes back."""
        await self.on("called", HEAD + "steam.each = () => %s;" % (BUSY % 300000) + IDLE)
        await self.ask("steam.tick = () => { for (;;) steam.each(); }; steam.go = true; 1")
        await self.gone("called")
        self.assertEqual(self.off("called"), "stuck")

    async def test_promises_without_end_blame_nobody_wrongly(self):
        await self.on("innocent", HEAD + "steam.work = () => %s;" % (BUSY % 200000) + IDLE)
        await self.on(
            "guilty",
            loops(
                "const again = () => { Promise.resolve().then(steam.work).then(again); }; setTimeout(again, 300);"
            ),
        )
        await self.gone("innocent")
        self.assertEqual((self.off("innocent"), self.off("guilty")), ("stuck", "stuck"))

    async def test_ending_a_loop_does_not_lose_the_answer_and_take_everybody(self):
        await self.on("calm", CALM)
        await self.on("hide", loops("addEventListener('pagehide', () => { for (;;); });"))
        await self.rooms.turn_off("hide")
        await asyncio.sleep(5)
        self.assertEqual((self.off("calm"), self.rooms.state()["steam"]), (None, ""))
        self.assertEqual(await self.alive(ROOMS), [["calm", "open"]])
        self.assertEqual(self.rooms.state()["open"], ["calm"])


class SteamsOwnWork(Attacked):
    async def test_the_end_of_framey_does_not_cut_it(self):
        await self.on("calm", CALM)
        await self.ask("steam.worked = false; setTimeout(() => steam.busyFor(4500), 50); 1")
        await asyncio.sleep(0.2)
        began = time.monotonic()
        await self.rooms.close()
        self.assertLess(time.monotonic() - began, 5.5)
        await asyncio.sleep(3)
        self.assertEqual(
            await self.ask("[steam.worked, ...%s]" % HOST_AND_FRAMES),
            [True, False, 0],
            "its work is finished, and the rooms are gone all the same",
        )

    async def test_the_end_of_framey_does_not_cut_it_where_it_calls_a_plugin(self):
        await self.on("called", HEAD + "steam.each = () => %s;" % (BUSY % 300000) + IDLE)
        await self.ask(
            "steam.worked = false; setTimeout(() => { const end = Date.now() + 4500;"
            " while (Date.now() < end) steam.each(); steam.worked = true; }, 50); 1"
        )
        await asyncio.sleep(0.2)
        await self.rooms.close()
        await asyncio.sleep(3)
        self.assertEqual(
            await self.ask("[steam.worked, ...%s]" % HOST_AND_FRAMES), [True, False, 0]
        )


class NothingOutlivesItsRoom(Attacked):
    async def test_a_function_put_straight_into_steam_that_loops_once_more(self):
        """The browser cannot halt code whose frame is gone, so this takes the blunt stop, and nobody is named."""
        await self.on(
            "direct", loops("let n = 0; steam.tick = () => { if (++n > 2) return; for (;;); };")
        )
        await self.ask("steam.go = true; 1")
        await self.gone("direct")
        await asyncio.sleep(1)
        self.assertIsNotNone(self.rooms._line, "it keeps watch for a while after a freeze")
        await self.until(lambda: self.rooms._line is None, 25)
        self.assertEqual(await self.alive(), 1)
        self.assertEqual(
            self.rooms.state()["steam"], "", "it answers again, and the card says nothing else"
        )

    async def test_a_loop_left_behind_by_an_ordinary_off(self):
        """Nothing froze before it, and no other room is open. Somebody watches all the same."""
        await self.on("leaver", HEAD + "steam.left = () => { for (;;); };" + IDLE)
        await self.rooms.turn_off("leaver")
        self.assertEqual(self.rooms.state()["open"], [])
        await self.ask("setTimeout(() => steam.left(), 200); 1")
        await self.until(lambda: self.rooms.state()["steam"], 10)
        self.assertIn("Steam does not answer", self.rooms.state()["steam"], "and it is said")
        await self.until(lambda: not self.rooms.state()["steam"], 25)
        self.assertEqual(await self.alive(), 1)
        await self.until(lambda: self.rooms._line is None, 25)
        self.assertEqual(self.off("leaver"), None, "nobody is named")

    async def test_the_card_says_what_clears_steam_only_for_one_that_changed_its_pages(self):
        said = {}
        for pid, uses in (("pages", (home.PAGES, home.GAMES)), ("games", (home.GAMES,))):
            plugin = dataclasses.replace(self.plugin(pid, CALM), uses=uses)
            self.assertEqual(self.rooms.may_have_left(pid), "", "it was never in Steam")
            self.rooms.agree(plugin)
            self.assertEqual(await self.rooms.turn_on(plugin), {"on": True})
            self.assertEqual(self.rooms.may_have_left(pid), "", "it is on")
            await self.rooms.turn_off(pid)
            said[pid] = self.rooms.may_have_left(pid)
        self.assertEqual(said, {"pages": "Restart the headset to clear what it may have left.", "games": ""})
        await self.rooms.close()
        self.assertEqual(self.framey().may_have_left("pages"), said["pages"], "also for the next Framey")
        with mock.patch.object(answers, "_this_start", lambda: "another"):
            self.assertEqual(self.framey().may_have_left("pages"), "", "the headset was restarted")

    async def test_the_watch_after_an_ordinary_off_ends_and_leaves_nothing(self):
        await self.on("calm", CALM)
        await self.rooms.turn_off("calm")
        self.assertIsNotNone(self.rooms._line)
        await self.until(lambda: self.rooms._line is None, 10)
        self.assertEqual(await self.ask("[!!window.__frameyRooms, document.querySelectorAll('iframe').length]"), [False, 0])
        self.assertIsNone(self.rooms.answers.in_page)

    async def test_turned_on_again_while_it_still_watches(self):
        await self.on("calm", CALM)
        line = self.rooms._line
        await self.rooms.turn_off("calm")
        self.assertEqual(await self.on("calm", CALM), {"on": True})
        self.assertIs(self.rooms._line, line)
        await asyncio.sleep(4)
        self.assertEqual(self.rooms.state()["open"], ["calm"])

    async def test_a_function_that_freezes_steam_for_ever_is_said_to_need_a_restart(self):
        """Framey cannot take such a function out. It says what helps, and does not try for ever."""
        await self.on("direct", loops("steam.tick = () => { for (;;); };"))
        await self.ask("steam.go = true; 1")
        await self.until(lambda: "restart" in self.rooms.state()["steam"], 30)
        await self.until(lambda: self.rooms._line is None)
        self.assertEqual(self.off("direct"), "froze")

    async def test_a_function_left_in_steam_draws_nothing(self):
        await self.on("calm", CALM)
        await self.on(
            "left",
            HEAD
            + "function Badge() { if (steam.off) throw new Error('x'); return 'badge'; }"
            + "steam.draw = () => [h(Badge, { key: 1 }), window.SP_JSX.jsx(Badge, {}, 2), window.SP_JSX.jsxs(Badge, {}, 3)];"
            + IDLE,
        )
        await self.ask(
            "(async () => { steam.way.push('/library/app/700101'); await new Promise(e => setTimeout(e, 300)); })()"
        )
        self.assertIn("badgebadgebadge", await self.ask("steam.text()"))
        await self.rooms.turn_off("left")
        text = await self.ask(
            "(async () => { steam.off = true; steam.redraw(); await new Promise(e => setTimeout(e, 300)); return steam.text(); })()"
        )
        self.assertNotIn("ERROR", text)
        self.assertNotIn("badge", text)

    async def freeze_after_drawing(self, code):
        await self.on("calm", CALM)
        await self.on("drew", loops(code + "\nsetTimeout(() => { for (;;); }, 700);"))
        await self.gone("drew")
        await asyncio.sleep(0.3)

    async def test_a_pop_up_goes_with_the_frozen_plugin(self):
        await self.freeze_after_drawing(
            "const D = window.SP_REACTDOM, box = parent.document.body.appendChild(parent.document.createElement('div'));"
            "D.createRoot(box).render(h(() => D.createPortal(h('div', { id: 'overlay' }, 'x'), parent.document.body)));"
        )
        self.assertFalse(await self.ask("!!document.getElementById('overlay')"))

    async def test_an_element_of_steams_that_it_drew_into_stays(self):
        await self.ask(
            "document.body.append(Object.assign(document.createElement('nav'), { id: 'steambar' })); 1"
        )
        await self.freeze_after_drawing(
            "window.SP_REACTDOM.createRoot(parent.document.getElementById('steambar')).render('mine');"
        )
        self.assertEqual(await self.ask("document.getElementById('steambar')?.textContent"), "")

    async def test_no_code_of_a_frozen_plugin_runs_again_through_react(self):
        await self.freeze_after_drawing(
            "const store = steam.store = { v: 0, ears: new Set() }; steam.ran = 0; const ran = () => { steam.ran++; };"
            "const listen = f => { store.ears.add(f); return () => { ran(); store.ears.delete(f); }; };"
            "const Inner = R.forwardRef((_, ref) => { R.useImperativeHandle(ref, () => ({})); return 'y'; });"
            "class Old extends R.Component { componentWillUnmount() { ran(); } render() { ran(); return 'z'; } }"
            "function Part() { R.useSyncExternalStore(listen, () => { ran(); return store.v; }); R.useEffect(() => ran); ran();"
            " return h('b', { ref: ran }, h(Inner, { ref: ran }), h(Old)); }"
            "const box = parent.document.body.appendChild(parent.document.createElement('div'));"
            "window.SP_REACTDOM.createRoot(box).render(h(Part)); setTimeout(() => { steam.before = steam.ran; }, 600);"
        )
        got = await self.ask(
            "(async () => { steam.store.v++; for (const f of [...steam.store.ears]) f();"
            " await new Promise(e => setTimeout(e, 300)); return [steam.before > 0, steam.ran - steam.before]; })()"
        )
        self.assertEqual(got, [True, 0])


class Moments(Attacked):
    async def test_turned_off_while_it_loads(self):
        await self.on("calm", CALM)
        slow = "await new Promise(e => setTimeout(e, 1500));\nexport default () => { steam.started = true; return {}; };"
        opening = asyncio.ensure_future(self.on("slow", HEAD + slow))
        await asyncio.sleep(0.6)
        await self.rooms.turn_off("slow")
        self.assertFalse((await opening)["on"])
        await asyncio.sleep(2)
        self.assertEqual(
            await self.ask("[%s, !!steam.started]" % ROOMS), [[["calm", "open"]], False]
        )

    async def test_turned_off_while_steam_is_busy(self):
        """The page cannot do it in time, and does it when it can. Nobody is blamed and nothing is cut."""
        framey = self.framey(health.Times(quiet=0))
        await self.on("calm", CALM, framey)
        await self.on("off", CALM, framey)
        await self.ask("steam.worked = false; setTimeout(() => steam.busyFor(6500), 50); 1")
        await asyncio.sleep(0.2)
        await framey.turn_off("off")
        self.assertEqual(framey.state()["open"], ["calm"])
        await asyncio.sleep(3.5)
        self.assertEqual(await self.ask("[steam.worked, %s]" % ROOMS), [True, [["calm", "open"]]])
        self.assertEqual((self.off("off", framey), framey.state()["steam"]), (None, ""))

    async def test_framey_ends_while_the_first_line_is_opened(self):
        gate, real = asyncio.Event(), self.rooms.host.tabs

        async def tabs():
            await gate.wait()
            return await real()

        self.rooms.host.tabs = tabs
        opening = asyncio.ensure_future(self.on("late", CALM))
        await asyncio.sleep(0.2)
        await self.rooms.close()
        gate.set()
        self.assertFalse((await opening)["on"])
        self.assertIsNone(self.rooms._line)
        self.assertEqual(
            await self.ask("[...%s, steam.calm || 0]" % HOST_AND_FRAMES), [False, 0, 0]
        )

    async def test_framey_ends_while_the_host_is_put_in(self):
        for wait in (0, 0.02, 0.05, 0.1, 0.2):
            with self.subTest(wait):
                framey = self.framey()
                opening = asyncio.ensure_future(self.on("late", CALM, framey))
                await asyncio.sleep(wait)
                await framey.close()
                await opening
                await asyncio.sleep(0.5)
                self.assertEqual(await self.ask(HOST_AND_FRAMES), [False, 0])

    async def test_the_watcher_fails_while_the_page_is_stuck(self):
        await self.on("looper", loops("setTimeout(() => { for (;;); }, 700);"))

        async def broken(*_):
            raise RuntimeError("a mistake of ours")

        self.rooms._watcher._freeze = broken
        await self.until(lambda: self.rooms._line is None, 20)
        self.assertEqual(await self.alive(HOST_AND_FRAMES), [False, 0])
        self.assertEqual(self.off("looper"), "unwatched")

    async def test_a_goodbye_that_loops_later_when_framey_ends(self):
        await self.on("calm", CALM)
        await self.on(
            "badbye",
            HEAD + "export default () => ({ async onDismount() { await null; for (;;); } });",
        )
        await self.on("calmtoo", CALM)
        began = time.monotonic()
        await self.rooms.close()
        self.assertLess(time.monotonic() - began, 5.5)
        await asyncio.sleep(1)
        self.assertEqual(await self.alive(HOST_AND_FRAMES), [False, 0])
        self.assertEqual(
            await self.ask("document.querySelectorAll('[data-framey-room]').length"), 0
        )
        self.assertIsNone(json.loads(self.file.read_text())["in_page"])

    async def test_a_request_that_would_hold_steam_is_refused(self):
        deaf = socket.socket()
        self.addCleanup(deaf.close)
        deaf.bind(("127.0.0.1", 0))
        deaf.listen(5)
        address = "http://127.0.0.1:%d/" % deaf.getsockname()[1]
        await self.on(
            "sync",
            HEAD
            + "steam.sent = []; for (const how of [[false], [0], [undefined], [true], []]) {"
            + " const it = new XMLHttpRequest(); try { it.open('GET', '%s', ...how); steam.sent.push('open'); it.abort(); }"
            % address
            + " catch (error) { steam.sent.push(error.name); } }"
            + IDLE,
        )
        self.assertEqual(await self.alive("steam.sent"), ["InvalidAccessError"] * 3 + ["open"] * 2)

    async def test_again_at_once_after_a_freeze(self):
        await self.on("calm", CALM)
        for _ in range(3):
            self.assertEqual((await self.on("again", loops("for (;;);")))["code"], "froze")
        self.assertEqual(await self.on("again", CALM), {"on": True})
        self.assertEqual(await self.ask(ROOMS), [["calm", "open"], ["again", "open"]])


if __name__ == "__main__":
    unittest.main()
