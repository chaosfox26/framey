"""Download a catalog, keep its last good copy and respect the waits a server asks for.

Framey's own Store and the optional Decky Store both build on CatalogFeed. Each
supplies how its catalog is parsed and saved; everything about age, retries and
failed refreshes lives here once.
"""

import asyncio
import base64
import inspect
import re
import time
from datetime import date, timedelta
from pathlib import Path

import fy_net
import fy_pkg
import fy_store
from fy_catalog_format import CATALOG_MAX, SLUG, STOPS, CatalogError, clean_text
from fy_receipts import REPO

CACHE_MAX = 1_572_864
TTL, RETRY = 86400, 900
ACCESS_RETRY_MAX = 604800
ACCESS_CODES = ("access_denied", "rate_limited", "server_retry")
PROJECT_URL = "https://github.com/chaosfox26/framey"


def user_agent(host):
    version = getattr(host, "VERSION", None)
    if (
        not isinstance(version, str)
        or not re.fullmatch(r"[0-9A-Za-z.+-]{1,80}", version)
        or fy_pkg.parse_version(version) is None
    ):
        version = "unknown"
    project = getattr(host, "LOADER", PROJECT_URL)
    if not isinstance(project, str) or not REPO.fullmatch(project):
        project = PROJECT_URL
    return "Framey/%s (+%s)" % (version, project)


def access_error(code, retry=0, label="The catalog server"):
    """The error for a server that refused or paused Framey, or None for any other code."""
    messages = {
        "access_denied": "%s denied Framey access. Try again later or report the problem to Framey."
        % label,
        "rate_limited": "%s asked Framey to slow down. Wait for the retry delay before trying again."
        % label,
        "server_retry": "%s is temporarily unavailable. Wait for the retry delay before trying again."
        % label,
    }
    if code not in messages:
        return None
    error = CatalogError(code, messages[code])
    delay = retry if type(retry) in (int, float) and 0 <= retry <= ACCESS_RETRY_MAX else 0
    error.retry_after = max(RETRY, delay)
    return error


def response_access(reply, now, label="The catalog server"):
    status = reply.get("status") if isinstance(reply, dict) else None
    code = "access_denied" if status in (401, 403) else "rate_limited" if status == 429 else ""
    if not code and status != 503:
        return None
    headers = reply.get("headers", {})
    delay = fy_net.retry_after_seconds(
        headers.get("retry-after") if isinstance(headers, dict) else None, now
    )
    return access_error(code or "server_retry", delay, label) if code or delay > 0 else None


def transport_access(error, label="The catalog server"):
    delay = getattr(error, "retry_after", 0)
    access = access_error(getattr(error, "code", None), delay, label)
    if (
        access is None
        and getattr(error, "status", None) == 503
        and type(delay) in (int, float)
        and 0 < delay <= ACCESS_RETRY_MAX
    ):
        access = access_error("server_retry", delay, label)
    return access


async def settle(value):
    """Await a host answer that may or may not be a coroutine."""
    return await value if inspect.isawaitable(value) else value


async def finish(work):
    """See started work through to its end, then report a cancellation that arrived meanwhile."""
    task = asyncio.ensure_future(work)
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.cancelled():
                raise
            cancelled = True
    result = task.result()
    if cancelled:
        raise asyncio.CancelledError
    return result


def answers(fn):
    """Turn a CatalogError from a page request into the reply the page shows."""

    async def invoke(self, arg=None):
        try:
            return await fn(self, arg)
        except CatalogError as error:
            return {**error.more, "error": error.message, "code": error.code}

    return invoke


