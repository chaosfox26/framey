"""A compatibility check can take longer than the page waits for one answer.

So whoever looks sees how far it is, can stop it, and gets its answer later without a second download.
"""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_fy_decky_import_flow as flow

CORE = flow.fy_catalog.METHODS


class CheckJob(flow.ImportCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.begun, self.go = asyncio.Event(), asyncio.Event()
        self.heard = []

        async def notify(pid, event, data):
            self.heard.append((event, data))

        async def slow(url, limit):
            self.downloads.append(url)
            self.begun.set()
            await self.go.wait()
            return self.archives[url]

        self.host.notify_page = notify
        self.catalog.archive_fetcher = slow
        chosen = await self.selection()
        self.chosen = {key: value for key, value in chosen.items() if key != "profile"}

    async def core(self, method, **arg):
        return await asyncio.wait_for(CORE[method](self.host, arg), 5)

    async def start(self):
        check = asyncio.ensure_future(CORE["catalog_assess"](self.host, dict(self.chosen)))
        await asyncio.wait_for(self.begun.wait(), 5)
        await asyncio.sleep(0)
        return check

    async def about(self):
        reply = await self.core("catalog_details", source="decky_stable", id="decky-31")
        return reply["entry"].get("check")

    async def test_the_page_hears_how_far_it_is(self):
        check = await self.start()
        event, now = self.heard[-1]
        self.assertEqual(event, "catalog_progress")
        self.assertEqual(
            (now["id"], now["action"], now["version"], now["stage"], now["state"]),
            ("decky-31", "check", self.chosen["version_identity"], "download", "running"),
        )
        self.assertTrue(now["can_cancel"])
        self.assertNotIn("nstall", now["label"])
        self.go.set()
        self.assertIn("assessment", await check)
        await asyncio.sleep(0.01)
        seen = [data["stage"] for _, data in self.heard]
        self.assertEqual(sorted(set(seen), key=seen.index), ["download", "read"])
        self.assertEqual((self.heard[-1][1]["state"], self.heard[-1][1]["total"]), ("ok", 3))

    async def test_a_page_that_opens_later_finds_it_and_gets_the_same_answer(self):
        self.assertIsNone(await self.about())
        check = await self.start()
        found = await self.about()
        self.assertEqual(
            (found["state"], found["version"]), ("running", self.chosen["version_identity"])
        )
        self.assertEqual((await self.core("catalog_job", action="check"))["job"], found)
        self.assertIsNone((await self.core("catalog_job"))["job"], "it is no install")
        later = asyncio.ensure_future(
            CORE["catalog_assess"](self.host, {**self.chosen, "again": True})
        )
        await asyncio.sleep(0.01)
        self.assertFalse(later.done())
        self.go.set()
        first = await check
        self.assertIn("assessment", first)
        self.assertEqual(await later, first)
        self.assertEqual(await self.core("catalog_assess", **self.chosen, again=True), first)
        self.assertEqual(len(self.downloads), 1)
        self.assertEqual((await self.about())["state"], "ok")

    async def test_whoever_stops_waiting_for_it_does_not_stop_it(self):
        check = await self.start()
        later = asyncio.ensure_future(
            CORE["catalog_assess"](self.host, {**self.chosen, "again": True})
        )
        await asyncio.sleep(0.01)
        later.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await later
        self.go.set()
        self.assertIn("assessment", await check)

    async def test_the_answer_of_another_check_or_of_none_is_never_given(self):
        none = await self.core("catalog_assess", **self.chosen, again=True)
        self.assertEqual(none["code"], "no_job")
        self.assertEqual(self.downloads, [], "asking again starts nothing")
        self.go.set()
        await self.core("catalog_assess", **self.chosen)
        other = {**self.chosen, "version_identity": "0" * 64, "again": True}
        self.assertEqual((await self.core("catalog_assess", **other))["code"], "no_job")

    async def test_it_can_be_stopped_and_keeps_nothing(self):
        check = await self.start()
        number = (await self.about())["job"]
        self.assertEqual((await self.core("catalog_cancel", job=number))["code"], "no_job")
        self.assertTrue((await self.core("catalog_cancel", job=number, action="check"))["ok"])
        reply = await asyncio.wait_for(check, 5)
        self.assertEqual(
            reply, {"error": "The check was stopped. Nothing was kept.", "code": "cancelled"}
        )
        self.assertEqual(list(self.host.PLUGINS.iterdir()), [])
        self.assertIsNone(await self.about())
        self.go.set()
        self.assertIn("assessment", await self.core("catalog_assess", **self.chosen))

    async def test_an_import_and_a_check_do_not_get_in_each_others_way(self):
        check = await self.start()
        self.go.set()
        self.assertEqual((await self.invoke(await self.selection())).get("ok"), "decky-31")
        self.assertIn("assessment", await check)
        self.assertEqual((await self.core("catalog_job"))["job"]["action"], "import")


if __name__ == "__main__":
    unittest.main()
