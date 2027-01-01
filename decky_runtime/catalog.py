"""The Decky Store page's service: browse the public list, inspect a package, start an import."""

import asyncio
import errno
import hashlib
import hmac
import json
import re
import stat
import zipfile
import zlib
from pathlib import Path

import fy_net
import fy_pkg
import fy_store
from fy_catalog_install import fetch_along, moved_along
from fy_catalog import (
    ACCESS_RETRY_MAX,
    CACHE_MAX,
    RETRY,
    TTL,
    CatalogError,
    CatalogFeed,
    access_error,
    answers,
    current_job,
    decode_json,
    encode_json,
    finish,
    naming_full_storage,
    read_request,
    select_rows,
    transport_access,
    user_agent,
    work_folder,
)

from . import headers, package, programs, scripts
from .compat import decky_flags, steam_door
from .feed import (
    CDN,
    FEED_MAX,
    HEX,
    OWN,
    ROW_MAX,
    SOURCES,
    VERSION_MAX,
    cache_bytes,
    display_text,
    own_list,
    parse_decky,
    parse_rows,
)

ARCHIVE_MAX = package.ARCHIVE_MAX
SAMPLE_MAX = 65536
# bin/hello from Decky's template for plugins: it only prints "Hello World", and nothing starts it.
SAMPLES = {
    "0372cab9435a1db7bf1fd3f02cec0093a0742352e61e803a237a4bd56d70e4eb",
    "1da8ea66611ddd35d3543139723360788c80eaf0c74a0e41a5311b1d7b42fa3d",
}
REPLY_MAX = 600000
DETAIL_VERSIONS = 50
ASSESS_TIMEOUT = DOWNLOAD_TIMEOUT = package.DOWNLOAD_S + 5
ID = re.compile(r"decky-([1-9][0-9]{0,15})\Z")
PORT_REASON = "Built for Decky’s interface; it needs a Framey version before it can run here."
# Limits and names the runtime's users read from this module.
__all__ = (
    "ARCHIVE_MAX",
    "CACHE_MAX",
    "CDN",
    "FEED_MAX",
    "PORT_REASON",
    "RETRY",
    "ROW_MAX",
    "SOURCES",
    "TTL",
    "VERSION_MAX",
    "CatalogError",
    "CatalogService",
    "DeckyCatalog",
    "inspect_archive",
    "package_entries",
    "parse_decky",
)


PROGRAMS_FIRST = (
    "Nothing was changed yet. This plugin also needs programs from elsewhere. Press Install again to "
    "see which, before anything is fetched."
)


def _identity(source, value):
    return hashlib.sha256(encode_json({"source": source, "value": value}).encode()).hexdigest()


def _listing(record):
    """What a person reviews. A new picture alone is no new listing."""
    return {key: value for key, value in record.items() if key != "picture"}


def _confirmed(arg):
    """Whether the request names exactly the listing and version a person reviewed."""
    return arg.get("confirm") is True and all(
        isinstance(arg.get(key), str) and HEX.fullmatch(arg[key])
        for key in ("identity", "version_identity")
    )


def _is_sample(archive, info):
    if info.file_size > SAMPLE_MAX:
        return False
    return hashlib.sha256(archive.read(info)).hexdigest() in SAMPLES


def _fingerprint(archive, info, file):
    digest = hashlib.sha256()
    with archive.open(info) as source:
        for piece in package.pieces(source, file):
            digest.update(piece)
    return digest.hexdigest()


def _metadata(archive, info, limit):
    if info.file_size > limit:
        raise CatalogError("bad_package", "Plugin metadata exceeds the inspection limit")
    with archive.open(info) as stream:
        raw = stream.read(limit + 1)
    value = decode_json(raw, limit)
    if not isinstance(value, dict):
        raise CatalogError("bad_package", "Plugin metadata is not an object")
    return value


def _is_note(info, names):
    """Whether this is a map for developers (index.js.map beside index.js), which nothing loads."""
    beside, dot, ending = info.filename.rpartition(".")
    return dot + ending == ".map" and beside.endswith((".js", ".css")) and beside in names


