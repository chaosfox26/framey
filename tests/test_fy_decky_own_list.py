"""Decky's lists: the ordinary one, the test list, and the address of somebody's own one."""

import importlib
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fy_catalog
import fy_net
import fy_receipts
import fy_update_news
import fy_update_sources
from decky_runtime import catalog as decky
from fy_update_words import UpdateError
from test_fy_decky_import_flow import FRAMEY, ImportCase

OWN, HERS = "https://example.com/decky/plugins", "https://example.com/hers/plugins"
STABLE = decky.SOURCES["decky_stable"]["url"]
MINE = {"source": "decky_custom", "url": OWN}


class Lists(ImportCase):
    def setUp(self):
        super().setUp()
        self.host.state["prefs"]["dev"]["enabled"] = False
        self.host.use = importlib.import_module
        self.host.log = lambda *_: None
        self.host.restore = FRAMEY.restore
        for name in ("_link", "entries", "rmtree", "own_work"):
            setattr(self.host, name, getattr(FRAMEY, name))
        self.host.manifests = lambda: [
            {"id": x.name, "version": "1.0.0"} for x in self.host.PLUGINS.iterdir()
        ]
        self.record = SimpleNamespace(refusal=lambda *_: None, refused=lambda *_: None)
        self.host.upd = lambda: SimpleNamespace(record=self.record)
        self.asked, self.answers = [], {STABLE: self.feed, OWN: self.feed}
        self.catalog.fetcher = self.fetch

    async def fetch(self, url, limit):
        self.asked.append(url)
        if url not in self.answers:
            raise fy_net.NetError("timeout", "Too slow")
        return json.dumps(self.answers[url]).encode()

    async def take(self, where, version="1.0.0"):
        """Installs decky-31 from this list, as the page does."""
        entry = (await self.catalog.details({**where, "id": "decky-31"}))["entry"]
        chosen = next(x for x in entry["versions"] if x["name"] == version)
        return await self.invoke(
            {
                **where,
                "id": "decky-31",
                "identity": entry["identity"],
                "version_identity": chosen["identity"],
                "profile": 1,
                "confirm": True,
            }
        )

    def provider(self):
        from decky_runtime import runtime

        return runtime._SERVICES[self.host]

    async def daily(self):
        found = await fy_update_news.from_store(self.host, self.host.manifests())
        return {pid: row["state"] for pid, row in found.items()}

    async def update(self):
        sources = fy_update_sources.Sources(self.host, self.record)
        return await sources.newest("decky-31", sources.came_from("decky-31"))


class Choosing(Lists):
    async def test_the_test_list_needs_no_developer_mode(self):
        self.answers[decky.SOURCES["decky_testing"]["url"]] = self.feed
        page = await self.catalog.list({"source": "decky_testing"})
        self.assertEqual([x["id"] for x in page["rows"]], ["decky-31"])

    async def test_somebodys_own_list_is_shown_under_its_own_address(self):
        page = await self.catalog.list(MINE)
        self.assertEqual([x["id"] for x in page["rows"]], ["decky-31"])
        self.assertEqual((page["source"]["id"], page["source"]["url"]), ("decky_custom", OWN))
        self.assertEqual(self.asked, [OWN])

    async def test_only_public_https_addresses(self):
        for url in (
            "",
            None,
            5,
            "http://example.com/x",
            "https://127.0.0.1/x",
            "https://a.b/x?y=1",
        ):
            reply = await self.catalog.list({"source": "decky_custom", "url": url})
            self.assertEqual((reply["code"], reply["error"]), ("bad_source", fy_catalog.NOT_USABLE))
        self.assertEqual(self.asked, [])

    async def test_a_silent_or_wrong_address_says_so_and_shows_nothing(self):
        await self.catalog.list({"source": "decky_stable"})
        self.answers[HERS] = {"schema": 1, "plugins": []}
        for url, words in (
            (HERS, fy_catalog.NO_LIST),
            ("https://example.com/no", fy_catalog.NO_ANSWER),
        ):
            reply = await self.catalog.list({"source": "decky_custom", "url": url})
            self.assertEqual(reply["error"], words)
            self.assertNotIn("rows", reply)

    async def test_a_refusal_is_not_said_in_the_name_of_deckys_store(self):
        async def refused(url, limit):
            raise decky.access_error("access_denied", label="The Decky Store")

        self.catalog.fetcher = refused
        reply = await self.catalog.list(MINE)
        self.assertEqual(reply["code"], "access_denied")
        self.assertNotIn("Decky Store", reply["error"])

    async def test_its_picture_is_found_under_the_name_that_the_page_uses(self):
        picture = decky.CDN.replace("versions", "artifact_images") + "one.png"
        self.answers[OWN] = [{**self.feed[0], "image_url": picture}]
        row = (await self.catalog.list(MINE))["rows"][0]
        found = await fy_catalog.picture_source(
            self.host, {"source": "custom", "url": OWN, "id": "decky-31"}
        )
        self.assertEqual((row["picture"], found), (True, {"url": picture}))

    async def test_one_other_list_is_kept_beside_deckys_own_and_survives_a_restart(self):
        self.answers[HERS] = self.feed
        await self.catalog.list({"source": "decky_stable"})
        await self.catalog.list(MINE)
        await self.catalog.list({"source": "decky_custom", "url": HERS})
        await self.catalog.list({"source": "decky_custom", "url": "https://example.com/no"})
        with_a_list = [k for k, v in self.provider().cache.items() if "catalog" in v]
        self.assertEqual(with_a_list, ["decky_stable", HERS])
        self.assertLessEqual(len(self.provider().cache), 3)
        again = decky.DeckyCatalog(self.host, fetcher=self.fetch)
        self.asked.clear()
        page = await again.list({"source": "decky_custom", "url": HERS})
        self.assertEqual((page["origin"], self.asked), ("cache", []))


