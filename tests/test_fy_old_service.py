"""The released Framey App wrote a service file with 40 and 60 MB, and without OOMPolicy. The new Framey asks for both."""

import asyncio
import os
import sys
import time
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
LOOK = "--user show framey.service -p OOMPolicy --value\n"
READ_AGAIN = "--user daemon-reload\n"


class Service(unittest.IsolatedAsyncioTestCase):
    """A made-up headset whose systemctl only writes down what it was asked."""

    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.unit = self.loader.home / ".config/systemd/user/framey.service"
        self.unit.parent.mkdir(parents=True)
        self.unit.write_text(RELEASED)
        # What a restart of the headset empties.
        self.beside = self.loader.base / "run/systemd/user/framey.service.d"
        at_once = mock.patch.object(self.fy.use("fy_old_service"), "SETTLED", 0)
        at_once.start()
        self.addCleanup(at_once.stop)
        programs = self.loader.base / "programs"
        programs.mkdir()
        self.asked, self.systemctl = programs / "asked", programs / "systemctl"
        self.counts = programs / "counts"
        self.answer("")
        run = asyncio.create_subprocess_exec

        def stand_in(name, *words, **how):
            """By its full path: the test guard refuses a bare "systemctl", which could be the real one."""
            return run(str(programs / name), *words, **how)

        swap = mock.patch.object(asyncio, "create_subprocess_exec", stand_in)
        swap.start()
        self.addCleanup(swap.stop)

    def answer(self, then):
        """Knows the policy as systemd does: from the files it read at the last daemon-reload."""
        policy = """case "$*" in
        *daemon-reload*) cat '%s'/*.conf > '%s' 2>/dev/null ;;
        *show*) grep -q continue '%s' 2>/dev/null && echo continue || echo stop ;;
        esac""" % (self.beside, self.counts, self.counts)
        self.systemctl.write_text(
            '#!/bin/sh\necho "$*" >> "%s"\n%s\n%s\nexit 0\n' % (self.asked, then, policy)
        )
        self.systemctl.chmod(0o755)

    async def start(self):
        self.asked.unlink(missing_ok=True)
        await self.fy.host.start_parts()
        await asyncio.gather(*self.fy.BG, return_exceptions=True)
        return self.asked.read_text() if self.asked.exists() else ""


class LimitTests(Service):
    async def test_every_start_with_the_released_service_file_asks_for_the_new_limits(self):
        self.assertEqual(await self.start(), ASKED + LOOK + READ_AGAIN)
        self.assertEqual(await self.start(), ASKED + LOOK, "the last answer is gone after a reboot")
        self.assertEqual(self.unit.read_text(), RELEASED, "the file itself is the App's")
        self.assertEqual([p.name for p in self.unit.parent.iterdir()], ["framey.service"])

    async def test_the_limits_are_those_of_the_new_app_and_leave_room_for_what_framey_counts_on(
        self,
    ):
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
            "the new App's": lambda: self.unit.write_text(
                RELEASED.replace("40M", "128M").replace("60M", "150M")
            ),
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
        self.assertEqual(await self.start(), ASKED + LOOK + READ_AGAIN)
        self.assertIn("made up", self.loader.errors.getvalue())
        self.systemctl.unlink()
        await self.start()
        self.assertIn("No such file", self.loader.errors.getvalue())
        self.answer("exec sleep 60")
        with mock.patch.object(self.fy.use("fy_old_service"), "PATIENCE", 0.2):
            await asyncio.wait_for(self.start(), 10)
        self.assertIn("did not answer", self.loader.errors.getvalue())


