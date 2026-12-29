"""Says whether Decky support's files, records and saved state are sound.

It uses no other part of Framey and starts nothing. A plugin's helper loads only this file to
check what it was given; the parts of the service share it, so all of them judge alike.
Checking hashes shows that files are whole. It does not say who made them.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

METADATA_URL = "https://raw.githubusercontent.com/chaosfox26/framey/main/decky-runtime-release.json"
HOSTS = (
    "raw.githubusercontent.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)
ARCHIVE_MAX, FILE_MAX, TOTAL_MAX, COUNT_MAX = 20_000_000, 5_000_000, 64_000_000, 512
STATE_MAX, MANIFEST_MAX = 8192, 262144
HEX = re.compile(r"[0-9a-f]{64}\Z")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?\Z")
PLATFORMS = frozenset(("linux-aarch64", "linux-x86_64"))
WORDS = dict(
    archive_digest="The Decky download was damaged or incomplete. Try again.",
    not_published="Decky support is not available for download yet.",
    download_size="The Decky download was larger than expected, so it was not used.",
    member_digest="Some Decky support files are damaged. Turn Decky support on to download them again. If it is on now, turn it off first.",
    manifest_digest="Some Decky support files are damaged. Turn Decky support on to download them again. If it is on now, turn it off first.",
    missing_file="Some Decky support files are missing. Turn Decky support on to download them again. If it is on now, turn it off first.",
    core_abi="This version of Decky support was made for a different Framey version.",
    runtime_platform="This version of Decky support does not work on this device.",
    runtime_missing="Decky support is not installed. Switch it on to download it.",
    runtime_disabled="Decky support is switched off.",
    state_unreadable="The saved Decky settings could not be read, so nothing was changed.",
    descriptor_retired="Decky support was changed or switched off, so this plugin has to start again.",
    stale_generation="Decky support was changed while this was running.",
    manager_unavailable="Part of Decky support is missing from Framey. Repair Framey to get it back.",
    runtime_abi="This copy of Decky support was made for another Framey. Turn Decky support on to download the right one.",
    release_version="The newest Decky support has a version number Framey cannot read, so nothing was changed.",
    download_busy="Earlier downloads are still ending. Try again in a minute.",
    download_unavailable="The part of Framey that downloads Decky support is missing. Repair Framey to get it back.",
    updater_unavailable="The Decky updater is missing. Repair Framey to get it back.",
)
UNKNOWN = "Decky support ran into a problem Framey has no words for: %s."
_HOMES = {}  # The HOME a worker had when its descriptor first passed, by state file.
_VERIFIED = {}  # What verify_revision already hashed: manifest and file stamps.


class RuntimeError(ValueError):
    """Has the name of Python's own error: always write rules.RuntimeError, never import it bare."""

    def __init__(self, code, message=None):
        self.code, self.message = code, str(message or WORDS.get(code) or UNKNOWN % code)[:300]
        super().__init__(self.message)


def need(value, code):
    if not value:
        raise RuntimeError(code)


def only_fields(value, names):
    need(type(value) is dict and set(value) == set(names.split()), "closed_fields")


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result, "duplicate_json_key")
            result[key] = value
        return result

    def bad(_):
        raise RuntimeError("nonfinite_json")

    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise RuntimeError("bad_json", str(error)) from None


