"""Fetches the ZIP behind a web link, and holds it while a person looks at what is inside.

Front door: opened(host, link, identity) gives the open file, which the caller closes, and its SHA-256.
forget(host) lets the held one go. The file has no name on the disk, so nothing can be left behind.
"""

import asyncio
import hashlib
import os
import tempfile
import urllib.error
import weakref

from fy_catalog_format import CatalogError
from fy_catalog_install import naming_full_storage

KEEP = 900  # Seconds to read the page and decide. Later it is fetched again.
NOT_LINK = "Framey needs a whole web address that begins with https://"
NOT_FOUND = "There is nothing at that address. Check the link."
SLOW = "The download took too long. Try again."
TOO_LARGE = "This file is too large. A plugin may be up to 20 MB."
FAILED = "Framey could not fetch that link. Check your connection and the address."
_held = weakref.WeakKeyDictionary()


def address(host, link):
    """The address to fetch. The page of a GitHub project stands for the newest copy of it."""
    link = link.strip() if isinstance(link, str) else ""
    try:
        net = host.use("fy_net")
        _, name, port, _ = net._target(link, False)
        net._resolve(name, port, None)  # Refuses addresses inside a home or company network.
    except Exception as error:
        code = getattr(error, "code", "")
        words = NOT_LINK if code in ("bad_url", "scheme") else getattr(error, "message", FAILED)
        raise CatalogError("bad_link", words) from None
    project = host.gh(link)
    return "https://github.com/%s/%s/archive/%s.zip" % project if project else link


def _fetch(host, link):
    file = tempfile.TemporaryFile(dir=host.PLUGINS)
    try:
        with naming_full_storage():
            found = host.fetch(
                address(host, link), {"User-Agent": "Framey"}, None, host.ARCHIVE_MAX, None, file
            )
            if found is not file:
                file.write(found)
            file.flush()
        file.seek(0)
        return file, hashlib.file_digest(file, "sha256").hexdigest()
    except BaseException as error:
        file.close()
        if isinstance(error, CatalogError) or not isinstance(error, Exception):
            raise
        host.log("a plugin from a link:", type(error).__name__, error)
        raise CatalogError("link_failed", _words(error)) from None


def _words(error):
    if isinstance(error, urllib.error.HTTPError) and error.code in (404, 410):
        return NOT_FOUND
    if isinstance(error, TimeoutError):
        return SLOW
    return TOO_LARGE if "too large" in str(error) else FAILED


def forget(host):
    held = _held.pop(host, None)
    if held:
        held[0].cancel()
        held[1].close()


async def opened(host, link, identity=None):
    """With an identity, the held file is used if it is that one, so nothing is fetched twice."""
    held = _held.get(host)
    if not held or held[2] != identity:
        forget(host)
        file, found = await host.download(_fetch, host, link)
        forget(host)  # Another look may have finished meanwhile.
        timer = asyncio.get_running_loop().call_later(KEEP, forget, host)
        held = _held[host] = (timer, file, found)
    return open(os.dup(held[1].fileno()), "rb"), held[2]