class GoesOnTests(Service):
    """When Linux ends one program of a plugin, systemd would end all of Framey: the released file does not say otherwise."""

    def said(self):
        return [
            line for line in self.loader.errors.getvalue().splitlines() if "one program" in line
        ]

    async def test_framey_goes_on_after_the_first_start_since_the_headset_was_switched_on(self):
        self.assertIn(READ_AGAIN, await self.start())
        (only,) = self.beside.iterdir()
        self.assertEqual(only.read_text().split(), ["[Service]", "OOMPolicy=continue"])
        self.assertNotIn(
            READ_AGAIN,
            await self.start(),
            "it still counts, and reading all files again takes half a second",
        )
        only.unlink()
        self.beside.rmdir()
        self.counts.unlink()
        self.assertIn(READ_AGAIN, await self.start(), "gone after a reboot")
        self.assertEqual(
            self.unit.read_text(), RELEASED, "FrameCommander compares it with its own copy"
        )
        self.assertEqual([p.name for p in self.unit.parent.iterdir()], ["framey.service"])
        self.assertEqual(self.said(), [])

    async def test_a_persons_own_choice_and_every_other_service_file_stay(self):
        def own_file():
            own = self.unit.with_name("framey.service.d")
            own.mkdir()
            (own / "mine.conf").write_text("[Service]\nOOMPolicy = kill\n")

        cases = {
            "their own line": lambda: self.unit.write_text(
                RELEASED.replace("Nice=19", "OOMPolicy=stop")
            ),
            "their own file beside it": own_file,
            "the new App's": lambda: self.unit.write_text(
                RELEASED.replace("40M", "128M").replace("60M", "150M")
            ),
            "none": lambda: self.unit.unlink(),
        }
        for name, change in cases.items():
            with self.subTest(name):
                await self.asyncSetUp()
                change()
                self.assertNotIn(READ_AGAIN, await self.start())
                self.assertFalse(self.beside.exists())

    async def test_when_it_cannot_be_asked_framey_starts_and_says_so_once(self):
        with self.subTest("systemd refuses"):
            self.answer("echo 'made-up refusal' >&2; exit 1")
            await self.start()
            self.assertEqual(len(self.said()), 1)
            self.assertIn("made-up refusal", self.said()[0])
            self.answer("")
            self.assertIn(READ_AGAIN, await self.start(), "the next start asks again")
        with self.subTest("no folder for it"):
            await self.asyncSetUp()
            missing = self.loader.base / "missing"
            with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(missing)):
                self.assertEqual(await self.start(), ASKED + LOOK)
            self.assertEqual(len(self.said()), 1)
            self.assertFalse(missing.exists())

    async def test_a_file_that_systemd_never_read_is_no_proof(self):
        """Linux may end Framey itself between the two steps."""
        await self.start()
        self.counts.unlink()
        self.assertIn(READ_AGAIN, await self.start())
        self.assertNotIn(READ_AGAIN, await self.start())

    async def test_a_persons_later_choice_wins_the_same_day(self):
        await self.start()
        (only,) = self.beside.iterdir()
        names = [only.name, "00-your-changes.conf", "10-mine.conf"]
        self.assertEqual(names, sorted(names), "systemd takes the last one")
        self.unit.write_text(RELEASED.replace("Nice=19", "OOMPolicy=stop"))
        self.answer("exit 1")
        await self.start()
        self.answer("")
        self.assertEqual(await self.start(), ASKED + READ_AGAIN, "asked again after a refusal")
        self.assertEqual(list(self.beside.iterdir()), [])
        self.assertEqual(await self.start(), ASKED)

    async def test_it_waits_while_the_headset_is_starting_but_not_in_a_new_frameys_first_minute(
        self,
    ):
        part, first = self.fy.use("fy_old_service"), self.fy.use("fy_first_minute")
        mark = first.mark(self.fy.host)
        part.HURRY.clear()
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.touch()
        for proven in (True, False):
            with self.subTest(proven=proven):
                if not proven:
                    mark.unlink()
                with mock.patch.object(part, "SETTLED", time.monotonic() + 3600):
                    self.assertFalse(await first.went_back(self.fy.host))
                    asking = asyncio.create_task(part.go_on(self.fy.host))
                    await asyncio.wait([asking], timeout=0.5 if proven else 20)
                    self.assertEqual(asking.done(), not proven)
                    asking.cancel()
                    await asyncio.gather(asking, return_exceptions=True)
        before = time.monotonic()
        part.HURRY.clear()
        with mock.patch.object(part, "SETTLED", before + 0.5):
            await part.settled()
        self.assertGreaterEqual(time.monotonic(), before + 0.5)


if __name__ == "__main__":
    unittest.main()
