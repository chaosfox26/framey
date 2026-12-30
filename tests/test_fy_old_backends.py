"""Backends made for Framey 1.0, as real processes. Every backend here is made up; each uses calls the known ones use."""

import asyncio
import json
import os
import resource
import shutil
import sys
import textwrap
import time
import tracemalloc
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from supervisor_fixture import LINUX, SupCase

import fy_backend_memory
import fy_backend_room
import fy_old_backends
import fy_proto
import fy_backend_places
import fy_supervisor
from fy_backend_rules import BackendError

REPO = Path(__file__).resolve().parents[1]
COUNTS = """
    import asyncio, pathlib, sys
    HERE = pathlib.Path(__file__).parent
    n = 0
    async def work():
        global n
        while True:
            n += 1
            (HERE / "count").write_text(str(n))
            await asyncio.sleep(0.05)
    asyncio.get_running_loop().create_task(work())
    async def call(method, arg):
        return n
"""
LAMP = """
    import asyncio, pathlib, sys
    HERE = pathlib.Path(__file__).parent
    def lamp(state):
        with open(HERE / "lamp", "a") as f:
            f.write(state + " ")
    lamp("dark")
    async def guard():
        while True:
            now = sys.modules.get(__name__)
            if now is None:
                return lamp("lit")
            if getattr(now, "guard", None) is not guard:
                return lamp("replaced")
            await asyncio.sleep(0.2)
    task = asyncio.get_running_loop().create_task(guard())
    async def call(method, arg):
        return True
"""
ECHO = """
    import asyncio, os, time
    running = 0
    most = 0
    kept = []
    async def call(method, arg):
        global running, most
        running += 1
        most = max(most, running)
        try:
            if method == "size":
                return "x" * arg
            if method == "quotes":
                return '"\\u2665' * arg
            if method == "keep":
                kept.append(bytearray(arg << 20))
                return len(kept)
            if method == "try to keep":
                before = len(kept)
                try:
                    while True:
                        kept.append(bytearray(arg << 20))
                except MemoryError:
                    return len(kept) - before
            if method == "alone":  # a job of its own, that no call waits for
                async def job():
                    await asyncio.sleep(0.6)  # the call that started it is long over
                    kept.append(bytearray(arg << 20))
                global task
                task = asyncio.get_running_loop().create_task(job())
                return 0
            if method == "hoard":  # takes all there is, a little at a time, keeps it, and goes on asking for more
                async def more():
                    while True:
                        try:
                            kept.append(bytearray(1 << 20))
                        except MemoryError:
                            await asyncio.sleep(0.05)
                        await asyncio.sleep(0.005)
                global hoard
                hoard = asyncio.get_running_loop().create_task(more())
                return 0
            if method == "fetch":  # asks Linux for memory, as Python does for small things, and does not use it yet
                import mmap
                global fetched
                fetched = mmap.mmap(-1, arg << 20, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
                return 0
            if method == "use":
                for place in range(0, len(fetched), 4096):
                    fetched[place] = 1
                return 0
            if method == "fill":  # takes small things until there is nothing left, and goes on asking for more
                def fill():
                    while True:
                        try:
                            for _ in range(20):
                                kept.append([{"n": n, "s": str(n)} for n in range(20)] if arg == "objects" else "x%d" % running * 1500)
                        except MemoryError:
                            time.sleep(0.02)
                        time.sleep(0.001)
                import threading
                threading.Thread(target=fill, daemon=True).start()
                return 0
            if method == "caught":
                try:
                    await asyncio.gather(asyncio.to_thread(bytearray, arg << 20))
                except MemoryError:
                    return "caught"
            if method == "kept":
                return len(kept)
            if method == "odd":
                return {"text": 'NaN "Infinity" \\\\', "n": [float("nan"), float("-inf"), float("inf"), 1.5]}
            if method == "icons":
                return {"icons": {str(n): "i" * (3 << 20) for n in range(arg)}}
            if method == "groups":
                return [sorted(os.getgroups()), os.getgid()]
            if method == "length":
                return len(arg)
            if method == "sleep":
                await asyncio.sleep(arg)
            if method == "together":  # ends once so many of them have run at the same time
                async with asyncio.timeout(20):
                    while most < arg:
                        await asyncio.sleep(0.01)
            if method == "block":
                time.sleep(arg)
            if method == "exit":
                os._exit(7)
            if method == "env":
                return os.environ.get(arg)
            if method == "free end":  # MB at the end of the C library's store that nobody uses
                import ctypes
                class Info(ctypes.Structure):
                    _fields_ = [("n%d" % n, ctypes.c_size_t) for n in range(10)]
                library = ctypes.CDLL(None)
                library.mallinfo2.restype = Info
                return library.mallinfo2().n9 / (1 << 20)
            if method == "who":
                return [os.getpid(), os.getppid()]
            return most
        finally:
            running -= 1
"""


