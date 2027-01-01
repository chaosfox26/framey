"""Steam's pages for the browser of a computer, inside the whole Framey: loaded when asked for, and gone with it."""

import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H  # noqa: F401  (closes the network and the real home first)
from test_fy_integration_update import Base
from test_fy_inspector import Home


class JoinedTests(Base):
    async def ready(self, dev=True):
        loader = await self.start()
        if dev:
            (loader.fy.CONF.parent / "developer").write_text("")
        return loader

    async def turned_on(self):
        loader = await self.ready()
        await loader.core("inspect_look")
        self.part, host = loader.fy.MODS["fy_inspector"], loader.fy.host
        self.part._KNOWN[host] = self.part.Inspector(host, Home())
        self.assertTrue((await loader.core("inspect_set", {"on": True}))["on"])
        return loader

    async def test_nobody_else_loads_the_file(self):
        loader = await self.ready()
        self.assertIs((await loader.core("dev_status"))["inspector"], False)
        self.assertNotIn("fy_inspector", loader.fy.MODS)

    async def test_without_developer_mode_it_stays_shut(self):
        loader = await self.ready(dev=False)
        for method, arg in (("inspect_look", None), ("inspect_set", {"on": True})):
            self.assertEqual((await loader.core(method, arg))["code"], "dev_off")

    async def test_developer_mode_off_ends_it(self):
        loader = await self.turned_on()
        self.assertIs((await loader.core("dev_status"))["inspector"], True)
        await loader.core("dev_mode", False)
        self.assertIsNone(self.part._KNOWN[loader.fy.host]._door)

    async def test_it_ends_with_framey(self):
        loader = await self.turned_on()
        await loader.fy.down()
        self.assertIsNone(self.part._KNOWN[loader.fy.host]._door)


if __name__ == "__main__":
    unittest.main()
