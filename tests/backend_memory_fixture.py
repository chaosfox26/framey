"""Made-up processes and memory for the tests of how plugin backends share memory."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_backend_memory as memory

MB = 1 << 20
FREE = memory.SERVICE_MB - memory.FRAMEY_MB  # What all plugins together may use.


def worker(pid, os_pid=None, ceiling=64):
    return SimpleNamespace(pid=pid, os_pid=os_pid, lim={"memory_mb": ceiling})


class SharesCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root, self.limits, self.now = Path(temporary.name), {}, 1000.0
        self.shares = memory.MemoryShares(
            proc=str(self.root / "proc"),
            cgroups=str(self.root / "cgroup"),
            limit=lambda os_pid, size: self.limits.__setitem__(os_pid, size / MB),
            clock=lambda: self.now,
        )
        self.service("/user.slice/other.service")

    def service(self, path, anon=0, shmem=0):
        (self.root / "proc/self").mkdir(parents=True, exist_ok=True)
        (self.root / "proc/self/cgroup").write_text(f"0::{path}\n")
        folder = self.root / ("cgroup" + path)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "memory.stat").write_text(
            f"anon {int(anon * MB)}\nfile 99999999999\nkernel 5\nshmem {int(shmem * MB)}\nzswap 7\n"
        )

    def uses(self, os_pid, data, anon=None, parent=None):
        folder = self.root / f"proc/{os_pid}"
        folder.mkdir(parents=True, exist_ok=True)
        anon = data if anon is None else anon
        (folder / "status").write_text(
            f"PPid:\t{parent or os.getpid()}\nVmData:\t{int(data * 1024)} kB\nRssAnon:\t{int(anon * 1024)} kB\n"
        )
        return os_pid

    def idle(self, *names, **details):
        """Plugins that have been running for a while, the longest unused one first."""
        found = []
        for number, name in enumerate(names, 1):
            one = worker(name, self.uses(number, 21))
            one.used, one.meta = number, {"name": name.title()}
            for key, value in details.get(name, {}).items():
                setattr(one, key, value)
            found.append(one)
        self.shares.share(found)
        self.now += memory.WORK_FIRST
        return found

    def split_off(self, *held):
        """Backends made for 1.0: each shows 90 MB, most of it shared, and holds this many MB of its own."""
        found = []
        for number, own in enumerate(held, 1):
            one = worker("old%d" % number, self.uses(number, 90, 20))
            (self.root / f"proc/{number}/smaps_rollup").write_text(
                f"Pss_Anon:  {int(own * 1024)} kB\n"
            )
            one.lim.update(old=True, claim_mb=1, start_mb=4)
            found.append(one)
        return found

    def growth(self, workers):
        return [
            self.limits[one.os_pid] - 90 for one in workers
        ]  # Linux applies the limit to all that it shows

    def held(self, number):
        self.uses(number, self.shows[number], 20)
        (self.root / f"proc/{number}/smaps_rollup").write_text(
            f"Pss_Anon:  {int(self.owns[number] * 1024)} kB\n"
        )

    def grow(self, one, by):
        """It takes this much, or all that Linux lets it. Gives how much that was."""
        number = one.os_pid
        shown = self.shows.setdefault(number, 90)
        got = max(0, min(by, self.limits[number] - shown))
        self.shows[number] += got
        self.owns[number] += got
        self.held(number)
        return got

    def old(self, *held):
        self.shows, self.owns = {}, dict(enumerate(held, 1))
        found = self.split_off(*held)
        self.shares.share(found)
        return found

    def swap(self, free):
        (self.root / "proc/meminfo").write_text(f"MemTotal: 9 kB\nSwapFree: {free * 1024} kB\n")

    def six(self, swap=8000):
        self.service("/user.slice/framey.service", anon=95)
        self.swap(swap)
        old = self.old(6, 6, 6, 6, 6, 6)
        self.shares.share(old)
        return old
