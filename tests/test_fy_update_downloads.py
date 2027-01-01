"""Update downloads: as large as the Store allows, little memory, no waiting for others, a real stop."""

import asyncio
import http.server
import importlib.util
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

OLD, NEW = "a" * 40, "b" * 40
MB = 1_000_000


def meta(version, pid="a"):
    return json.dumps({"id": pid, "name": pid.upper(), "version": version, "source": "https://github.com/o/" + pid})


class Base(unittest.IsolatedAsyncioTestCase):
    async def start(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        for pid in ("a", "b"):
            folder = self.loader.plugin(pid)
            (folder / "plugin.json").write_text(meta("1.0.0", pid))
            (folder / ".version").write_text(OLD)
        self.loader.net.commit("o", "a", "HEAD", NEW)
        self.serve("1.1.0", {})
        self.fy.load_backends()
        return self.loader

    def serve(self, version, files):
        """The newest version, zipped on disk and never held in memory by the test itself."""
        self.package = self.loader.base / "package.zip"
        with zipfile.ZipFile(self.package, "w") as z:
            z.writestr("a-1/plugin.json", meta(version))
            z.writestr("a-1/main.js", "// " + version)
            for name, size in files.items():
                with z.open("a-1/" + name, "w") as out:
                    for _ in range(size // 65536 + 1):
                        out.write(os.urandom(65536))
        small = self.loader.net
        self.waiting, self.go = threading.Event(), threading.Event()
        self.go.set()

        def fetch(url, headers=None, hosts=None, limit=5 * MB, progress=None, to=None):
            if "/archive/" not in url:
                return small(url, headers, hosts, limit, progress)
            self.waiting.set()
            self.go.wait(20)
            if self.package.stat().st_size > limit:
                raise ValueError("download too large")
            if to is None:
                return self.package.read_bytes()
            with self.package.open("rb") as source:
                while chunk := source.read(65536):
                    to.write(chunk)
            return to

        self.fy.fetch = fetch

    def version(self, pid="a"):
        return json.loads((self.loader.plugins / pid / "plugin.json").read_text())["version"]


class SizeTests(Base):
    async def test_a_package_as_large_as_the_store_allows_can_be_updated(self):
        for method, arg in {"update": "a", "ver_install": {"id": "a", "tag": NEW}}.items():
            with self.subTest(method):
                await self.start()
                self.serve("1.1.0", {"one.bin": 4 * MB, "two.bin": 4 * MB, "three.bin": 4 * MB})
                reply = await self.fy.core(method, arg)
                self.assertEqual(reply.get("version"), "1.1.0", reply)
                self.assertGreater((self.loader.plugins / "a" / "three.bin").stat().st_size, 4 * MB)

    async def test_a_larger_one_is_refused_in_plain_words(self):
        await self.start()
        self.serve("1.1.0", {"%d.bin" % n: 4 * MB for n in range(5)})
        reply = await self.fy.core("update", "a")
        self.assertIn("larger than Framey allows", reply["error"])
        self.assertEqual(self.version(), "1.0.0")

    async def test_a_large_update_stays_out_of_memory(self):
        await self.start()
        self.serve("1.1.0", {"%d.bin" % n: 4 * MB for n in range(4)})
        self.fy.use("fy_updates")
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        before = tracemalloc.get_traced_memory()[0]
        reply = await self.fy.core("update", "a")
        self.assertEqual(reply.get("version"), "1.1.0", reply)
        self.assertLess(tracemalloc.get_traced_memory()[1] - before, 4 * MB)

    async def test_nothing_is_left_behind_by_the_download(self):
        await self.start()
        await self.fy.core("update", "a")
        self.assertEqual(sorted(p.name for p in self.loader.plugins.iterdir()), [".old-a", "a", "b"])

    async def test_every_part_uses_the_same_limit(self):
        await self.start()
        self.assertEqual(self.fy.ARCHIVE_MAX, self.fy.use("fy_pkg").ARCHIVE_MAX)


class CheckoutTests(Base):
    async def test_a_checkout_in_the_plugins_folder_is_refused_in_true_words_without_a_download(self):
        for method, arg in {"update": "a", "ver_install": {"id": "a", "tag": NEW}, "batch_apply": {"ids": ["a"]}}.items():
            with self.subTest(method):
                await self.start()
                (self.loader.plugins / "a" / ".git").mkdir()
                reply = await self.fy.core(method, arg)
                row = reply["results"][0] if method == "batch_apply" else reply
                said = row.get("reason") or row.get("error")
                self.assertIn("git checkout", said)
                self.assertIn("update it with git", said.lower())
                self.assertEqual(self.version(), "1.0.0")
                self.assertFalse(self.waiting.is_set())


class Updating(Base):
    async def updating(self, method="update", arg="a"):
        """An update that is waiting for a slow server."""
        await self.start()
        self.go.clear()
        task = asyncio.create_task(self.fy.core(method, arg))
        self.addCleanup(self.go.set)
        self.assertTrue(await asyncio.to_thread(self.waiting.wait, 10))
        return task


class OthersNeedNotWaitTests(Updating):
    async def test_switches_and_removals_work_while_an_update_waits_for_the_server(self):
        for method, arg in {"update": "a", "ver_install": {"id": "a", "tag": NEW}, "batch_apply": {"ids": ["a"]}}.items():
            with self.subTest(method):
                task = await self.updating(method, arg)
                self.assertEqual((await self.fy.core("disable", "b")).get("ok"), True)
                self.assertEqual((await self.fy.core("uninstall", "b")).get("ok"), True)
                self.go.set()
                self.assertIn("ok", await task)
                self.assertEqual(self.version(), "1.1.0")

    async def test_only_one_update_runs_at_a_time(self):
        task = await self.updating()
        for method, arg in {"update": "b", "batch_apply": {"ids": ["b"]}, "ver_install": {"id": "a", "tag": NEW}}.items():
            self.assertEqual(await self.fy.core(method, arg), self.fy.BUSY)
        self.go.set()
        self.assertIn("ok", await task)

    async def test_the_swap_itself_waits_for_another_change(self):
        task = await self.updating()
        self.fy.LOCK = self.fy.LOCK or asyncio.Lock()
        async with self.fy.LOCK:
            self.go.set()
            await asyncio.sleep(0.3)
            self.assertEqual(self.version(), "1.0.0")
            self.assertFalse(task.done())
        self.assertIn("ok", await task)

    async def test_nothing_else_changes_plugins_during_the_swap_itself(self):
        await self.start()
        swap, inside, go = self.fy.stage_swap, threading.Event(), threading.Event()
        self.addCleanup(go.set)

        def slow(*a, **k):
            inside.set()
            go.wait(20)
            return swap(*a, **k)

        short = mock.patch.object(sys.modules["fy_calls"], "TURN_WAIT", 0.2)  # A press waits for its turn, then says busy.
        with mock.patch.object(self.fy, "stage_swap", slow), short:
            task = asyncio.create_task(self.fy.core("update", "a"))
            self.assertTrue(await asyncio.to_thread(inside.wait, 10))
            for method, arg in {"uninstall": "a", "disable": "b", "rollback": "a", "update": "b"}.items():
                self.assertEqual(await self.fy.core(method, arg), self.fy.BUSY, method)
            go.set()
            self.assertIn("ok", await task)

    async def test_a_plugin_removed_meanwhile_stays_removed(self):
        task = await self.updating()
        await self.fy.core("uninstall", "a")
        self.go.set()
        reply = await task
        self.assertEqual(reply.get("code"), "removed", reply)
        self.assertFalse((self.loader.plugins / "a").exists())

    async def test_a_plugin_changed_meanwhile_is_left_as_it_is(self):
        for change in ("another version", "frozen"):
            with self.subTest(change):
                task = await self.updating()
                if change == "frozen":
                    await self.fy.core("mod_freeze", {"id": "a", "frozen": True})
                    self.assertIn("a", self.fy.settings()["modules"]["frozen"])
                else:
                    (self.loader.plugins / "a" / ".version").write_text("c" * 40)
                self.go.set()
                reply = await task
                self.assertEqual(reply.get("code"), "frozen" if change == "frozen" else "changed", reply)
                self.assertEqual(self.version(), "1.0.0")

    async def test_checking_for_updates_does_not_hold_up_a_switch_either(self):
        await self.start()
        held, seen = threading.Event(), threading.Event()
        self.addCleanup(held.set)

        def slow(*_):
            seen.set()
            held.wait(20)
            return {"state": "current", "latest": ""}

        with mock.patch.object(self.fy.use("fy_jobs"), "look", slow):
            task = asyncio.create_task(self.fy.core("check", None))
            self.assertTrue(await asyncio.to_thread(seen.wait, 10))
            self.assertEqual((await self.fy.core("disable", "b")).get("ok"), True)
            held.set()
            await task


class MovingWindowTests(Updating):
    """Framey's window opens or moves at the very moment the download is done."""

    async def moving(self, seconds=None, method="update", arg="a"):
        """An update that has its download while the window moves, for this long or until told to stop."""
        task = await self.updating(method, arg)
        self.window = {"pending": True}
        self.fy.panel_controller = SimpleNamespace(status=lambda: self.window)
        if seconds:
            asyncio.get_running_loop().call_later(seconds, self.window.update, {"pending": False})
        self.go.set()
        return task

    async def in_line(self):
        self.assertTrue(await H.settle(lambda: self.fy.LOCK and self.fy.LOCK.locked(), 10), "it did not wait")

    def free(self):
        self.assertFalse(self.fy.LOCK.locked() or self.fy.UPDATING.locked())
        self.assertEqual([p.name for p in self.loader.plugins.iterdir() if p.name.startswith(".stage")], [])

    async def test_an_update_waits_until_the_window_stands_still(self):
        for method, arg in {"update": "a", "ver_install": {"id": "a", "tag": NEW}, "batch_apply": {"ids": ["a"]}}.items():
            with self.subTest(method):
                reply = await asyncio.wait_for(await self.moving(1.5, method, arg), 15)
                self.assertIn("ok", reply)
                self.assertEqual(self.version(), "1.1.0", reply)
                self.free()

    async def test_a_window_that_never_settles_ends_the_update_in_plain_words(self):
        with mock.patch.object(sys.modules["fy_calls"], "TURN_WAIT", 0.3):
            reply = await asyncio.wait_for(await self.moving(), 10)
        self.assertEqual(reply["code"], "busy")
        self.assertEqual(
            reply["error"], "Framey's window is changing, so nothing was installed. Try again in a moment."
        )
        self.assertEqual(self.version(), "1.0.0")
        self.free()

    async def test_a_restart_ends_the_wait_at_once(self):
        task = await self.moving()
        await self.in_line()
        self.fy.RESTART_AT = self.fy.mono()
        reply = await asyncio.wait_for(task, 2)
        self.assertIn("Framey is restarting, so nothing was installed", reply["error"])
        self.assertEqual(self.version(), "1.0.0")
        self.free()

    async def test_a_stop_of_the_service_leaves_nothing_behind(self):
        task = await self.moving()
        await self.in_line()
        task.cancel()
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 2)
        self.assertEqual(self.version(), "1.0.0")
        self.free()

    async def test_a_press_and_an_update_that_wait_together_both_get_their_turn(self):
        task = await self.moving(1)
        await self.in_line()
        press = asyncio.create_task(self.fy.core("disable", "b"))
        self.assertEqual((await self.fy.core("update", "b")), self.fy.BUSY)
        self.assertEqual((await asyncio.wait_for(task, 10)).get("version"), "1.1.0")
        self.assertEqual(await asyncio.wait_for(press, 10), {"ok": True})
        self.free()


class Stall(http.server.BaseHTTPRequestHandler):
    """Never finishes: /headers sends nothing at all, /body stops after one byte."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/large":
            self.send_response(200)
            self.send_header("Content-Length", str(18 * MB))
            self.end_headers()
            for _ in range(18):
                self.wfile.write(b"x" * MB)
            return
        if self.path == "/body":
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            self.wfile.write(b"x")
            self.wfile.flush()
        self.server.reached.set()
        self.connection.settimeout(15)
        try:
            closed = self.connection.recv(1) == b""
        except TimeoutError:
            closed = False
        except OSError:
            closed = True
        if closed:
            self.server.closed.set()


class SlowAnswerTests(unittest.TestCase):
    def test_a_server_with_several_addresses_may_take_its_time_to_answer(self):
        """The short wait is for connecting to one address. Real TLS and the real downloader."""
        if not shutil.which("openssl"):
            self.skipTest("openssl not available")
        import fy_net

        class Slow(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                time.sleep(0.9)
                self.send_response(200)
                self.send_header("Content-Length", "4")
                self.end_headers()
                self.wfile.write(b"late")

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        key, crt = Path(folder.name, "k.pem"), Path(folder.name, "c.pem")
        ask = "req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=good.test -addext subjectAltName=DNS:good.test"
        subprocess.run(["openssl", *ask.split(), "-keyout", key, "-out", crt], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(crt, key)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        server.daemon_threads = True
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        trust, connect = ssl.create_default_context(cafile=crt), socket.create_connection
        loader = H.Loader()
        self.addCleanup(lambda: asyncio.run(loader.close()))
        spec = importlib.util.spec_from_file_location("framey_real_fetch", loader.root / "framey.py")
        fy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fy)
        ips = ["93.184.216.34", "93.184.216.35", "93.184.216.36", "93.184.216.37"]
        for count in (1, 2, 4):
            with (
                self.subTest(addresses=count),
                mock.patch.object(fy_net, "FIRST_TRY", 0.4),
                mock.patch.object(fy_net, "_resolve", lambda *a: ips[:count]),
                mock.patch.object(fy_net, "is_public", lambda ip: True),
                mock.patch.object(fy_net, "at_home", lambda sock: False),
                mock.patch.object(fy_net.ssl, "create_default_context", lambda: trust),
                mock.patch.object(fy_net.socket, "create_connection", lambda _, t=None: connect(server.server_address, t)),
            ):
                self.assertEqual(fy.fetch("https://good.test:%d/" % server.server_address[1]), b"late")


class StopTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stall)
        self.server.daemon_threads = True
        self.server.reached, self.server.closed = threading.Event(), threading.Event()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        spec = importlib.util.spec_from_file_location("framey_real_fetch", loader.root / "framey.py")
        self.fy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.fy)

    async def test_a_cancelled_download_closes_its_connection_at_once(self):
        for path in ("/headers", "/body"):
            with self.subTest(path):
                self.server.reached.clear()
                self.server.closed.clear()
                task = asyncio.create_task(self.fy.download(self.fy.fetch, self.base + path))
                self.assertTrue(await asyncio.to_thread(self.server.reached.wait, 10))
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertTrue(await asyncio.to_thread(self.server.closed.wait, 5))

    async def test_a_cancelled_update_step_stops_its_download(self):
        from fy_update_base import STAGES, Context

        ctx = Context(self.fy.host)
        with mock.patch.object(self.fy, "progress", mock.AsyncMock()):
            step = ctx.run(ctx.job("a", STAGES), "download", self.fy.fetch, self.base + "/body")
            task = asyncio.create_task(step)
            self.assertTrue(await asyncio.to_thread(self.server.reached.wait, 10))
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(await asyncio.to_thread(self.server.closed.wait, 5))

    async def test_a_large_download_goes_to_disk_and_not_to_memory(self):
        with tempfile.TemporaryFile() as file:
            await self.fy.download(self.fy.fetch, self.base + "/large", None, None, 20 * MB, None, file)
            self.assertEqual(file.seek(0, 2), 18 * MB)
            file.seek(0)
            file.truncate()
            tracemalloc.start()
            self.addCleanup(tracemalloc.stop)
            await self.fy.download(self.fy.fetch, self.base + "/large", None, None, 20 * MB, None, file)
            self.assertLess(tracemalloc.get_traced_memory()[1], 2 * MB)


if __name__ == "__main__":
    unittest.main()
