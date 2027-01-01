"""Framey's one separate window: Steam's half, which draws it, and SteamVR's half, which shows it.

`fy_panel.py` decides when there is a window, how large it is and where it stands. This file owns the two
connections behind it: it makes the window, passes questions on with a time limit, and puts it away.

A window goes in one certain order, whatever the reason: SteamVR says that it does not show it any more, Steam hides
it, Steam has time to draw without it, and only then Steam closes it (the last three: fy_overlay_browser.py). On
31 December 2026 Steam's graphics process ended twice soon after a window had been closed that had just been drawn. When
Framey ends, the window is only hidden and left for the next Framey. Each step has a limit, so nobody holds up an end.
Front door: `Window`. The design: assessment/design/gentle-close.md.
"""

import asyncio

import fy_overlay
import fy_overlay_browser
import fy_overlay_helper

FIND_TIMEOUT = 1.0
NATIVE_TIMEOUT = 4.0  # The helper gives up sooner; this only guards against a fault in it.
CLOSE_TIMEOUT = 1.0
GONE_TIMEOUT = 3.0  # For a window that must be gone before the next one can be made.
# Seconds before each try to hear from Steam, after the window went by itself.
RETRIES = (1, 3, 9, 27)
# Seconds in which the same event is told once, though each of Steam's pages notices it.
ONE_LINE = 60
LOOK, LOOKS = 0.05, 10  # How often SteamVR is asked whether it has stopped showing the window.
# When Framey ends: for SteamVR to hide the window, and then for Steam. With what fy_startup.down does first, a stop
# stays under 5 seconds.
END_UNSEEN, END_LEFT = 1.2, 0.8


class Failure(Exception):
    """`code` is an adapter's reason, looked up in fy_platform.WINDOW_PROBLEMS."""

    def __init__(self, code=None):
        super().__init__()
        self.code = code


def _quietly(task):
    """Nobody may be waiting for it any more when it fails."""
    task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
    return task


def _running(task):
    return task is not None and not task.done()


async def steam_answers(host, silence=None):
    """Steam's pages answer again after `silence` seconds, or after Framey's window had gone by itself: one line in the
    log. That is how it looks from here when Steam's graphics process has ended. False when Steam does not answer."""
    now, told = asyncio.get_running_loop().time(), getattr(host, "steam_answered", None)
    if told is not None and now - told < ONE_LINE:
        return True
    host.steam_answered = now  # Before the question, or a second page would ask it too.
    said = await fy_overlay_browser.OverlayBrowser(host).probe()
    answers = said.get("ok") is True
    if not answers and silence is None:
        host.steam_answered = told
        return False
    if "closed" in said:
        last = "Framey's last window was closed %d seconds ago." % said["closed"]
    elif answers:
        last = "Framey had closed none since Steam's page opened."
    else:
        last = "When Framey's last window was closed is not known."
    what = "Framey's window went away without being closed, and Steam answers."
    if silence is not None:
        what = "Steam's pages answer again after %d seconds." % silence
    end = "Steam's graphics process may have ended: see GPU process exited in Steam's cef_log.txt."
    host.log(what, last, end)
    return True


