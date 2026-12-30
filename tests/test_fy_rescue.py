"""The repair card: Framey says in Steam what is broken, and its buttons put it right."""

import asyncio
import base64
import hashlib
import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from fresh_fixture import NEXT, SMOKE_OK, FreshCase


class FakeSteam:
    """A local stand-in for Steam's page port: one page list and one page."""

    def __init__(self):
        self.shown, self.page = [], None
        self.arrived = asyncio.Event()

    async def open(self):
        self.server = await asyncio.start_server(self.serve, "127.0.0.1", 0)
        self.address = self.server.sockets[0].getsockname()[:2]

    async def serve(self, reader, writer):
        head = (await reader.readuntil(b"\r\n\r\n")).decode()
        if head.startswith("GET /json "):
            url = "https://steamloopback.host/x?vrOverlayKey=valve.steam.gamepadui.main"
            body = json.dumps(
                [{"url": url, "webSocketDebuggerUrl": "ws://127.0.0.1/devtools/page/1"}]
            ).encode()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            await writer.drain()
            writer.close()
            return
        key = next(x.split(": ")[1] for x in head.split("\r\n") if x.startswith("Sec-WebSocket-K"))
        accept = hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
        writer.write(
            b"HTTP/1.1 101 Switching Protocols\r\nSec-WebSocket-Accept: "
            + base64.b64encode(accept)
            + b"\r\n\r\n"
        )
        self.page = writer
        try:
            while True:
                _, size = await reader.readexactly(2)
                size &= 127
                if size == 126:
                    size = int.from_bytes(await reader.readexactly(2), "big")
                mask = await reader.readexactly(4)
                data = await reader.readexactly(size)
                call = json.loads(bytes(b ^ mask[i & 3] for i, b in enumerate(data)))
                if call["method"] == "Runtime.evaluate":
                    self.shown.append(
                        json.loads(call["params"]["expression"].rsplit("})(")[-1][:-1])
                    )
                    self.arrived.set()
                self.send({"id": call["id"], "result": {}})
        except asyncio.IncompleteReadError:
            pass

    def send(self, message):
        data = json.dumps(message).encode()
        self.page.write(b"\x81\x7e" + len(data).to_bytes(2, "big") + data)

    def press(self, method, token, arg=None):
        payload = {"plugin": "_core", "method": method, "arg": arg, "t": token, "id": 1}
        self.send(
            {
                "method": "Runtime.bindingCalled",
                "params": {"name": "fyCall", "payload": json.dumps(payload)},
            }
        )


