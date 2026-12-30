"""Remote access, with made-up folders and a made-up program. The headset's own is never looked at or changed."""

import asyncio
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/fixtures/j")]

import fy_calls
import fy_platform as platform
import fy_remote as remote
import guard
import jharness as H
from fy_access import SCOPED


class Host:
    def __init__(self, root):
        self.SYSTEM, self.CONF, self.said = root, root / "home/settings.json", []

    def log(self, *words):
        self.said.append(words)


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="fy-remote-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "made-up"
        self.host = Host(self.root)
        self.note = self.root / "home/remote-access.json"
        self.starts, self.runs, self.service, self.mark, self.helper, self.asker = (
            self.root / place[1:]
            for place in (
                platform.SSH_STARTS,
                platform.SSH_RUNS,
                platform.SSH_SERVICE,
                platform.DEVELOPER_MODE,
                platform.SSH_TURN_ON,
                platform.SYSTEMCTL,
            )
        )
        for path in (self.starts, self.runs, self.service, self.helper, self.asker, self.note):
            path.parent.mkdir(parents=True, exist_ok=True)
        self.service.touch()
        self.runs.with_name("invocation:other.service").symlink_to("/nowhere")
        self.program(self.helper, "touch {starts} {runs}")
        self.program(self.asker, "echo inactive; exit 3")

    def program(self, path, does):
        """A stand-in for one of SteamOS's programs, as a script that notes each start."""
        does = does.format(starts=self.starts, runs=self.runs, go=self.root / "go")
        path.write_text("#!/bin/sh\necho x >> %s.started\n%s\n" % (path, does))
        path.chmod(0o755)

    def started(self, path=None):
        path = Path(str(path or self.helper) + ".started")
        return len(path.read_text().split()) if path.exists() else 0

    def switch(self, on, *paths):
        for path in paths or (self.starts, self.runs):
            if on:
                path.symlink_to("/nowhere")
            else:
                path.unlink()

    async def state(self):
        return (await remote.remote_state(self.host))["state"]

    async def news(self):
        return (await remote.remote_state(self.host))["news"]


class Looking(Case):
    async def test_each_state_is_told_from_the_two_links(self):
        self.assertEqual(await self.state(), "off")
        self.switch(True)
        self.assertEqual(await self.state(), "on")
        self.assertEqual(self.started(self.asker), 0, "nobody is asked when the links agree")
        self.switch(False, self.runs)
        self.assertEqual(await self.state(), "later")
        self.program(self.asker, "echo active")
        self.switch(True, self.runs)
        self.switch(False, self.starts)
        self.assertEqual(await self.state(), "now")

    async def test_systemd_decides_when_its_links_do_not_tell(self):
        self.program(self.asker, "echo active")
        self.switch(True, self.starts)
        self.assertEqual(await self.state(), "on", "it runs, and systemd keeps the link elsewhere")
        self.switch(False, self.starts)
        self.runs.with_name("invocation:other.service").unlink()
        self.assertEqual(await self.state(), "now", "systemd keeps no such links any more")
        self.runs.parent.rmdir()
        self.assertEqual(await self.state(), "now")
        for does in ("echo something-new", "exit 1", "exec sleep 60"):
            self.program(self.asker, does)
            with mock.patch.object(remote, "ASKING", 0.3):
                self.assertEqual(await self.state(), "unknown", does)
        self.asker.unlink()
        self.assertEqual(await self.state(), "unknown")

    async def test_a_system_that_does_it_differently_is_unknown_and_makes_no_news(self):
        self.assertEqual(await self.news(), "")
        self.switch(True)
        for path in (self.starts.parent, self.service):
            path.rename(self.root / "gone")
            self.assertEqual((await self.state(), await self.news()), ("unknown", ""))
            (self.root / "gone").rename(path)
        self.assertEqual(self.started(), 0)
        self.assertEqual(await self.news(), "other", "what was not known has not counted as a look")

    async def test_looking_turns_nothing_on(self):
        await self.state()
        await remote.remote_seen(self.host)
        self.assertEqual(self.started(), 0)


