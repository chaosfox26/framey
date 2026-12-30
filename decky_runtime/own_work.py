"""Has the helper of a Decky plugin work of its own, so that it should run before anybody asks it something?

In Decky a helper's `_main` begins with the headset. Some listen there, serve files or watch something; for the others
the first call is early enough. Decided by reading the code, never by running it. What it does not see, starts at the
first call, as before.

Reading takes 30 MB for the largest helper known, and could take 300 times the size of a file. So a program of its own
does it, with a limit: it counts for the service, which the system ends at 150 MB, Framey included."""

import ast
import os
import re
import subprocess
import sys

MOST = 250_000  # Bytes. The largest helper known has 164,256.
MOST_MB = 32  # What the program may take beside Python's own files. That helper needs less than 24.
LIMIT = 30  # Seconds
# What goes on after the call: a task, a thread, a program, a server.
_GOES_ON = re.compile(
    r"create_task|ensure_future|run_in_executor|run_coroutine_threadsafe|call_(?:soon|later|at)|run_forever|(?:Thread|Process|Timer)|Popen"
    r"|create_subprocess_(?:exec|shell)|(?:start|create)_(?:unix_)?server|serve(?:_forever)?|run_app|(?:TCP|Unix|Sock)Site|add_reader"
)
# A loop is work only if it waits in between. Others read a file or go through a list, and end.
_WAITS = re.compile(r"sleep|wait(?:_for)?|recv\w*|accept|select|poll|readline|get_event|next_event")


def _called(node):
    """The last word of what is called: "sleep" for `asyncio.sleep(1)`."""
    if not isinstance(node, ast.Call):
        return ""
    name = node.func
    return name.attr if isinstance(name, ast.Attribute) else getattr(name, "id", "")


def _works(function):
    for node in ast.walk(function):
        if _GOES_ON.fullmatch(_called(node)) or isinstance(node, ast.AsyncFor):
            return True
        if isinstance(node, ast.While) and any(
            _WAITS.fullmatch(_called(it)) for it in ast.walk(node)
        ):
            return True
    return False


def ask(path):
    """For the main.py at this path. None: no answer, because reading it failed or took too much. Waits for the reading,
    so call it in a thread."""
    argv = [sys.executable, "-I", "-S", "-B", os.path.abspath(__file__), str(path)]
    try:
        said = subprocess.run(
            argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=LIMIT
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {b"yes": True, b"no": False}.get(said.strip())


def works_alone(source):
    """Does its `_main`, or a function of this file that `_main` names, go on by itself?"""
    if len(source) > MOST:
        return False
    try:
        tree = ast.parse(source)
        found = {
            node.name: node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        left, seen = ["_main"], set()
        while left:
            name = left.pop()
            if name in seen or name not in found:
                continue
            seen.add(name)
            if _works(found[name]):
                return True
            for node in ast.walk(found[name]):
                left.append(getattr(node, "attr", None) or getattr(node, "id", None))
        return False
    except (SyntaxError, ValueError, RecursionError):
        return False


if __name__ == "__main__":
    import resource  # Not on every system Framey's tests run on.

    resource.setrlimit(resource.RLIMIT_DATA, (MOST_MB << 20,) * 2)
    with open(sys.argv[1], encoding="utf-8", errors="replace") as file:
        print("yes" if works_alone(file.read(MOST + 1)) else "no")
