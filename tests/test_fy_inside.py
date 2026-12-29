"""The two switches that look inside Steam's page: only in developer mode, and nothing is loaded for anybody else."""

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H  # noqa: F401  (closes the network and the real home first)
from test_fy_integration_update import Base


class Page:
    """A made-up Steam page that remembers what it was asked to run."""

    def __init__(self, value=None):
        self.ran, self.value = [], value if value is not None else {"valve": False, "react": False}

    async def evaluate(self, expression):
        self.ran.append(expression)
        return {"result": {"value": self.value}}


class InsideTests(Base):
    async def ready(self, dev=True, page=None):
        loader = await self.start()
        if dev:
            (loader.fy.CONF.parent / "developer").write_text("")
        self.page = page or Page()
        loader.fy.LIVE["main"] = self.page
        return loader

    async def test_without_developer_mode_nothing_reaches_the_page(self):
        loader = await self.ready(dev=False)
        for method, arg in (("inside_look", None), ("inside_set", {"valve": True})):
            self.assertEqual((await loader.core(method, arg))["code"], "dev_off")
        self.assertEqual(self.page.ran, [])

    async def test_nobody_else_loads_the_file(self):
        loader = await self.ready()
        self.assertNotIn("fy-inside.js", loader.fy.wanted_parts())
        self.assertNotIn("bIsValveEmail", loader.fy.main_code() + loader.fy.bar_code())

    async def test_looking_changes_nothing_and_a_switch_asks_for_exactly_that(self):
        loader = await self.ready()
        self.assertEqual(await loader.core("inside_look"), {"valve": False, "react": False})
        self.assertTrue(self.page.ran[0].endswith("({})"))
        await loader.core("inside_set", {"valve": True, "other": 1, "react": "yes"})
        self.assertTrue(self.page.ran[1].endswith("(%s)" % json.dumps({"valve": True})))

    async def test_what_the_page_cannot_do_is_said(self):
        loader = await self.ready(page=Page({"valve": False, "react": False, "missing": "Steam has no such setting now."}))
        self.assertEqual((await loader.core("inside_set", {"valve": True}))["error"], "Steam has no such setting now.")
        for odd in (Page([]), Page("x")):
            loader.fy.LIVE["main"] = odd
            self.assertIn("error", await loader.core("inside_look"))
        loader.fy.LIVE.pop("main")
        self.assertIn("Steam", (await loader.core("inside_look"))["error"])

    async def test_no_plugin_can_ask_for_it(self):
        loader = await self.ready()
        loader.plugin("lamp")
        token = loader.fy.new_tok("lamp")
        for asks in ({"t": token}, {"t": token, "plugin": "lamp"}, {}, {"t": "guess"}):
            for method in ("inside_look", "inside_set"):
                self.assertFalse(loader.fy.authorize({"method": method, "arg": {"valve": True}, **asks})[0])