class News(Case):
    async def test_the_first_look_is_no_news(self):
        self.switch(True)
        self.assertEqual((await self.news(), await self.news()), ("", ""))

    async def test_somebody_elses_yes_is_news_until_it_is_read(self):
        await self.state()
        self.switch(True)
        self.assertEqual((await self.news(), await self.news()), ("other", "other"))
        self.assertEqual(await remote.remote_seen(self.host), {"ok": True})
        self.assertEqual(await self.news(), "")

    async def test_reading_the_news_counts_also_when_the_state_is_unknown_by_then(self):
        await self.state()
        self.switch(True)
        await self.news()
        self.service.rename(self.root / "gone")
        await remote.remote_seen(self.host)
        (self.root / "gone").rename(self.service)
        self.assertEqual(await self.news(), "")

    async def test_off_again_is_no_news_and_the_next_on_is(self):
        await self.state()
        self.switch(True)
        self.assertEqual(await self.news(), "other")
        self.switch(False)
        self.assertEqual(await self.news(), "")
        self.switch(True)
        self.assertEqual(await self.news(), "other")

    async def test_steam_is_named_only_when_its_mark_is_new(self):
        await self.state()
        self.mark.touch()
        self.switch(True)
        self.assertEqual((await self.news(), await self.news()), ("steam", "steam"))
        self.switch(False)
        await self.state()
        self.switch(True)
        self.assertEqual(await self.news(), "other", "Developer Mode was on all the time")

    async def test_a_damaged_or_locked_note_is_no_news_and_no_failure(self):
        for text in ("{", "[]", '"on"', '{"on": 0, "news": 1}'):
            self.note.write_text(text)
            self.switch(True)
            self.assertEqual(await self.news(), "", text)
            self.switch(False)
        await self.state()
        with mock.patch.object(remote.fy_store, "write_json_atomic", side_effect=OSError("full")):
            self.switch(True)
            self.assertEqual(await self.state(), "on")
        self.assertTrue(self.host.said)


class TurningOn(Case):
    async def on(self):
        return await remote.remote_on(self.host, {"confirm": True})

    async def ended(self):
        while self.host in remote._TURNING:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.1)

    async def test_it_turns_on_and_that_is_no_news(self):
        await self.state()
        reply = await self.on()
        self.assertEqual((reply["state"], reply["news"], self.started()), ("on", "", 1))
        self.assertEqual(await self.news(), "")

    async def test_without_a_yes_nothing_starts(self):
        for arg in (None, {}, "yes", {"confirm": "true"}, {"confirm": 1}):
            reply = await remote.remote_on(self.host, arg)
            self.assertEqual(reply["code"], "confirmation_required")
        self.assertEqual(self.started(), 0)

    async def test_nothing_starts_when_it_is_on_or_unknown(self):
        self.switch(True)
        self.assertEqual((await self.on())["state"], "on")
        self.service.unlink()
        self.assertEqual((await self.on())["state"], "unknown")
        self.assertEqual(self.started(), 0)

    async def test_a_program_that_fails_or_is_missing_is_said(self):
        for does in ("exit 1", "exit 0"):
            self.program(self.helper, does)
            self.assertEqual((await self.on())["code"], "not_on")
        self.helper.unlink()
        self.assertIs((await remote.remote_state(self.host))["can"], False)
        self.assertEqual((await self.on())["code"], "no_program")
        self.switch(True)
        self.assertEqual(await self.news(), "other", "Framey's own tries came to nothing")

    async def test_a_slow_program_is_left_alone_and_what_it_does_is_ours(self):
        await self.state()
        wait = "while [ ! -e {go} ]; do sleep 0.02; done; touch "
        self.program(self.helper, "touch {starts}; " + wait + "{runs}")
        with mock.patch.object(remote, "WAIT", 0.2):
            reply = await asyncio.wait_for(self.on(), 10)
            self.assertEqual((reply["state"], reply["news"]), ("turning", ""), reply)
            again = await self.on()
        self.assertEqual((again["state"], self.started()), ("turning", 1), "never started twice")
        (self.root / "go").touch()
        await self.ended()
        self.assertEqual((await self.state(), await self.news()), ("on", ""))

    async def test_a_look_right_after_a_slow_start_or_a_restart_of_framey_is_no_news(self):
        await self.state()
        self.program(self.helper, "exec sleep 1")
        with mock.patch.object(remote, "WAIT", 0.1):
            await self.on()
        kept = self.note.read_text()
        self.assertEqual(await self.news(), "")
        await self.ended()
        self.note.write_text(kept)  # As a Framey finds it that was started again meanwhile.
        self.switch(True)
        self.assertEqual((await self.news(), await self.news()), ("", ""))

    async def test_framey_notes_that_it_asked_before_the_program_starts(self):
        """If Framey ends at that very moment, the next one still knows whose doing it was."""
        await self.state()
        seen = self.root / "note-at-the-start"
        self.program(self.helper, "cp %s %s; touch {starts} {runs}" % (self.note, seen))
        await self.on()
        self.assertIs(json.loads(seen.read_text())["asked"], True)

    async def test_a_slow_start_is_no_news_also_when_no_note_can_be_saved(self):
        await self.state()
        self.program(self.helper, "touch {starts} {runs}; exec sleep 1")
        full = mock.patch.object(remote.fy_store, "write_json_atomic", side_effect=OSError("full"))
        with full, mock.patch.object(remote, "WAIT", 0.3):
            self.assertEqual((await self.on())["news"], "")
        await self.ended()

    async def test_a_change_from_elsewhere_after_our_own_is_news_again(self):
        await self.on()
        self.switch(False)
        await self.state()
        self.switch(True)
        self.assertEqual(await self.news(), "other")


