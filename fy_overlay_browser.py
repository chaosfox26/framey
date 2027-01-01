import asyncio
import json
import re
import urllib.parse

import fy_platform

KEY = fy_platform.PANEL_OVERLAY
OWNER = "FrameyOverlayBrowser/1"
DEADLINE = 8
MESSAGE_MAX = 65536
EVENT_MAX = 64
TARGET_MAX = 256
LOADING = 60000  # Milliseconds after a page opens in which a missing part may still be loading.
DRAW = 100  # Milliseconds between hiding and closing, so that Steam has drawn at least once without the window.
STUCK = (
    1000  # Milliseconds that Steam gets to say it is hidden. After that it is closed all the same.
)
KEEP = 30000  # Milliseconds a window waits for the next Framey after the last one ended. Then the page closes it.
# Everything that has worked by the time the separate panel is in place.
WINDOW_CHECKS = (
    "debugger",
    "shared_page",
    "popup",
    "overlay_library",
    "overlay_interface",
    "steamvr",
    "steam_window",
)
_IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")


class _Failure(Exception):
    def __init__(self, code):
        self.code = code


def _websocket(target):
    identifier = target.get("id")
    raw = target.get("webSocketDebuggerUrl")
    if (
        not isinstance(identifier, str)
        or not _IDENTIFIER.fullmatch(identifier)
        or not isinstance(raw, str)
        or len(raw) > 512
        or any(ord(c) < 33 for c in raw)
    ):
        raise _Failure("endpoint_unavailable")
    try:
        url = urllib.parse.urlsplit(raw)
        if (
            url.scheme != "ws"
            or url.netloc != "%s:%d" % (fy_platform.DEBUG_HOST, fy_platform.DEBUG_PORT)
            or url.path != "/devtools/page/" + identifier
            or url.query
            or url.fragment
        ):
            raise _Failure("endpoint_unavailable")
    except ValueError:
        raise _Failure("endpoint_unavailable") from None
    return raw


