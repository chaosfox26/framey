"""A helper of a Decky plugin that finds no room starts by itself once there is some. With the real supervisor and real
programs; Framey around them is made up, and the times are short."""

import asyncio
import pathlib
import types
import unittest
from unittest import mock

import supervisor_fixture
import fy_store
from decky_runtime import early, own_work

WORKS = "class Plugin:\n    async def _main(self):\n        self.job = asyncio.create_task(self.watch())\n"


class WaitsForRoom(supervisor_fixture.SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.opened_minutes_apart()
        self.metas, self.off, self.jobs, self.calm = {}, set(), [], True
        host = self.host
        host.CONF = self.root / "conf" / "settings.json"
        host.CONF.parent.mkdir()
        host.supervisor, host.UNREPAIRED, host.CARD, host.DOUBT = self.sup, None, None, None
        host.safe = lambda: False
        host.read = lambda path, most: pathlib.Path(path).read_text()[:most]
        host.plugin_dir = lambda pid: self.root / "plugins" / pid
        host.manifests = lambda: list(self.metas.values())
        host.decky_managed = lambda meta: meta["id"].startswith("decky")
        host.may_load = lambda meta: meta["id"] not in self.off
        parts = {"fy_way_out": types.SimpleNamespace(calm=lambda host: self.calm), "fy_store": fy_store}
        host.use = parts.__getitem__
        for name, value in (("SETTLED", 0.1), ("LOOK", 0.05), ("LOOKS", 2), ("HOLDS", 0.1)):
            change = mock.patch.object(early, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.addAsyncCleanup(self.support_off)

    async def support_off(self):
        """As the Decky part does it: whatever still runs is ended."""
        for job in self.jobs:
            job.cancel()
        await asyncio.gather(*self.jobs, return_exceptions=True)
        self.jobs.clear()

    def add(self, *pids, **backend):
        for pid in pids:
            folder, meta = self.reg(pid, "ok", **{"keepalive": pid.startswith("decky"), **backend})
            self.metas[pid] = {**meta, "name": pid.title()}
            self.sup.register(pid, folder, self.metas[pid])
            if pid.startswith("decky"):
                (folder / "vendor/decky").mkdir(parents=True)
                (folder / "vendor/decky/main.py").write_text(WORKS)

    def want(self, pid=None):
        early.want(self.host, lambda host, work: self.jobs.append(asyncio.ensure_future(work)), pid)

    def states(self):
        return {pid: self.state(pid) for pid in self.metas}

    async def becomes(self, **states):
        await self.until(lambda: states.items() <= {k.replace("-", "_"): v for k, v in self.states().items()}.items())

    async def use(self, *pids):
        for pid in pids:
            await self.sup.call(pid, "echo", 1)

    async def test_after_the_person_no_longer_uses_the_others(self):
        self.add("decky-status", "decky-files")
        self.add("notes", "timer")
        self.want()
        await self.becomes(decky_status="ready", decky_files="ready")
        await self.use("notes", "timer")
        (ended,) = [pid for pid, state in self.states().items() if state == "stopped"]
        said = early.why_late(self.host, ended)
        self.assertTrue(said.startswith("Its helper waits for room. It starts by itself. "), said)
        for pid in ("notes", "timer"):
            await self.sup.stop(pid, "idle")
        await self.becomes(decky_status="ready", decky_files="ready")
        self.assertEqual(early.why_late(self.host, ended), "")

    async def test_when_the_room_was_full_before_anybody_could_look_at_it(self):
        self.add("decky-files")
        self.add("notes", "timer", keepalive=True)
        await self.use("notes", "timer")
        self.want()
        await self.until(lambda: early.why_late(self.host, "decky-files"))
        await self.sup.stop("notes", "disable")
        await self.becomes(decky_files="ready")

    async def test_when_the_person_allows_more_plugins_at_once(self):
        self.add("decky-files")
        self.host.prefs["workers_max"] = 1
        self.want()
        await self.until(lambda: early.why_late(self.host, "decky-files"))
        self.assertEqual(early.why_late(self.host, "decky-files"), early.ONLY_ONE, "it cannot start by itself now")
        self.host.prefs["workers_max"] = 3
        self.sup.room_changed()
        await self.becomes(decky_files="ready")

    async def test_one_that_ended_by_itself_or_failed_is_not_started_again_and_again(self):
        self.add("decky-files", "decky-status")
        self.add("notes")
        started = []
        real = self.sup.early

        async def ends(pid):
            started.append(pid)
            await real(pid)
            await self.sup.stop(pid, "idle")
            if pid == "decky-status":
                raise supervisor_fixture.fy_supervisor.BackendError("failed", "made up")

        with mock.patch.object(self.sup, "early", ends):
            self.want()
            await self.until(lambda: len(started) == 2)
            for _ in range(3):
                await self.use("notes")
                await self.sup.stop("notes", "idle")
                await asyncio.sleep(0.25)
        self.assertEqual(sorted(started), ["decky-files", "decky-status"])

    async def test_nothing_asks_while_nothing_ends_and_not_at_all_when_something_is_broken(self):
        self.add("decky-files")
        self.add("notes", "timer", keepalive=True)
        await self.use("notes", "timer")
        self.want()
        await self.until(lambda: early.why_late(self.host, "decky-files"))
        await asyncio.sleep(0.3)
        with mock.patch.object(self.sup, "holders", side_effect=AssertionError("nobody asked for it")) as asked:
            await asyncio.sleep(0.4)
            asked.assert_not_called()
        self.calm = False
        await self.sup.stop("notes", "disable")
        await asyncio.sleep(0.5)
        self.assertEqual(self.state("decky-files"), "stopped")
        self.assertLess(len(self.jobs), 4, "and it does not try for ever")

    async def test_one_whose_new_file_is_too_large_to_read_makes_no_work(self):
        self.add("decky-files", "decky-status")
        self.add("notes", "timer")
        self.want()
        await self.becomes(decky_status="ready", decky_files="ready")
        await self.use("notes", "timer")  # One is ended for them, and the other is in their way.
        await self.sup.stop("notes", "idle")
        (rested,) = [pid for pid in ("decky-files", "decky-status") if self.state(pid) == "stopped"]
        main = self.host.plugin_dir(rested) / "vendor/decky/main.py"
        for found_no_room in (False, True):
            main.write_text(WORKS + "#" * own_work.MOST)
            if found_no_room:
                early._NO_ROOM.setdefault(self.host, set()).add(rested)
            await self.sup.stop("timer", "idle")
            await asyncio.sleep(0.4)
            before = len(self.jobs)
            await asyncio.sleep(0.8)
            self.assertLess(len(self.jobs) - before, 2, "nothing has ended meanwhile")
            self.assertEqual(early.why_late(self.host, rested), early.UNCHECKED)
            await self.use("timer")

    async def test_a_disturbance_while_another_starts_does_not_take_its_turn(self):
        self.add("decky-files", "decky-status")
        self.add("notes", "timer", keepalive=True)
        await self.use("notes", "timer")
        self.want()
        await self.until(lambda: all(early.why_late(self.host, pid) for pid in ("decky-files", "decky-status")))
        real = self.sup.early

        async def disturbed(pid):
            self.calm = False
            return await real(pid)

        with mock.patch.object(self.sup, "early", disturbed):
            for pid in ("notes", "timer"):
                await self.sup.stop(pid, "disable")
            await self.until(lambda: "ready" in (self.state("decky-files"), self.state("decky-status")))
            await asyncio.sleep(0.4)
        self.assertIn("stopped", (self.state("decky-files"), self.state("decky-status")), "it is not calm")
        self.calm = True
        await self.use("notes")
        await self.sup.stop("notes", "disable")
        await self.becomes(decky_files="ready", decky_status="ready")

    async def test_it_waits_again_after_decky_support_was_turned_off_and_on(self):
        self.add("decky-files")
        self.add("notes", "timer", keepalive=True)
        await self.use("notes", "timer")
        for _ in range(2):
            self.want()
            await self.until(lambda: early.why_late(self.host, "decky-files") and self.jobs[0].done())
            await asyncio.sleep(0.1)
            await self.support_off()
        self.want()
        await asyncio.sleep(0.5)
        await self.sup.stop("notes", "disable")
        await self.becomes(decky_files="ready")

    async def test_one_that_cannot_be_read_is_not_said_to_wait(self):
        self.add("decky-files")
        self.add("notes", "timer", keepalive=True)
        with mock.patch.object(own_work, "ask", return_value=None):
            for _ in range(early.TRIES):
                self.want()
                await self.until(lambda: self.jobs[-1].done() or len(self.jobs) > 1)
                await self.support_off()
        await self.use("notes", "timer")
        self.assertEqual(early.why_late(self.host, "decky-files"), early.UNCHECKED)
        self.want()
        await asyncio.sleep(0.4)
        await self.sup.stop("notes", "disable")
        await asyncio.sleep(0.4)
        self.assertEqual(self.state("decky-files"), "stopped")


if __name__ == "__main__":
    unittest.main()
