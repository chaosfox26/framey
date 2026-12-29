"""The search for devices at home always ends, whatever a device sends, and leaves nothing behind.

A program of this test stands in for the one of SteamOS. Nothing is asked in any network.
"""

import asyncio
import os
import pathlib
import signal
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0]), str(HERE / "fixtures")]

import fy_home_search
from made_up_home import LAMP, TV, HomeNet

FOUND = r"""+;wlan0;IPv4;Living\032room\032lamp;_example._tcp;local
=;wlan0;IPv4;Living\032room\032lamp;_example._tcp;local;lamp.local;192.168.1.40;80;"a=1;b=2"
=;wlan0;IPv4;Living\032room\032lamp;_http._tcp;local;lamp.local;192.168.1.40;80;
=;wlan0;IPv6;Living\032room\032lamp;_example._tcp;local;lamp.local;fe80::1;80;
=;wlan0;IPv4;K\195\188che\059\032TV;_example._tcp;local;tv.local;192.168.1.41;80;
=;wlan0;IPv4;This\032headset;_ssh._tcp;local;frame.local;192.168.1.20;22;
=;wlan0;IPv4;Router;_http._tcp;local;box.local;192.168.1.1;80;
=;wlan0;IPv4;Outside;_http._tcp;local;out.local;8.8.8.8;80;
=;wlan0;IPv4;Bad\010line\027[31m;_http._tcp;local;bad.local;192.168.1.43;80;
=;wlan0;IPv4;;_http._tcp;local;plain.local;192.168.1.44;80;
=;wlan0;IPv4;Not a number;_http._tcp;local;x.local;192.168.1.45;port;
half a line;
"""
LINE = "=;wlan0;IPv4;Lamp;_http._tcp;local;lamp.local;192.168.1.40;80;"
SOON = 3  # Seconds. Far more than an end needs, far less than for ever.


def open_files():
    return sorted(f.readlink() for f in pathlib.Path("/proc/self/fd").iterdir() if f.is_symlink())


