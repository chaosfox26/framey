"""Read and check a Framey catalog. Nothing here downloads, saves or installs."""

import hashlib
import ipaddress
import json
import math
import re
import stat
import urllib.parse
from pathlib import Path

import fy_net
import fy_pkg
import fy_store

CATALOG_MAX = 524288
PLUGIN_MAX = 200
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,31}\Z")
REPO = re.compile(
    r"https://github\.com/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})\Z"
)
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
ENTRY_KEYS = frozenset(
    (
        "id",
        "name",
        "version",
        "description",
        "category",
        "tags",
        "license",
        "homepage",
        "channel",
        "updated",
        "kind",
        "platform",
        "api",
        "framey",
        "source",
        "artifact",
    )
)


class CatalogError(ValueError):
    def __init__(self, code, message):
        self.code, self.message = code, str(message)[:300]
        self.retry_after = 0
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


def _object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise CatalogError("bad_catalog", "Catalog has duplicate JSON fields")
        out[key] = value
    return out


def _constant(_):
    raise CatalogError("bad_catalog", "Catalog contains a non-finite number")


def _float(value):
    out = float(value)
    if not math.isfinite(out):
        _constant(value)
    return out


def decode_json(data, limit=CATALOG_MAX):
    if not isinstance(data, (bytes, str)):
        raise CatalogError("bad_catalog", "Catalog must be UTF-8 JSON")
    try:
        raw = data.encode("utf-8") if isinstance(data, str) else data
        if len(raw) > limit:
            raise CatalogError("too_large", "Catalog is too large")
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_object,
            parse_constant=_constant,
            parse_float=_float,
        )
    except (UnicodeError, ValueError, RecursionError) as e:
        if isinstance(e, CatalogError):
            raise
        raise CatalogError("bad_catalog", "Catalog is not valid UTF-8 JSON")
    stack = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > 32:
            raise CatalogError("bad_catalog", "Catalog is nested too deeply")
        if isinstance(item, dict):
            stack.extend((x, depth + 1) for x in item.values())
        elif isinstance(item, list):
            stack.extend((x, depth + 1) for x in item)
    return value


def validate_source_url(url):
    try:
        scheme, host, port, _ = fy_net._target(url, False)
        parsed = urllib.parse.urlsplit(url)
        if scheme != "https" or port != 443 or parsed.query or parsed.fragment:
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not fy_net.is_public(address):
            raise ValueError
        if host.casefold() == "localhost" or host.casefold().endswith((".localhost", ".local")):
            raise ValueError
        authority = "[" + host.lower() + "]" if ":" in host else host.lower()
        return urllib.parse.urlunsplit(("https", authority, parsed.path or "/", "", ""))
    except (ValueError, fy_net.NetError):
        raise CatalogError(
            "bad_source", "Use a public HTTPS catalog URL without credentials, query or fragment"
        )


def repository_url(value):
    value = clean_text(value, 240, "source.repository", False)
    match = REPO.fullmatch(value)
    if not match or match[1] in (".", "..") or match[2] in (".", "..") or match[2].endswith(".git"):
        raise CatalogError(
            "bad_catalog", "Package source must be a canonical GitHub repository URL"
        )
    return value


def _path(value):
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