class CardTests(FreshCase):
    async def open_with(self, broken, settings=None):
        loader, finish = self.start_fresh(broken)
        self.addAsyncCleanup(finish)
        steam = FakeSteam()
        await steam.open()
        self.addCleanup(steam.server.close)
        loader.fy.CDP = steam.address
        if settings:
            loader.fy.CONF.parent.mkdir(parents=True, exist_ok=True)
            (loader.fy.CONF.parent / "loader.json").write_text(settings)
        task = await self.running(loader.fy)
        self.addAsyncCleanup(self.end, task)
        await asyncio.wait_for(steam.arrived.wait(), 5)
        return loader, steam, task

    async def test_the_card_names_the_damage_and_its_repair_button_replaces_framey(self):
        for broken in ("fy_cdp.py", "fy_session.py", "fy_config.py"):
            with self.subTest(broken=broken):
                loader, steam, task = await self.open_with(broken)
                self.assertIn(broken[:-3], steam.shown[0]["problem"])
                self.assertFalse(steam.shown[0]["previous"])
                with mock.patch("subprocess.run", return_value=SMOKE_OK):
                    steam.press("loader_update", steam.shown[0]["token"])
                    await asyncio.wait_for(asyncio.shield(task), 10)
                self.assertEqual((loader.root / ".version").read_text(), NEXT)

    async def test_the_card_offers_1_0_1_and_its_button_brings_it_back(self):
        loader, steam, task = await self.open_with("fy_session.py")
        self.assertEqual(steam.shown[0]["first"], "1.0.1")
        with mock.patch.object(loader.fy, "sync_disk", mock.AsyncMock()):
            steam.press("loader_first", steam.shown[0]["token"])
            await asyncio.wait_for(asyncio.shield(task), 10)
        self.assertFalse((loader.root / "core-files.txt").exists())
        self.assertTrue((loader.plugins / "sample").exists())

    async def test_a_page_without_the_cards_token_cannot_press_its_buttons(self):
        loader, steam, task = await self.open_with("fy_session.py")
        steam.press("loader_update", "0" * 32)
        steam.press("uninstall", steam.shown[0]["token"], {"id": "sample"})
        await asyncio.sleep(0.3)
        self.assertFalse(task.done())
        self.assertEqual(loader.net.calls, [])
        self.assertTrue((loader.plugins / "sample").exists())

    async def test_the_card_reads_which_presses_count_without_the_part_that_reads_settings(self):
        for text, want in (
            ('{"trusted_input": "require"}', "require"),
            ('{"trusted_input": "off"}', "off"),
            ('{"trusted_input": "maybe"}', "auto"),
            ('["off"]', "auto"),
            ('{"trusted_input": "off",}', "auto"),
            (None, "auto"),
        ):
            with self.subTest(text):
                loader, steam, task = await self.open_with("fy_config.py", text)
                self.assertEqual(steam.shown[0]["trusted"], want)
                self.assertNotIn(steam.shown[0]["token"], steam.shown[0]["mark"])

    async def test_a_failed_repair_is_explained_on_the_card(self):
        loader, steam, task = await self.open_with("fy_session.py")
        loader.net.routes.clear()
        steam.press("loader_update", steam.shown[0]["token"])
        self.assertTrue(await H.settle(lambda: any("status" in s for s in steam.shown), 5))
        self.assertIn("not found on GitHub", steam.shown[-1]["status"])
        self.assertFalse(task.done())

    async def test_another_users_program_on_the_port_never_sees_the_card(self):
        loader, finish = self.start_fresh(None)
        self.addAsyncCleanup(finish)
        steam = FakeSteam()
        await steam.open()
        self.addCleanup(steam.server.close)
        with mock.patch("os.getuid", return_value=1):
            with self.assertRaisesRegex(OSError, "not owned by this user"):
                await loader.fy.use("fy_rescue").Steam.connect(steam.address)


class RefusingPage(H.Page):
    """A page whose panel script does not parse, as with one damaged fy-*.js."""

    async def send(self, obj):
        if obj["params"].get("expression", "").startswith("(function(__fyt){"):
            self.sent.append(obj)
            error = {"text": "Uncaught", "exception": {"description": "SyntaxError: fixture"}}
            self.q.put_nowait(
                json.dumps({"id": obj["id"], "result": {"result": {}, "exceptionDetails": error}})
            )
            return
        await super().send(obj)


class PanelScriptTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)

    def cards(self, page):
        return [e for e in page.exprs() if "Framey needs a repair" in e]

    async def attach(self, page, name="main"):
        page, task = await H.attach(self.loader, name, page)
        self.addCleanup(task.cancel)
        return page

    async def test_a_panel_that_does_not_parse_offers_a_repair_that_works(self):
        page = await self.attach(RefusingPage())
        self.assertTrue(await H.settle(lambda: self.cards(page)))
        self.assertIn("SyntaxError: fixture", self.cards(page)[0])
        key = self.loader.fy.CARD_TOKEN
        self.assertIn(key, self.cards(page)[0])
        self.assertNotIn(self.loader.fy.CORE_TOK, self.cards(page)[0])
        page.bind(id=1, gen="rescue", plugin="_core", method="loader_update", t=key)
        self.assertTrue(await H.settle(lambda: "not found on GitHub" in self.cards(page)[-1]))

    def options(self, script):
        return json.loads(script[script.rindex("})({") + 3 : -1])

    async def test_the_card_speaks_the_chosen_language_and_english_when_that_part_is_broken(self):
        fy, card = self.loader.fy, self.loader.fy.use("fy_rescue")
        words = json.loads((self.loader.root / "words/de.json").read_text())["said"]
        texts = card.SAYS.findall(card.source(fy.host))
        self.assertGreater(len(texts), 20)
        self.assertEqual([t for t in texts if t not in words], [])
        lost = card.problem(["fy_made_up", "fy_other"])
        steam = {"title": "Steam ran into an error", "name": "Later", "done": "", "over": False}
        english = self.options(card.show(fy.host, lost, "key", steam=steam))
        self.assertNotIn("words", english)
        self.assertEqual((english["problem"], english["steam"]), (lost, steam))
        await self.loader.core("prefs_set", {"lang": "de"})
        german = self.options(card.show(fy.host, lost, "key", steam=steam))
        self.assertIn("beschädigt ist: fy_made_up, fy_other.", german["problem"])
        self.assertEqual(german["words"]["Repair Framey"], "Framey reparieren")
        self.assertEqual(german["steam"], {**steam, "title": "Steam hat einen Fehler"})
        self.assertNotEqual(german["mark"], english["mark"], "another language is drawn anew")
        self.assertEqual(self.options(card.draw(fy.host, "Nothing was changed.")), {"status": "Nichts wurde geändert."})
        for broken in (OSError("made-up"), AttributeError("spoken_all")):
            with mock.patch.object(fy, "spoken_all", side_effect=broken):
                still = self.options(card.show(fy.host, lost, "key", steam=steam))
                self.assertEqual(still, english)

    async def test_each_reason_on_the_card_has_german_words(self):
        fy, error = self.loader.fy, self.loader.fy.use("fy_steam_error")
        session, startup = fy.use("fy_session"), fy.use("fy_startup")
        await self.loader.core("prefs_set", {"lang": "de"})
        for text in (
            fy.use("fy_rescue").partly(["fy_store"]),
            session.NO_BAR,
            session.LEFT_OUT % "fy-news.js, fy-home.js",
            "Its window could not load: fy-home.js is missing or damaged. SyntaxError: x.",
            startup.words(["fy-news.js"]),
            "Framey could not repair itself when it started: OSError: x.",
            "Framey could not start completely: OSError: x.",
            fy.use("fy_doubt").TEXT,
            error.ONLY % "Night Clock",
            error.CHANGED % "Night Clock",
            error.SEVERAL % "Night Clock, Lamp and 2 more",
            error.STILL,
            error.NO_ANSWER,
            "Night Clock is removed, and Steam's error is gone.",
            "Night Clock is off, but Steam's error is still there.",
            "Night Clock is off. Press Refresh in Steam to see whether that helped.",
        ):
            with self.subTest(text):
                said = fy.spoken(text)
                self.assertNotRegex(said, r"\b(is|not|the|and|its|Steam to)\b")
                for name in ("Night Clock", "fy-news.js", "fy-home.js"):
                    self.assertEqual(name in said, name in text)

    async def test_the_cards_key_ends_when_the_card_goes(self):
        page = await self.attach(RefusingPage())
        self.assertTrue(await H.settle(lambda: self.cards(page)))
        key = self.loader.fy.CARD_TOKEN
        await self.loader.fy.show_card(None)
        self.loader.net.calls.clear()
        for method in ("loader_update", "loader_roll"):
            page.bind(id=1, gen="rescue", plugin="_core", method=method, t=key)
        await asyncio.sleep(0.3)
        self.assertEqual(self.loader.net.calls, [])

    async def test_a_healthy_panel_shows_no_card(self):
        page = await self.attach(H.Page())
        self.assertTrue(await H.settle(lambda: self.loader.fy.LIVE["main"].core))
        await asyncio.sleep(0.1)
        self.assertEqual(self.cards(page), [])

    async def test_a_window_that_cannot_reach_its_updates_offers_the_repair_itself(self):
        page = await self.attach(H.Page())
        self.assertTrue(await H.settle(lambda: self.loader.fy.LIVE["main"].core))
        for part, method in (("fy_state", "state_get"), ("fy_updates", "loader_check")):
            with self.subTest(part=part):
                self.loader.fy.MODS[part] = None
                page.bind(id=1, gen="g", plugin="_core", method=method)
                self.assertTrue(await H.settle(lambda: self.cards(page)))
                self.assertIn(part, self.cards(page)[-1])
                page.sent.clear()

    async def test_a_bar_button_that_never_appears_is_reported_on_the_main_page(self):
        session = self.loader.fy.use("fy_session")
        real = session.asyncio

        class Quick:
            def __getattr__(self, name):
                return getattr(asyncio, name)

            async def sleep(self, seconds):
                await asyncio.sleep(0.02 if seconds == 5 else seconds)

        session.asyncio = Quick()
        self.addCleanup(setattr, session, "asyncio", real)
        main = H.Page()
        await self.attach(main)
        main.probe = "object"
        await self.attach(H.Page(), "bar")
        self.assertTrue(await H.settle(lambda: self.cards(main)))
        self.assertIn("Steam's bar", self.cards(main)[0])


if __name__ == "__main__":
    unittest.main()
