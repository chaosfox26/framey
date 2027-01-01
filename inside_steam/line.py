"""One line to Steam's shared page, kept open as long as a room is.

It stays open because a line opened after a freeze is useless. The browser tells it once for each script in which
frame the script was made, so that later it can say whose code is stuck. It never leaves the page halted: a halt
that nobody waits for is ended at once, and closing the line ends any other.
"""

import asyncio
import contextlib
import json
import re

START = re.compile(r"framey-room/([a-z0-9_-]{1,64})/start\.js")
WINDOW = re.compile(
    r"framey-window/([a-z0-9_-]{1,64})\.js"
)  # A plugin's code in one of Steam's windows
OURS = re.compile(
    r"framey-part/[a-z-]{1,32}\.js"
)  # What Framey itself put into Steam's page: see named()
SCRIPTS = 20000  # Remembered, also of closed rooms: Steam may still call their code.
DEEP = 50  # Running functions whose places are kept
ENDS = 100  # Of one function: each place where it can return
SWITCH_ON = 10  # Seconds. Measured: less than one.


def named(script, part):
    """This script of Framey's, with a name by which a halted page tells it from Steam's own."""
    return "%s\n//# sourceURL=framey-part/%s.js" % (script, part)


class Closed(ConnectionError):
    """The page, or the way to it, is gone."""


def _file(address):
    """Its address holds this Framey's port and folders, so only the name of the file goes on."""
    return (address or "").split("?")[0].rsplit("/", 1)[-1][:60] or "code made from text"


def _place(frame):
    """Where a running function is."""
    at = frame.get("location") or {}
    return (
        at.get("scriptId"),
        (frame.get("functionName") or "")[:60],
        at.get("lineNumber", 0) + 1,
        at.get("columnNumber", 0) + 1,
    )


