"""Which helpers of Decky plugins have work of their own, and that Framey starts those gently by itself."""

import asyncio
import json
import pathlib
import resource
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import fy_rooms  # noqa: E402
from decky_runtime import early, own_work, runtime  # noqa: E402
from fy_backend_rules import BackendError  # noqa: E402
from test_decky_question import Service  # noqa: E402

WORKS = "class Plugin:\n    async def _main(self):\n        self.job = asyncio.create_task(self.watch())\n"
WAITS = "class Plugin:\n    async def _main(self):\n        self.level = 3\n    async def get(self):\n        return self.level\n"


class OwnWork(unittest.TestCase):
    def test_what_goes_on_by_itself(self):
        def main(body, more=""):
            return "class Plugin:\n    async def _main(self):\n        %s\n%s" % (body, more)

        loop = "    async def watch(self):\n        while True:\n            await asyncio.sleep(5)\n"
        for code, own in (
            (WORKS, True),
            (WAITS, False),
            (main("while True:\n            await asyncio.sleep(1)"), True),
            (main("await self.watch()", loop), True),
            (main("await Plugin.watch(self)", loop), True),
            (main("pass", loop), False),  # Only a call begins it.
            (main("threading.Thread(target=self.x, daemon=True).start()"), True),
            (main("self.server = await asyncio.start_unix_server(self.x, path)"), True),
            (main("self.game = subprocess.Popen(['made-up'])"), True),
            (main("subprocess.run(['made-up'])"), False),
            (main("while line := file.readline():\n            self.lines.append(line)"), True),
            (main("while n > 1:\n            n //= 2"), False),
            (main("'create_task'"), False),
            ("async def _main(:", False),
            ("", False),
            ("(" * 5000, False),
        ):
            with self.subTest(code):
                self.assertIs(own_work.works_alone(code), own)

    def test_a_program_of_its_own_reads_it_and_never_runs_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path, sign = pathlib.Path(folder) / "main.py", pathlib.Path(folder) / "ran"
            for code, own in ((WORKS, True), (WAITS, False)):
                path.write_text("open(%r, 'w')\n%s" % (str(sign), code))
                self.assertIs(own_work.ask(path), own)
            self.assertFalse(sign.exists())
            self.assertIsNone(own_work.ask(path.with_name("none.py")), "no answer is not a no")
            path.write_text(WORKS + "#" * own_work.MOST)
            self.assertIs(own_work.ask(path), False)
            path.write_text(WORKS)
            with mock.patch.object(own_work, "LIMIT", 0.001):
                self.assertIsNone(own_work.ask(path), "nor is one that took too long")

    def test_reading_never_takes_much_memory_whatever_is_in_the_file(self):
        """Its program counts for the service, which the system ends at 150 MB, Framey included."""
        part = "def part%d(self, name):\n    # What this part of the helper is for\n    self.log('made-up text number %d')\n    return self.find(name, %d)\n\n"
        parts = "".join(part % (n, n, n) for n in range(own_work.MOST // 100))
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "main.py"
            for name, code, own in (
                ("as large as the largest helper known", (parts[:164_000].rpartition("def ")[0] + WORKS), True),
                ("a long list", "a = [" + "1," * (own_work.MOST // 2 - 10) + "]", None),
                ("deep", "a = " + "-" * (own_work.MOST - 10) + "1", False),
                ("too large", parts * 8 + WORKS, False),
            ):
                with self.subTest(name):
                    path.write_text(code)
                    before = set_most(0)
                    self.assertEqual(bool(own_work.ask(path)), bool(own))
                    self.assertLess(set_most(before), 60)


def set_most(floor):
    """MB of the largest program that this one has waited for. Linux keeps the maximum, so each one must stay below."""
    return max(floor, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024)


class Early(Service):
    """Framey's real service, with a supervisor that only notes what it is asked for."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.did, self.states, self.old_come = [], {}, False
        self.answer = lambda pid: True
        self.calm = True
        host = self.fy.host

        async def start(pid):
            self.did.append(pid)
            found = self.answer(pid)
            if isinstance(found, Exception):
                raise found
            self.states[pid] = {"state": "ready" if found else "stopped"}
            return found

        self.room, self.users = True, []
        supervisor = SimpleNamespace(
            holders=lambda pid: None if self.room else self.users,
            only_called=lambda: False,
            room_freed=asyncio.sleep,
            early=start,
            status=lambda: {"clock": {"state": "stopped"}, "lamp": {"state": "stopped"}, **self.states},
            old=SimpleNamespace(coming=lambda: self.old_come),
        )
        way_out = host.use("fy_way_out")
        for change in (
            mock.patch.object(early, "SETTLED", 0),
            mock.patch.object(early, "LOOK", 0.01),
            mock.patch.object(early, "LOOKS", 5),
            mock.patch.object(early, "HOLDS", 0),
            mock.patch.object(way_out, "calm", lambda host: self.calm),
        ):
            change.start()
            self.addCleanup(change.stop)
        self.host = View(host, supervisor)

    def helper(self, code=WORKS, pid="clock"):
        folder = self.decky("run()", pid)
        (folder / "vendor/decky/main.py").write_text(code)
        return folder

    async def begin(self, pid=None):
        await fy_rooms.look_again(self.fy.host)  # As at each start. Until then a new plugin waits.
        jobs = []
        early.want(self.host, lambda host, work: jobs.append(asyncio.ensure_future(work)), pid)
        await asyncio.gather(*jobs)
        done, self.did = self.did, []
        self.states.clear()
        return done

    async def test_only_those_with_work_of_their_own_one_after_another(self):
        self.helper()
        self.helper(pid="lamp")
        self.assertEqual(sorted(await self.begin()), ["clock", "lamp"])
        self.helper(WAITS, "lamp")
        self.assertEqual(await self.begin(), ["clock"])

    async def test_the_second_waits_until_the_first_has_held(self):
        self.helper()
        self.helper(pid="lamp")
        seen = []
        await fy_rooms.look_again(self.fy.host)
        with mock.patch.object(early, "HOLDS", 0.1):
            jobs = []
            early.want(self.host, lambda host, work: jobs.append(asyncio.ensure_future(work)))
            for _ in range(300):
                seen.append(len(self.did))
                if len(self.did) == 2:
                    break
                await asyncio.sleep(0.01)
            await asyncio.gather(*jobs)
        self.assertGreater(seen.count(1), 5)

    async def test_the_code_is_read_once(self):
        self.helper(WAITS)
        with mock.patch.object(own_work, "ask", wraps=own_work.ask) as asked:
            await self.begin()
            await self.begin()
            self.assertEqual(asked.call_count, 1)
            self.helper(WORKS)
            self.assertEqual(await self.begin(), ["clock"])

    async def test_not_while_something_is_broken_or_plugins_are_off(self):
        self.helper()
        for name in ("UNREPAIRED", "CARD", "DOUBT"):
            with self.subTest(name):
                setattr(self.host, name, "made up")
                self.assertEqual(await self.begin(), [])
                setattr(self.host, name, None)
        with self.subTest("Steam's page is away, or broke lately"):
            self.calm = False
            self.assertEqual(await self.begin(), [])
            self.calm = True
        with self.subTest("a plugin made for 1.0 is still on its way"):
            self.old_come = True
            self.assertEqual(await self.begin(), [])
            self.old_come = False
        with self.subTest("without plugins"), mock.patch.object(self.host, "safe", lambda: True, create=True):
            self.assertEqual(await self.begin(), [])
        self.assertEqual(await self.begin(), ["clock"], "and otherwise it does")

    async def test_it_waits_until_all_is_well(self):
        self.helper()
        self.old_come = True
        asyncio.get_running_loop().call_later(0.02, setattr, self, "old_come", False)
        self.assertEqual(await self.begin(), ["clock"])

    async def test_a_start_that_fails_is_not_tried_again_until_the_code_changes_or_a_person_does_it(self):
        self.helper()
        for wrong in (BackendError("failed", "made up"), OSError("made up")):
            self.answer = lambda pid, wrong=wrong: wrong
            self.assertEqual(await self.begin("clock"), ["clock"])
            self.assertEqual(await self.begin(), [])
        self.assertEqual(await self.begin("clock"), ["clock"])
        self.assertEqual(await self.begin(), [])
        self.helper(WORKS + "# new\n")
        self.answer = lambda pid: True
        self.assertEqual(await self.begin(), ["clock"])
        self.assertEqual(await self.begin(), ["clock"], "it held, so it starts each time")

    async def test_nor_one_that_ends_soon_or_takes_framey_with_it(self):
        self.helper()
        with mock.patch.object(early, "_state", side_effect=["stopped", "stopped", "crashed"]):
            self.assertEqual(await self.begin(), ["clock"])
        self.assertEqual(await self.begin(), [])
        await self.begin("clock")
        kept = self.host.CONF.parent / early.FILE
        during = []

        def look(pid):
            during.append(json.loads(kept.read_text()))
            return True

        self.answer = look
        await self.begin()
        kept.write_text(json.dumps(during[0]))  # Framey ended at that moment: perhaps the power was cut.
        self.assertEqual(await self.begin(), ["clock"], "once may have been something else")
        self.assertEqual(await self.begin(), ["clock"], "and it held, so that is forgotten")
        kept.write_text(json.dumps(during[0]))
        await self.begin()
        kept.write_text(json.dumps(during[-1]))
        self.assertEqual(await self.begin(), [], "twice in a row is enough")

    async def test_a_reading_that_takes_framey_with_it_is_not_repeated_for_ever(self):
        self.helper()
        kept, asked = self.host.CONF.parent / early.FILE, []

        def dies(path):
            asked.append(kept.read_text())
            raise asyncio.CancelledError

        with mock.patch.object(own_work, "ask", dies):
            for _ in range(4):
                with self.assertRaises(asyncio.CancelledError):
                    await self.begin()
                if len(asked) == 2:
                    break
                kept.write_text(asked[-1])
            kept.write_text(asked[-1])
            self.assertEqual(await self.begin(), [])
        self.assertEqual(len(asked), 2)
        self.helper(WORKS + "# new\n")
        self.assertEqual(await self.begin(), ["clock"])

    async def test_no_answer_is_not_kept_as_a_no(self):
        self.helper()
        with mock.patch.object(own_work, "ask", return_value=None):
            self.assertEqual(await self.begin(), [])
        self.assertEqual(await self.begin(), ["clock"])

    async def test_nothing_is_read_while_no_helper_would_find_room(self):
        """Reading takes memory for a moment, and it would be for nothing."""
        self.helper()
        self.room = False
        with mock.patch.object(own_work, "ask") as asked:
            self.assertEqual(await self.begin(), [])
            asked.assert_not_called()
        self.room = True
        self.assertEqual(await self.begin(), ["clock"])

    async def test_all_are_read_before_the_first_takes_the_room(self):
        """Else nobody would know of the last one that it has something to wait for."""
        self.helper()
        self.helper(pid="lamp")

        def last(pid):
            self.room = False
            return True

        self.answer = last
        self.assertEqual(len(await self.begin()), 1)
        notes = json.loads((self.host.CONF.parent / early.FILE).read_text())
        self.assertEqual([notes[pid]["own"] for pid in ("clock", "lamp")], [True, True])

    async def test_the_card_says_that_it_waits_and_who_uses_the_room(self):
        async def card():
            return early.why_late(self.host, "clock") or None

        self.helper()
        await self.begin()
        self.assertIsNone(await card(), "there is room")
        self.room = False
        await self.begin()
        long = ["A Made-up Plugin With A Very Long Name %d" % n for n in range(5)]
        for users, said in (
            ([], ""),
            (["Lamp"], " Lamp uses the room."),
            (["Lamp", "File Shelf"], " Lamp and File Shelf use the room."),
            (long, " A Made-up Plugin With A…, A Made-up Plugin With A… and 3 more use the room."),
        ):
            self.users = users
            self.assertEqual(await card(), "Its helper waits for room. It starts by itself." + said)
            self.assertLessEqual(len(await card()), 160, "the window cuts there")
        self.states["clock"] = {"state": "ready"}
        self.assertIsNone(await card())
        self.states.clear()
        self.helper(WAITS)
        self.room = True
        await self.begin()
        self.room = False
        self.assertIsNone(await card(), "it has nothing to do, so it waits for nothing")

    async def test_it_starts_by_itself_once_another_plugin_was_turned_off(self):
        self.helper()
        self.helper(WAITS, "lamp")
        await self.begin()
        self.room = False
        self.assertEqual(await self.begin(), [])
        self.room = True
        self.assertEqual(await self.begin("lamp"), ["clock"])
        self.assertEqual(await self.begin("gone"), ["clock"], "or was removed")

    async def test_whoever_waits_hears_that_more_plugins_may_run_at_once(self):
        supervisor = self.fy.host.supervisor = mock.Mock()
        self.addCleanup(setattr, self.fy.host, "supervisor", None)
        for prefs, heard in (({"autocheck": False}, 0), ({"workers_max": 9}, 0), ({"workers_max": 2}, 1)):
            await self.fy.core("prefs_set", prefs)
            self.assertEqual(supervisor.room_changed.call_count, heard, prefs)

    async def test_the_window_knows_the_sentence(self):
        window = (HERE.parent / "fy-home-plugins.js").read_text(encoding="utf-8")
        self.assertIn('"%s"' % early.WAITS, window)

    async def test_no_room_or_an_ordinary_end_is_not_its_fault(self):
        self.helper()
        for answer in (False, BackendError("memory", "made up")):
            self.answer = lambda pid, answer=answer: answer
            self.assertEqual(await self.begin(), ["clock"])
        self.answer = lambda pid: True
        with mock.patch.object(early, "HOLDS", 60):
            jobs = []
            early.want(self.host, lambda host, work: jobs.append(asyncio.ensure_future(work)))
            while not self.did:
                await asyncio.sleep(0.01)
            jobs[0].cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
        self.did, self.states = [], {}
        self.assertEqual(await self.begin(), ["clock"])

    async def test_one_that_runs_already_or_was_turned_off_meanwhile_is_left_alone(self):
        self.helper()
        self.states["clock"] = {"state": "ready"}
        self.assertEqual(await self.begin(), [])
        self.assertEqual(await self.begin(), ["clock"])

        def off(host):
            now = host.settings()
            now["disabled"].append("clock")
            host.save(now)
            return True

        with mock.patch.object(early, "_calm", off):
            self.assertEqual(await self.begin(), [])

    async def test_the_card_says_why_a_helper_does_not_start_by_itself(self):
        async def card():
            return next(it for it in await self.fy.core("list", None) if it["id"] == "clock").get("late")

        self.helper()
        await self.begin()
        self.assertIsNone(await card(), "it did")
        self.answer = lambda pid: BackendError("failed", "made up")
        await self.begin()
        self.assertEqual(await card(), early.FAILED)
        self.helper(WORKS + "#" * own_work.MOST)
        self.assertEqual(await self.begin(), [])
        self.assertEqual(await card(), early.UNCHECKED)
        self.states["clock"] = {"state": "ready"}
        self.assertEqual(early.why_late(self.host, "clock"), "", "somebody has used it, so it runs")
        self.states.clear()
        self.helper(WORKS + "# hard to read")
        with (
            mock.patch.object(own_work, "ask", return_value=None),
            mock.patch.object(self.host, "log", create=True) as logged,
        ):
            await self.begin()
            self.assertIsNone(await card(), "it is read once more at the next start")
            said = [" ".join(map(str, it.args)) for it in logged.call_args_list]
            self.assertEqual([it for it in said if "clock" in it and "no answer" in it][1:], [], "once for each reading")
            self.assertIn("no answer", " ".join(said))
            await self.begin()
        self.assertEqual(await card(), early.UNCHECKED)
        self.assertNotIn("large", early.UNCHECKED, "it is said of small ones too, when reading gave no answer")
        self.helper(WAITS)
        await self.begin()
        self.assertIsNone(await card(), "it has nothing to do before the first call")

    async def test_a_damaged_note_counts_as_none(self):
        self.helper()
        for text in ("[]", "{", '{"clock": 3}', '{"clock": {"mark": "x"}}'):
            (self.host.CONF.parent / early.FILE).write_text(text)
            self.assertEqual(await self.begin(), ["clock"])

    async def test_framey_asks_for_it_when_plugins_are_loaded_and_only_when_rooms_are_ready(self):
        from inside_steam import ready

        self.helper()
        with mock.patch.object(early, "want") as asked:
            await runtime.follow(self.fy.host)
            await runtime.follow(self.fy.host, "clock")
            self.assertEqual([it.args[0::2] for it in asked.call_args_list], [(self.fy.host, None), (self.fy.host, "clock")])
            asked.reset_mock()
            with mock.patch.object(ready, "READY", False):
                await runtime.follow(self.fy.host)
            asked.assert_not_called()


class View:
    """The service's host with another supervisor."""

    def __init__(self, host, supervisor):
        self._host, self.supervisor = host, supervisor
        self.UNREPAIRED = self.CARD = self.DOUBT = None

    def __getattr__(self, name):
        return getattr(self._host, name)


if __name__ == "__main__":
    unittest.main()
