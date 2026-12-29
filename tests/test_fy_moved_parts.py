"""What framey.py hands to another file must not change what a damaged Framey can still do.

Each of these jobs sits in the one file it cannot work without. If that file is missing or broken,
Framey starts, repairs itself and goes back exactly as if the job had never been moved.
"""

import asyncio
import pathlib
import shutil
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H


class MovedPartsCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy


class NoWindowTests(MovedPartsCase):
    """Framey cannot open its window, so it waits for a repair or for the stop."""

    async def waiting(self):
        self.stop = asyncio.Event()
        task = asyncio.ensure_future(self.fy.rescue(["fy_calls"], self.stop))
        self.addCleanup(task.cancel)
        await asyncio.sleep(0.05)
        return task

    def give_card(self):
        """Stand in for the card in Steam. It is repaired when the test says so."""
        self.asked, self.repaired, self.ended = [], asyncio.Event(), asyncio.Event()

        async def run(host, names):
            self.asked.append((host, names))
            try:
                await self.repaired.wait()
            finally:
                self.ended.set()

        self.fy.use("fy_rescue").run = run

    async def test_it_ends_once_the_card_has_repaired_framey(self):
        self.give_card()
        task = await self.waiting()
        self.assertFalse(task.done())
        self.assertEqual(self.asked, [(self.fy.host, ["fy_calls"])])
        self.repaired.set()
        await asyncio.wait_for(task, 5)
        self.assertFalse(self.stop.is_set())

    async def test_a_stop_ends_it_and_takes_the_card_along(self):
        self.give_card()
        task = await self.waiting()
        self.stop.set()
        await asyncio.wait_for(task, 5)
        await asyncio.wait_for(self.ended.wait(), 5)

    async def test_a_card_that_fails_ends_it_so_that_the_system_starts_framey_again(self):
        async def run(host, names):
            raise RuntimeError("made-up fault")

        self.fy.use("fy_rescue").run = run
        await asyncio.wait_for((await self.waiting()), 5)

    async def test_without_the_card_it_says_why_in_the_log_and_waits_for_the_stop(self):
        self.fy.MODS["fy_rescue"] = None
        task = await self.waiting()
        self.assertFalse(task.done())
        self.assertIn("damaged: fy_calls", self.loader.errors.getvalue())
        self.stop.set()
        await asyncio.wait_for(task, 5)


class UpdatesPartTests(MovedPartsCase):
    async def test_there_is_one_for_the_whole_of_framey(self):
        self.assertIsNone(self.fy.updates)
        first = self.fy.upd()
        self.assertIs(self.fy.upd(), first)
        self.assertIs(self.fy.updates, first)
        self.assertEqual(first.after, self.fy.push_badge)
        self.assertTrue(callable(first.cycled))

    async def test_without_its_file_there_is_none(self):
        self.fy.MODS["fy_updates"] = None
        self.assertIsNone(self.fy.upd())
        self.assertIsNone(self.fy.updates)


class DoneTests(MovedPartsCase):
    async def test_done_works_with_every_other_part_broken(self):
        """It stays in framey.py: after a repair, this process still has the damaged parts."""
        shutil.copytree(self.loader.root, self.fy.sib(".bak"), ignore=lambda *_: self.fy.HELD)
        for name in self.fy.MANIFEST:
            if name.startswith("fy_") and name.endswith(".py"):
                self.fy.MODS[name.removesuffix(".py")] = None
        self.assertEqual(await self.fy.loader_done(None), {"ok": True})
        self.assertFalse(self.fy.sib(".bak").exists())


if __name__ == "__main__":
    unittest.main()
