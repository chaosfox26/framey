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
    UNKNOWN_LIST,
    install_package,
    installed_state,
    naming_full_storage,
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
from fy_receipts import read_receipt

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
LOOKS_MAX, LOOKS_WAIT = 262_144, 3  # Bytes, and the seconds that a list waits for them.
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
FRAMEYS = ("stable", "testing")  # Its own list, and the same with its unfinished plugins.
# Decky's lists, which Decky support answers for: its ordinary one, its test list and somebody's own one.
DECKY = ("decky_stable", "decky_testing", "decky_custom")
# The test list is the same file, with its unfinished plugins shown, so it is fetched and kept once.
FRAMEYS_KEY = hashlib.sha256(
    encode_json({"id": "stable", "label": SOURCES["stable"], "url": DEFAULT_URL}).encode()
).hexdigest()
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
BAD_ADDRESS = "The saved custom address cannot be used, so Stable is shown. Enter it again."
NOT_USABLE = (
    "That address cannot be used. It has to begin with https://, be open to everybody on the "
    "internet and have no ? or # in it."
)
NO_ANSWER = (
    "This address did not answer. Check it and your internet connection, then try again. "
    "Framey's own list is not affected."
)
NO_LIST = (
    "There is no plugin list that Framey can read at this address. Check it with whoever gave it "
    "to you. Framey's own list is not affected."
)
ALL_UNFINISHED = "Every plugin on this list is marked as not finished, so none is shown. Ask whoever made the list."
DECKY_BROKEN = (
    "Decky support is on but not working. Turn it off and on again in Settings, or update Framey."
)
DECKY_OLD = (
    "Your Decky support is older than this Framey. Update it under Settings, then try again."
)
DECKY_MISMATCH = (
    "The Decky compatibility package does not match this version of Framey. "
    "Remove it in Settings and turn it on again."
)
CHANGED_MEANWHILE = (
    "This plugin was changed while its update was on the way, so it was left as it is."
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

RIGHTS_FROM_OTHERS = (
    "It needs administrator rights, and Framey gives those only to plugins on its own list"
)
# On Framey's own list for good, also when the copy of it that came with Framey cannot be read.
OURS = {"fan": "Fan Control", "battery": "Battery Limit", "hello": "Hello", "starter": "Starter"}
TAKEN = "This name belongs to a plugin on Framey's own list, so it cannot come from this one."
TAKEN_HERE = (
    "This name belongs to a plugin on Framey's own list, so it gets no updates from this one. "
    "To have Framey's, remove it under Plugins first."
)
WITHDRAWN = "Its list no longer has it. It stays as it is."


def maker_of(entry):
    """Who made it: the account that the project belongs to."""
    return entry["source"]["repository"].removeprefix("https://github.com/").split("/")[0]


def _alike(name):
    """Two names that a person reads as the same one are the same text here."""
    return " ".join(name.split()).casefold()


def no_list(record):
    """Why a person's own address shows nothing. No other list ever stands in for it."""
    refused = access_error(record.get("access_code"))
    if refused:
        return refused
    if record.get("stopped") == NEWER:
        return CatalogError("no_list", HOLDS[NEWER])
    if record.get("no_connection"):
        return CatalogError("no_answer", NO_ANSWER)
    return CatalogError("no_list", NO_LIST)


class Catalog(CatalogFeed):
    """The Store page's service: one per host, holding the chosen source and saved catalogs."""

    missing = ("bundled", "Bundled catalog; remote source unavailable")

    def __init__(self, host, fetcher=None, archive_fetcher=None):
        super().__init__(host, fetcher, archive_fetcher)
        self.state = None
        self.settings_lost = ""
        self.jobs, self.checks = JobDesk(host), CheckDesk(host)
        self.notes = None
        self.taken = None
        self.closed = None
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

    async def _more(self, source, before):
        """How the versions on Framey's own list were looked at. Each names its code, so an older copy still counts."""
        if source["id"] not in FRAMEYS:
            return {}
        try:
            import fy_catalog_notes as notes

            address = source["url"].rpartition("/")[0] + "/" + notes.LOOKS
            data = await asyncio.wait_for(self._download(address, LOOKS_MAX), LOOKS_WAIT)
            looks, refused = notes.read_looks(decode_json(data, LOOKS_MAX))
            if refused:
                self._log("left out of what was looked at:", refused)
            return {"looks": looks}
        except Exception as error:  # An extra: the list counts without it.
            self._log("what was looked at is not here:", str(error) or type(error).__name__)
            return {"looks": before["looks"]} if "looks" in before else {}

    def _restore_record(self, value):
        record = super()._restore_record(value)
        if record and "looks" in value:
            try:
                import fy_catalog_notes as notes

                looks, _ = notes.read_looks({"schema": 1, "looked": value["looks"]})
                record["looks"] = looks
            except Exception as error:
                self._log("what was looked at is not read:", error)
        return record

    def _with_looks(self, rows, source):
        """What was checked in exactly this code, for the plugins of Framey's own list."""
        try:
            if source["id"] in FRAMEYS:
                import fy_catalog_notes

                record = self.state["cache"].get(FRAMEYS_KEY, {})
                fy_catalog_notes.looked(rows, record.get("looks"))
        except Exception as error:  # An extra: the Store works without it.
            self._log("what was looked at cannot be shown:", error)

    def _trim(self, key):
        """Keep Framey's own list and the newest others. An address that gave none never pushes out a saved list."""
        cache = self.state["cache"]
        while len(cache) > CACHE_SOURCES:
            oldest = min(
                cache.keys() - {key},
                key=lambda k: (
                    k == FRAMEYS_KEY,
                    "catalog" in cache[k],
                    cache[k].get("checked_at", 0),
                ),
            )
            if "catalog" in cache[oldest] and "catalog" not in cache[key]:
                break
            del cache[oldest]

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
        # An address that gave no list may stand among them. It takes no list's place here either.
        saved = sorted(
            cache.items() if isinstance(cache, dict) else (),
            key=lambda item: not (isinstance(item[1], dict) and "catalog" in item[1]),
        )
        for key, value in saved[:CACHE_SOURCES]:
            record = self._restore_record(value) if HEX.fullmatch(key) else None
            if record:
                state["cache"][key] = record
        if raw.get("closed"):
            state["closed"] = raw["closed"]
        return state

    def _saved_choice(self):
        """The saved source, or Stable and the reason when that source cannot be used now."""
        if self.settings_lost:
            return "stable", self.settings_lost
        source = self.state["source"]
        if source == "custom" and not self.state["custom_url"]:
            return "stable", BAD_ADDRESS
        return source, ""

    def _selection(self, arg):
        source = arg.get("source", self.state["source"])
        if not isinstance(source, str) or source not in SOURCES:
            raise CatalogError("bad_source", "Unknown catalog source")
        url = arg.get("url", self.state["custom_url"]) if source == "custom" else DEFAULT_URL
        if source == "custom" and not url:
            raise CatalogError("bad_source", "Enter a custom catalog URL")
        try:
            url = validate_source_url(url)
        except CatalogError:
            raise CatalogError("bad_source", NOT_USABLE) from None
        return {"id": source, "label": SOURCES[source], "url": url}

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

    @staticmethod
    def _key(source):
        """Under which name a list is kept."""
        if source["id"] != "custom":
            return FRAMEYS_KEY
        return hashlib.sha256(encode_json(source).encode()).hexdigest()

    async def fetch(self, url, most):
        """A small file beside a list. A CatalogError with the code "not_there" when there is none."""
        return await self._download(url, most)

    async def catalog(self, arg):
        """The chosen list, and what is known about it."""
        await self._load()
        notice = ""
        if "source" not in arg:
            saved, notice = self._saved_choice()
            arg = {**arg, "source": saved}
        source = self._selection(arg)
        key = self._key(source)
        record, fetched = await self._record(source, key, arg.get("refresh") is True)
        catalog = record.get("catalog") if record else None
        if self._silent(arg, source, record):
            raise no_list(record)
        if catalog is None:
            if source["id"] == "custom":
                raise no_list(record)
            catalog = await asyncio.to_thread(self._bundled)
        status = self._status(source, record, fetched)
        status.update(
            saved_source=self.state["source"],
            notice=notice,
            hold=self._hold(record or {}),
            no_connection=bool(record) and record.get("no_connection") is True,
        )
        return catalog, status

    def _silent(self, arg, source, record):
        """Whether an update asks somebody's own list that cannot be read now. Its saved copy does not count:
        what is on it may have been withdrawn, and the person should hear that the address is silent."""
        return arg.get("update") is True and source["id"] == "custom" and bool(record.get("error"))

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

    def _is_taken(self, entry):
        """Whether an entry of somebody's own list would pass for a plugin of Framey's own one."""
        if self.taken is None:
            listed = {x["id"]: x["name"] for x in self._bundled()["plugins"]}
            pairs = (*OURS.items(), *listed.items())
            self.taken = {_alike(x) for x, _ in pairs}, {_alike(x) for _, x in pairs}
        ids, names = self.taken
        return _alike(entry["id"]) in ids or _alike(entry["name"]) in names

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

    def _closed_projects(self):
        import fy_github

        if self.closed is None:
            self.closed = fy_github.ClosedProjects(self.host, self.state.get("closed"), self.now())
        return self.closed

    async def _with_closed(self, rows, source, one=False):
        """Mark the plugins whose makers closed their project, as far as it is known here. Nobody is asked.

        one: a plugin's own page, which is told whether it may ask. Framey's own list says it itself, and
        nothing else counts for its plugins. For another list, what GitHub said today is newer than that list.
        """
        if source in FRAMEYS:
            return rows
        try:
            await self._load()
            known, now = self._closed_projects(), self.now()
            for row in rows:
                says = known.says(row, now)
                if says:
                    row["archived"] = True
                elif says is False:
                    row.pop("archived", None)
                elif one and known.may_ask(row, now):
                    row["ask_archived"] = True
        except Exception as error:  # An extra: the Store works without it.
            self._log("closed projects cannot be shown:", error)
        return rows

    async def closed_here(self):
        """The plugins that Framey's own list, as it is saved here, calls closed. Nothing is fetched."""
        await self._load()
        catalog = self.state["cache"].get(FRAMEYS_KEY, {}).get("catalog")
        if catalog is None:
            catalog = await asyncio.to_thread(self._bundled)
        return {row["id"] for row in catalog["plugins"] if row.get("archived")}

    async def _ask_closed(self, arg):
        """For a page that is on show already: whether the plugin's project was closed, or None."""
        reply = await self.details({k: v for k, v in arg.items() if k != "archived"})
        if "entry" not in reply:
            return reply
        row, projects = reply["entry"], self._closed_projects()
        if row.get("ask_archived") and await projects.ask(row, self.now()) is not None:
            self.state["closed"] = projects.kept
            await self._save()
        if reply["source"]["id"] in FRAMEYS:
            return {"archived": row.get("archived", False)}
        says = projects.says(row, self.now())
        return {"archived": row.get("archived") if says is None else says}

    async def _decky_page(self, operation, arg):
        reply = await self._decky_dispatch(operation, arg)
        if "error" not in reply or reply["error"] is None:
            rows = reply["rows"] if operation == "list" else [reply["entry"]]
            await self._with_tests(rows, arg["source"])
            await self._with_closed(rows, arg["source"], operation == "details")
            check = operation == "details" and self.checks.about(arg["source"], arg.get("id"))
            if check:
                reply["entry"]["check"] = check
        return reply

    @staticmethod
    def _where(source):
        """This list as a receipt names it."""
        own = source["id"] == "custom"
        return {"source": source["id"], **({"url": source["url"]} if own else {})}

    def row(self, entry, source):
        decision = fy_catalog_compat.decide(entry, self.host)
        declared = bool(entry.get("platform"))
        own = source["id"] == "custom"
        where = self._where(source)
        state = installed_state(self.host, {**entry, "list": where}, decision)
        if own and entry.get("administrator"):
            state.update(eligible=False, reason=RIGHTS_FROM_OTHERS)
        if own and self._is_taken(entry):
            here = state["catalog_managed"]
            state.update(eligible=False, reason=TAKEN_HERE if here else TAKEN)
        # What Framey supports is said by its own list alone, and not of a plugin from elsewhere with the same id.
        if own or (state["installed"] and not state["catalog_managed"]):
            entry = {k: v for k, v in entry.items() if k != "supported"}
        return {
            **entry,
            **state,
            "list": where,
            "identity": fingerprint(source, entry),
            "picture": entry["kind"] == "plugin",
            "maker": maker_of(entry),
            "compat": decision,
            "platform_declared": declared,
            "compatibility": fy_catalog_compat.describe(decision, self.host.PLATFORM, declared),
        }

    @answers
    async def list(self, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        if arg.get("source") in DECKY:
            return await self._decky_page("list", arg)
        request = read_request(arg, PLUGIN_MAX)
        catalog, status = await self.catalog(arg)
        entries = [x for x in catalog["plugins"] if visible(x, status["source"])]
        page, counts = await asyncio.to_thread(
            select_rows,
            entries,
            request,
            lambda x: (x["name"], x["description"], maker_of(x), x["id"], *x["tags"]),
        )
        rows = await self._with_tests([self.row(x, status["source"]) for x in page])
        self._with_looks(rows, status["source"])
        await self._with_closed(rows, status["source"]["id"])
        hides = status["source"]["id"] == "custom" and catalog["plugins"] and not entries
        return {**status, "rows": rows, **counts, "empty": ALL_UNFINISHED if hides else ""}

    async def offered(self, where, ids, refresh):
        """What one list has now for the plugins that came from it: {id: row}. With refresh it is fetched anew, once."""
        if where["source"] in DECKY:
            return await self._decky_dispatch("offered", {**where, "ids": ids})
        catalog, status = await self.catalog({**where, "refresh": refresh, "update": True})
        source = status["source"]
        listed = (x for x in catalog["plugins"] if x["id"] in ids and visible(x, source))
        return {x["id"]: self.row(x, source) for x in listed}

    @answers
    async def details(self, arg):
        arg = arg if isinstance(arg, dict) else {}
        if arg.get("archived") is True:  # Asked once the page is on show, never on opening it.
            return await self._ask_closed(arg)
        if arg.get("source") in DECKY:
            return await self._decky_page("details", arg)
        pid = arg.get("id")
        if not isinstance(pid, str) or not fy_pkg.ID.fullmatch(pid):
            raise CatalogError("bad_arg", "Choose a catalog module")
        catalog, status = await self.catalog(arg)
        entry = next(
            (x for x in catalog["plugins"] if x["id"] == pid and visible(x, status["source"])),
            None,
        )
        if entry is None:
            raise CatalogError("not_found", self.not_listed(pid, status))
        rows = await self._with_tests([self.row(entry, status["source"])])
        self._with_looks(rows, status["source"])
        await self._with_closed(rows, status["source"]["id"], True)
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

    def not_listed(self, pid, status):
        """Why the list has no such plugin, for one that is installed and is updated from this very list."""
        receipt = read_receipt(Path(self.host.PLUGINS) / pid)
        read = status["origin"] != "bundled"  # What came with Framey says nothing about today.
        if read and receipt and receipt["list"] == self._where(status["source"]):
            return WITHDRAWN if receipt["named"] else UNKNOWN_LIST
        return "Module is not in this catalog"

    async def picture_source(self, arg):
        """Where a listed plugin's picture comes from: its entry, or a Decky picture's address.

        It reads the lists that are already here and never downloads one.
        """
        if arg.get("source") in DECKY:
            url = await self._decky_dispatch("picture", arg)
            return {"url": url} if url else None
        await self._load()
        source = self._selection(arg)
        catalog = self._records().get(self._key(source), {}).get("catalog")
        if catalog is None:
            if source["id"] == "custom":
                # The page of Decky's lists calls somebody's own one "custom" as well.
                try:
                    url = await self._decky_dispatch("picture", {**arg, "source": "decky_custom"})
                except CatalogError:  # Decky support is off.
                    url = ""
                return {"url": url} if url else None
            catalog = await asyncio.to_thread(self._bundled)
        for entry in catalog["plugins"]:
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
        if arg.get("source") in DECKY or arg.get("format") == "decky":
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
            if arg.get("update") is True and not row["update_available"]:
                raise CatalogError("changed", CHANGED_MEANWHILE)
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
        if arg.get("source") not in DECKY:
            raise CatalogError("bad_source", "Choose a plugin in Decky Store to inspect")
        if arg.get("again") is True:
            return await self.checks.again(arg)
        return await self.checks.run(arg, lambda: self._decky_dispatch("assess", arg))

    @answers
    async def import_decky(self, arg=None):
        # Not above: the part for administrator rights brings this file, and needs nothing of that one.
        import fy_version_back

        arg = arg if isinstance(arg, dict) else {}
        with self.jobs.track(arg.get("id"), "import") as job:
            before = fy_version_back.version_of(self.host, arg.get("id"))
            result = await self._decky_dispatch("import", arg)
            fy_version_back.stay_if_older(self.host, result.get("ok"), before)
        return {**result, "job": job.number}


def _service(host):
    service = _instances.get(host)
    if service is None:
        service = _instances[host] = Catalog(host)
    return service


def service(host):
    """The Store itself, for fy_catalog_versions."""
    return _service(host)


def jobs(host):
    """The one install at a time, also for installs that do not come from the Store."""
    return _service(host).jobs


def _method(name):
    async def invoke(host, arg):
        try:
            return await getattr(_service(host), name)(arg)
        except CatalogError as error:
            return {"error": error.message, "code": error.code}
        except Exception as error:
            _service(host)._log(name, "failed:", type(error).__name__, error)
            return {"error": "Catalog operation could not be completed", "code": "catalog_failed"}

    return invoke


async def offered(host, where, ids, refresh=True):
    """For the daily look for updates; where is "list" of read_receipt. A CatalogError when it cannot be read."""
    return await _service(host).offered(where, ids, refresh)


async def closed_here(host):
    """For the Plugins page: which plugins of Framey's own list were closed by their makers."""
    return await _service(host).closed_here()


async def decky_file(host, operation, arg):
    """For fy_file_install: Decky support looks at a package that came as a file ("file_look"), or installs it."""
    try:
        return await _service(host)._decky_dispatch(operation, arg)
    except CatalogError:
        raise
    except ValueError:  # How an older one answers what it does not know.
        raise CatalogError("decky_old", DECKY_OLD) from None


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
