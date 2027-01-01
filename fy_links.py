"""Opens a web page where the person is: in Steam's own window.

SteamOS comes without a browser: its program for web links offers to install one and drops the address. Steam opens
any page itself, as it does with its store. Front door: `in_steam`. The addresses it may be asked for are web pages
only; who may ask, and how often, is the business of those who call it.
"""

import asyncio

import fy_platform
from fy_steam_page import Refused, ask
from fy_steam_places import OPEN

WAIT_MS = 1500  # How long to look whether Steam's window has gone to the page,
DEADLINE = 2.5  # and how many seconds all of it may take.


async def in_steam(host, url):
    """True when Steam's window shows the place for web pages. False: nobody saw that, so try another way."""
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    place = fy_platform.WEB_PAGE
    wanted = {
        "address": place.address + url,
        "path": place.path,
        "web": url,
        "way": "link",
        "installed": False,
        "wait": WAIT_MS,
    }
    try:
        async with asyncio.timeout(DEADLINE):
            answer = await ask(host, OPEN, wanted)
    except (Refused, TimeoutError):
        return False
    return answer["ok"] and answer.get("opened") is True
