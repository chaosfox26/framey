"""The repair card works wherever Framey's window is, always offers a way on, and goes away."""

import asyncio
import json
import pathlib
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from test_fy_panel_parts import FIRST, MISTAKE, ParsingPage

NEXT = "b" * 40
SMOKE_OK = subprocess.CompletedProcess([], 0, b"framey-smoke-ok\n", b"")
SMOKE_BAD = subprocess.CompletedProcess([], 0, b"\n", b"")


def cards(page):
    """What the card was told on this page, in order. A removal is {"close": 1}."""
    out = []
    for text in page.exprs():
        if "Framey needs a repair" in text:
            out.append(json.loads(text.rsplit("})(", 1)[-1][:-1]))
        elif "framey-rescue" in text:
            out.append({"close": 1})
    return out


class CardCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await self.start()
        self.smoke = mock.patch("subprocess.run", return_value=SMOKE_OK)
        self.run = self.smoke.start()
        self.addCleanup(self.smoke.stop)

    async def start(self):
        """A new Framey, as after a restart."""
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root, self.restarts = self.loader.fy, self.loader.root, []
        self.bak = self.fy.sib(".bak")
        self.fy.restart = lambda: self.restarts.append(1)
        self.loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": "v9.0.0"})
        self.loader.net.commit("chaosfox26", "framey", "v9.0.0", NEXT)
        package = H.mkzip(H.full_tree(), top="x")
        self.loader.net.archive("chaosfox26", "framey", NEXT, package)

    def back_up(self):
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns("plugins", "store"))

    async def attach(self, name="main", page=None):
        page, task = await H.attach(self.loader, name, page or ParsingPage(FIRST))
        self.addCleanup(task.cancel)
        return page

    async def healthy(self, name):
        self.assertTrue(await H.settle(lambda: getattr(self.fy.LIVE.get(name), "core", None)))

    def press(self, page, method="loader_update", token=None, arg=None):
        token = token or next(c["token"] for c in reversed(cards(page)) if "token" in c)
        page.bind(id=1, gen="rescue", plugin="_core", method=method, arg=arg, t=token)

    async def broken_updates(self):
        """Framey is in its own window, and its update part turns out to be broken."""
        self.fy.UI_SURFACE = "panel"
        main, own = await self.attach("main"), await self.attach("panel")
        await self.healthy("panel")
        self.fy.MODS["fy_updates"] = None
        own.bind(id=1, gen="g", plugin="_core", method="loader_check")
        self.assertTrue(await H.settle(lambda: "token" in (cards(main) or [{}])[-1]))
        return main, own


class PlaceTests(CardCase):
    async def test_the_card_is_in_steam_and_in_framey_s_own_window_and_both_repair(self):
        for place in (0, 1):
            with self.subTest(place=("Steam", "own window")[place]):
                await self.start()
                page = (await self.broken_updates())[place]
                self.assertTrue(await H.settle(lambda: "token" in (cards(page) or [{}])[-1]))
                self.press(page)
                self.assertTrue(await H.settle(lambda: self.restarts), cards(page))
                self.assertEqual((self.root / ".version").read_text(), NEXT)

    async def test_with_no_window_at_all_the_card_in_steam_still_works(self):
        main = await self.attach(page=self.damaged_first())
        self.assertTrue(await H.settle(lambda: "token" in (cards(main) or [{}])[-1]))
        await self.fy.switch_panel_surface("none", {"open": False})
        again = await self.attach("main")
        self.assertTrue(await H.settle(lambda: cards(again)), "redrawn on the new connection")
        self.assertIn("inject.js", cards(again)[-1]["problem"])
        self.press(again)
        self.assertTrue(await H.settle(lambda: self.restarts), cards(again))

    def damaged_first(self):
        path = self.root / "inject.js"
        path.write_text(path.read_text() + "\n" + MISTAKE)
        return None

    async def test_the_card_waits_for_other_work_instead_of_saying_busy(self):
        main, _ = await self.broken_updates()
        self.fy.LOCK = asyncio.Lock()
        await self.fy.LOCK.acquire()
        self.press(main)
        await asyncio.sleep(0.3)
        self.assertFalse(any("Busy" in str(c) for c in cards(main)))
        self.fy.LOCK.release()
        self.assertTrue(await H.settle(lambda: self.restarts), cards(main))


class KeyTests(CardCase):
    async def test_the_card_s_key_opens_its_own_buttons_and_nothing_else(self):
        main, _ = await self.broken_updates()
        token = cards(main)[-1]["token"]
        self.assertNotIn(token, (self.fy.CORE_TOK, *self.fy.TOKS))
        self.loader.plugin("sample")
        self.press(main, "uninstall", arg={"id": "sample"})
        self.press(main, token="0" * 32)
        main.bind(id=2, gen="g", plugin="_core", method="uninstall", arg={"id": "sample"}, t=token)
        main.bind(id=3, gen="g", plugin="_core", method="loader_update", t=token)
        await asyncio.sleep(0.3)
        self.assertTrue((self.loader.plugins / "sample").exists())
        self.assertEqual((self.loader.net.calls, self.restarts), ([], []))

    async def test_no_key_works_before_there_is_a_card(self):
        main = await self.attach()
        await self.healthy("main")
        for token in (None, "", "None"):
            main.bind(id=1, gen="rescue", plugin="_core", method="loader_update", t=token)
        await asyncio.sleep(0.2)
        self.assertEqual(self.loader.net.calls, [])