def _expression(action, layout="window", launcher_width=382):
    if not isinstance(layout, str) or layout not in ("compact", "window"):
        raise ValueError("invalid_layout")
    if type(launcher_width) is not int or not 382 <= launcher_width <= 662:
        raise ValueError("invalid_launcher_width")
    config = json.dumps(
        {
            "owner": OWNER,
            "key": KEY,
            "action": action,
            "layout": layout,
            "width": launcher_width if layout == "compact" else 800,
            "loading": LOADING,
            "draw": DRAW,
            "stuck": STUCK,
            "keep": KEEP,
        },
        ensure_ascii=True,
        allow_nan=False,
    )
    return fy_platform.page_script("""(async () => {
  const config = CONFIG;
  const failure = code => ({ok: false, code});
  if (config.action === 'target') {
    try {
      if (location.origin !== '@PAGE_ORIGIN@') return failure('target_context_unavailable');
      const store = window.@FOCUS_STORE@;
      if (!store || typeof store !== 'object' || Array.isArray(store)) return failure('target_context_unavailable');
      const getters = @FOCUS_GETTERS@.map(name => store[name]);
      if (!getters.every(getter => typeof getter === 'function')) return failure('target_context_unavailable');
      const values = getters.map(getter => getter.call(store));
      if (!values.every(value => value == null || typeof value === 'string' ||
          (typeof value === 'number' && Number.isFinite(value)))) return failure('target_context_unavailable');
      const empty = value => value == null || value === 0 || value === '0' || value === '';
      return values.every(empty) ? {ok: true, target: 'steam'} : failure('app_target_unavailable');
    } catch {
      return failure('target_context_unavailable');
    }
  }
  if (location.origin !== '@PAGE_ORIGIN@') return failure('context_changed');
  const owned = value => value && typeof value === 'object' &&
    value.owner === config.owner && value.key === config.key && value.popup !== window;
  let record = window.__frameyPanelHost;
  if (record !== undefined && !owned(record)) return failure('ownership_conflict');
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const hide = async (record, native) => {
    await native.@WINDOW_HIDE@();
    record.hidden = Date.now();
  };
  // Whoever ends does not wait for ever for Steam to say that it is hidden, and goes on when Steam cannot hide it.
  const hideInTime = async (record, native) => {
    let timer;
    const late = new Promise(resolve => { timer = setTimeout(resolve, config.stuck); });
    await Promise.race([hide(record, native).catch(() => {}), late]);
    clearTimeout(timer);
  };
  // The one way in which a window is closed: hidden first, then a pause in which Steam draws without it.
  const putAway = async (record, native) => {
    if (record.hidden === undefined) {
      await hideInTime(record, native);
      if (record.hidden === undefined) record.hidden = Date.now();
    }
    const left = config.draw - (Date.now() - record.hidden);
    if (left > 0) await wait(left);
    await native.@WINDOW_CLOSE@();
    window.__frameyPanelClosed = Date.now();
    if (window.__frameyPanelHost !== record) return;
    // Give asynchronous window destruction a bounded chance to complete.
    // A still-open popup keeps its ownership guard; no idle timer remains.
    record.state = 'closing';
    for (let attempt = 0; attempt < 10 && window.__frameyPanelHost === record &&
         record.popup.closed !== true; attempt++) await wait(25);
    if (record.popup.closed === true && window.__frameyPanelHost === record) {
      delete window.__frameyPanelHost;
    }
  };
  const windowOf = record => record.popup && record.popup.@CLIENT@ && record.popup.@CLIENT@.Window;
  const drawnIn = record => {
    try { return record.popup.document.querySelector('[data-fy]'); } catch { return null; }
  };
  // Framey ends. The next one can have this window; if none comes, the page closes it by itself. A Framey from before
  // this was written stops no timer, but it draws something new in the window.
  const leave = (record, native) => {
    const old = drawnIn(record);
    record.left = setTimeout(async () => {
      delete record.left;
      const now = drawnIn(record);
      if (window.__frameyPanelHost !== record || record.busy || (now && now !== old)) return;
      record.busy = true;
      try { await putAway(record, native); } catch {} finally { record.busy = false; }
    }, config.keep);
  };
  const manager = window.@POPUP_MANAGER@;
  const factory = manager && manager.constructor && manager.constructor.@POPUP_FACTORY@;
  if (record && record.popup && record.popup.closed === true && window.__frameyPanelHost === record) {
    delete window.__frameyPanelHost;
    record = undefined;
  }
  if (config.action === 'probe') {
    const closed = window.__frameyPanelClosed;
    const ago = typeof closed === 'number' ? {closed: (Date.now() - closed) / 1000} : {};
    return {ok: true, available: typeof factory === 'function', ...ago};
  }
  const wasLeft = Boolean(record) && record.left !== undefined;
  if (wasLeft) {
    clearTimeout(record.left);
    delete record.left;
  }
  if (record && config.action === 'ensure' &&
      ((record.layout === undefined ? 'window' : record.layout) !== config.layout ||
       (record.width === undefined ? (record.layout === 'compact' ? 382 : 800) : record.width) !== config.width)) {
    if (!wasLeft || record.busy) return failure('layout_conflict');
    // The Framey before left it in another size, and nobody needs that one any more.
    record.busy = true;
    try { await putAway(record, windowOf(record)); } catch { return failure('window_command_failed'); }
    finally { record.busy = false; }
    if (window.__frameyPanelHost !== undefined) return failure('popup_closing');
    record = undefined;
  }
  let created = false;
  if (!record && config.action !== 'ensure') {
    return config.action === 'show' ? failure('popup_missing') : {ok: true, absent: true};
  }
  if (!record) {
    if (typeof factory !== 'function') {
      const age = window.performance && performance.now();
      return failure(age < config.loading ? 'page_loading' : 'factory_unavailable');
    }
    record = {owner: config.owner, key: config.key, layout: config.layout, width: config.width,
              popup: null, element: null,
              state: 'creating', pending: null, busy: false};
    window.__frameyPanelHost = record;
    created = true;
    record.pending = (async () => {
      try {
        const result = await factory.call(manager.constructor, 'Framey_Panel', {
          browserType: 1, eCreationFlags: 2, @WINDOW_KEY@: config.key,
          title: 'Framey', dimensions: {
            width: config.width,
            height: config.layout === 'compact' ? 140 : 720, left: 0, top: 0
          }
        });
        if (!result || !result.popup || result.popup === window) { record.state = 'failed'; return; }
        record.popup = result.popup;
        record.element = result.element;
        const native = record.popup.@CLIENT@ && record.popup.@CLIENT@.Window;
        if (window.__frameyPanelHost !== record) {
          // Only this just-created reference is ours; never touch its replacement.
          if (native && typeof native.@WINDOW_CLOSE@ === 'function') await native.@WINDOW_CLOSE@();
          record.state = 'failed'; return;
        }
        if (!native || typeof native.@WINDOW_HIDE@ !== 'function') {
          record.state = 'failed'; return;
        }
        await hide(record, native);
        record.state = 'ready';
      } catch {
        record.state = 'failed';
      }
    })();
  }
  try {
    if (record.pending) await record.pending;
    if (window.__frameyPanelHost !== record || !owned(record)) return failure('ownership_conflict');
    const ends = config.action === 'close' || config.action === 'leave';
    if (ends && !record.popup) {
      delete window.__frameyPanelHost;
      return {ok: true, absent: true};
    }
    if (record.state === 'closing') return failure('popup_closing');
    if (record.state !== 'ready' && !ends) return failure('creation_failed');
    if (created && config.action === 'ensure') return {ok: true, created: true, requested: 'hide'};
    // Whoever ends waits for a command that is under way: refused, it would leave a window that nobody owns.
    for (let i = 0; ends && record.busy && i < 40; i++) await wait(25);
    if (ends && window.__frameyPanelHost !== record) return {ok: true, absent: true};
    if (record.busy && !ends) return failure('popup_busy');
    const native = windowOf(record);
    const action = config.action === 'leave' && record.state !== 'ready' ? 'close' : config.action;
    const method = action === 'show' ? '@WINDOW_SHOW@' : action === 'close' ? '@WINDOW_CLOSE@' : '@WINDOW_HIDE@';
    if (!native || typeof native[method] !== 'function') return failure('window_api_unavailable');
    record.busy = true;
    try {
      // Retain the native receiver. Completion acknowledges the command only;
      // visibility is verified separately through the compositor adapter.
      if (action === 'close') await putAway(record, native);
      else if (action === 'show') {
        delete record.hidden;
        await native[method]();
      } else if (action === 'leave') {
        await hideInTime(record, native);
        leave(record, native);
      } else await hide(record, native);
      return {ok: true, created, requested: config.action === 'ensure' ? 'hide' : config.action};
    } finally {
      record.busy = false;
    }
  } catch {
    return failure('window_command_failed');
  }
})()""").replace("CONFIG", config, 1)


