"""Framey is stopped while it unpacks its own update. The next update must still go in.

Stopping cancels every task at once, but not the thread that is writing the files. Only the check that a copy starts
is replaced.
"""

import asyncio
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

from over_kept import NEXT, RUNNING, Case


class StoppedWhileUnpackingTests(Case):
    async def test_nothing_is_left_in_the_way_of_the_next_update(self):
        writing, go_on, real = threading.Event(), threading.Event(), Path.write_bytes

        def slow(path, data):
            done = real(path, data)
            if (
                path.parent.name == "framey.new"
                and path.name != ".framey-stage"
                and not writing.is_set()
            ):
                writing.set()
                go_on.wait(10)
            return done

        with mock.patch.object(Path, "write_bytes", slow):
            others = asyncio.all_tasks()
            update = asyncio.ensure_future(self.fy.install_loader("v9.0.0", NEXT))
            self.assertTrue(await asyncio.to_thread(writing.wait, 10))
            for task in asyncio.all_tasks() - others:  # as asyncio.run ends
                task.cancel()
            for _ in range(20):
                await asyncio.sleep(0)
            go_on.set()
            with self.assertRaises(asyncio.CancelledError):
                await update
            await asyncio.get_running_loop().shutdown_default_executor()
            asyncio.get_running_loop()._executor_shutdown_called = (
                False  # this loop goes on with the next update
            )
            asyncio.get_running_loop()._default_executor = None
        self.assertFalse(os.path.lexists(self.root.with_name("framey.new")))
        self.assertEqual(self.version(self.root), RUNNING)
        self.assertEqual((await self.fy.install_loader("v9.0.0", NEXT)).get("ok"), "framey")


if __name__ == "__main__":
    unittest.main()