def alive(number):
    try:
        with open("/proc/%d/stat" % number) as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


class PartsTests(unittest.TestCase):
    """How a long answer is written out, without a process."""

    def setUp(self):
        self.addCleanup(sys.modules.pop, "fy_old_worker", None)
        import fy_old_worker

        self.worker = fy_old_worker

    def test_the_parts_are_the_same_json_whatever_is_in_the_answer(self):
        odd = 'quote " slash \\ line \n heart \u2665 face \U0001f600 '
        for value in (
            odd * 60000,
            {"icons": {"1": "a" * 900000, "2": "", 'odd " key': odd}, "n": [1, 2.5, None, True], "none": {}},
            ["b" * 800000, ["c" * 800000, []], (1, "d")],
            {1: "e" * 900000},
        ):
            parts = list(self.worker.parts(value))
            self.assertEqual("".join(parts), json.dumps(value, separators=(",", ":")))
            self.assertLess(max(map(len, parts)), fy_proto.PAYLOAD_MAX)

    def test_a_long_text_is_not_copied_as_a_whole(self):
        text = {"data": "x" * (8 << 20)}
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        for _ in self.worker.parts(text):
            pass
        self.assertLess(tracemalloc.get_traced_memory()[1], 3 << 20)

    def test_what_is_not_json_is_refused(self):
        around = []
        around.append(["f" * 900000, around])
        for value in (["g" * 900000, object()], ["h" * 900000, {1, 2}], around):
            with self.assertRaises(fy_proto.ProtocolError):
                list(self.worker.parts(value))


class OldCase(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for name in ("fy_old_worker.py", "fy_old_plugins.py", "fy_store.py", "fy_give_back.py"):
            shutil.copy(REPO / name, self.root / name)
        self.host.FAILS = {}
        self.host.mark = lambda pid, what, msg, stage=None: self.host.FAILS.update(
            {pid: {"what": what, "msg": str(msg), "stage": stage}}
        )
        self.host.mono = time.monotonic

    def old(self, pid, source, **manifest):
        folder = self.root / "plugins" / pid
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "backend.py").write_text(textwrap.dedent(source))
        meta = {"id": pid, "name": pid.title(), "version": "1.0.0", **manifest}
        (folder / "plugin.json").write_text(json.dumps(meta))
        self.sup.register(pid, folder, {**meta, "_framey_1_0": True})
        return folder

    def ready(self, *pids):
        return self.until(lambda: all(self.state(p) == "ready" for p in pids), 30)

    def read(self, path):
        return path.read_text() if path.exists() else ""


