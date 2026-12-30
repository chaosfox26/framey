"""One's own plugin: made in the window, tried in the test room, then moved to the others."""

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j")]
sys.path.insert(0, str(HERE.parent))

import unittest
from unittest import mock

import fy_catalog
import fy_own
import jharness as H
from test_fy_guest import GuestCase

HOME = "TEST"


class OwnCase(GuestCase):
    async def make(self, name="My lamp", card="slider"):
        reply = await self.loader.core("own_make", {"card": card, "name": name})
        self.assertNotIn("error", reply, reply)
        return reply

    def folder(self, pid):
        return self.loader.plugins / HOME / pid

    def write(self, pid, name, text):
        (self.folder(pid) / name).write_text(text)

    def news(self, page):
        return [
            x["params"]["arguments"][2]["value"]
            for x in page.sent
            if x["method"] == "Runtime.callFunctionOn"
            and x["params"]["functionDeclaration"] == self.fy.EVENT
            and x["params"]["arguments"][1]["value"] == "guest"
        ]


class MakeTests(OwnCase):
    async def test_it_is_a_complete_plugin_made_from_the_card(self):
        reply = await self.make("My lamp")
        self.assertEqual((reply["id"], reply["name"]), ("my-lamp", "My lamp"))
        self.assertEqual(reply["path"], "~/framey/plugins/TEST/my-lamp")
        about = json.loads((self.folder("my-lamp") / "plugin.json").read_text())
        self.assertEqual((about["id"], about["name"], about["api"]), ("my-lamp", "My lamp", 1))
        card = (H.REPO / "starters/slider.js").read_text()
        self.assertEqual((self.folder("my-lamp") / "main.js").read_text(), card)
        self.assertTrue((self.folder("my-lamp") / "backend.py").is_file())

    async def test_it_waits_in_the_test_room_and_not_among_the_others(self):
        await self.make()
        self.assertEqual(await self.loader.core("list"), [])
        found = (await self.loader.core("own_list"))["plugins"]
        self.assertEqual([(x["id"], x["name"]) for x in found], [("my-lamp", "My lamp")])

    async def test_a_taken_name_gets_another_that_is_free(self):
        await self.make("Lamp")
        self.loader.plugin("lamp-2")
        reply = await self.loader.core("own_make", {"card": "button", "name": "Lamp"})
        self.assertEqual((reply["code"], reply["try"]), ("taken", "Lamp 3"))
        before = (self.folder("lamp") / "main.js").read_text()
        self.assertIn("ui.slider", before)
        self.assertNotIn("error", await self.make("Lamp 3"))

    async def test_a_name_of_framey_s_own_gets_another(self):
        reply = await self.loader.core("own_make", {"card": "button", "name": "Store"})
        self.assertEqual((reply["code"], reply["try"]), ("taken", "My Store"))

    async def test_any_language_is_a_name(self):
        for name, pid in (("ランプ", "my-plugin"), ("Лампа", "my-plugin-2"), ("Café Glühwein", "cafe-gluhwein")):
            reply = await self.make(name)
            self.assertEqual((reply["id"], reply["name"]), (pid, name))

    async def test_a_name_must_have_something_in_it(self):
        for wrong in ("", "   ", None, 5, "\n\t", "x" * 41):
            reply = await self.loader.core("own_make", {"card": "button", "name": wrong})
            self.assertEqual(reply["code"], "name", wrong)
        self.assertFalse((self.loader.plugins / HOME).exists())

    async def test_a_name_cannot_leave_the_folder(self):
        reply = await self.make("../../evil/../x")
        self.assertEqual(reply["id"], "evil-x")
        self.assertTrue(self.folder("evil-x").is_dir())

    async def test_a_disk_that_is_full_leaves_nothing_half_made(self):
        from unittest import mock

        self.fy.use("fy_starters")
        import fy_starters

        with mock.patch.object(fy_starters, "write", side_effect=OSError(28, "No space left")):
            reply = await self.loader.core("own_make", {"card": "button", "name": "Lamp"})
        self.assertEqual(reply["code"], "not_saved")
        self.assertEqual(list((self.loader.plugins / HOME).iterdir()), [])

    async def test_only_the_window_can_make_one(self):
        self.loader.plugin("lamp")
        token = self.fy.new_tok("lamp")
        methods = [m for m, owner in self.fy.OWNER.items() if owner == "fy_own"]
        self.assertIn("own_make", methods)
        for method in methods:
            for asks in ({"t": token}, {}, {"t": token, "plugin": "lamp"}):
                self.assertFalse(self.fy.authorize({"method": method, "arg": {}, **asks})[0])


