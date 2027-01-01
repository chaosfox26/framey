"""Host-owned cached Steam metadata reads.

Only fixed getter expressions are accepted. The host owns caller authorization,
existing-page leases, CDP sessions, and transport cleanup.
"""

import asyncio
import json
import math

from fy_platform import APP_CATEGORIES, page_script

MAX_TARGETS = 64
MAX_APPS = 4096
MAX_BYTES = 2 * 1024 * 1024
MAX_APP_ID = 2**32 - 1
FOCUS_FIELDS = ("focusedAppId", "focusedWindowId", "focusedOverlayAppId", "focusedOverlayPid")
CATEGORY_FIELDS = tuple(APP_CATEGORIES)

PROBE = page_script("""(() => { // framey-steam-probe-v1
  try {
    const a = window.@APP_STORE@, s = window.@FOCUS_STORE@;
    return {apps: !!(a && typeof a === 'object' && !Array.isArray(a) &&
      window.@CLIENT@ && window.@CLIENT@.Apps && typeof window.@CLIENT@.Apps === 'object' &&
      Array.isArray(a.@APP_LIST@) && typeof a.@APP_LOOKUP@ === 'function'),
      focus: !!(s && typeof s === 'object' && !Array.isArray(s) &&
        @FOCUS_GETTERS@
        .every(k => typeof s[k] === 'function'))};
  } catch { return {providerError:'context_unavailable'}; }
})()""")

FOCUS = page_script("""(() => {
  try {
    const s = window.@FOCUS_STORE@;
    if (!s || typeof s !== 'object' || Array.isArray(s)) return {providerError:'capability_unavailable'};
    const keys = @FOCUS_GETTERS@;
    if (!keys.every(k => typeof s[k] === 'function')) return {providerError:'capability_unavailable'};
    const v = keys.map(k => s[k]());
    if (!v.every(x => x == null || (typeof x === 'string' && x.length <= 256) ||
      (typeof x === 'number' && Number.isFinite(x)))) return {providerError:'invalid_provider_result'};
    const empty = x => x == null || x === 0 || x === '0' || x === '';
    return {status:v.every(empty) ? 'empty':'present', focusedAppId:v[0] ?? null,
      focusedWindowId:v[1] ?? null, focusedOverlayAppId:v[2] ?? null, focusedOverlayPid:v[3] ?? null};
  } catch { return {providerError:'provider_read_failed'}; }
})()""")

# This projection references only the fields whose cached getter bodies were mapped.
_PROJECT = """const project = a => {
    if (!a || typeof a !== 'object' || !Number.isInteger(a.appid) || a.appid <= 0 ||
        a.appid > 4294967295) throw new Error('shape');
    const category = v => {
      if (v === undefined || v === null) return null;
      if (!Number.isInteger(v) || v < 0 || v > 2147483647) throw new Error('shape');
      return v;
    };
    return {appId:a.appid, CATEGORIES};
  };
  const partial = a => Object.values(a).some(v => v === null);""".replace(
    "CATEGORIES",
    ",\n      ".join("%s:category(a.%s)" % pair for pair in APP_CATEGORIES.items()),
)

VISIBLE_APPS = page_script("""(() => {
  try {
    const store = window.@APP_STORE@;
    const list = store && store.@APP_LIST@;
    if (!Array.isArray(list)) return {providerError:'capability_unavailable'};
    PROJECT
    const apps = list.slice(0,4096).map(project);
    return {status:list.length === 0 ? 'empty' : apps.some(partial) ? 'partial':'present',
      apps, visibleCount:list.length, truncated:list.length > 4096};
  } catch { return {providerError:'provider_read_failed'}; }
})()""").replace("PROJECT", _PROJECT)

_LOOKUP = page_script("""(() => {
  try {
    const store = window.@APP_STORE@;
    if (!store || typeof store.@APP_LOOKUP@ !== 'function') return {providerError:'capability_unavailable'};
    const a = store.@APP_LOOKUP@(APP_ID);
    if (a === null) return {status:'not_found',app:null};
    PROJECT
    const app = project(a);
    return {status:partial(app) ? 'partial':'present',app};
  } catch { return {providerError:'provider_read_failed'}; }
})()""").replace("PROJECT", _PROJECT)


