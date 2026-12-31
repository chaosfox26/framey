import asyncio
import copy
import inspect
import json
import math
import typing

import fy_overlay
import fy_overlay_browser
import fy_overlay_helper
import fy_panel_trouble
import fy_platform


MODES = ("embedded", "dashboard", "floating", "compact", "window")
POLL_INTERVAL = 0.5
RARE_LOOK = 30.0  # While the helper looks. Only for a helper that stands still and cannot even end.
ALIGN_INTERVAL = 1.0
FIND_TIMEOUT = 1.0
LAUNCHER_WIDTH = 462  # What inject.js reports; another size rebuilds the window.
NATIVE_TIMEOUT = 4.0  # The helper gives up sooner; this only guards against a fault in it.
SWITCH_TIMEOUT = 15.0
CLOSE_TIMEOUT = 1.0
MISSES_BEFORE_MOVE = 3  # Looks in a row without Steam's window before an open page moves.
VISIBILITY_ATTEMPTS = 5
VISIBILITY_INTERVAL = 0.05
ERROR = fy_panel_trouble.ERROR
BEHIND_APP = "Framey is in Steam's main window, which your game may hide."
STARTING = "Framey is still starting. Press again in a moment."
CLOSING = fy_platform.WINDOW_PROBLEMS["popup_closing"]
INPUT_NOTICE = (
    "Controller pointers may interrupt game controls while the floating panel is visible."
)


class _Failure(Exception):
    """`code` is an adapter's reason, looked up in fy_platform.WINDOW_PROBLEMS."""

    def __init__(self, code=None):
        super().__init__()
        self.code = code


class _Superseded(Exception):
    pass


def _code(error):
    return getattr(error, "code", None)


async def _await(value):
    return await value if inspect.isawaitable(value) else value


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


