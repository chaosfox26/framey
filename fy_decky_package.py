"""Checks a downloaded Decky runtime release and puts its files in place.

fy_decky_rules says what is sound, and fy_decky_manager owns the folders and the saved state.
This file is loaded only for a download.
"""

import contextlib
import io
import os
from pathlib import Path
import re
import stat
import tempfile
import zipfile

import fy_decky_rules as rules


def release(raw, core_api=1):
    value = rules.parse_json(raw)
    rules.only_fields(value, "schema version archive manifest_sha256")
    rules.need(type(value["schema"]) is int and value["schema"] == 1, "release_schema")
    archive = value["archive"]
    rules.only_fields(archive, "url sha256 size")
    record = rules.check_record(
        dict(
            version=value["version"],
            archive_sha256=archive["sha256"],
            manifest_sha256=value["manifest_sha256"],
            manager_api=1,
            core_api=core_api,
            compat_profile=1,
        )
    )
    rules.need(
        type(archive["size"]) is int and 0 < archive["size"] <= rules.ARCHIVE_MAX, "archive_size"
    )
    prefix = r"https://github\.com/chaosfox26/framey/releases/download/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/decky-runtime-"
    rules.need(
        type(archive["url"]) is str
        and re.fullmatch(prefix + re.escape(record["version"]) + r"\.zip", archive["url"]),
        "release_origin",
    )
    return value, record


def unpack(raw, release, record, platform, core_api):
    archive = release["archive"]
    rules.need(
        type(raw) is bytes
        and len(raw) == archive["size"]
        and rules.sha256(raw) == archive["sha256"],
        "archive_digest",
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as package:
        entries = package.infolist()
        rules.need(
            len(entries) <= rules.COUNT_MAX + 1
            and sum(p.file_size for p in entries) <= rules.TOTAL_MAX,
            "archive_bounds",
        )
        files = {}
        for item in entries:
            name = item.filename
            rules.need(
                not item.flag_bits & 1
                and name == item.orig_filename
                and name.startswith("decky_runtime/"),
                "archive_layout",
            )
            rules.need(
                item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                "archive_compression",
            )
            relative = name[len("decky_runtime/") :]
            rules.member_name(relative)
            rules.need(
                not item.is_dir()
                and relative not in files
                and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG),
                "archive_member",
            )
            rules.need(
                item.file_size
                <= (rules.MANIFEST_MAX if relative == "manifest.json" else rules.FILE_MAX),
                "member_size",
            )
            files[relative] = package.read(item)
    rules.need(
        "manifest.json" in files
        and rules.sha256(files["manifest.json"]) == record["manifest_sha256"],
        "manifest_digest",
    )
    manifest = rules.check_manifest(files["manifest.json"], platform, core_api)
    rules.need(
        manifest["version"] == record["version"]
        and set(files) == set(manifest["files"]) | {"manifest.json"},
        "archive_surface",
    )
    rules.need(
        all(rules.sha256(files[n]) == digest for n, digest in manifest["files"].items()),
        "member_digest",
    )
    return manifest, files


def install(state, raw, release, record):
    archive = release["archive"]
    rules.need(
        len(raw) == archive["size"] and rules.sha256(raw) == archive["sha256"], "archive_digest"
    )
    host = state.host()
    _, files = unpack(raw, release, record, host.PLATFORM, host.API_GENERATION)
    versions = rules.owned_folder(state.base / "versions", create=True)
    destination = state.revision(record)
    if os.path.lexists(destination):
        if state.usable(record):
            return
        state.erase(destination)  # Damaged; the verified download replaces it.
    with contextlib.suppress(OSError, ValueError):  # Only wasted space, so never a reason to stop.
        state.clear_stages()
    stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=state.base))
    try:
        for name, value in files.items():
            target = stage / name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
            with os.fdopen(fd, "wb") as stream:
                stream.write(value)
                stream.flush()
                os.fsync(stream.fileno())
        state.verify(record, stage)
        for folder, _, _ in os.walk(stage):
            if Path(folder) != stage:
                os.chmod(folder, 0o500)
        os.rename(stage, destination)
        os.chmod(destination, 0o500)
        fd = os.open(versions, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if stage.exists():
            state.erase(stage)