class RemovalTests(CardCase):
    async def test_a_healthy_start_removes_the_card_of_the_framey_before_it(self):
        for surface in ("main", "panel", "none"):
            with self.subTest(surface=surface):
                await self.start()
                self.fy.UI_SURFACE = surface
                main = await self.attach("main")
                if surface == "panel":
                    await self.attach("panel")
                self.assertTrue(await H.settle(lambda: cards(main)))
                self.assertEqual(cards(main)[-1], {"close": 1})

    async def test_the_card_goes_once_a_left_out_file_is_put_right(self):
        path = self.root / "fy-catalog.js"
        whole = path.read_text()
        path.write_text(whole + "\n" + MISTAKE)
        page = await self.attach()
        self.assertTrue(await H.settle(page.cards))
        path.write_text(whole)
        page.probe = "undefined"
        await self.fy.refresh()
        self.assertTrue(await H.settle(lambda: cards(page)[-1] == {"close": 1}))
        self.assertIsNone(self.fy.CARD)

    async def test_a_missing_bar_button_that_comes_back_takes_the_card_away(self):
        session = self.fy.use("fy_session")
        real = session.asyncio

        class Quick:
            def __getattr__(self, name):
                return getattr(real, name)

            async def sleep(self, seconds):
                await real.sleep(0.03 if seconds == 5 else seconds)

        session.asyncio = Quick()
        self.addCleanup(setattr, session, "asyncio", real)
        main = await self.attach("main", H.Page(probe="object"))
        bar = await self.attach("bar", H.Page())
        self.assertTrue(await H.settle(lambda: "token" in (cards(main) or [{}])[-1]))
        bar.probe = "object"
        self.assertTrue(await H.settle(lambda: cards(main)[-1] == {"close": 1}))


class SayItTests(CardCase):
    async def test_a_repair_at_start_that_failed_is_said_on_the_card_until_it_works(self):
        self.back_up()
        (self.root / "plugins").rename(self.bak / "plugins")
        with mock.patch.object(pathlib.Path, "rename", side_effect=OSError("disk is full")):
            self.assertFalse(self.fy.recover())
        main = await self.attach("main")
        self.assertTrue(await H.settle(lambda: "token" in (cards(main) or [{}])[-1]), cards(main))
        self.assertIn("disk is full", cards(main)[-1]["problem"])
        await self.start()
        main = await self.attach("main")
        self.assertTrue(await H.settle(lambda: cards(main)))
        self.assertEqual(cards(main)[-1], {"close": 1})

    async def test_a_window_that_cannot_be_started_leads_to_the_card(self):
        seen = []

        async def rescue(broken, stop):
            seen.append(broken)

        def fail():
            raise RuntimeError("made-up fault")

        async def nothing():
            pass

        self.fy.rescue, self.fy.start_surface_watches = rescue, fail
        self.fy.start_parts = nothing
        with mock.patch.object(asyncio.get_running_loop(), "add_signal_handler"):
            await asyncio.wait_for(self.fy.main(), 5)
        self.assertEqual(seen, [["fy_surface"]])
        self.assertIn("made-up fault", self.loader.errors.getvalue())


class QuickStartTests(CardCase):
    async def test_a_start_with_nothing_to_repair_checks_the_whole_copy_no_more_than_needed(self):
        asked = []
        real = self.fy.loader_ok
        self.fy.loader_ok = lambda d: asked.append(d) or real(d)
        self.assertFalse(self.fy.recover())
        self.assertEqual(asked, [])
        self.assertNotIn("fy_install", self.fy.MODS)
        self.back_up()
        self.assertFalse(self.fy.recover())
        self.assertEqual(asked, [self.root])


class WayOnTests(CardCase):
    async def test_a_backup_that_does_not_start_is_refused_and_the_working_copy_stays(self):
        self.back_up()
        (self.bak / "fy_session.py").write_text("\n")
        (self.root / "which").write_text("working")
        self.smoke.stop()  # The real check has to find this one.
        try:
            reply = await self.fy.loader_roll(None)
        finally:
            self.smoke.start()
        self.assertIn("Repair", reply["error"])
        self.assertEqual((self.root / "which").read_text(), "working")
        self.assertTrue((self.bak / "fy_session.py").exists())

    async def test_repair_replaces_a_backup_that_does_not_start(self):
        self.back_up()
        self.run.side_effect = lambda args, **kw: (
            SMOKE_BAD if str(self.bak) in args[-1] else SMOKE_OK
        )
        reply = await self.fy.loader_update({"repair": True, "confirm": True})
        self.assertEqual(reply, {"ok": "framey", "tag": "v9.0.0", "restart": True})

    async def test_repair_next_to_a_good_backup_points_to_it(self):
        self.back_up()
        reply = await self.fy.loader_update({"repair": True, "confirm": True})
        self.assertIn("Use previous version", reply["error"])
        self.assertTrue(self.bak.exists())

    async def test_a_start_does_not_bring_back_a_backup_that_does_not_start(self):
        self.back_up()
        (self.root / "fy_net.py").unlink()
        self.run.return_value = SMOKE_BAD
        self.assertFalse(self.fy.recover())
        self.assertTrue(self.bak.exists())
        self.assertFalse((self.root / "fy_net.py").exists())


if __name__ == "__main__":
    unittest.main()
