"""The checks themselves: a test that hangs, strays or leaves things behind must fail."""

import contextlib
import dataclasses
import io
import os
import pathlib
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import baseline
import check
import check_runner
import discover
import outside
import resting
from programs import running, soon


class Temporary(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)

    def write(self, name, text):
        path = self.folder / name
        path.write_text(textwrap.dedent(text))
        return path

    def run_command(self, *command):
        return subprocess.run(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )


class JavaScriptGuard(Temporary):
    def result(self, text):
        path = self.write("sample.test.js", text)
        return self.run_command("node", "--require", str(ROOT / "tests/js/guard.js"), str(path))

    def loop(self, body):
        return self.result(
            """
            (async () => {
                console.log("ok   first");
                %s
                console.log("2 passed, 0 failed, 2 total");
                process.exit(0);
            })();
        """
            % body
        )

    def test_a_finished_file_passes(self):
        self.assertEqual(self.loop("").returncode, 0)

    def test_a_hanging_test_fails(self):
        run = self.loop("await new Promise(() => {});")
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn("without saying that its tests passed", run.stdout)

    def test_a_file_that_ran_nothing_fails(self):
        for text in ("", "console.log('0 passed, 0 failed, 0 total')", "require('node:test')"):
            with self.subTest(text=text):
                self.assertEqual(self.result(text).returncode, 1)

    def test_a_reported_failure_or_a_first_part_is_not_a_finish(self):
        lines = ("1 passed, 1 failed, 2 total", "1/2 passed", "3/3 of the first part")
        for line in (*lines, "3/3 passed so far", "3 passed, 0 failed in the first part"):
            with self.subTest(line=line):
                self.assertEqual(self.result("console.log(%r)" % line).returncode, 1)

    def test_every_way_our_files_say_that_they_finished_counts(self):
        for line in (
            "12 passed, 0 failed",
            "12 passed, 0 failed, 12 total",
            "12/12 passed",
            "12/12 e2e loader expression checks",
            "12/12 frontend core parity integration tests passed",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.result("console.log(%r)" % line).returncode, 0)

    def test_a_failing_test_marked_as_still_to_do_fails(self):
        run = self.result("""
            const test = require("node:test");
            test("works", () => {});
            test("later", { todo: true }, () => { throw new Error("no"); });
        """)
        self.assertEqual(run.returncode, 1, run.stdout)

    def test_node_test_files_pass_and_fail_as_usual(self):
        self.assertEqual(self.result("require('node:test')('a', () => {})").returncode, 0)
        failing = "require('node:test')('a', () => { throw new Error('no'); })"
        self.assertEqual(self.result(failing).returncode, 1)

    def test_contacting_steam_or_another_computer_fails_even_when_caught(self):
        for url in ("http://127.0.0.1:8080/json", "http://192.0.2.1/", "http://fixture.invalid/"):
            with self.subTest(url=url):
                run = self.loop("await fetch('%s').catch(() => {});" % url)
                self.assertEqual(run.returncode, 1, run.stdout)
                self.assertIn("tried to contact", run.stdout)

    def test_a_local_server_may_be_used(self):
        run = self.loop("""
            const server = require("http").createServer((_, reply) => reply.end("hi"));
            await new Promise(ready => server.listen(0, "127.0.0.1", ready));
            await (await fetch("http://127.0.0.1:" + server.address().port)).text();
        """)
        self.assertEqual(run.returncode, 0, run.stdout)


