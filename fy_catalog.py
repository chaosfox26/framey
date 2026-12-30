import asyncio
import hashlib
import hmac
import json
import os
import weakref
from pathlib import Path

import fy_catalog_compat
import fy_pkg
from fy_catalog_feed import (
    ACCESS_CODES,
    ACCESS_RETRY_MAX,
    CACHE_MAX,
    RETRY,
    TTL,
    CatalogFeed,
    access_error,
    answers,
    finish,
    read_request,
    response_access,
    select_rows,
    settle,
    transport_access,
    user_agent,
)
from fy_catalog_install import (
    agree,
    install_package,
    installed_state,
    naming_full_storage,
    with_rights,
    work_folder,
)
from fy_catalog_job import CheckDesk, JobDesk, current_job
from fy_catalog_format import (
    CATALOG_MAX,
    HEX,
    NEWER,
    PLUGIN_MAX,
    UNSUPPORTED,
    CatalogError,
    clean_text,
    decode_json,
    encode_json,
    fingerprint,
    normalize_catalog,
    parse_catalog,
    validate_source_url,
    visible,
)

# What the installed Decky package and the tests may use from here. Keep these names.
__all__ = (
    "ACCESS_CODES",
    "ACCESS_RETRY_MAX",
    "CACHE_MAX",
    "CATALOG_MAX",
    "METHODS",
    "RETRY",
    "TTL",
    "Catalog",
    "CatalogError",
    "CatalogFeed",
    "access_error",
    "answers",
    "clean_text",
    "current_job",
    "decode_json",
    "encode_json",
    "finish",
    "naming_full_storage",
    "parse_catalog",
    "read_request",
    "response_access",
    "select_rows",
    "settle",
    "transport_access",
    "user_agent",
    "validate_source_url",
    "work_folder",
)
CACHE_SOURCES = 2
KEEPS = 30 * 86400
HOLDS = {
    "bundled": "This list came with Framey and may be out of date. Refresh it before installing.",
    "old": "This saved list is more than 30 days old. Refresh it before installing.",
    NEWER: "The newest list needs a newer Framey. Update Framey under Settings, then come back.",
    UNSUPPORTED: "The newest list has nothing that this Framey can add. "
    "Until that changes, nothing can be installed from this one.",
}
# Where Framey's own list lives. The release changes this one line from experimental to main;
# tests/test_fy_release_addresses.py refuses a release that forgets it.
DEFAULT_URL = "https://raw.githubusercontent.com/chaosfox26/framey/experimental/catalog/index.json"
SOURCES = {"stable": "Stable", "testing": "Testing", "custom": "Custom"}
SETTINGS_LOST = (
    "Your saved Store source could not be read, so Stable is shown. "
    "The damaged file was kept as catalog.json.bad."
)
NOT_SET_ASIDE = (
    "Your saved Store source is damaged, so Stable is shown. The file could not be set aside "
    "as catalog.json.bad, so it was left alone and new choices cannot be saved."
)
NOT_OPENED = (
    "Your saved Store source could not be opened, so Stable is shown. The file was left alone. "
    "Restart Framey to try again."
)
NEEDS_DEVELOPER = (
    "Testing needs developer mode, so Stable is shown. Your choice comes back when it is on."
)
BAD_ADDRESS = "The saved custom address cannot be used, so Stable is shown. Enter it again."
DECKY_BROKEN = (
    "Decky support is on but not working. Turn it off and on again in Settings, or update Framey."
)
DECKY_MISMATCH = (
    "The Decky compatibility package does not match this version of Framey. "
    "Remove it in Settings and turn it on again."
)
NO_NOTES = {
    "status": "untested",
    "label": "The record of Steam Frame tests cannot be read",
    "this_version": False,
}
_instances = weakref.WeakKeyDictionary()
# Names that Decky packages already on a headset still import.
_decode, _json = decode_json, encode_json
_await, _safe, _user_agent = settle, answers, user_agent
_access_error, _response_access = access_error, response_access
_transport_access = transport_access


def decky_import_available(host):
    import fy_decky_runtime

    return fy_decky_runtime.status(host).get("enabled") is True


RIGHTS_FROM_OTHERS = (
    "It needs administrator rights, and Framey gives those only to plugins on its own list"
)


