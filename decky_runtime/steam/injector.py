"""`injector`, a part of Decky Loader by which some plugins' helpers reach Steam's pages themselves.

Written for Framey from what those plugins call. Lent only to a helper that imports it, and such a helper runs only after
the person said yes to the question about Steam's windows: see compat/steam_door.py. Framey is not in between here, so it
cannot see or undo what is done.
"""

import asyncio
import json

import aiohttp

STEAM = "http://127.0.0.1:8080/json"
PLUGINS = "SharedJSContext"  # The page of Steam where plugins run.
WAIT = 10  # Seconds for Steam to answer. What a plugin runs in a page may take longer.


class Tab:
    """One of Steam's pages."""

    def __init__(self, about):
        self.id, self.title, self.url = (about.get(name, "") for name in ("id", "title", "url"))
        self.ws_url = about.get("webSocketDebuggerUrl")
        self.websocket = self.client = None
        self._count = 0

    def __repr__(self):
        return self.title or self.url

    async def open_websocket(self):
        await self.close_websocket()
        self.client = aiohttp.ClientSession()
        try:
            self.websocket = await self.client.ws_connect(self.ws_url, max_msg_size=0)
        except BaseException:
            await self.close_websocket()
            raise

    async def close_websocket(self):
        line, client = self.websocket, self.client
        self.websocket = self.client = None
        if line:
            await line.close()
        if client:
            await client.close()

    async def _send_devtools_cmd(self, command, receive=True):
        """Its answer, or None without `receive`. What the page says meanwhile is passed over."""
        self._count += 1
        await self.websocket.send_json({**command, "id": self._count})
        while receive:
            said = await self.websocket.receive()
            if said.type != aiohttp.WSMsgType.TEXT:
                raise ConnectionError("Steam's page went away")
            answer = json.loads(said.data)
            if answer.get("id") == self._count:
                return answer
        return None

    async def evaluate_js(self, js, run_async=False, manage_socket=True, get_result=True):
        """Runs this in the page, over a line of its own, so that whoever listens on `websocket` misses nothing."""
        line = Tab({"webSocketDebuggerUrl": self.ws_url}) if manage_socket else self
        try:
            if manage_socket:
                await line.open_websocket()
            asked = {
                "expression": js,
                "userGesture": True,
                "awaitPromise": run_async,
                "returnByValue": True,
            }
            return await line._send_devtools_cmd(
                {"method": "Runtime.evaluate", "params": asked}, get_result
            )
        finally:
            if manage_socket:
                await line.close_websocket()


async def get_tabs():
    async with aiohttp.ClientSession() as client:

        async def ask():
            async with client.get(STEAM) as answer:
                return await answer.json(content_type=None)

        return [Tab(about) for about in await asyncio.wait_for(ask(), WAIT)]


async def get_tab_lambda(fits):
    tab = next((tab for tab in await get_tabs() if fits(tab)), None)
    if tab is None:
        raise ValueError("Steam has no such page")
    return tab


async def get_tab(name):
    """The page with this title. One that shows a plain text is called by its address."""
    try:
        return await get_tab_lambda(lambda tab: name in (tab.title, tab.url))
    except ValueError:
        raise ValueError("Steam has no page called %s" % name) from None


async def get_gamepadui_tab():
    return await get_tab(PLUGINS)


async def inject_to_tab(name, js, run_async=False):
    return await (await get_tab(name)).evaluate_js(js, run_async)