def _same_contents(archive, one, other):
    if one.file_size != other.file_size:
        return False
    with archive.open(one) as first, archive.open(other) as second:
        while piece := first.read(fy_pkg.CHUNK):
            if piece != second.read(len(piece)):
                return False
        return not second.read(1)  # The first copy can end before the size it claims.


def package_entries(archive):
    """The files of an opened package that count, by path: {"dist/index.js": its ZipInfo}.

    Maps for developers are left out and never unpacked, so their size does not matter. A file
    packed twice counts once if both copies are equal. Anything unsafe or unclear is refused,
    with a CatalogError or fy_pkg.PkgError.

    Nothing has looked inside a map that is left out, so callers must never unpack one. Open files
    by the ZipInfo given here: by name, zipfile takes the last copy, and the first is what counts.
    """
    entries = archive.infolist()
    names = {info.filename for info in entries if not info.is_dir()}
    budget, items, seen = package.Budget(), [], {}
    for info in entries:
        note = _is_note(info, names)
        budget.add(0 if note else info.file_size)
        kind = stat.S_IFMT(info.external_attr >> 16) if info.create_system == 3 else 0
        if (
            info.orig_filename != info.filename
            or info.flag_bits & 1
            or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        ):
            raise CatalogError(
                "bad_archive", "The archive has encrypted, unsupported or ambiguous entries"
            )
        if (
            kind not in (0, stat.S_IFREG, stat.S_IFDIR)
            or (kind == stat.S_IFDIR and not info.is_dir())
            or (kind == stat.S_IFREG and info.is_dir())
        ):
            raise CatalogError("bad_archive", "The archive contains links or special files")
        parts = fy_pkg._parts(info.filename)
        if note:
            continue
        if not info.is_dir():
            earlier = seen.setdefault(info.filename, info)
            if earlier is not info and _same_contents(archive, earlier, info):
                continue  # Different contents stay in the list, and _layout refuses them.
        items.append((parts, info.is_dir(), info.file_size, info))
    layout = fy_pkg._layout(items, "auto", None)
    return {"/".join(parts): info for parts, is_dir, _, info in layout if not is_dir}


READ_FAILED = "The downloaded package could not be read. Nothing was changed. Try again."


def inspect_archive(data, expected_hash, platform="linux-aarch64"):
    if not isinstance(expected_hash, str) or not HEX.fullmatch(expected_hash):
        raise CatalogError("bad_hash", "Choose a version with a valid catalog checksum")
    with package.opened(data) as file:
        size = package.verify(file, expected_hash)
        return _inspect(file, size, platform)