# What Framey's plugins hear of, and what is asked for it. The question waits in the page until something is different from
# SEEN, a mark of what was told last, or until WAIT is over. It takes its listeners away again, also when Framey is gone.
NEWS_WAIT = 20  # Seconds
NEWS_MOST = 200
NEWS_TEXT = 200
STATES = ("loading", "paused", "waiting", "later", "done", "failed")
_NEWS = """(async () => { // framey-steam-news-v1
  const read = () => { READ };
  const mark = found => [...JSON.stringify(found)].reduce((n, one) => (n * 33 ^ one.codePointAt(0)) >>> 0, 5381);
  const client = window.@CLIENT@, ends = [], timers = new Set();
  const name = appId => String(window.@APP_STORE@?.@APP_LOOKUP@(appId)?.display_name ?? '').slice(0, 200);
  let over = false;
  try {
    return await new Promise((done, fail) => {
      const look = () => {
        if (over) return;
        try {
          const items = read();
          if (!items) return done({ok:false, code:'missing'});
          const seen = mark(items);
          if (seen !== SEEN) done({ok:true, seen, items});
        } catch (error) { fail(error); }
      };
      const soon = ms => {
        if (over || timers.has(ms)) return;
        timers.add(ms);
        setTimeout(() => { timers.delete(ms); look(); }, ms);
      };
      look();
      // Steam's own page may hear it after us, so we look a little later, and once more.
      for (const [part, call] of LISTENS) {
        const its = client[part][call](() => { soon(30); soon(700); });
        ends.push(() => its.unregister());
      }
      setTimeout(() => done({ok:true, seen:SEEN, items:null}), WAIT);
    });
  } catch { return {ok:false, code:'changed'}; }
  finally {
    over = true;
    for (const end of ends) try { end(); } catch {}
  }
})()"""
# The states in the order in which Steam's own page decides them. 2 and 4 are its words for "paused" and "stopped".
_DOWNLOADS = """
    const store = window.@DOWNLOADS_STORE@;
    const items = store?.@DOWNLOADS@?.get('0'), all = store?.@DOWNLOADS_NOW@?.get('0');
    if (!Array.isArray(items) || !all) return null;
    return items.slice(0, MOST).map(it => {
      const active = all.update_appid === it.appid, parts = Array.from(it.update_type_info ?? []);
      const sum = key => parts.reduce((n, one) => n + (Number(one.progress?.[2]?.[key]) || 0), 0);
      const state = ![0, 2, 4].includes(it.update_result ?? 0) ? 'failed'
        : it.completed ? 'done'
        : it.queue_index === -1 && it.deferred_time ? 'later'
        : it.paused || all.paused ? 'paused'
        : it.active || active ? 'loading'
        : it.queue_index >= 0 ? 'waiting' : 'later';
      const percent = Number(active ? all.overall_percent_complete : it.overall_percent_complete) || 0;
      const left = Number(all.overall_estimated_time_remaining_sec);
      return {appId:it.appid, name:name(it.appid), state,
        part:state === 'done' ? 1 : Math.min(Math.max(percent / 100, 0), 1),
        bytes:sum('bytes_in_progress'), total:sum('bytes_total'),
        speed:state === 'loading' && active ? Number(all.update_network_bytes_per_second) || 0 : 0,
        seconds:state === 'loading' && active && left > 0 ? left : null,
        ended:it.completed && it.completed_time ? it.completed_time : null,
        error:state === 'failed' ? String(it.update_error ?? '').slice(0, 200) : ''};
    });"""
_GAMES = """
    const games = window.@WINDOWS_ROOT@?.@RUNNING@;
    if (!Array.isArray(games)) return null;
    return games.slice(0, MOST).map(it => ({appId:it.appid, name:name(it.appid)}));"""
_NEWS_OF = {
    "downloads": (
        _DOWNLOADS,
        [["Downloads", "RegisterForDownloadItems"], ["Downloads", "RegisterForDownloadOverview"]],
    ),
    "games": (_GAMES, [["GameSessions", "RegisterForAppLifetimeNotifications"]]),
}
NEWS = tuple(_NEWS_OF)


def news(what, seen=0, wait=NEWS_WAIT):
    """The question for one kind of news. `seen`: the mark that came with the last answer, or 0."""
    read, listens = _NEWS_OF[what]
    if not _integer(seen, 0, 2**32 - 1):
        raise ValueError("seen")
    text = _NEWS.replace("READ", read).replace("LISTENS", json.dumps(listens))
    text = text.replace("MOST", str(NEWS_MOST)).replace("SEEN", str(seen))
    return page_script(text.replace("WAIT", str(int(wait * 1000))))