def read_request(arg, most):
    """Check a page's search, filter and position before any download starts."""
    request = {
        "query": clean_text(arg.get("query", ""), 120, "search query"),
        "category": arg.get("category", "all"),
        "sort": arg.get("sort", "name"),
        "order": arg.get("order", ""),
        "offset": arg.get("offset", 0),
        "limit": arg.get("limit", 50),
    }
    category, offset, limit = request["category"], request["offset"], request["limit"]
    if (
        not isinstance(category, str)
        or (category != "all" and not SLUG.fullmatch(category))
        or request["sort"] not in ("name", "updated", "downloads", "relevance")
        or request["order"] not in ("", "asc", "desc")
    ):
        raise CatalogError("bad_arg", "Catalog filter or sorting is not valid")
    if (
        type(offset) is not int
        or not 0 <= offset <= most
        or type(limit) is not int
        or not 1 <= limit <= 100
    ):
        raise CatalogError("bad_arg", "Catalog page is not valid")
    return request


def _used(row):
    """How often it was downloaded, where its list counts that. Updates are left out: they are the same people again."""
    return sum(x.get("downloads") or 0 for x in row.get("versions") or ())


def _day(value):
    """Whether this begins with a day that has been, or is tomorrow somewhere. The cards go by the same rule."""
    found = re.match(r"\d{4}-\d\d-\d\d(?!\d)", value, re.ASCII)
    try:
        return bool(found) and date.fromisoformat(found[0]) <= date.today() + timedelta(days=1)
    except ValueError:  # There is no 30 February.
        return False


def _ordered(rows, request, counted):
    """The rows as asked for. Without a direction: names from A to Z, days and downloads from the top.

    Rows that are equal stand by name, and those without a day stand last, both ways round.
    """
    sort, order, query = request["sort"], request["order"], request["query"]
    by_name = sorted(rows, key=lambda x: (x["name"].casefold(), x["id"]))
    if sort == "updated":
        days = {x["id"]: _day(x["updated"]) for x in by_name}
        known = [x for x in by_name if days[x["id"]]]
        known.sort(key=lambda x: x["updated"], reverse=order != "asc")
        return known + [x for x in by_name if not days[x["id"]]]
    if sort == "downloads" and counted:
        return sorted(by_name, key=_used, reverse=order != "asc")
    if sort == "relevance" and query:
        whole = query.casefold()
        return sorted(by_name, key=lambda x: whole not in x["name"].casefold())
    return by_name[::-1] if sort == "name" and order == "desc" else by_name


def select_rows(rows, request, words):
    """Return one page of matching rows and the counts to show with it.

    words(row) gives its name, its description, its maker and whatever else is searched. "found" counts the rows by how well they
    fit (see fy_search), and in this order they stand here. Only when a direction was asked for, it holds for all of them, and
    "fits" says for each row of the page which of the three it is. "counted" says whether this list counts downloads.
    """
    query, category = request["query"], request["category"]
    offset, limit = request["offset"], request["limit"]
    counted = any(map(_used, rows))
    found = _ordered(
        [row for row in rows if category == "all" or row["category"] == category], request, counted
    )

    def texts(row):
        name, story, maker, *more = words(row)
        return (name, *more), story, maker

    fits, more = [len(found), 0, 0], {}
    if query:
        import fy_search  # Here, because the part with administrator rights has this file and never searches.

        found, fits = fy_search.seek(found, query, texts)
        if request["order"]:
            ways = [way for way, many in enumerate(fits) for _ in range(many)]
            fit = {row["id"]: way for row, way in zip(found, ways)}
            found = _ordered(found, request, counted)
            more["fits"] = [fit[row["id"]] for row in found[offset : offset + limit]]
    page = found[offset : offset + limit]
    if counted and request["sort"] == "downloads":
        more["used"] = [_used(row) for row in page]
    return page, {
        "total": len(found),
        "found": fits,
        "offset": offset,
        "limit": limit,
        "categories": sorted({row["category"] for row in rows}),
        "counted": counted,
        **more,
    }


