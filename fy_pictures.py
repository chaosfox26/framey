"""Finds the picture of a plugin: its own icon, or the one a Store shows for it.

The page asks for "the picture of this plugin" and never names an address. A plugin's own icon
is read from its folder. A Store picture is looked up in the list that is already here, fetched
from the servers of those lists alone, checked, and kept in a small folder. Whatever goes wrong,
the page gets no picture and draws its tile instead.

A Decky plugin draws its icon with its own code. Mostly its text says plainly how the icon looks: then Framey writes it anew
from there (decky_runtime/icon_text.py), once for each package and without running anything of the plugin. When somebody has
opened its page, that page sends a still picture, which counts from then on. Both are kept outside the plugin's folder: a
change in there would end the page that is open.
"""

import asyncio
import base64
import hashlib
import os
import re
import shutil
import tempfile
import time
import urllib.parse
import weakref
from pathlib import Path

import fy_image

# The Decky list names a picture in this folder; feed.py in decky_runtime lets no other through.
SERVERS = ("raw.githubusercontent.com", "cdn.tzatzikiweeb.moe")
RAW = "https://raw.githubusercontent.com/"
MANIFEST_BYTES = 65536
PICTURE_BYTES, PICTURE_POINTS = 3_000_000, 4_000_000
FOLDER_BYTES, FOLDER_FILES = 24_000_000, 300
TIMEOUT = 12
OFFLINE_WAIT, REFUSED_WAIT, LONGEST_WAIT = 60, 900, 7 * 86400
GONE_WAIT = 7 * 86400
LINK_SECONDS = 60
# A larger picture goes to the page as a link, so that it never has to be in Framey's memory as a whole.
INLINE_BYTES = 128 * 1024
# How a saved answer without a picture ends: the plugin has none, the file was not there, or it was no good.
WITHOUT = {".none": "none", ".gone": "none", ".bad": "bad"}
# The files this module writes. The folder may be a link to a place with other things in it.
OWN = re.compile(r"[0-9a-f]{64}\.[a-z]+|\.new-\w+")
NOT_THERE = "it is not in the plugin's folder"
# The drawn icons of Decky plugins: the name the page sees, and the one shape in which they are taken.
DRAWN, DRAWN_SIDE, DRAWN_BYTES = "decky-icon.png", 152, 64 * 1024
DRAWN_START, SVG_START = "data:image/png;base64,", "data:image/svg+xml;base64,"
PACKAGE = re.compile(r"[0-9a-f]{64}\Z")


class Later(Exception):
    """There may be a picture, but not now."""


class Without(Exception):
    """There is no picture that can be shown. ending says why, as in WITHOUT."""

    def __init__(self, ending):
        super().__init__(ending)
        self.ending = ending


def _inline(kind, data):
    text = base64.b64encode(data).decode("ascii")
    return "data:%s;base64,%s" % (fy_image.MIME[kind], text)


def _is_whole(path, kind):
    """Whether a saved picture is still what was saved: a plain file, not a link, within the limits."""
    import fy_media

    try:
        with fy_media._open_file(str(path)) as file:
            data = file.read(PICTURE_BYTES + 1)
        return fy_image.check(data, PICTURE_BYTES, points=PICTURE_POINTS)[0] == kind
    except (OSError, fy_image.ImageError):
        return False


def _remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def read_icon(folder, name):
    """The kind and content of a plugin's icon file. Raises ImageError."""
    import fy_files
    import fy_media

    try:
        path = fy_files.safe_join(folder, name)
        with fy_media._open_file(str(path)) as file:
            data = file.read(fy_image.ICON_BYTES + 1)
    except (OSError, fy_files.FileError):
        raise fy_image.ImageError(NOT_THERE) from None
    return fy_image.check(data, fy_image.ICON_BYTES, fy_image.ICON_SIDE)[0], data


