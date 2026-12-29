"""The released Framey App wrote a service file with 40 and 60 MB. The new Framey asks systemd for more."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

RELEASED = """[Unit]
Description=Framey

[Service]
ExecStart=/usr/bin/python3 %h/framey/framey.py
Restart=always
RestartSec=3
Nice=19
CPUSchedulingPolicy=idle
CPUWeight=1
MemoryHigh=40M
MemoryMax=60M

[Install]
WantedBy=default.target
"""
ASKED = "--user set-property --runtime framey.service MemoryHigh=128M MemoryMax=150M\n"


class Service(unittest.IsolatedAsyncioTestCase):
    """A made-up headset whose systemctl only writes down what it was asked."""

    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.unit = self.loader.home / ".config/systemd/user/framey.service"
        self.unit.parent.mkdir(parents=True)
        self.unit.write_text(RELEASED)
        programs = self.loader.base / "programs"
        programs.mkdir()
        self.asked, self.systemctl = programs / "asked", programs / "systemctl"
        self.answer("")
        run = asyncio.create_subprocess_exec

        def stand_in(name, *words, **how):
            """By its full path: the test guard refuses a bare "systemctl", which could be the real one."""
            return run(str(programs / name), *words, **how)

        swap = mock.patch.object(asyncio, "create_subprocess_exec", stand_in)
        swap.start()
        self.addCleanup(swap.stop)

    def answer(self, then):
        self.systemctl.write_text('#!/bin/sh\necho "$*" >> "%s"\n%s\n' % (self.asked, then))
        self.systemctl.chmod(0o755)

    async def start(self):
        self.asked.unlink(missing_ok=True)
        await self.fy.host.start_parts()
        await asyncio.gather(*self.fy.BG, return_exceptions=True)
        return self.asked.read_text() if self.asked.exists() else ""


class LimitTests(Service):
    async def test_every_start_with_the_released_service_file_asks_for_the_new_limits(self):
        self.assertEqual(await self.start(), ASKED)
        self.assertEqual(await self.start(), ASKED, "the last answer is gone after a reboot")
        self.assertEqual(self.unit.read_text(), RELEASED, "the file itself is the App's")
        self.assertEqual([p.name for p in self.unit.parent.iterdir()], ["framey.service"])

    async def test_the_limits_are_those_of_the_new_app_and_leave_room_for_what_framey_counts_on(self):
        part = self.fy.use("fy_old_service")
        high, most = (int(limit.split("=")[1].rstrip("M")) for limit in part.LIMITS)
        self.assertLess(self.fy.use("fy_backend_memory").SERVICE_MB, high)
        self.assertLess(high, most)

    async def test_any_other_service_file_is_left_alone(self):
        def beside():
            own = self.unit.with_name("framey.service.d")
            own.mkdir()
            (own / "mine.conf").write_text("[Service]\nMemoryHigh = 30M\n")

        cases = {
            "the new App's": lambda: self.unit.write_text(RELEASED.replace("40M", "128M").replace("60M", "150M")),
            "a person's own number": lambda: self.unit.write_text(RELEASED.replace("60M", "80M")),
            "a person's own line after it": lambda: self.unit.write_text(
                RELEASED.replace("60M\n", "60M\nMemoryMax=90M\n")
            ),
            "a person's own file beside it": beside,
            "none, as when Framey is started by hand": lambda: self.unit.unlink(),
        }
        for name, change in cases.items():
            with self.subTest(name):
                await self.asyncSetUp()
                change()
                self.assertEqual(await self.start(), "")

    async def test_framey_starts_all_the_same_when_systemd_refuses_or_does_not_answer(self):
        self.answer("echo 'Failed to set unit properties: made up' >&2; exit 1")
        self.assertEqual(await self.start(), ASKED)
        self.assertIn("made up", self.loader.errors.getvalue())
        self.systemctl.unlink()
        await self.start()
        self.assertIn("No such file", self.loader.errors.getvalue())
        self.answer("exec sleep 60")
        with mock.patch.object(self.fy.use("fy_old_service"), "PATIENCE", 0.2):
            await asyncio.wait_for(self.start(), 10)
        self.assertIn("did not answer", self.loader.errors.getvalue())


if __name__ == "__main__":
    unittest.main()
