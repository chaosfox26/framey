"""When the watch over programs that Framey fetched lets a plugin rest, and when it ends the program at once."""

import asyncio
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_backend_programs as programs
from fy_backend_memory import ALMOST_MB, Fetched, Program

OWNER = types.SimpleNamespace(pid="keeper", meta={"name": "Save Keeper"})
LARGEST = Program(70, 0, OWNER, 50, 1, "taker")


def found(over, held=100, mb=70):
    return Fetched(mb, LARGEST, over, held)


class Watching(unittest.IsolatedAsyncioTestCase):
    """The supervisor is made up: it says what `now` holds, and rests a plugin as `rest` does."""

    async def asyncSetUp(self):
        self.now, self.asked, self.ended, self.shared, self.logged = found(0), [], [], [], []
        self.rested = asyncio.Event()
        self.answer = True
        self.watch = programs.Watch(
            types.SimpleNamespace(
                _closed=False,
                _running=list,
                _task=asyncio.ensure_future,
                _wake=lambda: None,
                places=types.SimpleNamespace(rest_for=self.rest),
                host=types.SimpleNamespace(log=self.logged.append),
                memory=types.SimpleNamespace(fetched=lambda _: self.now, share=self.shared.append),
            )
        )
        for name, value in (("CHECK_EVERY", 0.02), ("CHECK_SOON", 0.01), ("end", self.end)):
            changed = mock.patch.object(programs, name, value)
            changed.start()
            self.addCleanup(changed.stop)
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.now = None
        self.rested.set()
        await asyncio.wait_for(self.watch.task, 5)

    async def rest(self, owner, over):
        self.asked.append((owner, over))
        await self.rested.wait()
        return self.answer

    def end(self, program):
        self.ended.append(program)
        self.now = None
        return True

    async def looks(self, now):
        self.now = now
        self.watch.look()
        await asyncio.sleep(0.1)

    async def test_a_plugin_that_takes_long_to_rest_does_not_hold_up_the_end(self):
        await self.looks(found(5))
        self.assertEqual(
            (self.asked, self.ended), ([(OWNER, 5)], []), "asked once, and it looks on"
        )
        await self.looks(found(9, ALMOST_MB + 1))
        self.assertEqual(self.ended, [LARGEST])
        self.assertFalse(self.rested.is_set())
        self.assertIn("taker took too much memory (70 MB)", self.logged[0])

    async def test_above_the_limit_nobody_rests_first(self):
        await self.looks(found(40, ALMOST_MB + 1))
        self.assertEqual((self.asked, self.ended), ([], [LARGEST]))

    async def test_the_program_ends_when_no_rest_would_be_enough(self):
        self.answer = False
        self.rested.set()
        await self.looks(found(5))
        self.assertEqual(self.ended, [LARGEST])

    async def test_it_goes_on_when_a_rest_was_enough(self):
        await self.looks(found(5))
        self.now = found(0)
        self.rested.set()
        await asyncio.sleep(0.1)
        self.assertEqual((len(self.asked), self.ended, self.watch.looking), (1, [], True))
        await self.looks(found(7))
        self.assertEqual(len(self.asked) > 1, True, "the next time it asks again")

    async def test_a_broken_rest_ends_the_program_and_not_the_watch(self):
        self.rested.wait = mock.AsyncMock(side_effect=OSError("made up"))
        await self.looks(found(5))
        self.assertEqual(self.ended, [LARGEST])


if __name__ == "__main__":
    unittest.main()
