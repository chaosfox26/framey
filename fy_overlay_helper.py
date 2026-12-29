"""Runs fy_overlay in a small process of its own, only while Framey's window is open.

SteamVR can hang a call, crash in its library, or end the programs that use it when it
quits. Then only this helper is lost, never Framey with its plugins. Front door: `Helper`,
with the same methods as `fy_overlay.NativeOverlay`. Started as a program, it is the helper.
"""

import json
import os
import select
import subprocess
import sys
import threading
import time
import typing

import fy_overlay

COMMAND = (sys.executable, "-E", "-s", "-S", "-B", os.path.abspath(__file__))
START = 2.5  # Seconds for the first answer, which includes starting and connecting.
REPLY = 0.8  # Seconds for any other answer.
# On this processor the C library takes memory by 2 MB at once. In small steps this program needs 1.5 MB less.
SMALL_STEPS = "glibc.malloc.hugetlb=0"
ANSWER_MAX = 4096
FAILED = {  # What each call returns when there is no answer. The reason is in `problem`.
    "probe": {"available": False, "error": fy_overlay.SILENT},
    "find_own": None,
    "find_steam": None,
    "own_visible": False,
    "steam_visible": False,
    "dashboard_visible": False,
    "position_right": {"ok": False, "error": fy_overlay.SILENT},
    "position_above_bar": {"ok": False, "error": fy_overlay.SILENT},
    "window_above_bar": {"ok": False, "error": fy_overlay.SILENT},
    "show_own": {"ok": False, "error": fy_overlay.SILENT},
    "hide_own": {"ok": False, "error": fy_overlay.SILENT},
    "interactive": {"ok": False, "error": fy_overlay.SILENT},
}
ALREADY = {("hide_own", ()), ("interactive", (False,))}  # True of a window at rest.


class _Lost(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Helper:
    supported = staticmethod(fy_overlay.NativeOverlay.supported)

    def __init__(self, enabled=False, command=COMMAND):
        self.enabled = enabled is True
        self.problem = self.last_error = None
        self._command = command
        self._process: typing.Any = None
        # Why the helper was given up. This adapter is not started again.
        self._lost: typing.Optional[str] = None
        self._closed = False
        self._lock = threading.Lock()

    def _ask(self, name, *args):
        with self._lock:
            try:
                if self._closed or not self.enabled:
                    raise _Lost("unexpected")
                if self._lost is not None:
                    raise _Lost(self._lost)
                if self._process is None and (name, args) in ALREADY:
                    self.problem = self.last_error = None
                    return {"ok": True, "error": None}
                result, self.last_error, self.problem = self._exchange(name, args)
                return result
            except _Lost as error:
                self._lost = self.problem = error.code
                self.last_error = fy_overlay.SILENT
                self._end(0)
                return FAILED[name]

    def _exchange(self, name, args):
        limit = REPLY
        try:
            if self._process is None:
                limit = START
                tunables = filter(None, (os.environ.get("GLIBC_TUNABLES"), SMALL_STEPS))
                self._process = subprocess.Popen(
                    self._command,
                    env={**os.environ, "GLIBC_TUNABLES": ":".join(tunables)},
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    bufsize=0,
                )
        except OSError:
            raise _Lost("unexpected") from None
        words = [arg.decode("ascii") if isinstance(arg, bytes) else arg for arg in args]
        try:
            self._process.stdin.write(json.dumps([name, words]).encode() + b"\n")
            result, error, problem = json.loads(self._read(time.monotonic() + limit))
        except (OSError, ValueError, TypeError):
            raise _Lost("steamvr_unavailable") from None  # It has ended.
        return result, error, problem

    def _read(self, until):
        answer = b""
        while not answer.endswith(b"\n") and len(answer) < ANSWER_MAX:
            if not select.select([self._process.stdout], [], [], max(0, until - time.monotonic()))[
                0
            ]:
                raise _Lost("steamvr_silent")
            piece = os.read(self._process.stdout.fileno(), ANSWER_MAX)
            if not piece:
                break
            answer += piece
        return answer

    def _end(self, patience):
        """Let the helper say goodbye to SteamVR, or stop it when it does not."""
        process, self._process = self._process, None
        if process is None:
            return
        for pipe in (process.stdin, process.stdout):
            try:
                pipe.close()
            except OSError:
                pass
        try:
            if patience:
                process.wait(patience)
        except subprocess.TimeoutExpired:
            pass
        if process.poll() is None:
            process.kill()
            try:
                process.wait(1)
            except subprocess.TimeoutExpired:
                pass

    def rest(self):
        """The window is hidden: end the helper. The next call that needs one starts it again."""
        with self._lock:
            self._end(REPLY)
            return {"ok": True, "error": None}

    def close(self):
        with self._lock:
            self._closed = True
            self._end(REPLY)


def _forward(name):
    def call(self, *args):
        return self._ask(name, *args)

    call.__name__ = name
    return call


for _name in FAILED:
    setattr(Helper, _name, _forward(_name))


def serve():
    """The helper itself: one request a line, until Framey closes the pipe or ends."""
    answers = os.fdopen(os.dup(1), "w", encoding="ascii", buffering=1)
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # SteamVR's library may print.
    native = fy_overlay.NativeOverlay(True)
    try:
        for line in sys.stdin:
            name, args = json.loads(line)
            if name not in FAILED:
                break
            args = [arg.encode("ascii") if isinstance(arg, str) else arg for arg in args]
            result = getattr(native, name)(*args)
            print(json.dumps([result, native.last_error, native.problem]), file=answers)
    finally:
        native.close()


if __name__ == "__main__":
    serve()
