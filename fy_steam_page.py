"""Asks one of Steam's pages, usually the shared one, for one thing.

Front door: `ask` runs one fixed script once and closes the link; `Allowance` keeps count of
how often plugins ask. Nothing stays open and nothing runs between two requests.
"""

import asyncio
import json
import re
from collections import deque
from time import monotonic

import fy_platform

DEADLINE = 8
REPLY_MAX = 65536
REPLIES_MAX = 64
PAGE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")


class Refused(Exception):
    """Why a request did not go through. `code` is for the plugin, the text for its maker."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message

    def reply(self):
        return {"error": self.message, "code": self.code}


class Allowance:
    """How often plugins may ask: `each` and `total` are lists of (times, seconds)."""

    def __init__(self, each, total):
        self.each, self.total = each, total
        self._keep = max(seconds for _, seconds in (*each, *total))
        self._past, self._busy = deque(), set()

    def begin(self, pid):
        now = monotonic()
        while self._past and self._past[0][0] <= now - self._keep:
            self._past.popleft()
        if pid in self._busy:
            raise Refused("busy", "The request before this one is not finished yet")
        mine = [at for at, who in self._past if who == pid]
        for past, limits in ((mine, self.each), ([at for at, _ in self._past], self.total)):
            for times, seconds in limits:
                if sum(at > now - seconds for at in past) >= times:
                    raise Refused(
                        "rate_limited", "At most %d in %d seconds. Try later" % (times, seconds)
                    )
        self._busy.add(pid)
        self._past.append((now, pid))

    def end(self, pid):
        self._busy.discard(pid)


def script(source, config):
    """Fill in Steam's names first and the plugin's own text last, as data and never as code."""
    names = fy_platform.page_script(source)
    return names.replace("CONFIG", json.dumps(config, ensure_ascii=True, allow_nan=False), 1)


async def ask(host, source, config, find=fy_platform.shared_page):
    """The script's answer, always a dict with `ok`. Raises Refused when Steam cannot be asked.

    `find` picks the page from Steam's list."""
    try:
        async with asyncio.timeout(DEADLINE):
            answer = await _evaluate(host, script(source, config), find)
    except TimeoutError:
        raise Refused("timeout", "Steam did not answer in time") from None
    except Exception:
        answer = None  # The link broke or the answer made no sense; the words below say enough.
    if not isinstance(answer, dict) or type(answer.get("ok")) is not bool:
        raise Refused("steam_unavailable", "Steam cannot be asked right now")
    return answer


async def _evaluate(host, expression, find):
    if host.cdp_owner_ok() is not True:
        return None
    page = find(await host.tabs())
    if page is None or not PAGE_ID.match(page["id"]):
        return None
    link = await host.WS.open(
        "ws://%s:%d/devtools/page/%s" % (fy_platform.DEBUG_HOST, fy_platform.DEBUG_PORT, page["id"])
    )
    try:
        params = {"expression": expression, "returnByValue": True, "awaitPromise": True}
        await link.send({"id": 1, "method": "Runtime.evaluate", "params": params})
        for _ in range(REPLIES_MAX):
            raw = await link.recv()
            if raw is None or len(raw) > REPLY_MAX:
                return None
            reply = json.loads(raw)
            if reply.get("id") == 1:
                return reply["result"]["result"].get("value")
        return None
    finally:
        link.close()
