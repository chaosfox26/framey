"""Runs check commands side by side, each in a test room of its own (tests/offline.py).
The few that cannot are listed in tools/outside.py.

A job fails when its command fails, and also when the room says that it strayed or
left files or programs behind. Running out of time is reported apart from failing,
because on a busy computer it may say nothing about the code. `run_jobs` is the front
door. When it is interrupted it first stops everything it started.
"""

import concurrent.futures
import dataclasses
import os
import pathlib
import re
import subprocess
import sys
import threading
import time

ROOM = pathlib.Path(__file__).resolve().parents[1] / "tests/offline.py"
OUT_OF_TIME = 124  # The exit code for it, of the room and of the program `timeout`.
STRAYED = re.compile(r"^STRAYED: (.+)$", re.M)

# In degrees C. A headset has little cooling, so no check starts while it is this hot.
HOT, COOL = 85, 78
LONGEST_REST = 300  # seconds
REST = 3
HEADSET_CORES = 2


@dataclasses.dataclass(frozen=True)
class Job:
    name: str
    command: tuple
    limit: int = 180
    # Whether leaving files behind fails it. A cache folder is given and never counts.
    tidy: bool = True
    # Folders it may write results in. All other files are read-only to it.
    writable: tuple = ()
    # Only for the short list in tools/outside.py. Then nothing holds the command back.
    room: bool = True


@dataclasses.dataclass(frozen=True)
class Result:
    job: Job
    seconds: float
    problems: tuple
    timed_out: bool
    log: pathlib.Path

    @property
    def text(self):
        return self.log.read_text(encoding="utf-8", errors="replace")


def temperature(sensors=pathlib.Path("/sys/class/thermal")):
    """The hottest processor sensor, or None on a computer that shows none."""
    found = []
    for zone in sensors.glob("thermal_zone*"):
        try:
            if (zone / "type").read_text().startswith("cpu"):
                found.append(int((zone / "temp").read_text()) / 1000)
        except (OSError, ValueError):
            continue
    return max(found, default=None)


def wait_until_cool(read=temperature, sleep=time.sleep):
    """Rest while the processor is hot. Checks get slower then, but always go on."""
    now, rested = read(), 0
    if now is None or now < HOT:
        return
    while now is not None and now > COOL and rested < LONGEST_REST:
        sleep(REST)
        rested += REST
        now = read()


def is_headset(system=pathlib.Path("/etc/os-release")):
    return system.is_file() and "ID=steamos" in system.read_text().splitlines()


def slowest_cores(allowed, folder=pathlib.Path("/sys/devices/system/cpu")):
    """The few cores that make the least heat."""

    def speed(core):
        try:
            return int((folder / ("cpu%d/cpufreq/cpuinfo_max_freq" % core)).read_text())
        except (OSError, ValueError):
            return 0

    return set(sorted(allowed, key=lambda core: (speed(core), core))[:HEADSET_CORES])


def be_gentle():
    """Keep the headset cool, and leave its fast cores to Steam."""
    os.sched_setaffinity(0, slowest_cores(os.sched_getaffinity(0)))
    os.nice(max(10 - os.nice(0), 0))


class _Runner:
    def __init__(self, root, logs):
        self.root, self.logs = root, logs
        self.stopping = threading.Event()
        self.rooms = []

    def stop(self):
        self.stopping.set()
        for room in self.rooms:
            room.terminate()

    def in_the_room(self, job):
        command = [sys.executable, "-I", str(ROOM), "--limit", str(job.limit)]
        command += [] if job.tidy else ["--untidy"]
        for folder in job.writable:
            (self.root / folder).mkdir(parents=True, exist_ok=True)
            command += ["--writable", folder]
        return command

    def run(self, job):
        wait_until_cool(sleep=self.stopping.wait)
        if self.stopping.is_set():
            return None
        command = self.in_the_room(job) if job.room else ["timeout", "-k", "10", str(job.limit)]
        log = self.logs / (job.name.replace("/", "_") + ".log")
        started = time.monotonic()
        with log.open("wb") as output:
            room = subprocess.Popen(
                command + list(job.command),
                cwd=self.root,
                env={
                    "FRAMEY_PYTHON": sys.executable,
                    **os.environ,
                    "FRAMEY_ROOM_OPENER": str(os.getpid()),
                },
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,  # Ctrl-C reaches this program only, which stops the rooms.
            )
            self.rooms.append(room)
            if self.stopping.is_set():  # It may have been set just before the line above.
                room.terminate()
            code = room.wait()
        timed_out = code == OUT_OF_TIME
        if timed_out:
            problems = ("still running after %d seconds" % job.limit,)
        else:
            strayed = STRAYED.findall(log.read_text(encoding="utf-8", errors="replace"))
            problems = tuple(strayed or ["exit code %d" % code]) if code else ()
        return Result(job, time.monotonic() - started, problems, timed_out, log)


def run_jobs(jobs, root, logs, workers, finished=lambda result: None):
    """Run every job, calling `finished(result)` as each one ends, and return the results."""
    logs.mkdir(parents=True, exist_ok=True)
    runner = _Runner(root, logs)
    results = []
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        running = [pool.submit(runner.run, job) for job in jobs]
        try:
            for future in concurrent.futures.as_completed(running):
                results.append(future.result())
                finished(results[-1])
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            runner.stop()
            raise
    return results
