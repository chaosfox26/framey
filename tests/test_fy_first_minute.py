"""Coming from 1.0.1, a new Framey that never lasts a minute puts 1.0.1 back. Nobody else goes back by itself."""

import asyncio
import json
import os
import signal
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))

from over_kept import RUNNING
from test_fy_old_service import RELEASED, Service
from test_fy_real_stop import RealProcessTests as RealProcess

FILES = ("framey.py", "inject.js", "bar.js", "icon.svg")


class MinuteCase(Service):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.root = self.loader.root
        self.loader.plugin("mine")
        self.part = self.fy.use("fy_first_minute")
        self.page = self.root / "plugins" / "framey-went-back"
        self.mark = self.fy.CONF.parent / "ran-a-minute"
        flush = mock.patch.object(self.fy, "sync_disk", mock.AsyncMock())
        flush.start()
        self.addCleanup(flush.stop)

    def is_first(self):
        stored = {n: (HERE.parent / "first" / (n + ".txt")).read_bytes() for n in FILES}
        return all((self.root / n).read_bytes() == data for n, data in stored.items())

    async def crash(self):
        """One start whose process ends without having been asked to. True if it went back instead."""
        went = await self.part.went_back(self.fy.host)
        for task in list(self.fy.BG):
            task.cancel()
        await asyncio.gather(*self.fy.BG, return_exceptions=True)
        return went

    async def crashes(self, times):
        return [await self.crash() for _ in range(times)]


class WentBackTests(MinuteCase):
    async def test_the_fourth_start_after_three_that_failed_brings_1_0_1_back_and_says_so(self):
        self.assertEqual(await self.crashes(4), [False, False, False, True])
        self.assertTrue(self.is_first())
        self.assertTrue((self.root / "plugins/mine/plugin.json").is_file())
        self.assertEqual(sorted(p.name for p in self.page.iterdir()), ["main.js", "plugin.json"])
        text = (self.page / "main.js").read_text()
        for words in ("Framey 1.0.1 is back", "Your plugins and settings", "Framey App", "Fan Control"):
            self.assertIn(words, text)

    async def test_a_second_try_with_the_app_has_the_same_way_back(self):
        await self.crashes(4)
        self.assertFalse(self.mark.exists())
        await self.asyncSetUp()  # The App has installed the new Framey again.
        self.assertEqual(await self.crashes(4), [False, False, False, True])

    async def test_nobody_else_goes_back(self):
        def good_backup():
            import shutil

            keep = shutil.ignore_patterns("plugins", "store", "__pycache__")
            shutil.copytree(self.root, self.fy.sib(".bak"), ignore=keep)

        cases = {
            "it once ran for a minute": lambda: self.mark.touch(),
            "the new App's service file": lambda: self.unit.write_text(RELEASED.replace("60M", "150M")),
            "no service file": lambda: self.unit.unlink(),
            "a working copy of a newer Framey is kept": good_backup,
            "1.0.1 is not whole": lambda: (self.root / "first/bar.js.txt").write_text(""),
        }
        for name, change in cases.items():
            with self.subTest(name):
                await self.asyncSetUp()
                change()
                self.assertEqual(await self.crashes(6), [False] * 6)
                self.assertEqual((self.root / ".version").read_text(), "a" * 40)
                self.assertFalse(self.page.exists())

    async def test_a_minute_without_a_fault_settles_it_for_good(self):
        await self.crashes(2)
        with mock.patch.object(self.part, "MINUTE", 0.01):
            self.assertFalse(await self.part.went_back(self.fy.host))
            await asyncio.gather(*self.fy.BG)
        self.assertTrue(self.mark.is_file())
        self.assertEqual(await self.crashes(6), [False] * 6)

    async def test_a_start_that_cannot_be_stopped_properly_is_not_counted(self):
        """Without fy_startup nothing would clear the count at a stop, and restarts would look like crashes."""

        async def stops(stop):
            stop.set()

        self.fy.start_rest = stops
        self.fy.MODS["fy_rescue"] = None  # So the window opens although a part is lost.
        for lost, counted in (([], 1), (["fy_startup"], 0)):
            with (
                self.subTest(lost=lost),
                mock.patch.object(self.fy, "damaged", return_value=lost),
                mock.patch.object(self.part, "went_back", mock.AsyncMock(return_value=False)) as asked,
                mock.patch.object(asyncio.get_running_loop(), "add_signal_handler"),
            ):
                await asyncio.wait_for(self.fy.main(), 10)
                self.assertEqual(asked.await_count, counted)

    async def test_a_reboot_forgets_the_starts_before_it(self):
        await self.crashes(3)
        for path in (self.loader.base / "run").iterdir():
            path.unlink()
        self.assertEqual(await self.crashes(3), [False] * 3)

    async def test_another_version_starts_its_own_count(self):
        """After three failed starts systemd waits, and a mended version may be installed just then."""
        await self.crashes(3)
        (self.root / ".version").write_text("b" * 40)
        self.assertEqual(await self.crashes(4), [False, False, False, True])

    async def test_a_minute_that_cannot_be_written_down_still_clears_the_count(self):
        await self.crashes(2)
        self.mark.parent.chmod(0o500)
        self.addCleanup(self.mark.parent.chmod, 0o700)
        with mock.patch.object(self.part, "MINUTE", 0.01):
            await self.part.went_back(self.fy.host)
            await asyncio.gather(*self.fy.BG, return_exceptions=True)
        self.mark.parent.chmod(0o700)
        self.assertFalse(self.mark.exists())
        self.assertEqual(await self.crashes(3), [False] * 3)

    async def test_a_way_back_that_fails_leaves_the_new_framey_running(self):
        await self.crashes(3)
        for name, fault in (
            ("the disk is full", mock.AsyncMock(return_value={"error": "No space left on device"})),
            ("anything else", mock.AsyncMock(side_effect=RuntimeError("made up"))),
        ):
            with self.subTest(name), mock.patch.object(self.fy, "loader_roll", fault):
                self.assertFalse(await self.crash())
                fault.assert_awaited_once_with("first")
                self.assertFalse(self.page.exists())
        self.assertTrue(await self.crash(), "and the next start tries again")

    async def test_the_page_speaks_the_chosen_language_and_is_there_when_that_part_is_broken(self):
        for german in ({self.part.WORDS[0]: "Größer", self.part.NAME: "Zurück"}, None):
            answer = {"return_value": german} if german else {"side_effect": RuntimeError("made up")}
            with self.subTest(german), mock.patch.object(self.fy, "spoken_all", **answer):
                self.part.leave_page(self.fy.host)
            about = json.loads((self.page / "plugin.json").read_text())
            self.assertEqual(about["name"], "Zurück" if german else "Framey went back")
            script = (self.page / "main.js").read_text()
            self.assertIn(json.dumps("Größer" if german else self.part.WORDS[0]), script)
            self.assertIn(self.part.WORDS[1], script, "what nobody translated is English")
            await self.start()
            self.assertFalse(self.page.exists(), "and it goes with the next new Framey")

    async def test_the_next_new_framey_removes_the_page_but_nothing_of_a_person(self):
        for words in (self.part.WORDS, ("What another version said.",)):
            with mock.patch.object(self.part, "WORDS", words):
                self.part.leave_page(self.fy.host)
            await self.start()
            self.assertFalse(self.page.exists(), words)
        for change in (lambda: (self.page / "notes.txt").write_text("mine"), lambda: (self.page / "main.js").write_text("mine")):
            self.part.leave_page(self.fy.host)
            change()
            before = sorted(p.name for p in self.page.iterdir())
            await self.start()
            self.assertEqual(sorted(p.name for p in self.page.iterdir()), before)