class PythonGuard(Temporary):
    def result(self, body, before=""):
        path = self.write(
            "test_sample.py", "import os, pathlib, pwd, socket, subprocess, unittest\n"
        )
        with path.open("a") as file:
            file.write(before + "\nclass Sample(unittest.TestCase):\n    def test_it(self):\n")
            file.write(textwrap.indent(textwrap.dedent(body), " " * 8))
        return self.run_command(sys.executable, "-I", "tests/run.py", str(path))

    def refused(self, body, reason):
        # Framey catches most errors, so the refusal must count even when caught.
        body = "try:\n%s\nexcept Exception:\n    pass\n" % textwrap.indent(
            textwrap.dedent(body), "    "
        )
        run = self.result(body)
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn(reason, run.stdout)

    def test_ordinary_work_passes(self):
        run = self.result("""
            import tempfile
            with tempfile.TemporaryDirectory() as folder:
                pathlib.Path(folder, "a").write_text("a")
            with socket.create_server(("127.0.0.1", 0)) as server:
                socket.create_connection(server.getsockname()).close()
            subprocess.run(["true"], check=True)
        """)
        self.assertEqual(run.returncode, 0, run.stdout)

    def test_the_network_and_steam_are_refused(self):
        self.refused("socket.create_connection(('192.0.2.1', 9), 1)", "192.0.2.1")
        self.refused("socket.create_connection(('127.0.0.1', 8080), 1)", "Steam's debugger")
        self.refused("socket.getaddrinfo('fixture.invalid', 443)", "look up the network name")
        self.refused(
            "socket.socket(type=socket.SOCK_DGRAM).sendto(b'x', ('192.0.2.1', 9))",
            "contact 192.0.2.1",
        )

    def test_writing_outside_the_temporary_folder_is_refused(self):
        target = str(self.folder / "outside")
        self.refused("open(%r, 'w')" % target, "change " + target)
        self.refused("os.mkdir(%r)" % target, "change " + target)
        self.refused("open('left-in-the-repository', 'w')", "change ")
        self.assertFalse((ROOT / "left-in-the-repository").exists())
        self.assertFalse((self.folder / "outside").exists())

    def test_the_real_home_folder_is_refused_and_a_throwaway_one_is_used(self):
        self.refused(
            "os.listdir(os.path.join(pwd.getpwuid(os.getuid()).pw_dir, '.config'))", "real home"
        )
        run = self.result(
            "self.assertNotEqual(str(pathlib.Path.home()), pwd.getpwuid(os.getuid()).pw_dir)"
        )
        self.assertEqual(run.returncode, 0, run.stdout)

    def test_a_test_that_needs_a_home_makes_its_own(self):
        """The runner's home is as closed as a real one, as it is where only `unittest` is used."""
        self.refused("open(pathlib.Path.home() / '.config/framey/settings.json')", "needs its own")
        self.refused("(pathlib.Path.home() / 'left').mkdir()", "needs its own")
        run = self.result("""
            import tempfile
            from unittest import mock
            with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, HOME=folder):
                (pathlib.Path.home() / "a").write_text("a")
                self.assertEqual((pathlib.Path.home() / "a").read_text(), "a")
        """)
        self.assertEqual(run.returncode, 0, run.stdout)

    def test_what_another_program_leaves_in_the_lent_home_is_noticed(self):
        run = self.result("subprocess.run(['sh', '-c', 'echo a > ~/left'], check=True)")
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn("left in this one: left", run.stdout)

    def test_programs_that_change_the_system_are_refused(self):
        self.refused(
            "subprocess.run(['systemctl', '--user', 'status'])", "system program systemctl"
        )
        self.refused("subprocess.run(['sudo', '-n', 'true'])", "system program sudo")

    def test_a_bare_name_counts_by_where_it_is_found_and_not_by_the_folder_of_the_tests(self):
        """On GitHub a test's own systemctl was refused, and in a folder that may be written the real one was let through."""
        own = """
            import tempfile
            with tempfile.TemporaryDirectory() as folder:
                tool = pathlib.Path(folder, "systemctl")
                tool.write_text("#!/bin/sh\\nexit 0\\n")
                tool.chmod(0o755)
                self.addCleanup(os.chdir, os.getcwd())
                os.chdir("/")
                subprocess.run(["systemctl"], env={"PATH": folder}, check=True)
        """
        run = self.result(own)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.refused(
            """
            import tempfile
            self.addCleanup(os.chdir, os.getcwd())
            os.chdir(tempfile.mkdtemp())
            subprocess.run(["systemctl", "--version"])
            """,
            "system program systemctl",
        )
        # Without a PATH of its own the system looks in its usual folders, whatever the test's PATH says.
        self.refused(
            own.replace('env={"PATH": folder}', "env={}").replace(
                'os.chdir("/")', 'os.environ["PATH"] = folder'
            ),
            "system program systemctl",
        )

    def test_a_stand_in_after_which_the_real_program_would_start_is_refused(self):
        stand_in = """
            import shutil, tempfile
            from unittest import mock
            with tempfile.TemporaryDirectory() as folder:
                tool = pathlib.Path(folder, "systemctl")
                tool.write_text("#!/bin/sh\\nexit 0\\n")
                tool.chmod(0o755)
                %s
        """
        run = 'subprocess.run(["systemctl"], env={"PATH": folder + ":/usr/bin"})'
        in_it = "self.addCleanup(os.chdir, os.getcwd()); os.chdir('/usr/bin'); os.environ['PATH'] = folder; "
        for why, line in {
            "no first line": 'tool.write_text("exit 0"); ' + run,
            "an empty first line": 'tool.write_text("#!\\\\n"); ' + run,
            "a missing interpreter": 'tool.write_text("#!/nowhere/sh\\\\n"); ' + run,
            "a link": 'tool.unlink(); tool.symlink_to("/usr/bin/systemctl"); ' + run,
            "another which": 'os.environ["PATH"] = "/usr/bin"; mock.patch("shutil.which", lambda *a, **k: str(tool)).start(); '
            'self.addCleanup(mock.patch.stopall); subprocess.run(["systemctl"])',
            "posix_spawn": in_it + 'os.posix_spawn("systemctl", ["systemctl"], {})',
            "execv": in_it + 'os.execv("systemctl", ["systemctl"])',
        }.items():
            with self.subTest(why):
                self.refused(stand_in % line, "system program systemctl")

    def test_ending_the_program_early_is_not_a_pass(self):
        run = self.result("os._exit(0)")
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn("ended before its tests did", run.stdout)
        self.assertIn("test_it", run.stdout)

    def test_state_left_changed_for_later_tests_fails(self):
        run = self.result("pathlib.Path.home = classmethod(lambda cls: pathlib.Path('/'))")
        self.assertEqual(run.returncode, 1)
        self.assertIn("leave Path.home changed", run.stdout)

    def test_a_file_left_behind_fails_and_names_the_test(self):
        run = self.result("import tempfile; tempfile.mkdtemp(prefix='forgotten-')")
        self.assertEqual(run.returncode, 1)
        self.assertRegex(
            run.stdout, r"forgotten-\w+ was left behind by test_sample\.Sample\.test_it"
        )

    def test_straying_while_a_file_is_imported_fails(self):
        before = "try:\n    socket.getaddrinfo('fixture.invalid', 1)\nexcept Exception:\n    pass\n"
        run = self.result("pass", before)
        self.assertEqual(run.returncode, 1)
        self.assertIn("outside any single test", run.stdout)

    def test_naming_no_file_is_not_a_pass(self):
        run = self.run_command(sys.executable, "-I", "tests/run.py")
        self.assertEqual((run.returncode, run.stdout), (1, "Name the test files to run\n"))

    def test_a_file_without_tests_fails(self):
        path = self.write("test_empty.py", "")
        run = self.run_command(sys.executable, "-I", "tests/run.py", str(path))
        self.assertEqual(run.returncode, 1)

    def test_a_file_that_does_not_load_alone_is_named(self):
        """The second one works only after the first, which gives it the path it needs."""
        case = "import unittest\nclass Sample(unittest.TestCase):\n    def test_it(self):\n        pass\n"
        (self.folder / "parts").mkdir()
        self.write("parts/shared_part.py", "")
        path = "import sys\nsys.path.append(%r)\n" % str(self.folder / "parts")
        files = [
            str(self.write(name, text))
            for name, text in (
                ("test_a.py", path + "import shared_part\n" + case),
                ("test_b.py", "import shared_part\n" + case),
                ("test_c.py", "raise SystemExit(0)\n"),
                ("test_d.py", ""),
            )
        ]
        run = self.run_command(sys.executable, "-I", "tests/loads.py", *files)
        self.assertEqual(run.returncode, 1, run.stdout)
        said = run.stdout.strip().splitlines()
        self.assertIn("test_b.py does not load alone: ModuleNotFoundError", said[0])
        self.assertIn("test_c.py does not load alone", said[1])
        self.assertIn("test_d.py does not load alone: it holds no tests", said[2])
        self.assertEqual(said[3:], ["1 of 4 Python test files load alone"])
        self.assertEqual(
            self.run_command(sys.executable, "-I", "tests/loads.py", files[0]).returncode, 0
        )


