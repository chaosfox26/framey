"""Framey can always replace itself: a cut, a full disk or a broken helper never blocks it."""

import asyncio
import http.server
import json
import pathlib
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

NEXT = "b" * 40
SMOKE_OK = subprocess.CompletedProcess([], 0, b"framey-smoke-ok\n", b"")


class Power(BaseException):
    pass


class RepairCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.loader.plugin("sample")
        self.loader.net.archive(
            "chaosfox26", "framey", NEXT, H.mkzip(H.full_tree(), top="framey-" + NEXT)
        )
        self.new, self.bak = self.fy.sib(".new"), self.fy.sib(".bak")

    async def install(self):
        with mock.patch("subprocess.run", return_value=SMOKE_OK):
            return await self.fy.install_loader("v9.0.0", NEXT)

    def back_up(self):
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns("plugins", "store"))


class StagingTests(RepairCase):
    async def test_an_empty_staging_marker_does_not_block_updates(self):
        self.new.mkdir()
        (self.new / ".framey-stage").write_bytes(b"")
        self.fy.recover()
        self.assertFalse(self.new.exists())
        self.assertEqual((await self.install()).get("ok"), "framey")

    async def test_an_empty_staging_folder_does_not_block_updates(self):
        self.new.mkdir()
        self.assertEqual((await self.install()).get("ok"), "framey")

    async def test_a_full_disk_while_staging_starts_leaves_nothing_behind(self):
        real, full = pathlib.Path.open, [True]

        def opened(path, mode="r", *args, **kwargs):
            if path.name == ".framey-stage" and "w" in mode and full:
                full.clear()
                real(path, mode, *args, **kwargs).close()
                raise OSError(28, "No space left on device")
            return real(path, mode, *args, **kwargs)

        with mock.patch.object(pathlib.Path, "open", opened):
            reply = await self.install()
        self.assertIn("No space left on device", reply["error"])
        self.assertFalse(self.new.exists())
        self.assertEqual((await self.install()).get("ok"), "framey")

    async def test_a_cut_while_clearing_an_old_stage_keeps_it_recognisable(self):
        self.new.mkdir()
        (self.new / ".framey-stage").write_bytes(b"framey-update-stage-v1\n")
        (self.new / "sub").mkdir()
        real = shutil.rmtree

        def cut(path, *args, **kwargs):
            (pathlib.Path(self.new) / ".framey-stage").unlink(missing_ok=True) if pathlib.Path(
                path
            ) == self.new else None
            raise Power

        with mock.patch.object(shutil, "rmtree", cut), self.assertRaises(Power):
            self.fy.heal_loader()
        self.assertIs(shutil.rmtree, real)
        self.fy.heal_loader()
        self.assertFalse(self.new.exists())


class RollBackTests(RepairCase):
    async def test_a_folder_that_cannot_be_deleted_does_not_stop_a_roll_back(self):
        self.back_up()
        (self.bak / "which").write_text("previous")
        stuck = self.root / "stuck"
        stuck.mkdir()
        (stuck / "file").write_text("x")
        stuck.chmod(0o500)
        self.addCleanup(
            lambda: [p.chmod(0o700) for p in self.loader.home.rglob("stuck") if p.is_dir()]
        )
        self.assertEqual((await self.loader.core("loader_roll")).get("ok"), "framey")
        self.assertEqual((self.root / "which").read_text(), "previous")
        self.assertTrue((self.root / "plugins" / "sample" / "plugin.json").is_file())

    async def test_a_cut_while_deleting_the_newer_copy_leaves_the_restored_one_in_place(self):
        self.back_up()
        (self.bak / "which").write_text("previous")

        def cut(path, *args, **kwargs):
            (pathlib.Path(path) / "framey.py").unlink(missing_ok=True)
            raise Power

        with mock.patch.object(shutil, "rmtree", cut), self.assertRaises(Power):
            await self.fy.loader_roll(None)
        self.assertTrue(self.fy.loader_ok(self.root))
        self.assertEqual((self.root / "which").read_text(), "previous")
        self.fy.recover()
        self.assertEqual(
            sorted(p.name for p in self.loader.home.iterdir() if "framey" in p.name), ["framey"]
        )

    async def test_a_failed_second_rename_puts_the_live_copy_back(self):
        self.back_up()
        real = pathlib.Path.rename

        def rename(path, target):
            if path == self.bak:
                raise OSError("busy")
            return real(path, target)

        with mock.patch.object(pathlib.Path, "rename", rename):
            self.assertIn("busy", (await self.loader.core("loader_roll"))["error"])
        self.assertTrue(self.fy.loader_ok(self.root))
        self.assertTrue((self.root / "plugins" / "sample" / "plugin.json").is_file())


FRESH = """
import importlib.util, json, pathlib, sys
root = pathlib.Path(sys.argv[1])
pathlib.Path.home = classmethod(lambda cls: root.parent)
spec = importlib.util.spec_from_file_location("fresh_framey", root / "framey.py")
fy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fy)
if sys.argv[2] == "quick":
    fy.starts = lambda copy: True
fy.recover()
print(json.dumps([fy.loader_ok(fy.ROOT), fy.sib(".bak").exists()]))
"""


