#!/usr/bin/env python3
"""Offline, opt-in importer for Framey's experimental Decky compatibility profile."""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import tempfile
import zipfile
import zlib
from collections.abc import Mapping

import fy_pkg
from fy_catalog import CatalogError
from .catalog import inspect_archive, package_entries
from . import headers, programs, scripts, wrapper
from .package import Saved, need_room, opened, pieces
from .compat import decky_flags, steam_door

ROOT = Path(__file__).resolve().parent
PIECE = 65536
# Not the fault of the package: the same one can go well next time.
PASSING = ("read_failed", "digest_mismatch")
PAGE_MAX = 5_000_000  # The page is read whole, unlike the other files.


class ImportError(ValueError):
    def __init__(self, message, code="decky_import"):
        super().__init__(message)
        self.code = code


class _Files(Mapping):
    """The package's files by path, read only when asked for, so they are never all in memory.

    Only what `package_entries` counts is here. `left_out` says how many files are not: nothing
    has checked those, so they are never opened.
    """

    def __init__(self, file):
        """file: the package, open and already verified. It has to stay open."""
        self._file = file
        self._archive = zipfile.ZipFile(self._file)
        self._entries = package_entries(self._archive)
        packed = sum(not info.is_dir() for info in self._archive.infolist())
        self.left_out = packed - len(self._entries)
        for info in self._entries.values():
            for _ in self._pieces(info):
                pass  # Reading to the end checks the file; a damaged one raises.

    def _pieces(self, info):
        with self._archive.open(info) as source:
            yield from pieces(source, self._file)

    def __getitem__(self, name):
        return self._archive.read(self._entries[name])

    def start(self, name, size):
        with self._archive.open(self._entries[name]) as source:
            return source.read(size)

    def size(self, name):
        return self._entries[name].file_size

    def __iter__(self):
        return iter(self._entries)

    def __len__(self):
        return len(self._entries)

    def __contains__(self, name):
        return name in self._entries

    def runnable(self, name):
        info = self._entries[name]
        with self._archive.open(info) as source:
            start = source.read(scripts.START)
        return headers.made_for(start) == programs.HERE or scripts.may_run(info, start)

    def copy(self, name, output):
        """Write one file to disk in pieces; returns its SHA-256."""
        digest = hashlib.sha256()
        with Saved(output) as target:
            for piece in self._pieces(self._entries[name]):
                digest.update(piece)
                target.write(piece)
        return digest.hexdigest()


def _contents(file, digest):
    """file stays open until all is copied, so what was checked is what gets installed."""
    try:
        assessment = inspect_archive(file, digest)
        files = _Files(file)
        manifest = fy_pkg._loads(files["plugin.json"])
        package = fy_pkg._loads(files.get("package.json", b"{}"))
    except (
        CatalogError,
        fy_pkg.PkgError,
        ValueError,
        KeyError,
        zipfile.BadZipFile,
        zlib.error,
    ) as error:
        if isinstance(error, CatalogError) and error.code in PASSING:
            raise ImportError(error.message, error.code) from error
        raise ImportError(
            "The selected Decky package could not be verified", "bad_package"
        ) from error
    if not isinstance(manifest, dict) or not isinstance(package, dict):
        raise ImportError("Package metadata must be objects", "bad_metadata")
    return assessment, files, manifest, package


def inspect_package(data, expected_hash):
    """Read complete verified archive entries without importing or evaluating code."""
    with opened(data) as file:
        return _report(_contents(file, expected_hash), expected_hash)


# What Framey lacks, by the numbers of frontend/known.js, and the words in a page that need it. Read in the 121 pages of
# Decky's store: no plugin that worked in the test room has the first, and some with the second worked in part.
LACKS = {
    "7": re.compile(rb"\b(?:addPatch|addGlobalComponent|injectCssIntoTab|executeInTab)\("),
    "5": re.compile(rb"\b(?:appStore|appDetailsStore|collectionStore)\b"),
}


