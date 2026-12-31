"""A plugin whose maker closed its project on GitHub says so in the Store, with the fewest questions to GitHub."""

import asyncio
import importlib
import json
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_calls
import fy_catalog
import test_fy_catalog_flow as flow
import test_fy_decky_catalog_flow as decky
from decky_runtime import runtime as provider
from maint_fixture import http_error

DAY = 86400
OWN = {"source": "custom", "url": flow.CUSTOM_URL}
STORE = {"source": "decky_stable"}
LAMP = {**STORE, "id": "decky-1"}
WRONG = (False, None, 1, "true", "", [], {})


def project(name, archived=True, pushed="2026-03-20T00:00:00Z", **more):
    return {"name": name, "archived": archived, "pushed_at": pushed, "fork": False, **more}


def found(*projects):
    return {"total_count": len(projects), "incomplete_results": False, "items": list(projects)}


class Host(flow.FakeHost):
    """answer: what GitHub says to any question, or the error it ends with."""

    def __init__(self, root):
        super().__init__(root)
        self.answer, self.asked = {}, []
        self.slow, self.at_once, self.most_at_once = 0, 0, 0
        self.clock = 1_790_000_000.0

    def fetch(self, url, headers=None, hosts=None, limit=0):
        self.asked.append(url)
        assert hosts == ("api.github.com",) and urllib.parse.urlsplit(url).hostname == hosts[0]
        self.at_once += 1
        self.most_at_once = max(self.most_at_once, self.at_once)
        time.sleep(self.slow)
        self.at_once -= 1
        if isinstance(self.answer, Exception):
            raise self.answer
        data = json.dumps(self.answer).encode()
        if len(data) > limit:
            raise ValueError("download too large")
        return data

    def plugin_dir(self, pid):
        return self.PLUGINS / pid

    def manifest(self, folder):
        try:
            return json.loads((folder / "plugin.json").read_text())
        except (OSError, ValueError):
            return None