def _inspect(file, size, platform):
    try:
        with zipfile.ZipFile(file) as archive:
            files = package_entries(archive)
            if "plugin.json" not in files:
                raise CatalogError(
                    "bad_package", "The archive has no plugin manifest at its package root"
                )
            manifest = _metadata(archive, files["plugin.json"], 65536)
            about = (
                _metadata(archive, files["package.json"], 262144) if "package.json" in files else {}
            )
            flags = manifest.get("flags", [])
            if (
                not isinstance(flags, list)
                or len(flags) > 32
                or not all(isinstance(x, str) and len(x) <= 80 for x in flags)
            ):
                raise CatalogError("bad_package", "The plugin declares invalid execution flags")
            flags = [display_text(x, 80) for x in flags]
            binaries, assumptions, architectures, natives = [], [], set(), {}
            own_scripts, door = 0, False
            text_candidates = {"main.py", "dist/index.js"}
            for name, info in files.items():
                with archive.open(info) as stream:
                    header = stream.read(scripts.START)
                if steam_door.reads(name, header) and not door:
                    with archive.open(info) as stream:
                        door = steam_door.opens(stream)
                own_scripts += scripts.counts(name, info, header)
                native = headers.made_for(header)
                if native and not _is_sample(archive, info):
                    natives[name] = native
                    architectures.add(native[1])
                    if len(binaries) < 64:
                        label = "".join(c if c.isprintable() else "?" for c in name)
                        binaries.append(
                            {"path": label[:256], "format": native[0], "architecture": native[1]}
                        )
                if name in text_candidates:
                    with archive.open(info) as stream:
                        prefix = stream.read(65536).decode("utf-8", "replace")
                    for marker in (
                        "/sys/devices/platform/steamdeck",
                        "steamdeck_hwmon",
                        "/home/deck/",
                        "amdgpu",
                    ):
                        if marker in prefix and marker not in assumptions:
                            assumptions.append(marker)
            binary_count = len(natives)
            brings = programs.look(
                natives,
                about,
                {name: info.file_size for name, info in files.items()},
                lambda name: _fingerprint(archive, files[name], file),
                decky_flags.right(flags),
                manifest["name"] if isinstance(manifest.get("name"), str) else "",
            )
            dependencies = about.get("dependencies", {})
            if not isinstance(dependencies, dict) or len(dependencies) > 128:
                raise CatalogError(
                    "bad_package", "The plugin dependency list exceeds the inspection limit"
                )
            dependency_names = [display_text(k, 100, True) for k in dependencies][:64]
            archs = architectures
            if not binary_count or archs == {"unknown"}:
                architecture = "unknown"
            elif len(archs) > 1:
                architecture = "mixed"
            elif next(iter(archs)) in ("aarch64", "x86_64"):
                architecture = next(iter(archs))
            else:
                architecture = "other"
            reasons = [PORT_REASON]
            architecture_status = "unverified"
            if platform == "linux-aarch64" and binary_count and archs <= {"x86_64", "x86"}:
                architecture_status = "incompatible"
                reasons.append(
                    "Includes native code for Intel/AMD processors; your headset needs an ARM64 build of any required programs."
                )
            elif "aarch64" in archs:
                architecture_status = "evidence_only"
                reasons.append(
                    "An ARM64 header was found; operating-system requirements and runtime behavior were not verified."
                )
            else:
                reasons.append(
                    "Support for the headset's architecture has not been established by this package inspection."
                )
            if architecture == "mixed":
                reasons.append(
                    "This archive contains different processor builds; which programs it uses still needs checking."
                )
            if "root" in flags:
                reasons.append(
                    "It asks for administrator rights. Its card has a switch for them, off at first."
                )
            if "amdgpu" in assumptions:
                reasons.append(
                    "References the AMD graphics driver; support for Steam Frame’s graphics hardware has not been verified."
                )
            if any(marker != "amdgpu" for marker in assumptions):
                reasons.append(
                    "Refers to Steam Deck hardware or paths; those assumptions need checking for Steam Frame."
                )
            reasons += [brings["why"] + "."] if brings["why"] else brings["words"]
            return {
                "state": "port_required",
                "status": "incompatible",
                "label": "Needs a Framey port",
                "architecture": architecture,
                "architecture_status": architecture_status,
                "root_required": "root" in flags,
                "own_scripts": own_scripts,
                "programs": brings,
                "unpacked_bytes": sum(info.file_size for info in files.values()),
                "steam_door": door,
                "native_binaries": binaries,
                "native_binary_count": binary_count,
                "native_binaries_truncated": binary_count > len(binaries),
                "target_platform": platform,
                "runtime_verified": False,
                "basis": "static_package_inspection",
                "has_frontend": "dist/index.js" in files,
                "has_backend": "main.py" in files,
                "flags": flags,
                "dependencies": dependency_names,
                "hardware_assumptions": assumptions,
                "reasons": reasons,
                "warnings": [
                    "This is a static inspection. No plugin code was executed, and VR behavior was not tested.",
                    "The SHA-256 matches the catalog; it is not a publisher signature.",
                    "Only selected metadata, Python files and file headers were read; complete entry contents and CRCs were not checked.",
                ],
                "verified_sha256": True,
                "bytes": size,
                "files": len(files),
                "not_executed": True,
            }
    except CatalogError:
        raise
    except (
        fy_pkg.PkgError,
        OSError,
        ValueError,
        RuntimeError,
        zipfile.BadZipFile,
        EOFError,
        NotImplementedError,
        zlib.error,
    ) as error:
        # A package can also name a place that no file has (EINVAL). Any other read error is not its fault.
        if isinstance(error, OSError) and error.errno != errno.EINVAL:
            raise CatalogError("read_failed", READ_FAILED) from error
        raise CatalogError(
            "bad_archive", "The archive could not be inspected safely within its limits"
        )


