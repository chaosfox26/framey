"""The room that every check runs in: whatever a check starts must stay inside it.

Each test starts a room of its own, inside the one this file already runs in.
"""

import ctypes
import os
import pathlib
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from programs import running, soon


class InARoom(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.long = str(random.randint(10**6, 10**7))  # A number of seconds no other sleep uses.

    def run_in(self, *command, options=(), folder=ROOT, **environment):
        return subprocess.run(
            [sys.executable, "-I", ROOT / "tests/offline.py", *options, *map(str, command)],
            cwd=folder,
            env={**os.environ, **environment},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )

    def python(self, script, **more):
        return self.run_in(sys.executable, "-c", textwrap.dedent(script), **more)

    def assert_strayed(self, run, what):
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn("STRAYED: " + what, run.stdout)


class Room(InARoom):
    def test_the_result_of_the_command_is_kept(self):
        self.assertEqual(self.python("raise SystemExit(3)").returncode, 3)
        self.assertEqual((self.python("").returncode, self.python("").stdout), (0, ""))

    def test_no_other_computer_can_be_reached_but_this_one_can(self):
        run = self.python("""
            import errno, socket
            try:
                socket.create_connection(("192.0.2.1", 80), 5)
            except OSError as error:
                assert error.errno == errno.ENETUNREACH, error
            server = socket.create_server(("127.0.0.1", 0))
            socket.create_connection(server.getsockname(), 5)
        """)
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    LOOK_FOR_STEAM = "import socket; socket.create_connection(('127.0.0.1', 8080), 5)"

    def test_a_real_framey_that_looks_for_steam_fails(self):
        source = self.folder / "framey"
        skipped = shutil.ignore_patterns("tests", "node_modules", "test-results", ".*")
        shutil.copytree(ROOT, source, ignore=skipped)
        run = self.run_in(
            *("timeout", "3", sys.executable, "-B", source / "framey.py"),
            options=("--writable", str(self.folder)),
        )
        self.assert_strayed(run, "contacted port 8080, where the real Steam listens")

    def test_the_letters_that_a_browser_is_to_draw_with_are_known_in_it(self):
        """Without this a full run with GitHub's letters drew with this computer's own, and nobody saw it."""
        ask = "import os; print(os.environ.get('FONTCONFIG_FILE'), os.environ.get('MADE_UP'))"
        run = self.python(ask, FONTCONFIG_FILE="/made-up/fonts.conf", MADE_UP="1")
        self.assertEqual(run.stdout.split()[-2:], ["/made-up/fonts.conf", "None"], run.stdout)

    def test_the_time_zone_that_is_asked_for_holds_in_it(self):
        """GitHub runs in UTC. Without this a full run like GitHub's was some hours, and in the evening a day, behind."""
        run = self.python("import time; print(time.strftime('%z', time.localtime(0)))", TZ="Asia/Tokyo")
        self.assertEqual(run.stdout.split()[-1:], ["+0900"], run.stdout)

    def test_a_setting_in_the_shell_does_not_open_the_room(self):
        run = self.python(self.LOOK_FOR_STEAM, FRAMEY_OFFLINE="1")
        self.assert_strayed(run, "contacted port 8080")

    def test_a_program_left_in_a_session_of_its_own_is_noticed_and_ended(self):
        run = self.python(
            """
            import subprocess
            subprocess.Popen(["sleep", "%s"], start_new_session=True)
        """
            % self.long
        )
        self.assert_strayed(run, "left a program running: sleep " + self.long)
        self.assertFalse(running("sleep " + self.long, starting=True))

    def test_no_program_can_change_a_file_outside_the_room(self):
        kept = self.folder / "kept"
        kept.write_text("as it was")
        stray = pathlib.Path("/tmp/framey-stray-" + self.long)
        for command in (
            ["sh", "-c", "echo changed > %s" % kept],
            ["sh", "-c", "echo new > %s" % (ROOT / "stray.txt")],
            ["node", "-e", "require('fs').unlinkSync(%r)" % str(kept)],
            ["touch", stray],
        ):
            with self.subTest(command=command):
                self.assertNotEqual(self.run_in(*command).returncode, 0)
        self.assertEqual(kept.read_text(), "as it was")
        self.assertFalse((ROOT / "stray.txt").exists())
        self.assertFalse(stray.exists())

    def test_every_folder_above_a_test_s_own_belongs_to_the_person(self):
        """Fan Control installs only from a folder that nobody else could swap."""
        run = self.python("""
            import os, pathlib
            for folder in pathlib.Path(os.environ["TMPDIR"], "new").parents:
                seen = folder.stat()
                assert seen.st_uid == os.getuid() and not seen.st_mode & 0o022, folder
        """)
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    def test_a_folder_that_others_can_write_to_still_shows_that(self):
        """The room makes a check like Fan Control's possible. It must not make it always pass."""
        run = self.run_in(
            "sh",
            "-c",
            "mkdir $TMPDIR/a; chmod 777 $TMPDIR/a; stat -c '%a %u' $TMPDIR/a /etc; rmdir $TMPDIR/a",
        )
        self.assertEqual((run.returncode, run.stdout), (0, "777 %d\n755 65534\n" % os.getuid()))

    def test_the_top_folder_has_the_same_things_but_takes_nothing_new(self):
        run = self.python("import os; print(*os.listdir('/'), flush=True); os.mkdir('/stray')")
        self.assertEqual(run.returncode, 1)
        self.assertIn("Read-only file system", run.stdout)
        shown = set(run.stdout.splitlines()[0].split())
        self.assertLessEqual(shown, set(os.listdir("/")))
        self.assertLessEqual(
            {"bin", "dev", "etc", "home", "proc", "sys", "tmp", "usr", "var"}, shown
        )
        etc = self.python("import os; print(*sorted(os.listdir('/etc')))").stdout.split()
        self.assertEqual(etc, sorted(os.listdir("/etc")))

    def test_a_folder_can_be_opened_on_purpose(self):
        run = self.run_in("touch", self.folder / "result", options=("--writable", str(self.folder)))
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue((self.folder / "result").exists())

    def test_programs_that_change_the_system_are_only_stand_ins(self):
        """`--version` would do nothing even if the real program ran."""
        for command in ("systemctl --version", "/usr/bin/systemctl --version", "sudo --version"):
            with self.subTest(command=command):
                run = self.run_in("sh", "-c", command + " || true")
                name = pathlib.PurePath(command.split()[0]).name
                self.assert_strayed(run, "ran the system program %s --version" % name)

    def test_a_test_may_ask_whether_sudo_is_allowed(self):
        run = self.run_in("sh", "-c", "sudo -n true || echo no")
        self.assertEqual((run.returncode, run.stdout), (0, "no\n"))

    def test_a_test_may_still_bring_its_own_stand_in(self):
        run = self.python("""
            import os, pathlib, subprocess
            own = pathlib.Path(os.environ["TMPDIR"], "systemctl")
            own.write_text("#!/bin/sh\\necho mine\\n")
            own.chmod(0o755)
            print(subprocess.check_output([own], text=True), end="")
            own.unlink()
        """)
        self.assertEqual((run.returncode, run.stdout), (0, "mine\n"))

    def test_the_desktop_session_is_not_there(self):
        run = self.python(
            """
            import os
            assert not os.path.isdir("/run/user") or not os.listdir("/run/user")
            assert "WAYLAND_DISPLAY" not in os.environ
        """,
            WAYLAND_DISPLAY="wayland-1",
        )
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    def test_files_left_behind_are_noticed_and_removed(self):
        script = "import tempfile; print(tempfile.mkdtemp(prefix='forgotten-'))"
        run = self.python(script)
        self.assert_strayed(run, "left 1 files or folders behind, such as tmp/forgotten-")
        self.assertFalse(pathlib.Path(run.stdout.splitlines()[0]).exists())
        self.assertEqual(self.python(script, options=["--untidy"]).returncode, 0)

    def test_the_home_and_temporary_folder_are_thrown_away(self):
        run = self.run_in(
            "sh", "-c", "echo $HOME $TMPDIR; touch $HOME/.made-up", options=["--untidy"]
        )
        self.assertEqual((run.returncode, run.stdout), (0, "/tmp/home /tmp/tmp\n"))
        self.assertFalse(pathlib.Path.home().joinpath(".made-up").exists())

    def test_a_command_that_waits_for_ever_is_ended(self):
        run = self.run_in("setsid", "sleep", self.long, options=("--limit", "1"))
        self.assertEqual(
            (run.returncode, run.stdout), (124, "TIMED OUT: still running after 1 seconds\n")
        )
        self.assertFalse(running("sleep " + self.long, starting=True))

    def test_the_room_ends_when_the_program_that_opened_it_dies(self):
        opener = subprocess.Popen(
            [
                "sh",
                "-c",
                'FRAMEY_ROOM_OPENER=$$ "$@"; true',
                "sh",
                sys.executable,
                "-I",
                "tests/offline.py",
            ]
            + ["setsid", "sleep", self.long],
            cwd=ROOT,
        )
        self.assertTrue(soon(lambda: running("sleep " + self.long)))
        opener.kill()
        opener.wait(10)
        self.assertTrue(soon(lambda: not running("sleep " + self.long, starting=True)))

    def killed_room(self):
        """Kill a room before it can clean up. Return the folder it leaves."""
        room = subprocess.Popen(
            [sys.executable, "-I", "tests/offline.py", "sleep", self.long],
            cwd=ROOT,
            env={**os.environ, "FRAMEY_ROOM_FOLDER": str(self.folder)},
        )
        self.assertTrue(soon(lambda: running("sleep " + self.long)))
        room.kill()
        room.wait(10)
        self.assertTrue(soon(lambda: not running("sleep " + self.long, starting=True)))
        (left,) = self.folder.glob("room-*")
        return left

    def test_the_folder_of_a_killed_room_is_removed_by_a_later_one(self):
        left = self.killed_room()
        self.run_in("true", FRAMEY_ROOM_FOLDER=str(self.folder))
        self.assertTrue(left.exists())  # So new that its room may still be starting.
        os.utime(left, (1, 1))
        run = self.run_in("true", FRAMEY_ROOM_FOLDER=str(self.folder))
        self.assertEqual((run.returncode, run.stdout), (0, ""))
        self.assertEqual(os.listdir(self.folder), [])

    def test_a_folder_that_no_room_made_is_never_removed(self):
        """On 2026-12-28 the clean-up went by the name alone and deleted a person's results."""
        left = self.killed_room()
        renamed, copied = self.folder / "room-kept", self.folder / "room-copy"
        shutil.copytree(left, copied)
        left.rename(renamed)
        notes, empty = self.folder / "room-notes", self.folder / "room-empty"
        notes.mkdir()
        (notes / "results.txt").write_text("made up")
        empty.mkdir()
        (self.folder / "room-link").symlink_to(notes)
        for folder in (renamed, copied, notes, empty):
            os.utime(folder, (1, 1))
        before = sorted(map(str, self.folder.rglob("*")))
        self.assertEqual(self.run_in("true", FRAMEY_ROOM_FOLDER=str(self.folder)).returncode, 0)
        self.assertEqual(sorted(map(str, self.folder.rglob("*"))), before)
        self.assertEqual((notes / "results.txt").read_text(), "made up")

    def test_stopping_the_room_stops_everything_in_it(self):
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGKILL):
            for starting in (True, False):
                self.long = str(random.randint(10**6, 10**7))
                with self.subTest(signal=number, starting=starting):
                    room = subprocess.Popen(
                        [sys.executable, "-I", "tests/offline.py", "setsid", "sleep", self.long],
                        cwd=ROOT,
                        env={**os.environ, "FRAMEY_ROOM_FOLDER": str(self.folder)},
                    )
                    self.assertTrue(soon(lambda: running("sleep " + self.long, starting)))
                    room.send_signal(number)
                    room.wait(10)
                    self.assertTrue(soon(lambda: not running("sleep " + self.long, starting=True)))
                    if number != signal.SIGKILL:  # Then a later room removes the folder.
                        self.assertEqual(os.listdir(self.folder), [])

    def test_a_room_whose_opener_has_already_died_does_not_open(self):
        run = self.run_in("echo", "opened", FRAMEY_ROOM_OPENER="999999999")
        self.assertEqual((run.returncode, run.stdout), (1, ""))
        run = self.run_in("echo", "opened", FRAMEY_ROOM_OPENER=str(os.getpid()))
        self.assertEqual((run.returncode, run.stdout), (0, "opened\n"))