class Updating(Lists):
    async def test_it_is_updated_only_from_the_list_it_came_from(self):
        self.assertEqual((await self.take(MINE)).get("ok"), "decky-31")
        self.assertEqual(fy_receipts.read_decky_receipt(self.destination())["list"], MINE)
        self.answers[STABLE] = []
        self.asked.clear()
        self.assertEqual(await self.daily(), {"decky-31": "update"})
        self.assertEqual(self.asked, [OWN])
        self.assertEqual(await self.update(), {"state": "ok", "to": "2.0.0"})
        self.assertNotIn(STABLE, self.asked)
        self.assertEqual(fy_receipts.read_decky_receipt(self.destination())["list"], MINE)

    async def test_an_own_list_never_updates_one_from_deckys_store(self):
        await self.take({"source": "decky_stable"})
        entry = (await self.catalog.details({**MINE, "id": "decky-31"}))["entry"]
        self.assertFalse(entry["update_available"])
        reply = await self.invoke(
            {
                **MINE,
                "id": "decky-31",
                "identity": entry["identity"],
                "version_identity": entry["versions"][0]["identity"],
                "profile": 1,
                "confirm": True,
                "update": True,
            }
        )
        self.assertEqual(reply["code"], "another_plugin")

    async def test_a_silent_list_leaves_it_as_it_is_and_says_so(self):
        await self.take(MINE)
        del self.answers[OWN]
        self.assertEqual(await self.daily(), {})
        self.host.clock += 10
        with self.assertRaises(UpdateError) as caught:
            await self.update()
        self.assertEqual(str(caught.exception), fy_catalog.NO_ANSWER)

    async def test_a_silent_list_is_asked_once_and_hides_no_other_update(self):
        await self.take({"source": "decky_stable"})
        for number in (41, 42):
            folder = self.host.PLUGINS / ("decky-%d" % number)
            folder.mkdir()
            receipt = json.loads((self.destination() / ".catalog.json").read_text())
            source = {"id": "decky_custom", "label": "Custom", "url": HERS, "format": "decky"}
            receipt.update(id=folder.name, source=source)
            (folder / ".catalog.json").write_text(json.dumps(receipt))
        self.asked.clear()
        self.assertEqual(await self.daily(), {"decky-31": "update"})
        self.assertEqual(sorted(self.asked), sorted([STABLE, HERS]))

    async def test_the_window_learns_which_list_updates_it(self):
        await self.take(MINE)
        news = fy_update_news._from_decky(self.host, self.host.manifests())
        self.assertEqual(news, {"decky-31": MINE})

    async def test_a_receipt_with_an_impossible_address_names_no_list(self):
        await self.take(MINE)
        path = self.destination() / ".catalog.json"
        whole = json.loads(path.read_text())
        for url in (None, 5, "http://example.com/x", "https://127.0.0.1/x"):
            path.write_text(json.dumps({**whole, "source": {**whole["source"], "url": url}}))
            self.assertIsNone(fy_receipts.read_decky_receipt(self.destination()), url)


if __name__ == "__main__":
    unittest.main()
