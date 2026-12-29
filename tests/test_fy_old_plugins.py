"""Which plugins were made for Framey 1.0, and what their page is given."""

import asyncio
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent / "fixtures" / "j"))
import jharness as H

OLD = {"id": "lamp", "name": "Lamp", "version": "0.3.0", "short": "Lamp"}
LATER = {
    "api": 1,
    "framey": {"min": "1.0.2"},
    "platform": ["linux-aarch64"],
    "backend": {"timeout": 5},
    "timeout": 5,
    "data_version": 1,
    "i18n": {"default": "en"},
    "companions": [],
    "privileged": {},
}


class WhoTests(unittest.TestCase):
    def setUp(self):
        self.loader = H.Loader()
        self.addCleanup(lambda: asyncio.run(self.loader.close()))

    def old(self, manifest):
        folder = self.loader.plugin("lamp", manifest)
        (folder / "plugin.json").write_text(json.dumps(manifest))
        return self.loader.fy.for_1_0(self.loader.fy.manifest(folder))

    def test_a_manifest_as_1_0_knew_it_is_one_for_1_0(self):
        self.assertIs(self.old(OLD), True)
        self.assertIs(self.old({"name": "Lamp"}), True)

    def test_what_1_0_ignored_and_the_link_for_updates_change_nothing(self):
        self.assertIs(self.old({**OLD, "description": "Dims a lamp.", "author": "somebody"}), True)
        self.assertIs(self.old({**OLD, "source": "https://github.com/example/lamp"}), True)

    def test_any_field_that_came_later_means_the_new_guide(self):
        for name, value in LATER.items():
            with self.subTest(name):
                self.assertIs(self.old({**OLD, name: value}), False)

    def test_a_decky_plugin_is_never_one(self):
        self.assertIs(self.old({**OLD, "decky_compat": {"profile": 1}}), False)
        folder = self.loader.plugin("lamp", OLD)
        (folder / ".catalog.json").write_text('{"format":"decky"}')
        self.assertIs(self.loader.fy.for_1_0(self.loader.fy.manifest(folder)), False)

    def test_a_manifest_cannot_claim_it(self):
        self.assertIs(self.old({**OLD, "api": 1, "_framey_1_0": True}), False)

    def test_without_this_part_every_plugin_is_treated_as_a_new_one(self):
        self.loader.fy.MODS["fy_old_plugins"] = None
        self.assertIs(self.old(OLD), False)


TAKEN = ("modules", "settings", "store", "discover", "developer", "dev", "decky-store")