class Runner(Temporary):
    def problems(self, script, limit=30, **options):
        job = check_runner.Job("group/sample", ("sh", "-c", script), limit, **options)
        (result,) = check_runner.run_jobs([job], ROOT, self.folder / "logs", 1)
        return result.problems

    def test_a_clean_command_passes_in_its_own_home(self):
        self.assertEqual(
            self.problems('test -z "$(ls -A "$HOME")" && test "$HOME" != "$TMPDIR"'), ()
        )

    def test_failure_timeout_and_leftovers_are_problems(self):
        self.assertEqual(self.problems("exit 3"), ("exit code 3",))
        self.assertEqual(self.problems("sleep 30", limit=1), ("still running after 1 seconds",))
        self.assertIn("left 1 files", self.problems('touch "$HOME/a"')[0])
        self.assertEqual(self.problems("sleep 30 & exit 0"), ("left a program running: sleep 30",))

    def test_a_program_that_a_test_starts_cannot_stray_either(self):
        self.assertIn(
            "ran the system program", self.problems("setsid systemctl --version; true")[0]
        )
        self.assertIn("left a program running", self.problems("setsid sleep 30 & exit 0")[0])
        self.assertNotEqual(self.problems("echo a > %s/stray.txt" % ROOT), ())

    def test_caches_and_untidy_tools_are_allowed(self):
        self.assertEqual(self.problems('touch "$XDG_CACHE_HOME/a"'), ())
        self.assertEqual(self.problems('touch "$HOME/a"', tidy=False), ())

    def test_results_can_be_kept_in_a_folder_named_for_it(self):
        results = self.folder / "results"
        self.assertEqual(self.problems("touch %s/a" % results, writable=(str(results),)), ())
        self.assertTrue((results / "a").exists())