def look(data, expected_hash):
    """What inspect_package says, and what a person should know before a package from elsewhere goes in."""
    with opened(data) as file:
        contents = _contents(file, expected_hash)
        report, files, here = _report(contents, expected_hash), contents[1], contents[0]["programs"]
        page = files.get("dist/index.js", b"") if report["eligible"] else b""
        try:
            page.decode(
                "utf-8"
            )  # _put asks for it too, and a person should hear of it before the press.
        except UnicodeError:
            report = {**report, "eligible": False, "reasons": ["Its page is not UTF-8 text"]}
        return {
            **report,
            "author": contents[2].get("author"),
            "programs": {k: here[k] for k in ("needs", "words")},
            "lacks": [step for step, words in LACKS.items() if words.search(page)],
        }


def _report(contents, expected_hash):
    assessment, files, manifest, package = contents
    here = assessment["programs"]
    decision = decky_flags.decide(manifest.get("flags", []), expected_hash, manifest.get("name"))
    reasons = []
    name, version = manifest.get("name"), package.get("version")
    if not isinstance(name, str) or not name.strip() or len(name) > 100:
        reasons.append("A bounded plugin name is required")
    if fy_pkg.parse_version(version) is None:
        reasons.append("A valid package version is required")
    api = manifest.get("api_version", 0)
    if type(api) is not int or api not in (0, 1, 2):
        reasons.append("This backend API version is not supported by the initial profile")
    if not decision["allowed"]:
        reasons.append(decision["note"])
    if assessment["steam_door"] and not steam_door.framey_asks():
        reasons.append(steam_door.NOTE)
    if here["why"]:
        reasons.append(here["why"])
    if not assessment["has_frontend"]:
        reasons.append("An original dist/index.js frontend is required")
    elif files.size("dist/index.js") > PAGE_MAX:
        reasons.append("Its page is over 5 MB, which is the most that Framey opens")
    frontend_format = "esm" if package.get("type") == "module" else "iife"
    module_graph = build_module_graph_profile(files, frontend_format)
    if module_graph["state"] == "unsupported":
        reasons.append(
            "The native module graph is unsupported: " + ", ".join(module_graph["reasons"])
        )
    return {
        "name": name,
        "version": version,
        "sha256": expected_hash,
        "frontend_format": frontend_format,
        "module_graph": module_graph,
        "backend_api": api,
        "has_backend": assessment["has_backend"],
        "eligible": not reasons,
        "state": "experimental" if not reasons else "unsupported",
        "reasons": reasons,
        "note": programs.note(decision["note"], here["translated"]) if decision["allowed"] else "",
        # Without a helper there is nothing that could run as administrator.
        "administrator": decision["right"] if assessment["has_backend"] else "",
        "runtime_verified": False,
        "native_binary_count": assessment["native_binary_count"],
        "architecture": assessment["architecture"],
        "unverified": ["Plugin panel behavior", "Steam page integration", "Headset interaction"],
        "not_executed": True,
    }


def build_module_graph_profile(files, frontend_format):
    """Describe the bounded native ESM subset without parsing or changing source bytes."""
    limits = {"files": 64, "file_bytes": 2 * 1024 * 1024, "total_bytes": 8 * 1024 * 1024}
    candidates = [
        path
        for path in files
        if path.startswith("dist/") and re.search(r"\.[cm]?js(?:[?#].*)?$", path, re.IGNORECASE)
    ]
    required = frontend_format == "esm" and len(candidates) > 1
    profile = {
        "profile": 1,
        "required": required,
        "state": "not_required",
        "entry": "dist/index.js",
        "files": {},
        "file_count": 0,
        "total_bytes": 0,
        "limits": limits,
        "reasons": [],
        "unsupported_paths": [],
    }
    if not required:
        return profile
    path_pattern = re.compile(
        r"dist/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.js\Z"
    )
    for path in sorted(candidates):
        if (
            len(path) > 512
            or not path_pattern.fullmatch(path)
            or any(part in ("", ".", "..") for part in path.split("/"))
        ):
            profile["unsupported_paths"].append(path)
            continue
        value = wrapper.start_of(files, path, limits["file_bytes"] + 1)
        profile["files"][path] = hashlib.sha256(value).hexdigest()
        profile["total_bytes"] += len(value)
        if len(value) > limits["file_bytes"] and "module_bytes_limit" not in profile["reasons"]:
            profile["reasons"].append("module_bytes_limit")
    profile["file_count"] = len(profile["files"])
    if profile["unsupported_paths"]:
        profile["reasons"].append("unsupported_module_path")
    if profile["entry"] not in profile["files"]:
        profile["reasons"].append("missing_entry")
    if len(candidates) > limits["files"]:
        profile["reasons"].append("module_count_limit")
    if profile["total_bytes"] > limits["total_bytes"]:
        profile["reasons"].append("total_bytes_limit")
    profile["state"] = "unsupported" if profile["reasons"] else "experimental"
    return profile