def _amount(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _download(it):
    return (
        it["state"] in STATES
        and all(_amount(it[key]) for key in ("part", "bytes", "total", "speed"))
        and it["part"] <= 1
        and all(it[key] is None or _amount(it[key]) for key in ("seconds", "ended"))
        and type(it["error"]) is str
        and len(it["error"]) <= NEWS_TEXT
    )


_DOWNLOAD_KEYS = set("appId name state part bytes total speed seconds ended error".split())


def news_ok(what, answer):
    """Is this an answer to that question, in the form that plugins are promised?"""
    if type(answer) is not dict or answer.get("ok") is not True:
        return False
    if not _integer(answer.get("seen"), 0, 2**32 - 1) or "items" not in answer:
        return False
    items = answer["items"]
    if items is None:
        return True
    keys = _DOWNLOAD_KEYS if what == "downloads" else {"appId", "name"}
    return (
        type(items) is list
        and len(items) <= NEWS_MOST
        and all(
            type(it) is dict
            and set(it) == keys
            and _integer(it["appId"], 1, MAX_APP_ID)
            and type(it["name"]) is str
            and len(it["name"]) <= NEWS_TEXT
            and (what == "games" or _download(it))
            for it in items
        )
    )


class ProviderFailure(Exception):
    def __init__(self, code):
        self.code = code


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _app(value):
    if type(value) is not dict or set(value) != {"appId", *CATEGORY_FIELDS}:
        return False
    return _integer(value["appId"], 1, MAX_APP_ID) and all(
        value[k] is None or _integer(value[k], 0, 2**31 - 1) for k in CATEGORY_FIELDS
    )


def _partial(value):
    return any(value[k] is None for k in CATEGORY_FIELDS)


def _empty(value):
    return value is None or value == 0 or value == "0" or value == ""


def _validate(operation, data, app_id):
    if type(data) is not dict:
        return False
    if operation == "focus":
        if set(data) != {"status", *FOCUS_FIELDS}:
            return False
        values = [data[k] for k in FOCUS_FIELDS]
        if not all(
            v is None
            or (type(v) is str and len(v) <= 256)
            or (type(v) in (int, float) and math.isfinite(v))
            for v in values
        ):
            return False
        return data["status"] == ("empty" if all(_empty(v) for v in values) else "present")
    if operation == "app":
        if set(data) != {"status", "app"}:
            return False
        app = data["app"]
        if app is None:
            return data["status"] == "not_found"
        return (
            _app(app)
            and app["appId"] == app_id
            and data["status"] == ("partial" if _partial(app) else "present")
        )
    if set(data) != {"status", "apps", "visibleCount", "truncated"}:
        return False
    apps, count, truncated = data["apps"], data["visibleCount"], data["truncated"]
    if (
        type(apps) is not list
        or not _integer(count, 0, 2**31 - 1)
        or type(truncated) is not bool
        or len(apps) != min(count, MAX_APPS)
        or truncated != (count > MAX_APPS)
        or not all(_app(a) for a in apps)
    ):
        return False
    if len({a["appId"] for a in apps}) != len(apps):
        return False
    return data["status"] == (
        "empty" if count == 0 else "partial" if any(_partial(a) for a in apps) else "present"
    )


class SteamReadProvider:
    """Transport implements async list_targets/evaluate and sync is_current.

    Target refs are opaque host leases carrying session/context epochs. This class
    never opens or owns target sessions and never exposes its transport to plugins.
    """

    def __init__(self, transport, *, timeout=2.0):
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 5:
            raise ValueError("timeout")
        self._transport = transport
        self._timeout = timeout
        self._epoch = 0
        self._disposed = False
        self._pending = set()
        self._cancel_requested = set()

    def _cancel_once(self, task):
        if not task.done() and task not in self._cancel_requested:
            self._cancel_requested.add(task)
            if not task.cancelling():
                task.cancel()

    async def _drain(self, task):
        # Shield only the owned child's cleanup, never the caller's entire read.
        # Further caller cancellation remains visible in cancelling() and is
        # propagated after cleanup. It must not inject another cancel into the
        # child's asynchronous transport finally block.
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                pass
            except Exception:
                break
        if not task.cancelled():
            task.exception()

    def invalidate(self):
        self._epoch += 1
        # Only cancel child tasks created by read(), never its caller's task or
        # shared transport session. Awaiters drain these children before return.
        for task in tuple(self._pending):
            self._cancel_once(task)

    def dispose(self):
        if not self._disposed:
            self._disposed = True
            self.invalidate()

    def _check(self, epoch, ref=None):
        if self._disposed:
            raise ProviderFailure("provider_disposed")
        if epoch != self._epoch or (ref is not None and not self._transport.is_current(ref)):
            raise ProviderFailure("stale_context")

    async def _evaluate(self, ref, expression, epoch):
        self._check(epoch, ref)
        try:
            result = await self._transport.evaluate(ref, expression)
        except Exception:
            # A transport failure may be the first indication of a revoked
            # lease. Preserve lifecycle reasons via host state, never raw text.
            self._check(epoch, ref)
            raise
        self._check(epoch, ref)
        if type(result) is not dict or "exceptionDetails" in result:
            raise ProviderFailure("provider_read_failed")
        remote = result.get("result")
        if type(remote) is not dict or "objectId" in remote or "value" not in remote:
            raise ProviderFailure("invalid_provider_result")
        value = remote["value"]
        try:
            if len(json.dumps(value, allow_nan=False).encode("utf-8")) > MAX_BYTES:
                raise ProviderFailure("result_limit")
        except (ValueError, TypeError, OverflowError, RecursionError):
            raise ProviderFailure("invalid_provider_result") from None
        if type(value) is dict and set(value) == {"providerError"}:
            code = value["providerError"]
            if code in (
                "context_unavailable",
                "capability_unavailable",
                "invalid_provider_result",
                "provider_read_failed",
            ):
                raise ProviderFailure(code)
            raise ProviderFailure("invalid_provider_result")
        return value

    async def _perform(self, operation, app_id, epoch):
        self._check(epoch)
        refs = await self._transport.list_targets()
        self._check(epoch)
        if type(refs) not in (list, tuple):
            raise ProviderFailure("context_unavailable")
        if len(refs) > MAX_TARGETS:
            raise ProviderFailure("inventory_limit")
        if not refs:
            raise ProviderFailure("target_unavailable")
        selected, failures = [], 0
        capability = "focus" if operation == "focus" else "apps"
        for ref in refs:
            try:
                caps = await self._evaluate(ref, PROBE, epoch)
                if (
                    type(caps) is not dict
                    or set(caps) != {"apps", "focus"}
                    or not all(type(v) is bool for v in caps.values())
                ):
                    raise ProviderFailure("invalid_provider_result")
                if caps[capability]:
                    selected.append(ref)
            except ProviderFailure as error:
                if error.code in ("stale_context", "provider_disposed"):
                    raise
                failures += 1
            except Exception:
                failures += 1
        if not selected:
            raise ProviderFailure("context_unavailable" if failures else "capability_unavailable")
        if failures:
            raise ProviderFailure("context_unavailable")
        if len(selected) > 1:
            raise ProviderFailure("ambiguous_context")
        expression = (
            FOCUS
            if operation == "focus"
            else VISIBLE_APPS
            if operation == "visibleApps"
            else _LOOKUP.replace("APP_ID", str(app_id))
        )
        data = await self._evaluate(selected[0], expression, epoch)
        if not _validate(operation, data, app_id):
            raise ProviderFailure("invalid_provider_result")
        self._check(epoch, selected[0])
        return {
            "ok": True,
            "available": True,
            "source": "steam-focus-cache" if operation == "focus" else "steam-appstore-cache",
            "data": data,
        }

    async def read(self, operation, args=None):
        task = None
        epoch = self._epoch
        try:
            if type(operation) is not str or operation not in ("visibleApps", "app", "focus"):
                raise ProviderFailure("unknown_operation")
            args = {} if args is None else args
            if type(args) is not dict or set(args) != ({"appId"} if operation == "app" else set()):
                raise ProviderFailure("invalid_arguments")
            app_id = args.get("appId")
            if operation == "app" and not _integer(app_id, 1, MAX_APP_ID):
                raise ProviderFailure("invalid_arguments")
            self._check(epoch)
            task = asyncio.create_task(self._perform(operation, app_id, epoch))
            self._pending.add(task)
            result = await asyncio.wait_for(asyncio.shield(task), self._timeout)
            self._check(epoch)
            return result
        except asyncio.CancelledError:
            # External caller cancellation retains its normal semantics even if
            # it races with invalidation. Lifecycle cancellation affects only our
            # owned child and returns a specific sanitized failure to its caller.
            if asyncio.current_task().cancelling():
                raise
            if self._disposed:
                code = "provider_disposed"
            elif epoch != self._epoch:
                code = "stale_context"
            else:
                raise
        except asyncio.TimeoutError:
            code = "provider_timeout"
        except ProviderFailure as error:
            code = error.code
        except Exception:
            code = "provider_read_failed"
        finally:
            if task is not None:
                self._cancel_once(task)
                try:
                    await self._drain(task)
                finally:
                    self._pending.discard(task)
                    self._cancel_requested.discard(task)
                if asyncio.current_task().cancelling():
                    raise asyncio.CancelledError
        # Lifecycle changes may arrive while a timed-out read is draining.
        if task is not None:
            if self._disposed:
                code = "provider_disposed"
            elif epoch != self._epoch:
                code = "stale_context"
        return {"ok": False, "available": False, "code": code}