class NameTests(unittest.IsolatedAsyncioTestCase):
    """Framey's own pages have names since 1.0 which a plugin may already have had."""

    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy

    async def rows(self):
        return {row["id"]: row for row in await self.loader.core("list")}

    async def test_a_1_0_plugin_with_the_name_of_a_part_of_framey_works_under_it(self):
        for pid in TAKEN:
            self.loader.plugin(pid, {}, backend="async def call(m, a): return [__name__, a]")
        self.fy.load_backends()
        page, task = await H.attach(self.loader, page=H.PluginPage())
        self.addCleanup(task.cancel)
        self.assertTrue(await H.settle(lambda: "Framey.restore()" in page.exprs()))
        rows = await self.rows()
        self.assertEqual(sorted(rows), sorted(TAKEN))
        for pid in ("store", "settings"):
            with self.subTest(pid):
                self.assertNotEqual((rows[pid]["compat"] or {}).get("state"), "incompatible")
                self.assertTrue(any('Framey._run("%s")' % pid in e for e in page.exprs()))
                self.assertEqual(await self.fy.backend(pid, "x", 7), ["fy_" + pid, 7])
                self.assertIn("plugins", self.fy.dirs(pid).config.parts)

    async def test_it_can_be_turned_off_ordered_updated_and_removed_like_any_other(self):
        files = {"plugin.json": json.dumps({**OLD, "id": "store"}), "main.js": "1"}
        self.assertEqual(await self.fy.install_zip(H.mkzip(files)), {"ok": "store"})
        self.loader.plugin("lamp")
        self.assertEqual(await self.loader.core("disable", "store"), {"ok": True})
        self.assertEqual({k: v["enabled"] for k, v in (await self.rows()).items()}, {"store": False, "lamp": True})
        self.assertNotIn("error", await self.loader.core("mod_order", {"ids": ["store", "lamp"]}))
        self.assertEqual(await self.fy.install_zip(H.mkzip(files)), {"ok": "store"})
        self.assertFalse((await self.rows())["store"]["enabled"])
        self.assertIn("ok", await self.loader.core("uninstall", "store"))
        self.assertEqual(sorted(await self.rows()), ["lamp"])

    async def test_a_plugin_that_cannot_have_its_name_is_shown_with_the_reason_and_never_runs(self):
        source = "import pathlib\npathlib.Path(__file__).with_name('ran').touch()\nasync def call(m, a): return 1"
        for pid, manifest in (("core", {}), ("store", {"api": 1}), ("dev", {"_framey_name_taken": False, "api": 1})):
            self.loader.plugin(pid, manifest, backend=source)
        self.fy.load_backends()
        page, task = await H.attach(self.loader, page=H.PluginPage())
        self.addCleanup(task.cancel)
        self.assertTrue(await H.settle(lambda: "Framey.restore()" in page.exprs()))
        rows = await self.rows()
        for pid in ("core", "store", "dev"):
            with self.subTest(pid):
                self.assertEqual(rows[pid]["compat"]["state"], "incompatible")
                self.assertIn("same name as a part of Framey", rows[pid]["compat"]["msg"])
                with self.assertRaises(LookupError):
                    await self.fy.backend(pid, "x", None)
                self.assertFalse((self.loader.plugins / pid / "ran").exists())
                self.assertFalse(any('"%s"' % pid in e and "_run(" in e for e in page.exprs()))
                self.assertFalse(self.fy.enabled(pid))
                self.assertIsNone(self.fy.caller_identity(pid))
        self.assertIn("ok", await self.loader.core("uninstall", "core"))

    async def test_installing_one_that_cannot_have_its_name_says_why_and_changes_nothing(self):
        for manifest in ({**OLD, "id": "core"}, {**OLD, "id": "store", "api": 1}):
            answer = await self.fy.install_zip(H.mkzip({"plugin.json": json.dumps(manifest), "main.js": "1"}))
            self.assertIn("same name as a part of Framey", answer["error"])
            self.assertFalse((self.loader.plugins / manifest["id"]).exists())

    async def test_nothing_can_be_called_like_framey_itself(self):
        self.loader.plugin("_core", {}, backend="async def call(m, a): return 1")
        self.assertEqual(await self.rows(), {})
        answer = await self.fy.install_zip(H.mkzip({"plugin.json": json.dumps({**OLD, "id": "_core"})}))
        self.assertEqual(answer, {"error": "bad plugin id"})


