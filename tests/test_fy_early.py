"""Plugins that start with the headset, come back by themselves, and what their card says. With the real supervisor and
real programs; Framey around them is made up, and the times are short."""

import asyncio
import json
import pathlib
import shutil
import time
import types
import unittest
from unittest import mock

import supervisor_fixture
import fy_early
import fy_state
import fy_store

WORKING = "import asyncio\n\nasync def call(method, arg):\n    await asyncio.sleep(arg)\n"
BREAKS = "raise RuntimeError('made up')\n"
GREEDY = "kept = bytearray(300 << 20)\n\ndef call(method, arg):\n    return 1\n"
ENDS = "import os, threading\nthreading.Timer(0.05, os._exit, (3,)).start()\n\ndef call(method, arg):\n    return 1\n"


class EarlyCase(supervisor_fixture.SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.opened_minutes_apart()
        most = self.sup.places.most
        self.sup.places.most = lambda: min(self.fits, most())  # as if no more had room
        self.fits, self.metas, self.off, self.calm, self.decky, self.jobs = (
            3,
            {},
            set(),
            True,
            True,
            [],
        )
        host = self.host
        host.CONF = self.root / "conf" / "settings.json"
        host.CONF.parent.mkdir()
        host.PLUGINS = self.root / "plugins"
        host.supervisor, host.UNREPAIRED, host.CARD, host.DOUBT = self.sup, None, None, None
        host.safe = lambda: False
        host.for_1_0 = lambda meta: False
        host.plugin_dir = lambda pid: self.root / "plugins" / pid
        host.manifests = lambda: list(self.metas.values())
        host.decky_managed = lambda meta: meta["id"].startswith("decky")
        host.may_load = lambda meta: meta["id"] not in self.off
        host.settings = lambda: {**fy_state.load(host.CONF), "prefs": dict(host.prefs)}
        host.load_backend = lambda meta: self.sup.register(
            meta["id"], self.root / "plugins" / meta["id"], meta
        )
        host.spawn = self.spawn
        parts = {
            "fy_way_out": types.SimpleNamespace(calm=lambda host: self.calm),
            "fy_store": fy_store,
            "fy_state": fy_state,
            "fy_decky_runtime": types.SimpleNamespace(starts_early=lambda host: self.decky),
        }
        host.use = parts.get
        for name, value in (
            ("SETTLED", 0.1), ("LOOK", 0.05), ("LOOKS", 4), ("HOLDS", 0.2), ("BETWEEN", 0), ("AGAIN", (0.2, 0.3)), ("SAVE", 0.05),
        ):  # fmt: skip
            change = mock.patch.object(fy_early, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.addAsyncCleanup(self.framey_ends)

    def spawn(self, work):
        self.jobs.append(asyncio.ensure_future(work))
        return self.jobs[-1]

    async def framey_ends(self):
        fy_early.shutdown(self.host)
        if early := getattr(self.host, "early_starts", None):
            early._save = lambda: None  # A real Framey is gone now. Here its timers go on, and would write once more.
        for job in self.jobs:
            job.cancel()
        await asyncio.gather(*self.jobs, return_exceptions=True)

    async def framey_starts_again(self, kept=None):
        """`kept`: what stands in its file then."""
        await self.framey_ends()
        if kept is not None:
            (self.host.CONF.parent / fy_early.FILE).write_text(kept)
        for pid in self.metas:
            await self.sup.stop(pid, "reload")
        self.host.early_starts = None
        fy_early.want(self.host)

    def add(self, *pids, source=None, **backend):
        for pid in pids:
            wish = {"keepalive": True} if pid.startswith("decky") else {}
            folder, meta = self.reg(pid, "ok", **{**wish, **backend})
            if source:
                (folder / "backend.py").write_text(source)
            self.metas[pid] = {**meta, "name": pid.title()}
            if pid.startswith("decky"):
                (folder / "vendor/decky").mkdir(parents=True)
                (folder / "vendor/decky/main.py").write_text("class Plugin: pass\n")
            self.sup.register(pid, folder, self.metas[pid])

    def want(self, pid=None):
        fy_early.want(self.host, pid)

    def why(self, pid):
        return fy_early.why(self.host, self.metas[pid])

    def works(self, pid):
        return fy_early.works(self.host, self.metas[pid])

    async def becomes(self, **states):
        names = {pid.replace("_", "-"): state for pid, state in states.items()}
        await self.until(lambda: all(self.state(pid) == state for pid, state in names.items()))

    async def use(self, *pids):
        for pid in pids:
            await self.sup.call(pid, "echo", 1)
            fy_early.used(self.host, pid)

    def order(self):
        """The plugins in the order in which they were started."""
        seen, early = [], self.sup.early

        async def noted(pid):
            seen.append(pid)
            return await early(pid)

        change = mock.patch.object(self.sup, "early", noted)
        change.start()
        self.addCleanup(change.stop)
        return seen


class WhoStarts(EarlyCase):
    async def test_decky_plugins_and_those_that_ask_for_it_start_by_themselves(self):
        self.add("decky-files")
        self.add("asks", start_with_framey=True)
        self.add("stays", keepalive=True)
        self.add("plain")
        self.want()
        await self.becomes(decky_files="ready", asks="ready")
        await asyncio.sleep(0.3)
        self.assertEqual((self.state("stays"), self.state("plain")), ("stopped", "stopped"))
        self.assertIsNone(self.works("plain"))
        self.assertIsNone(self.works("stays"))
        self.assertIs(self.works("asks")["on"], True)

    async def test_not_a_decky_plugin_while_that_is_not_ready_for_people(self):
        self.decky = False
        self.add("decky-files")
        self.add("asks", start_with_framey=True)
        self.want()
        await self.becomes(asks="ready")
        self.assertEqual(self.state("decky-files"), "stopped")
        self.assertIsNone(self.works("decky-files"))

    async def test_nor_one_made_for_1_0_which_is_kept_already_nor_one_that_is_off(self):
        self.add("old", "off", start_with_framey=True)
        self.host.for_1_0 = lambda meta: meta["id"] == "old"
        self.off.add("off")
        order = self.order()
        self.want()
        await asyncio.sleep(0.4)
        self.assertEqual(order, [])

    async def test_one_that_starts_with_framey_does_not_stop_for_being_quiet(self):
        self.add("asks", start_with_framey=True, idle=0.2)
        self.want()
        await self.becomes(asks="ready")
        number = self.worker("asks").os_pid
        await self.use("asks")
        await asyncio.sleep(0.5)
        self.assertEqual(self.worker("asks").os_pid, number)

    async def test_only_once_framey_and_steam_are_well(self):
        self.calm = False
        self.add("asks", start_with_framey=True)
        self.want()
        await asyncio.sleep(0.2)
        self.assertEqual(self.state("asks"), "stopped")
        self.calm = True
        await self.becomes(asks="ready")

    async def test_also_when_steam_comes_very_late(self):
        with mock.patch.object(fy_early, "LATE", 0.2, create=True):
            self.calm = False
            self.add("asks", start_with_framey=True)
            self.want()
            await asyncio.sleep(0.8)  # Longer than it looks at one go.
            self.assertEqual(self.state("asks"), "stopped")
            self.calm = True
            await self.becomes(asks="ready")

    async def test_never_in_a_start_without_plugins(self):
        self.host.safe = lambda: True
        self.add("asks", start_with_framey=True)
        self.want()
        await asyncio.sleep(0.3)
        self.assertEqual((self.state("asks"), self.jobs), ("stopped", []))

    async def test_the_last_used_first_also_after_the_next_start(self):
        self.add("a", "b", "c", start_with_framey=True)
        await self.use("a", "c", "b", "c")
        await self.framey_starts_again()
        await self.becomes(a="ready", b="ready", c="ready")
        order = self.order()
        await self.framey_starts_again()
        await self.becomes(a="ready", b="ready", c="ready")
        self.assertEqual(order, ["c", "b", "a"])

    async def test_one_that_never_starts_by_itself_leaves_nothing_to_write(self):
        self.add("plain")
        await self.use("plain")
        self.assertFalse((self.host.CONF.parent / fy_early.FILE).exists())
        self.assertIsNone(getattr(self.host, "early_starts", None))

    async def test_a_damaged_file_only_loses_the_order(self):
        self.add("asks", start_with_framey=True)
        for text in (
            "[]",
            "{",
            '{"recent": 3, "tried": [1]}',
            '{"recent": [{}], "tried": {"asks": "x"}}',
        ):
            with self.subTest(text):
                await self.framey_starts_again(text)
                await self.becomes(asks="ready")


class TheGuide(EarlyCase):
    async def test_its_example_works_as_it_stands(self):
        guide = (pathlib.Path(fy_early.__file__).parent / "docs/plugins.md").read_text(
            encoding="utf-8"
        )
        part = guide.split("### Work from the start of the headset")[1].split("\n### ")[0]
        wish, code = (
            part.split("```%s\n" % kind)[1].split("```")[0] for kind in ("json", "python")
        )
        shutil.copy(pathlib.Path(fy_early.__file__).parent / "fy_sdk.py", self.root)
        shutil.copy(pathlib.Path(fy_early.__file__).parent / "fy_store.py", self.root)
        self.add("example", source=code, **json.loads("{%s}" % wish)["backend"])
        self.want()
        await self.becomes(example="ready")
        self.assertEqual(await self.sup.call("example", "looked", None), {"looked": 1})


class Failing(EarlyCase):
    async def test_one_that_fails_is_tried_again_with_pauses_and_holds_up_nobody(self):
        self.add("decky-broken", source=BREAKS)
        self.add("asks", start_with_framey=True)
        await self.use("asks")
        fy_early.used(self.host, "decky-broken")  # so that it comes first
        await self.framey_starts_again()
        order = self.order()
        await self.becomes(asks="ready")
        await self.until(lambda: self.why("decky-broken"))
        self.assertEqual(self.why("decky-broken"), fy_early.FAILED)
        self.assertEqual(order.count("decky-broken"), 3)
        await asyncio.sleep(0.5)
        self.assertEqual(order.count("decky-broken"), 3, "and then no more")
        folder = self.host.plugin_dir("decky-broken")
        (folder / "backend.py").write_text("def call(method, arg):\n    return arg\n")
        await self.use("decky-broken")
        self.assertEqual(self.why("decky-broken"), "", "its first use tries afresh")

    async def test_one_that_is_removed_while_it_starts_holds_up_nobody(self):
        self.add("decky-files", "decky-music")
        begun, gone = asyncio.Event(), asyncio.Event()
        early = self.sup.early

        async def slow(pid):
            if pid != "decky-files":
                return await early(pid)
            begun.set()
            await gone.wait()
            raise supervisor_fixture.fy_supervisor.BackendError("stopped", "made up")

        with mock.patch.object(self.sup, "early", slow):
            self.want()
            await asyncio.wait_for(begun.wait(), 10)
            del self.metas["decky-files"]
            fy_early.forget(self.host, "decky-files")
            gone.set()
            await self.becomes(decky_music="ready")

    async def test_one_that_needs_more_memory_than_a_plugin_may_have_is_given_up_too(self):
        self.add("asks", start_with_framey=True, source=GREEDY)
        order = self.order()
        self.want()
        await self.until(lambda: self.why("asks") == fy_early.FAILED, 20)
        await asyncio.sleep(0.5)
        self.assertEqual(len(order), 3, "as often as any other that fails")

    async def test_a_person_who_turns_it_on_again_gets_a_new_try(self):
        self.add("asks", start_with_framey=True, source=BREAKS)
        self.want()
        await self.until(lambda: self.why("asks"))
        (self.host.plugin_dir("asks") / "backend.py").write_text(
            "def call(method, arg):\n    return arg\n"
        )
        self.want("asks")
        await self.becomes(asks="ready")
        self.assertEqual(self.why("asks"), "")

    async def test_one_that_ends_by_itself_comes_back_but_not_for_ever(self):
        self.add("asks", start_with_framey=True, source=ENDS)
        order = self.order()
        self.want()
        await self.until(lambda: self.why("asks") == fy_early.FAILED)
        self.assertEqual(len(order), 3)

    async def test_whatever_took_framey_down_with_it_starts_last_and_is_given_up_after_two_times(
        self,
    ):
        self.add("bad", "good", start_with_framey=True)
        for times, order_then in ((1, ["good", "bad"]), (2, ["good"])):
            order = self.order()
            await self.framey_starts_again(json.dumps({"recent": ["bad"], "tried": {"bad": times}}))
            await self.becomes(good="ready")
            await asyncio.sleep(0.6)
            self.assertEqual(order[: len(order_then)], order_then)
            self.assertEqual("bad" in order, times == 1)
        self.assertEqual(self.why("bad"), fy_early.FAILED)
        await self.use("bad")
        await self.framey_starts_again()
        await self.becomes(bad="ready")  # It works, so the two times are forgotten.

    async def test_it_is_noted_before_the_start_and_taken_back_when_that_held(self):
        self.add("asks", start_with_framey=True)
        path, seen, early = self.host.CONF.parent / fy_early.FILE, [], self.sup.early

        async def looks(pid):
            seen.append(json.loads(path.read_text())["tried"])
            return await early(pid)

        with mock.patch.object(self.sup, "early", looks):
            self.want()
            await self.becomes(asks="ready")
        self.assertEqual(seen, [{"asks": 1}])
        await self.until(lambda: json.loads(path.read_text())["tried"] == {})

    async def test_an_ordinary_end_of_framey_meanwhile_is_no_failure(self):
        self.add("asks", start_with_framey=True)
        self.want()
        await self.becomes(asks="ready")
        await self.framey_ends()
        self.assertEqual(
            json.loads((self.host.CONF.parent / fy_early.FILE).read_text())["tried"], {}
        )


class Room(EarlyCase):
    async def test_as_many_as_fit_and_the_others_say_who_uses_the_room(self):
        self.sup.places.holders = lambda w: (
            ["One", "Two", "Three"] if len(self.sup._running()) >= 2 else None
        )
        self.add("a", "b", "decky-c", start_with_framey=True)
        await self.use("a", "b")
        self.want()
        await self.until(lambda: self.why("decky-c"))
        self.assertEqual(
            self.why("decky-c"),
            fy_early.WAITS + ". It starts by itself. One and 2 more use the room.",
        )
        self.assertTrue(fy_early._waits(["One", "Two"]).endswith(" One and Two use the room."))
        self.assertTrue(fy_early._waits(["One"]).endswith(" One uses the room."))
        self.assertEqual(self.why("a"), "")

    async def test_one_that_rested_for_another_comes_back_as_soon_as_there_is_room(self):
        self.declared_sizes_only()  # three of 32 MB fit
        self.add("asks", start_with_framey=True)
        self.add("x", "y", "z")
        self.want()
        await self.becomes(asks="ready")
        await self.use("x", "y", "z")
        self.assertEqual(self.state("asks"), "stopped", "the one nobody has called gives way")
        await self.until(lambda: self.why("asks"))
        await self.sup.stop("y", "idle")
        await self.becomes(asks="ready")
        self.assertEqual(self.why("asks"), "")

    async def test_nothing_asks_while_nothing_ends(self):
        self.declared_sizes_only()
        self.add("asks", start_with_framey=True)
        self.add("x", "y", "z")
        await self.use("x", "y", "z")
        self.want()
        await self.until(lambda: self.why("asks"))
        await asyncio.sleep(0.2)
        with mock.patch.object(
            self.sup, "early", side_effect=AssertionError("nobody asked for it")
        ) as asked:
            for _ in range(5):
                await self.use("x", "y")
                await asyncio.sleep(0.1)
            asked.assert_not_called()

    async def test_with_one_at_a_time_it_says_so_and_starts_once_that_is_turned_off(self):
        self.host.prefs["workers_max"] = 1
        self.add("asks", start_with_framey=True)
        self.want()
        await self.until(lambda: self.why("asks"))
        self.assertEqual(self.why("asks"), fy_early.ONLY_ONE)
        self.host.prefs["workers_max"] = 3
        self.sup.room_changed()
        await self.becomes(asks="ready")

    async def test_one_plugin_for_1_0_that_never_comes_does_not_hold_up_the_others(self):
        self.sup.old = types.SimpleNamespace(
            coming=lambda: True, end=lambda: None, keep=lambda w: None
        )
        self.add("asks", start_with_framey=True)
        began = time.monotonic()
        self.want()
        await self.becomes(asks="ready")
        self.assertGreater(time.monotonic() - began, 0.25)


class ByHand(EarlyCase):
    async def turn(self, pid, on):
        return await fy_early.METHODS["mod_background"](self.host, {"id": pid, "on": on})

    async def test_turned_off_it_rests_and_works_only_when_used(self):
        for pid in ("decky-files", "asks"):
            self.add(pid, idle=0.3, start_with_framey=True)
        self.want()
        await self.becomes(decky_files="ready", asks="ready")
        for pid in ("decky-files", "asks"):
            with self.subTest(pid):
                self.assertNotIn("error", await self.turn(pid, False))
                await self.until(lambda pid=pid: self.state(pid) == "stopped")
                self.assertEqual((self.works(pid)["on"], self.why(pid)), (False, ""))
        await asyncio.sleep(0.4)
        self.assertEqual(
            (self.state("decky-files"), self.state("asks")), ("stopped", "stopped"), "they stay so"
        )
        await self.use("decky-files")
        self.assertEqual(self.state("decky-files"), "ready")
        await self.becomes(decky_files="stopped")
        order = self.order()
        await self.framey_starts_again()
        await asyncio.sleep(0.4)
        self.assertEqual(order, [])
        await self.turn("asks", True)
        await self.becomes(asks="ready")
        self.assertIs(self.works("asks")["on"], True)

    async def test_turned_off_it_is_not_started_at_waking_either(self):
        self.add("wakes", start_on_wake=True)
        self.want()
        for on in (True, False, True):
            if on != self.works("wakes")["on"]:
                self.assertNotIn("error", await self.turn("wakes", on))
            self.assertEqual(self.works("wakes"), {"on": on, "wakes": True})
            self.assertEqual(self.sup.hearing(), {"wakes": ((), True)} if on else {})
        self.assertEqual(self.state("wakes"), "stopped", "waking starts it, not the start of Framey")

    async def test_one_at_work_finishes_first(self):
        self.add("asks", idle=0.3, start_with_framey=True, source=WORKING)
        self.want()
        await self.becomes(asks="ready")
        working = asyncio.ensure_future(self.sup.call("asks", "asleep", 0.5))
        await self.until(lambda: self.worker("asks").inflight)
        await self.turn("asks", False)
        await working
        await self.becomes(asks="stopped")

    async def test_turned_off_while_it_starts_it_rests_at_once(self):
        self.add("asks", start_with_framey=True, source="import time\ntime.sleep(0.6)\n" + WORKING)
        self.want()
        await self.becomes(asks="starting")
        await self.turn("asks", False)
        await self.until(lambda: self.state("asks") != "starting")
        await self.becomes(asks="stopped")

    async def test_what_it_costs_is_said_when_it_runs(self):
        self.add("asks", start_with_framey=True)
        self.want()
        await self.becomes(asks="ready")
        self.assertGreater(self.works("asks")["mb"], 0)
        await self.turn("asks", False)
        await self.becomes(asks="stopped")
        self.assertIsNone(self.works("asks").get("mb"))

    async def test_a_wrong_wish_is_refused(self):
        self.add("asks", start_with_framey=True)
        for arg in (None, {}, {"id": "asks"}, {"id": "../x", "on": True}, {"id": "asks", "on": 1}):
            with self.subTest(arg):
                self.assertIn("error", await fy_early.METHODS["mod_background"](self.host, arg))


if __name__ == "__main__":
    unittest.main()
