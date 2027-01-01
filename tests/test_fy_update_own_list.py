"""An installed plugin is updated only from the list it came from, whatever list is chosen in the Store."""

import asyncio
import importlib
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fy_catalog
import fy_net
import fy_receipts
import fy_update_news
import fy_update_sources
from fy_update_words import UpdateError
from test_fy_catalog_flow import CUSTOM_URL, FakeHost, catalog_data, plugin

HERS = "https://example.com/hers/list.json"
OLD, NEW, STRANGE = "a" * 40, "b" * 40, "c" * 40
FRAMEY = {"source": "stable"}
MINE = {"source": "custom", "url": CUSTOM_URL}

# Framey's own list, and beside it how its versions were looked at.
FRAMEYS = (fy_catalog.DEFAULT_URL, fy_catalog.DEFAULT_URL.replace("index.json", "looked-at.json"))


def offers(*rows):
    """A list of (id, version, commit) with, if named, its channel."""
    return catalog_data([one(*row) for row in rows])


def one(pid, version, commit, channel="stable"):
    row = plugin(pid, pid.title(), "Made up", "utilities", [], "2026-06-01")
    source = {**row["source"], "commit": commit}
    return {**row, "version": version, "source": source, "channel": channel}


class Lists(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-own-list-")
        self.addCleanup(temporary.cleanup)
        self.host = FakeHost(Path(temporary.name))
        self.host.use = importlib.import_module
        self.record = SimpleNamespace(refusal=lambda *_: None, refused=lambda *_: None)
        self.host.upd = lambda: SimpleNamespace(record=self.record)
        self.asked, self.answers = [], {fy_catalog.DEFAULT_URL: offers(("alpha", "1.1.0", NEW))}
        self.catalog = fy_catalog.Catalog(self.host, fetcher=self.fetch)
        fy_catalog._instances[self.host] = self.catalog
        self.put_in = mock.patch.object(fy_catalog, "install_package", self.install).start()
        self.addCleanup(mock.patch.stopall)

    async def fetch(self, url, most):
        self.asked.append(url)
        answer = self.answers.get(url)
        if answer is None:
            raise fy_net.NetError("timeout", "Too slow")
        return json.dumps(answer).encode()

    async def install(self, host, row, job, update):
        """Only the package is made up. What is written beside it comes from the real one."""
        self.came(row["id"], row["list"], row["source"]["commit"], row["version"])
        return {"ok": row["id"], "version": row["version"]}

    def came(self, pid, where=None, commit=OLD, version="1.0.0", **more):
        folder = self.host.PLUGINS / pid
        folder.mkdir(exist_ok=True)
        (folder / "plugin.json").write_text(json.dumps({"id": pid, "version": version}))
        source = {
            "repository": "https://github.com/example/framey-plugins",
            "commit": commit,
            "path": pid,
        }
        kept = {"v": 1, "id": pid, "source": source, **({"list": where} if where else {}), **more}
        (folder / ".catalog.json").write_text(json.dumps(kept))

    def has(self, pid):
        receipt = fy_receipts.read_receipt(self.host.PLUGINS / pid)
        return receipt["source"]["commit"], receipt["list"]

    async def update(self, pid, sources=None):
        sources = sources or fy_update_sources.Sources(self.host, self.record)
        return await sources.newest(pid, sources.came_from(pid))

    async def daily(self):
        found = await fy_update_news.from_store(self.host, self.host.manifests())
        return {pid: row["state"] for pid, row in found.items()}


class WhateverIsChosen(Lists):
    """The four wrong rows of the review: alpha came from Framey's own list, which offers 1.1.0."""

    async def right_from_here(self, chosen):
        self.assertNotIn("code", await self.catalog.sources(chosen))
        for where in (None, FRAMEY):
            with self.subTest(where=where):
                self.came("alpha", where)
                self.assertEqual(await self.daily(), {"alpha": "update"})
                self.assertEqual((await self.update("alpha"))["to"], "1.1.0")
                self.assertEqual(self.has("alpha"), (NEW, FRAMEY))
        self.assertEqual((await self.catalog.sources())["saved_source"], chosen["source"])

    async def test_the_test_list(self):
        self.answers[fy_catalog.DEFAULT_URL] = offers(("alpha", "1.1.0", NEW))
        await self.right_from_here({"source": "testing"})

    async def test_an_own_list_that_names_the_same_plugin_with_other_code(self):
        self.answers[CUSTOM_URL] = offers(("alpha", "9.0.0", STRANGE))
        await self.right_from_here(MINE)

    async def test_an_own_list_without_that_plugin(self):
        self.answers[CUSTOM_URL] = offers(("bravo", "9.0.0", STRANGE))
        await self.right_from_here(MINE)

    async def test_an_own_address_without_a_list(self):
        await self.right_from_here(MINE)

    async def test_a_test_version_reaches_only_who_took_it_from_the_test_list(self):
        self.answers[fy_catalog.DEFAULT_URL] = offers(("alpha", "2.0.0-rc.1", NEW))
        await self.catalog.sources({"source": "testing"})
        self.came("alpha", FRAMEY)
        self.assertEqual(await self.daily(), {})
        with self.assertRaises(UpdateError):
            await self.update("alpha")
        await self.catalog.sources({"source": "stable"})
        self.came("alpha", {"source": "testing"})
        self.assertEqual(await self.daily(), {"alpha": "update"})
        self.assertEqual((await self.update("alpha"))["to"], "2.0.0-rc.1")
        self.assertEqual(self.has("alpha"), (NEW, {"source": "testing"}))


class FromAnOwnList(Lists):
    def setUp(self):
        super().setUp()
        self.answers[CUSTOM_URL] = offers(
            ("bravo", "2.0.0", STRANGE), ("charlie", "2.0.0", STRANGE)
        )
        self.came("bravo", MINE)

    async def test_it_is_updated_from_there(self):
        self.assertEqual(await self.daily(), {"bravo": "update"})
        done = await self.update("bravo")
        self.assertEqual((done["state"], done["to"]), ("ok", "2.0.0"))
        self.assertEqual(self.has("bravo"), (STRANGE, MINE))

    async def test_a_silent_address_stops_only_its_own_update(self):
        self.came("alpha", FRAMEY)
        self.assertEqual(await self.daily(), {"alpha": "update", "bravo": "update"})
        del self.answers[CUSTOM_URL]  # A copy of it is still saved here.
        self.assertEqual(await self.daily(), {"alpha": "update"})
        with self.assertRaises(UpdateError) as failed:
            await self.update("bravo")
        self.assertIn("did not answer", failed.exception.message)
        self.assertEqual(self.has("bravo"), (OLD, MINE))
        self.assertEqual((await self.update("alpha"))["state"], "ok")

    async def test_each_list_is_fetched_once_for_the_daily_look(self):
        self.answers[HERS] = offers(("delta", "2.0.0", STRANGE), ("echo", "2.0.0", STRANGE))
        for pid, where in (
            ("alpha", None),
            ("charlie", MINE),
            ("delta", {"source": "custom", "url": HERS}),
            ("echo", {"source": "custom", "url": HERS}),
            ("golf", {"source": "testing"}),
        ):
            self.came(pid, where)
        found = await self.daily()
        self.assertEqual(sorted(found), ["alpha", "bravo", "charlie", "delta", "echo"])
        self.assertEqual(sorted(self.asked), sorted([*FRAMEYS, CUSTOM_URL, HERS]))
        self.assertLessEqual(len(self.catalog.state["cache"]), fy_catalog.CACHE_SOURCES)
        self.asked.clear()
        self.assertEqual((await self.catalog.list({"source": "stable"}))["origin"], "cache")
        self.assertEqual(self.asked, [], "Framey's own list is never the one that has to go")

    async def test_the_daily_look_leaves_no_list_out_within_the_real_limit_on_downloads(self):
        """Only the wire is made up. fy_net itself refuses a third download while two are running."""
        at_once = []

        def wire(url, *_, **__):
            self.asked.append(url)
            at_once.append(fy_net._live["_core"])
            time.sleep(0.02)
            if url not in self.answers:
                raise fy_net.NetError("timeout", "Too slow")
            return {"status": 200, "text": json.dumps(self.answers[url])}

        self.enterContext(mock.patch.object(fy_net, "_run", wire))
        self.catalog.fetcher = None
        silent = ["https://example.com/silent-%d.json" % n for n in (1, 2)]
        self.answers[HERS] = offers(("delta", "2.0.0", STRANGE))
        self.answers[fy_catalog.DEFAULT_URL] = offers(
            ("alpha", "1.1.0", NEW), ("golf", "2.0.0", NEW)
        )
        for pid, url in (("delta", HERS), ("echo", silent[0]), ("foxtrot", silent[1])):
            self.came(pid, {"source": "custom", "url": url})
        self.came("alpha")
        self.came("golf", {"source": "testing"})
        self.assertEqual(
            await self.daily(), dict.fromkeys(("alpha", "golf", "bravo", "delta"), "update")
        )
        self.assertEqual(self.asked[0], fy_catalog.DEFAULT_URL, "Framey's own list comes first")
        self.assertEqual(
            sorted(self.asked), sorted([*FRAMEYS, CUSTOM_URL, HERS, *silent])
        )
        self.assertEqual(
            max(at_once), 1, "so there is room for the Store, which a person may open now"
        )

    async def test_another_list_offers_no_update_and_an_update_never_changes_the_list(self):
        self.answers[fy_catalog.DEFAULT_URL] = offers(("bravo", "3.0.0", NEW))
        row = (await self.catalog.details({"id": "bravo", "source": "stable"}))["entry"]
        self.assertFalse(row["update_available"] or row["eligible"])
        self.assertIn("another list", row["reason"])
        asked = {"id": "bravo", "identity": row["identity"], "confirm": True, "source": "stable"}
        self.assertEqual((await self.catalog.install(asked))["code"], "not_eligible")
        self.assertEqual(self.has("bravo"), (OLD, MINE))
        for path in (self.host.PLUGINS / "bravo").iterdir():
            path.unlink()
        (self.host.PLUGINS / "bravo").rmdir()
        row = (await self.catalog.details({"id": "bravo", "source": "stable"}))["entry"]
        self.assertEqual(
            (await self.catalog.install({**asked, "identity": row["identity"]}))["ok"], "bravo"
        )
        self.assertEqual(self.has("bravo"), (NEW, FRAMEY))

    async def test_the_window_hears_which_plugins_are_updated_from_another_list(self):
        self.came("alpha", FRAMEY)
        self.came("golf", {"source": "testing"})
        self.record.late_batch, self.record.waiting = lambda _: None, lambda: ([], False)
        news = await fy_update_news.METHODS["update_news"](self.host, None)
        self.assertEqual(news["store"], ["alpha", "bravo", "golf"])
        self.assertEqual(news["lists"], {"bravo": MINE, "golf": {"source": "testing"}})


class UnderAnotherName(Lists):
    """Somebody's own list cannot offer a plugin that passes for one of Framey's."""

    def shipped(self, words):
        folder = self.host.ROOT / "catalog"
        folder.mkdir(exist_ok=True)
        (folder / "index.json").write_text(words)

    def named(self, pid, name):
        return {**one(pid, "2.0.0", STRANGE), "name": name}

    async def refused(self, *rows):
        self.answers[CUSTOM_URL] = catalog_data(list(rows))
        page = await self.catalog.list({**MINE, "refresh": True})
        return {row["id"]: row["reason"] for row in page["rows"] if not row["eligible"]}

    async def test_an_id_or_a_name_of_framey_s_own_list_is_refused(self):
        self.shipped(json.dumps(catalog_data([self.named("lamp", "Desk Lamp")])))
        said = await self.refused(
            self.named("lamp", "Something else"),
            self.named("lamp-two", " dESK   lamp "),
            self.named("battery-limit", "Battery Limit"),
            self.named("lamps", "Desk Lamps"),
        )
        self.assertEqual(
            said, dict.fromkeys(("lamp", "lamp-two", "battery-limit"), fy_catalog.TAKEN)
        )
        row = (await self.catalog.details({**MINE, "id": "lamp"}))["entry"]
        asked = {**MINE, "id": "lamp", "identity": row["identity"], "confirm": True}
        self.assertEqual((await self.catalog.install(asked))["code"], "not_eligible")
        self.assertFalse((self.host.PLUGINS / "lamp").exists())
        self.answers[fy_catalog.DEFAULT_URL] = catalog_data([self.named("lamp", "Desk Lamp")])
        for source in ("stable", "testing"):
            row = (await self.catalog.details({"source": source, "id": "lamp", "refresh": True}))[
                "entry"
            ]
            self.assertTrue(row["eligible"], source)

    async def test_without_the_shipped_list_the_page_works_and_framey_s_own_names_stay_taken(self):
        ours = {
            "fan": "Fan Control",
            "battery": "Battery Limit",
            "hello": "Hello",
            "starter": "Starter",
        }
        for words in (None, "{", '{"schema": 1, "plugins": 5}'):
            with self.subTest(words=words):
                if words:
                    self.shipped(words)
                self.catalog.taken = None
                said = await self.refused(
                    *(self.named(pid, "Made up " + pid) for pid in ours),
                    *(self.named("x-" + pid, name) for pid, name in ours.items()),
                    self.named("bravo", "Bravo"),
                )
                self.assertEqual(sorted(said), sorted([*ours, *("x-" + pid for pid in ours)]))

    async def test_the_shipped_list_is_read_once(self):
        with mock.patch.object(self.catalog, "_bundled", wraps=self.catalog._bundled) as read:
            await self.refused(*(self.named("lamp-%d" % n, "Lamp %d" % n) for n in range(5)))
            await self.catalog.list(MINE)
        self.assertEqual(read.call_count, 1)

    async def test_one_that_is_here_already_stays_without_updates_and_says_the_way_out(self):
        """No update under that name either: with each one the list could change what passes for Framey's."""
        self.came("battery", MINE)
        self.answers[CUSTOM_URL] = catalog_data([self.named("battery", "Battery Limit")])
        self.assertEqual(await self.daily(), {"battery": "current"})
        said = await self.update("battery")
        self.assertEqual(said, {"state": "skipped", "reason": fy_catalog.TAKEN_HERE})
        self.assertEqual(self.has("battery"), (OLD, MINE))
        self.answers[fy_catalog.DEFAULT_URL] = catalog_data(
            [{**self.named("battery", "Battery Limit"), "supported": True}]
        )
        row = (await self.catalog.details({"source": "stable", "id": "battery", "refresh": True}))[
            "entry"
        ]
        self.assertTrue(row["installed"])
        self.assertNotIn("supported", row, "Framey does not stand behind the one that is here")


class NoListNamed(Lists):
    """Installed from somebody's own list before a receipt named the list."""

    async def test_its_own_list_says_what_is_true(self):
        self.answers[CUSTOM_URL] = offers(("bravo", "2.0.0", STRANGE))
        for where in (None, "custom", {"source": "custom"}):
            self.came("bravo", list=where) if where else self.came("bravo")
            row = (await self.catalog.details({**MINE, "id": "bravo"}))["entry"]
            self.assertEqual((row["eligible"], row["reason"]), (False, fy_catalog.UNKNOWN_LIST))
        with self.assertRaises(UpdateError) as failed:
            await self.update("bravo")
        self.assertEqual(failed.exception.message, fy_catalog.UNKNOWN_LIST)
        self.came("bravo", FRAMEY)
        row = (await self.catalog.details({**MINE, "id": "bravo"}))["entry"]
        self.assertIn("another list", row["reason"])

    async def test_a_list_that_withdrew_a_plugin_says_so_only_of_what_came_from_it(self):
        self.answers[CUSTOM_URL] = offers(("charlie", "2.0.0", STRANGE))
        self.came("bravo", MINE)
        with self.assertRaises(UpdateError) as failed:
            await self.update("bravo")
        self.assertEqual(failed.exception.message, fy_catalog.WITHDRAWN)
        for pid, where in (("bravo", FRAMEY), ("nowhere", MINE)):
            reply = await self.catalog.details({"id": pid, **where})
            self.assertEqual(
                (reply["code"], reply["error"]), ("not_found", "Module is not in this catalog")
            )


class Receipt(Lists):
    def test_what_is_damaged_or_impossible_counts_as_framey_s_own_list(self):
        for wrong in (
            None,
            "custom",
            5,
            [],
            {},
            {"source": "custom"},
            {"source": "decky_stable"},
            {"source": ["custom"]},
            {"url": CUSTOM_URL},
            {"source": "custom", "url": 5},
            {"source": "custom", "url": "http://example.com/list.json"},
            {"source": "custom", "url": "https://localhost/list.json"},
            {"source": "custom", "url": "https://192.168.1.2/list.json"},
            {"source": "custom", "url": "https://example.com/list.json?x=1"},
            {"source": "custom", "url": "https://name:word@example.com/list.json"},
        ):
            with self.subTest(wrong=wrong):
                self.came("alpha", list=wrong)
                self.assertEqual(self.has("alpha"), (OLD, FRAMEY))
        self.came("alpha", {"source": "testing", "url": HERS})
        self.assertEqual(self.has("alpha"), (OLD, {"source": "testing"}))
        self.came("alpha", MINE)
        self.assertEqual(self.has("alpha"), (OLD, MINE))


class AllUnfinished(Lists):
    async def test_an_own_list_with_only_unfinished_plugins_says_so(self):
        self.answers[CUSTOM_URL] = offers(
            ("alpha", "1.0.0", NEW, "testing"), ("bravo", "2.0.0-rc.1", NEW)
        )
        page = await self.catalog.list(MINE)
        self.assertEqual(page["rows"], [])
        self.assertIn("marked as not finished", page["empty"])
        self.answers[CUSTOM_URL] = offers(
            ("alpha", "1.0.0", NEW, "testing"), ("bravo", "2.0.0", NEW)
        )
        page = await self.catalog.list({**MINE, "refresh": True})
        self.assertEqual((page["total"], page["empty"]), (1, ""))
        self.answers[CUSTOM_URL] = offers()
        self.assertEqual((await self.catalog.list({**MINE, "refresh": True}))["empty"], "")


if __name__ == "__main__":
    unittest.main()