class RoomTests(OwnCase):
    async def test_it_runs_for_real_and_keeps_its_settings_until_start_fresh(self):
        page = await self.window()
        await self.make()
        reply = await self.loader.core("own_start", "my-lamp")
        self.assertEqual(reply["id"], "test-my-lamp")
        self.assertTrue(await H.settle(lambda: page.runs))
        await self.fy.backend("test-my-lamp", "save", 70)
        await self.loader.core("try_stop")
        await self.loader.core("own_start", "my-lamp")
        self.assertEqual(await self.fy.backend("test-my-lamp", "read", None), {"level": 70})
        await self.loader.core("own_fresh", "my-lamp")
        self.assertEqual(await self.fy.backend("test-my-lamp", "read", None), {"level": 50})
        self.assertTrue((self.folder("my-lamp") / "main.js").is_file())

    async def test_the_plugin_of_the_same_name_is_not_touched(self):
        await self.make("Lamp")
        self.loader.plugin("lamp")
        saved = self.fy.dirs("lamp").config
        saved.mkdir(parents=True)
        (saved / "settings.json").write_text('{"level": 11}')
        await self.window()
        await self.loader.core("own_start", "lamp")
        await self.fy.backend("test-lamp", "save", 70)
        await self.loader.core("own_fresh", "lamp")
        self.assertEqual((saved / "settings.json").read_text(), '{"level": 11}')
        reply = await self.loader.core("own_ready", {"id": "lamp", "keep": True})
        self.assertEqual(reply["code"], "taken")
        self.assertTrue(self.folder("lamp").is_dir())

    async def test_a_mistake_in_the_page_is_named_with_its_line(self):
        page = await self.window()
        await self.make()
        await self.loader.core("own_start", "my-lamp")
        fail = {
            "text": "Uncaught",
            "exception": {"description": "SyntaxError: Unexpected token ')'"},
            "url": "main.js",
            "lineNumber": 6,
        }
        self.fy.mark("test-my-lamp", "load", "SyntaxError: Unexpected token ')'", place=self.fy.page_place(fail))
        self.assertTrue(await H.settle(lambda: self.news(page)))
        said = self.news(page)[-1]
        self.assertEqual((said["file"], said["line"]), ("main.js", 7))

    async def test_a_mistake_in_the_program_is_named_with_its_line(self):
        page = await self.window()
        await self.make()
        code = "def call(method, arg):\n    if method == 'read':\n        return 1 / 0\n    return {}\n"
        self.write("my-lamp", "backend.py", code)
        await self.loader.core("own_start", "my-lamp")
        with self.assertRaises(Exception):
            await self.fy.backend("test-my-lamp", "read", None)
        self.assertTrue(await H.settle(lambda: self.news(page)))
        said = self.news(page)[-1]
        self.assertEqual((said["file"], said["line"]), ("backend.py", 3))
        self.assertIn("division by zero", said["msg"])
        log = await self.loader.core("own_log", "my-lamp")
        self.assertIn("ZeroDivisionError", log["text"])
        self.assertNotIn(str(self.loader.base), log["text"])

    async def test_a_program_that_cannot_be_read_is_named_with_its_line(self):
        page = await self.window()
        await self.make()
        self.write("my-lamp", "backend.py", "x = 1\ndef call(method, arg)\n    return {}\n")
        await self.loader.core("own_start", "my-lamp")
        with self.assertRaises(Exception):
            await self.fy.backend("test-my-lamp", "read", None)
        self.assertTrue(await H.settle(lambda: self.news(page)))
        said = self.news(page)[-1]
        self.assertEqual((said["file"], said["line"]), ("backend.py", 2))

    async def test_the_line_itself_can_be_shown_and_nothing_else_can_be_read(self):
        await self.make()
        self.write("my-lamp", "main.js", "one\n   two();  \n" + "x" * 300)
        (self.loader.plugins / HOME / "secret.txt").write_text("private")

        async def line(file, number, pid="my-lamp"):
            return await self.loader.core("own_line", {"id": pid, "file": file, "line": number})

        self.assertEqual(await line("main.js", 2), {"text": "two();"})
        self.assertEqual(len((await line("main.js", 3))["text"]), 90)
        for wrong in (("../secret.txt", 1), ("main.js", 9), ("main.js", 0), ("main.js", True), (None, 1)):
            self.assertEqual(await line(*wrong), {"text": ""}, wrong)
        self.assertEqual(await line("main.js", 1, "../TEST"), {"text": ""})

    async def test_a_damaged_plugin_json_says_where(self):
        await self.make()
        self.write("my-lamp", "plugin.json", '{\n  "id": "my-lamp",\n  "name": oops\n}\n')
        reply = await self.loader.core("own_start", "my-lamp")
        self.assertEqual((reply["file"], reply["line"]), ("plugin.json", 3))
        self.assertEqual([x["id"] for x in (await self.loader.core("own_list"))["plugins"]], ["my-lamp"])

    async def test_reload_when_saved(self):
        page = await self.window()
        await self.make()
        await self.loader.core("own_start", "my-lamp")
        self.assertEqual((await self.loader.core("own_watch", True))["on"], True)
        self.assertFalse(self.fy.dev_on())
        self.assertTrue(await H.settle(lambda: len(page.runs) == 1))
        self.write("my-lamp", "main.js", "Framey.register({render(){}}) // new")
        self.assertTrue(await H.settle(lambda: len(page.runs) == 2))
        self.assertTrue(any("// new" in x for x in page.exprs()))
        await self.loader.core("own_watch", False)
        self.write("my-lamp", "main.js", "Framey.register({render(){}}) // newer")
        await H.asyncio.sleep(0.8)
        self.assertEqual(len(page.runs), 2)

    async def test_watching_ends_with_the_plugin(self):
        await self.window()
        await self.make()
        await self.loader.core("own_start", "my-lamp")
        await self.loader.core("own_watch", True)
        watcher = self.fy.GUEST.watcher
        await self.loader.core("try_stop")
        self.assertEqual(watcher.active(), [])

    async def test_saving_never_starts_it_in_a_new_window(self):
        page = await self.window()
        await self.make()
        await self.loader.core("own_start", "my-lamp")
        await self.loader.core("own_watch", True)
        self.assertTrue(await H.settle(lambda: len(page.runs) == 1))
        self.fy.LIVE.pop("main")
        new = await self.window()
        self.write("my-lamp", "main.js", "Framey.register({render(){}}) // new")
        self.assertTrue(await H.settle(lambda: self.fy.GUEST is None))
        self.assertFalse(any("// new" in x for x in new.exprs()))

    async def test_one_without_its_api_line_is_still_no_plugin_of_the_first_framey(self):
        page = await self.window()
        await self.make()
        about = json.loads((self.folder("my-lamp") / "plugin.json").read_text())
        self.write("my-lamp", "plugin.json", json.dumps({"id": about["id"], "name": about["name"]}))
        await self.loader.core("own_start", "my-lamp")
        self.assertTrue(await H.settle(lambda: len(page.runs) == 1))
        self.assertTrue(any("sourceURL=main.js" in x for x in page.exprs()))
        self.assertFalse(any("Framey._run(" in x and "sourceURL=main.js" in x for x in page.exprs()))

    async def test_the_window_knows_whether_it_is_inside_steam(self):
        self.assertIs((await self.loader.core("own_list"))["inside"], True)
        self.fy.UI_SURFACE = "panel"
        self.assertIs((await self.loader.core("own_list"))["inside"], False)

    async def test_without_its_page_it_says_so_in_plain_words(self):
        await self.window()
        await self.make()
        (self.folder("my-lamp") / "main.js").unlink()
        for method, arg in (("own_start", "my-lamp"), ("own_ready", {"id": "my-lamp"})):
            reply = await self.loader.core(method, arg)
            self.assertEqual((reply["code"], reply["file"]), ("damaged", "main.js"), method)
            self.assertNotIn("Errno", reply["error"])
        self.assertTrue(self.folder("my-lamp").is_dir(), "it is still in the test room")

    async def test_a_made_up_id_does_nothing(self):
        self.loader.plugin("lamp")
        for wrong in ("../lamp", "lamp", "", None, 5, {"id": "../../lamp"}):
            for method in ("own_start", "own_fresh", "own_log", "own_ready", "own_remove"):
                arg = {"id": wrong} if method == "own_ready" else wrong
                self.assertEqual((await self.loader.core(method, arg))["code"], "gone", (method, wrong))
        self.assertTrue((self.loader.plugins / "lamp").is_dir())


