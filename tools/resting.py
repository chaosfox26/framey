"""Measures Framey's service while nobody uses it: its window is in Steam, closed and idle.

Several copies are measured at the same moment, so that heat, other programs and
the Python version affect them all alike. `measure` is the front door. It works only in
the test room (tests/offline.py), because some versions of Framey start as soon as they
are loaded and would look for the real Steam.
"""

import collections
import contextlib
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

import offline  # noqa: E402

PRETEND_STEAM = pathlib.Path(__file__).resolve().parent / "pretend_steam.py"
SETTLE = 20  # seconds until a started service has nothing left to do
PATIENCE = 60  # seconds for it to start
ALL_IN_USE = "every plugin has been used"
SERVICE = """
import asyncio, contextlib, socket, sys
sys.path.insert(0, sys.argv[1])
sys.dont_write_bytecode = True  # Python never caches the script it is started with.
import framey
sys.dont_write_bytecode = False

def no_network(*_, **__):
    raise OSError("no network while measuring")

framey.CDP = ("127.0.0.1", int(sys.argv[2]))
framey.fetch = socket.getaddrinfo = no_network

async def start_plugins():  # Framey itself starts a plugin's program when it is first used.
    await asyncio.sleep(2)
    for plugin in framey.manifests():
        with contextlib.suppress(Exception):  # Some do not know this method. They run anyway.
            await framey.backend(plugin["id"], "get", None)
    print("every plugin has been used", flush=True)

async def run():
    started = asyncio.create_task(start_plugins())
    await framey.main()

asyncio.run(run())
"""


# Of a program and everything it started. Work is processor time in nanoseconds.
Reading = collections.namedtuple("Reading", "programs work wakes memory")


def only_in_the_room():
    if not offline.inside():
        raise SystemExit("Framey is measured only in the test room: python3 tools/baseline.py")


def _family(pid):
    """A process and everything it started."""
    children = pathlib.Path("/proc/%d/task/%d/children" % (pid, pid)).read_text().split()
    return [pid] + [grandchild for child in children for grandchild in _family(int(child))]


def _state(pid):
    """What /proc says after the program's name: its state, its parent, and so on."""
    return pathlib.Path("/proc/%d/stat" % pid).read_text().rsplit(")", 1)[1].split()


def _work(pid):
    """Nanoseconds of processor time, with that of threads and children that have ended."""
    ended = sum(map(int, _state(pid)[13:15])) * 10**9 // os.sysconf("SC_CLK_TCK")
    return time.clock_gettime_ns(~pid << 3 | 2) + ended  # Linux's number for a program's clock.


def _wakes(pid):
    statuses = pathlib.Path("/proc/%d/task" % pid).glob("*/status")
    waits = [status.read_text().split("\nvoluntary_ctxt_switches:")[1] for status in statuses]
    return sum(int(wait.split()[0]) for wait in waits)


def _memory(pid):
    """Bytes that would be free without this program, also those moved to disk.

    Files such as shared libraries are not counted. What programs share is divided among them.
    """
    if _state(pid)[0] == "Z":  # It has ended.
        return 0
    rows = pathlib.Path("/proc/%d/smaps_rollup" % pid).read_text().splitlines()[1:]
    sizes = {name: int(rest.split()[0]) * 1000 for name, rest in (row.split(":") for row in rows)}
    return sizes["Pss_Anon"] + sizes["SwapPss"]


def read(service):
    """Read the numbers of a service. Start over when one of its programs starts or ends meanwhile."""
    patience = time.monotonic() + 10
    while time.monotonic() < patience:
        try:
            if _state(service)[0] in "ZX":
                break
            programs = _family(service)
            seen = [sum(map(what, programs)) for what in (_work, _wakes, _memory)]
            if programs == _family(service):
                return Reading(len(programs), *seen)
        except OSError:
            continue  # A program ended. The next round says whether it was Framey itself.
    else:
        raise SystemExit("Framey starts and ends programs too quickly to be measured")
    raise SystemExit("Framey stopped while it was being measured")


@contextlib.contextmanager
def _started(command, log, environment):
    """Run a program for as long as this lasts, with everything it prints in a file."""
    with log.open("w") as output:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=output, stderr=output, env=environment
        )
    try:
        yield process
    finally:
        process.terminate()
        process.wait(20)


def _wait_for(ready, home, *processes):
    """Wait until a copy is as far as `ready` says. Give up when it stops or takes too long."""
    patience = time.monotonic() + PATIENCE
    while not ready():
        if time.monotonic() > patience or any(process.poll() is not None for process in processes):
            logs = [(home / name).read_text() for name in ("steam.log", "service.log")]
            raise SystemExit("Framey did not get ready:\n" + "\n".join(logs))
        time.sleep(0.1)


def _start(running, installed):
    """Start a stand-in for Steam and then Framey, and wait until both have settled in."""
    home = installed.parent
    environment = {"PATH": os.environ["PATH"], "HOME": str(home), "XDG_RUNTIME_DIR": str(home)}
    seen, said = home / "steam.log", home / "service.log"
    command = [sys.executable, "-I", str(PRETEND_STEAM)]
    steam = running.enter_context(_started(command, seen, environment))
    said.touch()
    _wait_for(lambda: seen.read_text().endswith("\n"), home, steam)
    port = seen.read_text().split()[0]
    command = [sys.executable, "-I", "-c", SERVICE, str(installed), port]
    service = running.enter_context(_started(command, said, environment))
    _wait_for(lambda: seen.read_text().count("loaded\n") == 2, home, steam, service)
    _wait_for(lambda: ALL_IN_USE in said.read_text(), home, steam, service)
    return service.pid


def measure(copies, seconds):
    """Take {name: installed folder} and return each one's numbers after `seconds` of rest."""
    only_in_the_room()
    with contextlib.ExitStack() as running:
        services = {name: _start(running, installed) for name, installed in copies.items()}
        time.sleep(SETTLE)
        began = {name: (time.monotonic(), read(service)) for name, service in services.items()}
        time.sleep(seconds)
        results = {}
        for name, (since, before) in began.items():
            passed, now = time.monotonic() - since, read(services[name])
            results[name] = {
                "memory_bytes": now.memory,
                "programs": now.programs,
                "processor_percent": round((now.work - before.work) / passed / 1e7, 4),
                "wakes_per_second": round(max(now.wakes - before.wakes, 0) / passed, 2),
            }
        return results
