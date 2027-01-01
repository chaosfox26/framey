"""Framey's real service around Steam's windows: the card of a plugin made for Framey asks its question and takes the answer
back, and a request to localhost:8080/json gets Framey's own list. Nothing here is a real plugin or a real Steam."""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import test_decky_question as asking  # noqa: E402
import fy_large  # noqa: E402
import fy_net  # noqa: E402
import fy_rooms  # noqa: E402

LIST = "http://localhost:8080/json"
CODE = {"tab": "main", "wait": True, "code": "1"}


class Card(asking.Service):
    async def row(self):
        return next(it for it in await self.fy.core("list", None) if it["id"] == "lamp")

    async def test_the_card_of_a_plugin_made_for_framey_asks_and_takes_it_back(self):
        folder = self.loader.plugin("lamp", {"name": "Lamp", "steam": "steam.js"})
        (folder / "steam.js").write_text("Framey.register({ start() {} });")
        await fy_rooms.rooms(self.fy.host).scripts.ask("lamp", CODE)
        self.assertEqual((await self.row())["scripts"]["state"], "asked")
        ask = (await self.fy.core("decky_scripts", {"id": "lamp"}))["ask"]
        self.assertIn("Lamp", str(ask))
        with mock.patch.object(self.fy, "reload") as loads:
            yes = {"id": "lamp", "answer": ask["answer"]}
            self.assertEqual(await self.fy.core("decky_scripts", yes), {"ok": True})
            loads.assert_called_once()
        self.assertEqual((await self.row())["scripts"]["state"], "yes")
        no = {"id": "lamp", "answer": False}
        self.assertEqual(await self.fy.core("decky_scripts", no), {"ok": True})
        self.assertEqual((await self.row())["scripts"]["state"], "no")
        self.assertIn("error", await self.fy.core("decky_scripts", {"id": "nobody"}))


class Door(unittest.IsolatedAsyncioTestCase):
    def host(self, *missing):
        async def tabs():
            return []

        def use(name):
            if name in missing:
                return None
            __import__(name)
            return sys.modules[name]

        return types.SimpleNamespace(
            use=use,
            tabs=tabs,
            settings=dict,
            decky_managed=lambda meta: True,
            manifest=lambda folder: {},
            plugin_dir=lambda pid: Path("/made-up") / pid,
            PLUGINS=Path("/made-up"),
            DATA=Path("/made-up"),
            CONF=Path("/made-up"),
            CACHE=Path("/made-up"),
        )

    async def test_every_way_of_asking_gets_framey_s_own_list(self):
        host = self.host()
        for way in (fy_net.way(host, "a", LIST), fy_large.way(host, "a", LIST)):
            self.assertEqual(type(way).__module__, "inside_steam.window_list")
            said = await fy_net.fetch_plugin("a", LIST, way=way)
            self.assertEqual((said["status"], said["text"]), (200, "[]"))

    async def test_without_that_part_the_address_is_refused_as_before(self):
        host = self.host("inside_steam.window_list")
        self.assertIsNone(fy_net.way(host, "a", LIST))
        with self.assertRaises(fy_net.NetError):
            await fy_net.fetch_plugin("a", LIST, allow_http=True, way=None)

    async def test_no_other_address_asks_for_that_part(self):
        self.assertIsNone(fy_net.way(types.SimpleNamespace(), "a", "https://example.com/json"))


if __name__ == "__main__":
    unittest.main()
