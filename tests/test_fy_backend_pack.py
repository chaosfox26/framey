"""Who packs the memory it does not use, when, and how often: with made-up programs, a made-up clock and made-up swap."""

import pathlib
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import fy_backend_pack

ZRAM = "Filename Type Size Used Priority\n/dev/zram0 partition 8016380 %d 100\n/home/swapfile file 9048572 0 -1\n"


class Asked(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.swaps, self.now, self.asked = pathlib.Path(folder.name) / "swaps", 1000.0, []
        self.swaps.write_text(ZRAM % 0)
        clock = mock.patch.object(time, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.full, self.workers, self.answer = 99, [], {"ok": True, "result": True}

        async def request(w, message, wait):
            self.asked.append(w.pid)
            self.assertEqual(message, {"op": "pack"})
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer

        memory = types.SimpleNamespace(
            refusal=lambda running, w: len(self.asked) < self.full, began=lambda w: w.began
        )
        self.packs = fy_backend_pack.Packs(
            types.SimpleNamespace(memory=memory, talk=types.SimpleNamespace(request=request), _running=lambda: self.workers),
            str(self.swaps),
        )
        self.new = self.worker("new")

    def worker(self, pid, called=None, began=0, **more):
        w = types.SimpleNamespace(
            pid=pid, called=called, began=began, packed=0, split=True, lim={}, state="ready", inflight=0, work={}, shown=False
        )
        vars(w).update(more)
        self.workers.append(w)
        return w

    async def packs_for_the_new_one(self):
        self.asked.clear()
        return await self.packs.make_room(self.new)

    async def test_the_quiet_ones_the_longest_quiet_first_and_no_more_than_needed(self):
        self.worker("later", 900)
        self.worker("first", 800)
        self.worker("last", 930)
        self.assertTrue(await self.packs_for_the_new_one())
        self.assertEqual(self.asked, ["first", "later", "last"])
        for w in self.workers:
            w.packed = 0
        self.full = 1
        await self.packs_for_the_new_one()
        self.assertEqual(self.asked, ["first"])

    async def test_never_one_that_somebody_uses_nor_one_with_memory_of_another_kind(self):
        self.worker("lately", 1000 - fy_backend_pack.QUIET + 1)
        self.worker("working", 100, inflight=1)
        self.worker("working-for-long", 100, work={1: "a function"})
        self.worker("shown", 100, shown=True)
        self.worker("alone", 100, split=False)
        self.worker("made-for-1-0", 100, lim={"old": True})
        self.worker("starting", 100, state="starting")
        self.worker("just-started", None, 995)
        self.assertFalse(await self.packs_for_the_new_one())
        self.assertEqual(self.asked, [])

    async def test_once_for_each_quiet_time(self):
        one = self.worker("one", 900)
        await self.packs_for_the_new_one()
        self.now += 5000
        self.assertFalse(await self.packs_for_the_new_one())
        self.assertIsNone(self.packs.soon(self.new), "and nobody waits for it")
        one.called = self.now
        self.assertEqual(self.packs.soon(self.new), fy_backend_pack.QUIET)
        self.now += fy_backend_pack.QUIET
        self.assertTrue(await self.packs_for_the_new_one())

    async def test_only_into_packed_memory_that_is_free(self):
        self.worker("one", 900)
        for text in ("", "Filename\n/home/swapfile file 9048572 0 -1\n", ZRAM % 7_100_000):
            with self.subTest(text):
                self.swaps.write_text(text)
                self.assertFalse(await self.packs_for_the_new_one())
                self.assertEqual((self.asked, self.packs.soon(self.new)), ([], None))
        self.swaps.unlink()
        self.assertFalse(await self.packs_for_the_new_one())

    async def test_one_that_cannot_is_asked_once_and_holds_nobody_up(self):
        self.worker("one", 900)
        for answer in (TimeoutError(), {"ok": True, "result": False}, {"ok": False, "error": {}}):
            with self.subTest(answer):
                self.answer, self.workers[1].packed = answer, 0
                self.assertFalse(await self.packs_for_the_new_one())
                self.assertEqual(self.asked, ["one"])


if __name__ == "__main__":
    unittest.main()