class Stopping(Temporary):
    def start(self, starting=False):
        """The real check.py, with one check that never ends and one that still waits its turn."""
        self.long = str(random.randint(10**6, 10**7))
        script = (
            """
            import pathlib, sys
            sys.path.insert(0, "tools")
            import check, check_runner
            check_runner.HOT = 1000  # A hot headset would first wait.
            check.LOGS = pathlib.Path(sys.argv.pop())
            check.TIMES = check.LOGS / "times.json"
            command = ("setsid", "sleep", "%s")
            check.GROUPS["structure"] = lambda: [check.Job("structure", command)] * 2
            sys.argv[1:] = ["structure", "-j", "1"]
            raise SystemExit(check.main())
        """
            % self.long
        )
        process = subprocess.Popen(
            [sys.executable, "-c", textwrap.dedent(script), str(self.folder / "logs")],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertTrue(soon(lambda: running("sleep " + self.long, starting)))
        return process

    def test_ctrl_c_stops_at_once_with_everything_it_started(self):
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=number):
                process = self.start()
                started = time.monotonic()
                process.send_signal(number)
                output, _ = process.communicate(timeout=20)
                self.assertLess(time.monotonic() - started, 5)
                self.assertEqual(process.returncode, 130, output)
                self.assertEqual(output.strip(), "Stopped, with everything it had started.")
                self.assertFalse(running("sleep " + self.long, starting=True))

    def test_a_killed_check_leaves_nothing_running(self):
        for starting in (True, False):
            with self.subTest(starting=starting):
                self.start(starting).kill()
                self.assertTrue(soon(lambda: not running("sleep " + self.long, starting=True)))


class Heat(Temporary):
    def sensors(self, **degrees):
        for number, (kind, value) in enumerate(degrees.items()):
            zone = self.folder / ("thermal_zone%d" % number)
            zone.mkdir()
            (zone / "type").write_text(kind + "\n")
            (zone / "temp").write_text("%d\n" % (value * 1000))

    def test_the_hottest_processor_sensor_counts_and_others_do_not(self):
        self.sensors(cpu0=61, cpu1=72.5, battery=99)
        self.assertEqual(check_runner.temperature(self.folder), 72.5)

    def test_a_computer_without_sensors_never_waits(self):
        self.assertIsNone(check_runner.temperature(self.folder))
        self.assertEqual(self.waits([None]), 0)

    def waits(self, readings):
        readings, sleeps = iter(readings), []
        check_runner.wait_until_cool(lambda: next(readings), sleeps.append)
        return len(sleeps)

    def test_a_hot_headset_rests_until_it_is_well_below_the_limit(self):
        self.assertEqual(self.waits([84]), 0)
        self.assertEqual(self.waits([86, 84, 79, 78]), 3)

    def test_a_headset_uses_two_slow_cores_and_other_computers_all(self):
        speeds = {0: 2, 1: 1, 2: 3, 3: 1}
        for core, speed in speeds.items():
            folder = self.folder / ("cpu%d/cpufreq" % core)
            folder.mkdir(parents=True)
            (folder / "cpuinfo_max_freq").write_text(str(speed))
        self.assertEqual(check_runner.slowest_cores(set(speeds), self.folder), {1, 3})
        self.assertEqual(check_runner.slowest_cores({2}, self.folder), {2})
        for name, answer in (("steamos", True), ("ubuntu", False)):
            system = self.write("os-release", 'NAME="Made up"\nID=%s\n' % name)
            self.assertEqual(check_runner.is_headset(system), answer)
        self.assertFalse(check_runner.is_headset(self.folder / "missing"))

    def test_a_headset_that_stays_hot_slows_the_checks_but_never_stops_them(self):
        sleeps = []
        check_runner.wait_until_cool(lambda: 95, sleeps.append)
        self.assertEqual(sum(sleeps), check_runner.LONGEST_REST)


class GitHub(Temporary):
    def test_the_failing_tests_are_named_where_a_person_looks_first(self):
        job = check_runner.Job("python/test_fan", ())
        log = self.write("log", "FAIL: test_heat (x.Fan.test_heat)\nFAIL: test_50%\n")
        summary = self.folder / "summary"
        result = check_runner.Result(job, 1, ("exit code 1",), False, log)
        with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}):
            with contextlib.redirect_stdout(io.StringIO()) as shown:
                check.report_to_github(result)
        self.assertEqual(
            shown.getvalue(),
            "::error title=FAILED python/test_fan::exit code 1%0Atest_heat (x.Fan.test_heat)%0Atest_50%25\n",
        )
        self.assertIn("**FAILED python/test_fan**: exit code 1", summary.read_text())
        self.assertIn("test_heat (x.Fan.test_heat)", summary.read_text())


