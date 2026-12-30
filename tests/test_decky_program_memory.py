"""A program that Framey fetched for a Decky plugin takes memory: real importer, helpers and programs."""

import asyncio
import hashlib
import io
import json
import os
import signal
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
try:
    import fy_backend_memory
    import test_decky_backend_limits as limits
except ModuleNotFoundError as missing:
    raise unittest.SkipTest("Decky support is not in this copy: %s" % missing)
import fy_backend_kin
import fy_backend_programs
import fy_backend_places
import fy_supervisor
from decky_runtime import importer
from supervisor_fixture import end_after

PROGRAM = b"""#!/usr/bin/python3 -IS
import sys, time
held = [b"x" * (1 << 20) for _ in range(int(sys.argv[1]))]
open(sys.argv[2], "w").close()
while len(held) < int(sys.argv[3]):
    held.append(b"x" * (1 << 20))
    time.sleep(0.03)
time.sleep(60)
"""
SOURCE = (
    limits.SOURCE
    + """
    async def begin(self, first, mark, last):
        import subprocess
        self.program = subprocess.Popen([decky.DECKY_PLUGIN_DIR + "/bin/taker", str(first), mark, str(last)])
        while not __import__("os").path.exists(mark):
            await asyncio.sleep(0.02)
        return self.program.pid
    async def finish(self):
        self.program.kill()
        return self.program.wait()
    async def code(self):
        return self.program.poll()
"""
)


class Memory(limits.ImportedCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.addCleanup(end_after(120).cancel)
        self.group = self.root / "group"
        self.group.mkdir()
        shares = self.supervisor.memory.shares
        for owner, name, value in (
            (fy_backend_memory, "WORK_FIRST", 0),
            (fy_backend_programs, "CHECK_EVERY", 0.05),
            (fy_backend_places, "SLOT_WAIT", 1),
            (shares, "_group", self.as_the_service),
            (shares, "_swap", lambda: 8000),
        ):
            changed = mock.patch.object(owner, name, value)
            changed.start()
            self.addCleanup(changed.stop)

    def as_the_service(self):
        """What Linux would say of a service that has these helpers, their programs and a Framey of 36 MB."""
        kin = {int(x): fy_backend_kin.of(int(x)) for x in os.listdir("/proc") if x.isdigit()}
        ours = [os.getpid(), *fy_backend_kin.descended({os.getpid(): 0}, kin)]
        held = 36
        for number in ours[1:]:
            try:
                lines = Path("/proc/%d/status" % number).read_text().splitlines()
            except OSError:
                continue
            held += sum(int(x.split()[1]) / 1024 for x in lines if x.startswith("RssAnon"))
        (self.group / "cgroup.procs").write_text("".join("%d\n" % x for x in ours))
        (self.group / "memory.stat").write_text("anon %d\nshmem 0\n" % (held * (1 << 20)))
        return str(self.group)

    def bring(self, pid):
        """A plugin with a made-up program that Framey fetched for it."""
        digest = hashlib.sha256(PROGRAM).hexdigest()
        listed = {"name": "taker", "url": "https://tools.example.com/taker", "sha256hash": digest}
        raw = io.BytesIO()
        with (
            zipfile.ZipFile(io.BytesIO(limits.archive(SOURCE)[0])) as old,
            zipfile.ZipFile(raw, "w") as new,
        ):
            for name in old.namelist():
                data = old.read(name)
                if name.endswith("/package.json"):
                    data = json.dumps({**json.loads(data), "remote_binary": [listed]}).encode()
                new.writestr(name, data)
        program = self.root / "fetched"
        program.write_bytes(PROGRAM)
        sha = hashlib.sha256(raw.getvalue()).hexdigest()
        importer.import_plugin(raw.getvalue(), sha, self.root / pid, pid, {"bin/taker": program})
        manifest = json.loads((self.root / pid / "plugin.json").read_text())
        self.supervisor.register(pid, self.root / pid, manifest)

    async def begin(self, first, last=0):
        return await self.call("keeper", "begin", first, str(self.root / "mark"), last)

    async def until(self, true, seconds=20):
        for _ in range(int(seconds / 0.05)):
            if true():
                return
            await asyncio.sleep(0.05)
        self.fail("it did not happen")

    async def test_a_second_plugin_waits_until_a_program_of_70_mb_has_ended(self):
        self.bring("keeper")
        self.install("second")
        number = await self.begin(70)
        with self.assertRaises(fy_supervisor.BackendError) as refused:
            await self.call("second", "ping")
        self.assertEqual(refused.exception.code, "memory")
        self.assertIn("Example", refused.exception.message)
        fy_backend_places.SLOT_WAIT = (
            30  # setUp puts it back. It is told of the room, and does not wait this long.
        )
        later = asyncio.ensure_future(self.call("second", "ping"))
        await asyncio.sleep(0.3)
        self.assertFalse(later.done())
        os.kill(number, signal.SIGKILL)  # no call to the plugin, so only the watch can notice
        self.assertTrue(await asyncio.wait_for(later, 15))

    async def test_a_program_that_takes_too_much_is_ended_with_its_reason_and_nothing_else(self):
        self.bring("keeper")
        number = await self.begin(10, 200)
        await self.until(lambda: fy_backend_kin.of(number).ended)
        self.assertEqual(await self.call("keeper", "code"), -9)
        self.assertEqual(self.worker("keeper")[0], "ready")
        self.assertTrue(
            any("taker" in line and "145 MB" in line for line in map(str, self.host.logged)),
            self.host.logged,
        )
        log = next(self.host.HOME.rglob("plugin.log")).read_text()
        self.assertIn("taker did not finish", log)
        self.assertIn("memory ran short", log)

    async def test_an_idle_plugin_rests_before_a_program_has_to_end(self):
        self.bring("keeper")
        self.install("second")
        await self.call("second", "ping")
        number = await self.begin(5, 70)
        await self.until(lambda: self.worker("second")[0] == "stopped")
        await asyncio.sleep(1.5)
        self.assertFalse(fy_backend_kin.of(number).ended, "there is room for it now")
        await self.call("keeper", "finish")
        self.assertTrue(await self.call("second", "ping"))

    def test_a_later_process_with_the_same_number_is_never_ended(self):
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        began = fy_backend_kin.of(other.pid).began
        program = fy_backend_memory.Program(90, 0, None, other.pid, began - 1, "taker")
        self.assertFalse(fy_backend_programs.end(program))
        self.assertIsNone(other.poll())
        self.assertTrue(fy_backend_programs.end(program._replace(began=began)))
        self.assertEqual(other.wait(10), -signal.SIGKILL)

    async def test_nobody_rests_when_that_would_not_be_enough(self):
        self.bring("keeper")
        self.install("second")
        await self.call("second", "ping")
        await self.begin(5)
        owner = self.supervisor._ws["keeper"]
        self.assertFalse(await self.supervisor.places.rest_for(owner, 90))
        self.assertEqual(self.worker("second")[0], "ready")
        self.assertTrue(await self.supervisor.places.rest_for(owner, 5))
        self.assertEqual(self.worker("second")[0], "stopped")

    async def test_nothing_looks_any_more_once_the_program_has_ended(self):
        self.bring("keeper")
        await self.begin(5)
        watch = self.supervisor.programs
        self.assertTrue(watch.looking)
        await self.call("keeper", "finish")
        await self.until(lambda: not watch.looking)


if __name__ == "__main__":
    unittest.main()
