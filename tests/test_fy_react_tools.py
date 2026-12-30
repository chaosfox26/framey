"""React's own tools, from a program on the maker's computer: one loading of Steam's page with them, and always a way back."""

import asyncio
import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import guard  # noqa: F401  (closes the network and the real home first)

import fy_react_tools as tools

SHARED = {"id": "SHARED", "type": "page", "title": "SharedJSContext", "url": "https://steamloopback.host/routes/"}
MAIN = {"id": "MAIN", "type": "page", "title": "Steam", "url": "https://steamloopback.host/routes/?vrOverlayKey=valve.steam.gamepadui.main"}
TOOL = "ReactDevToolsBackend.connectToDevTools({port: 8097})"


class Program:
    """The program on the maker's computer, at this end of the SSH line."""

    def __init__(self, body=TOOL, status="200 OK"):
        self.body, self.status, self.asked = body.encode(), status, []

    async def answer(self, reader, writer):
        self.asked.append(await reader.readuntil(b"\r\n\r\n"))
        writer.write(("HTTP/1.1 %s\r\nConnection: close\r\n\r\n" % self.status).encode() + self.body)
        await writer.drain()
        writer.close()

    async def __aenter__(self):
        self.server = await asyncio.start_server(self.answer, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *error):
        self.server.close()


class Steam:
    """Steam's shared page. `comes_back`: does it show its window again after a reload that has the tool in it?"""

    def __init__(self, comes_back=True, freezes=False):
        self.comes_back, self.freezes, self.heard, self.links = comes_back, freezes, [], []
        self.kept, self.inside, self.up = {}, False, True

    async def tabs(self):
        return [SHARED, MAIN] if self.up else [SHARED]

    async def open(self, url):
        self.links.append(Link(self, url))
        return self.links[-1]

    def do(self, method, params):
        self.heard.append(method)
        if method == "Page.addScriptToEvaluateOnNewDocument":
            self.kept["1"] = params["source"]
            return {"identifier": "1"}
        if method == "Page.removeScriptToEvaluateOnNewDocument":
            self.kept.pop(params["identifier"])
        if method == "Page.reload":
            self.inside = bool(self.kept)
            self.up = self.comes_back or not self.inside
        if method == "Runtime.evaluate":
            if params["expression"] == tools.END:
                self.inside = False
            return {"result": {"value": self.inside}}
        return {}


class Link:
    def __init__(self, steam, url):
        self.steam, self.url, self.closed, self.replies = steam, url, False, []

    async def send(self, message):
        self.replies.append({"method": "Page.frameNavigated"})
        self.replies.append({"id": message["id"], "result": self.steam.do(message["method"], message.get("params", {}))})

    async def recv(self):
        if self.steam.freezes and "Page.reload" in self.steam.heard:
            await asyncio.sleep(3600)
        return json.dumps(self.replies.pop(0)) if self.replies else None

    def close(self):
        self.closed = True
        self.steam.kept.clear()  # What a link asked for ends with it.


class Host:
    def __init__(self, steam):
        self.WS, self.tabs, self.lines, self.told = steam, steam.tabs, [], []

    def cdp_owner_ok(self):
        return True

    def js(self, name):
        return (HERE.parent / name).read_text()

    def use(self, name):
        return mock.Mock(ended=lambda host, why: self.told.append(why)) if name == "fy_way_out" else None

    def log(self, *words):
        self.lines.append(" ".join(map(str, words)))


class ToolsCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for name, value in (("COMES_BACK", 0.3), ("LOOKS_EVERY", 0.01), ("ANSWERS", 0.2)):
            change = mock.patch.object(tools, name, value)
            change.start()
            self.addCleanup(change.stop)

    async def turn_on(self, steam, program):
        self.host = Host(steam)
        with mock.patch.object(tools, "PORT", program.port):
            return await tools.turn_on(self.host)

    async def test_steams_page_loads_once_with_the_tool_and_never_again(self):
        steam = Steam()
        async with Program() as program:
            self.assertIsNone(await self.turn_on(steam, program))
        self.assertEqual(steam.heard.count("Page.reload"), 1)
        self.assertTrue(await tools.is_on(self.host))
        self.assertTrue(all(link.closed for link in steam.links))
        self.assertEqual(steam.kept, {}, "the next loading of Steam's page must not get it")
        steam.do("Page.reload", {})
        self.assertFalse(await tools.is_on(self.host))

    async def test_the_reload_is_held_against_no_plugin(self):
        async with Program() as program:
            await self.turn_on(Steam(), program)
        self.assertEqual(self.host.told, ["stopped"])

    async def test_when_steam_does_not_come_back_it_loads_again_without_the_tool(self):
        steam = Steam(comes_back=False)
        async with Program() as program:
            self.assertEqual(await self.turn_on(steam, program), tools.TOOK_OUT)
        self.assertIn(tools.TOOK_OUT, " ".join(self.host.lines))
        self.assertEqual(tools.unsaid(self.host), tools.TOOK_OUT, "Framey's window closed with Steam's")
        self.assertEqual(tools.unsaid(self.host), "", "once is enough")
        self.assertEqual(steam.heard.count("Page.reload"), 2)
        self.assertTrue(steam.up)
        self.assertFalse(steam.inside)
        self.assertEqual(self.host.told, ["stopped", "stopped"])

    async def test_a_page_that_stands_still_is_not_waited_for_without_end(self):
        steam = Steam(freezes=True)
        async with Program() as program:
            self.assertEqual(await asyncio.wait_for(self.turn_on(steam, program), 10), tools.STUCK)
        self.assertEqual(tools.unsaid(self.host), tools.STUCK)
        self.assertEqual(steam.kept, {})
        self.assertTrue(all(link.closed for link in steam.links))

    async def test_without_its_own_file_steam_is_left_alone(self):
        steam = Steam()
        async with Program() as program:
            with mock.patch.object(Host, "js", return_value=""):
                self.assertIn("fy-react-tools.js", await self.turn_on(steam, program))
        self.assertEqual(steam.heard, [])

    def test_the_guide_explains_it_as_soon_as_it_is_offered(self):
        guide = (HERE.parent / "docs" / "plugins.md").read_text()
        self.assertEqual("npx react-devtools" in guide, tools.READY, "the paragraph is ready in design/dev-tools.md")
        if tools.READY:
            for words in ("-R 8097:127.0.0.1:8097", "Node.js"):
                self.assertIn(words, guide)

    async def test_a_forced_stop_in_the_middle_also_leaves_steam_without_it(self):
        steam = Steam(comes_back=False)
        async with Program() as program:
            with mock.patch.object(tools, "COMES_BACK", 60):
                turning = asyncio.ensure_future(self.turn_on(steam, program))
                while "Page.reload" not in steam.heard:
                    await asyncio.sleep(0.01)
                turning.cancel()
                await asyncio.gather(turning, return_exceptions=True)
        self.assertEqual(steam.kept, {})
        self.assertTrue(all(link.closed for link in steam.links))

    async def test_without_the_program_steam_is_left_alone(self):
        wrong = [Program(status="404 Not Found"), Program(body="<html>something else</html>"), Program(body="")]
        for program in wrong:
            steam = Steam()
            async with program:
                self.assertEqual(await self.turn_on(steam, program), tools.NO_PROGRAM)
            self.assertEqual(steam.heard, [])
        steam = Steam()
        self.assertEqual(await self.turn_on(steam, program), tools.NO_PROGRAM, "nothing listens there now")
        self.assertEqual(steam.heard, [])

    async def test_too_much_is_not_read_to_its_end(self):
        steam = Steam()
        with mock.patch.object(tools, "TOOL_MAX", 1000):
            async with Program(body=TOOL + " " * 5000) as program:
                self.assertEqual(await self.turn_on(steam, program), tools.NO_PROGRAM)
        self.assertEqual(steam.heard, [])

    async def test_only_the_headset_itself_is_asked(self):
        async with Program() as program:
            with mock.patch("asyncio.open_connection", wraps=asyncio.open_connection) as opened:
                await self.turn_on(Steam(), program)
        self.assertEqual({call.args[0] for call in opened.call_args_list}, {"127.0.0.1"})

    async def test_turning_it_off_loads_nothing_again(self):
        steam = Steam()
        async with Program() as program:
            await self.turn_on(steam, program)
        await tools.turn_off(self.host)
        self.assertFalse(steam.inside)
        self.assertEqual(steam.heard.count("Page.reload"), 1)

    async def test_without_steam_it_says_so(self):
        steam = Steam()
        steam.tabs = mock.AsyncMock(side_effect=ConnectionRefusedError)
        async with Program() as program:
            self.assertEqual(await self.turn_on(steam, program), tools.NOT_THERE)
        self.assertFalse(await tools.is_on(self.host))
        await tools.turn_off(self.host)


if __name__ == "__main__":
    unittest.main()
