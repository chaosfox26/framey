"""Choosing a version of a Decky plugin on the page that all plugins share: what is listed, and up, down and again.

The store, its packages and their programs are made up. The checks, the import and the file swap are the real ones.
"""

import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import fy_state
import fy_versions
import test_fy_decky_import_flow as flow


class DeckyVersions(flow.ImportCase):
    async def asyncSetUp(self):
        for name in (
            "use",
            "_link",
            "priv",
            "entries",
            "rmtree",
            "own_work",
            "ok_id",
            "held",
            "dirs",
            "restore",
        ):
            setattr(self.host, name, getattr(flow.FRAMEY, name))
        self.host.log = lambda *_: None
        self.host.FAILS, self.host.module_state = {}, lambda pid: {}
        self.host.set_module_state = lambda pid, state: None
        self.host.settings = lambda: fy_state.load(self.host.CONF)
        self.feed[0]["versions"][0]["created"] = "2026-11-02T10:00:00.000Z"

    async def call(self, method, **arg):
        return await fy_versions.METHODS["versions_" + method](self.host, {"id": "decky-31", **arg})

    async def rows(self, **where):
        found = await self.call("list", **where)
        self.assertNotIn("error", found)
        self.found = found
        return {x["version"]: x for x in found["versions"]}

    async def choose(self, version, **more):
        row = (await self.rows())[version]
        return await self.call("take", key=row["key"], identity=row["identity"], **more)

    def version(self):
        return json.loads((self.destination() / ".catalog.json").read_text())["version"]

    def held(self):
        return self.host.settings()["modules"]["frozen"].get("decky-31", {}).get("version")

    async def begin(self, version="1.0.0"):
        self.assertEqual((await self.invoke(await self.selection(version))).get("ok"), "decky-31")

    async def test_down_again_and_up_each_from_the_same_list(self):
        await self.begin("2.0.0")
        rows = await self.rows()
        self.assertEqual(list(rows), ["2.0.0", "1.0.0"])
        self.assertEqual((rows["2.0.0"]["day"], rows["2.0.0"]["here"]), ("2026-11-02", True))
        self.assertTrue(rows["1.0.0"]["fits"])
        self.assertEqual((await self.choose("1.0.0")).get("ok"), "decky-31")
        self.assertEqual((self.version(), self.held()), ("1.0.0", "1.0.0"))
        self.assertTrue((await self.rows())["1.0.0"]["here"])
        self.assertTrue(self.found["stays"])
        (self.destination() / "main.js").write_text("damaged")
        self.assertEqual((await self.choose("1.0.0")).get("ok"), "decky-31")
        self.assertNotEqual((self.destination() / "main.js").read_text(), "damaged")
        self.assertEqual(self.held(), "1.0.0", "the same one again changes nothing about that")
        self.assertEqual((await self.choose("2.0.0")).get("ok"), "decky-31")
        self.assertEqual((self.version(), self.held()), ("2.0.0", None))

    async def test_settings_that_made_room_come_back_with_an_update_and_leave_with_a_fault(self):
        await self.begin()
        config = self.host.dirs("decky-31").config

        def write(words):
            config.mkdir(parents=True, exist_ok=True)
            (config / "lamp.json").write_text(words)

        def beside():
            return [p.name for p in config.parent.glob("decky-31.settings-*")]

        write("then")
        self.assertEqual((await self.choose("2.0.0")).get("ok"), "decky-31")
        write("of today")
        settings, live = self.host.use("fy_version_settings"), self.destination()
        old = live.with_name(".old-decky-31")
        # Decky support puts packages in place, so only the exchange of the two copies is made by hand.
        self.assertTrue(settings.lay(self.host, "decky-31", live))
        hold = live.rename(live.with_name("between"))
        old.rename(live)
        hold.rename(old)
        settings.bring(self.host, "decky-31", live, old)
        self.assertEqual((self.version(), (config / "lamp.json").read_text()), ("1.0.0", "then"))
        # The first has one because the person picked 2.0.0 by hand.
        both = {"decky-31.settings-1.0.0", "decky-31.settings-2.0.0"}
        self.assertEqual(set(beside()), both)

        real, starts = self.host.reload, 0

        async def reload(*a, **k):
            nonlocal starts
            starts += 1
            if starts == 1:
                self.assertEqual((config / "lamp.json").read_text(), "of today")
                raise RuntimeError("made-up: it does not start")
            return await real(*a, **k)

        self.host.reload = reload
        self.assertIn("error", await self.choose("2.0.0"))
        self.assertEqual((self.version(), (config / "lamp.json").read_text()), ("1.0.0", "then"))
        self.assertIn("decky-31.settings-2.0.0", beside())
        self.assertEqual((await self.choose("2.0.0")).get("ok"), "decky-31")
        self.assertEqual(
            (self.version(), (config / "lamp.json").read_text()), ("2.0.0", "of today")
        )
        self.assertEqual(beside(), ["decky-31.settings-1.0.0"], "it was the plugin's for a while")

    @unittest.skipIf(os.geteuid() == 0, "root may read everything")
    async def test_a_file_that_framey_may_not_read_stops_no_update_and_is_never_lost(self):
        await self.begin()
        config = self.host.dirs("decky-31").config
        config.mkdir(parents=True, exist_ok=True)
        (config / "lamp.json").write_text("then")
        theirs = config / "theirs"
        theirs.write_text("of administrators")
        theirs.chmod(0)
        real = self.host.reload

        async def reload(*a, **k):
            if self.version() == "2.0.0":
                (config / "lamp.json").write_text("spoiled")
                raise RuntimeError("made-up: it does not start")
            return await real(*a, **k)

        update = {**await self.selection("2.0.0"), "update": True}
        with mock.patch.object(self.host, "reload", reload, create=True):
            self.assertIn("error", await self.invoke(update))
        self.assertEqual((self.version(), (config / "lamp.json").read_text()), ("1.0.0", "then"))
        self.assertTrue(theirs.exists())
        reply = await self.invoke({**await self.selection("2.0.0"), "update": True})
        self.assertTrue(reply.get("updated"), reply)
        self.assertTrue(theirs.exists())

    def settings(self):
        """The plugin's own, and those in folders beside them."""
        config = self.host.dirs("decky-31").config
        found = {p.name: p / "lamp.json" for p in config.parent.glob("decky-31*")}
        return {name: p.read_text() for name, p in found.items() if p.is_file()}

    async def used(self, words="of today"):
        await self.begin("2.0.0")
        config = self.host.dirs("decky-31").config
        config.mkdir(parents=True, exist_ok=True)
        (config / "lamp.json").write_text(words)
        real = self.host.reload

        async def reload(*a, **k):
            """The older one throws away what it does not know."""
            if self.destination().is_dir() and self.version() == "1.0.0":
                (config / "lamp.json").write_text("fresh")
            return await real(*a, **k)

        self.host.reload = reload

    async def test_an_older_one_that_writes_fresh_settings_does_not_take_todays_along(self):
        await self.used()
        self.assertEqual((await self.choose("1.0.0")).get("ok"), "decky-31")
        both = {"decky-31": "fresh", "decky-31.settings-2.0.0": "of today"}
        self.assertEqual(self.settings(), both)
        self.assertEqual((await self.choose("2.0.0")).get("ok"), "decky-31")
        both["decky-31.settings-1.0.0"] = "fresh"
        self.assertEqual(self.settings(), both, "a Decky plugin names no data_version")

    async def test_one_that_was_removed_before_leaves_them_a_folder_too(self):
        await self.used()
        shutil.rmtree(self.destination())
        started = mock.patch.object(flow.FRAMEY, "module_state", lambda pid: {"ver": "2.0.0"})
        started.start()
        self.addCleanup(started.stop)
        where = {"source": "decky_stable"}
        row = (await self.rows(**where))["1.0.0"]
        with mock.patch.object(self.host.use("fy_version_settings"), "FAR_BYTES", 1):
            reply = await self.call("take", key=row["key"], identity=row["identity"], **where)
        self.assertEqual(reply.get("code"), "not_copied", reply)
        self.assertFalse(self.destination().exists())
        reply = await self.call("take", key=row["key"], identity=row["identity"], **where)
        self.assertEqual(reply.get("ok"), "decky-31", reply)
        self.assertEqual(self.settings()["decky-31.settings-2.0.0"], "of today")

    async def test_settings_that_cannot_be_copied_stop_it(self):
        await self.used()
        with mock.patch.object(self.host.use("fy_version_settings"), "FAR_BYTES", 1):
            reply = await self.choose("1.0.0")
        self.assertEqual(reply.get("code"), "not_copied", reply)
        self.assertEqual((self.version(), self.held()), ("2.0.0", None))
        self.assertEqual(self.settings(), {"decky-31": "of today"})

    async def test_an_older_one_from_the_decky_store_itself_stays_too(self):
        await self.begin("2.0.0")
        reply = await self.invoke({**await self.selection("1.0.0"), "update": True})
        self.assertTrue(reply.get("updated"), reply)
        self.assertEqual(self.held(), "1.0.0")

    async def test_one_that_is_not_here_yet_can_be_any_of_them(self):
        where = {"source": "decky_stable"}
        rows = await self.rows(**where)
        self.assertFalse(any(x["here"] for x in rows.values()))
        row = rows["1.0.0"]
        reply = await self.call("take", key=row["key"], identity=row["identity"], **where)
        self.assertEqual(reply.get("ok"), "decky-31", reply)
        self.assertEqual((self.version(), self.held()), ("1.0.0", "1.0.0"))

    async def test_a_version_that_went_meanwhile_changes_nothing(self):
        await self.begin("2.0.0")
        row = (await self.rows())["1.0.0"]
        del self.feed[0]["versions"][1]
        self.host.clock += 86400
        self.downloads.clear()
        reply = await self.call("take", key=row["key"], identity=row["identity"])
        self.assertEqual(reply.get("code"), "stale_catalog", reply)
        self.assertEqual((self.version(), self.held(), self.downloads), ("2.0.0", None, []))

    async def test_a_package_with_another_fingerprint_changes_nothing(self):
        await self.begin("2.0.0")
        self.archives[flow.decky.CDN + self.hashes["1.0.0"] + ".zip"] += b"x"
        reply = await self.choose("1.0.0")
        self.assertIn("error", reply)
        self.assertEqual((self.version(), self.held()), ("2.0.0", None))

    async def test_without_decky_support_the_page_says_so_and_shows_what_is_here(self):
        await self.begin("2.0.0")
        self.runtime_enabled = False
        rows = await self.rows()
        self.assertEqual(list(rows), ["2.0.0"])
        self.assertTrue(self.found["note"])

    async def test_a_plugin_that_was_removed_meanwhile_does_not_come_back_by_itself(self):
        await self.begin("2.0.0")
        row = (await self.rows())["1.0.0"]
        shutil.rmtree(self.destination())
        reply = await self.call("take", key=row["key"], identity=row["identity"])
        self.assertIn("error", reply)
        self.assertFalse(self.destination().exists())


if __name__ == "__main__":
    unittest.main()
