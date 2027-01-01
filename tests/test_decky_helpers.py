"""Decky's `helpers`, as a plugin that imports them sees them. Every address, file and service here is made up."""

import asyncio
import grp
import hashlib
import http.server
import json
import logging
import os
import pwd
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from decky_runtime.compat import decky_backend, decky_helpers

PLUGIN = """
import inspect
import helpers
from helpers import get_user, get_home_path, get_homebrew_path
class Plugin:
    async def ask(self, name, *given):
        it = getattr(helpers, name)
        said = it(*given) if callable(it) else it
        return await said if inspect.isawaitable(said) else said
    async def older(self):
        # As Emuchievements once named its own folder.
        return get_homebrew_path(get_home_path(get_user()))
"""
TEXT = b"made up"
SHA = hashlib.sha256(TEXT).hexdigest()


class Helpers(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-decky-helpers-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.data, self.person = self.base / "data", pwd.getpwuid(os.getuid())
        self.log = logging.getLogger("fy-test-helpers")
        self.log.propagate = False

    async def plugin(self, source=PLUGIN, **more):
        root = self.base / "package"
        root.mkdir()
        (root / "plugin.json").write_text(
            json.dumps({"name": "Example", "api_version": 1, "flags": []})
        )
        (root / "main.py").write_text(source)
        backend = decky_backend.DeckyBackend(
            root, self.base / "config", self.data, self.base / "logs", logger=self.log, **more
        )
        self.addAsyncCleanup(backend.stop)
        await backend.start()
        return backend

    async def test_accounts_folders_and_versions(self):
        backend, group = await self.plugin(), grp.getgrgid(os.getgid()).gr_name
        mine = grp.getgrgid(self.person.pw_gid).gr_name
        file = self.base / "file"
        file.touch()
        for name, given, answer in (
            ("get_user", (), self.person.pw_name),
            ("get_user_id", (), self.person.pw_uid),
            ("get_user_group", (), mine),
            ("get_user_group", (str(file),), grp.getgrgid(file.stat().st_gid).gr_name),
            ("get_user_group_id", (), self.person.pw_gid),
            ("get_user_owner", (str(file),), self.person.pw_name),
            ("get_effective_user", (), self.person.pw_name),
            ("get_effective_user_id", (), os.geteuid()),
            ("get_effective_user_group", (), group),
            ("get_effective_user_group_id", (), os.getegid()),
            ("get_home_path", (), str(Path.home())),
            ("get_home_path", (self.person.pw_name,), str(Path.home())),
            ("get_homebrew_path", (), str(self.data / "decky-home")),
            ("get_loader_version", (), decky_backend.DECKY_VERSION),
            ("set_user", (), None),
            ("set_user_group", (), mine),
            ("SSHD_UNIT", (), "sshd.service"),
        ):
            with self.subTest(name=name, given=given):
                self.assertEqual(await backend.call("ask", [name, *given]), answer)
        self.assertEqual(await backend.call("older", []), str(self.data / "decky-home"))

    async def test_a_new_folder_and_the_systems_python(self):
        backend = await self.plugin()
        await backend.call("ask", ["mkdir_as_user", str(self.base / "a/b")])
        self.assertTrue((self.base / "a/b").is_dir())
        found = await backend.call("ask", ["get_system_pythonpaths"])
        self.assertTrue(found and all(path.startswith("/") for path in found), found)
        with (
            patch.object(decky_helpers.subprocess, "run", side_effect=OSError),
            self.assertLogs(self.log, "WARNING"),
        ):
            self.assertEqual(await backend.call("ask", ["get_system_pythonpaths"]), [])

    async def test_what_belongs_to_deckys_server_is_said_to_be_missing(self):
        with self.assertLogs(self.log, "WARNING") as heard, self.assertRaises(ImportError):
            await self.plugin("from helpers import get_csrf_token\nclass Plugin: pass\n")
        self.assertIn("get_csrf_token belongs to Decky's own server", heard.output[0])

    async def test_a_plugin_that_takes_the_usual_three_loads_nothing_more(self):
        with patch.object(decky_helpers, "names", side_effect=AssertionError("loaded")):
            await self.plugin(
                "from helpers import get_user, get_user_id, get_ssl_context\nclass Plugin: pass\n"
            )


class Downloads(Helpers):
    async def fetch(self, url, to, *, sha256=None):
        """Framey's own download, as far as a plugin can tell: it checks the fingerprint itself."""
        self.asked = url, sha256
        if sha256 != SHA:
            raise ValueError("The file is not the one that was named")
        (self.data / to).write_bytes(TEXT)
        (self.data / to).chmod(0o600)
        return self.data / to

    async def bring(self, backend, path, sha=SHA):
        return await backend.call(
            "ask", ["download_remote_binary_to_path", "https://example.invalid/x", sha, str(path)]
        )

    async def test_the_right_file_comes_to_its_place(self):
        backend, place = await self.plugin(download=self.fetch), self.base / "tool"
        place.write_text("an older one")
        self.assertIs(await self.bring(backend, place), True)
        self.assertEqual(self.asked, ("https://example.invalid/x", SHA))
        self.assertEqual((place.read_bytes(), place.stat().st_mode & 0o777), (TEXT, 0o644))
        self.assertEqual([p.name for p in self.data.iterdir()], ["decky-home"])

    async def test_every_failure_is_false_with_a_line_in_the_log_and_the_old_file_stays(self):
        backend, place = await self.plugin(download=self.fetch), self.base / "tool"
        place.write_text("an older one")
        for path, sha in ((place, "0" * 64), (self.base / "no-folder/tool", SHA)):
            with self.subTest(path=path.name, sha=sha[:4]), self.assertLogs(self.log, "ERROR"):
                self.assertIs(await self.bring(backend, path, sha), False)
        self.assertEqual(place.read_text(), "an older one")

    async def test_an_older_framey_says_so(self):
        backend = await self.plugin()
        with self.assertLogs(self.log, "ERROR") as heard:
            self.assertIs(await self.bring(backend, self.base / "tool"), False)
        self.assertIn("needs a newer Framey", heard.output[0])


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked = self.server.asked
        asked.append(self.path)
        self.send_response(302 if self.path == "/moved" else 404 if self.path == "/none" else 200)
        if self.path == "/moved":
            self.send_header("Location", "/tool")
        self.send_header("Content-Length", str(len(TEXT)))
        self.end_headers()
        if self.path == "/slow":
            self.wfile.write(TEXT[:3])
            self.server.begun.release()
            self.server.go_on.acquire(timeout=30)
            self.wfile.write(TEXT[3:])
            return
        self.wfile.write(TEXT[:3] if self.path == "/cut" else TEXT)

    def log_message(self, *_):
        pass


class DownloadsAsAdministrator(Downloads):
    """Framey's own download lies in the person's folder, which such a plugin does not have. So it fetches by itself."""

    test_accounts_folders_and_versions = None  # Its home is the account's, not the made-up one of this run.

    async def asyncSetUp(self):
        await super().asyncSetUp()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        server.asked, self.server = [], server
        server.begun, server.go_on = threading.Semaphore(0), threading.Semaphore(0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    async def plugin(self, source=PLUGIN, **more):
        return await super().plugin(source, account=self.person.pw_name, **more)

    async def bring(self, backend, path, sha=SHA, asked="/moved"):
        url = "http://127.0.0.1:%d%s" % (self.server.server_port, asked)
        return await backend.call("ask", ["download_remote_binary_to_path", url, sha, str(path)])

    async def test_the_right_file_comes_to_its_place(self):
        backend, place = await self.plugin(download=self.fetch), self.base / "tool"
        place.write_text("an older one")
        self.assertIs(await self.bring(backend, place), True)
        self.assertEqual(self.server.asked, ["/moved", "/tool"])
        self.assertEqual((place.read_bytes(), place.stat().st_mode & 0o777), (TEXT, 0o644))
        self.assertEqual([p.name for p in self.data.iterdir()], ["decky-home"], "none is left")

    async def test_an_older_framey_says_so(self):
        backend, place = await self.plugin(), self.base / "tool"
        self.assertIs(await self.bring(backend, place), True, "it needs nothing of Framey's")

    async def test_a_server_without_the_file_and_a_connection_that_breaks_off(self):
        backend, folder = await self.plugin(), self.base / "own"
        folder.mkdir()
        for asked in ("/none", "/cut"):
            with self.subTest(asked), self.assertLogs(self.log, "ERROR"):
                self.assertIs(await self.bring(backend, folder / "tool", asked=asked), False)
        with self.assertLogs(self.log, "ERROR") as heard:
            words = ["download_remote_binary_to_path", "ftp://example.invalid/x", SHA]
            self.assertIs(await backend.call("ask", [*words, str(folder / "tool")]), False)
        self.assertIn("web address", heard.output[0])
        self.assertEqual(list(folder.iterdir()), [])

    async def test_what_a_plugin_that_ended_meanwhile_had_begun_does_not_stay_for_ever(self):
        folder = self.base / "own"
        folder.mkdir()
        url = "http://127.0.0.1:%d/slow" % self.server.server_port
        begins = "import sys; sys.path.insert(0, sys.argv[1])\n" + (
            "from decky_runtime.compat.decky_helpers import fetch\nfetch(*sys.argv[2:])"
        )
        root = str(Path(__file__).resolve().parents[1])
        for _ in range(2):  # Turned off, on and off again, while its file loads.
            words = [sys.executable, "-B", "-c", begins, root, url, SHA, str(folder / "tool")]
            helper = subprocess.Popen(words, stderr=subprocess.DEVNULL)
            self.addCleanup(helper.kill)
            await asyncio.to_thread(self.server.begun.acquire, timeout=30)
            helper.kill()  # As fy_worker.py ends: at once, whatever its threads do.
            helper.wait()
            self.server.go_on.release()
        self.assertEqual(len(list(folder.iterdir())), 1)
        other = folder / ".fy-made-up.part"
        other.touch()
        backend = await self.plugin()
        self.assertIs(await self.bring(backend, folder / "tool"), True)
        self.assertEqual({p.name for p in folder.iterdir()}, {"tool", other.name})

    async def test_two_at_once_for_one_place_do_not_take_each_others_part_away(self):
        backend, place = await self.plugin(), self.base / "tool"
        slow = asyncio.create_task(self.bring(backend, place, asked="/slow"))
        await asyncio.to_thread(self.server.begun.acquire, timeout=30)
        self.assertIs(await self.bring(backend, place), True)
        self.server.go_on.release()
        self.assertIs(await slow, True)
        self.assertEqual(place.read_bytes(), TEXT)

    async def test_it_leaves_room_on_the_headset(self):
        backend, place = await self.plugin(), self.base / "tool"
        place.write_text("an older one")
        little = os.statvfs_result((4096, 4096, 10**6, 10, 10, 0, 0, 0, 0, 255))
        with (
            patch.object(decky_helpers.os, "statvfs", return_value=little),
            self.assertLogs(self.log, "ERROR") as heard,
        ):
            self.assertIs(await self.bring(backend, place), False)
        self.assertIn("free space", heard.output[0])
        self.assertEqual(place.read_text(), "an older one")

    async def test_the_fingerprint_may_have_capital_letters_as_without_the_switch(self):
        backend, place = await self.plugin(), self.base / "tool"
        self.assertIs(await self.bring(backend, place, SHA.upper()), True)

    async def test_a_folder_in_its_place_stays_and_nothing_beside_it(self):
        backend, folder = await self.plugin(), self.base / "own"
        (folder / "tool").mkdir(parents=True)
        with self.assertLogs(self.log, "ERROR"):
            self.assertIs(await self.bring(backend, folder / "tool"), False)
        self.assertEqual([p.name for p in folder.iterdir()], ["tool"])


class SystemServices(Helpers):
    """No real service is asked: `systemctl` is a script of this test."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        tools = self.base / "tools"
        tools.mkdir()
        self.heard = self.base / "heard"
        (tools / "systemctl").write_text(
            '#!/bin/sh\necho "$@" >> "%s"\n[ "$1" != is-active ] || [ -e "%s/running" ]\n'
            % (self.heard, self.base)
        )
        (tools / "systemctl").chmod(0o755)
        changed = patch.dict(os.environ, {"PATH": "%s:%s" % (tools, os.environ["PATH"])})
        changed.start()
        self.addCleanup(changed.stop)

    async def ask(self, backend, *what):
        return [await backend.call("ask", [name, "made-up.service"]) for name in what]

    async def test_without_the_switch_all_three_are_false_and_nothing_is_started(self):
        backend = await self.plugin()
        with self.assertLogs(self.log, "WARNING") as heard:
            said = await self.ask(
                backend, "is_systemd_unit_active", "start_systemd_unit", "stop_systemd_unit"
            )
        self.assertEqual(said, [False, False, False])
        self.assertEqual(len(heard.output), 3)
        self.assertIn("Administrator rights", heard.output[0])
        self.assertFalse(self.heard.exists())

    async def test_with_the_switch_they_ask_the_system(self):
        backend = await self.plugin(account=self.person.pw_name)
        said = await self.ask(
            backend, "is_systemd_unit_active", "start_systemd_unit", "stop_systemd_unit"
        )
        self.assertEqual(said, [False, True, True])
        self.assertEqual(
            self.heard.read_text().splitlines(),
            [
                "is-active -- made-up.service",
                "is-active -- made-up.service",
                "start -- made-up.service",
                "is-active -- made-up.service",
            ],
        )
        (self.base / "running").touch()
        self.assertEqual(await self.ask(backend, "start_systemd_unit"), [True])
        self.assertEqual(await self.ask(backend, "stop_systemd_unit"), [True])
        self.assertEqual(self.heard.read_text().splitlines()[-1], "stop -- made-up.service")


if __name__ == "__main__":
    unittest.main()
