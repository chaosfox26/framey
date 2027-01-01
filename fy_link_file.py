"""Fetches the ZIP behind a web link, and holds it while a person looks at what is inside.

Front door: opened(host, link, identity) gives the open file, which the caller closes, and its SHA-256.
forget(host) lets the held one go. The file has no name on the disk, so nothing can be left behind.
project(link) says which project on GitHub a page belongs to, and packages(host, project) which ZIPs its release has.
"""

import asyncio
import hashlib
import os
import re
import tempfile
import urllib.error
import weakref

import fy_fetch
import fy_github
from fy_catalog_format import CatalogError
from fy_catalog_install import naming_full_storage

KEEP = 900  # Seconds to read the page and decide. Later it is fetched again.
LARGEST = 100_000_000  # As for a package from the Decky Store. A plugin for Framey may be smaller: fy_file_install.py.
PATIENCE = 600  # Seconds for one of those.
SHOWN = 40  # Files of one release that a person can choose from.
PROJECT = re.compile(
    r"https://github\.com/([A-Za-z0-9-]{1,40})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?"
    r"(/releases(?:/latest|/tag/([A-Za-z0-9._-]{1,64}))?)?/?\Z"
)
NOT_LINK = "Framey needs a whole web address that begins with https://"
NOT_FOUND = "There is nothing at that address. Check the link."
SLOW = "The download took too long. Try again."
TOO_LARGE = "This file is too large. A plugin may be up to 20 MB, and one for Decky up to 100 MB."
NOT_TOLD = "GitHub did not say which files this project has: %s."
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


def project(link):
    """The project whose page this is, or None. "release" says that the page is about a release, "tag" which one."""
    found = PROJECT.fullmatch(link.strip()) if isinstance(link, str) else None
    if not found or found[2] in (".", ".."):
        return None
    return {"owner": found[1], "repo": found[2], "release": bool(found[3]), "tag": found[4] or ""}


def source_of(found):
    """The address of a project's page for its source, at that release if the link was about one."""
    page = "https://github.com/%s/%s" % (found["owner"], found["repo"])
    return page + "/tree/" + found["tag"] if found["tag"] else page


async def packages(host, found):
    """The ZIPs that the maker put on that release, or on the newest one: [{"name", "link"}]. Empty without a release."""
    try:
        release = await host.download(
            fy_github.release, host, found["owner"], found["repo"], found["tag"]
        )
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return []
        raise CatalogError("link_failed", NOT_TOLD % fy_github.why(error)) from None
    except (OSError, ValueError) as error:
        raise CatalogError("link_failed", NOT_TOLD % fy_github.why(error)) from None
    zips = [(n, u) for n, u in release["assets"].items() if n.lower().endswith(".zip")]
    return [{"name": n[:100], "link": u} for n, u in zips if u.startswith("https://")][:SHOWN]


def clear(files, repo):
    """The one of these files that is surely the plugin: the only one, or the only one called like the project."""

    def plain(name):
        return fy_github.plain(re.sub(r"[-_ ]?v?\d+(\.\d+)+.*", "", name[:-4]))

    alike = [x for x in files if plain(x["name"]) == fy_github.plain(repo)]
    found = files if len(files) == 1 else alike
    return found[0] if len(found) == 1 else None


def _fetch(host, link):
    fy_fetch.PATIENCE.set(PATIENCE)  # Holds for this thread's work alone.
    file = tempfile.TemporaryFile(dir=host.PLUGINS)
    try:
        with naming_full_storage():
            found = host.fetch(
                address(host, link), {"User-Agent": "Framey"}, None, LARGEST, None, file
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
        words = _words(error)
        raise CatalogError("too_large" if words == TOO_LARGE else "link_failed", words) from None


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