class Room(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-closed-")
        self.addCleanup(temporary.cleanup)
        self.host = Host(Path(temporary.name))
        self.rows = [
            flow.plugin("alpha", "Alpha", "One", "audio", [], "2026-04-02", archived=True),
            flow.plugin("bravo", "Bravo", "Two", "audio", [], "2026-04-02"),
        ]
        feed = [
            decky.upstream_plugin(
                1, "Desk Lamp", "A lamp", ["fun"], "2026-04-02T00:00:00Z", author="example-maker"
            ),
            decky.upstream_plugin(
                2, "Night Clock", "A clock", ["fun"], "2026-04-02T00:00:00Z", author="Example-Maker"
            ),
            decky.upstream_plugin(
                3, "Rain", "Some rain", ["fun"], "2026-04-02T00:00:00Z", author="Somebody Else"
            ),
        ]
        self.fetcher = flow.ControlledFetcher(flow.catalog_data(self.rows))
        self.fetcher.routes[decky.STABLE_URL] = feed
        self.catalog = self.again()
        lease = SimpleNamespace(entry=provider)
        manager = SimpleNamespace(
            acquire=lambda host: lease,
            current=lambda host, handle: handle is lease,
            status=lambda host: {"enabled": True},
        )
        for patch in (
            mock.patch.dict(sys.modules, {"fy_decky_runtime": manager}),
            mock.patch(
                "urllib.request.urlopen", side_effect=AssertionError("no real network in a test")
            ),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.addAsyncCleanup(provider.shutdown, self.host)

    def again(self):
        """The service after a restart."""
        return fy_catalog.Catalog(self.host, fetcher=self.fetcher)

    async def entry(self, arg):
        reply = await self.catalog.details(arg)
        self.assertIn("entry", reply, reply)
        return reply["entry"]

    async def listed(self, arg):
        return {row["id"]: row.get("archived") for row in (await self.catalog.list(arg))["rows"]}

    async def ask(self, arg):
        return await self.catalog.details({**arg, "archived": True})


class FrameysList(Room):
    async def test_its_field_is_shown_and_github_is_never_asked(self):
        self.assertEqual(await self.listed({}), {"alpha": True, "bravo": None})
        for pid, closed in (("alpha", True), ("bravo", False)):
            entry = await self.entry({"id": pid})
            self.assertEqual(
                (entry.get("archived", False), entry.get("ask_archived")), (closed, None)
            )
            self.assertEqual(await self.ask({"id": pid}), {"archived": closed})
        self.assertEqual(self.host.asked, [])

    async def test_a_closed_plugin_can_be_installed_and_a_yes_to_it_stays_good(self):
        before = await self.entry({"id": "alpha"})
        self.assertTrue(before["eligible"])
        del self.rows[0]["archived"]
        self.fetcher.data = flow.catalog_data(self.rows)
        await self.catalog.list({"refresh": True})
        self.assertEqual((await self.entry({"id": "alpha"}))["identity"], before["identity"])

    def test_a_wrong_value_says_nothing_and_costs_nothing(self):
        for value in WRONG:
            with self.subTest(value):
                self.rows[0]["archived"] = value
                parsed = fy_catalog.parse_catalog(json.dumps(flow.catalog_data(self.rows)))
                self.assertEqual([x["id"] for x in parsed["plugins"]], ["alpha", "bravo"])
                self.assertNotIn("archived", parsed["plugins"][0])


class OtherLists(Room):
    async def test_a_list_never_asks_and_an_opened_page_asks_once_a_day(self):
        self.host.answer = project("framey-plugins")
        await self.listed(OWN)
        self.assertTrue((await self.entry({**OWN, "id": "bravo"}))["ask_archived"])
        self.assertEqual(self.host.asked, [], "the page is there before anybody asks")
        self.assertEqual(await self.ask({**OWN, "id": "bravo"}), {"archived": True})
        self.assertEqual(self.host.asked, ["https://api.github.com/repos/example/framey-plugins"])
        self.catalog = self.again()
        entry = await self.entry({**OWN, "id": "bravo"})
        self.assertEqual((entry["archived"], entry.get("ask_archived")), (True, None))
        self.assertEqual((await self.listed(OWN))["bravo"], True)
        self.assertEqual(await self.ask({**OWN, "id": "bravo"}), {"archived": True})
        self.assertEqual(len(self.host.asked), 1, "known for a day, also after a restart")
        self.host.clock += DAY + 1
        self.host.answer = project("framey-plugins", archived=False)
        self.assertEqual(await self.ask({**OWN, "id": "bravo"}), {"archived": False})
        self.assertEqual(len(self.host.asked), 2)
        self.assertIsNone((await self.listed(OWN))["bravo"])

    async def test_one_question_answers_for_all_plugins_of_a_decky_maker(self):
        self.host.answer = found(
            project("decky-desk-lamp"), project("something-else"), project("a-game", archived=False)
        )
        self.assertEqual(
            await self.listed(STORE), {"decky-1": None, "decky-2": None, "decky-3": None}
        )
        self.assertTrue((await self.entry(LAMP))["ask_archived"])
        self.assertEqual(await self.ask(LAMP), {"archived": True})
        self.assertEqual(await self.ask({**STORE, "id": "decky-2"}), {"archived": False})
        [asked] = self.host.asked
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(asked).query)["q"]
        self.assertEqual(query, ["user:example-maker fork:true"], "the living ones as well")
        self.assertEqual(
            await self.listed(STORE), {"decky-1": True, "decky-2": None, "decky-3": None}
        )

    async def test_a_maker_whose_name_is_no_github_name_is_not_asked_about(self):
        entry = await self.entry({**STORE, "id": "decky-3"})
        self.assertNotIn("ask_archived", entry)
        self.assertEqual(await self.ask({**STORE, "id": "decky-3"}), {"archived": None})
        self.assertEqual(self.host.asked, [])

    async def test_a_plugin_that_changed_after_its_project_closed_lives_on_elsewhere(self):
        self.host.answer = found(project("Desk-Lamp", pushed="2025-01-01T00:00:00Z"))
        self.assertEqual(await self.ask(LAMP), {"archived": False})

    async def test_when_github_says_no_nothing_is_claimed_and_it_is_left_alone(self):
        self.host.answer = http_error(
            403, X_RateLimit_Remaining=0, X_RateLimit_Reset=int(self.host.clock) + 3000
        )
        self.assertEqual(await self.ask(LAMP), {"archived": None})
        self.host.answer = found(project("desk-lamp"))
        self.host.clock += 2000
        self.assertNotIn("ask_archived", await self.entry(LAMP))
        self.assertEqual(await self.ask(LAMP), {"archived": None})
        self.assertEqual(len(self.host.asked), 1)
        self.host.clock += 1001
        self.assertEqual(await self.ask(LAMP), {"archived": True})

    async def test_an_answer_that_makes_no_sense_claims_nothing(self):
        for answer in (
            OSError("offline"),
            [],
            {"items": "x"},
            {"items": [1, {"name": 5, "archived": True}]},
            {"items": [project("desk-lamp")]},
            {**found(project("desk-lamp")), "total_count": "1"},
            {**found(project("desk-lamp")), "incomplete_results": None},
            found(project("desk-lamp"), 1),
            found(project("desk-lamp"), {"name": 5, "archived": False}),
            {},
        ):
            with self.subTest(answer):
                self.host.answer = answer
                self.assertIn((await self.ask(LAMP)).get("archived"), (None, False))
                self.host.clock += DAY + 1

    async def test_a_maker_github_does_not_know_is_not_asked_about_again_that_day(self):
        self.host.answer = http_error(422)
        self.assertEqual(await self.ask(LAMP), {"archived": False})
        self.assertEqual(await self.ask(LAMP), {"archived": False})
        self.assertEqual(len(self.host.asked), 1)

    async def test_a_damaged_memory_is_forgotten_and_the_store_opens(self):
        self.host.answer = found(project("desk-lamp"))
        await self.ask(LAMP)
        file = self.host.CONF.parent / "catalog.json"
        saved = json.loads(file.read_text())
        self.assertIn("closed", saved)
        later = {
            "maker:example-maker": {"at": self.host.clock + 99 * DAY, "names": {"desklamp": ""}}
        }
        for wrong in (
            5,
            [],
            {"maker:example-maker": 5},
            {"maker:example-maker": {"at": "x", "names": []}},
            later,
        ):
            with self.subTest(wrong):
                file.write_text(json.dumps({**saved, "closed": wrong}))
                self.catalog = self.again()
                self.assertTrue((await self.entry(LAMP))["ask_archived"])


class ADoubt(Room):
    """A living project called closed hurts its maker. So in every doubt nothing is said."""

    async def says(self, *projects, name="Desk Lamp", updated="2026-04-02T00:00:00Z", answer=None):
        self.host.clock += DAY + 1
        self.fetcher.routes[decky.STABLE_URL] = [
            decky.upstream_plugin(1, name, "A lamp", ["fun"], updated, author="example-maker")
        ]
        await self.catalog.list({**STORE, "refresh": True})
        self.host.answer = answer or found(*projects)
        said = (await self.ask(LAMP))["archived"]
        self.assertEqual((await self.listed(STORE))["decky-1"] is True, said is True)
        return said is True

    async def test_the_made_up_answer_marks_a_closed_project_when_there_is_no_doubt(self):
        self.assertTrue(await self.says(project("decky-desk-lamp")))
        self.assertTrue(await self.says(project("lamp"), project("desk-lamp")))

    async def test_a_living_project_with_that_name_wins(self):
        old = project("decky-desk-lamp")
        for name in ("desk-lamp", "Desk_Lamp", "sdh-desk-lamp", "desk-lamp-2", "the-desk-lamp"):
            for more in ({}, {"fork": True}, {"archived": None}):
                with self.subTest(name=name, more=more):
                    living = {**project(name, archived=False), **more}
                    self.assertFalse(await self.says(old, living))
                    self.assertFalse(await self.says(living, old))

    async def test_a_plus_is_a_word_of_the_name(self):
        self.assertFalse(await self.says(project("desk-lamp"), name="Desk Lamp+"))
        self.assertTrue(await self.says(project("desk-lamp-plus"), name="Desk Lamp+"))
        self.assertTrue(await self.says(project("desk-lamp-plus"), name="Desk Lamp Plus"))

    async def test_a_closed_fork_never_counts(self):
        self.assertFalse(await self.says(project("desk-lamp", fork=True)))
        self.assertFalse(await self.says(project("desk-lamp", fork=None)))

    async def test_without_a_day_a_guess_by_name_says_nothing(self):
        for day in ("", "soon", "2026", "20260402", "2026-02-30", "2026-W14-4", "2026-04-021"):
            with self.subTest(day):
                self.assertFalse(await self.says(project("desk-lamp"), updated=day))
                self.assertFalse(await self.says(project("desk-lamp", pushed=day)))
        self.assertFalse(await self.says(project("desk-lamp", pushed=None)))
        self.assertTrue(await self.says(project("desk-lamp"), updated="2026-04-02"))

    async def test_what_is_not_among_the_first_hundred_is_unknown(self):
        """The living one may be the 101st, so nothing is said about any plugin of that maker."""
        some = [project("game-%d" % n, archived=False) for n in range(99)]
        full = found(project("desk-lamp"), *some)
        self.assertTrue(await self.says(answer=full))
        before = len(self.host.asked)
        self.assertFalse(await self.says(answer={**full, "total_count": 101}))
        self.assertFalse((await self.ask(LAMP))["archived"])
        self.assertEqual(len(self.host.asked), before + 1, "known for a day, like every answer")

    async def test_an_incomplete_answer_says_nothing_and_is_not_remembered(self):
        half = {**found(project("desk-lamp")), "incomplete_results": True}
        self.assertFalse(await self.says(answer=half))
        self.assertFalse(self.catalog.closed.kept)
        self.host.answer = found(project("desk-lamp"))
        self.host.clock += 901
        self.assertEqual(await self.ask(LAMP), {"archived": True})

    async def test_an_answer_too_large_to_read_holds_up_no_other_maker(self):
        wide = [project("game-%d" % n, archived=False, description="x" * 12000) for n in range(99)]
        self.assertFalse(await self.says(answer=found(project("desk-lamp"), *wide)))
        self.assertEqual(self.catalog.closed.wait_until, 0)

    async def test_a_named_project_needs_no_day_and_may_be_a_fork(self):
        self.host.answer = project("framey-plugins", pushed=None, fork=True)
        self.assertEqual(await self.ask({**OWN, "id": "bravo"}), {"archived": True})

    async def test_github_is_asked_when_somebodys_list_says_closed(self):
        """That list may be old. What GitHub says today is newer."""
        self.assertEqual((await self.listed(OWN))["alpha"], True)
        self.host.answer = project("framey-plugins", archived=False)
        self.assertTrue((await self.entry({**OWN, "id": "alpha"}))["ask_archived"])
        self.assertEqual(await self.ask({**OWN, "id": "alpha"}), {"archived": False})
        self.assertEqual((await self.listed(OWN))["alpha"], None)


class ASlowGitHub(Room):
    async def test_it_is_asked_one_question_at_a_time_and_none_after_a_no(self):
        feed = [
            decky.upstream_plugin(n, "Lamp", "", [], "2026-04-02T00:00:00Z", author="maker-%d" % n)
            for n in range(1, 9)
        ]
        self.fetcher.routes[decky.STABLE_URL] = feed
        asks = [{**STORE, "id": "decky-%d" % n} for n in range(1, 9)]
        self.host.answer, self.host.slow = found(project("lamp")), 0.02
        said = await asyncio.gather(*map(self.ask, asks[:4]))
        self.assertEqual(said, [{"archived": True}] * 4)
        self.assertEqual((self.host.most_at_once, len(self.host.asked)), (1, 4))
        self.host.answer = OSError("offline")
        said = await asyncio.gather(*map(self.ask, asks[4:]))
        self.assertEqual(said, [{"archived": None}] * 4)
        self.assertEqual(len(self.host.asked), 5, "the others do not try what has just failed")


class Installed(Room):
    def looked_at_upkeep(self, pid, age):
        """Installed from Framey's list, and its project was closed when Framey looked so long ago."""
        folder = self.host.PLUGINS / pid
        folder = folder if folder.is_dir() else self.host.add_managed(pid)
        (folder / ".source").write_text("https://github.com/example/framey-plugins/tree/main/" + pid)
        facts = {"repo": "example/framey-plugins", "branch": "main", "path": pid, "archived": True}
        entry = {"ok_at": int(self.host.clock) - age, "facts": facts}
        saved = {"v": 1, "entries": {"example/framey-plugins@main#" + pid: entry}}
        (self.host.CONF.parent / "maint.json").write_text(json.dumps(saved))

    async def test_only_the_list_counts_for_a_plugin_from_frameys_own_one(self):
        """The look is of the project that the copy here came from. The list may name a new one by now."""
        for age in (60, 2 * DAY, 400 * DAY):
            with self.subTest(age=age):
                self.looked_at_upkeep("bravo", age)
                self.assertEqual(await self.listed({}), {"alpha": True, "bravo": None})
                self.assertNotIn("archived", await self.entry({"id": "bravo"}))
                self.assertIsNone((await self.listed(OWN))["bravo"])
        self.assertEqual(self.host.asked, [])


class ThePluginsPage(Room):
    """The rows of the Plugins page, with the real part for them and a host that has little else."""

    def setUp(self):
        super().setUp()
        parts = {"fy_catalog", "fy_receipts"}
        self.host.use = lambda name: importlib.import_module(name) if name in parts else None
        self.host.settings = lambda: {"disabled": []}
        self.host.waits = self.host.decky_managed = lambda m: False
        self.host.page_state = lambda pid: None
        nothing_more = mock.patch.object(fy_calls, "info", lambda host, m: {})
        nothing_more.start()
        self.addCleanup(nothing_more.stop)
        fy_catalog._instances[self.host] = self.catalog

    async def shown(self):
        return {row["id"]: row["archived"] for row in await fy_calls.list_plugins(self.host, None)}

    async def test_the_words_come_from_frameys_list_as_it_is_saved_here(self):
        self.host.add_managed("alpha")
        self.host.add_managed("bravo")
        await self.catalog.list({})
        fetched = len(self.fetcher.calls)
        self.assertEqual(await self.shown(), {"alpha": True, "bravo": False})
        self.catalog = fy_catalog._instances[self.host] = self.again()
        self.assertEqual(await self.shown(), {"alpha": True, "bravo": False}, "after a restart")
        self.assertEqual((len(self.fetcher.calls), self.host.asked), (fetched, []))

    async def test_a_plugin_from_elsewhere_with_the_same_name_is_not_meant(self):
        folder = self.host.add_installed("alpha")
        (folder / "plugin.json").write_text(json.dumps({"id": "alpha", "archived": True}))
        await self.catalog.list({})
        self.assertEqual(await self.shown(), {"alpha": False}, "nor what it says itself")

    async def test_without_a_plugin_from_the_list_it_is_not_read(self):
        self.host.add_installed("alpha")
        await self.shown()
        self.assertIsNone(self.catalog.state)

    async def test_a_list_that_cannot_be_read_says_nothing_and_the_page_is_there(self):
        self.host.add_managed("alpha")
        with mock.patch.object(fy_catalog.Catalog, "_load", side_effect=OSError("broken")):
            self.assertEqual(await self.shown(), {"alpha": False})


if __name__ == "__main__":
    unittest.main()