class MissingFileTests(RepairCase):
    async def test_a_new_process_repairs_itself_with_any_one_core_file_missing(self):
        for name in sorted(set(self.fy.MANIFEST) - {"framey.py"}):
            with self.subTest(missing=name):
                self.back_up()
                (self.root / name).unlink()
                # Loading the whole backup first is the same for every file, so three do it for real.
                check = "whole" if name in ("fy_net.py", "fy_names.py", "inject.js") else "quick"
                out = await asyncio.to_thread(
                    subprocess.run,
                    [sys.executable, "-I", "-B", "-c", FRESH, str(self.root), check],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertEqual(json.loads(out.stdout), [True, False])
                self.assertTrue((self.root / "plugins" / "sample" / "plugin.json").is_file())

    async def test_the_layout_checker_being_broken_does_not_block_an_update(self):
        with mock.patch.dict(sys.modules, {"fy_core_layout": None}):
            self.assertEqual((await self.install()).get("ok"), "framey")

    async def test_startup_stops_after_restoring_the_previous_version(self):
        self.back_up()
        (self.root / "inject.js").unlink()
        started = []
        self.fy.load_backends = lambda *a: started.append("backends")
        with mock.patch.object(asyncio.get_running_loop(), "add_signal_handler"):
            await asyncio.wait_for(self.fy.main(), 2)
        self.assertEqual(started, [])
        self.assertTrue((self.root / "inject.js").is_file())
        self.assertIn("previous version", self.loader.errors.getvalue())


class DeveloperTests(RepairCase):
    async def test_a_mistake_in_a_developers_checkout_is_not_rolled_back(self):
        self.back_up()
        (self.root / ".git").mkdir()
        (self.root / "fy_session.py").write_text("def unfinished(:")
        self.fy.MODS["fy_session"] = None
        self.assertFalse(self.fy.heal_loader())
        self.assertEqual((self.root / "fy_session.py").read_text(), "def unfinished(:")


class SlowHeaders(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        try:
            self.wfile.write(b"HTTP/1.1 200 OK\r\n")
            for n in range(40):
                self.wfile.write(b"X-Slow-%d: 1\r\n" % n)
                self.wfile.flush()
                time.sleep(0.2)
        except OSError:
            pass


class DownloadTests(RepairCase):
    def real_fetch(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("framey_fetch", self.root / "framey.py")
        fy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fy)
        return fy

    async def test_a_server_that_sends_headers_slowly_is_cut_at_the_deadline(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SlowHeaders)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        fy = self.real_fetch()
        with mock.patch.object(fy, "FETCH_S", 1):
            start = time.monotonic()
            with self.assertRaisesRegex(TimeoutError, "too slow"):
                await asyncio.to_thread(fy.fetch, "http://127.0.0.1:%d/" % server.server_port)
            self.assertLess(time.monotonic() - start, 2.5)

    async def test_github_is_still_reachable_when_the_network_module_is_broken(self):
        fy = self.real_fetch()
        fy.MODS["fy_net"] = None
        asked = []

        def connect(connection):
            asked.append((connection.host, connection._context.check_hostname))
            raise OSError("no network in tests")

        with mock.patch("http.client.HTTPSConnection.connect", connect):
            for url in ("https://api.github.com/x", "https://codeload.github.com/x"):
                with self.assertRaisesRegex(OSError, "no network in tests"):
                    fy.fetch(url)
            with self.assertRaisesRegex(OSError, "fy_net unavailable"):
                fy.fetch("https://example.com/x")
        self.assertEqual(asked, [("api.github.com", True), ("codeload.github.com", True)])


class PlainDownloadTests(RepairCase):
    """Without fy_fetch, Framey can still download its replacement from GitHub, and nothing else."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.real = DownloadTests.real_fetch(self)
        self.real.MODS.update(fy_fetch=None, fy_net=None)

    def answers(self, *replies):
        """Every connection gets the next reply. Returns the hosts that were asked."""
        asked, left = [], list(replies)

        def connect(connection):
            asked.append(connection.host)
            near, far = socket.socketpair()
            self.addCleanup(far.close)
            far.sendall(left.pop(0))
            far.shutdown(socket.SHUT_WR)
            connection.sock = near

        patch = mock.patch("http.client.HTTPSConnection.connect", connect)
        patch.start()
        self.addCleanup(patch.stop)
        return asked

    def moved(self, target):
        return b"HTTP/1.1 302 Found\r\nLocation: %s\r\nContent-Length: 0\r\n\r\n" % target

    async def test_it_reads_a_whole_file_from_github(self):
        found = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"
        asked = self.answers(self.moved(b"https://codeload.github.com/z"), found)
        self.assertEqual(self.real.fetch("https://github.com/z"), b"ok")
        self.assertEqual(asked, ["github.com", "codeload.github.com"])

    async def test_it_never_asks_another_host(self):
        for target in (b"https://example.com/z", b"http://github.com/z"):
            asked = self.answers(self.moved(target))
            with self.assertRaisesRegex(OSError, "not allowed"):
                self.real.fetch("https://github.com/z")
            self.assertEqual(asked, ["github.com"])
        asked = self.answers()
        for url in ("https://example.com/x", "http://github.com/x"):
            with self.assertRaisesRegex(OSError, "fy_fetch unavailable"):
                self.real.fetch(url)
        self.assertEqual(asked, [])

    async def test_it_refuses_too_much_and_too_little(self):
        head = b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\n"
        self.answers(head + b"0123456789", head + b"012")
        with self.assertRaisesRegex(ValueError, "too large"):
            self.real.fetch("https://github.com/z", None, None, 9)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.real.fetch("https://github.com/z")


class SmokeTests(RepairCase):
    async def test_an_update_with_a_module_that_does_not_load_is_refused(self):
        tree = H.full_tree()
        tree["fy_net.py"] = "raise RuntimeError('damaged release')\n"
        self.loader.net.archive("chaosfox26", "framey", "c" * 40, H.mkzip(tree, top="x"))
        reply = await self.fy.install_loader("v9.0.1", "c" * 40)
        self.assertIn("does not start", reply["error"])
        self.assertTrue(self.fy.loader_ok(self.root))
        self.assertFalse(self.bak.exists())


if __name__ == "__main__":
    unittest.main()
