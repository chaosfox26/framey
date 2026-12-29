"""Programs that a plugin starts: they have no memory limit of the plugin's, which itself keeps its own."""

import asyncio
import resource
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import fy_worker
from supervisor_fixture import LINUX, SupCase, harness
from fy_supervisor import BackendError

STARTS = """
import asyncio, multiprocessing, os, resource, subprocess, sys, threading
SAY = "import resource; print(resource.getrlimit(resource.RLIMIT_DATA)[0])"
TAKE = "kept = [b'x' * (1 << 20) for _ in range(100)]; print(len(kept))"

def by_fork():
    read, write = os.pipe()
    child = os.fork()
    if not child:
        os.write(write, b"%d" % resource.getrlimit(resource.RLIMIT_DATA)[0])
        os._exit(0)
    os.waitpid(child, 0)
    return os.read(read, 99)

def by_multiprocessing():
    import multiprocessing.util
    read, write = os.pipe()
    code = SAY.replace("print(", "import os; os.write(%d, b'%%d' %% " % write)
    child = multiprocessing.util.spawnv_passfds(os.fsencode(sys.executable), [sys.executable, "-c", code], (write,))
    os.waitpid(child, 0)
    return os.read(read, 99)

def by_file(start):
    path = os.path.join(os.environ["TMPDIR"], "said-" + str(threading.get_ident()))
    start([sys.executable, "-c", SAY.replace("print(", "open(%r, 'w').write(str(" % path) + ")"])
    with open(path) as file:
        return file.read()

def spawn(argv):
    os.waitpid(os.posix_spawn(argv[0], argv, os.environ), 0)

async def by_asyncio(code):
    p = await asyncio.create_subprocess_exec(sys.executable, "-c", code, stdout=subprocess.PIPE)
    return (await p.communicate())[0]

async def call(method, arg):
    if method == "own":
        return resource.getrlimit(resource.RLIMIT_DATA)[0]
    if method == "take":
        return len([b"x" * (1 << 20) for _ in range(arg)])
    if method == "program_takes":
        return int(await by_asyncio(TAKE))
    if method == "many":
        await asyncio.gather(*(asyncio.to_thread(subprocess.run, [sys.executable, "-c", ""]) for _ in range(arg)))
        return True
    if method == "meanwhile":
        waits = asyncio.create_task(asyncio.to_thread(os.system, "sleep 1"))
        await asyncio.sleep(0.5)
        found = resource.getrlimit(resource.RLIMIT_DATA)[0]
        await waits
        return found
    if method == "statuses":
        return [os.system(line) for line in ("exit 3", "kill -9 $$", "true", "no-such-program 2>&-")]
    if method == "wrong":
        try:
            subprocess.Popen(["/no/such/program"])
        except FileNotFoundError:
            return True
    run = [sys.executable, "-c", SAY]
    return {
        "run": int(subprocess.run(run, capture_output=True).stdout),
        "before exec": int(subprocess.run(run, capture_output=True, preexec_fn=lambda: None).stdout),
        "asyncio": int(await by_asyncio(SAY)),
        "popen": int(os.popen('"%s" -c "%s"' % (sys.executable, SAY)).read()),
        "system": int(by_file(lambda argv: os.system("'%s' -c \\"%s\\"" % (argv[0], argv[2])))),
        "posix_spawn": int(by_file(spawn)),
        "fork": int(by_fork()),
        "multiprocessing": int(by_multiprocessing()),
    }
"""


class WhoGoesFirst(unittest.TestCase):
    def test_a_program_is_ended_before_any_plugin(self):
        """The sealed room has the highest score everywhere, so a made-up file stands in for Linux's."""
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(fy_worker, "OOM_SCORE", folder + "/score"):
            score = Path(folder, "score")
            score.write_text("700")
            starting = fy_worker.Unlimited()
            with starting:
                self.assertEqual(score.read_text(), "1000")
                with starting:
                    pass
                self.assertEqual(score.read_text(), "1000", "another one still starts")
            self.assertEqual(int(score.read_text()[:3]), 700)
            score.unlink()
            with starting:  # Where there is no such score, programs start all the same.
                pass


@LINUX
class ProgramsOfPlugins(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        folder, meta = harness.make_plugin(self.root, "a", "ok")
        (folder / "backend.py").write_text(STARTS)
        self.sup.register("a", folder, meta)

    async def ask(self, method, arg=None):
        return await self.sup.call("a", method, arg)

    async def test_no_way_to_start_one_passes_the_limit_on(self):
        own = await self.ask("own")
        self.assertLess(own, 200 << 20)
        found = await self.ask("programs")
        self.assertEqual({way: most for way, most in found.items() if most != resource.RLIM_INFINITY}, {})
        self.assertEqual(await self.ask("own"), own, "the plugin's own limit is back")

    async def test_the_plugins_own_limit_rests_only_while_a_command_starts(self):
        """`os.system` comes back when its command has ended, which can take minutes."""
        own = await self.ask("own")
        self.assertEqual(await self.ask("meanwhile"), own)
        self.assertEqual(await self.ask("statuses"), [3 << 8, 9, 0, 127 << 8], "as os.system says it")

    async def test_a_program_may_take_what_the_plugin_itself_may_not(self):
        self.assertEqual(await self.ask("program_takes"), 100)
        with self.assertRaisesRegex(BackendError, "memory"):
            await self.ask("take", 100)

    async def test_the_limit_is_back_after_many_at_once_and_after_one_that_could_not_start(self):
        own = await self.ask("own")
        self.assertTrue(await self.ask("many", 12))
        self.assertTrue(await self.ask("wrong"))
        self.assertEqual(await self.ask("own"), own)

    async def test_a_limit_framey_sets_meanwhile_stays(self):
        os_pid = self.sup.status()["a"]["os_pid"] if await self.ask("own") else None
        many = asyncio.create_task(self.ask("many", 30))
        size = 150 << 20
        for _ in range(50):
            size += 4096
            most = resource.prlimit(os_pid, resource.RLIMIT_DATA)[1]
            resource.prlimit(os_pid, resource.RLIMIT_DATA, (size, most))
            await asyncio.sleep(0.01)
        await many
        self.assertEqual(await self.ask("own"), size)


if __name__ == "__main__":
    unittest.main()