@LINUX
class OldBackendTests(OldCase):
    async def test_it_works_from_the_start_without_a_call_and_goes_on(self):
        folder = self.old("meter", COUNTS)
        await self.until(lambda: self.read(folder / "count") not in ("", "0", "1"), 30)
        self.assertIsNone(self.worker("meter").timer, "nothing will put it to rest")
        self.assertGreater(await self.sup.call("meter", "get", None), 1)

    async def test_six_run_together_as_children_of_framey_beside_a_new_plugin(self):
        names = ["old%d" % n for n in range(6)]
        self.assertIs(self.sup.old.coming(), False)
        for name in names:
            self.old(name, ECHO)
        self.assertIs(self.sup.old.coming(), True)
        await self.ready(*names)
        self.assertIs(self.sup.old.coming(), False)
        who = [await self.sup.call(name, "who", None) for name in names]
        self.assertEqual(len({number for number, _ in who}), 6)
        self.assertEqual({parent for _, parent in who}, {os.getpid()})
        self.reg("modern", "ok")
        self.assertIsNotNone(await self.sup.call("modern", "echo", 1))
        self.assertTrue(all(self.state(name) == "ready" for name in names))

    async def test_a_decky_helper_that_was_started_early_makes_room_for_it(self):
        """Also while that runs a program of its own. Once somebody has used it, that is theirs, as with any plugin."""
        self.declared_sizes_only()
        room = unittest.mock.patch.object(fy_backend_room, "MEMORY_SUM", 70)
        room.start()
        self.addCleanup(room.stop)

        async def programs(workers):
            return {pid: (1, "made-up", 0) for pid in workers.values() if pid == "early"}

        with (
            unittest.mock.patch.object(self.sup.processes, "programs", programs),
            unittest.mock.patch.object(fy_backend_places, "SLOT_WAIT", 0.3),
        ):
            for used in (False, True):
                with self.subTest(used=used):
                    self.reg("early", "ok", memory_mb=64)
                    self.assertIs(await self.sup.early("early"), True)
                    if used:
                        await self.sup.call("early", "echo", 1)
                    self.old("meter", ECHO)
                    await self.until(lambda: self.state("meter") == "ready" or "meter" in self.host.FAILS, 30)
                    self.assertEqual((self.state("early"), self.state("meter")), ("ready", "stopped") if used else ("stopped", "ready"))
                    for pid in ("meter", "early"):
                        self.sup.forget(pid)
                    await self.until(lambda: not self.sup._running(), 30)

    async def test_and_at_once_by_real_memory_too_before_one_that_a_person_uses(self):
        self.reg("early", "ok")
        self.reg("used", "ok")
        await self.sup.call("used", "echo", 1)
        self.assertIs(await self.sup.early("early"), True)
        self.worker("early").told = 1  # a job of its own, which else makes it the last to rest
        shares, fits = self.sup.memory.shares, self.sup.memory.shares.fits
        shares.fits = lambda others, new: not any(w.pid == "early" for w in others) and fits(others, new)
        began = time.monotonic()
        self.old("meter", ECHO)
        await self.ready("meter")
        self.assertLess(time.monotonic() - began, 15)
        self.assertEqual((self.state("early"), self.state("used")), ("stopped", "ready"))

    async def test_one_that_hangs_or_ends_leaves_the_others_alone_and_comes_back(self):
        self.old("a", ECHO)
        self.old("b", ECHO)
        await self.ready("a", "b")
        blocked = asyncio.ensure_future(self.sup.call("a", "block", 2))
        await asyncio.sleep(0.2)
        began = time.monotonic()
        await self.sup.call("b", "echo", None)
        self.assertLess(time.monotonic() - began, 1)
        await blocked
        first = self.worker("b").os_pid
        with self.assertRaises(BackendError):
            await self.sup.call("b", "exit", None)
        await self.until(lambda: self.state("b") == "ready" and self.worker("b").os_pid != first, 30)
        self.assertEqual(self.worker("b").crash_total, 1)

    async def test_a_start_that_failed_once_is_tried_again(self):
        split, tries = self.sup.old.shared._split, []

        async def once(env):
            tries.append(time.monotonic())
            if len(tries) == 1:
                raise OSError("did not answer")
            return await split(env)

        self.sup.old.shared._split = once
        self.old("a", ECHO)
        await self.ready("a")
        self.assertEqual(len(tries), 2)
        self.assertEqual(self.host.FAILS, {})

    async def test_one_that_ended_while_loading_is_tried_again(self):
        self.old(
            "a",
            """
            import os, pathlib
            tried = pathlib.Path(__file__).with_name("tried")
            if not tried.exists():
                tried.touch()
                os._exit(7)
            async def call(method, arg):
                return "here"
            """,
        )
        await self.ready("a")
        self.assertEqual(await self.sup.call("a", "x", None), "here")

    async def test_after_three_failed_starts_its_card_says_so(self):
        tries = []

        async def never(env):
            tries.append(time.monotonic())
            raise OSError("did not answer")

        self.sup.old.shared._split = never
        self.old("a", ECHO)
        await self.until(lambda: self.host.FAILS, 30)
        self.assertEqual(len(tries), 3)
        self.assertGreater(tries[2] - tries[1], tries[1] - tries[0], "it waits longer each time")
        self.assertIn("did not answer", self.host.FAILS["a"]["msg"])
        self.assertEqual(self.state("a"), "failed")

    async def test_a_start_that_failed_gives_back_what_was_set_aside_for_it(self):
        self.old("a", ECHO)
        await self.ready("a")
        shares, seen = self.sup.memory.shares, []
        before = shares.bound["a"]

        async def never(env):
            seen.append(shares.bound["a"])
            raise OSError("did not answer")

        self.sup.old.shared._split = never
        for name in ("b", "c", "d"):
            self.old(name, ECHO)
        await self.until(lambda: len(self.host.FAILS) == 3, 60)
        self.assertLess(min(seen), before - 2)
        # All that is left is its own again. It holds a little more itself now: the program it shared pages with has ended.
        a = self.worker("a")
        await self.until(lambda: not any(w.state == "starting" for w in self.sup._running()))
        left = fy_backend_memory.ALMOST_MB - fy_backend_memory.FRAMEY_MB - fy_backend_memory.UNUSED_MB
        self.assertAlmostEqual(shares.given["a"], min(a.lim["memory_mb"], left - shares._held(a, "VmData")), delta=1)

    async def test_the_shared_program_may_end_and_no_backend_notices(self):
        self.old("a", ECHO)
        await self.ready("a")
        before = self.worker("a").os_pid
        self.sup.old.shared.program.kill()
        await self.sup.old.shared.program.wait()
        self.assertEqual((await self.sup.call("a", "who", None))[0], before)
        self.old("b", ECHO)
        await self.ready("a", "b")

    async def test_calls_run_together_and_may_take_longer_than_the_new_limit(self):
        self.old("a", ECHO)
        await self.ready("a")
        await asyncio.gather(*(self.sup.call("a", "sleep", 0.5) for _ in range(20)))
        self.assertGreaterEqual(await self.sup.call("a", "most", None), 20)
        self.assertIsNone(self.worker("a").lim["timeout"])

    async def long_answer(self, pid, method, arg):
        parts = []

        async def take(text):
            parts.append(text)

        result = await self.sup.call(pid, method, arg, take)
        return json.loads("".join(parts)) if parts else result, [len(p) for p in parts]

    async def test_an_answer_of_any_size_arrives_in_small_parts(self):
        self.old("a", ECHO)
        await self.ready("a")
        self.assertEqual(await self.long_answer("a", "size", 1000), ("x" * 1000, []))
        for size in (1 << 20, 12 << 20):
            answer, parts = await self.long_answer("a", "size", size)
            self.assertEqual(len(answer), size)
            self.assertLess(max(parts), fy_proto.PAYLOAD_MAX)
        self.assertEqual((await self.long_answer("a", "quotes", 600000))[0], '"\u2665' * 600000)
        icons, parts = await self.long_answer("a", "icons", 8)
        self.assertEqual({k: len(v) for k, v in icons["icons"].items()}, {str(n): 3 << 20 for n in range(8)})
        self.assertEqual(await self.sup.call("a", "length", "y" * (5 << 20)), 5 << 20)

    async def test_only_the_program_they_share_gives_memory_back(self):
        """What a backend gave back would be promised to the others, and then it could take it again unseen."""
        note = self.root / "asked"
        (self.root / "fy_give_back.py").write_text(
            "import os\n\n\ndef give_back():\n    with open(%r, 'a') as f:\n        f.write('%%d ' %% os.getpid())\n" % str(note)
        )
        self.old("a", ECHO)
        own, _ = await self.sup.call("a", "who", None)
        asked = note.read_text().split()
        self.assertEqual(len(asked), 1)
        self.assertNotIn(str(own), asked)

    async def test_as_many_calls_may_wait_for_its_start_as_may_run(self):
        self.old("a", ECHO)
        found = await asyncio.gather(*(self.sup.call("a", "together", 32) for _ in range(32)))
        self.assertEqual(found, [32] * 32)

    async def test_with_nearly_all_memory_in_use_a_picture_still_arrives(self):
        names = ["old%d" % n for n in range(6)]
        for name in names:
            self.old(name, ECHO)
        await self.ready(*names)
        # Counted as memory is shared: what `status` shows gets less with every other Python program on this computer.
        held = sum(self.sup.memory.shares._used(self.sup._running()).values())
        # So a call gets 14 MB. This answer needs 11 to 13, by how its small parts happen to fall.
        with unittest.mock.patch.object(fy_backend_memory, "FRAMEY_MB", fy_backend_memory.SERVICE_MB - held - 5):
            self.sup.memory.share(self.sup._running())
            answer, _ = await self.long_answer("old0", "size", 10 << 20)
        self.assertEqual(len(answer), 10 << 20)

    async def test_a_job_of_its_own_has_room_while_there_is_some(self):
        for others, needs in ((1, 16), (2, 12), (5, 8)):
            names = ["n%d-%d" % (others, n) for n in range(others + 1)]
            for name in names:
                self.old(name, ECHO)
            await self.ready(*names)
            await self.sup.call(names[0], "alone", needs)
            await self.sup.call(names[1], "echo", None)
            await asyncio.sleep(1)
            self.assertEqual(await self.sup.call(names[0], "kept", None), 1, (others, needs))
            for name in names:
                self.sup.let_go(name, "disable")

    async def test_six_that_take_all_they_can_get_at_once_stay_below_the_end_of_the_service(self):
        names = ["a", "b", "c", "d", "e", "f"]
        for name in names:
            self.old(name, ECHO)
        await self.ready(*names)
        starts = {name: self.worker(name).os_pid for name in names}
        shares, running = self.sup.memory.shares, self.sup._running()

        def held():
            return fy_backend_memory.FRAMEY_MB + sum(shares._used(running).values())

        # A call that is open while the others take theirs: their part grows once it has ended.
        waits = asyncio.ensure_future(self.sup.call("a", "sleep", 1))
        await asyncio.gather(*(self.sup.call(name, "hoard", None) for name in names))
        await waits
        await self.until(lambda: held() > 125, 15)  # they did take what there was
        await asyncio.sleep(2)
        self.assertLess(held(), 145.5)
        self.assertEqual({name: self.worker(name).os_pid for name in names}, starts)
        shows = shares._shows(running)
        free = sum(shares.bound[w.pid] - shows[w.pid] for w in running)
        promised = fy_backend_memory.ALMOST_MB - fy_backend_memory.UNUSED_MB * len(names)
        self.assertAlmostEqual(held() + free, promised, delta=2, msg="all there is was promised, and only once")

    async def full(self, kind):
        """Six that fill all they may with small things. How much all hold, and after memory was shared 20 times more."""
        names = ["a", "b", "c", "d", "e", "f"]
        for name in names:
            self.old(name, ECHO)
        await self.ready(*names)
        shares, running = self.sup.memory.shares, self.sup._running()

        def held():
            return fy_backend_memory.FRAMEY_MB + sum(shares._used(running).values())

        async def settled():
            before = 0
            while held() - before > 0.2:
                before = held()
                await asyncio.sleep(1)
            return held()

        await asyncio.gather(*(self.sup.call(name, "fill", kind) for name in names))
        await self.until(lambda: held() > 130, 20)
        first = await settled()
        for _ in range(3):
            shares.share(running)  # what counted twice while they grew is handed out now, once
            first = await settled()
        for _ in range(20):
            shares.share(running)
            await asyncio.sleep(0.1)
        return first, await settled()

    async def test_memory_that_one_has_fetched_and_not_used_yet_is_not_promised_to_others(self):
        names = ["a", "b", "c", "d", "e", "f"]
        for name in names:
            self.old(name, ECHO)
        await self.ready(*names)
        shares, running = self.sup.memory.shares, self.sup._running()

        def held():
            return fy_backend_memory.FRAMEY_MB + sum(shares._used(running).values())

        await asyncio.gather(*(self.sup.call(name, "fetch", 1) for name in names))
        shares.share(running)
        await asyncio.gather(*(self.sup.call(name, "hoard", None) for name in names))
        await self.until(lambda: held() > 125, 15)
        await asyncio.sleep(1)
        for name in names:
            await self.sup.call(name, "use", None)
        await asyncio.sleep(2)
        promised = fy_backend_memory.ALMOST_MB - fy_backend_memory.UNUSED_MB * len(names)
        self.assertLess(held(), promised + 1.5)
        shows = shares._shows(running)
        free = sum(shares.bound[w.pid] - shows[w.pid] for w in running)
        self.assertAlmostEqual(held() + free, promised, delta=2, msg="once it is used, nothing stays back")

    async def test_six_that_are_full_get_nothing_more_however_often_memory_is_shared(self):
        """What a plugin shows contains its stack, and Linux's limit does not, so each sharing gave that much again."""
        first, last = await self.full("text")
        self.assertLess(last - first, 0.5)
        self.assertLess(last, 145.5)

    async def test_six_full_of_many_small_objects_get_nothing_more_either(self):
        first, last = await self.full("objects")
        self.assertLess(last - first, 0.5)
        self.assertLess(last, 145.5)

    async def test_none_inherits_a_free_piece_that_its_size_already_contains(self):
        """On this processor the C library keeps up to 2 MB free, by chance. All of them could fill the same piece."""
        self.old("a", ECHO)
        self.assertLess(await self.sup.call("a", "free end", None), 0.3)

    async def test_at_its_limit_one_gets_nothing_that_its_size_does_not_show(self):
        """Linux limits the size. The C library kept a free MB at the end of its store, which each of them got on top."""
        names = ["a", "b", "c", "d"]
        for name in names:
            self.old(name, ECHO)
        await self.ready(*names)
        shares = self.sup.memory.shares
        got = {}
        with unittest.mock.patch.multiple(shares, share=lambda *_: None, lend=lambda *_: None, look=lambda *_: None):
            for name, left in zip(names, (0.1, 0.3, 0.5, 0.7)):
                number = self.worker(name).os_pid
                shares.limit(number, int((shares._data(number) + left) * (1 << 20)))
                got[left] = await self.sup.call(name, "try to keep", 1)
        self.assertEqual(got, dict.fromkeys(got, 0))

    async def test_one_that_ends_during_a_call_leaves_the_memory_of_the_others_in_order(self):
        """It has no process until it is started again, and calls go on meanwhile."""
        names = ["a", "b", "c", "d"]
        for name in names:
            self.old(name, ECHO)
        await self.ready(*names)
        calls = [self.sup.call("a", "sleep", 0.02 * n) for n in range(40)]
        found = await asyncio.gather(self.sup.call("b", "exit", 0), *calls, return_exceptions=True)
        self.assertIsInstance(found[0], BackendError)
        self.assertIsNotNone(self.sup.memory.shares)
        await self.ready(*names)
        await asyncio.gather(*(self.sup.call(name, "hoard", None) for name in names))
        await asyncio.sleep(2)
        held = sum(self.sup.memory.shares._used(self.sup._running()).values())
        self.assertLess(held + fy_backend_memory.FRAMEY_MB, 145.5)

    async def test_nobody_looks_while_only_one_runs(self):
        self.old("a", ECHO)
        await self.ready("a")
        self.assertIsNone(self.sup.old.watching)
        self.old("b", ECHO)
        await self.ready("b")
        await self.until(lambda: self.sup.old.watching, 5)
        self.sup.let_go("a", "disable")
        await self.until(lambda: self.sup.old.watching is None, 10)

    async def crowded(self):
        """Six run and use all but 1 MB of the budget, as measured with the six real ones and every page open."""
        names = ["old%d" % n for n in range(6)]
        for name in names:
            self.old(name, ECHO)
        await self.ready(*names)
        held = sum(self.sup.status()[name]["rss_kb"] for name in names) / 1024
        most = unittest.mock.patch.object(fy_backend_memory, "FRAMEY_MB", fy_backend_memory.SERVICE_MB - held - 1)
        most.start()
        self.addCleanup(most.stop)
        self.log = []
        self.host.log = lambda *said: self.log.append(" ".join(map(str, said)))
        self.sup.memory.log = self.host.log
        self.sup.memory.share(self.sup._running())
        return names

    async def test_framey_can_give_one_that_runs_as_much_room_as_1_0_did(self):
        """Its top limit is not lowered, because nobody could raise that again."""
        self.old("a", ECHO)
        await self.ready("a")
        w = self.worker("a")
        soft, hard = resource.prlimit(w.os_pid, resource.RLIMIT_DATA)
        self.assertEqual(hard, resource.RLIM_INFINITY)
        self.assertLess(soft, 200 << 20, "what it has now is still a share")

    async def test_a_call_that_needs_too_much_fails_alone_and_the_plugin_lives(self):
        names = await self.crowded()
        numbers = {name: self.worker(name).os_pid for name in names}
        for _ in range(7):  # more often than a plugin of today may run out
            with self.assertRaisesRegex(BackendError, "memory") as failed:
                await self.sup.call("old0", "keep", 80)
            self.assertEqual(failed.exception.code, "memory")
            self.assertEqual(await self.sup.call("old0", "echo", None), 1)
        await asyncio.sleep(1.5)
        self.assertEqual({name: self.worker(name).os_pid for name in names}, numbers)
        self.assertEqual(len([line for line in self.log if "old0" in line and "memory" in line]), 7, self.log)

    async def test_one_whose_own_job_ran_out_comes_back_at_once_beside_five_others(self):
        await self.crowded()
        first, seen = self.worker("old0").os_pid, []
        mark = self.host.mark
        self.host.mark = lambda pid, what, msg, stage=None: (seen.append(str(msg)), mark(pid, what, msg, stage))
        await self.sup.call("old0", "alone", 80)
        await self.until(lambda: self.worker("old0").os_pid not in (None, first) and self.state("old0") == "ready", 8)
        self.assertTrue(any("old0" in line and "memory" in line for line in self.log), self.log)
        self.assertTrue(any("ran out of memory" in msg for msg in seen), seen)
        await self.until(lambda: not self.host.FAILS, 5)

    async def test_one_that_runs_out_again_and_again_is_always_started_again_after_a_longer_pause(self):
        self.old("a", """
            import asyncio, pathlib
            starts = pathlib.Path(__file__).with_name("starts")
            async def job():
                with open(starts, "a") as f:
                    f.write("x")
                bytearray(200 << 20)
            task = asyncio.get_running_loop().create_task(job())
            async def call(method, arg):
                return 1
            """)
        starts = self.root / "plugins" / "a" / "starts"
        pauses = unittest.mock.patch.object(fy_old_backends, "PAUSES", (0, 0.1, 0.2, 0.3))
        pauses.start()
        self.addCleanup(pauses.stop)
        await self.until(lambda: len(self.read(starts)) > 9, 60)  # today's rules give up after 5 and 3
        self.assertNotEqual(self.state("a"), "failed")

    async def test_nothing_passes_over_the_pause_of_one_that_runs_out_again_and_again(self):
        self.old("a", """
            import asyncio, pathlib, time
            starts = pathlib.Path(__file__).with_name("starts")
            with open(starts, "a") as f:
                f.write("%f " % time.monotonic())
            async def job():
                bytearray(200 << 20)
            task = asyncio.get_running_loop().create_task(job())
            async def call(method, arg):
                return 1
            """)
        starts = self.root / "plugins" / "a" / "starts"
        with unittest.mock.patch.object(fy_old_backends, "PAUSES", (0, 2, 2, 2)):
            await self.until(lambda: len(self.read(starts).split()) > 4, 40)
        at = [float(x) for x in self.read(starts).split()]
        between = [later - one for one, later in zip(at, at[1:])]
        self.assertGreater(min(between[1:]), 1.9, between)

    async def test_a_job_of_its_own_that_runs_out_of_memory_does_not_end_in_silence(self):
        self.old("a", ECHO)
        await self.ready("a")
        first = self.worker("a").os_pid
        self.assertEqual(await self.sup.call("a", "caught", 200), "caught")
        await asyncio.sleep(1.5)
        self.assertEqual(self.worker("a").os_pid, first, "what it takes care of itself is left alone")
        for _ in range(8):  # it never fits: it is started again a few times, then its card says why
            if self.host.FAILS:
                break
            now = self.worker("a").os_pid
            await self.sup.call("a", "alone", 200)
            await self.until(lambda: self.host.FAILS or self.state("a") == "ready" and self.worker("a").os_pid != now, 40)
        self.assertIn("memory", self.host.FAILS["a"]["msg"])

    async def test_numbers_that_json_has_not_arrive_as_1_0_wrote_them(self):
        self.old("a", ECHO)
        await self.ready("a")
        parts = []

        async def take(text):
            parts.append(text)

        await self.sup.call("a", "odd", None, take)
        self.assertIn('"n":[NaN,-Infinity,Infinity,1.5]', "".join(parts))

    async def test_two_long_answers_at_once_do_not_mix(self):
        self.old("a", ECHO)
        await self.ready("a")
        found = await asyncio.gather(*(self.long_answer("a", "size", n << 20) for n in (1, 2, 3)))
        self.assertEqual([len(answer) >> 20 for answer, _ in found], [1, 2, 3])

    async def test_a_long_answer_nobody_takes_is_refused_and_the_next_call_works(self):
        self.old("a", ECHO)
        await self.ready("a")

        async def gone(text):
            raise ConnectionError("the page is gone")

        for taker in (None, gone):
            with self.assertRaisesRegex(BackendError, "nobody takes"):
                await self.sup.call("a", "size", 2 << 20, taker)
        self.assertEqual(len((await self.long_answer("a", "size", 2 << 20))[0]), 2 << 20)

    async def test_it_keeps_the_groups_of_the_person(self):
        self.old("a", ECHO)
        await self.ready("a")
        self.assertEqual(await self.sup.call("a", "groups", None), [sorted(os.getgroups()), os.getgid()])

    async def test_it_sees_the_environment_that_framey_has(self):
        with unittest.mock.patch.dict(os.environ, {"FRAMEY_MADE_UP": "yes"}):
            self.old("a", ECHO)
            await self.ready("a")
        self.assertEqual(await self.sup.call("a", "env", "FRAMEY_MADE_UP"), "yes")
        self.assertEqual(await self.sup.call("a", "env", "FRAMEY_PLUGIN"), "a")

    async def test_it_does_not_see_what_framey_tells_the_c_library(self):
        for number, had in enumerate((None, "glibc.malloc.top_pad=65536")):
            with unittest.mock.patch.dict(os.environ, {"GLIBC_TUNABLES": had} if had else {}):
                self.sup.old.shared.end()
                name = "p%d" % number
                self.old(name, ECHO)
                self.assertEqual(await self.sup.call(name, "env", "GLIBC_TUNABLES"), had)
                self.assertLess(await self.sup.call(name, "free end", None), 0.3)

    async def test_turned_off_it_tidies_up_and_framey_does_not_wait_for_that(self):
        folder = self.old("lamp", LAMP)
        await self.ready("lamp")
        number = self.worker("lamp").os_pid
        began = time.monotonic()
        self.assertTrue(self.sup.let_go("lamp", "disable"))
        self.assertLess(time.monotonic() - began, 0.2)
        await self.until(lambda: self.read(folder / "lamp") == "dark lit ", 6)
        await self.until(lambda: not alive(number), 6)
        self.assertNotIn("lamp", self.sup.status())

    async def test_off_and_on_again_at_once_ends_dark(self):
        folder = self.old("lamp", LAMP)
        await self.ready("lamp")
        self.sup.let_go("lamp", "disable")
        self.old("lamp", LAMP)
        await self.ready("lamp")
        self.assertEqual(self.read(folder / "lamp"), "dark lit dark ")

    async def test_an_update_shows_it_a_new_module_and_not_an_empty_place(self):
        folder = self.old("lamp", LAMP)
        await self.ready("lamp")
        await self.sup.stop("lamp", "update")
        self.assertEqual(self.read(folder / "lamp"), "dark replaced ")

    async def test_one_that_never_ends_its_work_is_ended_after_the_farewell(self):
        self.old("meter", COUNTS)
        await self.ready("meter")
        number = self.worker("meter").os_pid
        self.sup.let_go("meter", "disable")
        await asyncio.sleep(1)
        self.assertTrue(alive(number), "it has its time")
        await self.until(lambda: not alive(number), 10)

    async def test_when_framey_ends_all_of_them_end_with_it(self):
        self.old("a", ECHO)
        self.old("meter", COUNTS)
        await self.ready("a", "meter")
        numbers = [self.worker(p).os_pid for p in ("a", "meter")] + [self.sup.old.shared.program.pid]
        began = time.monotonic()
        await self.sup.shutdown(2.0)
        self.assertLess(time.monotonic() - began, 2)
        await self.until(lambda: not any(map(alive, numbers)), 3)

    async def test_a_mistake_while_loading_is_told_and_the_next_one_still_starts(self):
        self.old("broken", "import nothing_like_this")
        self.old("a", ECHO)
        await self.ready("a")
        self.assertEqual(self.state("broken"), "failed")
        self.assertIn("nothing_like_this", self.host.FAILS["broken"]["msg"])

    async def test_without_room_it_waits_says_so_and_starts_once_there_is_room(self):
        self.declared_sizes_only()
        names = ["old%d" % n for n in range(7)]
        for name in names:
            self.old(name, ECHO)
        await self.until(lambda: self.host.FAILS, 40)
        (late,) = self.host.FAILS
        self.assertIn("starts by itself", self.host.FAILS[late]["msg"])
        running = [n for n in names if n != late]
        await self.ready(*running)  # On a busy computer the last of them may still be loading.
        first = {n: self.worker(n).os_pid for n in running}
        self.sup.let_go(running[0], "disable")
        await self.ready(late)
        # The card is cleared a moment after the start.
        await self.until(lambda: not self.host.FAILS)
        for n in running[1:]:
            self.assertEqual((self.state(n), self.worker(n).os_pid), ("ready", first[n]), "none was stopped for it")

    async def test_nobody_rests_one_of_them_for_another_plugin(self):
        self.opened_minutes_apart()
        self.host.prefs["workers_max"] = 1
        self.old("a", ECHO)
        await self.ready("a")
        first = self.worker("a").os_pid
        self.reg("b", "ok")
        self.reg("c", "ok")
        await self.sup.call("b", "echo", 1)
        await self.sup.call("c", "echo", 1)
        self.assertEqual(self.worker("a").os_pid, first)

    async def test_what_a_later_guide_promises_works_too(self):
        folder = self.old(
            "unsaid",
            """
            import pathlib, framey_api
            HERE = pathlib.Path(__file__).parent
            def startup(ctx):
                (HERE / "began").write_text(ctx.plugin)
            def unload(reason):
                (HERE / "ended").write_text(reason)
            async def call(method, arg):
                return framey_api is not None
            """,
        )
        self.assertTrue(await self.sup.call("unsaid", "x", None))
        self.assertEqual(self.read(folder / "began"), "unsaid")
        await self.sup.stop("unsaid", "disable")
        self.assertEqual(self.read(folder / "ended"), "disable")

    async def test_a_function_that_only_happens_to_have_a_name_of_the_later_guide_is_left_alone(self):
        folder = self.old(
            "names",
            """
            import pathlib
            HERE = pathlib.Path(__file__).parent
            def startup(speed=1):
                (HERE / "began").write_text("")
            def unload():
                (HERE / "ended").write_text("")
            async def call(method, arg):
                return 1
            """,
        )
        await self.ready("names")
        await self.sup.stop("names", "disable")
        self.assertFalse((folder / "began").exists() or (folder / "ended").exists())

    async def test_without_this_part_it_runs_by_todays_rules(self):
        self.sup.old = None
        self.old("a", ECHO)
        self.assertEqual(await self.sup.call("a", "most", None), 1)
        self.assertEqual(self.worker("a").lim["timeout"], 10)


if __name__ == "__main__":
    unittest.main()
