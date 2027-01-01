"""The files of the newer controls: sent to Framey's own page when it asks, and only those."""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures" / "j"))
import jharness as H


def functions(page):
    return [
        o["params"]["functionDeclaration"]
        for o in page.sent
        if o.get("method") == "Runtime.callFunctionOn"
    ]


class ControlFileTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.page, task = await H.attach(self.loader, "main")
        self.addCleanup(task.cancel)

    async def ask(self, arg):
        before = len(functions(self.page))
        self.assertEqual(await self.loader.core("asset", arg), {"ok": True}, arg)
        return functions(self.page)[before:]

    async def test_each_family_reaches_the_page_when_it_is_asked_for(self):
        start = self.fy.main_code()[0][0]
        for name in self.fy.FAMILIES:
            source = (H.REPO / f"fy-ui-{name}.js").read_text()
            self.assertNotIn(source, start, "loaded only when asked for")
            sent = await self.ask({"name": name})
            self.assertEqual(len(sent), 1)
            self.assertIn(source, sent[0])

    async def test_every_other_part_comes_only_when_it_is_asked_for_and_under_a_name_of_its_own(self):
        import fy_frontend

        self.assertEqual(set(fy_frontend.PARTS) & set(self.fy.FAMILIES), set())
        for name, files in fy_frontend.PARTS.items():
            sent = await self.ask({"name": name})
            self.assertEqual(len(sent), 1, name)
            for file in files:
                source = (H.REPO / file).read_text()
                self.assertNotIn(source, self.fy.main_code()[0][0])
                self.assertIn(source, sent[0])

    async def test_what_the_pages_ask_for_is_there(self):
        """The name "choose" once stood for a control and for the page with files, so that page never came."""
        import fy_frontend

        asked = set()
        for file in H.REPO.glob("*.js"):
            asked |= set(re.findall(r'"asset", \{ name: "(\w+)" \}', file.read_text()))
        self.assertEqual(asked, set(fy_frontend.PARTS))

    async def test_the_key_of_the_window_is_not_in_what_is_sent(self):
        for name in self.fy.FAMILIES:
            self.assertNotIn(self.fy.CORE_TOK, "".join(await self.ask({"name": name})))
        for message in self.page.sent:
            if message.get("method") == "Runtime.callFunctionOn":
                self.assertNotIn(self.fy.CORE_TOK, json.dumps(message))

    async def test_nothing_else_can_be_asked_for(self):
        for arg in (
            {"name": "picker"},
            {"name": "../inject"},
            {"name": ["layer"]},
            {"name": None},
            {},
            None,
            "layer",
            5,
        ):
            self.assertEqual(await self.ask(arg), [], arg)

    async def test_a_name_that_is_not_in_the_list_is_not_even_looked_for(self):
        (self.fy.ROOT / "fy-ui-stranger.js").write_text("window.stranger = 1")
        self.assertEqual(await self.ask({"name": "stranger"}), [])

    async def test_a_plugin_that_replaced_something_of_the_page_gets_nothing(self):
        """Called with the private object, a function a plugin has put in place would have it."""
        import fy_frontend

        self.assertNotIn("Object.", fy_frontend.FAMILY)

    async def test_a_missing_file_still_gets_an_answer(self):
        (self.fy.ROOT / "fy-ui-layer.js").unlink()
        self.assertEqual(await self.ask({"name": "layer"}), [])

    async def test_page_service_and_folder_know_the_same_families(self):
        page = (H.REPO / "fy-ui.js").read_text()
        table = re.search(r"const NEWER = \{(.*?)\n\t\};", page, re.S).group(1)
        needed = {"base"} | {x for row in re.findall(r': "(.*?)"', table) for x in row.split()}
        # What an older control fetches for one of its options, such as the marks of a slider.
        for row in re.findall(r"\[([^\]]*)\]\.map\(fetchFamily\)", page):
            needed |= set(re.findall(r'"(\w+)"', row))
        self.assertEqual(needed, set(self.fy.FAMILIES))
        self.assertEqual({p.stem[6:] for p in H.REPO.glob("fy-ui-*.js")}, needed)
        self.assertLessEqual({f"fy-ui-{x}.js" for x in needed}, set(self.fy.MANIFEST))


if __name__ == "__main__":
    unittest.main()