class Verdict(Temporary):
    def verdict(self, text, timed_out=False):
        log = self.write("log", text)
        return check.verdict(check_runner.Result(None, 1, ("exit code 1",), timed_out, log))

    def test_running_out_of_time_is_told_apart_from_failing(self):
        self.assertEqual(self.verdict("", timed_out=True), "TIMED OUT")
        self.assertEqual(self.verdict("FAIL a\n  Error: test did not settle\n"), "TIMED OUT")
        self.assertEqual(self.verdict("ERROR: test_a (x)\nTIMED OUT: x.test_a\n"), "TIMED OUT")
        self.assertEqual(self.verdict("FAIL: test_a (x)\nAssertionError\n"), "FAILED")

    def test_a_skipped_test_and_its_reason_are_noticed_in_every_kind_of_log(self):
        text = "test_a (x) ... skipped 'no rsync'\n\ufe63 page (0.1ms) # SKIP\n  -  3 tests/a.spec.mjs:1:1 \u203a window\n"
        result = check_runner.Result(None, 1, (), False, self.write("log", text))
        self.assertEqual(
            check.skips(result),
            ["no rsync", "page (0.1ms) # SKIP", "tests/a.spec.mjs:1:1 \u203a window"],
        )

    def test_one_real_failure_among_slow_tests_is_a_failure(self):
        text = "ERROR: test_a (x)\nFAIL: test_b (x)\nTIMED OUT: x.test_a\n"
        self.assertEqual(self.verdict(text), "FAILED")

    def test_the_name_of_a_passing_test_proves_nothing(self):
        text = "test_it (x) ... ok\nok   a load that did not settle is retried\nFAIL b\n"
        self.assertEqual(self.verdict(text), "FAILED")


class BrowserConfig(Temporary):
    def test_playwright_does_not_look_for_tests_in_ignored_folders(self):
        """Test rooms live in test-results. One that ended while Playwright searched it broke a run."""
        shutil.copy(ROOT / "playwright.config.mjs", self.folder)
        shutil.copy(ROOT / ".gitignore", self.folder)
        (self.folder / "node_modules").symlink_to(ROOT / "node_modules")
        text = 'import { test } from "@playwright/test";\ntest("made up", () => {});\n'
        for name in ("modules/a/tests/found.spec.mjs", "test-results/room-a/lost.spec.mjs"):
            (self.folder / name).parent.mkdir(parents=True)
            (self.folder / name).write_text(text)
        playwright = str(ROOT / "node_modules/.bin/playwright")
        here = ("env", "-C", str(self.folder), "TMPDIR=" + str(self.folder))
        run = self.run_command(*here, playwright, "test", "--list")
        self.assertIn("found.spec.mjs", run.stdout)
        self.assertNotIn("lost.spec.mjs", run.stdout)