def for_message(folder, name):
    """A picture for one of Steam's messages: a file of the plugin, or one that its page has painted and sends along.
    Raises ImageError."""
    if name.startswith("data:"):
        try:
            data = base64.b64decode(name.partition(";base64,")[2], validate=True)
        except ValueError:
            raise fy_image.ImageError(fy_image.DAMAGED) from None
        return _inline(fy_image.check(data, side=fy_image.ICON_SIDE)[0], data)
    if not fy_image.NAME.fullmatch(name):
        raise fy_image.ImageError(
            "it is not the name of a PNG, JPEG or WebP file in the plugin's folder"
        )
    return _inline(*read_icon(folder, name))


def icon_problem(folder, manifest):
    """Why the icon a plugin names cannot be shown, or "" when it can or there is none."""
    name = fy_image.icon_name(manifest)
    try:
        if name:
            read_icon(folder, name)
    except fy_image.ImageError as error:
        return "%s is not shown as its picture: %s" % (name, error)
    return ""


def _drawn_path(host, meta):
    """Where the drawn icon of this package belongs, or None when it is no Decky package."""
    about = meta.get("decky_compat") if isinstance(meta, dict) else None
    package = about.get("sha256") if isinstance(about, dict) else None
    if not isinstance(package, str) or not PACKAGE.match(package):
        return None
    folder = Path(host.HOME) / ".local/state/framey/.decky-icons"
    return folder.resolve() / ("%s.%s.png" % (meta["id"], package))


def _read_path(drawn):
    """Where the icon is kept as the plugin's text describes it. An empty file says that the text does not."""
    return drawn.with_suffix(".svg")


def _is_kept(path):
    return bool(path) and path.is_file() and not path.is_symlink()


def drawn(host, meta):
    """The name of a Decky plugin's icon for the list, or "" when it is known that there is none yet."""
    path = _drawn_path(host, meta)
    if path is None:
        return ""
    known = _is_kept(path) or not _is_kept(_read_path(path)) or _read_path(path).stat().st_size
    return DRAWN if known else ""


def forget(host, pid):
    """The plugin was removed, so its drawn icon goes too."""
    # The folder may be a link to a place with other things in it.
    own = re.compile(re.escape(pid) + r"\.[0-9a-f]{64}\.(?:png|svg)")
    for path in (Path(host.HOME) / ".local/state/framey/.decky-icons").glob("*.*"):
        if own.fullmatch(path.name):
            path.unlink(missing_ok=True)


def _read_drawn(text):
    if not isinstance(text, str) or not text.startswith(DRAWN_START):
        raise fy_image.ImageError("it is not a PNG picture")
    if len(text) > 2 * DRAWN_BYTES:
        raise fy_image.ImageError("it is too large")
    try:
        data = base64.b64decode(text[len(DRAWN_START) :], validate=True)
    except ValueError:
        raise fy_image.ImageError(fy_image.DAMAGED) from None
    if fy_image.check(data, DRAWN_BYTES) != ("png", DRAWN_SIDE, DRAWN_SIDE):
        raise fy_image.ImageError("it must be a PNG of %d by %d points" % (DRAWN_SIDE, DRAWN_SIDE))
    return data


def _keep_read(host, pid, path, data):
    """Keeps what the plugin's text says, unless its page has sent the real picture meanwhile: that one counts."""
    if _is_kept(path.with_suffix(".png")):
        return
    _keep_drawn(host, pid, path, data)