def programs():
    """Every program that this process has started and that is not gone yet."""
    threads = pathlib.Path("/proc/self/task").glob("*/children")
    return [number for thread in threads for number in thread.read_text().split()]


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.program, self.args, self.pid = (self.folder / n for n in ("browse", "args", "pid"))
        self.patch("PROGRAM", str(self.program))
        self.others = set(programs())  # From other test files, where all share one process.

    def patch(self, name, value):
        patch = mock.patch.object(fy_home_search, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def program_that(self, does):
        self.program.write_text(
            "#!/bin/sh\necho $$ > '%s'\necho \"$@\" > '%s'\n%s\n" % (self.pid, self.args, does)
        )
        self.program.chmod(0o755)

    def python_that(self, does):
        (self.folder / "does.py").write_text("import os, subprocess, sys, time\n" + does)
        self.program_that("exec '%s' -I '%s'" % (sys.executable, self.folder / "does.py"))

    async def search(self, service=None, home=None):
        """Every search in this file ends soon, its program is gone, and no file stays open."""
        before = open_files()
        answer = await asyncio.wait_for(
            fy_home_search.search(home or HomeNet(), service), fy_home_search.PATIENCE + SOON
        )
        await self.nothing_left(before)
        return answer

    def ours(self):
        return set(programs()) - self.others

    async def nothing_left(self, before):
        until = time.monotonic() + SOON
        while (self.ours() or open_files() != before) and time.monotonic() < until:
            await asyncio.sleep(0.01)
        self.assertEqual(self.ours(), set(), "a program still runs")
        self.assertEqual(open_files(), before)


class AnswerTests(Case):
    async def test_names_and_addresses_without_the_headset_the_router_and_the_internet(self):
        self.program.with_name("out").write_text(FOUND)
        self.program_that("cat '%s'" % self.program.with_name("out"))
        found = await self.search()
        self.assertEqual(
            [(x["name"], x["address"], x["host"]) for x in found],
            [
                ("Bad line [31m", "192.168.1.43", "bad.local"),
                ("Küche; TV", TV, "tv.local"),
                ("Living room lamp", LAMP, "lamp.local"),
                ("plain.local", "192.168.1.44", "plain.local"),
            ],
        )
        self.assertIn("-a", self.args.read_text().split())
        await self.search("_example._tcp")
        self.assertEqual(self.args.read_text().split()[-1], "_example._tcp")

    async def test_no_program_is_not_the_same_as_no_devices(self):
        self.assertIsNone(await self.search())
        self.program_that("exit 1")
        self.assertIsNone(await self.search())
        self.program_that("exit 0")
        self.assertEqual(await self.search(), [])

    async def test_no_more_files_can_be_opened(self):
        with mock.patch.object(os, "pipe", side_effect=OSError(24, "Too many open files")):
            self.assertIsNone(await self.search())


class EndTests(Case):
    def setUp(self):
        super().setUp()
        self.patch("PATIENCE", 0.6)

    async def test_one_that_never_closes_and_what_it_said_until_then(self):
        self.program_that("echo '%s'\nexec sleep 60" % LINE)
        self.assertEqual([x["address"] for x in await self.search()], [LAMP])

    async def test_one_letter_at_a_time(self):
        self.program_that("echo '%s'\nwhile :; do printf x; sleep 0.02; done" % LINE)
        self.assertEqual([x["address"] for x in await self.search()], [LAMP])

    async def test_a_line_without_an_end(self):
        self.program_that("echo '%s'\ntr '\\0' x < /dev/zero" % LINE)
        self.assertEqual([x["address"] for x in await self.search()], [LAMP])

    async def test_endless_lines(self):
        """It ends when enough was heard, long before the time is over."""
        self.patch("PATIENCE", 20)
        self.program_that("yes '%s'" % LINE)
        began = time.monotonic()
        self.assertEqual(len(await self.search()), 1)
        self.assertLess(time.monotonic() - began, 10)

    async def test_cut_off_with_much_more_waiting_in_the_pipe(self):
        """Without luck: 900 KB arrive in one piece, of which the search takes 64 KB."""
        self.patch("MOST_BYTES", 65536)
        self.python_that(
            "import fcntl\n"
            "fcntl.fcntl(1, 1031, 1 << 20)  # F_SETPIPE_SZ\n"
            "os.write(1, %r.encode() * %d)\n"
            "time.sleep(60)\n" % (LINE + "\n", 900000 // len(LINE))
        )
        self.assertEqual([x["address"] for x in await self.search()], [LAMP])

    async def test_a_child_that_left_and_keeps_the_pipe_open(self):
        child = self.folder / "child"
        self.python_that(
            "print(%r, flush=True)\n"
            "c = subprocess.Popen(['sleep', '60'], start_new_session=True)\n"
            "open(%r, 'w').write(str(c.pid))\n" % (LINE, str(child))
        )
        try:
            self.assertEqual([x["address"] for x in await self.search()], [LAMP])
        finally:
            os.kill(int(child.read_text()), signal.SIGKILL)

    async def test_stopping_it_in_the_middle(self):
        self.patch("PATIENCE", 60)
        for does in ("exec sleep 60", "while :; do printf x; sleep 0.02; done"):
            with self.subTest(does):
                self.pid.unlink(missing_ok=True)
                self.program_that(does)
                before = open_files()
                search = asyncio.create_task(fy_home_search.search(HomeNet()))
                while not (self.pid.exists() and self.pid.read_text().strip()):
                    await asyncio.sleep(0.01)
                search.cancel()
                done, _ = await asyncio.wait({search}, timeout=SOON)
                self.assertTrue(done and search.cancelled())
                await self.nothing_left(before)

    async def test_stopping_it_while_it_still_starts(self):
        self.program_that("exec sleep 60")
        await self.search()  # What the first start opens for good, such as the watch over programs.
        for turns in range(12):
            with self.subTest(turns):
                self.pid.unlink(missing_ok=True)
                before = open_files()
                search = asyncio.create_task(fy_home_search.search(HomeNet()))
                for _ in range(turns):
                    await asyncio.sleep(0)
                search.cancel()
                done, _ = await asyncio.wait({search}, timeout=SOON)
                self.assertTrue(done and search.cancelled())
                await self.nothing_left(before)

    def town(self, line):
        file = self.folder / "town"
        file.write_text("".join(line(i) + "\n" for i in range(3900)))
        self.program_that("cat '%s'" % file)

    @staticmethod
    def house(i):
        """The line of one of many devices, each with a name and an address of its own."""
        here = LINE.replace("Lamp", "L%d" % i)
        return here.replace("1.40", "%d.%d" % (i // 250 + 2, i % 250 + 1))

    async def test_no_more_devices_than_a_person_can_look_through(self):
        self.town(self.house)
        self.assertEqual(len(await self.search()), fy_home_search.MOST)

    async def test_a_whole_town_of_devices_neither_holds_the_search_nor_framey(self):
        class Slow(HomeNet):
            def own(self, ip):
                time.sleep(0.002)  # The real one asks the system, and reads several of its files.
                return True

        self.town(self.house)
        gaps, going = [0], True

        async def watch():
            last = time.monotonic()
            while going:
                await asyncio.sleep(0.005)
                gaps.append(time.monotonic() - last)
                last = time.monotonic()

        watching = asyncio.create_task(watch())
        began = time.monotonic()
        self.assertEqual(await self.search(home=Slow()), [])
        took, going = time.monotonic() - began, False
        await watching
        self.assertLess(took, fy_home_search.PATIENCE + fy_home_search.LOOKING + 1)
        self.assertLess(max(gaps), 0.4, "Framey must go on meanwhile")

    async def test_a_town_of_devices_that_are_no_choice(self):
        """Thousands of names for the headset itself: each address is looked at once."""

        class Counting(HomeNet):
            asked = 0

            def own(self, ip):
                self.asked += 1
                return True

        home = Counting()
        self.town(lambda i: LINE.replace("Lamp", "L%d" % i))
        self.assertEqual(await self.search(home=home), [])
        self.assertEqual(home.asked, 1)


if __name__ == "__main__":
    unittest.main()
