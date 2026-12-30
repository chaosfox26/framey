"""The switches that look inside Steam's pages: only in developer mode, each in the page where it is, and gone with Framey."""

import asyncio
import json
import pathlib
import subprocess
import sys
import threading
import unittest
import unittest.mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H  # noqa: F401  (closes the network and the real home first)
from steam_page_fixture import NODE
from test_fy_integration_update import Base

SHARED = {"id": "SHARED", "type": "page", "title": "SharedJSContext", "url": "https://steamloopback.host/routes/"}
MAIN = {"id": "MAIN", "type": "page", "title": "Steam", "url": "https://steamloopback.host/routes/?vrOverlayKey=valve.steam.gamepadui.main"}

# One Node program holds both pages for a whole test, so what is on in one stays on. As read in the real Steam on 28 December
# 2026 (step 2 of headset-rooms-result-2.json), only the shared page has settingsStore.
STEAM = """
const vm = require("vm"), pages = {SHARED: vm.createContext({}), MAIN: vm.createContext({})};
for (const page of Object.values(pages))
  vm.runInContext("globalThis.window = globalThis; globalThis.location = {origin: 'https://steamloopback.host'}; globalThis.SteamClient = {}", page);
vm.runInContext("window.settingsStore = new (class { m_Settings = {bIsValveEmail: false}; get settings() { return this.m_Settings } })()", pages.SHARED);
require("readline").createInterface({input: process.stdin}).on("line", async line => {
  const [page, code] = JSON.parse(line);
  let value;
  try { value = await vm.runInContext(code, pages[page]) } catch (error) { value = {thrown: String(error)} }
  console.log(JSON.stringify(value === undefined ? null : value));
});
"""