class Controller:
    def __init__(self, host, native_factory=None, browser_factory=None, native_runner=None):
        self.host = host
        self._native_factory = native_factory or fy_overlay_helper.Helper
        self._browser_factory = browser_factory or fy_overlay_browser.OverlayBrowser
        self._runner = native_runner or asyncio.to_thread
        self.supported = (
            True if native_factory is not None else fy_overlay.NativeOverlay.supported()
        )
        self._open = getattr(host, "PANEL", False) is True
        self.mode, self.available, self.visible, self.error = (
            "embedded",
            self.supported,
            self._open,
            None,
        )
        self._native = self._browser = None
        self._native_task = self._cleanup = self._monitor = None
        self._browser_closing = None
        self._native_lock = asyncio.Lock()
        self._sync_lock = asyncio.Lock()
        self._revision = 0
        self._pending = None
        self._requested = None
        self._busy = self._applying = self._recovering = self._closed = False
        self._wake = asyncio.Event()
        self._sleeping = False  # The helper looks, until anybody asks it something.
        self._shown = self._interactive = self._ui_visible = None
        self._menu_open = True  # What SteamVR said last.
        self._misses = 0
        self._last_align = 0.0
        self._last_poll = 0.0
        self._anchor_x = 0.5
        self._launcher_width = LAUNCHER_WIDTH
        self._launcher_flow = False
        self._launcher_task = None
        self._opening = self._explaining = False
        self._prepared_width = None
        self._trouble = fy_panel_trouble.Trouble(host)

    def status(self):
        pending = not self._closed and (
            self._pending is not None
            or self._busy
            or self._applying
            or self._launcher_task is not None
        )
        result = {
            "mode": self.mode,
            "layout": "compact" if self.mode == "compact" else "window",
            "placements": {"compact": bool(self.supported), "window": bool(self.supported)},
            "target_scope": "steam",
            "available": bool(self.available),
            "active": bool(self.visible),
            "visible": bool(self.visible),
            "open": self._open,
            "pending": pending,
            "requested_mode": (
                self._pending["mode"]
                if self._pending
                else self._requested or ("compact" if self._launcher_task is not None else None)
            )
            if pending
            else None,
            "supported": bool(self.supported),
        }
        if self.error:
            result["error"] = self.error
        if self._trouble.inside:
            result["inside_steam"] = True
        if self.mode == "floating":
            result["input_notice"] = INPUT_NOTICE
        return result

    def _now(self):
        return asyncio.get_running_loop().time()

    def refresh_offer(self):

        if not self._closed and self.mode == "embedded":
            self.available = bool(self.supported)
        return self.status()

    async def _call(self, name, *args):
        fn = getattr(self.host, name, None)
        if not callable(fn):
            raise _Failure()
        result = await _await(fn(*args))
        if result is False or isinstance(result, dict) and result.get("ok") is False:
            raise _Failure()
        return result

    async def _native_call(self, name, *args, drain=False):
        async with self._native_lock:
            if self._closed and not drain:
                raise _Failure()
            if self._native_task is not None and not self._native_task.done():
                raise _Failure("steamvr_silent")
            native = self._native
            if native is None:
                raise _Failure()
            if self._sleeping:
                self._wake.set()
            task = self._native_task = asyncio.create_task(
                self._runner(getattr(native, name), *args)
            )
            task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
            if drain:
                result = await asyncio.shield(task)
            else:
                done, _ = await asyncio.wait((task,), timeout=NATIVE_TIMEOUT)
                if not done:
                    raise _Failure("steamvr_silent")
                result = task.result()
            if isinstance(result, dict) and (
                result.get("ok") is False or result.get("available") is False
            ):
                raise _Failure(getattr(native, "problem", None))
            if name in ("dashboard_visible", "own_visible", "steam_visible") and (
                type(result) is not bool or getattr(native, "last_error", None)
            ):
                raise _Failure(getattr(native, "problem", None))
            return result

    def _retire(self):
        if self._cleanup is None or self._cleanup.done():
            self._cleanup = asyncio.create_task(self._cleanup_native())
            self._cleanup.add_done_callback(
                lambda done: None if done.cancelled() else done.exception()
            )
        return self._cleanup

    async def _cleanup_native(self):

        task = self._native_task
        if task is not None and not task.done():
            try:
                await asyncio.shield(task)
            except Exception:
                pass
        for name, args in (("interactive", (False,)), ("hide_own", ()), ("close", ())):
            if self._native is not None:
                try:
                    await self._native_call(name, *args, drain=True)
                except Exception:
                    pass
        self._native = None
        self._prepared_width = None
        self._shown = self._interactive = None

    async def _browser_call(self, name, *args):
        if self._closed or self._browser is None:
            raise _Failure()
        result = await getattr(self._browser, name)(*args)
        if not isinstance(result, dict) or result.get("ok") is not True:
            raise _Failure(result.get("code") if isinstance(result, dict) else None)
        return result

    async def _close_browser(self):
        browser, self._browser = self._browser, None
        if browser is not None:
            self._browser_closing = asyncio.create_task(browser.close())
            self._browser_closing.add_done_callback(
                lambda done: None if done.cancelled() else done.exception()
            )
        if self._browser_closing is not None:
            await asyncio.wait((self._browser_closing,), timeout=CLOSE_TIMEOUT)

    async def _prepare_native(self, mode):
        if not self.supported:
            raise _Failure("library_unavailable")
        if self._closed or self._native is not None:
            raise _Failure()
        self._native = self._native_factory(enabled=True)
        await self._native_call("probe")
        if self._closed:
            raise _Failure()
        self._browser = self._browser_factory(self.host)
        if mode == "compact":
            await self._browser_call("ensure", "compact", self._launcher_width)
            self._prepared_width = self._launcher_width
        else:
            await self._browser_call("ensure")
            self._prepared_width = None
        if self._closed:
            raise _Failure()
        try:
            async with asyncio.timeout(FIND_TIMEOUT):
                while not await self._native_call("find_own"):
                    await asyncio.sleep(0.1)
        except TimeoutError:
            raise _Failure("window_not_listed") from None
        await self._position(mode, self._native_call)
        self._last_align = asyncio.get_running_loop().time()
        self.available = True
        fy_platform.get(self.host).worked(*WINDOW_CHECKS)

    async def _position(self, mode, native):
        """A page stands beside Steam's window, whichever app is in front. Framey cannot find an
        app's own window, so it never says that it stands beside the app. Steam can hide its window
        for a moment while others open, so only a missing one sends the page above the bar, and an
        open page waits for some more looks: it must not jump away from under a press."""
        if mode == "compact":
            await native("position_above_bar", self._anchor_x, self._launcher_width)
        elif mode != "window":
            await native("position_right")
        else:
            try:
                await native("position_right", fy_overlay.STEAM_KEY)
            except _Failure as failure:
                if failure.code != "steam_window_unavailable":
                    raise
                self._misses += 1
                if self._shown is not True or self._misses >= MISSES_BEFORE_MOVE:
                    await native("window_above_bar")
            else:
                self._misses = 0

    async def target(self):
        """What is in front, as Steam says: {"ok": True} is Steam itself. {} when nobody knows."""
        try:
            async with asyncio.timeout(CLOSE_TIMEOUT):
                return await self._browser_factory(self.host).active_target()
        except Exception:
            return {}

    async def _app_in_front(self):
        """Whether Steam names an app in front. A VR game may be running when it names none."""
        return (await self.target()).get("code") == "app_target_unavailable"

    async def toggle_launcher(self, anchor_x=0.5, whole=False):
        """A press on Framey's button. `whole`: the window with Framey's first page at once, never the strip of tiles."""
        if (
            isinstance(anchor_x, bool)
            or not isinstance(anchor_x, (int, float))
            or not math.isfinite(anchor_x)
            or not 0 <= anchor_x <= 1
        ):
            return dict(self.status(), error="Launcher position is invalid.", code="bad_anchor")
        if self._closed:
            return dict(self.status(), error="Framey's panel is shutting down.", code="closed")
        if self._changing():
            if not self._open and self._launcher_task is None and not self._explaining:
                starting = self._trouble.starting
                await self._say_why(STARTING if starting else CLOSING.words)
            return self._busy_reply()
        self._launcher_task = asyncio.current_task()
        try:
            result = await self._toggle_launcher(anchor_x, whole)
        finally:
            await self._show_opening(False)
            self._launcher_task = None
        if result.get("error") and not self._open:
            await self._say_why(result["error"])
        elif self.mode == "compact" and self._open and not self.visible and not self._closed:
            # Framey appears together with Steam's menu, which SteamVR reports as closed.
            self._trouble.record("menu_closed")
            await self._say_why(fy_platform.WINDOW_PROBLEMS["menu_closed"].words)
        return dict(result, pending=self.status()["pending"])

    async def _say_why(self, reason):
        """Nothing is open, so the button is the only place where the person can read it."""
        await self._say(fy_panel_trouble.at_button(reason))

    async def _say(self, words):
        try:
            spoken = self.host.spoken(words)
            script = "window.FYBar&&FYBar.say&&FYBar.say(%s)" % json.dumps(spoken)
            await self._call("send", "bar", script)
        except Exception:
            pass

    def _closed_reply(self):
        """The person closed Framey. An older reason is no answer to that."""
        return {key: value for key, value in self.status().items() if key != "error"}

    async def _show_opening(self, on):
        """Opening can take 12 seconds when something is wrong. The button says that it goes on."""
        if self._opening == on:
            return
        self._opening = on
        try:
            words = "window.FYBar&&FYBar.busy&&FYBar.busy(%s)" % ("true" if on else "false")
            await self._call("send", "bar", words)
        except Exception:
            pass

    async def _open_inside(self, reason):
        """The simplest way Framey can still work: its panel in Steam's main page."""
        self._launcher_flow = False
        try:
            if getattr(self.host, "UI_SURFACE", "main") != "main":
                state = {"open": True, "tab": None, "layout": "window"}
                await asyncio.wait_for(
                    self._call("switch_panel_surface", "main", state), SWITCH_TIMEOUT
                )
            await self._call("panel", True)
            await self._call("ui_panel_route", "#home")
        except Exception:
            record = fy_platform.get(self.host)
            record.failed("main_page", "missing", "no_reply")
            self.error = fy_platform.CHECKS["main_page"].without + " " + ERROR
            await self._call("panel", False)
            return self.status()
        fy_platform.get(self.host).worked("main_page")
        self.error = reason
        notice = self._trouble.went_inside(reason)
        if notice is not None:
            try:
                await self._call("notify_page", "_core", "notice", notice)
            except Exception:
                pass
        if await self._app_in_front():
            await self._show_opening(False)  # Ending it later would take the words away.
            await self._say(BEHIND_APP)
        return self.status()

    async def _toggle_inside(self):
        if self._open:
            try:
                await self._call("ui_panel_route", None)
            except _Failure:
                pass  # The page is reloading, so there is nothing left to close in it.
            await self._call("panel", False)
            return self._closed_reply()
        return await self._open_inside(self._trouble.reason)

    async def _has_vanished(self):
        """The window can be gone for a moment before the regular look or its page says so."""
        if self._page_gone():
            return True
        try:
            await self._native_call("own_visible")
        except _Failure as failure:
            return failure.code == "window_lost"
        except Exception:
            pass
        return False

    async def _toggle_launcher(self, anchor_x, whole):
        if self.mode == "compact" and self._open and await self._has_vanished():
            # Nothing is on screen, so this press is meant to open Framey, not to close it.
            await self._lost(_Failure("window_lost"), True)
            if self._trouble.give_up():
                return await self._open_inside(self.error)
        self._trouble.look_again()
        try_window = self._trouble.try_window(self._now())
        if not self._trouble.inside:
            await self._let_go()
        letting_go = self._letting_go()
        if self._trouble.inside and self.mode == "embedded":
            if self._open or letting_go or not try_window:
                return await self._toggle_inside()
        elif letting_go:
            # SteamVR may never answer, so a second click must not wait for it.
            silent = self._cleanup is not None and not self._cleanup.done()
            reason = self._trouble.failed("steamvr_silent" if silent else "timeout", self._now())
            if self._trouble.give_up():
                return await self._open_inside(reason)
            return dict(self._busy_reply(), error=CLOSING.words)
        self._launcher_flow = True
        self._anchor_x = anchor_x
        # A menu with one tile that looks like the icon would seem as if nothing had opened.
        only_framey = whole or self._only_framey()
        mode, page = ("window", "#home") if only_framey else ("compact", "#launcher")
        if self.mode == mode and self._open:
            if not self.visible:
                # Nothing to see, so nothing to close: look again.
                return await self.panel_changed(True)
            await self._call("ui_panel_route", None)
            await self._call("panel", False)
            return self._closed_reply()
        await self._show_opening(True)
        width_reader = getattr(self.host, "launcher_width", None)
        try:
            width = await _await(width_reader()) if callable(width_reader) else LAUNCHER_WIDTH
        except Exception:
            width = LAUNCHER_WIDTH
        if self._closed:
            return dict(self.status(), error="Framey's panel is shutting down.", code="closed")
        valid = type(width) is int and 382 <= width <= 662
        self._launcher_width = width if valid else LAUNCHER_WIDTH
        await self._call("panel", True)
        if getattr(self.host, "PANEL", True) is not True:
            await self._call("panel", True)  # The old window was gone, and closing it said "off".
        prepared = await self.request(mode)
        if prepared.get("error"):
            if self._closed or prepared.get("code") == "busy":
                return prepared
            if self._trouble.give_up():
                return await self._open_inside(self.error)
            await self._call("panel", False)
            return prepared
        if self._pending is not None:
            self._pending["state"].update(tab=page, open=True)
            applied = await self.apply_pending()
            if applied.get("error"):
                if not self._closed and self._trouble.give_up():
                    return await self._open_inside(self.error)
                return applied
        await self._call("ui_panel_route", page)
        return self.status()

    def _only_framey(self):
        try:
            return self.host.only_framey() is True
        except Exception:
            return False  # The menu always works.

    async def launch(self, route):
        allowed = getattr(self.host, "panel_route_allowed", None)
        if not callable(allowed) or not await _await(allowed(route)):
            return dict(self.status(), error="This launcher page is unavailable.", code="bad_route")
        if self._trouble.inside and self.mode == "embedded":
            await self._call("ui_panel_route", route)
            return dict(self.status(), ok=True)
        self._launcher_flow = True
        prepared = await self.request("window")
        if prepared.get("error"):
            return prepared
        if self._pending is not None:
            self._pending["state"].update(tab=route, open=True)
        else:
            await self._call("ui_panel_route", route)
        return dict(self.status(), ok=True)

    def _busy_reply(self):
        return dict(self.status(), error="A panel change is already pending.", code="busy")

    def _changing(self):
        """A move is under way in Framey itself."""
        return bool(
            self._busy
            or self._applying
            or self._recovering
            or self._pending
            or self._launcher_task is not None
            and self._launcher_task is not asyncio.current_task()
        )

    def _letting_go(self):
        """The last separate panel is still being released by SteamVR or Steam."""
        return bool(
            self._cleanup is not None
            and not self._cleanup.done()
            or self._browser_closing is not None
            and not self._browser_closing.done()
        )

    async def _let_go(self):
        """Give the last panel a moment to finish closing. SteamVR may never answer."""
        closing = [
            task
            for task in (self._cleanup, self._browser_closing)
            if task is not None and not task.done()
        ]
        if closing:
            await asyncio.wait(closing, timeout=CLOSE_TIMEOUT)

    def _transition_busy(self):
        return self._changing() or self._letting_go()

    async def request(self, arg=None):
        mode = arg.get("mode") if isinstance(arg, dict) else arg
        if mode not in MODES:
            return dict(
                self.status(),
                error="Choose Above bottom bar or Beside active app.",
                code="bad_mode",
            )
        if self._closed:
            return dict(self.status(), error="Framey's panel is shutting down.", code="closed")
        if not self._changing():
            await self._let_go()
        if self._closed:
            return dict(self.status(), error="Framey's panel is shutting down.", code="closed")
        if self._transition_busy():
            return self._busy_reply()
        resize_launcher = mode == "compact" and self._prepared_width != self._launcher_width
        if mode == self.mode and not resize_launcher:
            return self.status()
        self._busy, self._requested = True, mode
        try:
            state = await self._call("capture_panel_state")
            if self._closed:
                raise _Failure()
            state = dict(state) if isinstance(state, dict) else {}
            self._open = getattr(self.host, "PANEL", False) is True
            state["open"] = self._open
            if mode != "embedded" and self.mode == "embedded":
                await self._prepare_native(mode)
            if self._closed:
                raise _Failure()
            self._pending = {"mode": mode, "state": state}
            self.error = None
            return self.status()
        except asyncio.CancelledError:
            if self.mode == "embedded":
                self._retire()
                await self._close_browser()
            raise
        except Exception as error:
            self.error = self._trouble.failed(_code(error), self._now())
            self.available = False
            if self.mode == "embedded":
                self._retire()
                await self._close_browser()
            return dict(
                self.status(),
                pending=False,
                requested_mode=None,
                code="unavailable",
            )
        finally:
            self._busy = False
            self._requested = None

    async def _publish_visibility(self, visible):
        if self._closed:
            return
        self.visible = bool(visible)
        if self._ui_visible != self.visible:
            await self._call("ui_panel_visibility", self.visible)
            self._ui_visible = self.visible

    async def _sync_native(self):
        async with self._sync_lock:
            while not self._closed and self.mode != "embedded":
                try:
                    if await self._sync_pass():
                        return
                except _Failure:
                    if self.mode != "embedded":
                        raise  # Otherwise somebody else saw the loss first and has dealt with it.

    async def _sync_pass(self):
        revision, mode, opened = self._revision, self.mode, self._open
        self._last_poll = asyncio.get_running_loop().time()

        def check():
            if self._closed or revision != self._revision:
                raise _Superseded()

        async def native(name, *args):
            check()
            result = await self._native_call(name, *args)
            check()
            return result

        async def browser(name):
            check()
            await self._browser_call(name)
            check()

        try:
            dashboard = await native("dashboard_visible") if opened else False
            if opened:
                self._menu_open = dashboard
            wanted = opened and (mode == "floating" or dashboard)
            if dashboard:
                fy_platform.get(self.host).worked("menu")
            now = asyncio.get_running_loop().time()
            if (
                wanted
                and dashboard
                and (self._shown is not True or now - self._last_align >= ALIGN_INTERVAL)
            ):
                await self._position(mode, native)
                self._last_align = now
            if not wanted and self._interactive is not False:
                await native("interactive", False)
                self._interactive = False
            if self._shown != wanted:
                if wanted:
                    await browser("show")
                    await native("show_own")
                else:
                    # SteamVR first: Steam's page can be slow, and the window would cover the game.
                    await native("hide_own")
                    await browser("hide")
                self._shown = wanted
            visible = await native("own_visible")
            if visible != wanted:
                # Each native call has its own time limit, so the count alone bounds this.
                for _ in range(VISIBILITY_ATTEMPTS):
                    await asyncio.sleep(VISIBILITY_INTERVAL)
                    check()
                    visible = await native("own_visible")
                    if visible == wanted:
                        break
                if visible != wanted:
                    raise _Failure("window_not_shown" if wanted else "window_not_hidden")
            interactive = mode == "floating" and visible and not dashboard and opened
            if self._interactive != interactive:
                await native("interactive", interactive)
                self._interactive = interactive
            await self._publish_visibility(visible)
            check()
            if not opened and callable(getattr(self._native, "rest", None)):
                await native("rest")  # SteamVR can quit without waiting for Framey.
            return True
        except _Superseded:
            self._shown = self._interactive = None
            return False

    async def _notify(self):
        if self._closed:
            return
        try:
            await self._call("notify_page", "_core", "panel_mode", self.status())
        except Exception:
            pass

    async def _fallback(self, state, error=None):
        # The native overlay has one owner. A click must wait until this one lets go.
        self._recovering = True
        try:
            await self._recover(state, error)
        finally:
            self._recovering = False

    async def _recover(self, state, error):
        self.error = self._trouble.failed(_code(error), self._now())
        self.available = False
        self.mode = "embedded"
        if self._launcher_flow:
            self._open = False
        state = dict(state, layout="window", open=self._open)
        self._revision += 1
        try:
            if not self._closed:
                await asyncio.wait_for(
                    self._call(
                        "switch_panel_surface", "none" if self._launcher_flow else "main", state
                    ),
                    SWITCH_TIMEOUT,
                )
                if not self._closed:
                    await self._publish_visibility(self._open)
        except Exception:
            self.visible = False
        self._retire()
        await self._close_browser()
        if self._launcher_flow and not self._closed:
            try:
                await self._call("panel", False)  # Nothing is open, so the button goes dark.
            except Exception:
                pass

    async def _lost(self, error, was_open):
        """A window that was in place has failed. Nobody is waiting for a click's answer here.

        It may speak or open Framey inside Steam, so never say `was_open` after the person closed it.
        With Steam's menu closed nobody asked for anything, so then it does not open there."""
        self._explaining = was_open
        try:
            await self._fallback({"open": was_open}, error)
            if was_open and self._launcher_task is None and not self._closed:
                if self._launcher_flow and self._menu_open and self._trouble.give_up():
                    self._recovering = True
                    try:
                        await self._open_inside(self.error)
                    finally:
                        self._recovering = False
                if not self._open and not self._closed:
                    await self._say_why(self.error)
        finally:
            self._explaining = False
        await self._notify()

    async def _switch(self, name, state):
        code = "page_not_loaded" if name == "panel" else "main_page_silent"
        try:
            await asyncio.wait_for(self._call("switch_panel_surface", name, state), SWITCH_TIMEOUT)
        except Exception:
            raise _Failure(code) from None

    async def _save_mode(self, mode):
        if self._closed:
            raise _Failure()
        try:
            cfg = copy.deepcopy(self.host.settings())
            cfg.setdefault("prefs", {})["panel_mode"] = mode
            await _await(self.host.save(cfg))
        except Exception:
            raise _Failure("settings_not_saved") from None

    async def apply_pending(self):
        if self._pending is None or self._applying or self._closed:
            return self.status()
        pending = self._pending
        self._applying = True
        self._revision += 1
        self._open = getattr(self.host, "PANEL", False) is True
        state: dict[str, object] = dict(pending["state"], open=self._open)
        mode = pending["mode"]
        try:
            resize_launcher = (
                mode == self.mode == "compact" and self._prepared_width != self._launcher_width
            )
            if (self.mode == "compact") != (mode == "compact") or resize_launcher:
                state["layout"] = "compact" if mode == "compact" else "window"
                if self.mode != "embedded" and mode != "embedded":
                    await self._switch("none" if self._launcher_flow else "main", state)
                    if self._closed:
                        raise _Failure()
                    self.mode = "embedded"
                    try:
                        await asyncio.wait_for(asyncio.shield(self._retire()), NATIVE_TIMEOUT)
                    except TimeoutError:
                        raise _Failure("steamvr_silent") from None
                    await self._close_browser()
                    if self._closed:
                        raise _Failure()
                    if self._browser_closing is not None and not self._browser_closing.done():
                        raise _Failure("popup_closing")
                    await self._prepare_native(mode)
            if (self.mode == "embedded") != (mode == "embedded"):
                await self._switch("main" if mode == "embedded" else "panel", state)
            if self._closed:
                raise _Failure()
            if self.mode == "embedded" and mode != "embedded":
                self.visible = False
            self.mode = mode
            if mode == "embedded":
                self._retire()
                await self._close_browser()
                if self._closed:
                    raise _Failure()
                await self._publish_visibility(self._open)
            else:
                await self._sync_native()
            if self._closed:
                raise _Failure()
            await self._save_mode(mode)
            self.error = None
            if mode != "embedded":
                self._trouble.opened(self._now())
        except asyncio.CancelledError:
            await self._fallback(state)
            raise
        except Exception as error:
            if self._launcher_flow and self._launcher_task is None:
                await self._lost(error, self._open)  # The launcher has gone, so the button says it.
            else:
                await self._fallback(state, error)
        finally:
            self._pending = None
            self._applying = False
            if not self._closed:
                await self._notify()
            self._ensure_monitor()
        return self.status()

    def _ensure_monitor(self):
        if (
            not self._closed
            and self.mode != "embedded"
            and (self._monitor is None or self._monitor.done())
        ):
            self._monitor = asyncio.create_task(self._watch())
            self._monitor.add_done_callback(
                lambda done: None if done.cancelled() else done.exception()
            )
        self._wake.set()

    async def _watch(self):
        while not self._closed and self.mode != "embedded":
            self._wake.clear()
            if not self._open:
                await self._wake.wait()
                continue
            left = POLL_INTERVAL - (asyncio.get_running_loop().time() - self._last_poll)
            if left > 0:
                try:
                    await asyncio.wait_for(self._wake.wait(), left)
                except asyncio.TimeoutError:
                    pass
                continue
            if not self._transition_busy():
                try:
                    await self._sync_native()
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    await self._lost(error, self._open)
                    return
            if not await self._sleep():
                try:
                    await asyncio.wait_for(self._wake.wait(), POLL_INTERVAL)
                except asyncio.TimeoutError:
                    pass

    async def _sleep(self):
        """With Steam's menu closed only the menu can change something. The helper looks for that and
        wakes Framey once. False when it does not, so that Framey goes on asking."""
        watch = getattr(self._native, "watch", None)
        if self._menu_open or self._shown is None or not callable(watch) or self._transition_busy():
            return False
        try:
            news: typing.Any = await self._native_call("watch", self._menu_open, self._shown)
        except Exception:
            return False  # The next question says what is wrong.
        if news is None:
            return False
        loop = asyncio.get_running_loop()
        self._sleeping = True
        try:
            loop.add_reader(news, self._wake.set)
            await asyncio.wait_for(self._wake.wait(), RARE_LOOK)
        except asyncio.TimeoutError:
            pass
        finally:
            self._sleeping = False
            loop.remove_reader(news)
            news.close()
        return True

    def _page_gone(self):
        """Whether "closed" means that the window's page vanished, not that the person closed it."""
        separate = self._launcher_flow and self.mode != "embedded"
        return separate and "panel" not in getattr(self.host, "LIVE", ("panel",))

    async def panel_changed(self, opened):
        vanished = self._open and opened is not True and self._page_gone()
        self._open = opened is True
        self._revision += 1
        if self._pending is not None:
            self._pending["state"]["open"] = self._open
        if self._closed:
            return self.status()
        try:
            if self.mode == "embedded":
                await self._publish_visibility(self._open)
            elif not self._busy and not self._applying:
                if vanished:
                    raise _Failure("window_lost")
                await self._sync_native()
        except Exception as error:
            await self._lost(error, vanished or self._open)
        self._ensure_monitor()
        return self.status()

    set_open = panel_changed

    async def start(self):
        try:
            cfg = self.host.settings()
            mode = cfg.get("prefs", {}).get("panel_mode", "embedded")
        except Exception:
            mode = "embedded"
        if mode in MODES and mode != "embedded" and not self._closed:
            self._trouble.starting = True
            try:
                requested = await self.request(mode)
                if requested.get("error"):
                    self.error = self.error or ERROR
                    return self.status()
                return await self.apply_pending()
            finally:
                self._trouble.starting = False
        return self.status()

    async def close(self):
        self._closed = True
        self._revision += 1
        self._pending = None
        self._requested = None
        self._wake.set()
        if self._monitor is not None:
            self._monitor.cancel()
            await asyncio.wait((self._monitor,), timeout=CLOSE_TIMEOUT)
        cleanup = self._retire()
        await self._close_browser()
        done, _ = await asyncio.wait((cleanup,), timeout=CLOSE_TIMEOUT)
        if not done:
            self.error = ERROR
        self.visible = False
        return self.status()


def get(host):
    controller = getattr(host, "panel_controller", None)
    if controller is None:
        controller = host.panel_controller = Controller(host)
    return controller


async def panel_status(host, arg=None):
    return {**get(host).refresh_offer(), "problems": fy_platform.get(host).problems()}


async def panel_mode(host, arg=None):
    return await get(host).request(arg)


async def panel_launch(host, arg=None):
    route = arg.get("route") if isinstance(arg, dict) and set(arg) == {"route"} else None
    return await get(host).launch(route)


METHODS = {"panel_status": panel_status, "panel_mode": panel_mode, "panel_launch": panel_launch}