def to_json(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf8")


def read_file(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        meta = os.fstat(fd)
        need(
            stat.S_ISREG(meta.st_mode)
            and meta.st_nlink == 1
            and meta.st_uid == os.getuid()
            and meta.st_size <= limit,
            "bounded_regular_file",
        )
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(meta.st_size + 1)  # Reading `limit` would reserve all of it.
        need(len(raw) == meta.st_size and len(raw) <= limit, "file_changed")
        return raw
    finally:
        os.close(fd)


def owned_folder(path, create=False):
    path = Path(path)
    need(path.is_absolute() and path == Path(os.path.normpath(path)), "absolute_owned_path")
    for parent in reversed((path, *path.parents)):
        if not parent.exists():
            need(create, "missing_directory")
            parent.mkdir(mode=0o700)
        meta = parent.lstat()
        need(stat.S_ISDIR(meta.st_mode), "directory_alias")
    need(path.stat().st_uid == os.getuid(), "directory_owner")
    return path


def member_name(name):
    need(
        type(name) is str and len(name) <= 240 and not name.startswith("/") and "\\" not in name,
        "relative_member",
    )
    parts = name.split("/")
    need(
        all(p not in ("", ".", "..") and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", p) for p in parts),
        "relative_member",
    )
    return name


def check_record(value):
    if value is None:
        return None
    only_fields(value, "version archive_sha256 manifest_sha256 manager_api core_api compat_profile")
    need(
        type(value["version"]) is str
        and len(value["version"]) <= 40
        and VERSION.fullmatch(value["version"]),
        "runtime_version",
    )
    need(
        all(
            type(value[k]) is str and HEX.fullmatch(value[k])
            for k in ("archive_sha256", "manifest_sha256")
        ),
        "runtime_digest",
    )
    need(
        all(type(value[k]) is int and value[k] == 1 for k in ("manager_api", "compat_profile"))
        # Saved as it was; verify_revision compares it with the Framey that is running.
        and type(value["core_api"]) is int
        and 0 < value["core_api"] < 2**31,
        "runtime_abi",
    )
    return dict(value)


def empty_state():
    return dict(schema=1, enabled=False, generation=0, installed=None, previous=None)


def read_state(path):
    if not os.path.lexists(path):
        return empty_state()
    value = parse_json(read_file(path, STATE_MAX))
    only_fields(value, "schema enabled generation installed previous")
    need(
        type(value["schema"]) is int and value["schema"] == 1 and type(value["enabled"]) is bool,
        "state_schema",
    )
    need(
        type(value["generation"]) is int and 0 <= value["generation"] < 2**53 - 1,
        "state_generation",
    )
    value["installed"], value["previous"] = (
        check_record(value["installed"]),
        check_record(value["previous"]),
    )
    need(not value["enabled"] or value["installed"] is not None, "state_missing_revision")
    return value


def this_platform():
    return (
        sys.platform
        + "-"
        + {"arm64": "aarch64", "AMD64": "x86_64"}.get(os.uname().machine, os.uname().machine)
    )


def check_manifest(raw, platform, core_api):
    manifest = parse_json(raw)
    only_fields(manifest, "schema version manager_api core_api compat_profile platform files")
    need(type(manifest["schema"]) is int and manifest["schema"] == 1, "manifest_schema")
    check_record(
        {k: manifest[k] for k in ("version", "manager_api", "core_api", "compat_profile")}
        | dict(archive_sha256="0" * 64, manifest_sha256="0" * 64)
    )
    need(type(core_api) is int and manifest["core_api"] == core_api, "core_abi")
    targets = manifest["platform"]
    need(
        type(targets) is list
        and targets
        and all(type(p) is str and p in PLATFORMS for p in targets)
        and len(set(targets)) == len(targets)
        and platform in targets,
        "runtime_platform",
    )
    files = manifest["files"]
    need(
        type(files) is dict
        and 2 <= len(files) <= COUNT_MAX
        and {"runtime.py", "__init__.py"} <= set(files),
        "runtime_surface",
    )
    for name, digest in files.items():
        member_name(name)
        need(
            name != "manifest.json" and type(digest) is str and HEX.fullmatch(digest),
            "member_digest",
        )
        need(
            not name.endswith((".pyc", ".pth", ".so", ".pyd", ".dll", ".exe")),
            "runtime_source_only",
        )
    return manifest


def _stamp(meta):
    return (
        meta.st_dev,
        meta.st_ino,
        meta.st_mode,
        meta.st_nlink,
        meta.st_uid,
        meta.st_size,
        meta.st_mtime_ns,
        meta.st_ctime_ns,
    )


def verify_revision(root, manifest_sha256, *, platform=None, core_api=1, reread=False):
    """Verify the fixed source package, never import/execute it.

    Callers must obtain root from the core manager/parent descriptor, not plugin
    arguments. The complete directory closure is checked without following links.

    Every plugin call comes through here, so contents already hashed are not read again
    while Linux reports the file unchanged. Its change time (ctime) cannot be put back,
    and a file changed within the last second is always read, as its time may not differ yet.

    One small gap is left: a program that had a file open for writing through its own memory
    (mmap) before this check can change it afterwards, and Linux may note the new time late or
    not at all. Such a program already runs as the same user and could change Framey itself, so
    it gains nothing. `reread` closes the gap where it is cheap: each time Decky is switched on.
    """
    root = owned_folder(root)
    need(type(manifest_sha256) is str and HEX.fullmatch(manifest_sha256), "manifest_digest")
    platform = platform or this_platform()
    key = (str(root), manifest_sha256, platform, core_api)
    nothing = None, (), {}
    manifest, directories, known = nothing if reread else _VERIFIED.get(key, nothing)
    settled = time.time_ns() - 1_000_000_000
    seen, total = {}, 0

    def checked(path, relative, meta, digest):
        """The file's bytes if it had to be read, else None."""
        stamp = seen[relative] = _stamp(meta)
        if known.get(relative) == stamp:
            return None
        raw = read_file(path, MANIFEST_MAX if relative == "manifest.json" else FILE_MAX)
        need(
            sha256(raw) == digest,
            "manifest_digest" if relative == "manifest.json" else "member_digest",
        )
        return raw

    index = root / "manifest.json"
    raw = checked(index, "manifest.json", index.lstat(), manifest_sha256)
    if raw is not None:
        manifest = check_manifest(raw, platform, core_api)
        directories = {str(p) for name in manifest["files"] for p in Path(name).parents} - {"."}
    prefix = len(str(root)) + 1
    for folder, names, leaves in os.walk(root, followlinks=False):
        for name in names + leaves:
            path = os.path.join(folder, name)
            relative = path[prefix:]
            meta = os.lstat(path)
            if stat.S_ISDIR(meta.st_mode):
                need(relative in directories, "unexpected_directory")
                continue
            need(stat.S_ISREG(meta.st_mode), "runtime_alias")
            need(relative == "manifest.json" or relative in manifest["files"], "unexpected_file")
            total += meta.st_size
            need(total <= TOTAL_MAX, "expanded_size")
            if relative != "manifest.json":
                checked(path, relative, meta, manifest["files"][relative])
    need(set(seen) == set(manifest["files"]) | {"manifest.json"}, "missing_file")
    if len(_VERIFIED) >= 8:
        _VERIFIED.clear()
    _VERIFIED[key] = manifest, directories, {n: s for n, s in seen.items() if s[-1] < settled}
    return manifest


def validate_worker_descriptor(descriptor, *, home=None, platform=None, core_api=None):
    """Validate the parent-issued fixed runtime descriptor before worker imports.

    SDK callers never accept this object from plugin call arguments. The default
    HOME binding is the worker's owned environment; tests may supply owned HOME. It is read
    before any plugin code runs and then kept: some plugins point HOME at a Steam Deck's folder.
    """
    only_fields(descriptor, "schema root manifest_sha256 generation version state_path")
    need(type(descriptor["schema"]) is int and descriptor["schema"] == 1, "descriptor_schema")
    need(
        type(descriptor["generation"]) is int and 0 <= descriptor["generation"] < 2**53 - 1,
        "descriptor_generation",
    )
    need(
        all(
            type(descriptor[k]) is str for k in ("root", "manifest_sha256", "version", "state_path")
        ),
        "descriptor_fields",
    )
    if home is None:
        home = _HOMES.get(descriptor["state_path"]) or Path.home()
    home = owned_folder(Path(home))
    path = home / ".config/framey/decky-runtime.json"
    need(descriptor["state_path"] == str(path), "descriptor_state_path")
    _HOMES[str(path)] = home
    owned_folder(path.parent)
    state = read_state(path)
    record = state["installed"]
    need(
        state["enabled"] and record is not None and state["generation"] == descriptor["generation"],
        "descriptor_retired",
    )
    need(
        record["version"] == descriptor["version"]
        and record["manifest_sha256"] == descriptor["manifest_sha256"],
        "descriptor_revision",
    )
    root = home / ".local/share/framey/runtimes/decky/versions" / record["archive_sha256"]
    need(descriptor["root"] == str(root), "descriptor_root")
    manifest = verify_revision(
        root,
        record["manifest_sha256"],
        platform=platform,
        core_api=record["core_api"] if core_api is None else core_api,
    )
    need(manifest["version"] == record["version"], "descriptor_version")
    return manifest
