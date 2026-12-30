"""Says in plain words why a program that Framey fetched ended badly, in the log of its plugin.

It goes by the exit code alone, which never holds anything private. programs.json has the words.
It also tells Framey that a program was started, which then keeps an eye on the memory it takes.
Front door: watch() begins, and returns what ends it again.
"""

import os
import subprocess
from pathlib import Path

ASKED = {0, -2, -15, 130, 143}  # It was done, or somebody asked it to stop.
KILLED = {-9, 137}
STOPPED = "It was ended before it was done, by the plugin or because memory ran short"
UNKNOWN = "It did not say why"


def why(fails, code):
    """The words for this exit code, or "" when nothing went wrong. Without `fails` its other codes are its own affair."""
    if code in ASKED or (fails is None and code not in KILLED):
        return ""
    return "%s (code %d)." % (STOPPED if code in KILLED else fails.get(str(code), UNKNOWN), code)


def watch(root, programs, log, started=None):
    """Notice each end of these programs, however the plugin starts them.

    programs: the rows that programs.place() returned; root: where the plugin's own files are;
    started: called after each start of any program, which may start one of these in turn.
    asyncio starts everything through subprocess.Popen too, and both set returncode at the end. So
    the words are in the log before the plugin itself learns of the end.
    """
    known = {
        os.path.realpath(Path(root, name)): program
        for program in programs
        for name in (program["path"], *program.get("started_by", ()))
    }
    usual = subprocess.Popen
    if not known:
        return lambda: None

    class Popen(usual):
        _program = _ended = None

        def __init__(self, *args, **more):
            command = args[0] if args else more.get("args")
            first = command[0] if isinstance(command, (list, tuple)) and command else command
            if isinstance(first, (str, bytes, os.PathLike)):
                self._program = known.get(os.path.realpath(os.fsdecode(first)))
            super().__init__(*args, **more)
            if started is not None:
                try:
                    started()
                except Exception:
                    pass  # Framey not hearing this must not end the plugin's work.

        @property
        def returncode(self):
            return self._ended

        @returncode.setter
        def returncode(self, code):
            new, self._ended = self._ended is None and code is not None, code
            words = why(self._program.get("fails"), code) if new and self._program else ""
            if words:
                log.error("%s did not finish. %s", self._program["name"], words)

    subprocess.Popen = Popen

    def end():
        subprocess.Popen = usual

    return end
