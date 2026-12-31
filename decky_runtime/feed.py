"""Read and check the public Decky plugin list. Nothing here downloads or installs."""

import json
import re
from collections import Counter

from fy_catalog import CATALOG_MAX as FEED_MAX
from fy_catalog import CatalogError, decode_json, validate_source_url

ROW_MAX = 512
VERSION_MAX = 100
HEX = re.compile(r"[0-9a-f]{64}\Z")
CDN = "https://cdn.tzatzikiweeb.moe/file/steam-deck-homebrew/versions/"
# The only place a picture may come from. The page never sees the address.
PICTURE = re.compile(
    r"https://cdn\.tzatzikiweeb\.moe/file/steam-deck-homebrew/artifact_images/"
    r"(?:[\w.()!',+-]|%[0-9A-Fa-f]{2}){1,400}\Z",
    re.ASCII,
)
SOURCES = {
    "decky_stable": {
        "id": "decky_stable",
        "label": "Decky Store",
        "url": "https://plugins.deckbrew.xyz/plugins",
        "format": "decky",
    },
    "decky_testing": {
        "id": "decky_testing",
        "label": "Decky Store Testing",
        "url": "https://testing.deckbrew.xyz/plugins",
        "format": "decky",
    },
}
# Somebody's own list, in the same format. Its address comes with each request.
OWN = "decky_custom"


def own_list(url):
    return {"id": OWN, "label": "Custom", "url": validate_source_url(url), "format": "decky"}


def display_text(value, limit, required=False):
    if (
        not isinstance(value, str)
        or any(not c.isprintable() for c in value)
        or (required and not value.strip())
    ):
        raise CatalogError("bad_catalog", "Decky catalog contains invalid display metadata")
    return value.strip()[:limit]


def _count(value):
    return value if type(value) is int and 0 <= value <= 10**15 else 0


def _tag(value):
    if not isinstance(value, str):
        raise CatalogError("bad_catalog", "Decky catalog tags are not valid")
    value = display_text(value, 80).casefold()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:32]


def _picture(value):
    return value if isinstance(value, str) and PICTURE.match(value) else ""


def _version(raw):
    if not isinstance(raw, dict):
        raise CatalogError("bad_catalog", "Decky catalog version is not valid")
    digest = raw.get("hash")
    if not isinstance(digest, str) or not HEX.fullmatch(digest):
        raise CatalogError("bad_catalog", "Decky catalog version has no valid SHA-256 hash")
    if not isinstance(raw.get("name"), str) or len(raw["name"]) > 80:
        raise CatalogError("bad_catalog", "Decky version label exceeds its identity limit")
    name = display_text(raw.get("name"), 80, True)
    artifact = raw.get("artifact")
    url = CDN + digest + ".zip" if artifact is None else artifact
    try:
        url = validate_source_url(url)
    except CatalogError:
        url = ""
    return {
        "name": name,
        "hash": digest,
        "created": display_text(raw.get("created", ""), 40),
        "downloads": _count(raw.get("downloads")),
        "updates": _count(raw.get("updates")),
        "artifact": url,
    }


def _plugin_id(item):
    value = item.get("id") if isinstance(item, dict) else None
    return value if type(value) is int and 1 <= value <= 9_007_199_254_740_991 else None


def _plugin(item):
    """One checked row, or None for an entry its store has hidden."""
    if "visible" in item and type(item["visible"]) is not bool:
        raise CatalogError("bad_catalog", "Decky catalog visibility is not valid")
    if item.get("visible") is False:
        return None
    versions = item.get("versions")
    if not isinstance(versions, list) or len(versions) > VERSION_MAX:
        raise CatalogError("bad_catalog", "Decky catalog version list is not valid or is too large")
    clean_versions = [_version(x) for x in versions]
    if len({(x["name"], x["hash"]) for x in clean_versions}) != len(clean_versions):
        raise CatalogError("bad_catalog", "Decky catalog contains duplicate versions")
    raw_tags = item.get("tags", [])
    if not isinstance(raw_tags, list) or len(raw_tags) > 32:
        raise CatalogError("bad_catalog", "Decky catalog tags are not valid")
    tags = list(dict.fromkeys(filter(None, (_tag(x) for x in raw_tags))))[:16]
    return {
        "id": "decky-" + str(item["id"]),
        "catalog_id": item["id"],
        "name": display_text(item.get("name"), 100, True),
        "author": display_text(item.get("author", ""), 120),
        "description": display_text(item.get("description", ""), 1000),
        "tags": tags,
        "category": tags[0] if tags else "other",
        "versions": clean_versions,
        "updated": display_text(item.get("updated", ""), 40),
        "picture": _picture(item.get("image_url")),
        "format": "decky",
    }


def parse_decky(data):
    """The readable plugins, and how many entries were left out.

    Framey does not control this list, so one bad entry must not hide the others. Every copy
    of a repeated ID goes, because nothing says which is right. A list that is cut off, too
    big or mostly unreadable is refused, which keeps the last good copy in use.
    """
    return parse_rows(decode_json(data, FEED_MAX))


def parse_rows(raw):
    if not isinstance(raw, list) or len(raw) > ROW_MAX:
        raise CatalogError("bad_catalog", "Decky catalog must be a bounded plugin list")
    count = Counter(_plugin_id(item) for item in raw)
    rows, skipped = [], 0
    for item in raw:
        try:
            if _plugin_id(item) is None or count[item["id"]] > 1:
                raise CatalogError("bad_catalog", "Decky catalog plugin ID is not valid or repeats")
            row = _plugin(item)
        except CatalogError:
            skipped += 1
            continue
        if row:
            rows.append(row)
    if skipped * 2 > len(raw):
        raise CatalogError("bad_catalog", "Most of the Decky catalog could not be read")
    return {"plugins": rows, "skipped": skipped}


def cache_bytes(catalog):
    rows = []
    for row in catalog["plugins"]:
        versions = []
        for value in row["versions"]:
            version = {"name": value["name"], "hash": value["hash"]}
            for key in ("created", "downloads", "updates"):
                if value[key]:
                    version[key] = value[key]
            if value["artifact"] != CDN + value["hash"] + ".zip":
                version["artifact"] = value["artifact"]
            versions.append(version)
        item = {"id": row["catalog_id"], "name": row["name"], "versions": versions}
        for key in ("author", "description", "tags", "updated"):
            if row[key]:
                item[key] = row[key]
        if row["picture"]:
            item["image_url"] = row["picture"]
        rows.append(item)
    return json.dumps(rows, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode(
        "utf-8"
    )