def _keep_drawn(host, pid, path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".new-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        forget(host, pid)  # The one of an older package, or a link that somebody put there.
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


async def decky_icon(host, arg):
    """For the open page of a Decky plugin. Without a picture it asks whether one is wanted."""
    pid = arg["pid"]
    path = _drawn_path(host, host.manifest(host.PLUGINS / pid))
    if path is None:
        return {"error": "Only plugins from Decky draw their icon", "code": "not_allowed"}
    if "picture" in arg and not _is_kept(path):
        try:
            await asyncio.to_thread(_keep_drawn, host, pid, path, _read_drawn(arg["picture"]))
        except fy_image.ImageError as error:
            return {"error": "The icon was not kept: " + str(error), "code": "bad_picture"}
    return {"wanted": not _is_kept(path)}


class Pictures:
    def __init__(self, host, fetcher=None):
        self.host, self.fetcher = host, fetcher
        # Resolved, because a saved picture is only opened by a path without links.
        self.folder = (Path(host.HOME) / ".local/state/framey/.store-pictures").resolve()
        self.turn = asyncio.Lock()
        # Until when a server is left alone, and until when nothing can be saved.
        self.closed, self.full = {}, 0
        self.said = set()

    def now(self):
        return getattr(self.host, "now", time.time)()

    def _say(self, *words):
        if words not in self.said and len(self.said) < 200:
            self.said.add(words)
            self.host.log(*words)

    async def picture(self, arg):
        arg = arg if isinstance(arg, dict) else {}
        try:
            if "plugin" in arg:
                return await self._own(arg["plugin"])
            return await self._store(arg)
        except Without as none:
            return {"none": WITHOUT[none.ending]}
        except Later:
            return {"none": "later"}

    async def _own(self, pid):
        folder = self.host.PLUGINS / pid if self.host.ok_id(pid) else None
        meta = self.host.manifest(folder) if folder else None
        name = fy_image.icon_name(meta)
        if not name:
            path = _drawn_path(self.host, meta)
            if path is None:
                raise Without(".none")
            if not _is_kept(path):
                return await self._read(pid, folder, _read_path(path))
            folder, name = path.parent, path.name
        try:
            kind, data = await asyncio.to_thread(read_icon, folder, name)
        except fy_image.ImageError as error:
            self._say("plugin", pid, name, "is not shown as its picture:", str(error))
            raise Without(".bad") from None
        return {"url": _inline(kind, data)}

    async def _read(self, pid, folder, path):
        """The icon as the plugin's text describes it. Read once for each package."""
        if not _is_kept(path):
            part = self.host.use("fy_decky_runtime")
            data = await part.icon(self.host, folder / "vendor/decky") if part else None
            if data is None:
                raise Without(".none")  # Decky support is off. It is read when it is back.
            await asyncio.to_thread(_keep_read, self.host, pid, path, data)
            if not _is_kept(path):
                return await self._own(pid)
        data = await asyncio.to_thread(path.read_bytes)
        if not data:
            raise Without(".none")
        return {"url": SVG_START + base64.b64encode(data).decode("ascii")}

    # Store pictures

    async def _store(self, arg):
        import fy_catalog

        found = await fy_catalog.picture_source(self.host, arg)
        if not found:
            raise Without(".none")
        # One at a time, so that pictures never crowd out an install. What the one before
        # fetched is already saved when its twin gets its turn.
        async with self.turn:
            # An address with a commit always gives the same file. Others are looked at again.
            fixed = "url" not in found
            key = _package(found) if fixed else found["url"]
            path = await asyncio.to_thread(self._saved, key, fixed)
            if path is None:
                path = await self._fetch_and_keep(key, found)
        return await self._link(path)

    async def _fetch_and_keep(self, key, found):
        if self.now() < self.full:
            raise Later
        try:
            if "url" in found:
                data = await self._get(found["url"], PICTURE_BYTES)
                kind = fy_image.check(data, PICTURE_BYTES, points=PICTURE_POINTS)[0]
            else:
                data = await self._icon_of(key)
                kind = fy_image.check(data, side=fy_image.ICON_SIDE)[0]
            ending = "." + kind
        except Without as none:
            data, ending = b"", none.ending
        except fy_image.ImageError:
            data, ending = b"", ".bad"
        try:
            return await asyncio.to_thread(self._keep, key, ending, data)
        except OSError as error:
            self._say("Store pictures cannot be saved:", str(error))
            self.full = self.now() + OFFLINE_WAIT
            raise Later from None

    async def _icon_of(self, package):
        """The icon that a listed plugin's own plugin.json names, at the commit that is listed."""
        from fy_catalog_format import CatalogError, decode_json

        try:
            manifest = decode_json(await self._get(package + "plugin.json", MANIFEST_BYTES))
        except CatalogError:
            manifest = None
        name = fy_image.icon_name(manifest)
        if not name:
            raise Without(".none")
        return await self._get(package + urllib.parse.quote(name), fy_image.ICON_BYTES)

    async def _get(self, url, most):
        import fy_net
        from fy_catalog_feed import user_agent

        server = urllib.parse.urlsplit(url).hostname
        if server not in SERVERS:
            raise Without(".none")
        if self.now() < self.closed.get(server, 0):
            raise Later
        try:
            if self.fetcher:
                return await self.fetcher(url, most)
            return await fy_net.fetch_bytes(
                "_pictures",
                url,
                headers={"User-Agent": user_agent(self.host)},
                timeout=TIMEOUT,
                max_bytes=most,
                stay=True,
            )
        except fy_net.NetError as error:
            # These are about this one file. The others on that server can still be asked for.
            if error.status in (404, 410) or error.code == "redirect_blocked":
                raise Without(".gone") from None
            if error.code in ("too_large", "bad_url"):
                raise Without(".bad") from None
            if error.code != "busy":
                self.closed[server] = self.now() + _wait(error)
            raise Later from None

    def _stem(self, key):
        return hashlib.sha256(key.encode()).hexdigest()

    def _saved(self, key, fixed):
        """The file with the answer from last time, or None when it has to be fetched."""
        stem = self._stem(key)
        for ending in (*("." + kind for kind in fy_image.MIME), *WITHOUT):
            path = self.folder / (stem + ending)
            try:
                age = self.now() - path.lstat().st_mtime
            except OSError:
                continue
            if ending in WITHOUT:
                for_good = fixed and ending != ".gone"
                return path if for_good or age < GONE_WAIT else None
            if _is_whole(path, ending[1:]):
                os.utime(path, (self.now(), self.now()))  # The longest unused go first: see trim.
                return path
        return None

    def _keep(self, key, ending, data):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        stem = self._stem(key)
        for old in self.folder.glob(stem + ".*"):
            _remove(old)
        handle, name = tempfile.mkstemp(dir=self.folder, prefix=".new-")
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(data)
            os.utime(name, (self.now(), self.now()))
            path = self.folder / (stem + ending)
            os.replace(name, path)
        except BaseException:
            Path(name).unlink(missing_ok=True)
            raise
        self.trim(path.name)
        return path

    def trim(self, newest):
        """Keep the saved pictures within their limits. The one that was just saved stays."""
        files = []
        for path in self.folder.iterdir():
            if not OWN.fullmatch(path.name):
                continue
            info = path.lstat()
            files.append((path.name == newest, info.st_mtime, info.st_size, path))
        files.sort(reverse=True, key=lambda file: file[:2])
        total = 0
        for count, (kept, _, size, path) in enumerate(files, 1):
            total += size
            if not kept and (count > FOLDER_FILES or total > FOLDER_BYTES):
                _remove(path)

    async def _link(self, path):
        import fy_media

        if path.suffix in WITHOUT:
            raise Without(path.suffix)
        try:
            made = await fy_media.get().url_for(
                "_pictures", str(path), ttl=LINK_SECONDS, data_max=INLINE_BYTES, give_way=True
            )
        except (OSError, fy_media.MediaError):
            raise Later from None
        return {"url": made["url"]}


def _package(entry):
    """Where the files of a listed plugin are, at the commit that is listed."""
    source = entry["source"]
    owner_and_name = source["repository"].removeprefix("https://github.com/")
    parts = [owner_and_name, source["commit"], source["path"]]
    return RAW + "/".join(part for part in parts if part) + "/"


def _wait(error):
    refused = error.code in ("access_denied", "rate_limited") or error.status == 503
    if not refused:
        return OFFLINE_WAIT
    return min(max(REFUSED_WAIT, error.retry_after or 0), LONGEST_WAIT)


_instances = weakref.WeakKeyDictionary()


async def picture(host, arg):
    service = _instances.get(host)
    if service is None:
        service = _instances[host] = Pictures(host)
    return await service.picture(arg)


METHODS = {"picture": picture, "decky_icon": decky_icon}
