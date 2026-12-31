"""The Store must never swap a person's chosen source without saying so."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
import fy_net
from test_fy_catalog_flow import CUSTOM_URL, ControlledFetcher, FakeHost, catalog_data


class SavedSource(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-catalog-source-")
        self.addCleanup(temporary.cleanup)
        self.host = FakeHost(Path(temporary.name))
        self.fetcher = ControlledFetcher(catalog_data())
        self.path = self.host.CONF.parent / "catalog.json"
        self.catalog = self.restart()

    def restart(self):
        return fy_catalog.Catalog(self.host, fetcher=self.fetcher)

    async def test_the_test_list_needs_no_developer_mode_and_stays_after_a_restart(self):
        chosen = await self.catalog.sources({"source": "testing"})
        self.assertEqual((chosen["source"]["id"], chosen["notice"]), ("testing", ""))
        page = await self.restart().list()
        self.assertEqual((page["source"]["id"], page["notice"]), ("testing", ""))
        self.assertIn("testflight", [row["id"] for row in page["rows"]])
        self.assertFalse(self.host.state["prefs"]["dev"]["enabled"])

    async def test_an_own_address_without_a_list_says_so_and_shows_no_other_list(self):
        self.host.ROOT.joinpath("catalog").mkdir()
        self.host.ROOT.joinpath("catalog/index.json").write_text(json.dumps(catalog_data()))
        await self.catalog.list()
        await self.catalog.sources({"source": "custom", "url": CUSTOM_URL})
        gone = fy_net.NetError("network", "Could not find that server")
        for answer, code, words in (
            ({"side_effect": gone}, "no_answer", "did not answer"),
            ({"return_value": b"<!DOCTYPE html><title>Hello</title>"}, "no_list", "no plugin list"),
            ({"return_value": b'{"message": "Not found"}'}, "no_list", "no plugin list"),
            ({"return_value": b'{"schema": 2, "plugins": []}'}, "no_list", "Update Framey"),
        ):
            with self.subTest(words):
                self.catalog.fetcher = mock.AsyncMock(**answer)
                page = await self.catalog.list({"refresh": True})
                self.assertEqual((page.get("code"), page.get("rows")), (code, None))
                self.assertIn(words, page["error"])
                asked = {"id": "alpha", "source": "custom", "url": CUSTOM_URL}
                self.assertEqual((await self.catalog.details(asked))["code"], code)
                self.assertIsNone(await self.catalog.picture_source(asked))
                ordinary = await self.catalog.list({"source": "stable"})
                self.assertEqual((ordinary["origin"], ordinary["total"]), ("cache", 5))
        self.catalog.fetcher = self.fetcher
        self.assertEqual((await self.catalog.list({"refresh": True}))["total"], 5)

    async def test_addresses_without_a_list_never_push_out_a_saved_list(self):
        await self.catalog.list()
        self.host.clock += 60
        await self.catalog.list({"source": "custom", "url": CUSTOM_URL})
        self.catalog.fetcher = mock.AsyncMock(side_effect=OSError("offline"))
        for n in range(3):
            self.host.clock += 60
            await self.catalog.list({"source": "custom", "url": "https://example.com/%d.json" % n})
        self.assertLessEqual(len(self.catalog.state["cache"]), 3)
        self.catalog = fy_catalog.Catalog(self.host, fetcher=self.catalog.fetcher)
        for source in ({"source": "stable"}, {"source": "custom", "url": CUSTOM_URL}):
            self.assertEqual((await self.catalog.list(source)).get("origin"), "cache")

    async def test_an_address_that_may_not_be_used_is_refused_in_plain_words(self):
        for url in ("http://example.com/a.json", "https://localhost/a", "https://example.com/a?b=c"):
            with self.subTest(url):
                reply = await self.catalog.sources({"source": "custom", "url": url})
                self.assertEqual(reply["code"], "bad_source")
                self.assertIn("begin with https://", reply["error"])
        self.assertEqual((await self.catalog.sources())["saved_source"], "stable")
        self.assertEqual(self.fetcher.calls, [])

    async def test_damaged_settings_are_kept_and_reported(self):
        await self.catalog.sources({"source": "custom", "url": CUSTOM_URL})
        damaged = self.path.read_text()[:-5]
        self.path.write_text(damaged)
        restarted = self.restart()
        page = await restarted.list()
        self.assertEqual(page["source"]["id"], "stable")
        self.assertIn("could not be read", page["notice"])
        self.assertEqual(self.path.with_name("catalog.json.bad").read_text(), damaged)
        chosen = await restarted.sources({"source": "custom", "url": CUSTOM_URL})
        self.assertEqual((chosen["source"]["id"], chosen["notice"]), ("custom", ""))

    async def test_a_damaged_file_that_cannot_be_set_aside_is_never_overwritten(self):
        self.path.write_text("{damaged")
        self.path.with_name("catalog.json.bad").mkdir()
        page = await self.catalog.list()
        self.assertEqual((page["source"]["id"], page["total"]), ("stable", 5))
        self.assertIn("could not be set aside", page["notice"])
        self.assertNotIn("was kept as", page["notice"])
        refused = await self.catalog.sources({"source": "custom", "url": CUSTOM_URL})
        self.assertEqual(refused["code"], "write_failed")
        self.assertEqual(self.path.read_text(), "{damaged")

    async def test_one_failed_read_leaves_healthy_settings_alone(self):
        await self.catalog.sources({"source": "custom", "url": CUSTOM_URL})
        healthy = self.path.read_text()
        restarted = self.restart()
        plain = open

        def failing(path, *args, **options):
            if str(path) == str(self.path):
                raise OSError(5, "Input/output error")
            return plain(path, *args, **options)

        with mock.patch("builtins.open", failing):
            page = await restarted.list()
        self.assertIn("could not be opened", page["notice"])
        self.assertEqual(self.path.read_text(), healthy)
        self.assertFalse(self.path.with_name("catalog.json.bad").exists())
        self.assertEqual((await self.restart().list())["source"]["id"], "custom")

    async def test_first_use_has_nothing_to_report(self):
        page = await self.catalog.list()
        self.assertEqual((page["saved_source"], page["notice"]), ("stable", ""))
        self.assertFalse(self.path.with_name("catalog.json.bad").exists())

    async def test_unusable_saved_address_shows_stable_with_a_reason_instead_of_an_error(self):
        self.path.write_text(
            json.dumps(
                {"v": 1, "source": "custom", "custom_url": "http://127.0.0.1/x", "cache": {}}
            )
        )
        for reply in (await self.catalog.sources(), await self.catalog.list()):
            self.assertNotIn("code", reply)
            self.assertEqual((reply["source"]["id"], reply["saved_source"]), ("stable", "custom"))
            self.assertIn("address", reply["notice"])
        asked = await self.catalog.list({"source": "custom"})
        self.assertEqual(asked["code"], "bad_source")

    async def test_broken_decky_support_is_named_instead_of_vanishing(self):
        def acquire(host):
            raise ImportError("cannot import name 'renamed_helper'")

        runtime = SimpleNamespace(status=lambda host: {"enabled": True}, acquire=acquire)
        with mock.patch.dict(sys.modules, {"fy_decky_runtime": runtime}):
            reply = await self.catalog.sources()
        self.assertEqual(reply["decky_sources"], [])
        self.assertIn("Decky", reply["decky_error"])
        self.assertNotIn("renamed_helper", reply["decky_error"])

    async def test_decky_support_that_is_off_is_not_an_error(self):
        runtime = SimpleNamespace(status=lambda host: {"enabled": False})
        with mock.patch.dict(sys.modules, {"fy_decky_runtime": runtime}):
            reply = await self.catalog.sources()
        self.assertEqual((reply["decky_sources"], reply["decky_error"]), ([], ""))


if __name__ == "__main__":
    unittest.main()
