"""A Decky plugin tidies up after itself once, when it is removed, and never when it only stops."""

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from decky_runtime import wrapper
from test_decky_backend_limits import (
    ImportedCase,
    quick_runtime,
)  # Real importer, supervisor, workers.

NOTED = """
import asyncio, os
import decky
def note(what):
    with open(os.path.join(os.environ["HOME"], "noted"), "a") as f:
        f.write(what + " ")
class Plugin:
    async def _main(self):
        note("main")
        while True:
            await asyncio.sleep(1)
    async def ping(self):
        return True
    async def _unload(self):
        note("unload")
        {unload}
    {hook}
"""
HOOK = "async def _uninstall(self):\n        note('uninstall')\n        {more}"


def plugin(unload="pass", more="pass", hook=HOOK):
    return NOTED.replace("{unload}", unload).replace("{hook}", hook.replace("{more}", more))


class Removal(ImportedCase):
    def noted(self):
        file = Path(self.host.HOME, "noted")
        return file.read_text().split() if file.exists() else []

    async def test_it_runs_once_after_unload_when_the_plugin_is_removed(self):
        self.install("one", plugin())
        await self.call("one", "ping")
        result = await self.supervisor.uninstall("one")
        self.assertEqual(self.noted(), ["main", "unload", "uninstall"])
        self.assertEqual((result["hook"], result.get("error")), ("ran", None))

    async def test_a_plugin_at_rest_is_started_for_it(self):
        self.install("one", plugin())
        await self.supervisor.uninstall("one")
        self.assertEqual(self.noted(), ["main", "unload", "uninstall"])

    async def test_no_other_stop_runs_it(self):
        self.install("one", plugin())
        for reason in ("reload", "disable", "update", "idle", "lru", "shutdown"):
            await self.call("one", "ping")
            await self.supervisor.stop("one", reason)
        self.assertEqual(self.noted(), ["main", "unload"] * 6)

    async def test_a_plugin_without_it_is_removed_as_before(self):
        self.install("one", plugin(hook=""))
        await self.call("one", "ping")
        result = await self.supervisor.uninstall("one")
        self.assertIsNone(result.get("error"))
        self.assertEqual(self.noted(), ["main", "unload"])

    async def test_its_faults_are_told_and_the_removal_goes_on(self):
        self.install("one", plugin(more="raise OSError('made up')"))
        await self.call("one", "ping")
        result = await self.supervisor.uninstall("one")
        self.assertTrue(result["ok"])
        self.assertIn("made up", result["error"])
        self.assertEqual(self.worker("one")[0], "stopped")

    async def test_a_failing_unload_does_not_keep_it_from_running(self):
        self.install("one", plugin(unload="raise OSError('made up')"))
        await self.call("one", "ping")
        await self.supervisor.uninstall("one")
        self.assertEqual(self.noted(), ["main", "unload", "uninstall"])

    async def test_an_unload_that_ends_a_task_of_its_own_does_not_keep_it_from_running(self):
        ends = "own = asyncio.ensure_future(asyncio.sleep(60)); await asyncio.sleep(0); "
        self.install("one", plugin(unload=ends + "own.cancel(); await own"))
        await self.call("one", "ping")
        result = await self.supervisor.uninstall("one")
        self.assertEqual(self.noted(), ["main", "unload", "uninstall"])
        self.assertIn("_unload", result["error"])

    async def test_an_unload_that_hangs_leaves_time_for_it_and_nothing_runs_twice(self):
        self.install(
            "one",
            plugin(unload="await asyncio.sleep(60)", more="await asyncio.sleep(1); note('done')"),
        )
        await self.call("one", "ping")
        result = await self.supervisor.uninstall("one")
        self.assertEqual(self.noted(), ["main", "unload", "uninstall", "done"])
        self.assertIn("_unload did not end", result["error"])

    async def test_one_that_hangs_itself_is_ended_and_nothing_runs_twice(self):
        self.install("one", plugin(more="await asyncio.sleep(60)"))
        await self.call("one", "ping")
        result = await self.supervisor.uninstall("one")
        self.assertEqual(self.noted(), ["main", "unload", "uninstall"])
        self.assertTrue(result["error"])
        self.assertEqual(self.worker("one")[0], "stopped")


class OlderPackage(ImportedCase):
    async def asyncSetUp(self):
        files = quick_runtime()
        name = "runtime.py"
        files[name] = files[name].replace(
            b"async def uninstall(self)", b"async def not_there_yet(self)"
        )
        with mock.patch("test_decky_backend_limits.quick_runtime", lambda: files):
            await super().asyncSetUp()

    async def test_the_new_wrapper_under_a_package_without_this_removes_quietly(self):
        self.install("one", plugin())
        self.assertTrue(await self.call("one", "ping"))
        result = await self.supervisor.uninstall("one")
        self.assertIsNone(result.get("error"))


class OlderFramey(unittest.TestCase):
    def test_the_new_wrapper_asks_before_it_uses_what_an_older_framey_lacks(self):
        code = (
            "import sys, types, asyncio\n"
            "class Old:\n    async def stop(self): pass\n"
            "sys.modules['framey_api'] = types.SimpleNamespace(compat=types.SimpleNamespace(backend=lambda **k: Old()))\n"
            "space = {'__file__': '/made/up/backend.py'}\n"
            "exec(sys.argv[1], space)\nasyncio.run(space['uninstall'](None))\nprint('quiet')\n"
        )
        run = [sys.executable, "-I", "-c", code, wrapper.backend_source()]
        self.assertEqual(subprocess.run(run, capture_output=True, text=True).stdout, "quiet\n")


del ImportedCase  # Its own tests run in their own file.

if __name__ == "__main__":
    unittest.main()
