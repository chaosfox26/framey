"""Reads what stands beside an installed plugin about the Store it came from, and the rules for such a source.

Front door: read_receipt for Framey's own Store, read_decky_receipt for Decky's, build_of for any copy. It loads nothing
for downloads or packages, because Framey's window asks it each time it opens.
"""

import re
import stat
from pathlib import Path

import fy_admin_entry
import fy_store

REPO = re.compile(
    r"https://github\.com/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})\Z"
)
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
FRAMEYS = {"source": "stable"}


class CatalogError(ValueError):
    def __init__(self, code, message):
        self.code, self.message = code, str(message)[:300]
        self.retry_after = 0
        self.more = {}  # What a page needs beside the words, such as programs to show first.
        super().__init__(self.message)


def clean_text(value, limit, field, empty=True):
    if (
        not isinstance(value, str)
        or len(value) > limit
        or any(not c.isprintable() for c in value)
        or (not empty and not value.strip())
    ):
        raise CatalogError("bad_catalog", "%s is not valid" % field)
    return value.strip()


def repository_url(value):
    value = clean_text(value, 240, "source.repository", False)
    match = REPO.fullmatch(value)
    if not match or match[1] in (".", "..") or match[2] in (".", "..") or match[2].endswith(".git"):
        raise CatalogError(
            "bad_catalog", "Package source must be a canonical GitHub repository URL"
        )
    return value


def package_path(value):
    value = clean_text(value, 200, "source.path")
    if not value:
        return ""
    pieces = value.split("/")
    if len(pieces) > 6 or any(
        not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}", x) or x in (".", "..")
        for x in pieces
    ):
        raise CatalogError("bad_catalog", "Package subdirectory is not a safe relative path")
    return value


def _receipt(path):
    """What stands beside an installed plugin about where it came from, or None."""
    marker = Path(path) / ".catalog.json"
    try:
        status = marker.lstat()
        if not stat.S_ISREG(status.st_mode) or status.st_size > 8192:
            return None
    except OSError:
        return None
    raw = fy_store.read_json(marker, None, 8192)
    if not isinstance(raw, dict) or raw.get("v") != 1 or not isinstance(raw.get("source"), dict):
        return None
    return raw


def read_decky_receipt(path):
    """Which of Decky's lists an imported plugin came from ("list", as the Store is asked for it; None: a file), its package's checksum,
    and what was known when somebody agreed to it: its author and its administrator right, or "", and the checksums of the programs that were fetched
    for it. Or None."""
    raw = _receipt(path) or {}
    source, digest = raw.get("source", {}).get("id"), raw.get("hash")
    if (
        (raw.get("format"), raw.get("id")) != ("decky", Path(path).name)
        or source not in ("decky_stable", "decky_testing", "decky_custom", "decky_file")
        or not isinstance(digest, str)
    ):
        return None
    where = {"source": source}
    if source == "decky_file":  # A person brought it as a file, and no list has it.
        where = None
    if source == "decky_custom":
        where = {**list_of({"source": "custom", "url": raw["source"].get("url")}), "source": source}
        if "url" not in where:
            return None
    author, programs, right = raw.get("author"), raw.get("programs"), raw.get("administrator")
    return {
        "source": source,
        "list": where,
        "hash": digest,
        "author": author if isinstance(author, str) else "",
        "administrator": right if isinstance(right, str) else "",
        "programs": [x for x in programs if isinstance(x, str)] if type(programs) is list else [],
    }


def list_of(raw):
    """The list a receipt names, as the Store is asked for it: {"source"}, and {"url"} for somebody's own one.
    Framey's own list when it names none, as earlier versions did, or none that can be."""
    raw = raw if isinstance(raw, dict) else {}
    if raw.get("source") == "custom":
        # Only here, so that a window that opens does not load this for the plugins of Framey's own list.
        from fy_catalog_format import validate_source_url

        try:
            return {"source": "custom", "url": validate_source_url(raw.get("url"))}
        except (CatalogError, TypeError, AttributeError):
            return dict(FRAMEYS)
    return {"source": "testing"} if raw.get("source") == "testing" else dict(FRAMEYS)


def read_receipt(path):
    """Which entry of Framey's own Store a plugin came from, or None. "list" is the only one that may update it,
    and "named" is False when the receipt does not say which that is.
    "administrator" and "supported" as that entry said them; "" and False when it did not, or when this Framey
    cannot read it."""
    raw = _receipt(path)
    if raw is None:
        return None
    try:
        src = raw["source"]
        if (
            not isinstance(raw.get("id"), str)
            or not fy_store.PLUGIN_ID.fullmatch(raw["id"])
            or not isinstance(src.get("commit"), str)
            or not COMMIT.fullmatch(src["commit"])
        ):
            return None
        where = list_of(raw.get("list"))
        return {
            "id": raw["id"],
            "source": {
                "repository": repository_url(src["repository"]),
                "commit": src["commit"],
                "path": package_path(src.get("path", "")),
            },
            "administrator": _wants(raw.get("administrator", "")),
            "supported": raw.get("supported") is True,
            "list": where,
            "named": raw.get("list") == where,
        }
    except (CatalogError, KeyError, TypeError):
        return None


def _wants(raw):
    try:
        fy_admin_entry.check(raw)
    except ValueError:
        return ""
    return raw


def build_of(folder):
    """What names exactly the code of this copy: its package or its commit. "" when nothing does."""
    if decky := read_decky_receipt(Path(folder)):
        return decky["hash"]
    if receipt := read_receipt(folder):
        return receipt["source"]["commit"]
    try:
        return (Path(folder) / ".version").read_text().strip()
    except (OSError, ValueError):
        return ""