class Skipped(Temporary):
    """A skipped test is shown, and never counted as one that ran."""

    def result(self, text, name="python/fan/test_every_failure"):
        return check_runner.Result(
            check_runner.Job(name, ()), 1, (), False, self.write("log", text)
        )

    def test_skipped_tests_do_not_count_as_run(self):
        ran, skipped = check.count_tests(
            [self.result("a (x) ... skipped 'no'\nRan 5 tests in 1s\n\nOK (skipped=1)\n")]
        )
        self.assertEqual((ran["Python"], skipped["no"]), (4, 1))

    def test_a_file_in_which_everything_was_skipped_did_not_run(self):
        self.assertTrue(check.nothing_ran(self.result("Ran 20 tests in 0.1s\n\nOK (skipped=20)\n")))
        self.assertFalse(
            check.nothing_ran(self.result("Ran 20 tests in 0.1s\n\nOK (skipped=19)\n"))
        )
        self.assertFalse(check.nothing_ran(self.result("Ran 20 tests in 0.1s\n\nOK\n")))
        self.assertFalse(check.nothing_ran(self.result("Passed", name="structure")))

    def test_a_browser_or_javascript_file_in_which_everything_was_skipped_did_not_run(self):
        for said, expected in (
            ("\nRunning 2 tests using 1 worker\n\n  -  1 a\n  -  2 b\n\n  2 skipped\n", True),
            ("  -  1 a\n  ✓  2 b (1s)\n\n  1 skipped\n  1 passed (2.0s)\n", False),
            ("  1 failed\n    a\n  1 skipped\n", False),
            ("﹣ a\nℹ tests 2\nℹ pass 0\nℹ skipped 2\n", True),
            ("﹣ a\nℹ tests 2\nℹ pass 1\nℹ skipped 1\n", False),
            ("ℹ tests 0\nℹ skipped 0\n", False),
        ):
            with self.subTest(said=said):
                self.assertEqual(check.nothing_ran(self.result(said, "browser/sample")), expected)

    def test_the_last_line_says_that_a_file_did_not_run(self):
        script = """
            import os, pathlib, sys
            sys.path.insert(0, "tools")
            import check, check_runner
            check_runner.HOT = 1000
            check.LOGS = pathlib.Path(sys.argv.pop())
            if "--no-skips" in sys.argv:
                os.environ["GITHUB_ACTIONS"] = "true"  # Only there is this option used.
            check.TIMES = check.LOGS / "times.json"
            said = "test_a (x) ... skipped 'made up'\\nRan 1 test in 0s\\n\\nOK (skipped=1)"
            job = check.Job("python/made_up", ("printf", said))
            check.GROUPS["structure"] = lambda: [job]
            check.NEEDS["python"] = ()
            sys.argv = ["check.py", "structure", *sys.argv[1:]]
            raise SystemExit(check.main())
        """
        for options, last_line in (
            ((), "Nothing ran: 0 of 1 checks passed, 1 NOT RUN"),
            (("--no-skips",), "FAILED: 0 of 1 checks passed, 1 NOT RUN"),
        ):
            with self.subTest(options=options):
                logs = str(self.folder / "logs")
                here = (sys.executable, "-c", textwrap.dedent(script), *options, logs)
                run = self.run_command(*here)
                self.assertIn("NOT RUN python/made_up: all of its tests were skipped", run.stdout)
                self.assertIn("\n" + last_line, run.stdout)


class NotHere(Temporary):
    """A check whose own file is missing is shown, and never left out without a word."""

    def run_maps(self, tool):
        script = """
            import os, pathlib, sys
            os.environ["GITHUB_ACTIONS"] = "true"  # Then the log is shown, wherever it is.
            sys.path.insert(0, "tools")
            import check, check_runner
            check_runner.HOT = 1000
            check.LOGS, check.MAPS = map(pathlib.Path, sys.argv[1:])
            check.TIMES = check.LOGS / "times.json"
            sys.argv = ["check.py", "structure", "-k", "maps"]
            raise SystemExit(check.main())
        """
        here = (sys.executable, "-c", textwrap.dedent(script), str(self.folder / "logs"))
        return self.run_command(*here, str(tool))

    def test_the_maps_are_checked_by_the_tool_that_is_there(self):
        self.assertEqual(check.MAPS, ROOT / "tools/maps.py")
        run = self.run_maps(ROOT / "tests/run.py")  # Any program that fails when run like this.
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn("FAILED structure/maps", run.stdout)
        self.assertIn("FAILED: 0 of 1 checks passed in", run.stdout)

    def test_a_check_that_is_not_there_is_reported_as_not_run(self):
        run = self.run_maps(self.folder / "maps.py")
        self.assertIn("NOT RUN structure/maps: maps.py is not here", run.stdout)
        self.assertIn("\nNothing ran: 0 of 1 checks passed, 1 NOT RUN", run.stdout)


class Outside(Temporary):
    """The tests that may run outside the test room, where nothing holds them back."""

    def test_nothing_joins_the_list_unnoticed(self):
        """Add a name here only when the room cannot be made to fit the test, and say why there."""
        self.assertEqual(
            [test.name for test in outside.TESTS],
            [
                "outside/fan/test_every_failure",
                "outside/administrator/test_sealed_headset",
                "outside/test_fy_supervisor_sudo",
                "outside/test_decky_steam_page",
            ],
        )
        for test in outside.TESTS:
            self.assertGreater(len(test.reason.split()), 5, test.name)

    def test_every_other_check_runs_in_the_room(self):
        usual = [job for group in check.USUAL for job in check.GROUPS[group]()]
        self.assertTrue(all(job.room for job in usual))
        self.assertNotIn("outside", check.USUAL)
        self.assertEqual(set(check.GROUPS) - set(check.USUAL), {"outside"})

    def test_one_that_cannot_run_here_is_named(self):
        test = dataclasses.replace(outside.TESTS[0], possible=lambda: False)
        with (
            mock.patch.object(outside, "TESTS", (test,)),
            contextlib.redirect_stdout(io.StringIO()) as shown,
        ):
            self.assertEqual(outside.jobs(), [])
        self.assertIn(
            "NOT RUN outside/fan/test_every_failure: it needs " + test.needs, shown.getvalue()
        )

    def test_a_mistyped_name_is_not_a_pass(self):
        here = (sys.executable, "tools/check.py", "outside", "-k")
        run = self.run_command(*here, "no_such_test")
        self.assertEqual(run.returncode, 2)
        self.assertIn("no check matches", run.stdout + (run.stderr or ""))

    def problems(self, script, limit=30):
        job = check_runner.Job("outside/sample", ("sh", "-c", script), limit, room=False)
        (result,) = check_runner.run_jobs([job], ROOT, self.folder / "logs", 1)
        return check.outside_problems(result)

    def test_one_that_skips_itself_or_runs_nothing_fails(self):
        self.assertEqual(self.problems("printf 'Ran 2 tests in 1s\n\nOK\n'"), ())
        self.assertEqual(
            self.problems("printf 'Ran 2 tests in 1s\n\nOK (skipped=1)\n'"),
            ("1 of 2 tests were skipped",),
        )
        self.assertEqual(self.problems("true"), ("no test ran",))
        self.assertEqual(self.problems("exit 3"), ("exit code 3",))

    def test_one_that_waits_for_ever_is_ended(self):
        self.assertEqual(self.problems("sleep 30", limit=1), ("still running after 1 seconds",))

    def test_it_keeps_the_real_session_that_the_room_hides(self):
        with mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/made-up"}):
            said = "printf 'Ran 1 test in 1s'; test -n \"$DBUS_SESSION_BUS_ADDRESS\""
            self.assertEqual(self.problems(said), ())