class Line:
    def __init__(self, ws, close_writer):
        self._ws, self._close_writer = ws, close_writer
        self._number, self._asked, self._halt = 0, {}, None
        self._frames, self._scripts = (
            {},
            {},
        )  # A script's number -> a plugin, or "" for Framey's own
        self.told = None  # Called with each message that a room puts on the line
        self.sees = False  # Can it halt the page and see whose code runs?
        self.closed = False
        self.halted = None  # The running scripts, while the page is halted
        self._where = []  # And the functions in them, by name and place
        self._begins = None  # Where the newest of them begins
        self._files = {}  # A plugin's script -> the name of its file
        self._reader = asyncio.ensure_future(self._read())

    @classmethod
    async def open(cls, host, target, close_writer, sees=True):
        """`sees`: be able to halt the page. That costs Steam 6 to 10 MB while the line is open."""
        line = cls(await host.WS.open(target["webSocketDebuggerUrl"]), close_writer)
        if not sees:
            return line
        try:
            # A crash does not close the line; it is only told to those who asked to hear of it.
            await line.send("Inspector.enable")
            await line.ask("Debugger.enable", limit=SWITCH_ON)
            line.sees = True
        except (ValueError, asyncio.TimeoutError):
            pass  # The watcher then works without it, more slowly.
        except BaseException:
            await line.close()
            raise
        return line

    # ---------- questions ----------

    async def send(self, method, params=None):
        """Send now and return the answer's future. For what must be on its way before something else is."""
        if self.closed:
            raise Closed("closed")
        self._number += 1
        answer = self._asked[self._number] = asyncio.get_running_loop().create_future()
        answer.add_done_callback(lambda it: it.cancelled() or it.exception())
        try:
            await self._ws.send({"id": self._number, "method": method, "params": params or {}})
        except OSError as problem:
            self._end()
            raise Closed("closed") from problem
        return answer

    async def ask(self, method, params=None, limit=5):
        """The answer. ValueError: refused or failed. TimeoutError: late. Closed: the page is gone."""
        return await asyncio.wait_for(await self.send(method, params), limit)

    async def start(self, code, **more):
        """Run code in Steam's page. Returns a future of its value; the page may be busy, or stuck."""
        return await self.send(
            "Runtime.evaluate",
            {"expression": code, "returnByValue": True, "awaitPromise": True, **more},
        )

    async def run(self, code, limit=5, **more):
        return await asyncio.wait_for(await self.start(code, **more), limit)

    # ---------- halting ----------

    async def halt(self, limit):
        """Halt the page, also in a loop. Returns the running scripts, newest first, or None if it did not obey.
        The caller must end every halt with go_on()."""
        if self.halted is not None:
            return self.halted
        self._halt = asyncio.get_running_loop().create_future()
        try:
            await self.send("Debugger.pause")
            return await asyncio.wait_for(asyncio.shield(self._halt), limit)
        except asyncio.TimeoutError:
            return None
        finally:
            self._halt = None

    async def go_on(self):
        await self.send("Debugger.resume")

    async def finish_newest(self, asked, limit):
        """Let the newest running function come to its end, and halt again right after it. Returns what runs then,
        or None: it did not end in time, or `asked` was answered first. After None the page is not halted. Not for a function
        that nobody waits for: once that has ended, the browser is deaf to every later halt."""
        return await self._until_halted("Debugger.stepOut", asked, limit)

    async def comes_to_end(self, asked, limit):
        """The same for the only running function: go on until it ends. False: it did not, in this time."""
        marks = []
        with contextlib.suppress(ValueError, KeyError, asyncio.TimeoutError):
            places = await self.ask(
                "Debugger.getPossibleBreakpoints",
                {"start": self._begins, "restrictToFunction": True},
                limit,
            )
            for at in [it for it in places["locations"] if it.get("type") == "return"][:ENDS]:
                at = {name: at[name] for name in ("scriptId", "lineNumber", "columnNumber")}
                marks.append(await self.ask("Debugger.setBreakpoint", {"location": at}, limit))
        ended = await self._until_halted("Debugger.resume", asked, limit)
        for mark in marks:
            await self.send("Debugger.removeBreakpoint", {"breakpointId": mark["breakpointId"]})
        return ended is not None

    async def _until_halted(self, how, asked, limit):
        self._halt, self.halted = asyncio.get_running_loop().create_future(), None
        try:
            await self.send(how)
            await asyncio.wait(
                [self._halt, asked], timeout=limit, return_when=asyncio.FIRST_COMPLETED
            )
            return self._halt.result() if self._halt.done() else None
        finally:
            self._halt = None

    def owners(self):
        """Whose code each running function is, the newest first: a plugin, or None for Steam's."""
        return [self._scripts.get(it) or None for it in self.halted or ()]

    def began(self):
        """Who began what runs now: a plugin, or None for Steam. "" when only Framey's own code runs."""
        known = [self._scripts.get(it) for it in reversed(self.halted or ())]
        return next((it for it in known if it != ""), "")

    def where(self, most=6):
        """The plugins' running functions, the newest first, as "name (file:line:column)". Never what they hold."""
        return [
            "%s (%s:%d:%d)" % (name or "a function without a name", self._files[it], line, column)
            for it, name, line, column in self._where
            if it in self._files
        ][:most]

    # ---------- reading ----------

    async def _read(self):
        try:
            while (raw := await self._ws.recv()) is not None:
                await self._hear(json.loads(raw))
        except (OSError, ValueError):
            pass
        finally:
            self._end()

    async def _hear(self, said):
        answer = self._asked.pop(said.get("id"), None)
        if answer is not None:
            if not answer.done():
                self._settle(answer, said)
            return
        about = said.get("params") or {}
        if said.get("method") == "Inspector.targetCrashed":
            raise Closed("crashed")
        if said.get("method") == "Runtime.bindingCalled":
            if self.told:
                self.told(about.get("payload"))
        elif said.get("method") == "Debugger.scriptParsed":
            self._note(about)
        elif said.get("method") == "Debugger.resumed":
            self.halted = None
        elif said.get("method") == "Debugger.paused":
            frames = about.get("callFrames", ())
            running = [it.get("location", {}).get("scriptId") for it in frames]
            if self._halt is not None and not self._halt.done():
                self.halted, self._where = running, [_place(it) for it in frames[:DEEP]]
                self._begins = frames[0].get("functionLocation") if frames else None
                self._halt.set_result(running)
            else:  # Late, or a `debugger` line in somebody's code.
                with contextlib.suppress(Closed):
                    await self.go_on()

    @staticmethod
    def _settle(answer, said):
        result = said.get("result") or {}
        if "error" in said or "exceptionDetails" in result:
            # What it says may hold names of games or friends, so only the kind of failure goes on.
            answer.set_exception(ValueError("Steam's page refused or failed"))
        else:
            # Code's answer has its value inside. Any other question's is what there is.
            value = (result.get("result") or {}).get("value")
            answer.set_result(value if "result" in result or not result else result)

    def _note(self, script):
        number, frame = (
            script.get("scriptId"),
            (script.get("executionContextAuxData") or {}).get("frameId"),
        )
        first = START.fullmatch(script.get("url") or "")
        if (
            first
        ):  # The first script of a room is Framey's own; a later one cannot take the frame over.
            self._frames.setdefault(frame, first[1])
        self._scripts.pop(number, None)  # A new page may use an old number again.
        self._files.pop(number, None)
        owner = self._frames.get(frame)
        if owner is None and (window := WINDOW.fullmatch(script.get("url") or "")):
            owner = window[1]
        if owner is None and OURS.fullmatch(script.get("url") or ""):
            owner = ""
        if owner is not None:
            self._scripts[number] = owner
        if owner:
            self._files[number] = _file(script.get("url"))
            if len(self._scripts) > SCRIPTS:
                oldest = next(iter(self._scripts))
                del self._scripts[oldest]
                self._files.pop(oldest, None)

    # ---------- the end ----------

    def _end(self):
        self.closed = True
        for answer in self._asked.values():
            if not answer.done():
                answer.set_exception(Closed("closed"))
        self._asked.clear()
        if self._halt is not None and not self._halt.done():
            self._halt.set_exception(Closed("closed"))

    async def close(self):
        self._end()
        self._reader.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._reader
        self._ws.abort()  # The browser lets a halted page go on as soon as the line is gone.
        await self._close_writer(self._ws.w)