def _entry(raw):
    if not isinstance(raw, dict) or set(raw) - ENTRY_KEYS:
        raise CatalogError("bad_catalog", "Catalog entry has unknown or invalid fields")
    pid = raw.get("id")
    if not isinstance(pid, str) or not fy_pkg.ID.fullmatch(pid) or pid in ("_core", "_loader"):
        raise CatalogError("bad_catalog", "Catalog plugin ID is not valid")
    kind = raw.get("kind", "plugin")
    if kind not in ("plugin", "setup"):
        raise CatalogError("bad_catalog", "Catalog entry kind is not valid")
    source = raw.get("source")
    if not isinstance(source, dict) or set(source) - {"repository", "commit", "path"}:
        raise CatalogError("bad_catalog", "Package source is not valid")
    src = {"repository": repository_url(source.get("repository")), "commit": "", "path": ""}
    if kind == "plugin":
        sha = source.get("commit")
        if not isinstance(sha, str) or not COMMIT.fullmatch(sha):
            raise CatalogError("bad_catalog", "Package source requires an immutable full commit")
        src.update(commit=sha, path=_path(source.get("path", "")))
    elif source.get("commit") or source.get("path"):
        raise CatalogError(
            "bad_catalog", "Setup listings cannot declare installable package sources"
        )
    version = clean_text(raw.get("version", ""), 40, "version")
    if kind == "plugin" and fy_pkg.parse_version(version) is None:
        raise CatalogError("bad_catalog", "Package version is not valid")
    category = raw.get("category", "other")
    if not isinstance(category, str) or not SLUG.fullmatch(category):
        raise CatalogError("bad_catalog", "Catalog category is not valid")
    tags = raw.get("tags", [])
    if (
        not isinstance(tags, list)
        or len(tags) > 8
        or not all(isinstance(x, str) and SLUG.fullmatch(x) for x in tags)
        or len(set(tags)) != len(tags)
    ):
        raise CatalogError("bad_catalog", "Catalog tags are not valid")
    channel = raw.get("channel", "stable")
    if channel not in ("stable", "testing"):
        raise CatalogError("bad_catalog", "Catalog channel is not valid")
    manifest = {
        k: raw[k] for k in ("id", "name", "version", "platform", "api", "framey") if k in raw
    }
    if isinstance(raw.get("framey"), dict) and set(raw["framey"]) - {"min", "max"}:
        raise CatalogError("bad_catalog", "Framey compatibility has unknown fields")
    checked = fy_pkg.normalize_manifest(manifest)
    if not checked["ok"]:
        raise CatalogError("bad_catalog", "Catalog compatibility fields are not valid")
    out = {
        "id": pid,
        "name": clean_text(raw.get("name"), 80, "name", False),
        "version": version,
        "description": clean_text(raw.get("description", ""), 600, "description"),
        "category": category,
        "tags": list(tags),
        "license": clean_text(raw.get("license", ""), 80, "license"),
        "homepage": clean_text(raw.get("homepage", src["repository"]), 400, "homepage"),
        "channel": channel,
        "updated": clean_text(raw.get("updated", ""), 40, "updated"),
        "kind": kind,
        "source": src,
    }
    if out["homepage"]:
        out["homepage"] = validate_source_url(out["homepage"])
    for key in ("platform", "api", "framey"):
        if key in raw:
            out[key] = raw[key]
    artifact = raw.get("artifact")
    if artifact is not None:
        if (
            kind != "plugin"
            or not isinstance(artifact, dict)
            or set(artifact) != {"sha256", "size"}
        ):
            raise CatalogError("bad_catalog", "Package artifact metadata is not valid")
        sha, size = artifact["sha256"], artifact["size"]
        if (
            not isinstance(sha, str)
            or not HEX.fullmatch(sha)
            or type(size) is not int
            or not 1 <= size <= fy_pkg.ARCHIVE_MAX
        ):
            raise CatalogError("bad_catalog", "Package artifact hash or size is not valid")
        out["artifact"] = {"sha256": sha, "size": size}
    return out


def parse_catalog(data):
    return normalize_catalog(decode_json(data))


def normalize_catalog(raw):
    if (
        not isinstance(raw, dict)
        or set(raw) - {"schema", "name", "plugins"}
        or type(raw.get("schema")) is not int
        or raw["schema"] != 1
    ):
        raise CatalogError("bad_catalog", "Catalog schema is not supported")
    plugins = raw.get("plugins")
    if not isinstance(plugins, list) or len(plugins) > PLUGIN_MAX:
        raise CatalogError("bad_catalog", "Catalog must contain at most %d entries" % PLUGIN_MAX)
    out, seen = [], set()
    for row in plugins:
        item = _entry(row)
        if item["id"] in seen:
            raise CatalogError("bad_catalog", "Catalog contains duplicate plugin IDs")
        seen.add(item["id"])
        out.append(item)
    return {
        "schema": 1,
        "name": clean_text(raw.get("name", "Plugin catalog"), 80, "catalog name", False),
        "plugins": out,
    }


def encode_json(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )


def visible(entry, source):
    if source["id"] == "testing":
        return True
    if entry["channel"] == "testing":
        return False
    version = fy_pkg.parse_version(entry["version"])
    return not (version and version.prerelease)


def fingerprint(source, entry):
    return hashlib.sha256(encode_json({"source": source, "entry": entry}).encode()).hexdigest()


def read_receipt(path):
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
    try:
        src = raw["source"]
        if (
            not isinstance(raw.get("id"), str)
            or not fy_pkg.ID.fullmatch(raw["id"])
            or not isinstance(src.get("commit"), str)
            or not COMMIT.fullmatch(src["commit"])
        ):
            return None
        return {
            "id": raw["id"],
            "source": {
                "repository": repository_url(src["repository"]),
                "commit": src["commit"],
                "path": _path(src.get("path", "")),
            },
        }
    except (CatalogError, KeyError, TypeError):
        return None