class PageTests(unittest.IsolatedAsyncioTestCase):
    async def start(self, **plugins):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        for pid, manifest in plugins.items():
            loader.plugin(pid, manifest, main="window.RAN_%s=1" % pid)
        page, task = await H.attach(loader, page=H.PluginPage())
        self.addCleanup(task.cancel)
        self.assertTrue(await H.settle(lambda: "Framey.restore()" in page.exprs()))
        return loader, page

    async def test_its_file_runs_as_a_script_of_the_page_like_in_1_0(self):
        loader, page = await self.start(lamp={}, modern={"api": 1})
        admitted = [
            o["params"]
            for o in page.sent
            if "this.admit(" in o["params"].get("functionDeclaration", "")
        ]
        token = next(t for t, pid in loader.fy.TOKS.items() if pid == "lamp")
        self.assertEqual([a["arguments"][:2] for a in admitted], [[{"value": "lamp"}, {"value": token}]])
        ran = [e for e in page.exprs() if "RAN_lamp" in e]
        self.assertEqual(len(ran), 1)
        self.assertTrue(ran[0].endswith('Framey._run("lamp");{window.RAN_lamp=1\n}'), ran[0])
        self.assertNotIn(token, ran[0])
        modern = [e for e in page.exprs() if "RAN_modern" in e]
        self.assertTrue(modern[0].startswith("(function(Framey){"))
        self.assertLess(page.exprs().index(ran[0]), page.exprs().index("Framey.restore()"))

    async def test_an_add_on_without_page_and_backend_is_simply_there(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        files = {"plugin.json": json.dumps({**OLD, "id": "add-on"}), "reader.py": "def read(): return None"}
        answer = await loader.fy.install_zip(H.mkzip(files))
        self.assertTrue((loader.plugins / "add-on" / "reader.py").is_file(), answer)
        loader.errors.truncate(0)
        loader.fy.load_backends()
        page, task = await H.attach(loader, page=H.PluginPage())
        self.addCleanup(task.cancel)
        self.assertTrue(await H.settle(lambda: "Framey.restore()" in page.exprs()))
        await loader.fy.page_reload("add-on")
        (row,) = await loader.core("list")
        self.assertEqual((row["enabled"], row["fail"], loader.fy.FAILS), (True, None, {}))
        self.assertNotIn("add-on", loader.errors.getvalue())

    async def test_a_long_answer_reaches_the_page_in_parts(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        loader.plugin("lamp", {}, backend="async def call(m, a): return 'x' * a")
        loader.fy.load_backends()
        page, task = await H.attach(loader, page=H.PluginPage())
        self.addCleanup(task.cancel)
        self.assertTrue(await H.settle(lambda: "Framey.restore()" in page.exprs()))
        page.bind(id=5, gen="g", plugin="lamp", method="x", arg=2 << 20)
        self.assertTrue(await H.settle(lambda: ["g", 5, None] in page.replies(), 30), page.replies())
        parts = [
            [a["value"] for a in o["params"]["arguments"]]
            for o in page.sent
            if "this.part(" in o["params"].get("functionDeclaration", "")
        ]
        self.assertEqual({(p[0], p[1]) for p in parts}, {("g", 5)})
        self.assertEqual(len(json.loads("".join(p[2] for p in parts))), 2 << 20)

    async def test_our_starter_example_works_even_if_its_maker_left_out_the_later_fields(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        starter = pathlib.Path(__file__).parents[1] / "examples/starter/backend.py"
        loader.plugin("starter", {}, backend=starter.read_text())
        loader.fy.load_backends()
        chosen = {"enabled": False, "level": 20, "mode": "eco"}
        self.assertEqual(await loader.fy.backend("starter", "set", chosen), {"ok": True})
        self.assertEqual(await loader.fy.backend("starter", "get", None), chosen)
        self.assertEqual(await loader.fy.backend("starter", "start", None), {"ok": True})
        self.assertEqual(loader.fy.FAILS, {})

    async def test_turned_off_and_on_at_once_its_backend_runs_once_and_works(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        source = "import os\nasync def call(m, a): return os.getpid()"
        loader.plugin("lamp", {}, backend=source)
        loader.fy.load_backends()
        first = await loader.fy.backend("lamp", "x", None)
        self.assertIn("ok", await loader.core("disable", "lamp"))
        self.assertIn("ok", await loader.core("enable", "lamp"))
        second = await loader.fy.backend("lamp", "x", None)
        self.assertNotEqual(first, second)
        self.assertEqual(await loader.fy.backend("lamp", "x", None), second)
        with self.assertRaises(ProcessLookupError):
            os.kill(first, 0)

    async def test_only_a_page_with_one_may_send_messages_as_long_as_in_1_0(self):
        _, modern = await self.start(modern={"api": 1})
        self.assertFalse(hasattr(modern, "most"))
        loader, page = await self.start(lamp={})
        self.assertEqual(page.most, 9 << 20)
        for most, body in ((loader.fy.MAX_MSG, None), (page.most, "x" * (5 << 20))):
            reader = asyncio.StreamReader(limit=16 << 20)
            reader.feed_data(bytes([0x81, 127]) + (5 << 20).to_bytes(8, "big") + b"x" * (5 << 20))
            line = loader.fy.WS(reader, None)
            line.most = most
            self.assertEqual(await line.recv(), body)

    async def test_an_update_of_one_loads_every_page_again_as_1_0_did(self):
        loader, page = await self.start(lamp={}, modern={"api": 1})
        start = len(page.sent)
        await loader.fy.page_reload("lamp")
        self.assertTrue(await H.settle(lambda: loader.fy.WIPE in [o["params"].get("expression") for o in page.sent[start:]]))
        first = next(e for e in page.exprs() if e == loader.fy.WIPE)
        self.assertNotIn("RAN_lamp", "".join(page.exprs()[page.exprs().index("Framey.restore()") + 1 : page.exprs().index(first)]))

    async def test_a_large_message_from_its_page_arrives_and_only_from_its_page(self):
        loader, page = await self.start(lamp={}, modern={"api": 1})
        for pid in ("lamp", "modern"):
            loader.plugin(pid, {} if pid == "lamp" else {"api": 1}, backend="async def call(m,a): return len(a)")
        loader.fy.load_backends()
        for number, pid in enumerate(("lamp", "modern"), 1):
            token = next(t for t, owner in loader.fy.TOKS.items() if owner == pid)
            text = '{"t":"%s","gen":"g","id":%d,"plugin":"%s","method":"size","arg":"%s"}' % (
                token, number, pid, "x" * (300 << 10))
            called = {"method": "Runtime.bindingCalled", "params": {"name": "fyCall", "payload": text}}
            page.q.put_nowait(json.dumps(called))
        self.assertTrue(await H.settle(lambda: any(r[1] == 1 for r in page.replies()), 15))
        self.assertIn(["g", 1, 300 << 10], page.replies())
        self.assertTrue(await H.settle(lambda: ["g", 2, {"error": "too large"}] in page.replies()))


if __name__ == "__main__":
    unittest.main()
