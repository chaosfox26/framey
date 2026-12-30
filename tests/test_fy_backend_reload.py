"""What plugins are told, and what still works, while Framey reloads them."""

import asyncio
import pathlib
import signal
import sys
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))

import jharness as H

QUICK = """
import asyncio
import os
import framey_api


async def call(method, arg):
    if method == "link":
        return await framey_api.resource_url("data", arg)
    if method == "short":
        await asyncio.sleep(arg)
    return os.getpid() if method in ("who", "short") else arg


def startup():
    with open("starts", "a") as f:
        f.write("%d" % os.getpid() + chr(10))


def unload(reason):
    with open("reasons", "a") as f:
        f.write(reason + chr(10))
"""
SLOW = """
import pathlib
import time


def call(method, arg):
    return arg


def unload(reason):
    pathlib.Path("unloading").touch()
    end = time.monotonic() + 30
    while not pathlib.Path("finish").exists() and time.monotonic() < end:
        time.sleep(0.02)
"""


class ReloadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)

    def data(self, pid):
        return self.loader.fy.dirs(pid).data

    def reasons(self, pid):
        return (self.data(pid) / "reasons").read_text().split()

    async def start(self):
        fy = self.loader.fy
        self.loader.plugin("quick", {"api": 1}, backend=QUICK)
        self.loader.plugin("slow", {"api": 1}, backend=SLOW)
        fy.load_backends()
        for pid in ("quick", "slow"):
            self.assertEqual(await fy.backend(pid, "x", 1), 1)
        patience = mock.patch.object(fy.use("fy_supervisor"), "UNLOAD_WAIT", 30)
        patience.start()
        self.addCleanup(patience.stop)
        return fy

    async def reload_until_only_slow_is_ending(self, fy):
        reload = fy.spawn(fy.reload())
        self.assertTrue(await H.settle(lambda: (self.data("slow") / "unloading").exists()))
        return reload

    async def finish(self, reload):
        self.assertFalse(reload.done())
        (self.data("slow") / "finish").touch()
        await reload

    def starts(self, pid):
        return [int(n) for n in (self.data(pid) / "starts").read_text().split()]

    async def test_reload_all_never_tells_a_plugin_it_is_being_uninstalled(self):
        fy = await self.start()
        reload = await self.reload_until_only_slow_is_ending(fy)
        self.assertEqual(await fy.backend("quick", "x", 2), 2)
        new = await fy.backend("quick", "who", None)
        await self.finish(reload)
        self.assertEqual(await fy.backend("quick", "who", None), new)  # neither ended nor doubled
        self.assertEqual(self.starts("quick")[1:], [new])
        self.assertEqual(self.reasons("quick"), ["reload"])
        self.assertEqual(await fy.backend("slow", "x", 3), 3)

    async def test_a_page_that_keeps_calling_is_always_answered_and_never_by_the_old_program(self):
        fy = await self.start()
        old, seen = await fy.backend("quick", "who", None), []
        reload = fy.spawn(fy.reload())
        await asyncio.sleep(0)
        end = time.monotonic() + 1.5
        while time.monotonic() < end or len(seen) < 10:
            seen.append(await fy.backend("quick", "who", None))
            await asyncio.sleep(0.01)
        await self.finish(reload)
        seen.append(await fy.backend("quick", "who", None))
        new = seen[-1]
        self.assertIn(seen, ([new] * len(seen), [old] + [new] * (len(seen) - 1)))
        self.assertEqual(self.starts("quick"), [old, new])
        self.assertEqual(self.reasons("quick"), ["reload"])

    async def test_two_reloads_at_once_give_a_page_no_error_either(self):
        fy = await self.start()
        (self.data("slow") / "finish").touch()
        first = await fy.backend("quick", "who", None)
        running = asyncio.ensure_future(fy.backend("quick", "short", 0.5))
        await asyncio.sleep(0.1)
        both = [fy.spawn(fy.reload())]
        await asyncio.sleep(0.2)
        both.append(fy.spawn(fy.reload()))
        while not all(t.done() for t in both):
            await fy.backend("quick", "x", 1)
        self.assertEqual(await running, first)
        self.assertEqual(self.starts("quick")[-1], await fy.backend("quick", "who", None))
        self.assertEqual(set(self.reasons("quick")), {"reload"})

    async def test_a_page_that_opens_a_stopped_plugin_just_before_a_reload_is_answered(self):
        fy = self.loader.fy
        self.loader.plugin("quick", {"api": 1}, backend=QUICK)
        for delay in (0, 0, 0.02, 0.06):
            await fy.reload()
            self.assertEqual(fy.supervisor.status()["quick"]["state"], "stopped")
            page = asyncio.ensure_future(fy.backend("quick", "x", 5))
            await asyncio.sleep(delay)
            await fy.reload()
            self.assertEqual(await page, 5)
        self.assertNotIn("quick", fy.FAILS)

    async def test_a_page_that_waits_for_room_during_a_reload_is_answered(self):
        fy = self.loader.fy
        for pid in ("busy", "quick"):
            self.loader.plugin(pid, {"api": 1}, backend=QUICK)
        fy.load_backends()
        with mock.patch.object(fy.supervisor.places, "most", lambda: 1):
            running = asyncio.ensure_future(fy.backend("busy", "short", 30))
            self.assertTrue(
                await H.settle(lambda: fy.supervisor.status()["busy"]["state"] == "ready")
            )
            page = asyncio.ensure_future(fy.backend("quick", "x", 5))
            await asyncio.sleep(0.1)
            await fy.reload()
            self.assertEqual(await page, 5)
        with self.assertRaises(fy.use("fy_supervisor").BackendError):
            await running
        self.assertNotIn("quick", fy.FAILS)

    async def test_a_reload_that_is_cancelled_does_not_freeze_framey(self):
        fy = await self.start()

        def frozen(*_):
            raise AssertionError("the loop stood still")

        # From outside the loop: one that stands still cannot time itself out.
        self.addCleanup(signal.signal, signal.SIGALRM, signal.signal(signal.SIGALRM, frozen))
        self.addCleanup(signal.alarm, 0)
        reload = await self.reload_until_only_slow_is_ending(fy)
        page = asyncio.ensure_future(fy.backend("slow", "x", 1))
        await asyncio.sleep(0.1)
        signal.alarm(10)
        reload.cancel()
        with self.assertRaises(fy.use("fy_supervisor").BackendError):
            await page
        signal.alarm(0)
        (self.data("slow") / "finish").touch()
        self.assertTrue(
            await H.settle(lambda: fy.supervisor.status()["slow"]["state"] == "stopped")
        )
        self.assertEqual(await fy.backend("slow", "x", 2), 2)

    async def test_calls_that_were_waiting_their_turn_are_answered_by_the_new_program(self):
        fy = await self.start()
        (self.data("slow") / "finish").touch()
        old = await fy.backend("quick", "who", None)
        calls = [asyncio.ensure_future(fy.backend("quick", "who", None)) for _ in range(5)]
        reload = fy.spawn(fy.reload())
        answers = await asyncio.gather(*calls)
        await reload
        self.assertLessEqual(set(answers), {old, await fy.backend("quick", "who", None)})
        self.assertEqual(len(self.starts("quick")), 2)

    async def test_a_short_call_that_is_running_may_finish_and_a_long_one_does_not_hold_it_up(self):
        fy = await self.start()
        (self.data("slow") / "finish").touch()
        old = await fy.backend("quick", "who", None)
        for seconds in (0.3, 30):
            call = asyncio.ensure_future(fy.backend("quick", "short", seconds))
            await asyncio.sleep(0.1)
            await asyncio.wait_for(fy.reload(), 5)
            if seconds < 1:
                self.assertEqual(await call, old)
            else:
                with self.assertRaises(fy.use("fy_supervisor").BackendError):
                    await call

    async def test_what_the_new_program_has_made_outlives_the_rest_of_the_reload(self):
        fy = await self.start()
        data = self.data("quick")
        with open(data / "big.mp4", "wb") as f:
            f.write(bytes(6_000_000))
        await fy.backend("quick", "link", "big.mp4")
        tokens = fy.use("fy_media").get()._tokens
        old = set(tokens)
        self.assertEqual(len(old), 1)
        reload = await self.reload_until_only_slow_is_ending(fy)
        await fy.backend("quick", "link", "big.mp4")
        new = set(tokens)
        self.assertEqual((len(new), old & new), (1, set()))
        await self.finish(reload)
        self.assertEqual(set(tokens), new)

    async def test_a_plugin_turned_off_or_removed_meanwhile_does_not_come_back(self):
        fy = await self.start()
        reload = await self.reload_until_only_slow_is_ending(fy)
        settings = fy.settings()
        settings["disabled"] = ["slow"]
        fy.save(settings)
        await self.finish(reload)
        self.assertEqual(set(fy.supervisor.status()), {"quick"})
        with self.assertRaises(LookupError):
            await fy.backend("slow", "x", 1)

    async def test_reloading_one_plugin_starts_nothing_before_it_is_done(self):
        """An update that resets the settings moves them away right after it."""
        fy = await self.start()
        (self.data("slow") / "finish").touch()

        async def page():
            while True:
                try:
                    await fy.backend("quick", "who", None)
                except Exception:
                    pass
                await asyncio.sleep(0)

        calling = asyncio.ensure_future(page())
        self.addCleanup(calling.cancel)
        for _ in range(5):
            await fy.reload("quick")
            self.assertEqual(fy.supervisor.status()["quick"]["state"], "stopped")
            await fy.backend("quick", "x", 1)

    async def test_a_call_while_a_plugin_is_being_turned_off_does_not_wait(self):
        fy = await self.start()
        off = fy.spawn(self.loader.core("disable", "slow"))
        self.assertTrue(await H.settle(lambda: (self.data("slow") / "unloading").exists()))
        with self.assertRaises(Exception):
            await asyncio.wait_for(fy.backend("slow", "x", 1), 2)
        await self.finish(off)
        self.assertNotIn("slow", fy.supervisor.status())

    async def test_each_manifest_is_read_a_few_times_however_many_plugins_reload(self):
        fy = self.loader.fy
        for n in range(8):
            self.loader.plugin("p%d" % n, {"api": 1}, backend=QUICK)
        fy.load_backends()
        read, real = [], fy.manifest

        def manifest(folder):
            read.append(folder.name)
            return real(folder)

        with mock.patch.object(fy, "manifest", manifest):
            await fy.reload()
        self.assertEqual(len(fy.supervisor.status()), 8)
        self.assertTrue(read)
        self.assertLessEqual(max(read.count(pid) for pid in set(read)), 3)

    async def test_removing_a_plugin_still_tells_it_so(self):
        fy = self.loader.fy
        self.loader.plugin("quick", {"api": 1}, backend=QUICK)
        fy.load_backends()
        await fy.backend("quick", "x", 1)
        self.assertEqual(await self.loader.core("uninstall", "quick"), {"ok": True})
        self.assertEqual(self.reasons("quick"), ["uninstall"])


if __name__ == "__main__":
    unittest.main()