class Catalog(CatalogFeed):
    """The Store page's service: one per host, holding the chosen source and saved catalogs."""

    missing = ("bundled", "Bundled catalog; remote source unavailable")

    def __init__(self, host, fetcher=None, archive_fetcher=None):
        super().__init__(host, fetcher, archive_fetcher)
        self.state = None
        self.settings_lost = ""
        self.jobs, self.checks = JobDesk(host), CheckDesk(host)
        self.notes = None
        self.install_lock = self.jobs.lock

    def _records(self):
        return self.state["cache"]

    def _parse(self, data):
        left_out = []
        catalog = parse_catalog(data, lambda *said: left_out.append("%s (%s)" % said))
        if left_out:
            shown = "; ".join(left_out[:5]) + ("; and more" if len(left_out) > 5 else "")
            self._log("left out of the list (%d):" % len(left_out), shown)
        return catalog

    def _revive(self, value):
        if "catalog" not in value:
            return None
        encoded = json.dumps(
            value["catalog"], ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        damaged = []
        catalog = normalize_catalog(
            decode_json(encoded, CACHE_MAX), lambda *said: damaged.append(said)
        )
        # Every entry was whole when it was saved, so a copy that lost one is not trusted.
        return None if damaged else catalog

    def _snapshot(self):
        return json.loads(encode_json(self.state))

    def _trim(self, key):
        cache = self.state["cache"]
        while len(cache) > CACHE_SOURCES:
            del cache[min(cache.keys() - {key}, key=lambda k: cache[k].get("checked_at", 0))]

    async def _load(self):
        async with self.load_lock:
            if self.state is None:
                self.state = self._restore(await asyncio.to_thread(self._read))

    def _read(self):
        """The saved file, or None. Nothing may overwrite one that is damaged or cannot be read."""
        try:
            with open(self.path, "rb") as saved:
                raw = saved.read(CACHE_MAX + 1)
        except FileNotFoundError:
            return None
        except OSError as error:
            self.settings_lost, self.withheld = NOT_OPENED, True
            self._log("saved settings could not be opened:", error)
            return None
        try:
            value = decode_json(raw, CACHE_MAX)
            if isinstance(value, dict) and value.get("v") == 1 and value.get("source") in SOURCES:
                return value
        except CatalogError:
            pass
        try:
            os.replace(self.path, str(self.path) + ".bad")
            self.settings_lost = SETTINGS_LOST
        except OSError as error:
            self.settings_lost, self.withheld = NOT_SET_ASIDE, True
            self._log("damaged settings could not be set aside:", error)
        return None

    def _log(self, *parts):
        getattr(self.host, "log", lambda *_: None)("catalog:", *parts)

    def _restore(self, raw):
        state = {"v": 1, "source": "stable", "custom_url": "", "cache": {}}
        if raw is None:
            return state
        state["source"] = raw["source"]
        try:
            if raw.get("custom_url"):
                state["custom_url"] = validate_source_url(raw["custom_url"])
        except CatalogError:
            pass
        cache = raw.get("cache")
        for key, value in list(cache.items() if isinstance(cache, dict) else ())[:CACHE_SOURCES]:
            record = self._restore_record(value) if HEX.fullmatch(key) else None
            if record:
                state["cache"][key] = record
        return state

    def _saved_choice(self):
        """The saved source, or Stable and the reason when that source cannot be used now."""
        if self.settings_lost:
            return "stable", self.settings_lost
        source = self.state["source"]
        if source == "testing" and not self.developer():
            return "stable", NEEDS_DEVELOPER
        if source == "custom" and not self.state["custom_url"]:
            return "stable", BAD_ADDRESS
        return source, ""

    def _selection(self, arg):
        source = arg.get("source", self.state["source"])
        if not isinstance(source, str) or source not in SOURCES:
            raise CatalogError("bad_source", "Unknown catalog source")
        if source == "testing" and not self.developer():
            raise CatalogError("dev_off", "Testing catalog requires developer mode")
        url = arg.get("url", self.state["custom_url"]) if source == "custom" else DEFAULT_URL
        if source == "custom" and not url:
            raise CatalogError("bad_source", "Enter a custom catalog URL")
        return {"id": source, "label": SOURCES[source], "url": validate_source_url(url)}

    @answers
    async def sources(self, arg=None):
        await self._load()
        arg = arg if isinstance(arg, dict) else {}
        if arg:
            selection = self._selection(arg)
            old_source, old_url = self.state["source"], self.state["custom_url"]
            self.state["source"] = selection["id"]
            if selection["id"] == "custom":
                self.state["custom_url"] = selection["url"]
            error = await self._save()
            if error:
                self.state.update(source=old_source, custom_url=old_url)
                raise CatalogError("write_failed", error)
            self.settings_lost = ""
        source, notice = self._saved_choice()
        decky_sources, decky_error = await self._decky_sources()
        return {
            "source": self._selection({"source": source}),
            "saved_source": self.state["source"],
            "notice": notice,
            "sources": [
                {
                    "id": k,
                    "label": label,
                    "url": self.state["custom_url"] if k == "custom" else DEFAULT_URL,
                }
                for k, label in SOURCES.items()
            ],
            "custom_url": self.state["custom_url"],
            "decky_sources": decky_sources,
            "decky_error": decky_error,
        }

    async def _decky_sources(self):
        import fy_decky_runtime

        if not fy_decky_runtime.status(self.host).get("enabled"):
            return [], ""
        try:
            return list(await self._decky_dispatch("sources", {})), ""
        except Exception as error:
            self._log("Decky sources unavailable:", error)
            mismatch = getattr(error, "code", "") == "runtime_mismatch"
            return [], DECKY_MISMATCH if mismatch else DECKY_BROKEN

    async def _decky_dispatch(self, operation, arg):
        import fy_decky_runtime

        try:
            lease = fy_decky_runtime.acquire(self.host)
        except Exception:
            raise CatalogError(
                "runtime_unavailable", "Enable Decky compatibility in Settings"
            ) from None
        try:
            result = await lease.entry.catalog_dispatch(
                self.host,
                operation,
                arg,
                lease,
                fetcher=self.fetcher,
                archive_fetcher=self.archive_fetcher,
                install_lock=self.install_lock,
            )
        except ImportError as error:
            self._log("Decky package needs something this Framey lacks:", error)
            raise CatalogError("runtime_mismatch", DECKY_MISMATCH) from None
        if not fy_decky_runtime.current(self.host, lease):
            raise CatalogError("runtime_unavailable", "Decky compatibility was disabled")
        return result

    async def _catalog(self, arg):
        await self._load()
        notice = ""
        if "source" not in arg:
            saved, notice = self._saved_choice()
            arg = {**arg, "source": saved}
        source = self._selection(arg)
        key = hashlib.sha256(encode_json(source).encode()).hexdigest()
        record, fetched = await self._record(source, key, arg.get("refresh") is True)
        catalog = record.get("catalog") if record else None
        if catalog is None:
            catalog = await asyncio.to_thread(self._bundled)
        status = self._status(source, record, fetched)
        status.update(
            saved_source=self.state["source"],
            notice=notice,
            hold=self._hold(record or {}),
            no_connection=bool(record) and record.get("no_connection") is True,
        )
        return catalog, status

    def _hold(self, record):
        """Why nothing may be installed from the list on show, or None.

        A list that says no is obeyed. One that could not be read says nothing, so the last good
        copy still counts, for a while: something in it may have been withdrawn since.
        """
        reason = record.get("stopped")
        if not reason and record.get("catalog") is None:
            reason = "bundled"
        elif not reason and self.now() - record["downloaded_at"] >= KEEPS:
            reason = "old"
        return {"reason": reason, "message": HOLDS[reason]} if reason else None

    def _bundled(self):
        """The list shipped with Framey, for when nothing was ever downloaded."""
        try:
            return parse_catalog((Path(self.host.ROOT) / "catalog/index.json").read_bytes())
        except (OSError, CatalogError):
            return {"schema": 1, "name": "Plugin catalog", "plugins": []}

    async def _with_tests(self, rows, store=""):
        """Add what was recorded on a real headset; store names a Decky source."""
        try:
            import fy_catalog_notes

            if self.notes is None:
                try:
                    load = fy_catalog_notes.load_notes
                    self.notes = await asyncio.to_thread(load, self.host.ROOT)
                except (OSError, ValueError) as error:
                    self._log("recorded headset tests are unavailable:", error)
                    self.notes = {}
            shown = []
            for row in rows:
                tests = self.notes.get((row["id"], store or row["source"]["repository"]), [])
                build = row.get("hash") if store else row["source"].get("commit")
                shown.append(fy_catalog_notes.describe(tests, row["version"], build))
        except Exception as error:  # An extra: the Store works without it.
            self._log("recorded headset tests cannot be shown:", error)
            shown = [{**NO_NOTES, "tests": []} for _ in rows]
        for row, tests in zip(rows, shown, strict=True):
            row["frame_tests"] = tests
        return rows

    async def _decky_page(self, operation, arg):
        reply = await self._decky_dispatch(operation, arg)
        if "error" not in reply or reply["error"] is None:
            rows = reply["rows"] if operation == "list" else [reply["entry"]]
            await self._with_tests(rows, arg["source"])
            check = operation == "details" and self.checks.about(arg["source"], arg.get("id"))
            if check:
                reply["entry"]["check"] = check
        return reply

    def _row(self, entry, source):
        decision = fy_catalog_compat.decide(entry, self.host)
        declared = bool(entry.get("platform"))
        state = installed_state(self.host, entry, decision)
        if entry.get("administrator"):
            if source == "custom":
                state.update(eligible=False, reason=RIGHTS_FROM_OTHERS)
            # An update that needs no more than this is not asked about again.
            admin = with_rights(self.host)
            has = admin.has(self.host, entry["id"]) if admin else ""
            state["installed_right"] = has
        return {
            **entry,
            **state,
            "identity": fingerprint(source, entry),
            "picture": entry["kind"] == "plugin",
            "maker": entry["source"]["repository"]
            .removeprefix("https://github.com/")
            .split("/")[0],
            "compat": decision,
            "platform_declared": declared,
            "compatibility": fy_catalog_compat.describe(decision, self.host.PLATFORM, declared),
        }

    @answers
    async def list(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        if arg.get("source") in ("decky_stable", "decky_testing"):
            return await self._decky_page("list", arg)
        request = read_request(arg, PLUGIN_MAX)
        catalog, status = await self._catalog(arg)
        entries = [x for x in catalog["plugins"] if visible(x, status["source"])]
        page, counts = select_rows(
            entries, request, lambda x: (x["name"], x["description"], x["id"], *x["tags"])
        )
        rows = await self._with_tests([self._row(x, status["source"]) for x in page])
        return {**status, "rows": rows, **counts}

    @answers
    async def details(self, arg):
        arg = arg if isinstance(arg, dict) else {}
        if arg.get("source") in ("decky_stable", "decky_testing"):
            return await self._decky_page("details", arg)
        pid = arg.get("id")
        if not isinstance(pid, str) or not fy_pkg.ID.fullmatch(pid):
            raise CatalogError("bad_arg", "Choose a catalog module")
        catalog, status = await self._catalog(arg)
        entry = next(
            (x for x in catalog["plugins"] if x["id"] == pid and visible(x, status["source"])),
            None,
        )
        if entry is None:
            raise CatalogError("not_found", "Module is not in this catalog")
        rows = await self._with_tests([self._row(entry, status["source"])])
        return {
            k: status[k]
            for k in (
                "source",
                "origin",
                "stale",
                "hold",
                "checked_at",
                "downloaded_at",
                "error",
                "fetch_error",
                "warning",
            )
        } | {"entry": rows[0]}

    async def picture_source(self, arg):
        """Where a listed plugin's picture comes from: its entry, or a Decky picture's address.

        It reads the lists that are already here and never downloads one.
        """
        if arg.get("source") in ("decky_stable", "decky_testing"):
            url = await self._decky_dispatch("picture", arg)
            return {"url": url} if url else None
        await self._load()
        source = self._selection(arg)
        key = hashlib.sha256(encode_json(source).encode()).hexdigest()
        saved = self._records().get(key, {}).get("catalog")
        for entry in (saved or await asyncio.to_thread(self._bundled))["plugins"]:
            if (
                entry["id"] == arg.get("id")
                and entry["kind"] == "plugin"
                and visible(entry, source)
            ):
                return entry
        return None

    @answers
    async def install(self, arg):
        arg = arg if isinstance(arg, dict) else {}
        if arg.get("source") in ("decky_stable", "decky_testing") or arg.get("format") == "decky":
            raise CatalogError(
                "decky_port_required",
                "Built for Decky’s interface; it needs a Framey version before it can run here.",
            )
        if (
            arg.get("confirm") is not True
            or not isinstance(arg.get("identity"), str)
            or not HEX.fullmatch(arg["identity"])
        ):
            raise CatalogError(
                "confirmation_required", "Review the catalog module before installing it"
            )
        with self.jobs.track(arg.get("id"), "install") as job:
            job.listen()
            # Asked before the first wait: the person may remove the plugin at any time after it.
            update = bool(job.pid) and os.path.lexists(Path(self.host.PLUGINS) / job.pid)
            row = self._reviewed(await job.wait(self.details(arg)), arg["identity"])
            await job.wait(agree(self.host, row.get("administrator", ""), arg))
            result = await install_package(self.host, row, job, update)
        return {**result, "job": job.number}

    def _reviewed(self, details, identity):
        """The listed row, once it is still exactly what the person reviewed and can go in."""
        if "entry" not in details:
            raise CatalogError(details["code"], details["error"])
        row = details["entry"]
        if not hmac.compare_digest(identity, row["identity"]):
            raise CatalogError(
                "stale_catalog", "Catalog entry changed; review it again before installing"
            )
        if not row["eligible"]:
            raise CatalogError("not_eligible", row["reason"])
        if details["hold"]:
            raise CatalogError("stale_catalog", details["hold"]["message"])
        return row

    @answers
    async def job(self, arg=None):
        """How far the running install or check is, or how the last one ended."""
        return {"job": self._desk(arg).last}

    @answers
    async def cancel(self, arg=None):
        return self._desk(arg).cancel(arg.get("job") if isinstance(arg, dict) else None)

    def _desk(self, arg):
        check = isinstance(arg, dict) and arg.get("action") == "check"
        return self.checks if check else self.jobs

    @answers
    async def assess(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        if arg.get("source") not in ("decky_stable", "decky_testing"):
            raise CatalogError("bad_source", "Choose a plugin in Decky Store to inspect")
        if arg.get("again") is True:
            return await self.checks.again(arg)
        return await self.checks.run(arg, lambda: self._decky_dispatch("assess", arg))

    @answers
    async def import_decky(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        with self.jobs.track(arg.get("id"), "import") as job:
            result = await self._decky_dispatch("import", arg)
        return {**result, "job": job.number}


def _service(host):
    service = _instances.get(host)
    if service is None:
        service = _instances[host] = Catalog(host)
    return service


def jobs(host):
    """The one install at a time, also for installs that do not come from the Store."""
    return _service(host).jobs


def _method(name):
    async def invoke(host, arg):
        try:
            reply = await getattr(_service(host), name)(arg)
            if reply.get("code") == "administrator_missing" and hasattr(host, "use"):
                part = host.use("fy_admin") and host.use("fy_admin_window")
                method = "catalog_import" if name == "import_decky" else "catalog_install"
                return part.wait_for_app(host, method, arg, reply) if part else reply
            return reply
        except CatalogError as error:
            return {"error": error.message, "code": error.code}
        except Exception as error:
            _service(host)._log(name, "failed:", type(error).__name__, error)
            return {"error": "Catalog operation could not be completed", "code": "catalog_failed"}

    return invoke


async def picture_source(host, arg):
    """For fy_pictures. None when the plugin is not listed or its store knows no pictures."""
    try:
        return await _service(host).picture_source(arg)
    except ValueError:  # CatalogError is one, and an older Decky package answers with one.
        return None


METHODS = {
    "catalog_list": _method("list"),
    "catalog_details": _method("details"),
    "catalog_install": _method("install"),
    "catalog_sources": _method("sources"),
    "catalog_assess": _method("assess"),
    "catalog_import": _method("import_decky"),
    "catalog_job": _method("job"),
    "catalog_cancel": _method("cancel"),
}