class RealStartTests(RealProcess):
    """Framey as a process of its own. 1.0.1 itself is never started here."""

    async def from_1_0(self):
        """A first start by hand, so without the service file. After it Framey came from the released App."""
        roots = []
        await self.killed(await self.start(roots.append))
        self.root = roots[0]
        self.assertEqual(self.counted, "", "not started by the released App")
        folder = self.root.parent / ".config/systemd/user"
        folder.mkdir(parents=True)
        (folder / "framey.service").write_text(RELEASED)

    async def again(self, end):
        """The next start in the same place, as systemd makes one."""
        self.assertTrue((self.root / "core-files.txt").is_file(), "1.0.1 must not be started in a test")
        env = {"HOME": str(self.root.parent), "PATH": "/no-systemctl", "XDG_RUNTIME_DIR": str(self.root.parent)}
        with open(self.log, "ab") as log:
            running = await asyncio.create_subprocess_exec(
                sys.executable, "-B", str(self.root / "framey.py"), env=env, stdout=log, stderr=log
            )
        self.addAsyncCleanup(self.end, running)
        return await end(running)

    @property
    def counted(self):
        path = self.root.parent / "framey-starts"
        return path.read_text().partition(" ")[0] if path.exists() else ""

    async def killed(self, running):
        self.steam.loaded.clear()
        self.assertTrue(await self.opened(40), self.log.read_text())
        running.kill()
        await running.wait()

    async def test_stops_at_any_moment_never_count_and_kills_do(self):
        await self.from_1_0()
        await self.again(self.killed)
        self.assertEqual(self.counted, "1")

        for moment in (0.05, 0.3, 0.6, 1.0, 2.0, 4.0):

            async def stopped(running, moment=moment):
                await asyncio.sleep(moment)
                running.send_signal(signal.SIGTERM)
                await asyncio.wait_for(running.wait(), 15)

            await self.again(stopped)
            self.assertIn(self.counted, ("", "1"), "stopped after %s s" % moment)
        self.assertEqual(self.counted, "")
        for _ in range(3):
            await self.again(self.killed)
        self.assertEqual(self.counted, "3")

        async def ends_by_itself(running):
            await asyncio.wait_for(running.wait(), 40)

        await self.again(ends_by_itself)
        self.assertFalse((self.root / "core-files.txt").exists(), self.log.read_text())
        self.assertTrue((self.root / "plugins/framey-went-back/main.js").is_file())
        self.assertEqual(self.counted, "")


for name in [n for n in dir(RealProcess) if n.startswith("test_")]:
    setattr(RealStartTests, name, None)  # Those run in their own file.
del RealProcess


if __name__ == "__main__":
    unittest.main()