class Steam:
    """A made-up Steam with the two pages a Steam Frame has. `asked` holds each page that was asked, and what it was told."""

    def __init__(self):
        self.asked, self.pages, self.links, self.frozen = [], [SHARED, MAIN], [], None
        self.one_at_a_time = threading.Lock()  # Framey asks both pages at once, and they share one line to Node.
        self.program = subprocess.Popen([NODE, "-e", STEAM], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def run(self, page, code):
        with self.one_at_a_time:
            self.program.stdin.write(json.dumps([page, code]) + "\n")
            self.program.stdin.flush()
            return json.loads(self.program.stdout.readline())

    def now(self):
        """What a person would find: are Valve's menus shown, and is the tool for the console there?"""
        return self.run("SHARED", "settingsStore.settings.bIsValveEmail"), self.run("MAIN", "typeof FrameyReact === 'object'")

    def end(self):
        self.program.stdin.close()
        self.program.stdout.close()
        self.program.wait(10)

    async def tabs(self):
        if not self.pages:
            raise ConnectionRefusedError("Steam is not running")
        return self.pages

    async def open(self, url):
        self.links.append(Link(self, url.rsplit("/", 1)[1]))
        return self.links[-1]


class Link:
    def __init__(self, steam, page):
        self.steam, self.page, self.replies, self.closed = steam, page, [], False

    async def send(self, message):
        if self.page == self.steam.frozen:
            await asyncio.sleep(3600)
        code = message["params"]["expression"]
        self.steam.asked.append((self.page, code))
        value = await asyncio.to_thread(self.steam.run, self.page, code)
        self.replies.append(json.dumps({"id": message["id"], "result": {"result": {"value": value}}}))

    async def recv(self):
        return self.replies.pop(0) if self.replies else None

    def close(self):
        self.closed = True


@unittest.skipUnless(NODE, "Node is required to run Steam's made-up pages")
class InsideTests(Base):
    async def ready(self, dev=True):
        loader = await self.start()
        if dev:
            (loader.fy.CONF.parent / "developer").write_text("")
        self.steam = Steam()
        self.addCleanup(self.steam.end)
        self.connect(loader)
        return loader

    def connect(self, loader):
        host = loader.fy.host
        host.cdp_owner_ok, host.tabs, host.WS = lambda: True, self.steam.tabs, self.steam

    async def both_on(self, loader):
        await loader.core("inside_set", {"valve": True, "react": True})
        self.assertEqual(self.steam.now(), (True, True))

    async def test_without_developer_mode_nothing_reaches_a_page(self):
        loader = await self.ready(dev=False)
        for method, arg in (("inside_look", None), ("inside_set", {"valve": True})):
            self.assertEqual((await loader.core(method, arg))["code"], "dev_off")
        self.assertEqual(self.steam.asked, [])

    async def test_nobody_else_loads_the_file(self):
        loader = await self.ready()
        self.assertNotIn("fy-inside.js", loader.fy.wanted_parts())
        self.assertNotIn("bIsValveEmail", loader.fy.main_code() + loader.fy.bar_code())

    async def test_looking_changes_nothing(self):
        loader = await self.ready()
        self.assertEqual(await loader.core("inside_look"), {"valve": False, "react": False, "tools": False})
        self.assertEqual(self.steam.now(), (False, False))
        self.assertTrue(all(link.closed for link in self.steam.links))

    async def test_each_switch_works_in_the_page_where_it_is(self):
        loader = await self.ready()
        self.assertEqual(await loader.core("inside_set", {"valve": True}), {"valve": True, "react": False, "tools": False})
        self.assertEqual(self.steam.now(), (True, False))
        self.assertEqual(await loader.core("inside_set", {"react": True}), {"valve": True, "react": True, "tools": False})
        self.assertEqual(self.steam.now(), (True, True))
        self.assertEqual(await loader.core("inside_look"), {"valve": True, "react": True, "tools": False})
        self.assertEqual(await loader.core("inside_set", {"valve": False}), {"valve": False, "react": True, "tools": False})
        self.assertEqual(self.steam.now(), (False, True))

    async def test_only_a_plain_yes_or_no_counts(self):
        loader = await self.ready()
        for odd in ({"valve": 1, "other": True, "react": "yes"}, "valve", None, [True]):
            self.assertEqual(await loader.core("inside_set", odd), {"valve": False, "react": False, "tools": False})

    async def test_what_a_page_cannot_do_is_said_and_the_other_still_works(self):
        loader = await self.ready()
        self.steam.run("SHARED", "delete window.settingsStore; null")
        reply = await loader.core("inside_set", {"valve": True, "react": True})
        self.assertIn("no such setting", reply.pop("error"))
        self.assertEqual(reply, {"valve": False, "react": True, "tools": False})
        self.steam.pages = [MAIN]  # Steam's shared page is not there yet.
        reply = await loader.core("inside_look")
        self.assertIn("Steam", reply.pop("error"))
        self.assertEqual(reply, {"react": True, "tools": False})
        self.steam.pages = []
        self.assertEqual(list(await loader.core("inside_look")), ["tools", "error"])

    async def test_both_end_when_framey_ends(self):
        loader = await self.ready()
        await self.both_on(loader)
        await loader.fy.host.down()
        self.assertEqual(self.steam.now(), (False, False))

    async def test_framey_asks_steam_nothing_at_its_end_when_neither_was_on(self):
        loader = await self.ready()
        await loader.fy.host.down()
        await loader.core("inside_look")
        asked = len(self.steam.asked)
        await loader.fy.host.down()
        self.assertEqual(len(self.steam.asked), asked)

    async def test_both_end_with_developer_mode(self):
        loader = await self.ready()
        await self.both_on(loader)
        self.assertEqual(await loader.core("dev_mode", False), {"ok": True, "on": False})
        self.assertEqual(self.steam.now(), (False, False))

    async def test_a_page_that_did_not_hear_it_is_asked_again_when_framey_ends(self):
        for away in ([SHARED], [MAIN], []):
            with self.subTest(still_there=[page["id"] for page in away]):
                loader = await self.ready()
                await self.both_on(loader)
                self.steam.pages = away
                self.assertEqual(await loader.core("dev_mode", False), {"ok": True, "on": False})
                self.steam.pages = [SHARED, MAIN]
                await loader.fy.host.down()
                self.assertEqual(self.steam.now(), (False, False))

    async def test_a_page_that_stands_still_does_not_keep_the_other_one_on(self):
        loader = await self.ready()
        await self.both_on(loader)
        self.steam.frozen = "SHARED"
        with self.assertRaises(TimeoutError):  # Framey has less time to end than a silent page would take.
            await asyncio.wait_for(loader.fy.host.use("fy_inside").end(loader.fy.host), 1)
        self.steam.frozen = None
        self.assertEqual(self.steam.now(), (True, False))

    async def test_a_missing_page_file_is_named(self):
        loader = await self.ready()
        (loader.root / "fy-inside.js").unlink()
        self.assertIn("fy-inside.js", (await loader.core("inside_look"))["error"])
        self.assertEqual(self.steam.asked, [])

    async def started_again(self, dev):
        """Framey was ended by force while both were on. Then it starts again."""
        loader = await self.ready()
        await self.both_on(loader)
        with unittest.mock.patch.object(loader.fy, "down", unittest.mock.AsyncMock()):
            await loader.close()
        self.assertEqual(self.steam.now(), (True, True), "nothing may have ended them yet")
        after = await self.start()
        if dev:
            (after.fy.CONF.parent / "developer").write_text("")
        self.connect(after)
        self.steam.asked.clear()
        after.fy.host.start_optional()
        for _ in range(100):
            await asyncio.sleep(0.02 if dev else 0.002)
            if self.steam.now() == (False, False):
                break

    async def test_the_next_start_turns_off_what_a_forced_end_left_on(self):
        await self.started_again(dev=True)
        self.assertEqual(self.steam.now(), (False, False))

    async def test_a_start_without_developer_mode_asks_steam_nothing(self):
        await self.started_again(dev=False)
        self.assertEqual(self.steam.asked, [])

    async def with_tools(self, says=None):
        """React's own tools as if a headset had already shown that they may be offered."""
        loader = await self.ready()
        tools = loader.fy.host.use("fy_react_tools")
        self.did, self.connected = [], False

        async def turn_on(host):
            self.did.append("on")
            self.connected = says is None
            return says

        async def turn_off(host):
            self.did.append("off")
            self.connected = False

        async def is_on(host):
            return self.connected

        change = unittest.mock.patch.multiple(tools, READY=True, turn_on=turn_on, turn_off=turn_off, is_on=is_on)
        change.start()
        self.addCleanup(change.stop)
        return loader

    async def test_reacts_own_tools_are_not_offered_while_they_are_held_back(self):
        loader = await self.ready()
        tools = loader.fy.host.use("fy_react_tools")
        turn_on = unittest.mock.Mock()
        with unittest.mock.patch.multiple(tools, READY=False, turn_on=turn_on):
            self.assertNotIn("tools", await loader.core("inside_set", {"tools": True}))
        turn_on.assert_not_called()

    async def test_reacts_own_tools_go_on_and_off_and_end_with_framey(self):
        loader = await self.with_tools()
        self.assertEqual(await loader.core("inside_look"), {"valve": False, "react": False, "tools": False})
        self.assertIs((await loader.core("inside_set", {"tools": True}))["tools"], True)
        self.assertIs((await loader.core("inside_set", {"tools": False}))["tools"], False)
        await loader.core("inside_set", {"tools": True})
        await loader.fy.host.down()
        self.assertEqual(self.did, ["on", "off", "on", "off"])

    async def test_framey_ends_while_steams_page_is_still_loading(self):
        loader = await self.with_tools()
        loads = asyncio.Event()

        async def turn_on(host):
            self.connected = True
            loads.set()
            await asyncio.sleep(60)

        with unittest.mock.patch.object(loader.fy.host.use("fy_react_tools"), "turn_on", turn_on):
            turning = asyncio.ensure_future(loader.core("inside_set", {"tools": True}))
            await loads.wait()
            await loader.fy.host.down()
            turning.cancel()
            await asyncio.gather(turning, return_exceptions=True)
        self.assertFalse(self.connected)

    async def test_why_reacts_own_tools_did_not_connect_is_said(self):
        loader = await self.with_tools(says="React's tools do not answer.")
        reply = await loader.core("inside_set", {"tools": True})
        self.assertEqual((reply["tools"], reply["error"]), (False, "React's tools do not answer."))

    async def test_why_steam_loaded_without_the_tools_is_said_when_the_window_is_open_again(self):
        loader = await self.with_tools()
        loader.fy.host.use("fy_react_tools").keep_for_later(loader.fy.host, "It did not come back.")
        self.assertEqual((await loader.core("inside_look"))["error"], "It did not come back.")
        self.assertNotIn("error", await loader.core("inside_look"))

    async def test_turning_everything_off_does_not_use_up_the_reason(self):
        loader = await self.with_tools()
        host = loader.fy.host
        await loader.core("inside_set", {"valve": True})
        host.use("fy_react_tools").keep_for_later(host, "It did not come back.")
        await loader.core("dev_mode", False)
        asked = len(self.steam.asked)
        await host.down()
        self.assertEqual(len(self.steam.asked), asked, "every page had heard it, so nobody is asked again")
        await loader.core("dev_mode", True)
        self.assertEqual((await loader.core("inside_look"))["error"], "It did not come back.")

    async def test_without_reacts_own_tools_the_rest_works(self):
        loader = await self.ready()
        loader.fy.MODS["fy_react_tools"] = None  # Missing or damaged.
        self.assertEqual(await loader.core("inside_set", {"valve": True}), {"valve": True, "react": False})
        await loader.fy.host.down()
        self.assertEqual(self.steam.now(), (False, False))

    async def test_no_plugin_can_ask_for_it(self):
        loader = await self.ready()
        loader.plugin("lamp")
        token = loader.fy.new_tok("lamp")
        for asks in ({"t": token}, {"t": token, "plugin": "lamp"}, {}, {"t": "guess"}):
            for method in ("inside_look", "inside_set"):
                self.assertFalse(loader.fy.authorize({"method": method, "arg": {"valve": True}, **asks})[0])
