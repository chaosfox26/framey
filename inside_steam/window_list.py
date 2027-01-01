"""Framey's own answer to a plugin that asks http://localhost:8080/json which windows Steam has.

Plugins for Decky know that address: behind it is the inspector of Steam's browser, with a door into every page. It stays
closed to them. They get this list instead: Steam's own windows, each with its key as `id`, which is also a name for it
(steam-windows.js), and its title. No door, no address, no page from the web, no chat and no login.

fy_net makes the request as it makes all others and asks this Way where to go. The answer is ready before anything is sent,
and nothing of the plugin's request reaches the real port.
"""

import asyncio
import json
import re
import socket
import urllib.parse

import fy_net
import fy_platform

URL = re.compile(
    r"http://(localhost|127\.0\.0\.1|\[::1\]):8080/json(/list)?/?(\?[^\s\\]*)?", re.I | re.A
)
KEY = fy_platform.STEAM_OVERLAYS
LOGIN = KEY + "loginqrcode"
PATIENCE = 5  # Seconds for Steam's answer.
TITLE = 200  # Characters of a title.
AT_MOST = 64  # Windows. Steam has about twenty.


def way(host, url):
    """The Way for this address, or None when it is not the one of the list."""
    if not isinstance(url, str) or len(url) > fy_net.URL_MAX or not URL.fullmatch(url):
        return None
    return Way(host, asyncio.get_running_loop())


def listed(pages):
    """What a plugin is told of these pages of Steam's browser."""
    shared, found = fy_platform.shared_page(pages), []
    for it in pages:
        key = "SharedJSContext" if it is shared else _key(it)
        if key:
            title = it.get("title")
            title = title[:TITLE] if isinstance(title, str) else ""
            # An empty address, because plugins look into it without asking whether there is one.
            found.append({"id": key, "title": title, "type": "page", "url": ""})
    return found[:AT_MOST]


def _key(page):
    """Steam's key of this window, or "". Steam opens its windows at about:blank and may then move them to its own address."""
    url = page.get("url")
    blank = page.get("type") == "page" and isinstance(url, str) and url.startswith("about:blank?")
    if not blank and not fy_platform.steam_page(page):
        return ""
    asked = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    key = asked.get(fy_platform.OVERLAY_KEY, [""])[0]
    return key if key.startswith(KEY) and not key.startswith(LOGIN) else ""


class _Answered(socket.socket):
    """One end of a pair that leads nowhere. The other end holds the answer until this one is closed."""

    other = None

    def close(self):
        super().close()
        if self.other:
            self.other.close()


class Way:
    def __init__(self, host, loop):
        self.host, self.loop, self.answer = host, loop, b""

    def begin(self, url):
        """Runs in the request's own thread; Steam is asked where Framey talks to it."""
        asked = asyncio.run_coroutine_threadsafe(self.host.tabs(), self.loop)
        try:
            pages = asked.result(PATIENCE)
            said = json.dumps(listed([it for it in pages if isinstance(it, dict)])).encode()
        except Exception:
            asked.cancel()
            raise fy_net.NetError("network", "Steam did not say which windows it has") from None
        head = "HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=UTF-8\r\nContent-Length: %d\r\n\r\n"
        self.answer = (head % len(said)).encode() + said
        return url

    def target(self, url):
        return fy_net._target(url, True)

    def connect(self, scheme, host, port, deadline, socks):
        mine, other = socket.socketpair()
        sock = _Answered(fileno=mine.detach())
        sock.other = other
        socks.append(sock)
        other.settimeout(fy_net._left(deadline))
        other.sendall(self.answer)
        return sock
