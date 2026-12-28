"""The Decky Store page's service: browse the public list, inspect a package, start an import."""

import asyncio
import hashlib
import hmac
import io
import json
import re
import stat
import zipfile
import zlib
from pathlib import Path

import fy_net
import fy_pkg
import fy_store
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
    read_request,
    select_rows,
    transport_access,
    user_agent,
)

from .feed import (
    CDN,
    FEED_MAX,
    HEX,
    ROW_MAX,
    SOURCES,
    VERSION_MAX,
    cache_bytes,
    display_text,
    parse_decky,
    parse_rows,
)

ARCHIVE_MAX = 5_000_000
REPLY_MAX = 600000
DETAIL_VERSIONS = 50
ASSESS_TIMEOUT = DOWNLOAD_TIMEOUT = 50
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
    "parse_decky",
)


def _identity(source, value):
    return hashlib.sha256(encode_json({"source": source, "value": value}).encode()).hexdigest()


def _confirmed(arg):
    """Whether the request names exactly the listing and version a person reviewed."""
    return arg.get("confirm") is True and all(
        isinstance(arg.get(key), str) and HEX.fullmatch(arg[key])
        for key in ("identity", "version_identity")
    )


def _native_header(data):
    if data.startswith(b"\x7fELF"):
        if len(data) < 20 or data[4] not in (1, 2) or data[5] not in (1, 2) or data[6] != 1:
            return "ELF", "unknown"
        order = "little" if data[5] == 1 else "big"
        size, position = (64, 52) if data[4] == 2 else (52, 40)
        if (
            len(data) < size
            or int.from_bytes(data[20:24], order) != 1
            or int.from_bytes(data[position : position + 2], order) != size
            or int.from_bytes(data[16:18], order) not in (1, 2, 3, 4)
        ):
            return "ELF", "unknown"
        machine = int.from_bytes(data[18:20], order)
        if machine in (183, 62) and data[4] != 2 or machine in (3, 40) and data[4] != 1:
            return "ELF", "unknown"
        return "ELF", {183: "aarch64", 62: "x86_64", 3: "x86", 40: "arm"}.get(machine, "unknown")
    if data.startswith(b"MZ"):
        return "PE", "unknown"
    if data[:4] in (
        b"\xcf\xfa\xed\xfe",
        b"\xce\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xfe\xed\xfa\xce",
        b"\xca\xfe\xba\xbe",
        b"\xbe\xba\xfe\xca",
    ):
        if data[:4] in (b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"):
            return "Mach-O", "unknown"
        size = 32 if data[:4] in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf") else 28
        if len(data) < size:
            return "Mach-O", "unknown"
        order = "little" if data[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe") else "big"
        cpu = int.from_bytes(data[4:8], order) if len(data) >= 8 else 0
        if bool(cpu & 0x1000000) != (size == 32):
            return "Mach-O", "unknown"
        return "Mach-O", {0x100000C: "aarch64", 0x1000007: "x86_64"}.get(cpu, "unknown")
    return None


def _metadata(archive, info, limit):
    if info.file_size > limit:
        raise CatalogError("bad_package", "Plugin metadata exceeds the inspection limit")
    with archive.open(info) as stream:
        raw = stream.read(limit + 1)
    value = decode_json(raw, limit)
    if not isinstance(value, dict):
        raise CatalogError("bad_package", "Plugin metadata is not an object")
    return value


def inspect_archive(data, expected_hash, platform="linux-aarch64"):
    if not isinstance(expected_hash, str) or not HEX.fullmatch(expected_hash):
        raise CatalogError("bad_hash", "Choose a version with a valid catalog checksum")
    if not isinstance(data, bytes) or not data or len(data) > ARCHIVE_MAX:
        raise CatalogError(
            "bad_archive", "The plugin archive exceeds the read-only inspection limit"
        )
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected_hash):
        raise CatalogError(
            "digest_mismatch", "The downloaded plugin does not match the selected catalog checksum"
        )
    try:
        fy_pkg._zip_end_ok(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            budget, items = fy_pkg._Budget(), []
            for info in archive.infolist():
                budget.add(info.file_size)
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
                items.append((fy_pkg._parts(info.filename), info.is_dir(), info.file_size, info))
            layout = fy_pkg._layout(items, "auto", None)
            files = {"/".join(parts): info for parts, is_dir, _, info in layout if not is_dir}
            if "plugin.json" not in files:
                raise CatalogError(
                    "bad_package", "The archive has no plugin manifest at its package root"
                )
            manifest = _metadata(archive, files["plugin.json"], 65536)
            package = (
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
            binaries, assumptions, architectures, binary_count = [], [], set(), 0
            text_candidates = {"main.py", "dist/index.js"}
            for name, info in files.items():
                with archive.open(info) as stream:
                    header = stream.read(64)
                native = _native_header(header)
                if native:
                    binary_count += 1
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
            dependencies = package.get("dependencies", {})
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
                    "Requests administrator access through Decky; it needs a Steam Frame helper before it can be used here."
                )
            if "amdgpu" in assumptions:
                reasons.append(
                    "References the AMD graphics driver; support for Steam Frame’s graphics hardware has not been verified."
                )
            if any(marker != "amdgpu" for marker in assumptions):
                reasons.append(
                    "Refers to Steam Deck hardware or paths; those assumptions need checking for Steam Frame."
                )
            if package.get("remote_binary"):
                reasons.append(
                    "Downloads additional programs; their ARM64 support has not been checked."
                )
            return {
                "state": "port_required",
                "status": "incompatible",
                "label": "Needs a Framey port",
                "architecture": architecture,
                "architecture_status": architecture_status,
                "root_required": "root" in flags,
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
                    "Only selected metadata and file headers were read; complete entry contents and CRCs were not checked.",
                ],
                "verified_sha256": True,
                "bytes": len(data),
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
    ):
        raise CatalogError(
            "bad_archive", "The archive could not be inspected safely within its limits"
        )


def skipped_line(count):
    if count == 1:
        return "1 entry in the Decky list could not be read, so it is left out."
    return "%d entries in the Decky list could not be read, so they are left out." % count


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
        if not isinstance(key, str) or key not in SOURCES:
            raise CatalogError("bad_source", "Choose an official Decky catalog")
        if key == "decky_testing" and not self.developer():
            raise CatalogError("dev_off", "Decky testing catalog requires developer mode")
        return dict(SOURCES[key])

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
            for key in SOURCES:
                record = self._restore_record(saved.get(key))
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
        record, fetched = await self._record(source, source["id"], arg.get("refresh") is True)
        catalog = record.get("catalog") if record else None
        catalog, status = catalog or {"plugins": []}, self._status(source, record, fetched)
        status["skipped"] = skipped = catalog.get("skipped", 0)
        if skipped:
            status["warning"] = " ".join(filter(None, (status["warning"], skipped_line(skipped))))
        return catalog, status

    def _installed(self, pid):
        """Whether an imported copy is there, and which version its receipt names."""
        dest = Path(self.host.PLUGINS) / pid
        linked = dest.is_symlink()
        receipt = {} if linked else fy_store.read_json(dest / ".catalog.json", {}, 8192)
        managed = isinstance(receipt, dict) and (receipt.get("format"), receipt.get("id")) == (
            "decky",
            pid,
        )
        version = receipt.get("version") if managed else ""
        return {
            "installed": linked or (dest / "plugin.json").is_file(),
            "linked": linked,
            "catalog_managed": managed,
            "installed_version": version if isinstance(version, str) else "",
        }

    def _row(self, record, source, details=False):
        newest = record["versions"][0] if record["versions"] else {"name": "", "hash": ""}
        identity = _identity(source, record)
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
            eligible=False,
            reason=PORT_REASON,
            identity=identity,
            **self._installed(record["id"]),
            update_available=False,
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
        page, counts = select_rows(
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
        return {**status, "entry": self._row(record, status["source"], True)}

    async def _archive(self, url):
        if self.archive_fetcher is not None:
            return await self.archive_fetcher(url, ARCHIVE_MAX)
        return await fy_net.fetch_bytes(
            "_core",
            url,
            headers={"User-Agent": user_agent(self.host)},
            timeout=30,
            max_bytes=ARCHIVE_MAX,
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
        if not hmac.compare_digest(arg["identity"], _identity(source, record)):
            raise CatalogError("stale_catalog", "The Decky listing changed; review it again")
        chosen = next(
            (
                x
                for x in record["versions"]
                if hmac.compare_digest(
                    arg["version_identity"], _identity(source, {"id": record["id"], "version": x})
                )
            ),
            None,
        )
        if chosen is None:
            raise CatalogError(
                "stale_catalog", "The selected Decky version changed; choose it again"
            )
        if not chosen["artifact"]:
            raise CatalogError(
                "unverified", "The selected version has no supported public package link"
            )
        return source, record, chosen, status

    async def _download_version(self, source, chosen):
        record_state = self.cache[source["id"]]
        archive_access = record_state.get("archive_access", {})
        access = access_error(archive_access.get("code"), label="The Decky Store")
        if access and self.now() < archive_access.get("retry_after", 0):
            raise access
        try:
            data = await self._archive(chosen["artifact"])
        except fy_net.NetError as error:
            access = transport_access(error, "The Decky Store")
            if access is None:
                raise
            self.cache[source["id"]]["archive_access"] = {
                "code": access.code,
                "retry_after": self.now() + access.retry_after,
            }
            await self._save()
            raise access
        if not isinstance(data, bytes) or len(data) > ARCHIVE_MAX:
            raise CatalogError("bad_archive", "The plugin archive exceeds the package limit")
        if hashlib.sha256(data).hexdigest() != chosen["hash"]:
            raise CatalogError(
                "digest_mismatch",
                "The downloaded plugin does not match the selected catalog checksum",
            )
        return data

    async def _assess(self, arg):
        source, record, chosen, status = await self._selected_version(arg)
        data = await self._download_version(source, chosen)
        assessment = await finish(
            asyncio.to_thread(
                inspect_archive,
                data,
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
            return await asyncio.wait_for(asyncio.shield(task), ASSESS_TIMEOUT)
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
                raise
            if isinstance(error, fy_net.NetError) and error.code == "too_large":
                raise CatalogError(
                    "too_large",
                    "This package exceeds the 5 MB inspection limit; compatibility remains unverified.",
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

    async def _archive(self, url):
        self._check()
        value = await super()._archive(url)
        self._check()
        return value

    async def _save(self):
        self._check()
        value = await finish(super()._save())
        self._check()
        return value

    async def import_decky(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        if arg.get("source") not in ("decky_stable", "decky_testing"):
            raise CatalogError("bad_source", "Choose an official Decky catalog")
        if not _confirmed(arg):
            raise CatalogError(
                "confirmation_required", "Review the selected version before importing"
            )
        if type(arg.get("profile")) is not int or arg["profile"] != 1:
            raise CatalogError("unsupported_profile", "Choose the supported experimental profile")
        if not isinstance(arg.get("id"), str) or not ID.fullmatch(arg["id"]):
            raise CatalogError("bad_arg", "Choose a Decky catalog plugin")
        # The importer inspects packages with inspect_archive above, so it loads after this module.
        from .install import check_destination, install_import

        self._check()
        job = current_job()
        source, record, chosen, _ = await job.wait(self._selected_version(arg))
        check_destination(self.host, record["id"])
        job.stage("download")
        try:
            data = await job.wait(
                asyncio.wait_for(self._download_version(source, chosen), DOWNLOAD_TIMEOUT)
            )
            receipt = {
                "v": 1,
                "id": record["id"],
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
            }
            async with job.changing():
                return await finish(install_import(self.host, data, receipt, self._check, job))
        except asyncio.TimeoutError:
            raise CatalogError(
                "timeout", "The package download took too long; nothing was imported"
            )
        except (OSError, fy_net.NetError) as error:
            if isinstance(error, fy_net.NetError) and error.code == "too_large":
                raise CatalogError("too_large", "The package exceeds the 5 MB import limit")
            raise CatalogError(
                "import_failed", "The package could not be imported; existing files were kept"
            )