class ReadyTests(OwnCase):
    async def ready(self, keep):
        await self.window()
        await self.make()
        await self.loader.core("own_start", "my-lamp")
        await self.fy.backend("test-my-lamp", "save", 70)
        reply = await self.loader.core("own_ready", {"id": "my-lamp", "keep": keep})
        self.assertEqual(reply, {"ok": True, "id": "my-lamp", "name": "My lamp"})
        self.assertFalse(self.folder("my-lamp").exists())
        self.assertEqual([x["id"] for x in await self.loader.core("list")], ["my-lamp"])
        self.assertIsNone(self.fy.GUEST)
        return await self.fy.backend("my-lamp", "read", None)

    async def test_ready_with_its_settings(self):
        self.assertEqual(await self.ready(True), {"level": 70})

    async def test_ready_with_fresh_settings(self):
        self.assertEqual(await self.ready(False), {"level": 50})
        self.assertFalse(self.fy.dirs("test-my-lamp").config.exists())

    async def test_removing_deletes_only_this_one(self):
        await self.make("Lamp")
        await self.make("Drum")
        self.assertEqual(await self.loader.core("own_remove", "lamp"), {"ok": True})
        self.assertEqual([p.name for p in (self.loader.plugins / HOME).iterdir()], ["drum"])


class GuideTests(OwnCase):
    async def test_it_opens_one_fixed_page_and_gives_its_address(self):
        asked = []

        async def browse(host, url):
            asked.append(url)
            return "steam"

        with mock.patch.object(self.fy.host.use("fy_report"), "browse", browse):
            reply = await self.loader.core("own_guide", {"url": "https://example.test/other"})
        self.assertEqual(asked, [fy_own.GUIDE])
        self.assertEqual(reply, {"address": fy_own.GUIDE, "opened": True, "in_steam": True})

    async def test_without_a_browser_the_address_is_still_there(self):
        with mock.patch.object(self.fy.host.use("fy_report"), "browse", mock.AsyncMock(return_value="browser_unavailable")):
            self.assertEqual(await self.loader.core("own_guide"), {"address": fy_own.GUIDE, "opened": False, "in_steam": False})
        self.fy.MODS["fy_report"] = None  # Missing or damaged.
        self.assertEqual(await self.loader.core("own_guide"), {"address": fy_own.GUIDE, "opened": False, "in_steam": False})

    def test_the_page_and_the_store_s_list_are_on_the_same_branch(self):
        self.assertEqual(fy_own.GUIDE.split("/")[6], fy_catalog.DEFAULT_URL.split("/")[5])


if __name__ == "__main__":
    unittest.main()