class Locked(unittest.IsolatedAsyncioTestCase):
    """No test may reach the headset's own switch: somebody may be connected through it. Two locks, each on its own.

    Nothing here would start the real program, even if both were gone.
    """

    async def test_only_the_real_start_says_where_steamos_is(self):
        loader = H.Loader()
        self.addCleanup(loader.close)
        self.assertIsNone(loader.fy.SYSTEM)
        with mock.patch("asyncio.create_subprocess_exec", side_effect=AssertionError("started")):
            reply = await loader.core("remote_on", {"confirm": True})
        self.assertEqual((reply["state"], reply["can"]), ("unknown", False))
        given = re.compile(r"SYSTEM\s*=\s*(pathlib\.)?Path\(.[/]")
        files = [*ROOT.glob("*.py"), *ROOT.glob("tests/**/*.py")]
        self.assertEqual([f.name for f in files if given.search(f.read_text())], ["framey.py"])
        self.assertRegex(
            (ROOT / "framey.py").read_text(), r"def main_entry\(\):\n    host\.SYSTEM = "
        )

    def test_the_guard_of_every_made_up_framey_refuses_steamos_own_programs(self):
        self.assertTrue(guard.active(), "loading jharness puts the guard in place")
        rules = guard._Rules(H.tempfile.gettempdir(), None)
        for name in ("steamos-polkit-helpers/steamos-enable-sshd", "steamos-devkit-mode"):
            with self.assertRaises(guard.Refused):
                rules.program("/usr/bin/" + name)
        self.assertEqual(len(guard.take()), 2)
        for service in ("home_service.py", "update_service.py"):
            text = (ROOT / "tests/fixtures" / service).read_text()
            self.assertIn("import jharness as H", text)


class Joined(unittest.TestCase):
    def test_only_frameys_own_window_may_ask(self):
        for name in remote.METHODS:
            self.assertEqual(fy_calls.OWNER[name], "fy_remote")
            self.assertNotIn(name, SCOPED)
        self.assertIn("remote_on", fy_calls.LOCKED)


if __name__ == "__main__":
    unittest.main()
