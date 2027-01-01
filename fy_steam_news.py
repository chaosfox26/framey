"""Tells plugins what Steam loads and which games run, as soon as it changes.

Front door: the method `steam_news`, {"what": "downloads" or "games", "turn": the last one that the page has}. It answers
with {"turn", "items"} as soon as there is something newer than that turn, and after WATCH seconds without `items`. A page
asks for as long as a listener of the plugin is there (fy-steam-news.js), and only so long does Framey listen to Steam:
over one link for each kind, however many plugins want it. The question itself is in fy_steam_data.py.

Names of games go to the plugin that asks and into no log.
"""

import asyncio
import json
import time
import weakref

import fy_platform
from fy_progress import News
from fy_steam_data import NEWS, NEWS_WAIT, news, news_ok
from fy_steam_page import PAGE_ID, Refused

WATCH = 25.0  # Seconds that a page's question stays open.
PAUSE = 0.25  # Between two pieces of news: at most four a second.
LINGER = 3.0  # So long after the last page asked the link to Steam stays.
LATE = 8.0  # Steam may answer so much later than it should.
PAGES = 8  # Of one plugin that wait for the same kind.
REPLY_MAX = 512 << 10
CHECK = "steam_news"
WORDS = {
    "steam_unavailable": "Steam cannot be asked right now",
    "missing": "This version of Steam does not tell this",
    "changed": "This version of Steam tells this in another way",
}


class _Link:
    """A connection to Steam's shared page that stays for several questions."""

    def __init__(self, host):
        self.host, self.ws, self.number = host, None, 0

    async def ask(self, expression, seconds):
        try:
            async with asyncio.timeout(seconds):
                if self.ws is None:
                    self.ws = await self._open()
                self.number += 1
                how = {"expression": expression, "returnByValue": True, "awaitPromise": True}
                await self.ws.send({"id": self.number, "method": "Runtime.evaluate", "params": how})
                while True:
                    text = await self.ws.recv()
                    if text is None or len(text) > REPLY_MAX:
                        raise ValueError("no answer")
                    said = json.loads(text)
                    if said.get("id") == self.number:
                        return said["result"]["result"]["value"]
        except Exception:  # Steam is not there, was restarted, or its page was loaded anew.
            raise _refused("steam_unavailable") from None

    async def _open(self):
        page = fy_platform.shared_page(await self.host.tabs())
        if page is None or not PAGE_ID.match(page["id"]):
            raise ValueError("no page")
        at = "ws://%s:%d/devtools/page/%s"
        return await self.host.WS.open(
            at % (fy_platform.DEBUG_HOST, fy_platform.DEBUG_PORT, page["id"])
        )

    def close(self):
        if self.ws is not None:
            self.ws.close()
            self.ws = None


def _refused(code):
    return Refused(code, WORDS[code])


class _Kind:
    """What is known of one kind, and whoever waits for more."""

    def __init__(self, host, what):
        self.host, self.what, self.news = host, what, News()
        self.news.turn = int(
            time.time() * 1000
        )  # A page from before a restart of Framey has another.
        self.items, self.trouble, self.task = None, None, None
        self.asked, self.pages = asyncio.Event(), {}

    async def next(self, pid, turn):
        if self.pages.get(pid, 0) >= PAGES:
            raise Refused("busy", "%d questions of this plugin wait already" % PAGES)
        self.pages[pid] = self.pages.get(pid, 0) + 1
        try:
            if self.items is None or turn == self.news.turn:
                self.asked.set()
                if self.task is None:
                    self.trouble = None
                    self.task = asyncio.ensure_future(self._follow())
                await self.news.next(WATCH)
                if self.trouble:
                    raise self.trouble
        finally:
            self.pages[pid] -= 1
            if not self.pages[pid]:
                del self.pages[pid]
        fresh = self.items is not None and turn != self.news.turn
        return {"ok": True, "turn": self.news.turn, **({"items": self.items} if fresh else {})}

    async def _follow(self):
        link, seen, trouble = _Link(self.host), 0, None
        try:
            while await self._wanted():
                said = await link.ask(news(self.what, seen), NEWS_WAIT + LATE)
                if not news_ok(self.what, said):
                    code = said.get("code") if isinstance(said, dict) else None
                    raise _refused(code if code in ("missing", "changed") else "changed")
                fy_platform.get(self.host).worked(CHECK)
                if said["items"] is not None:
                    seen, self.items = said["seen"], said["items"]
                    self.news.tell()
                await asyncio.sleep(PAUSE)
        except Refused as why:
            trouble = why
            if why.code != "steam_unavailable":
                fy_platform.get(self.host).failed(CHECK, why.code, why.code)
        except Exception:  # A page must never be left with an answer that says nothing: it would ask at once again.
            trouble = _refused("changed")
        finally:
            link.close()
            # What it knows grows old from now on.
            self.items, self.task, self.trouble = None, None, trouble
            self.news.tell()

    async def _wanted(self):
        """Does somebody wait, or ask again in a moment?"""
        self.asked.clear()
        if self.news.waiting:
            return True
        try:
            await asyncio.wait_for(self.asked.wait(), LINGER)
        except TimeoutError:
            return False
        return True


_KINDS = weakref.WeakKeyDictionary()


async def steam_news(host, arg):
    what, turn = arg.get("what"), arg.get("turn")
    if what not in NEWS or not (turn is None or type(turn) is int):
        words = "Framey tells news of: " + ", ".join(NEWS)
        return Refused("invalid_arguments", words).reply()
    kinds = _KINDS.setdefault(host, {})
    if what not in kinds:
        kinds[what] = _Kind(host, what)
    try:
        return await kinds[what].next(arg["pid"], turn)
    except Refused as why:
        return why.reply()


async def shutdown(host):
    tasks = [kind.task for kind in _KINDS.pop(host, {}).values() if kind.task]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


METHODS = {"steam_news": steam_news}
