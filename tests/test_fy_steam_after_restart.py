"""Reading Steam's facts after a plugin was restarted. It keeps its key then, and used to be refused for good."""

import asyncio
import unittest
from unittest import mock

import test_fy_steam_host as same

ASK = {"pid": "owner", "operation": "focus"}
ANSWER = {"status": "empty"}


class SteamAfterRestartTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        same.SteamHostTests.setUp(self)
        self.steam = self.fy.use("fy_steam")
        self.held = None  # An event: Steam answers only once it is set.
        self.asked = asyncio.Event()
        test = self

        class Steam:
            def __init__(self, transport):
                pass

            async def read(self, operation, args):
                test.asked.set()
                if test.held:
                    await test.held.wait()
                return dict(ANSWER)

            def dispose(self):
                pass

        patch = mock.patch.object(self.steam, "SteamReadProvider", Steam)
        patch.start()
        self.addCleanup(patch.stop)
        self.addAsyncCleanup(self.steam.shutdown, self.fy.host)
        self.token = self.fy.new_tok("owner")

    async def read(self):
        return await self.steam.steam_read(self.fy.host, dict(ASK))

    async def test_a_restart_that_keeps_the_key_does_not_end_reading(self):
        self.assertEqual(await self.read(), ANSWER)
        for _ in range(2):
            await self.fy.core("reload_one", "owner")
            self.assertEqual(self.fy.TOKS, {self.token: "owner"})
            self.assertEqual(await self.read(), ANSWER)

    async def test_also_when_nothing_was_read_before(self):
        await self.fy.core("reload_one", "owner")
        self.assertEqual(await self.read(), ANSWER)

    async def test_also_after_a_reload_that_failed(self):
        """An update that could not start puts the old version back, and its page stays."""
        for why in (OSError("made up"), None):
            with mock.patch.object(self.fy.use("fy_backends"), "load_backends", side_effect=why):
                try:
                    await self.fy.reload("owner")
                except OSError:
                    pass
            self.assertEqual(await self.read(), ANSWER)

    async def test_a_read_that_was_under_way_gets_no_answer(self):
        self.held = asyncio.Event()
        read = asyncio.ensure_future(self.read())
        await self.asked.wait()
        await self.fy.core("reload_one", "owner")
        self.held.set()
        self.assertEqual((await read)["code"], "stale_caller")

    async def test_the_old_page_reads_nothing_while_the_plugin_is_being_reloaded(self):
        seen, end = [], self.fy.use("fy_backends").load_backends

        def load(host, only=None):
            seen.append(self.steam._state(host).admit("owner", host.steam_caller("owner"), "focus", {}))
            return end(host, only)

        with mock.patch.object(self.fy.use("fy_backends"), "load_backends", load):
            await self.fy.reload("owner")
        self.assertEqual([x["code"] for x in seen], ["not_allowed"])

    async def test_turned_off_or_removed_it_reads_nothing(self):
        for reason in ("disable", "uninstall"):
            self.token = self.fy.new_tok("owner")
            await self.fy.reload("owner", reason)
            self.assertEqual((await self.read())["code"], "not_allowed")


if __name__ == "__main__":
    unittest.main()
