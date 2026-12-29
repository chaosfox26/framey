"""What the plugin list says about a plugin's page: loaded, on its way, or never loaded. And the news when it has come.

Restart, Start and an update answer before the new page has run. The card used to look at once and say "Needs starting".
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent / "fixtures" / "j"))
import jharness as H

MAIN = "Framey.register({render(){}})"


class Window(H.PluginPage):
    """It also answers for the script of a plugin made for 1.0, as Chromium does."""

    async def send(self, obj):
        await super().send(obj)
        if "Framey._run(" in obj["params"].get("expression", ""):
            self.reply(obj)


class PageStateTests(unittest.IsolatedAsyncioTestCase):
    async def start(self, **plugins):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        for pid, manifest in plugins.items():
            self.loader.plugin(pid, manifest, main=MAIN)
        page, task = await H.attach(self.loader, page=Window())
        self.addCleanup(task.cancel)
        self.assertTrue(await H.settle(lambda: "Framey.restore()" in page.exprs()))
        page.hold_runs = True
        page.runs.clear()
        self.page = page

    async def row(self, pid):
        return next(x for x in await self.loader.core("list") if x["id"] == pid)

    def news(self):
        """What the window was told about pages: [{"id", "fail"}]."""
        found = [[a.get("value") for a in o["params"].get("arguments", [])] for o in self.page.sent if o["method"] == "Runtime.callFunctionOn"]
        return [a[2] for a in found if a[:2] == ["_core", "page"]]

    async def test_after_a_restart_the_page_is_on_its_way_until_it_ran(self):
        await self.start(lamp={"api": 1})
        self.assertEqual((await self.row("lamp"))["page"], "loaded")
        self.assertEqual(self.news(), [], "the first load is no news: the window opens after it")
        self.assertEqual(await self.loader.core("reload_one", "lamp"), {"ok": True})
        self.assertEqual((await self.row("lamp"))["page"], "coming")
        self.assertTrue(await H.settle(lambda: self.page.runs))
        self.assertEqual((await self.row("lamp"))["page"], "coming")
        self.assertEqual(self.news(), [])
        self.page.reply(self.page.runs[0])
        self.assertTrue(await H.settle(lambda: self.news()))
        self.assertEqual(self.news(), [{"id": "lamp", "fail": None}])
        self.assertEqual((await self.row("lamp"))["page"], "loaded")

    async def test_a_page_that_breaks_is_news_with_its_reason(self):
        await self.start(lamp={"api": 1})
        await self.loader.core("reload_one", "lamp")
        self.assertTrue(await H.settle(lambda: self.page.runs))
        self.page.reply(self.page.runs[0], failure=True)
        self.assertTrue(await H.settle(lambda: self.news()))
        self.assertIn("fixture failure", self.news()[0]["fail"]["msg"])
        self.assertEqual((await self.row("lamp"))["fail"]["msg"], self.news()[0]["fail"]["msg"])

    async def test_a_plugin_copied_in_by_hand_was_never_loaded(self):
        await self.start(lamp={"api": 1})
        self.loader.plugin("mine", {"api": 1}, main=MAIN)
        self.assertEqual((await self.row("mine"))["page"], "never")
        await self.loader.core("reload_one", "mine")
        self.assertEqual((await self.row("mine"))["page"], "coming")
        self.assertTrue(await H.settle(lambda: self.page.runs))
        self.page.reply(self.page.runs[0])
        self.assertTrue(await H.settle(lambda: self.news()))
        self.assertEqual((await self.row("mine"))["page"], "loaded")

    async def test_after_an_update_it_is_on_its_way_before_anything_was_sent(self):
        await self.start(lamp={"api": 1}, sun={"api": 1})
        seen, load = [], self.loader.fy.page_reload

        async def page_reload(pid, redraw=True):
            seen.append([(await self.row(x))["page"] for x in ("lamp", "sun")])
            await load(pid, redraw)

        self.loader.fy.page_reload = page_reload
        rows = [{"id": x, "state": "ok"} for x in ("lamp", "sun")]
        await self.loader.fy.after_update("batch_apply", {}, {"ok": True, "results": rows})
        self.assertEqual(seen, [["coming", "coming"], ["coming", "coming"]])
        self.assertTrue(await H.settle(lambda: len(self.page.runs) == 2))
        for request in self.page.runs[:]:
            self.page.reply(request)
        self.assertTrue(await H.settle(lambda: len(self.news()) == 2))
        self.assertEqual([(await self.row(x))["page"] for x in ("lamp", "sun")], ["loaded", "loaded"])

    async def test_an_update_that_leaves_no_page_to_load_is_not_waited_for(self):
        await self.start(lamp={"api": 1})
        (self.loader.fy.PLUGINS / "lamp/main.js").unlink()
        await self.loader.fy.after_update("update", "lamp", {"ok": "lamp"})
        self.assertNotEqual((await self.row("lamp"))["page"], "coming")
        self.assertEqual([x["id"] for x in self.news()], ["lamp"])

    async def test_a_plugin_for_1_0_is_on_its_way_until_the_window_was_loaded_again(self):
        await self.start(old={})
        self.assertEqual((await self.row("old"))["page"], "loaded")
        await self.loader.core("reload_one", "old")
        self.assertEqual((await self.row("old"))["page"], "coming")
        again = self.page.exprs().count("Framey.restore()") + 1
        self.assertTrue(await H.settle(lambda: self.page.exprs().count("Framey.restore()") == again))
        self.assertTrue(await H.settle(lambda: self.loader.fy.PAGES_DUE is None))
        self.assertEqual((await self.row("old"))["page"], "loaded")

    async def test_a_page_that_cannot_be_read_has_failed_and_the_others_still_load(self):
        """An old file with an accent that is not UTF-8. It has a key, but nothing of it was ever sent."""
        await self.start(lamp={"api": 1}, old={}, sun={"api": 1})
        for pid in ("lamp", "old"):
            (self.loader.fy.PLUGINS / pid / "main.js").write_bytes(b"// Caf\xe9")
        rows = [{"id": x, "state": "ok"} for x in ("lamp", "sun")]
        await self.loader.fy.after_update("batch_apply", {}, {"ok": True, "results": rows})
        self.assertTrue(await H.settle(lambda: self.page.runs))
        self.page.reply(self.page.runs[0])
        self.assertTrue(await H.settle(lambda: len(self.news()) == 2))
        self.assertEqual({x["id"]: bool(x["fail"]) for x in self.news()}, {"lamp": True, "sun": False})
        self.loader.fy.FAILS.clear()
        await self.loader.fy.refresh()  # The window is loaded again, and finds the same.
        self.assertTrue(await H.settle(lambda: len(self.loader.fy.FAILS) == 2))
        for pid, fails in (("lamp", True), ("old", True), ("sun", False)):
            fail = (await self.row(pid))["fail"]
            self.assertEqual(bool(fail), fails, pid)
            if fails:
                self.assertIn("main.js cannot be read", fail["msg"])
        (self.loader.fy.PLUGINS / "lamp/main.js").write_text(MAIN)
        await self.loader.core("reload_one", "lamp")
        self.assertIsNone((await self.row("lamp"))["fail"])

    async def test_an_update_takes_back_what_the_page_before_it_did_wrong(self):
        await self.start(lamp={"api": 1}, sun={"api": 1})
        fails = self.loader.fy.FAILS
        self.loader.fy.mark("lamp", "load", "made-up: the old page broke")
        self.loader.fy.mark("sun", "backend", "made-up: the program does not start")
        rows = [{"id": x, "state": "ok"} for x in ("lamp", "sun")]
        await self.loader.fy.after_update("batch_apply", {}, {"ok": True, "results": rows})
        self.assertEqual(list(fails), ["sun"], "the program was started before this, so its failure is of today")
        self.assertTrue(await H.settle(lambda: len(self.page.runs) == 2))
        for request in self.page.runs[:]:
            self.page.reply(request)
        self.assertTrue(await H.settle(lambda: len(self.news()) == 2))
        self.assertEqual({x["id"]: bool(x["fail"]) for x in self.news()}, {"lamp": False, "sun": True})


if __name__ == "__main__":
    unittest.main()
