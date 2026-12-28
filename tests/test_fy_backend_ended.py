"""What a plugin leaves behind when it ends: its log, its temporary files, its memory need, a second copy."""

import asyncio
import os
import unittest

from supervisor_fixture import LINUX, SupCase
from test_fy_backend_room import Shares
from fy_supervisor import BackendError

PLUGIN = """import os, pathlib, sys, tempfile, time
import framey_api as fy
HERE = pathlib.Path(__file__).parent
def note(text):
    with open(HERE / "notes", "a") as f:
        f.write(text + "\\n")
note("start %d" % os.getpid())
kept = None
if (HERE / "main-fails").exists():
    (HERE / "main-fails").unlink()
    kept = MemoryError()

def call(method, arg):
    if kept is not None:
        raise kept
    if method == "file":
        fd, path = tempfile.mkstemp()
        os.close(fd)
        return path
    if method == "exit":
        sys.stderr.write(arg["say"])
        sys.stderr.flush()
        os._exit(arg["code"])
    return method

def unload(reason):
    time.sleep(float((HERE / "linger").read_text()))
    note("end %d" % os.getpid())

def uninstall(purge):
    for _ in range(30):
        sys.stderr.write("x" * 99999 + "\\n")
    sys.stderr.flush()
"""


@LINUX
class EndedTests(SupCase):
    def plugin(self, pid, linger=0.0, **backend):
        d, m = self.reg(pid, "ok", **backend)
        (d / "backend.py").write_text(PLUGIN)
        (d / "linger").write_text(str(linger))
        return d, m

    def sharing(self):
        shares = self.sup.memory.shares = Shares()
        shares.asked = 0
        answer = shares.ran_out

        def ran_out(w, text):
            shares.asked += 1
            return answer(w, text)

        shares.ran_out = ran_out
        return shares

    def state_dir(self, pid):
        return self.host.HOME / ".local" / "state" / "framey" / pid

    async def refused(self, pid, method, arg=None):
        with self.assertRaises(BackendError) as failed:
            await self.sup.call(pid, method, arg)
        return failed.exception

    async def test_one_failure_counts_once_and_the_plugin_starts_again_by_itself(self):
        shares = self.sharing()
        d, _ = self.plugin("a")
        self.plugin("b")
        await self.sup.call("b", "x", None)
        (d / "main-fails").touch()
        self.assertEqual((await self.refused("a", "x")).message, "words about memory")
        await self.until(lambda: (d / "notes").read_text().count("start") == 2)
        for _ in range(3):
            self.assertEqual(await self.sup.call("a", "x", None), "x")
        self.assertEqual((shares.asked, self.state("b")), (1, "ready"))

    async def test_the_same_failure_told_again_is_not_a_new_one(self):
        shares = self.sharing()
        d, _ = self.plugin("a", concurrency=4)
        (d / "main-fails").touch()
        answers = await asyncio.gather(
            *(self.sup.call("a", "x", None) for _ in range(4)), return_exceptions=True
        )
        self.assertEqual({getattr(e, "message", e) for e in answers}, {"words about memory"})
        self.assertEqual(shares.asked, 1)

    async def test_a_plugin_that_ran_out_for_good_gets_a_fresh_process_for_the_next_call(self):
        self.declared_sizes_only()
        d, _ = self.plugin("a")
        (d / "main-fails").touch()
        self.assertRegex((await self.refused("a", "x")).message, "needs more memory than the 32 MB")
        self.assertEqual(await self.sup.call("a", "x", None), "x")
        self.assertEqual((d / "notes").read_text().count("start"), 2)

    async def test_a_death_for_lack_of_memory_gets_more_and_is_no_crash(self):
        self.sharing()
        self.plugin("a")
        for say, code in (
            ("", 4),
            ("memory allocation of 4096 bytes failed\n", 134),
            ("std::bad_alloc\n", 1),
        ):
            with self.subTest(say=say, code=code):
                error = await self.refused("a", "exit", {"say": say, "code": code})
                self.assertEqual((error.code, error.message), ("memory", "words about memory"))
                self.assertEqual(await self.sup.call("a", "x", None), "x")
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)

    async def test_a_plugin_that_just_crashes_is_not_given_more(self):
        shares = self.sharing()
        self.plugin("a")
        self.assertEqual(
            (await self.refused("a", "exit", {"say": "oh no\n", "code": 1})).code, "exit"
        )
        self.assertEqual((shares.asked, self.sup.status()["a"]["crashes"]), (0, 1))

    async def test_a_plugin_that_keeps_running_out_is_stopped_in_the_end(self):
        shares = self.sharing()
        self.plugin("a")
        told = []
        while self.state("a") != "failed" and len(told) < 12:
            told.append((await self.refused("a", "exit", {"say": "", "code": 4})).message)
            self.worker("a").crashes = type(self.worker("a").crashes)(
                at - 60 for at in self.worker("a").crashes
            )  # no waiting between crashes here
        self.assertEqual(shares.asked, 5)
        self.assertEqual(self.state("a"), "failed")
        self.assertRegex(told[-1], "ran out of memory 5 times")

    async def test_temporary_files_are_on_disk_in_the_plugins_own_folder_and_go_with_it(self):
        self.plugin("a")
        path = await self.sup.call("a", "file", None)
        self.assertTrue(path.startswith(str(self.state_dir("a")) + os.sep), path)
        self.assertTrue(os.path.exists(path))
        await self.sup.stop("a")
        self.assertFalse(os.path.exists(path))
        path = await self.sup.call("a", "file", None)
        await self.refused("a", "exit", {"say": "", "code": 1})
        self.assertFalse(os.path.exists(path))

    async def test_temporary_files_left_by_an_ended_framey_go_at_the_next_start(self):
        left = self.state_dir("a") / "tmp" / "sub"
        left.mkdir(parents=True)
        (left / "old").touch()
        self.plugin("a")
        await self.sup.call("a", "x", None)
        self.assertFalse(left.exists())

    async def test_read_only_folders_a_plugin_unpacked_go_too(self):
        self.plugin("a")
        path = await self.sup.call("a", "file", None)
        inner = os.path.join(os.path.dirname(path), "unpacked", "inner")
        os.makedirs(inner)
        open(os.path.join(inner, "f"), "w").close()
        os.chmod(inner, 0o555)
        os.chmod(os.path.dirname(inner), 0o555)
        await self.sup.stop("a")
        self.assertFalse((self.state_dir("a") / "tmp").exists())

    async def test_clearing_does_not_follow_a_link_out_of_the_folder(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep").touch()
        self.plugin("a")
        path = await self.sup.call("a", "file", None)
        os.symlink(outside, os.path.join(os.path.dirname(path), "link"))
        await self.sup.stop("a")
        self.assertTrue((outside / "keep").exists())
        self.state_dir("a").joinpath("tmp").symlink_to(outside)
        await self.sup.call("a", "x", None)
        self.assertTrue((outside / "keep").exists())

    async def test_no_log_comes_back_after_remove_and_delete(self):
        self.plugin("a")
        await self.sup.call("a", "x", None)

        def purge(pid):
            import shutil

            shutil.rmtree(self.state_dir(pid))
            return {"failed": []}

        self.host.purge = purge
        out = await self.sup.uninstall("a", purge=True)
        self.assertEqual((out["hook"], out["purged"]), ("ran", True))
        self.assertFalse(self.state_dir("a").exists())
        await asyncio.sleep(3.5)
        self.assertFalse(self.state_dir("a").exists())

    async def test_the_last_words_of_a_noisy_plugin_are_kept(self):
        self.plugin("a")
        await self.refused("a", "exit", {"say": "x" * 700000 + "\nlast words\n", "code": 1})
        log = (self.state_dir("a") / "worker.err").read_text()
        self.assertTrue(log.endswith("last words\n"))
        self.assertLess(len(log), 70000)

    async def test_a_plugin_never_runs_twice(self):
        d, m = self.plugin("a", linger=0.8)
        await self.sup.call("a", "x", None)
        for _ in range(2):
            self.sup.forget("a")
            self.sup.register("a", d, m)
            self.assertEqual(await self.sup.call("a", "x", None), "x")
        notes = [line.split() for line in (d / "notes").read_text().splitlines()]
        self.assertEqual([word for word, _ in notes], ["start", "end", "start", "end", "start"])
        self.assertEqual((notes[0][1], notes[2][1]), (notes[1][1], notes[3][1]))

    async def test_programs_a_plugin_starts_go_before_framey_when_memory_runs_out(self):
        d, _ = self.plugin("a")
        (d / "backend.py").write_text(
            "import subprocess\ndef call(method, arg):\n"
            "    return subprocess.run(['cat', '/proc/self/oom_score_adj'], capture_output=True, text=True).stdout\n"
        )
        with open("/proc/self/oom_score_adj") as f:
            own = int(f.read())
        self.assertEqual(int(await self.sup.call("a", "x", None)), min(1000, own + 500))


if __name__ == "__main__":
    unittest.main()