def let_run(root, name):
    """Let the owner run one copied file. The right goes to a file of the package, never a link's."""
    path = root.joinpath(*name.split("/"))
    if path.resolve() != root.resolve().joinpath(*name.split("/")) or not path.is_file():
        raise ImportError("A program in this package is a link, not a file", "linked_program")
    path.chmod(0o755)


def import_plugin(data, expected_hash, destination, pid, brought=None):
    """Wrap a verified original archive as an explicit experimental Framey module.

    brought: the files that programs.fetch returned, by path; each takes its place in the plugin.
    """
    if (
        not isinstance(pid, str)
        or not fy_pkg.ID.fullmatch(pid)
        or pid in fy_pkg.RESERVED_PLUGIN_IDS
    ):
        raise ImportError("Choose a valid, non-reserved Framey plugin id", "bad_id")
    dest = Path(destination).absolute()
    if any(path.is_symlink() for path in (dest, *dest.parents)):
        raise ImportError("The destination cannot contain symbolic links", "linked_output")
    if os.path.lexists(dest) or not dest.parent.is_dir():
        raise ImportError(
            "The destination must be new and its parent must exist", "existing_output"
        )
    with opened(data) as file:
        contents = _contents(file, expected_hash)
        need_room(dest.parent, contents[0]["unpacked_bytes"], "unpack")
        return _put(contents, expected_hash, dest, pid, brought or {})


def _put(contents, expected_hash, dest, pid, brought):
    report, files, here = _report(contents, expected_hash), contents[1], contents[0]["programs"]
    if not report["eligible"]:
        raise ImportError("; ".join(report["reasons"]), "unsupported_profile")
    if {need["path"] for need in here["needs"]} != set(brought):
        raise ImportError("Its programs have to be fetched first", "programs_missing")
    try:
        files["dist/index.js"].decode("utf-8")
    except UnicodeError as error:
        raise ImportError("The original frontend must be UTF-8", "bad_frontend") from error
    with tempfile.TemporaryDirectory(prefix=".framey-decky-stage-", dir=dest.parent) as temporary:
        stage = Path(temporary)
        original = stage / "vendor" / "decky"
        original.mkdir(parents=True)
        copied = {"original_files": {}, "left_out": files.left_out}
        for name in files:
            if name in brought:
                continue
            output = original.joinpath(*name.split("/"))
            output.parent.mkdir(parents=True, exist_ok=True)
            copied["original_files"][name] = files.copy(name, output)
            if name not in here["left"] and files.runnable(name):
                let_run(original, name)
        if brought:
            copied["programs"] = programs.place(original, here["needs"], brought)
            copied["original_files"].update({x["path"]: x["sha256"] for x in copied["programs"]})
        if here["translated"]:
            copied["programs"] = [
                *copied.get("programs", ()),
                *programs.translate(original, here["translated"], copied["original_files"]),
            ]
        wrapper.write(stage, report, files, pid, copied)
        # Reserve rather than replacing any preexisting destination, including empty directories.
        try:
            dest.mkdir()
        except FileExistsError as error:
            raise ImportError("The destination already exists", "existing_output") from error
        try:
            for child in stage.iterdir():
                shutil.move(str(child), dest / child.name)
        except BaseException:
            shutil.rmtree(dest)
            raise
    return {
        **report,
        "id": pid,
        "destination": str(dest),
        "programs": copied.get("programs", []),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "import"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--id")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        data = args.archive
        if args.command == "inspect":
            result = inspect_package(data, args.sha256)
        elif not args.id or args.output is None:
            parser.error("import requires --id and --output")
        else:
            result = import_plugin(data, args.sha256, args.output, args.id)
    except (ImportError, OSError, UnicodeError) as error:
        print(
            json.dumps(
                {"ok": False, "code": getattr(error, "code", "import_failed"), "error": str(error)}
            )
        )
        return 1
    print(json.dumps({"ok": True, **result}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