class OverlayBrowser:
    def __init__(self, host):
        self.host = host
        self._lock = asyncio.Lock()
        self._serial = 0
        self.untouched = False  # Asked to make a window, Steam did not even answer a small question. So there is none.

    async def _ask(self, ws, expression, gesture=False):
        """Let the page run this, and return what it says."""
        self._serial += 1
        request_id = self._serial
        await ws.send(
            {
                "id": request_id,
                "method": "Runtime.evaluate",
                "params": {
                    "expression": expression,
                    "returnByValue": True,
                    "awaitPromise": True,
                    "userGesture": gesture,
                },
            }
        )
        for _ in range(EVENT_MAX):
            raw = await ws.recv()
            if not isinstance(raw, str) or len(raw.encode("utf-8")) > MESSAGE_MAX:
                raise _Failure("debugger_reply_failed")
            message = json.loads(raw)
            if not isinstance(message, dict):
                raise _Failure("debugger_reply_failed")
            if type(message.get("id")) is not int or message["id"] != request_id:
                continue
            result = message.get("result")
            if "error" in message or not isinstance(result, dict) or "exceptionDetails" in result:
                raise _Failure("window_command_failed")
            remote = result.get("result")
            return remote.get("value") if isinstance(remote, dict) else None
        raise _Failure("debugger_reply_failed")

    async def _run(self, action, layout="window", launcher_width=382):
        if not isinstance(layout, str) or layout not in ("compact", "window"):
            return self._failure("invalid_layout")
        if type(launcher_width) is not int or not 382 <= launcher_width <= 662:
            return self._failure("invalid_launcher_width")
        ws = None
        self.untouched = action == "ensure"
        try:
            async with asyncio.timeout(DEADLINE):
                async with self._lock:
                    if self.host.cdp_owner_ok() is not True:
                        raise _Failure("debugger_unavailable")
                    targets = await self.host.tabs()
                    if not isinstance(targets, list) or len(targets) > TARGET_MAX:
                        raise _Failure("context_unavailable")
                    page = fy_platform.shared_page(targets)
                    if page is None:
                        raise _Failure("context_unavailable")
                    endpoint = _websocket(page)
                    ws = await self.host.WS.open(endpoint)
                    if action in ("ensure", "probe"):
                        await self._ask(ws, "1")
                        self.untouched = False
                    script = _expression(action, layout, launcher_width)
                    value = await self._ask(ws, script, action != "target")
                    if not isinstance(value, dict) or type(value.get("ok")) is not bool:
                        raise _Failure("debugger_reply_failed")
                    if action == "target":
                        if value["ok"] is not True:
                            code = value.get("code")
                            if (
                                set(value) != {"ok", "code"}
                                or not isinstance(code, str)
                                or code
                                not in {"app_target_unavailable", "target_context_unavailable"}
                            ):
                                raise _Failure("debugger_reply_failed")
                            raise _Failure(code)
                        if set(value) != {"ok", "target"} or value.get("target") != "steam":
                            raise _Failure("debugger_reply_failed")
                        return {"ok": True, "target": "steam"}
                    if value["ok"] is not True:
                        code = value.get("code")
                        allowed = {
                            "context_changed",
                            "ownership_conflict",
                            "popup_missing",
                            "factory_unavailable",
                            "page_loading",
                            "creation_failed",
                            "popup_busy",
                            "window_api_unavailable",
                            "window_command_failed",
                            "popup_closing",
                            "layout_conflict",
                        }
                        raise _Failure(
                            code
                            if isinstance(code, str) and code in allowed
                            else "window_command_failed"
                        )
                    answer = {"ok": True, "key": KEY}
                    if action == "probe":
                        if type(value.get("available")) is not bool:
                            raise _Failure("debugger_reply_failed")
                        answer["available"] = value["available"]
                        if type(value.get("closed")) in (int, float):
                            answer["closed"] = value["closed"]  # Seconds since a window was closed.
                    elif value.get("absent") is True:
                        if action not in ("hide", "close", "leave"):
                            raise _Failure("debugger_reply_failed")
                        answer["absent"] = True
                    else:
                        expected = "hide" if action == "ensure" else action
                        if (
                            value.get("requested") != expected
                            or type(value.get("created")) is not bool
                        ):
                            raise _Failure("debugger_reply_failed")
                        answer["created"] = value["created"]
                        answer["requested"] = value["requested"]
                    return answer
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return self._failure("timeout")
        except _Failure as error:
            return self._failure(error.code)
        except Exception:
            return self._failure("debugger_unavailable")
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass

    @staticmethod
    def _failure(code):
        return {
            "ok": False,
            "error": "Framey's separate panel is unavailable; use the Steam panel.",
            "code": code,
        }

    async def ensure(self, layout="window", launcher_width=382):
        return await self._run("ensure", layout, launcher_width)

    async def active_target(self):
        return await self._run("target")

    async def probe(self):
        result = await self._run("probe")
        if not result.get("ok"):
            result["available"] = False
        return result

    async def show(self):
        return await self._run("show")

    async def hide(self):
        return await self._run("hide")

    async def close(self):
        """Hidden, a pause for Steam to draw, then closed. Steam's page keeps this order also when Framey ends meanwhile."""
        return await self._run("close")

    async def leave(self):
        """Hide the window for the next Framey, whose `ensure` finds it. After KEEP the page closes it by itself."""
        return await self._run("leave")
