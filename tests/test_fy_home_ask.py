"""The questions about devices at home: what plugin.json asks for, the person's answer."""

import asyncio
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0]), str(HERE / "fixtures")]

import fy_devices
import fy_home_ask
from made_up_home import LAMP, ME, ROUTER, TV, Device, HomeNet


class DeclaredTests(unittest.TestCase):
    def test_what_a_plugin_may_ask_for(self):
        says = {
            "label": "your lamp",
            "why": "Turns it on and off",
            "port": 8123,
            "service": "_example._tcp",
        }
        self.assertEqual(
            fy_home_ask.declared({"home": {"lamp": says}}),
            {"lamp": {**says, "scheme": "http"}},
        )
        self.assertEqual(fy_home_ask.declared({"home": {"a": {"label": "x"}}})["a"]["port"], 80)
        self.assertEqual(
            fy_home_ask.declared({"home": {"a": {"label": "x", "scheme": "https"}}})["a"]["port"],
            443,
        )

    def test_what_is_not_as_it_should_be_is_left_out(self):
        good = {"label": "x"}
        for key, says in (
            ("Lamp", good),
            ("a b", good),
            ("a", {}),
            ("a", {"label": 5}),
            ("a", {"label": "x", "port": 0}),
            ("a", {"label": "x", "port": "80"}),
            ("a", {"label": "x", "scheme": "ftp"}),
            ("a", {"label": "x", "scheme": ["http"]}),
            ("a", {"label": "line\nbreak"}),
            ("a", "lamp"),
        ):
            self.assertEqual(fy_home_ask.declared({"home": {key: says}}), {}, (key, says))
        for meta in ({}, {"home": []}, {"home": "lamp"}, None):
            self.assertEqual(fy_home_ask.declared(meta), {})
        self.assertEqual(len(fy_home_ask.declared({"home": dict.fromkeys("abcd", good)})), 3)


class QuestionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file, self.net, self.lines = pathlib.Path(folder.name, "settings.json"), HomeNet(), []
        self.meta = {
            "name": "Lamp Switch",
            "home": {
                "lamp": {"label": "your lamp", "why": "Turns it on"},
                "tv": {"label": "your TV"},
            },
        }
        self.host = types.SimpleNamespace(
            CONF=self.file,
            PLUGINS=self.file.parent,
            log=lambda *words: self.lines.append(" ".join(map(str, words))),
            manifest=lambda path: {**self.meta, "id": path.name} if path.name == "switch" else None,
            enabled=lambda pid: pid == "switch",
            ok_id=lambda pid: isinstance(pid, str),
        )
        self.host.home_devices = fy_devices.Devices(
            self.file.parent / "home-devices.json",
            self.net,
            self.net.lookup,
            self.net.secure,
            self.host.log,
        )

    async def call(self, method, **arg):
        return await fy_home_ask.METHODS[method](self.host, {"id": "switch", "key": "lamp", **arg})

    async def test_from_the_question_to_taking_back(self):
        asked = await self.call("home_ask")
        self.assertEqual(
            asked,
            {
                "plugin": "Lamp Switch",
                "label": "your lamp",
                "why": "Turns it on",
                "state": "not_allowed",
                "name": "",
                "begins": "192.168.1.",
            },
        )
        seen = await self.call("home_look", at=LAMP, name="Living room lamp")
        ticket = seen.pop("ticket")
        self.assertEqual(
            seen,
            {
                "name": "Living room lamp",
                "address": LAMP,
                "port": 80,
                "encrypted": False,
                "own_certificate": False,
                "router": False,
                "sure": True,
            },
        )
        self.assertEqual((await self.call("home_ask"))["state"], "not_allowed", "a look is no yes")
        self.assertEqual(
            await self.call("home_answer", ticket=ticket), {"ok": True, "name": "Living room lamp"}
        )
        self.assertEqual(await self.call("home_state", pid="switch"), {"state": "ready"})
        listed = await self.call("home_list")
        self.assertEqual(
            listed,
            {
                "devices": [
                    {
                        "key": "lamp",
                        "name": "Living room lamp",
                        "address": LAMP,
                        "label": "your lamp",
                    }
                ]
            },
        )
        self.assertEqual(await self.call("home_forget"), {"ok": True})
        self.assertEqual(await self.call("home_state", pid="switch"), {"state": "not_allowed"})

    async def test_an_answer_counts_once_and_only_for_its_question(self):
        ticket = (await self.call("home_look", at=LAMP))["ticket"]
        for wrong in (
            {"ticket": "made-up"},
            {},
            {"ticket": ticket, "key": "tv"},
            {"ticket": ticket, "id": "film"},
        ):
            reply = await self.call("home_answer", **wrong)
            self.assertIn("error", reply)
        self.assertEqual(self.host.home_devices.listed("switch"), [])
        ticket = (await self.call("home_look", at=LAMP))["ticket"]
        self.assertTrue((await self.call("home_answer", ticket=ticket))["ok"])
        self.assertEqual((await self.call("home_answer", ticket=ticket))["code"], "home_old")

    async def test_an_old_question_and_a_newer_one(self):
        first = (await self.call("home_look", at=LAMP))["ticket"]
        second = (await self.call("home_look", at=TV))["ticket"]
        self.assertEqual((await self.call("home_answer", ticket=first))["code"], "home_old")
        with mock.patch.object(fy_home_ask.time, "monotonic", return_value=time.monotonic() + 3600):
            self.assertEqual((await self.call("home_answer", ticket=second))["code"], "home_old")

    async def test_the_router_needs_the_stricter_question(self):
        seen = await self.call("home_look", at=ROUTER)
        self.assertTrue(seen["router"])
        self.assertEqual(
            (await self.call("home_answer", ticket=seen["ticket"]))["code"], "home_router"
        )
        seen = await self.call("home_look", at=ROUTER)
        self.assertTrue((await self.call("home_answer", ticket=seen["ticket"], strict=True))["ok"])

    async def test_typed_with_a_port(self):
        self.assertEqual((await self.call("home_look", at=LAMP + ":8123"))["port"], 8123)
        for wrong in (
            LAMP + ":",
            LAMP + ":x",
            LAMP + ":0",
            LAMP + ":99999",
            LAMP + ":80:80",
            "",
            None,
            5,
        ):
            self.assertEqual(
                (await self.call("home_look", at=wrong)).get("code"), "home_closed", wrong
            )

    async def test_a_found_name_that_leads_nowhere_falls_back_to_its_address(self):
        seen = await self.call("home_look", at="lamp.local", address=LAMP)
        self.assertEqual(seen["address"], LAMP)
        self.net.names["lamp.local"] = [LAMP]
        seen = await self.call("home_look", at="lamp.local", address=LAMP)
        await self.call("home_answer", ticket=seen["ticket"])
        self.assertIn("lamp.local", self.file.with_name("home-devices.json").read_text())

    async def test_a_name_that_leads_elsewhere_than_the_line_that_was_pressed(self):
        """Any device can announce any name. The line showed the lamp's address, so that is what is meant."""
        self.net.names["lamp.local"] = [TV]
        seen = await self.call("home_look", at="lamp.local", address=LAMP, name="Living room lamp")
        self.assertEqual(seen["address"], LAMP)
        await self.call("home_answer", ticket=seen["ticket"])
        saved = self.file.with_name("home-devices.json").read_text()
        self.assertNotIn("lamp.local", saved)
        self.assertIn(LAMP, saved)

    async def test_an_older_look_that_ends_last_leaves_the_newer_question(self):
        look, held = self.host.home_devices.look, threading.Event()

        def slow(scheme, host, port, left):
            if host == TV:
                held.wait(5)
            return look(scheme, host, port, left)

        with mock.patch.object(self.host.home_devices, "look", slow):
            older = asyncio.create_task(self.call("home_look", at=TV))
            await asyncio.sleep(0.05)
            newer = await self.call("home_look", at=LAMP)
            held.set()
            self.assertEqual((await older)["code"], "home_old")
        self.assertTrue((await self.call("home_answer", ticket=newer["ticket"]))["ok"])

    async def test_a_silent_router_leads_to_the_stricter_question(self):
        self.net.heard.clear()
        self.net.silent.add(ROUTER)
        seen = await self.call("home_look", at=LAMP)
        self.assertIs(seen["router"], False)
        self.assertIs(seen["sure"], False)

    async def test_the_state_of_what_the_plugin_no_longer_asks_for(self):
        seen = await self.call("home_look", at=LAMP)
        await self.call("home_answer", ticket=seen["ticket"])
        self.meta["home"] = {"tv": {"label": "your TV"}}
        self.assertEqual(await self.call("home_state", pid="switch"), {"state": "not_allowed"})
        for key in (None, [], {}, 5):
            self.assertEqual(
                await self.call("home_state", pid="switch", key=key), {"state": "not_allowed"}
            )

    async def test_refusals_are_said_and_leave_no_question(self):
        for at, code in (
            (ME, "home_closed"),
            ("127.0.0.1", "home_closed"),
            ("192.168.1.99", "home_unreachable"),
        ):
            reply = await self.call("home_look", at=at)
            self.assertEqual(reply["code"], code)
            self.assertNotIn("ticket", reply)

    async def test_the_same_device_keeps_its_other_networks_another_one_does_not(self):
        async def choose(at):
            seen = await self.call("home_look", at=at)
            self.assertTrue((await self.call("home_answer", ticket=seen["ticket"]))["ok"])

        await choose(LAMP)
        self.net.id = "home-2"
        await choose(LAMP)
        self.net.id = "home-1"
        self.assertEqual((await self.call("home_state", pid="switch"))["state"], "ready")
        self.net.id = "home-2"
        await choose(TV)
        self.net.id = "home-1"
        self.assertEqual((await self.call("home_state", pid="switch"))["state"], "away")

    async def test_a_new_certificate_is_trusted_by_choosing_the_device_again(self):
        self.meta["home"]["lamp"].update(scheme="https", port=443)
        lamp = self.net.devices[LAMP]
        for certificate in (b"one", b"another"):
            lamp.certificate = certificate
            seen = await self.call("home_look", at=LAMP)
            self.assertTrue(seen["encrypted"] and seen["own_certificate"])
            self.assertTrue((await self.call("home_answer", ticket=seen["ticket"]))["ok"])

    async def test_a_plugin_that_is_off_gone_or_asks_for_nothing(self):
        for arg in ({"id": "film"}, {"id": None}, {"key": "other"}, {"key": None}):
            for method in ("home_ask", "home_search", "home_look"):
                self.assertEqual(
                    (await self.call(method, at=LAMP, **arg)).get("code"),
                    "home_not_asked",
                    (method, arg),
                )

    async def test_nothing_private_is_logged_and_the_plugin_learns_only_the_state(self):
        seen = await self.call("home_look", at=LAMP, name="Living room lamp")
        await self.call("home_answer", ticket=seen["ticket"])
        self.net.devices[LAMP] = Device("02:00:00:00:00:99")
        self.assertEqual(self.lines, [])
        self.assertEqual(set(await self.call("home_state", pid="switch")), {"state"})


if __name__ == "__main__":
    unittest.main()
