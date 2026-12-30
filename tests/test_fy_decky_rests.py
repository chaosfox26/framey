"""Decky support that nobody needs is not loaded when Framey starts, and opening Decky's list wakes it."""

import inspect
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fy_calls
import fy_startup
from test_fy_decky_runtime import Host, runtime


class AtTheStart(unittest.IsolatedAsyncioTestCase):
    async def begin(self, plugins, resume=None):
        self.woken, self.said = [], []

        async def wake(host):
            self.woken.append(True)

        service = types.SimpleNamespace(resume=resume or wake)
        host = types.SimpleNamespace(
            use=lambda name: service,
            log=lambda *words: self.said.append(words),
            manifests=lambda: plugins,
            decky_managed=lambda meta: "decky_compat" in meta,
        )
        await fy_startup.start_decky(host)
        return self.woken

    async def test_it_is_loaded_when_a_decky_plugin_is_there(self):
        self.assertEqual(await self.begin([{"id": "one"}, {"id": "two", "decky_compat": {}}]), [True])

    async def test_it_rests_without_one(self):
        self.assertEqual(await self.begin([{"id": "one"}]), [])
        self.assertEqual(await self.begin([]), [])

    async def test_one_that_does_not_start_is_logged(self):
        async def broken(host):
            raise RuntimeError("made up")

        await self.begin([{"id": "two", "decky_compat": {}}], broken)
        self.assertEqual(len(self.said), 1)


class Later(unittest.IsolatedAsyncioTestCase):
    """The plugins folder could be read only after the start, so Decky support rests although it is needed."""

    async def look(self, plugins, started=True, resting=True):
        woken = []

        async def wake(host):
            woken.append(True)

        service = types.SimpleNamespace(resume=wake, status=lambda host: {"resting": resting})
        host = types.SimpleNamespace(
            STARTED=started,
            use=lambda name: service,
            log=lambda *words: None,
            manifests=lambda: plugins,
            decky_managed=lambda meta: "decky_compat" in meta,
        )
        await fy_startup.wake_decky(host, plugins)
        return woken

    async def test_the_next_look_at_the_list_wakes_it(self):
        decky = [{"id": "one"}, {"id": "two", "decky_compat": {}}]
        self.assertEqual(await self.look(decky), [True])
        self.assertEqual(await self.look(decky, started=False), [], "the start does that itself")
        self.assertEqual(await self.look(decky, resting=False), [], "it is on already, or off")
        self.assertEqual(await self.look([{"id": "one"}]), [])

    def test_the_list_asks_for_it(self):
        self.assertIn("wake_decky(host, metas)", inspect.getsource(fy_calls.list_plugins))


class Resting(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.host = Host(Path(self.temp.name))

    async def asyncTearDown(self):
        await runtime.shutdown(self.host)

    def says(self):
        state = runtime.status(self.host)
        return state["enabled"], state["resting"]

    async def again(self):
        """Framey starts again, and nobody needs Decky support."""
        await runtime.shutdown(self.host)
        self.host = Host(Path(self.temp.name))

    async def test_only_one_that_is_on_and_not_loaded_rests(self):
        self.assertEqual(self.says(), (False, False), "it was never there")
        await runtime.set_enabled(self.host, True)
        self.assertEqual(self.says(), (True, False))
        await self.again()
        self.assertEqual(self.says(), (False, True))
        await runtime.set_enabled(self.host, False)
        self.assertEqual(self.says(), (False, False), "the person turned it off")
        await self.again()
        self.assertEqual(self.says(), (False, False))

    async def test_waking_it_needs_no_internet(self):
        await runtime.set_enabled(self.host, True)
        await self.again()

        def no_internet(url):
            raise OSError("no internet")

        self.host.before_fetch = no_internet
        self.assertTrue((await runtime.set_enabled(self.host, True))["enabled"])

    async def test_after_removing_it_only_plugins_that_would_start_wait_for_a_yes(self):
        decky, off = {"id": "two", "decky_compat": {}}, []
        self.host.settings = lambda: {"disabled": off}
        self.host.decky_managed = lambda meta: "decky_compat" in meta
        self.host.manifests = lambda: [{"id": "one"}, decky]

        async def wait():
            return (await runtime.METHODS["decky_runtime_status"](self.host, {}))["plugins_wait"]

        await runtime.set_enabled(self.host, True)
        self.assertFalse(await wait())
        await runtime.remove(self.host)
        self.assertTrue(await wait())
        off.append("two")
        self.assertFalse(await wait(), "one that is off does not start")
        off.clear()
        self.host.manifests = lambda: [{"id": "one"}]
        self.assertFalse(await wait(), "none was kept")


if __name__ == "__main__":
    unittest.main()
