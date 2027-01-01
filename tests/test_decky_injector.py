"""Decky Loader's old part `injector`, by which a helper reaches Steam's pages. Steam is made up here, and so is the
library `aiohttp`, which the plugins that use this part bring along or find on the headset."""

import asyncio
import json
import sys
import tempfile
import textwrap
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from decky_runtime.compat import decky_backend, steam_door  # noqa: E402
from inside_steam import ready  # noqa: E402

PAGES = [
    {"id": "A1", "title": "SharedJSContext", "url": "https://steamloopback.host/x", "type": "page"},
    {
        "id": "B2",
        "title": "data:text/plain,made-up",
        "url": "data:text/plain,made-up",
        "type": "page",
    },
    {"id": "C3", "title": "", "url": "data:text/plain,untitled", "type": "page"},
]


class Line:
    """One connection to a page of the made-up Steam. It says something unasked before each answer, as Steam does."""

    def __init__(self, steam, url):
        self.steam, self.url, self.closed, self.said = steam, url, False, asyncio.Queue()

    async def send_json(self, message):
        self.steam.asked.append((self.url, message))
        for it in (
            {"method": "Page.news"},
            {"id": message["id"], "result": {"result": {"type": "string", "value": "made up"}}},
        ):
            self.said.put_nowait(types.SimpleNamespace(type="text", data=json.dumps(it)))

    async def receive(self, timeout=None):
        return await asyncio.wait_for(self.said.get(), timeout)

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.said.get()

    async def close(self):
        self.closed = True


class Steam:
    def __init__(self):
        self.asked, self.lines, self.sessions = [], [], []
        steam = self

        class Session:
            def __init__(self):
                self.closed = False
                steam.sessions.append(self)

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                await self.close()

            def get(self, url, timeout=None):
                steam.asked.append(url)
                return Answer()

            async def ws_connect(self, url, **_):
                steam.lines.append(Line(steam, url))
                return steam.lines[-1]

            async def close(self):
                self.closed = True

        class Answer:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                pass

            async def json(self, content_type=None):
                return [{**it, "webSocketDebuggerUrl": "ws://made.up/" + it["id"]} for it in PAGES]

        self.library = types.ModuleType("aiohttp")
        self.library.ClientSession = Session
        self.library.WSMsgType = types.SimpleNamespace(TEXT="text")


class Injector(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base, self.steam = Path(folder.name), Steam()
        for change in (
            mock.patch.dict(sys.modules, {"aiohttp": self.steam.library}),
            mock.patch.object(ready, "READY", True),
        ):
            change.start()
            self.addCleanup(change.stop)

    async def started(self, source, **extra):
        root = self.base / "original"
        root.mkdir()
        (root / "plugin.json").write_text(
            json.dumps({"name": "Twin", "flags": [], "api_version": 1})
        )
        for name, text in {"main.py": source, **extra}.items():
            (root / name).write_text(textwrap.dedent(text))
        backend = decky_backend.DeckyBackend(
            root, *(self.base / n for n in ("config", "data", "logs"))
        )
        self.addAsyncCleanup(backend.stop)
        await backend.start()
        return backend

    async def test_a_helper_finds_a_page_and_runs_something_in_it(self):
        backend = await self.started(
            """
            from injector import get_tab, get_gamepadui_tab, Tab
            class Plugin:
                async def main(self):
                    tab: Tab = await get_gamepadui_tab()
                    return [tab.id, tab.title, tab.ws_url, await tab.evaluate_js("1 + 1", True)]
                async def find(self, name): return (await get_tab(name)).id
            """
        )
        page, title, address, said = await backend.call("main", [])
        self.assertEqual((page, title, address), ("A1", "SharedJSContext", "ws://made.up/A1"))
        self.assertEqual(said["result"]["result"]["value"], "made up")
        _, message = self.steam.asked[-1]
        self.assertEqual(message["method"], "Runtime.evaluate")
        self.assertEqual(
            {k: message["params"][k] for k in ("expression", "awaitPromise", "returnByValue")},
            {"expression": "1 + 1", "awaitPromise": True, "returnByValue": True},
        )
        self.assertTrue(all(it.closed for it in (*self.steam.lines, *self.steam.sessions)))
        self.assertEqual(await backend.call("find", ["data:text/plain,made-up"]), "B2")
        self.assertEqual(await backend.call("find", ["data:text/plain,untitled"]), "C3")
        with self.assertRaisesRegex(ValueError, "not there"):
            await backend.call("find", ["not there"])

    async def test_a_page_that_a_helper_listens_to_stays_connected_while_it_runs_something_there(
        self,
    ):
        backend = await self.started(
            """
            from injector import get_tab
            class Plugin:
                async def listen(self):
                    tab = await get_tab("SharedJSContext")
                    await tab.open_websocket()
                    said = await tab._send_devtools_cmd({"method": "Page.enable"}, True)
                    unanswered = await tab._send_devtools_cmd({"method": "Page.reload"}, False)
                    line = tab.websocket
                    await tab.evaluate_js("2")
                    async for message in tab.websocket:
                        break
                    same = line is tab.websocket and not line.closed
                    await tab.close_websocket()
                    return [said["id"], unanswered, same, line.closed, tab.websocket is None, "news" in message.data]
            """
        )
        self.assertEqual(await backend.call("listen", []), [1, None, True, True, True, True])

    async def test_a_plugin_s_own_injector_comes_first_and_none_is_left_over(self):
        backend = await self.started(
            "import injector\nclass Plugin:\n    async def whose(self): return injector.WHOSE\n",
            **{"injector.py": "WHOSE = 'its own'\n"},
        )
        self.assertEqual(await backend.call("whose", []), "its own")
        await backend.stop()
        self.assertNotIn("injector", sys.modules)

    async def test_nobody_gets_it_while_framey_cannot_ask(self):
        with mock.patch.object(ready, "READY", False):
            with self.assertRaisesRegex(ImportError, "injector"):
                await self.started("import json, injector\nclass Plugin: pass\n")
        self.assertEqual(self.steam.asked, [])

    async def test_nobody_gets_it_whose_code_did_not_show_that_it_asks(self):
        """The question about Steam's windows comes from what the code shows. Without it, no way there."""
        with self.assertRaisesRegex(ImportError, "injector"):
            await self.started("NAME = 'inj' + 'ector'\n__import__(NAME)\nclass Plugin: pass\n")
        self.assertEqual(self.steam.asked, [])

    async def test_one_that_names_it_after_another_part_gets_it(self):
        backend = await self.started(
            """
            import json, injector
            class Plugin:
                async def there(self): return len(await injector.get_tabs())
            """
        )
        self.assertEqual(await backend.call("there", []), len(PAGES))

    def test_who_asks_for_it_is_asked_about(self):
        self.assertTrue(steam_door._OPENS.search(b"from injector import get_tab\n"))

    def test_the_part_that_runs_plugins_as_administrator_does_without(self):
        with mock.patch.object(decky_backend._LentParts, "elsewhere", (Path("/not/there.py"),)):
            self.assertNotIn("injector", decky_backend._LentParts.names())
            self.assertIsNone(decky_backend._LentParts.find_spec("injector"))


if __name__ == "__main__":
    unittest.main()