class CatalogFeed:
    server = "The catalog server"
    noun = "catalog"
    file_name = "catalog.json"
    save_problem = "Catalog settings could not be saved"
    missing = ("unavailable", "The catalog is unavailable; no saved catalog exists")

    def __init__(self, host, fetcher=None, archive_fetcher=None):
        self.host, self.fetcher, self.archive_fetcher = host, fetcher, archive_fetcher
        settings = getattr(host, "CONF", Path(host.HOME) / ".config/framey/settings.json")
        self.path = Path(settings).parent / self.file_name
        self.load_lock, self.save_lock = asyncio.Lock(), asyncio.Lock()
        self.refreshes = {}
        self.damaged = self.withheld = False

    # Each catalog supplies these four.

    def _records(self):
        """The saved copies by key: catalog, times, last error and retry time.

        stopped holds one of STOPS once a whole list came that cannot be used. It may withdraw
        something, so whatever goes wrong afterwards, it stays until a list can be read again.
        """
        raise NotImplementedError

    def _parse(self, data):
        raise NotImplementedError

    def _revive(self, value):
        """Rebuild the catalog inside one saved record; None when it holds none."""
        raise NotImplementedError

    def _snapshot(self):
        raise NotImplementedError

    async def _more(self, source, before):
        """What is kept beside a list that has just come; before is the record until now. It never raises."""
        return {}

    def now(self):
        try:
            value = self.host.now()
            if type(value) in (int, float) and 0 <= value < 1e12:
                return value
        except (AttributeError, TypeError, ValueError):
            pass
        return time.time()

    def developer(self):
        try:
            return self.host.settings().get("prefs", {}).get("dev", {}).get("enabled") is True
        except (AttributeError, TypeError):
            return False

    def _restore_record(self, value):
        """Rebuild one saved record, or None when nothing in it can be trusted."""
        if not isinstance(value, dict):
            return None
        now = self.now()
        access = access_error(value.get("access_code"), label=self.server)
        try:
            catalog = self._revive(value)
        except (CatalogError, KeyError, TypeError, ValueError):
            catalog = None
        downloaded = value.get("downloaded_at", 0)
        if (
            (catalog is None and access is None)
            or type(downloaded) not in (int, float)
            or not 0 <= downloaded <= now + 60
        ):
            return None
        checked = value.get("checked_at", downloaded)
        if type(checked) not in (int, float) or not downloaded <= checked <= now + 60:
            checked = downloaded
        retry = value.get("retry_after", 0)
        longest = now + (ACCESS_RETRY_MAX if access else RETRY)
        if type(retry) not in (int, float) or not 0 <= retry <= longest:
            retry = 0
        failed = "Previous %s refresh failed" % self.noun if value.get("error") else ""
        record = {
            "downloaded_at": downloaded,
            "checked_at": checked,
            "error": access.message if access else failed,
            "retry_after": retry,
            "stopped": next((code for code in STOPS if code == value.get("stopped")), ""),
            "framey": str(value.get("framey", ""))[:64],
        }
        if catalog is not None:
            record["catalog"] = catalog
        if access:
            record["access_code"] = access.code
        return record

    async def _save(self):
        """Write the saved copies; returns a warning to show instead of raising."""

        async def write():
            async with self.save_lock:
                if self.withheld:
                    return self.save_problem
                try:
                    await asyncio.to_thread(
                        fy_store.write_json_atomic, self.path, self._snapshot(), CACHE_MAX
                    )
                    return ""
                except (OSError, ValueError):
                    return self.save_problem

        return await finish(write())

    async def _download(self, url, most=CATALOG_MAX):
        if self.fetcher is not None:
            return await settle(self.fetcher(url, most))
        reply = await fy_net.fetch_plugin(
            "_core",
            url,
            headers={"Accept": "application/json", "User-Agent": user_agent(self.host)},
            timeout=15,
            max_bytes=most,
            allow_http=False,
        )
        access = response_access(reply, self.now(), self.server)
        if access:
            raise access
        if not isinstance(reply, dict) or reply.get("status") != 200:
            missing = isinstance(reply, dict) and reply.get("status") == 404
            raise CatalogError(
                "not_there" if missing else "download_failed",
                "%s did not return a complete catalog" % self.server,
            )
        if reply.get("truncated"):
            raise CatalogError("too_large", "%s sent a catalog that is too large" % self.server)
        if isinstance(reply.get("text"), str):
            return reply["text"]
        try:
            return base64.b64decode(reply["b64"], validate=True)
        except (KeyError, TypeError, ValueError):
            raise CatalogError("download_failed", "%s returned unreadable content" % self.server)

    async def _refresh(self, source, key):
        now = self.now()
        try:
            catalog = self._parse(await self._download(source["url"]))
            record = {
                "catalog": catalog,
                "downloaded_at": now,
                "checked_at": now,
                "error": "",
                "retry_after": 0,
                "stopped": "",
                "framey": self._framey(),
            }
            waiting = self._records().get(key, {}).get("archive_access")
            if waiting:
                record["archive_access"] = waiting
            record.update(await self._more(source, self._records().get(key, {})))
        except Exception as error:
            record = dict(self._records().get(key, {}))
            access = transport_access(error, self.server)
            if access:
                message = access.message
            elif isinstance(error, CatalogError):
                message = error.message
            else:
                message = "The %s could not be refreshed" % self.noun
            record.update(
                checked_at=now,
                error=message,
                retry_after=now + (access.retry_after if access else RETRY),
                no_connection=isinstance(error, fy_net.NetError)
                and error.code in ("network", "timeout"),
            )
            if isinstance(error, CatalogError) and error.code in STOPS:
                record["stopped"] = error.code
            record.pop("access_code", None)
            if access:
                record["access_code"] = access.code
        self._records()[key] = record
        self._trim(key)
        # A damaged file may still be worth recovering, so a failed refresh never replaces it.
        warning = "" if record["error"] and self.damaged else await self._save()
        if warning:
            record["save_warning"] = warning
        return record

    def _framey(self):
        """Which Framey this is. A new one may bring plugins that a saved list does not know yet."""
        return getattr(self.host, "loader_sha", str)()

    def _trim(self, key):
        """Drop saved copies beyond what this catalog keeps; key was just refreshed."""

    async def _record(self, source, key, refresh=False):
        """The current record for a source, refreshed when due, and whether it was just fetched."""
        record, now = self._records().get(key), self.now()
        waiting = bool(record) and now < record.get("retry_after", 0)
        due = (
            refresh
            or not record
            or now - record.get("downloaded_at", 0) >= TTL
            or record.get("framey", "") != self._framey()
            or bool(record.get("error"))
        )
        refused = waiting and record.get("access_code") in ACCESS_CODES
        if not due or refused or (waiting and not refresh):
            return record, False
        task = self.refreshes.get(key)
        if task is None or task.done():
            task = self.refreshes[key] = asyncio.create_task(self._refresh(source, key))
            task.add_done_callback(
                lambda done: self.refreshes.pop(key) if self.refreshes.get(key) is done else None
            )
        record = await asyncio.shield(task)
        return record, not record.get("error")

    def _status(self, source, record, fetched):
        """What a page needs to say about where its rows came from and how old they are."""
        record = record or {}
        error, saved = record.get("error", ""), record.get("catalog") is not None
        downloaded = record.get("downloaded_at", 0) if saved else 0
        stale = not downloaded or bool(error) or self.now() - downloaded >= TTL
        origin, warning = self.missing
        if saved:
            origin = "downloaded" if fetched else "cache"
            warning = ""
            if error:
                warning = "Saved %s; refresh failed" % self.noun
            elif stale:
                warning = "Saved %s is older than 24 hours" % self.noun
        if record.get("access_code") in ACCESS_CODES:
            warning = error
        elif record.get("save_warning"):
            warning = record["save_warning"]
        return {
            "source": source,
            "origin": origin,
            "stale": stale,
            "checked_at": record.get("checked_at", 0),
            "downloaded_at": downloaded,
            "error": None,
            "fetch_error": error or None,
            "warning": warning,
            "retry_after": record.get("retry_after", 0),
        }