class Discovery(unittest.TestCase):
    def test_a_new_test_file_anywhere_gets_a_job_without_being_listed(self):
        names = (
            "modules/lamp/tests/test_heat.py",
            "modules/lamp/tests/heat.test.js",
            "extra/heat.spec.mjs",
        )
        with mock.patch.object(discover, "source_files", return_value=list(names)):
            jobs = {job.name: job.command for group in check.GROUPS.values() for job in group()}
        for name, job in zip(
            names, ("python/lamp/test_heat", "js/lamp/heat", "browser/extra/heat")
        ):
            self.assertIn(name, " ".join(jobs[job]))

    def test_every_test_file_here_has_its_own_job(self):
        files = [name for kind in discover.KINDS for name in discover.test_files(ROOT, kind)]
        jobs = [job.name for kind in discover.KINDS for job in check.GROUPS[kind]()]
        self.assertGreater(len(files), 150)
        self.assertEqual(sorted(jobs), sorted(set(map(discover.job_name, files))))


class Weight(Temporary):
    """The check on memory and processor time."""

    LIGHT = {
        "rest_memory_bytes": 24e6,
        "rest_processor_percent": 0.07,
        "plugins_memory_bytes": 60e6,
        "plugins_programs": 3,
    }

    def heavy(self, **changes):
        return sorted(baseline.too_heavy({**self.LIGHT, **changes}, self.LIGHT))

    def test_ten_percent_is_the_most_a_change_may_add(self):
        self.assertEqual(self.heavy(rest_memory_bytes=26e6, rest_processor_percent=0.076), [])
        self.assertEqual(
            self.heavy(rest_memory_bytes=self.LIGHT["rest_memory_bytes"] * 1.11),
            ["rest_memory_bytes"],
        )

    def test_one_short_job_in_the_half_minute_is_not_a_heavier_framey(self):
        """0.1 of a percent of 30 seconds is 30 milliseconds of work."""
        self.assertEqual(self.heavy(rest_processor_percent=0.16), [])
        self.assertEqual(self.heavy(rest_processor_percent=0.18), ["rest_processor_percent"])

    def test_plugins_are_compared_by_what_each_running_one_adds(self):
        """24 MB at rest and 18 MB for each of the two plugins that run in LIGHT."""
        one_more = {"plugins_memory_bytes": 78e6, "plugins_programs": 4}
        self.assertEqual(self.heavy(**one_more), [], "one more plugin is not waste")
        self.assertEqual(self.heavy(plugins_memory_bytes=63e6), [])
        self.assertEqual(self.heavy(plugins_memory_bytes=64e6), ["each_plugin_memory_bytes"])
        self.assertEqual(
            self.heavy(rest_memory_bytes=18e6), ["each_plugin_memory_bytes"], "moved to the plugins"
        )

    def test_a_measurement_without_a_running_plugin_is_refused(self):
        with self.assertRaisesRegex(SystemExit, "No plugin was running"):
            self.heavy(plugins_programs=1)

    def test_the_owners_limits_hold_even_when_nothing_got_worse(self):
        slow = {
            **self.LIGHT,
            "rest_memory_bytes": 41e6,
            "rest_processor_percent": 0.31,
            "plugins_memory_bytes": 121e6,
        }
        found = baseline.too_heavy(slow, slow)
        self.assertEqual(
            sorted(found), ["plugins_memory_bytes", "rest_memory_bytes", "rest_processor_percent"]
        )
        self.assertEqual(found["rest_memory_bytes"], "over the limit of 40.0 MB")
        self.assertEqual(found["plugins_memory_bytes"], "over the limit of 120.0 MB")
        self.assertEqual(baseline.too_heavy({**slow, **self.LIGHT}, slow), {})

    def service(self, script):
        """A program that stands in for Framey. It says when it is done, and then waits."""
        script = "import subprocess, sys, threading, time\n" + textwrap.dedent(script)
        process = subprocess.Popen(
            [sys.executable, "-c", script + "\nprint('done', flush=True)\ntime.sleep(60)"],
            stdout=subprocess.PIPE,
        )
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def test_work_by_programs_and_threads_that_have_ended_counts(self):
        busy = "until = time.process_time() + 0.3\nwhile time.process_time() < until: pass"
        for script in (
            "for _ in range(3): subprocess.run([sys.executable, '-c', 'import time\\n' + BUSY])",
            "for _ in range(3): (t := threading.Thread(target=exec, args=(BUSY, {'time': time}))).start(); t.join()",
        ):
            with self.subTest(script=script):
                process = self.service("BUSY = %r\n%s" % (busy, script))
                before = resting.read(process.pid)
                process.stdout.readline()
                after = resting.read(process.pid)
                self.assertGreater(
                    after.work - before.work, 0.25e9 if "Thread" in script else 0.85e9
                )

    def test_programs_that_come_and_go_do_not_stop_the_measurement(self):
        process = self.service("while True: subprocess.run(['true'])")
        for _ in range(50):
            self.assertGreater(resting.read(process.pid).memory, 0)

    def test_a_framey_that_stops_is_reported_in_plain_words(self):
        process = self.service("raise SystemExit")
        process.stdout.read()
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
        with self.assertRaisesRegex(SystemExit, "Framey stopped while it was being measured"):
            resting.read(process.pid)

    def test_measuring_happens_only_in_the_test_room(self):
        with mock.patch.object(resting.offline, "inside", return_value=False):
            with self.assertRaisesRegex(SystemExit, "only in the test room"):
                resting.measure({}, 1)
            with self.assertRaisesRegex(SystemExit, "only in the test room"):
                baseline.start(self.folder)
            with mock.patch.object(resting.offline, "enter", return_value=7) as enter:
                self.assertEqual(baseline.main(["--starts", "1"]), 7)
        command = enter.call_args.args[0]
        self.assertEqual(command[1:], [str(ROOT / "tools/baseline.py"), "--starts", "1"])

    def test_waste_in_a_real_service_is_seen(self):
        sources = {"fine": ROOT, "wasteful": self.folder / "source"}
        names = (ROOT / "core-files.txt").read_text().splitlines()[1:] + ["core-files.txt"]
        for name in names:
            target = sources["wasteful"] / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, target)
        shutil.copytree(ROOT / "examples", sources["wasteful"] / "examples")
        for name, good, bad in (
            ("framey.py", "import asyncio\n", "import asyncio\nHOARD = b'x' * 20_000_000\n"),
            # The plugins share it, because they are split off from one program: each shows about a quarter.
            ("fy_worker.py", "def main(", "HOARD = b'x' * 24_000_000\n\n\ndef main("),
            ("fy_session.py", "\nTICK = 5 ", "\nTICK = 0.02 "),
        ):
            text = (sources["wasteful"] / name).read_text()
            self.assertIn(good, text)
            (sources["wasteful"] / name).write_text(text.replace(good, bad))
        with mock.patch.object(resting, "SETTLE", 2):
            seen = baseline.measure_rest(sources, self.folder / "box", 5)
        found = baseline.too_heavy(seen["wasteful"], seen["fine"])
        self.assertEqual(sorted(found), sorted(baseline.STEADY), seen)
        # Framey, three example plugins, and for its first half minute the program they are split off from
        self.assertEqual(seen["fine"]["plugins_programs"], 5)

    def test_another_commit_is_measured_with_all_its_example_plugins(self):
        """People do not download all of them. Compared without, this copy would look heavier than it is."""
        source = baseline.source_of("HEAD", self.folder / "other")
        listed = baseline.download.git(ROOT, "ls-tree", "--name-only", "HEAD:examples").decode()
        there = {path.parent.name for path in source.glob("examples/*/plugin.json")}
        self.assertEqual(there, set(listed.splitlines()))

    def test_sizes_and_starts_come_from_a_real_package(self):
        installed, sizes = baseline.unpack(ROOT, self.folder / "box")
        numbers = {**sizes, **baseline.measure_starts(installed, 1)}
        self.assertTrue(all(value > 0 for value in numbers.values()), numbers)


if __name__ == "__main__":
    unittest.main()