def skipped_line(count):
    if count == 1:
        return "1 entry in the Decky list could not be read, so it is left out."
    return "%d entries in the Decky list could not be read, so they are left out." % count


def _newer(versions, receipt):
    """Whether the newest listed version came out after the installed one."""
    hashes = [version["hash"] for version in versions]
    if not hashes or hashes[0] == receipt.get("hash"):
        return False
    if receipt.get("hash") in hashes:
        return True
    # The store withdrew the installed one, so its place in the list says nothing.
    ours, theirs = (
        fy_pkg.parse_version(name) for name in (receipt.get("version"), versions[0]["name"])
    )
    return ours is not None and theirs is not None and theirs > ours


class DeckyCatalog(CatalogFeed):
    server = "The Decky Store"
    noun = "Decky catalog"
    file_name = "decky-catalog.json"
    save_problem = "The Decky catalog cache could not be saved"
    missing = ("unavailable", "The Decky catalog is unavailable; no saved catalog exists")

    def __init__(self, host, fetcher=None, archive_fetcher=None):
        super().__init__(host, fetcher, archive_fetcher)
        self.cache = None
        self.inspection = None

    def source(self, arg):
        key = arg.get("source", "decky_stable")
        if key == OWN:
            from fy_catalog import NOT_USABLE

            try:
                return own_list(arg.get("url"))
            except (CatalogError, TypeError, AttributeError):
                raise CatalogError("bad_source", NOT_USABLE) from None
        if not isinstance(key, str) or key not in SOURCES:
            raise CatalogError("bad_source", "Choose an official Decky catalog")
        return dict(SOURCES[key])

    @staticmethod
    def _key(source):
        """Under which name a list is kept. Two addresses never share one."""
        return source["url"] if source["id"] == OWN else source["id"]

    def _trim(self, key):
        """Keep Decky's ordinary list and one other. An address that gave none never pushes out a list."""
        gave = "catalog" in self.cache[key]
        for other in self.cache.keys() - {key, "decky_stable"}:
            if key != "decky_stable" and (gave or "catalog" not in self.cache[other]):
                del self.cache[other]

    def _records(self):
        return self.cache

    def _parse(self, data):
        return parse_decky(data)

    def _revive(self, value):
        if isinstance(value.get("raw"), list):
            catalog = parse_rows(value["raw"])
            skipped = value.get("skipped")
            if type(skipped) is int and 0 < skipped <= ROW_MAX:
                catalog["skipped"] += skipped
            return catalog
        if isinstance(value.get("catalog"), dict):
            return parse_decky(cache_bytes(value["catalog"]))
        return None

    def _snapshot(self):
        cache = {}
        for key, value in self.cache.items():
            cache[key] = {k: v for k, v in value.items() if k != "catalog"}
            if value.get("catalog"):
                cache[key]["raw"] = json.loads(cache_bytes(value["catalog"]))
                cache[key]["skipped"] = value["catalog"].get("skipped", 0)
        return {"v": 1, "cache": cache}

    async def _load(self):
        async with self.load_lock:
            if self.cache is not None:
                return
            raw = await asyncio.to_thread(fy_store.read_json, self.path, None, CACHE_MAX)
            saved = raw.get("cache") if isinstance(raw, dict) and raw.get("v") == 1 else None
            self.cache = {}
            if not isinstance(saved, dict):
                self.damaged = self.path.exists()
                return
            for key in [x for x in saved if x in SOURCES or x.startswith("https://")][:3]:
                record = self._restore_record(saved[key])
                if record:
                    self.cache[key] = record

    def _restore_record(self, value):
        record = super()._restore_record(value)
        waiting = value.get("archive_access") if record else None
        if (
            isinstance(waiting, dict)
            and access_error(waiting.get("code"))
            and type(waiting.get("retry_after")) in (int, float)
            and 0 <= waiting["retry_after"] <= self.now() + ACCESS_RETRY_MAX
        ):
            record["archive_access"] = {k: waiting[k] for k in ("code", "retry_after")}
        return record

    async def _catalog(self, arg):
        source = self.source(arg)
        await self._load()
        record, fetched = await self._record(source, self._key(source), arg.get("refresh") is True)
        catalog = record.get("catalog") if record else None
        # An update does not count a saved copy: what is on it may have been withdrawn.
        silent = arg.get("update") is True and bool(record.get("error"))
        if source["id"] == OWN and (catalog is None or silent):
            from fy_catalog import no_list

            raise no_list(record)
        catalog, status = catalog or {"plugins": []}, self._status(source, record, fetched)
        status["skipped"] = skipped = catalog.get("skipped", 0)
        if skipped:
            status["warning"] = " ".join(filter(None, (status["warning"], skipped_line(skipped))))
        return catalog, status

    def _installed(self, record, source):
        """Whether an imported copy is there, and which version its receipt names."""
        from .update import from_receipt, same_plugin

        dest = Path(self.host.PLUGINS) / record["id"]
        linked = dest.is_symlink()
        receipt = {} if linked else from_receipt(dest, record["id"])
        managed = bool(receipt) and same_plugin(receipt, source, record["name"])
        version = receipt.get("version") if managed else ""
        maker = str(receipt.get("author") or "") if managed else ""
        return {
            "installed": linked or (dest / "plugin.json").is_file(),
            "linked": linked,
            "catalog_managed": managed,
            "installed_version": version if isinstance(version, str) else "",
            "update_available": managed and _newer(record["versions"], receipt),
            # Only when it is another one now. An older Framey wrote none down.
            "maker_before": maker if maker != record["author"] else "",
        }

    def _row(self, record, source, details=False):
        newest = record["versions"][0] if record["versions"] else {"name": "", "hash": ""}
        identity = _identity(source, _listing(record))
        compatibility = {
            "status": "incompatible",
            "label": "Needs a Framey port",
            "reason": PORT_REASON,
            "reasons": [PORT_REASON],
            "basis": "decky_format",
            "runtime_verified": False,
        }
        row = {
            k: record[k]
            for k in (
                "id",
                "name",
                "author",
                "description",
                "tags",
                "category",
                "updated",
                "format",
            )
        }
        row.update(
            version=newest["name"],
            hash=newest["hash"],
            version_count=len(record["versions"]),
            kind="decky",
            read_only=True,
            picture=bool(record["picture"]),
            maker=record["author"],
            eligible=False,
            reason=PORT_REASON,
            identity=identity,
            **self._installed(record, source),
            platform_declared=False,
            architecture="unknown",
            compatibility=compatibility,
            source={"repository": "", "url": source["url"]},
            compat={
                "state": "incompatible",
                "badge": "port",
                "msg": PORT_REASON,
                "reasons": [PORT_REASON],
            },
        )
        if details:
            from .runtime import still_allowed

            row["still_allowed"] = (
                still_allowed(self.host, record["id"]) if row["catalog_managed"] else None
            )
            row["versions"] = [
                {k: value[k] for k in ("name", "hash", "created", "downloads", "updates")}
                | {
                    "identity": _identity(source, {"id": record["id"], "version": value}),
                    "inspectable": bool(value["artifact"]),
                }
                for value in record["versions"][:DETAIL_VERSIONS]
            ]
            row["versions_truncated"] = len(record["versions"]) > DETAIL_VERSIONS
        return row

    @answers
    async def list(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        request = read_request(arg, ROW_MAX)
        catalog, status = await self._catalog(arg)
        page, counts = await asyncio.to_thread(
            select_rows,
            catalog["plugins"],
            request,
            lambda x: (x["name"], x["description"], x["author"], *x["tags"]),
        )
        result = {**status, "rows": [], **counts, "truncated": False}
        for value in page:
            projected = self._row(value, status["source"])
            if len(encode_json(result)) + len(encode_json(projected)) > REPLY_MAX:
                result.update(truncated=True, limit=len(result["rows"]))
                break
            result["rows"].append(projected)
        return result

    @answers
    async def details(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        pid = arg.get("id")
        if not isinstance(pid, str) or not ID.fullmatch(pid):
            raise CatalogError("bad_arg", "Choose a Decky catalog plugin")
        catalog, status = await self._catalog(arg)
        record = next((x for x in catalog["plugins"] if x["id"] == pid), None)
        if record is None:
            raise CatalogError("not_found", "This plugin is not in the selected Decky catalog")
        reply = {**status, "entry": self._row(record, status["source"], True)}
        if "measure" in arg:  # Asked just before the question to import, never on opening.
            chosen = self._version(status["source"], record, arg["measure"])
            url = chosen and chosen["artifact"]
            reply["download"] = {
                "bytes": await package.size(url, self._headers()) if url else None,
                "free": await asyncio.to_thread(package.free, self.host.PLUGINS),
            }
        return reply

    async def offered(self, arg):
        """What one list has now for the plugins that came from it: {id: row}. It is fetched anew, once."""
        catalog, status = await self._catalog({**arg, "refresh": True, "update": True})
        listed = (x for x in catalog["plugins"] if x["id"] in arg["ids"])
        return {x["id"]: self._row(x, status["source"], True) for x in listed}

    def _headers(self):
        return {"User-Agent": user_agent(self.host)}

    async def picture(self, arg):
        """The address of a listed plugin's picture, or "". It never downloads the list."""
        source = self.source(arg)
        await self._load()
        catalog = self.cache.get(self._key(source), {}).get("catalog") or {"plugins": []}
        return next((x["picture"] for x in catalog["plugins"] if x["id"] == arg.get("id")), "")

    async def _archive(self, url, file, progress):
        if self.archive_fetcher is not None:
            file.write_bytes(await self.archive_fetcher(url, ARCHIVE_MAX))
        else:
            await package.download(self.host, url, file, self._headers(), progress)

    @staticmethod
    def _version(source, record, identity):
        """The listed version with this identity, or None."""
        return next(
            (
                x
                for x in record["versions"]
                if isinstance(identity, str)
                and hmac.compare_digest(
                    identity, _identity(source, {"id": record["id"], "version": x})
                )
            ),
            None,
        )

    async def _selected_version(self, arg):
        source = self.source(arg)
        catalog, status = await self._catalog(arg)
        if status["stale"] or status["origin"] == "unavailable":
            raise CatalogError(
                "stale_catalog", "Refresh the Decky catalog before inspecting a plugin"
            )
        record = next((x for x in catalog["plugins"] if x["id"] == arg.get("id")), None)
        if record is None:
            raise CatalogError("not_found", "Choose a plugin from the selected Decky catalog")
        if not hmac.compare_digest(arg["identity"], _identity(source, _listing(record))):
            raise CatalogError("stale_catalog", "The Decky listing changed; review it again")
        chosen = self._version(source, record, arg["version_identity"])
        if chosen is None:
            raise CatalogError(
                "stale_catalog", "The selected Decky version changed; choose it again"
            )
        if not chosen["artifact"]:
            raise CatalogError(
                "unverified", "The selected version has no supported public package link"
            )
        return source, record, chosen, status

    async def _download_version(self, source, chosen, folder, progress=None):
        """Download into folder; returns the checked file."""
        label = "The catalog server" if source["id"] == OWN else "The Decky Store"
        # Another list may have taken the place of this one meanwhile.
        record_state = self.cache.get(self._key(source), {})
        archive_access = record_state.get("archive_access", {})
        access = access_error(archive_access.get("code"), label=label)
        if access and self.now() < archive_access.get("retry_after", 0):
            raise access
        try:
            file = package.file_in(folder)
            await self._archive(chosen["artifact"], file, progress)
        except fy_net.NetError as error:
            access = transport_access(error, label)
            if access is None:
                raise
            record_state["archive_access"] = {
                "code": access.code,
                "retry_after": self.now() + access.retry_after,
            }
            await self._save()
            raise access
        await asyncio.to_thread(package.verify, file, chosen["hash"])
        return file

    async def _assess(self, arg):
        job = current_job()
        source, record, chosen, status = await self._selected_version(arg)
        job.stage("download")
        with naming_full_storage(), work_folder(self.host) as folder:
            ask = None if arg.get("large") is True else package.ask_first(folder)

            def progress(done, total=None):
                if ask:
                    ask(done, total)
                job.measure(done, total)

            file = await self._download_version(source, chosen, folder, progress)
            job.stage("read")
            assessment = await finish(
                asyncio.to_thread(
                    inspect_archive,
                    file,
                    chosen["hash"],
                    getattr(self.host, "PLATFORM", "linux-aarch64"),
                )
            )
        result = {
            "id": record["id"],
            "format": "decky",
            "read_only": True,
            "version": chosen["name"],
            "hash": chosen["hash"],
            "source": source,
            "artifact": chosen["artifact"],
            "identity": arg["identity"],
            "version_identity": arg["version_identity"],
            "checked_at": status["checked_at"],
            "downloaded_at": status["downloaded_at"],
            "assessment": assessment,
        }
        if len(encode_json(result)) > REPLY_MAX:
            raise CatalogError("too_large", "The inspection result exceeds the display limit")
        return result

    @answers
    async def assess(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        if not _confirmed(arg):
            raise CatalogError(
                "confirmation_required",
                "Choose and review a Decky plugin version before inspecting it",
            )
        if self.inspection is not None and not self.inspection.done():
            raise CatalogError("busy", "A plugin compatibility check is already running")
        task = self.inspection = asyncio.create_task(self._assess(arg))

        def finished(done):
            if self.inspection is done:
                self.inspection = None
            if not done.cancelled():
                done.exception()

        task.add_done_callback(finished)
        try:
            return await current_job().wait(asyncio.wait_for(asyncio.shield(task), ASSESS_TIMEOUT))
        except asyncio.TimeoutError:
            task.cancel()
            raise CatalogError(
                "timeout", "The compatibility check took too long; its result is unverified"
            )
        except asyncio.CancelledError:
            task.cancel()
            raise
        except (OSError, ValueError, fy_net.NetError) as error:
            if isinstance(error, CatalogError):
                if error.code == "cancelled":  # Its files are gone before anybody hears of it.
                    task.cancel()
                    await asyncio.wait((task,))
                raise
            if isinstance(error, fy_net.NetError) and error.code == "too_large":
                raise CatalogError(
                    "too_large",
                    "The package is over 100 MB, which is the most that Framey takes.",
                )
            raise CatalogError(
                "unverified", "The package could not be inspected; compatibility remains unverified"
            )


class CatalogService(DeckyCatalog):
    """Generation-owned provider; core supplies only trusted transaction context."""

    def __init__(self, host, *, fetcher=None, archive_fetcher=None, install_lock=None, current):
        # install_lock is part of the fixed call; imports take their turn through the job instead.
        super().__init__(host, fetcher, archive_fetcher)
        self._check = current

    async def _download(self, url):
        self._check()
        value = await super()._download(url)
        self._check()
        return value

    async def _archive(self, url, file, progress):
        self._check()
        value = await super()._archive(url, file, progress)
        self._check()
        return value

    async def _save(self):
        self._check()
        value = await finish(super()._save())
        self._check()
        return value

    async def _look_inside(self, file, digest, arg, job, folder):
        """Bring the programs that the package lacks: {path: file} and their fingerprints, mostly none.

        And, last, the right that the package asks for, or "".
        """
        try:
            seen = await finish(asyncio.to_thread(inspect_archive, file, digest))
        except CatalogError as error:
            if error.code == "read_failed":
                raise
            return {}, [], ""  # The import itself reads the package again, and says what is wrong.
        needs, shown = seen["programs"]["needs"], arg.get("programs")
        right = decky_flags.right(seen["flags"]) if seen["has_backend"] else ""
        # The yes names each program that the person was shown. It counts for no other one.
        if any(need["sha256"] not in (shown if type(shown) is list else ()) for need in needs):
            error = CatalogError("programs_first", PROGRAMS_FIRST)
            error.more = {"programs": seen["programs"]}
            raise error
        room = package.Budget()
        room.add(seen["unpacked_bytes"])
        brought = await job.wait(
            asyncio.wait_for(
                programs.fetch(self._archive, needs, folder, room, job.measure), DOWNLOAD_TIMEOUT
            )
        )
        return brought, [need["sha256"] for need in needs], right

    async def _import(self, source, record, chosen, arg, job, folder):
        with naming_full_storage():
            file = await job.wait(
                asyncio.wait_for(
                    self._download_version(source, chosen, folder, job.measure), DOWNLOAD_TIMEOUT
                )
            )
        return await self.bring(file, source, record, chosen, arg, job, folder)

    async def bring(self, file, source, record, chosen, arg, job, folder):
        """Put a package that is on this headset in place, as this version of this plugin. Also for install.from_file."""
        import fy_hold  # Not above, as in fy_catalog_install.

        from .install import install_import
        from .update import install_update

        with naming_full_storage():
            brought, agreed, right = await self._look_inside(file, chosen["hash"], arg, job, folder)
        receipt = {
            "v": 1,
            "id": record["id"],
            "name": record["name"],
            "author": record["author"],
            "format": "decky",
            "source": source,
            "artifact": chosen["artifact"],
            "identity": arg["identity"],
            "version_identity": arg["version_identity"],
            "version": chosen["name"],
            "hash": chosen["hash"],
            "profile": 1,
            "experimental": True,
            "runtime_verified": False,
            # The yes to these programs counts for the next version as well, as long as it needs no other one.
            **({"programs": agreed} if agreed else {}),
            **({"administrator": right} if right else {}),
        }
        put = install_update if arg.get("update") is True else install_import
        await fetch_along(self.host, record["id"], right, chosen["hash"], job)
        newest = chosen["hash"] == record["versions"][0]["hash"]
        async with job.changing(), moved_along(self.host, record["id"], right):
            with fy_hold.updating(record["id"] if newest else None):
                return await finish(put(self.host, file, receipt, self._check, job, brought))

    async def file_look(self, arg):
        from .install import look_at

        return await look_at(self, arg["file"], arg["hash"])

    async def file_import(self, arg):
        from .install import from_file

        return await from_file(self, arg["file"], arg["hash"], arg.get("programs"))

    async def import_decky(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        self.source(arg)
        if not _confirmed(arg):
            raise CatalogError(
                "confirmation_required", "Look at the chosen version before installing it"
            )
        if type(arg.get("profile")) is not int or arg["profile"] != 1:
            raise CatalogError(
                "unsupported_profile",
                "This page and Framey do not fit together. Close Framey and open it again",
            )
        if not isinstance(arg.get("id"), str) or not ID.fullmatch(arg["id"]):
            raise CatalogError("bad_arg", "Choose a Decky catalog plugin")
        # The importer inspects packages with inspect_archive above, so it loads after this module.
        from .install import check_destination
        from .update import check_update

        self._check()
        job = current_job()
        source, record, chosen, _ = await job.wait(self._selected_version(arg))
        if arg.get("update") is True:
            check_update(self.host, record["id"], source, record["name"])
        else:
            check_destination(self.host, record["id"])
        job.stage("download")
        try:
            with naming_full_storage():
                work = work_folder(self.host)
            with work as folder:
                return await self._import(source, record, chosen, arg, job, folder)
        except asyncio.TimeoutError:
            raise CatalogError(
                "timeout", "The package download took too long; nothing was installed"
            )
        except (OSError, fy_net.NetError) as error:
            if isinstance(error, fy_net.NetError) and error.code == "too_large":
                raise CatalogError(
                    "too_large", "The package is over 100 MB, which is the most that Framey takes"
                )
            silent = isinstance(error, fy_net.NetError) and error.code in ("timeout", "network")
            if silent and error.status is None:  # With a status, the server did answer.
                raise CatalogError(
                    "network",
                    "The internet connection dropped, or the server did not answer. "
                    "Nothing was changed. Try again in a moment",
                )
            raise CatalogError(
                "import_failed", "The package could not be installed; existing files were kept"
            )