class Window:
    """`asked` is called before each question to SteamVR, which may be about to rest."""

    def __init__(self, host, native_factory=None, browser_factory=None, runner=None, asked=None):
        self.host = host
        self.supported = (
            True if native_factory is not None else fy_overlay.NativeOverlay.supported()
        )
        self.native_factory = native_factory or fy_overlay_helper.Helper
        self.browser_factory = browser_factory or fy_overlay_browser.OverlayBrowser
        self.runner = runner or asyncio.to_thread
        self.asked = asked
        self.closed = False  # Framey ends: nothing new begins.
        self.native = self.browser = None
        self.width = None  # Of a window made for the strip of tiles.
        self.hidden = False  # SteamVR has said that it does not show it, and Steam has hidden it.
        self.leaving = None  # The task that lets go of SteamVR's half.
        self._unseen = asyncio.Event()  # SteamVR does not show it any more, or has had its time.
        self._closing = None  # The one that closes Steam's half.
        self._question = None
        self._lock = asyncio.Lock()
        self._news = None  # The task that waits for Steam after the window went by itself.

    async def ask(self, name, *args, drain=False):
        """One question to SteamVR at a time. `drain`: also while Framey ends, for as long as it takes."""
        async with self._lock:
            if self.closed and not drain:
                raise Failure()
            if _running(self._question):
                raise Failure("steamvr_silent")
            native = self.native
            if native is None:
                raise Failure()
            if self.asked:
                self.asked()
            task = self._question = _quietly(
                asyncio.create_task(self.runner(getattr(native, name), *args))
            )
            if drain:
                result = await asyncio.shield(task)
            else:
                done, _ = await asyncio.wait((task,), timeout=NATIVE_TIMEOUT)
                if not done:
                    raise Failure("steamvr_silent")
                result = task.result()
            if isinstance(result, dict) and (
                result.get("ok") is False or result.get("available") is False
            ):
                raise Failure(getattr(native, "problem", None))
            if name in ("dashboard_visible", "own_visible", "steam_visible") and (
                type(result) is not bool or getattr(native, "last_error", None)
            ):
                raise Failure(getattr(native, "problem", None))
            return result

    async def tell(self, name, *args):
        """One command to Steam's half."""
        if self.closed or self.browser is None:
            raise Failure()
        if name == "show":
            self.hidden = False
        result = await getattr(self.browser, name)(*args)
        if not isinstance(result, dict) or result.get("ok") is not True:
            raise Failure(result.get("code") if isinstance(result, dict) else None)
        return result

    async def make(self, width=None):
        """A hidden window that SteamVR knows. `width`: of the strip of tiles, otherwise it is the large one."""
        if self.closed or self.native is not None:
            raise Failure()
        self.hidden = False
        self.native = self.native_factory(enabled=True)
        await self.ask("probe")
        if self.closed:
            raise Failure()
        self.browser = self.browser_factory(self.host)
        await self.tell("ensure", *(() if width is None else ("compact", width)))
        self.width = width
        if self.closed:
            raise Failure()
        try:
            async with asyncio.timeout(FIND_TIMEOUT):
                while not await self.ask("find_own"):
                    await asyncio.sleep(0.1)
        except TimeoutError:
            raise Failure("window_not_listed") from None

    async def target(self):
        """What is in front, as Steam says: {"ok": True} is Steam itself. {} when nobody knows."""
        try:
            async with asyncio.timeout(CLOSE_TIMEOUT):
                return await self.browser_factory(self.host).active_target()
        except Exception:
            return {}

    def put_away(self, leave=False):
        """Begin to let go of both halves, in the certain order. `leave`: Steam's half stays for the next Framey.
        Returns the task of SteamVR's half."""
        leaving = self.leaving
        if leaving is None or leaving.done():
            self._unseen = asyncio.Event()
            leaving = _quietly(asyncio.create_task(self._leave_steamvr(self._unseen)))
            self.leaving = leaving
        browser, self.browser = self.browser, None
        if browser is not None and not getattr(browser, "untouched", False):
            going = self._close(browser.leave if leave else browser.close, self._unseen)
            self._closing = _quietly(asyncio.create_task(going))
        return leaving

    async def _leave_steamvr(self, unseen):
        try:
            if self._question is not None and not self._question.done():
                try:
                    await asyncio.shield(self._question)
                except Exception:
                    pass
            # A hidden one SteamVR has let go of already, and asking about it would start the helper again.
            if not self.hidden:
                for name, args in (("interactive", (False,)), ("hide_own", ())):
                    await self._last_word(name, *args)
                for _ in range(LOOKS):
                    if await self._last_word("own_visible") is not True:
                        break  # It is not shown, or SteamVR cannot say.
                    await asyncio.sleep(LOOK)
        finally:
            unseen.set()
        await self._last_word("close")
        self.native = self.width = None

    async def _last_word(self, name, *args):
        try:
            return await self.ask(name, *args, drain=True)
        except Exception:
            return None

    async def _close(self, close, unseen):
        try:
            await asyncio.wait_for(unseen.wait(), NATIVE_TIMEOUT)
        except TimeoutError:
            pass
        await close()

    async def make_way(self):
        """Put this window away so that the next one can be made. Returns the code of what stands in the way, or None."""
        leaving = self.put_away()
        await asyncio.wait((leaving,), timeout=NATIVE_TIMEOUT)
        if not leaving.done():
            return "steamvr_silent"
        await self.closed_in_steam(GONE_TIMEOUT)
        return "popup_closing" if self.closing() else None

    async def closed_in_steam(self, limit=CLOSE_TIMEOUT):
        """Wait for Steam's half, but not for long. It goes on by itself."""
        if self._closing is not None and not self._closing.done():
            await asyncio.wait((self._closing,), timeout=limit)

    def went_away(self):
        """The window is gone, and nobody closed it."""
        if not _running(self._news) and not self.closed:
            self._news = _quietly(asyncio.create_task(self._tell()))

    async def _tell(self):
        for pause in RETRIES:
            await asyncio.sleep(pause)
            if await steam_answers(self.host):
                return

    async def end(self, leave=True):
        """Framey ends, and has little time. `leave`: the next one may have this window. False when SteamVR did not let
        go."""
        self.closed = True
        if self._news is not None:
            self._news.cancel()
        self.put_away(leave)
        seen = asyncio.create_task(self._unseen.wait())
        await asyncio.wait((seen,), timeout=END_UNSEEN)
        self._unseen.set()
        if tasks := self._unfinished():
            await asyncio.wait(tasks, timeout=END_LEFT)
        return not _running(self.leaving)

    def _unfinished(self):
        return [it for it in (self.leaving, self._closing) if it is not None and not it.done()]

    def closing(self):
        return _running(self._closing)

    def letting_go(self):
        """The last window is still being released by SteamVR or Steam."""
        return _running(self.leaving) or self.closing()

    async def let_go(self):
        """Give the last window a moment to finish closing. SteamVR may never answer."""
        if tasks := self._unfinished():
            await asyncio.wait(tasks, timeout=CLOSE_TIMEOUT)