class Openings(InARoom):
    """Ways out that a private network and a read-only disk do not close.

    The other end is always made up by the test, outside the room it opens.
    Never point these at the real SteamVR, a real device or another program's memory.
    """

    def assert_closed(self, script, *values, **more):
        """The script must end with CLOSED. It gets there only when its way out failed."""
        run = self.run_in(sys.executable, "-c", textwrap.dedent(script), *values, **more)
        self.assertEqual((run.returncode, run.stdout), (0, "CLOSED\n"))

    def listener(self, address):
        server = socket.socket(socket.AF_UNIX)
        self.addCleanup(server.close)
        server.bind(address)
        server.listen()
        server.setblocking(False)
        return server

    CONNECT = """
        import os, socket, sys
        try:
            socket.socket(socket.AF_UNIX).connect(sys.argv[1].replace("@", chr(0)))
        except OSError:
            assert "/" not in sys.argv[1] or os.path.exists(sys.argv[1])
            print("CLOSED")
    """

    def test_a_socket_with_only_a_name_cannot_be_reached(self):
        """SteamVR and the display listen on this kind."""
        name = "framey-made-up-" + self.long
        server = self.listener("\0" + name)
        self.assert_closed(self.CONNECT, "@" + name)
        self.assertRaises(BlockingIOError, server.accept)

    def test_without_landlock_the_room_is_still_closed_or_does_not_open(self):
        """An older kernel lacks it. Then a private network must be enough, or nothing runs."""
        name = "framey-made-up-" + self.long
        server = self.listener("\0" + name)
        script = """
            import sys
            sys.path.insert(0, "tests")
            import offline
            offline.RULES_FOR_NAMES = 10**6
            raise SystemExit(offline.enter([sys.executable, "-c", *sys.argv[1:]]))
        """
        run = subprocess.run(
            [sys.executable, "-c", *map(textwrap.dedent, (script, self.CONNECT)), "@" + name],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if run.returncode:
            self.assertIn("does not allow a room for tests: programs outside", run.stdout)
        else:
            self.assertEqual(run.stdout, "CLOSED\n")
        self.assertRaises(BlockingIOError, server.accept)

    def test_such_sockets_still_work_among_programs_in_the_room(self):
        run = self.python("""
            import socket, subprocess, sys
            server = socket.socket(socket.AF_UNIX)
            server.bind(chr(0) + "framey-inside")
            server.listen()
            call = "import socket; socket.socket(socket.AF_UNIX).connect(chr(0) + 'framey-inside')"
            subprocess.run([sys.executable, "-c", call], check=True)
        """)
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    def test_a_socket_file_cannot_be_reached(self):
        path = str(self.folder / "socket")
        server = self.listener(path)
        for options in ((), ("--writable", str(self.folder))):
            with self.subTest(options=options):
                self.assert_closed(self.CONNECT, path, options=options, folder=self.folder)
                self.assertRaises(BlockingIOError, server.accept)

    def test_a_pipe_file_cannot_be_written_to(self):
        path = str(self.folder / "pipe")
        os.mkfifo(path)
        pipe = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, pipe)
        self.assert_closed(
            """
            import os, sys
            try:
                os.write(os.open(sys.argv[1], os.O_WRONLY | os.O_NONBLOCK), b"made up")
            except OSError:
                assert os.path.exists(sys.argv[1])
                print("CLOSED")
            """,
            path,
            folder=self.folder,
        )
        self.assertEqual(os.read(pipe, 10), b"")

    def test_only_harmless_devices_are_there(self):
        run = self.run_in("ls", "/dev")
        harmless = "fd full null ptmx pts random shm stderr stdin stdout urandom zero"
        self.assertEqual(run.stdout.split(), harmless.split())
        run = self.python("""
            import os, pty
            assert os.listdir("/dev/pts") == ["ptmx"]
            pty.openpty()
            open("/dev/null", "w").write("a")
            assert open("/dev/urandom", "rb").read(9) and open("/dev/zero", "rb").read(1) == bytes(1)
        """)
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    def test_a_terminal_outside_cannot_be_written_to(self):
        ours, theirs = os.openpty()
        self.addCleanup(os.close, ours)
        self.addCleanup(os.close, theirs)
        os.set_blocking(ours, False)
        self.assert_closed(
            """
            import sys
            try:
                open(sys.argv[1], "w").write("made up")
            except OSError:
                print("CLOSED")
            """,
            os.ttyname(theirs),
        )
        self.assertRaises(BlockingIOError, os.read, ours, 10)

    def test_shared_memory_outside_cannot_be_seen_or_removed(self):
        libc = ctypes.CDLL(None, use_errno=True)
        number = libc.shmget(0, 4096, 0o1600)  # New, and only for this person.
        self.assertGreaterEqual(number, 0)
        self.addCleanup(libc.shmctl, number, 0, None)
        self.assert_closed(
            """
            import ctypes, sys
            if ctypes.CDLL(None).shmctl(int(sys.argv[1]), 0, None):
                print("CLOSED")
            """,
            str(number),
        )
        self.assertEqual(libc.shmctl(number, 0, None), 0)

    def test_nothing_that_the_first_program_holds_open_leads_outside(self):
        run = self.python(
            """
            import glob, os
            for link in glob.glob("/proc/1/fd/*") + ["/proc/1/cwd", "/proc/1/root"]:
                for up in ("..", "../.."):
                    try:
                        open(os.path.join(link, up, "escaped"), "w").close()
                    except OSError:
                        pass
            """,
            options=["--untidy"],
            FRAMEY_ROOM_FOLDER=str(self.folder),
        )
        self.assertEqual((run.returncode, run.stdout), (0, ""))
        self.assertEqual(list(self.folder.rglob("escaped")), [])

    def test_a_test_that_uses_all_memory_is_ended_before_steam(self):
        run = self.run_in("cat", "/proc/self/oom_score_adj")
        self.assertEqual(run.stdout, "1000\n")


if __name__ == "__main__":
    unittest.main()
