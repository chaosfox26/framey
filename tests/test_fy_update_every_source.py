"""One press updates plugins from GitHub, from Framey's own Store and from Decky's, and one that fails stops no other."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fy_catalog
import fy_update_batch
import fy_update_news
from updates_fixture import SHA_A, SHA_B, SHA_C, InstallBase, plugin_zip

STORE = "https://github.com/example/framey-plugins"
OLD, NEW, PROGRAM = "a" * 64, "b" * 64, "c" * 64


class EverySource(InstallBase):
    def setUp(self):
        super().setUp()
        self.host.add("night", "1.0.0", sha=SHA_A, source="https://github.com/o/night")
        self.host.shas[("o", "night", "HEAD")] = SHA_C
        self.host.archives[SHA_C] = plugin_zip("night", "2.0.0")
        self.came_from("lamp", {"source": {"repository": STORE, "commit": SHA_A, "path": "lamp"}})
        self.decky()
        self.sent, self.answers, self.listed = [], {}, {}

        def answer(name):
            async def call(host, arg):
                self.sent.append((name, arg))
                found = self.answers.get((name, arg["id"]), getattr(self, name)(arg))
                if isinstance(found, Exception):
                    raise found
                return found

            return call

        names = ("catalog_details", "catalog_install", "catalog_import")
        patched = mock.patch.dict(fy_catalog.METHODS, {name: answer(name) for name in names})
        patched.start()
        self.addCleanup(patched.stop)

    def came_from(self, pid, receipt, version="1.0.0"):
        self.host.add(pid, version, sha="", source="")
        path = self.host.PLUGINS / pid / ".catalog.json"
        path.write_text(json.dumps({"v": 1, "id": pid, **receipt}))

    def decky(self, **more):
        source = {"id": "decky_stable"}
        self.came_from("decky-31", {"format": "decky", "source": source, "hash": OLD, **more})

    def catalog_details(self, arg):
        entry = {
            "id": arg["id"],
            "version": "2.0.0",
            "identity": NEW,
            "author": "Someone",
            "update_available": True,
            "eligible": True,
            "reason": "",
            "versions": [{"name": "2.0.0", "identity": OLD, "hash": NEW, "inspectable": True}],
            **self.listed.get(arg["id"], {}),
        }
        return {"entry": entry, "stale": False}

    def catalog_install(self, arg):
        return {"ok": arg["id"], "version": "2.0.0", "job": 1}

    catalog_import = catalog_install

    async def update(self, *ids):
        reply = await self.up.batch_apply(list(ids or ("night", "lamp", "decky-31")))
        return {row["id"]: row for row in reply["results"]}, reply

    def asked(self, name):
        return [arg for method, arg in self.sent if method == name]

    async def test_three_sources_with_one_press(self):
        rows, reply = await self.update()
        self.assertEqual([(x["state"], x["to"]) for x in rows.values()], [("ok", "2.0.0")] * 3, rows)
        self.assertEqual((reply["ok"], reply["failed"]), (3, 0))
        self.assertEqual(
            self.asked("catalog_install"), [{"id": "lamp", "identity": NEW, "confirm": True}]
        )
        self.assertEqual(
            self.asked("catalog_import"),
            [
                {
                    "id": "decky-31",
                    "source": "decky_stable",
                    "identity": NEW,
                    "version_identity": OLD,
                    "profile": 1,
                    "confirm": True,
                    "update": True,
                }
            ],
        )

    async def test_the_one_that_fails_says_why_and_the_next_ones_are_updated(self):
        self.answers["catalog_install", "lamp"] = {"error": "The made-up reason.", "code": "x"}
        rows, reply = await self.update("lamp", "decky-31", "night")
        self.assertEqual([x["state"] for x in rows.values()], ["failed", "ok", "ok"])
        self.assertEqual(rows["lamp"]["error"], "The made-up reason.")
        self.assertEqual((reply["ok"], reply["failed"]), (2, 1))

    async def test_an_answer_that_does_not_confirm_it_is_no_success(self):
        self.answers["catalog_install", "lamp"] = {}
        self.answers["catalog_import", "decky-31"] = RuntimeError("made up")
        rows, _ = await self.update()
        self.assertEqual([x["state"] for x in rows.values()], ["ok", "failed", "failed"])
        self.assertTrue(rows["lamp"]["error"])

    async def test_a_store_that_cannot_be_read_fails_only_its_own(self):
        self.answers["catalog_details", "decky-31"] = {"error": "x", "code": "runtime_unavailable"}
        rows, _ = await self.update()
        self.assertEqual([x["state"] for x in rows.values()], ["ok", "ok", "failed"])
        self.assertEqual(rows["decky-31"]["error"], "Decky plugins are turned off")

    async def test_nothing_newer_and_nothing_that_may_be_installed(self):
        self.listed = {"lamp": {"update_available": False}, "decky-31": {"update_available": False}}
        rows, _ = await self.update("lamp", "decky-31")
        self.assertEqual([x["state"] for x in rows.values()], ["current", "current"])
        self.listed = {
            "lamp": {"eligible": False, "reason": "Needs a newer Framey"},
            "decky-31": {"versions": [{"name": "2.0.0", "hash": NEW, "inspectable": False}]},
        }
        rows, _ = await self.update("lamp", "decky-31")
        self.assertEqual([x["state"] for x in rows.values()], ["skipped", "skipped"])
        self.assertEqual(rows["lamp"]["reason"], "Needs a newer Framey")
        self.assertEqual(self.asked("catalog_install") + self.asked("catalog_import"), [])

    async def test_another_author_is_asked_about_and_the_same_one_is_not(self):
        self.decky(author="Someone")
        rows, _ = await self.update("decky-31")
        self.assertEqual(rows["decky-31"]["state"], "ok")
        self.decky(author="Somebody Else")
        self.sent.clear()
        rows, reply = await self.update("decky-31", "night")
        self.assertEqual([x["state"] for x in rows.values()], ["ask", "ok"])
        self.assertEqual(rows["decky-31"]["reason"], "Its maker is now Someone. It was Somebody Else.")
        self.assertEqual((reply["ok"], reply["failed"]), (1, 0))
        self.assertEqual(self.asked("catalog_import"), [])

    async def test_an_author_nobody_wrote_down_is_not_asked_about(self):
        for unknown in ({}, {"author": ""}, {"author": 5}):
            self.decky(**unknown)
            rows, _ = await self.update("decky-31")
            self.assertEqual(rows["decky-31"]["state"], "ok", unknown)

    async def test_a_program_that_was_agreed_to_is_not_asked_about_again(self):
        self.decky(programs=[PROGRAM])
        await self.update("decky-31")
        self.assertEqual(self.asked("catalog_import")[0]["programs"], [PROGRAM])
        self.answers["catalog_import", "decky-31"] = {"error": "x", "code": "programs_first"}
        rows, _ = await self.update("decky-31")
        self.assertEqual(rows["decky-31"]["state"], "ask")
        self.assertIn("program", rows["decky-31"]["reason"])

    async def test_an_administrator_right_that_was_agreed_to_goes_along_and_another_one_is_asked_about(self):
        self.decky(administrator="network")
        self.listed["decky-31"] = {"installed_right": "network"}
        await self.update("decky-31")
        self.assertEqual(self.asked("catalog_import")[0]["administrator"], "network")
        self.sent.clear()
        self.decky()
        self.answers["catalog_import", "decky-31"] = {"error": "x", "code": "administrator_first"}
        rows, _ = await self.update("decky-31")
        self.assertNotIn("administrator", self.asked("catalog_import")[0])
        self.assertEqual(rows["decky-31"]["state"], "ask")
        self.assertIn("administrator rights", rows["decky-31"]["reason"])

    async def test_a_right_that_was_taken_back_does_not_come_back_with_an_update(self):
        self.decky(administrator="network")
        for now in ({"installed_right": ""}, {"installed_right": "other"}, {}):
            self.listed["decky-31"] = now
            self.sent.clear()
            self.answers["catalog_import", "decky-31"] = {"error": "x", "code": "administrator_first"}
            rows, _ = await self.update("decky-31")
            self.assertNotIn("administrator", self.asked("catalog_import")[0], now)
            self.assertEqual(rows["decky-31"]["state"], "ask", now)

    async def test_a_plugin_made_for_framey_keeps_the_right_it_has_and_is_asked_about_another(self):
        self.listed["lamp"] = {"administrator": "network", "installed_right": "network"}
        rows, _ = await self.update("lamp")
        self.assertEqual(rows["lamp"]["state"], "ok")
        self.assertEqual(self.asked("catalog_install")[0]["administrator"], "network")
        self.sent.clear()
        self.listed["lamp"]["installed_right"] = ""
        self.answers["catalog_install", "lamp"] = {"error": "x", "code": "administrator_first"}
        rows, _ = await self.update("lamp")
        self.assertNotIn("administrator", self.asked("catalog_install")[0])
        self.assertEqual(rows["lamp"]["state"], "ask")
        self.assertIn("in the Store says what for", rows["lamp"]["reason"])

    async def test_each_list_is_fetched_anew_once(self):
        self.came_from("wind", {"source": {"repository": STORE, "commit": SHA_A, "path": "wind"}})
        await self.update("lamp", "wind", "decky-31")
        self.assertEqual(
            [(x["id"], x["refresh"]) for x in self.asked("catalog_details")],
            [("lamp", True), ("wind", False), ("decky-31", True)],
        )

    async def test_what_keeps_a_plugin_from_being_updated_counts_for_every_source(self):
        self.host.freeze("lamp")
        self.host.state["disabled"] = ["decky-31"]
        rows, _ = await self.update()
        self.assertEqual([x["state"] for x in rows.values()], ["ok", "skipped", "skipped"])
        self.assertEqual((rows["lamp"]["reason"], rows["decky-31"]["reason"]), ("frozen", "disabled"))
        self.assertEqual(self.sent, [])

    async def test_without_the_part_for_the_stores_the_others_are_updated(self):
        use = self.host.use
        without = lambda name: None if name == "fy_catalog" else use(name)  # noqa: E731
        with mock.patch.object(self.host, "use", without):
            rows, _ = await self.update()
        self.assertEqual([x["state"] for x in rows.values()], ["ok", "failed", "failed"])

    async def test_a_version_that_framey_refuses_is_remembered_and_a_passing_trouble_is_not(self):
        self.host.upd = lambda: self.up
        for code, state in (
            ("storage_full", None),
            ("read_failed", None),
            ("unsupported_profile", "refused"),
        ):
            self.answers["catalog_import", "decky-31"] = {"error": "Made up.", "code": code}
            rows, _ = await self.update("decky-31")
            self.assertEqual(rows["decky-31"]["error"], "Made up.")
            found = self.host.settings().get("updates", {}).get("plugins", {}).get("decky-31")
            self.assertEqual(found and found["state"], state)

    async def test_what_a_closed_window_did_not_hear_waits_for_the_next_one(self):
        self.host.upd = lambda: self.up
        news = fy_update_news.METHODS["update_news"]
        self.answers["catalog_install", "lamp"] = {"error": "The made-up reason.", "code": "x"}
        await self.up.METHODS["batch_apply"](self.host, {"ids": ["lamp"]})
        self.assertNotIn("batch", await news(self.host, None), "nobody asked for it")
        reply = await self.up.METHODS["batch_apply"](self.host, {"ids": ["lamp", "night"], "keep": True})
        late = (await news(self.host, None))["batch"]
        self.assertEqual((late["id"], late["results"]), (reply["batch"], reply["results"]))
        self.assertIn("batch", await news(self.host, {"heard": "another"}))
        self.assertNotIn("batch", await news(self.host, {"heard": reply["batch"]}))
        self.assertNotIn("batch", await news(self.host, None))

    async def test_the_note_leaves_out_what_was_updated_or_removed_since(self):
        self.host.upd = lambda: self.up
        news = fy_update_news.METHODS["update_news"]
        for pid in ("lamp", "clock"):
            self.answers["catalog_install", pid] = {"error": "The made-up reason.", "code": "x"}
        self.answers["catalog_import", "decky-31"] = {"error": "Made up.", "code": "x"}
        clock = {"source": {"repository": STORE, "commit": SHA_A, "path": "clock"}}
        self.came_from("clock", clock)
        await self.up.batch_apply(["lamp", "clock", "decky-31", "night"], True)

        async def named():
            late = (await news(self.host, None)).get("batch", {"results": []})
            return [x["id"] for x in late["results"]]

        self.assertEqual(await named(), ["lamp", "clock", "decky-31", "night"])
        newer = {"source": {"repository": STORE, "commit": SHA_B, "path": "clock"}}
        self.came_from("clock", newer, "2.0.0")
        self.assertEqual(await named(), ["lamp", "decky-31", "night"], "from its card")
        self.decky(hash=NEW)
        self.assertEqual(await named(), ["lamp", "night"])
        self.host.PLUGINS.joinpath("lamp").rename(self.host.PLUGINS / ".old-lamp")
        self.assertEqual(await named(), ["night"], "the one that went well is still said")

    async def test_no_note_is_left_when_all_of_it_is_settled(self):
        self.host.upd = lambda: self.up
        self.answers["catalog_import", "decky-31"] = {"error": "Made up.", "code": "x"}
        await self.up.batch_apply(["decky-31"], True)
        self.decky(hash=NEW)
        self.assertNotIn("batch", await fy_update_news.METHODS["update_news"](self.host, None))

    async def test_the_window_hears_which_one_it_is_at(self):
        await self.update()
        said = [note[2] for note in self.host.notices if note[:2] == ("_core", "batch")]
        self.assertEqual(
            said,
            [
                {"id": "night", "name": "Night", "at": 1, "of": 3},
                {"id": "lamp", "name": "Lamp", "at": 2, "of": 3},
                {"id": "decky-31", "name": "Decky-31", "at": 3, "of": 3},
            ],
        )

    async def test_a_window_that_does_not_listen_stops_nothing(self):
        with mock.patch.object(self.host, "notify_page", side_effect=RuntimeError("gone")):
            rows, _ = await self.update("night")
        self.assertEqual(rows["night"]["state"], "ok")

    async def test_the_plan_leaves_plugins_of_the_stores_to_the_press(self):
        """The older Plugins page plans first. Its plan never asked a Store, and still does not."""
        plan = {row["id"]: row for row in (await self.up.batch_plan())["items"]}
        self.assertFalse(plan["lamp"]["eligible"] or plan["decky-31"]["eligible"])
        self.assertEqual(self.sent, [])

    def test_the_most_at_once(self):
        self.assertEqual(fy_update_batch.BATCH_MAX, 32)


if __name__ == "__main__":
    unittest.main()
