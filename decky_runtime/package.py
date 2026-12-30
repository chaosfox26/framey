"""A downloaded Decky package, on the disk or in memory: its limits, its fingerprint and the room it needs.

Decky packages can be large, and Framey's service must stay small. So a package is downloaded to a
file and read in pieces. Every other part takes what `opened` gives, and never the whole package.
"""

import contextlib
import hashlib
import hmac
import io
import os
import shutil
import urllib.error
from pathlib import Path

import fy_fetch
import fy_net
import fy_pkg
from fy_catalog import CatalogError

ARCHIVE_MAX = 100_000_000
UNPACKED_MAX = 150_000_000  # All files together, without maps for developers.
FILES_MAX = fy_pkg.ENTRIES  # The number that fits in a plugin's record too (code.py).
SPARE = 200_000_000  # Stays free after an import, so that the headset itself never runs out.
UNASKED = 5_000_000  # A check downloads this much without saying the size first.
DOWNLOAD_S = 600
PIECE = 65536
LET_GO = 4_000_000  # What is written or read counts as Framey's memory until it is let go.


class Budget:
    """Counts what a package claims to hold; one that claims too much is never unpacked."""

    def __init__(self):
        self.files = self.total = 0

    def add(self, size):
        self.files += 1
        self.total += size
        if self.files > FILES_MAX:
            raise CatalogError("bad_archive", "The package has more than %d files" % FILES_MAX)
        if self.total > UNPACKED_MAX:
            raise CatalogError(
                "bad_archive", "The package is over %s when unpacked" % size_of(UNPACKED_MAX)
            )


class _Patient:
    """Framey's host for one download, with more time than its small downloads get."""

    FETCH_S = DOWNLOAD_S

    def __init__(self, host):
        self._host = host

    def __getattr__(self, name):
        return getattr(self._host, name)


def size_of(number):
    return "%d MB" % max(1, round(number / 1e6))


@contextlib.contextmanager
def opened(package):
    """The package as an open file. package: its path, its bytes, or the file that is open already."""
    if hasattr(package, "seek"):
        yield package
        return
    with io.BytesIO(package) if isinstance(package, bytes) else open(package, "rb") as file:
        yield file


def let_go(file, written=False):
    """Give back the memory in which the system keeps this file's contents."""
    try:
        number = file.fileno()
        if written:  # Only what is on the disk can be let go.
            file.flush()
            os.fdatasync(number)
        os.posix_fadvise(number, 0, 0, os.POSIX_FADV_DONTNEED)
    except (AttributeError, io.UnsupportedOperation):
        pass  # A package in memory, or a system without this.


def pieces(source, package):
    """Read source to its end. package: the open file that it comes from."""
    kept = 0
    while piece := source.read(PIECE):
        yield piece
        kept += len(piece)
        if kept >= LET_GO:
            let_go(package)
            kept = 0


class Saved:
    """A new file for large contents. It never keeps more than LET_GO of them in memory."""

    def __init__(self, path):
        self._file, self._kept = open(path, "xb"), 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self._kept > PIECE:
            let_go(self._file, written=True)
        self._file.close()

    def write(self, piece):
        self._file.write(piece)
        self._kept += len(piece)
        if self._kept >= LET_GO:
            let_go(self._file, written=True)
            self._kept = 0


def verify(package, expected_hash):
    """Refuse anything but the exact package that was chosen. Returns its size."""
    with opened(package) as file:
        size = file.seek(0, os.SEEK_END)
        if not 0 < size <= ARCHIVE_MAX:
            raise CatalogError(
                "bad_archive", "The package is empty, or over %s" % size_of(ARCHIVE_MAX)
            )
        file.seek(0)
        digest = hashlib.sha256()
        for piece in pieces(file, file):
            digest.update(piece)
        if not hmac.compare_digest(digest.hexdigest(), expected_hash):
            raise CatalogError(
                "digest_mismatch",
                "The downloaded plugin does not match the selected catalog checksum",
            )
        try:
            fy_pkg.zip_list_ok(file)
        except fy_pkg.PkgError as error:
            raise CatalogError("bad_archive", "The package cannot be read: %s" % error)
    return size


def free(folder):
    return shutil.disk_usage(folder).free


def need_room(folder, size, what):
    """what: "download" or "unpack"."""
    left = free(folder)
    if left < size + SPARE:
        raise CatalogError(
            "storage_full",
            "To %s this plugin, the headset needs %s free, and %s is free. Nothing was changed. "
            "Free some space, then try again." % (what, size_of(size + SPARE), size_of(left)),
        )


async def download(host, url, file, headers, progress=None):
    """Fetch url into the new file. progress(done, total) is called on the way and may stop it."""

    def step(done, total=None):
        if done <= PIECE:  # The first piece says how much will come, or that nobody knows.
            coming = total if type(total) is int else ARCHIVE_MAX
            if coming > ARCHIVE_MAX:
                raise fy_net.NetError("too_large", "The package is over the limit")
            need_room(file.parent, coming, "download")
        if progress:
            progress(done, total)

    # Made here and not on the other thread: after a stop the folder goes at once, and a file that
    # appears in it at that moment would make the stop look like a failure.
    to = Saved(file)

    def fetch():
        with to:
            fy_fetch.fetch(_Patient(host), url, headers, None, ARCHIVE_MAX, step, to)

    try:
        await fy_fetch.download(fetch)
    except urllib.error.HTTPError as error:
        code = {401: "access_denied", 403: "access_denied", 429: "rate_limited"}.get(
            error.code, "network"
        )
        wait = fy_net.retry_after_seconds(error.headers.get("retry-after"))
        raise fy_net.NetError(
            code, "The server did not return the package", status=error.code, retry_after=wait
        )
    except urllib.error.URLError as error:
        raise fy_net.NetError("network", "The connection failed") from error
    except CatalogError:
        raise
    except ValueError as error:
        too_large = "too large" in str(error)
        raise fy_net.NetError(
            "too_large" if too_large else "network", "The download did not finish: %s" % error
        )


def ask_first(folder):
    """For `download`: stops one that is large, and says so. The person decides with that."""

    def step(done, total=None):
        if max(done, total or 0) <= UNASKED:
            return
        words = (
            "The download is %s" % size_of(total)
            if total
            else "The store does not say how large the download is. It can be up to %s"
            % size_of(ARCHIVE_MAX)
        )
        raise CatalogError(
            "large_download",
            "%s, and this headset has %.1f GB free. It is deleted after the check."
            % (words, free(folder) / 1e9),
        )

    return step


async def size(url, headers):
    """How large the download is, or None when the server does not say."""
    try:
        reply = await fy_net.fetch_plugin("_core", url, method="HEAD", headers=headers, timeout=5)
    except fy_net.NetError:
        return None
    said = reply["headers"].get("content-length", "") if reply["status"] == 200 else ""
    return int(said) if said.isdecimal() else None


def place(source, target):
    """Copy a prepared folder without needing its room twice: both names mean the same files."""

    def put(one, other):
        try:
            os.link(one, other)
        except OSError:  # Another disk, or one without such links.
            shutil.copy2(one, other)

    shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True, copy_function=put)


def file_in(folder):
    return Path(folder) / "package.zip"
