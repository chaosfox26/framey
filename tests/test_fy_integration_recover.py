import asyncio
import contextlib
import http.server
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import tracemalloc
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

SMOKE_OK = subprocess.CompletedProcess([], 0, b"framey-smoke-ok\n", b"")


MARKS = (".version", ".tried-build", ".framey-stage", ".framey-traded")


class Power(BaseException):
    pass


class Cut:
    def __init__(self, at):
        self.at, self.n, self.dead = at, 0, False

    def go(self):
        if self.dead:
            return False
        self.n += 1
        if self.n == self.at:
            self.dead = True
            raise Power()
        return True


def cut_at(k, fy):
    cut = Cut(k)
    real_rename, real_rmtree, real_unlink = pathlib.Path.rename, shutil.rmtree, pathlib.Path.unlink
    moves = fy.use("fy_unfinished_install")
    real_trade = moves.trade_places

    def rename(self, target):
        if cut.go():
            return real_rename(self, target)

    def rmtree(path, *a, **kw):
        try:
            if cut.go():
                return real_rmtree(path, *a, **kw)
        except Power:
            # The disk gives the files of a folder in any order. This is the worst one for Framey.
            if len(list(pathlib.Path(path).iterdir())) > 1:
                real_unlink(pathlib.Path(path, ".framey-stage"), missing_ok=True)
            raise

    def unlink(self, *a, **kw):
        if cut.go() if self.name in MARKS else not cut.dead:
            return real_unlink(self, *a, **kw)

    def trade_places(one, other):
        if cut.go():
            return real_trade(one, other)

    swaps = contextlib.ExitStack()
    swaps.enter_context(mock.patch.object(pathlib.Path, "rename", rename))
    swaps.enter_context(mock.patch.object(pathlib.Path, "unlink", unlink))
    swaps.enter_context(mock.patch.object(moves, "trade_places", trade_places))
    return cut, swaps, mock.patch.object(shutil, "rmtree", rmtree)


class PayloadAndFrameTests(unittest.IsolatedAsyncioTestCase):
    async def test_an_oversized_page_call_is_refused_with_too_large_and_never_parsed(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        page, task = await H.attach(loader)
        self.addCleanup(task.cancel)
        big = json.dumps({"gen": "g", "id": 9, "plugin": "_core", "method": "list", "arg": "x" * (300 << 10), "t": page.tok})
        page.q.put_nowait(json.dumps({"method": "Runtime.bindingCalled", "params": {"name": "fyCall", "payload": big}}))
        self.assertTrue(await H.settle(lambda: any(r[2] == {"error": "too large"} for r in page.replies())))
        self.assertEqual(page.replies()[-1], ["g", 9, {"error": "too large"}])

    async def test_an_eight_megabyte_payload_does_not_expand_in_memory(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        fy = loader.fy
        big = "[" + "0," * (4 << 20) + "0]"
        tracemalloc.start()
        try:
            self.assertEqual(fy.request(big), {})
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 1 << 20)
        self.assertEqual(fy.request('{"a": 1}'), {"a": 1})

    async def test_a_websocket_frame_over_four_megabytes_is_refused_before_it_is_read(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        fy = loader.fy
        r = asyncio.StreamReader()
        r.feed_data(bytes([0x81, 127]) + (5 << 20).to_bytes(8, "big"))
        self.assertIsNone(await fy.WS(r, None).recv())
        body = json.dumps({"ok": 1}).encode()
        r = asyncio.StreamReader()
        r.feed_data(bytes([0x81, len(body)]) + body)
        self.assertEqual(await fy.WS(r, None).recv(), '{"ok": 1}')


class Trickle(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/big":
            self.send_response(200)
            self.send_header("Content-Length", str(2_000_000))
            self.end_headers()
            self.wfile.write(b"x" * 2_000_000)
            return
        self.send_response(200)
        self.send_header("Content-Length", "5000000")
        self.end_headers()
        try:
            while True:
                self.wfile.write(b"x")
                self.wfile.flush()
                time.sleep(0.5)
        except OSError:
            pass


class FetchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Trickle)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        spec = importlib.util.spec_from_file_location("framey_real_fetch", loader.root / "framey.py")
        self.fy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.fy)

    async def test_a_trickling_server_is_cut_at_the_deadline(self):
        with mock.patch.object(self.fy, "FETCH_S", 2):
            start = time.monotonic()
            with self.assertRaisesRegex(TimeoutError, "too slow"):
                await asyncio.to_thread(self.fy.fetch, self.base + "/slow")
            self.assertLess(time.monotonic() - start, 3.5)

    async def test_a_body_over_the_byte_cap_is_refused(self):
        with self.assertRaisesRegex(ValueError, "too large"):
            await asyncio.to_thread(self.fy.fetch, self.base + "/big", None, None, 1_000_000)


class RecoverTests(unittest.IsolatedAsyncioTestCase):
    async def fresh(self):
        loader = H.Loader()
        loader.plugin("a", {"api": 1})
        (loader.root / "store" / "keep.txt").write_text("k")
        net = loader.net
        full = H.full_tree()
        for sha in ("b" * 40, "c" * 40):
            net.archive("chaosfox26", "framey", sha, H.mkzip(full, top="framey-" + sha))
        return loader

    def healthy(self, loader, msg):
        fy, root = loader.fy, loader.root
        self.assertTrue(fy.loader_ok(root), msg)
        self.assertTrue((root / "plugins" / "a" / "plugin.json").is_file(), msg)
        self.assertEqual((root / "store" / "keep.txt").read_text(), "k", msg)

    async def cut_run(self, k, prep, action, after=None):
        loader = await self.fresh()
        try:
            fy = loader.fy
            with mock.patch("subprocess.run", return_value=SMOKE_OK):
                if prep:
                    await prep(fy)
                cut, p1, p2 = cut_at(k, fy)
                with p1, p2:
                    try:
                        await action(fy)
                        crashed = False
                    except Power:
                        crashed = True
                fy.recover()
                fy.recover()
            self.healthy(loader, "cut at %d" % k)
            self.assertIsNone(fy.no_room(), "cut at %d: the next update must be possible" % k)
            left = [p.name for p in loader.home.glob("framey.*") if p.name != "framey.bak"]
            self.assertEqual(left, [], "cut at %d" % k)
            if after:
                after(loader, k)
            return crashed
        finally:
            await loader.close()

    async def test_a_power_cut_at_every_step_of_a_loader_update_leaves_a_recoverable_tree(self):
        crashes = 0
        for k in range(1, 200):
            if not await self.cut_run(k, None, lambda fy: fy.install_loader("v9.0.0", "b" * 40)):
                break
            crashes += 1
        self.assertGreaterEqual(crashes, 4, "loader, stage, plugins and store are each moved once")

    async def test_a_power_cut_at_every_step_of_a_second_try_keeps_the_version_from_before_the_first(self):
        async def prep(fy):
            self.assertEqual((await fy.install_loader("build-12", "b" * 40, tried=True))["ok"], "framey")

        async def again(fy):
            await fy.install_loader("build-12", "c" * 40, tried=True)

        def own_version_is_there(loader, k):
            copies = [p for p in (loader.root, loader.home / "framey.bak") if (p / "framey.py").is_file()]
            self.assertIn("a" * 40, [(p / ".version").read_text() for p in copies], "cut at %d" % k)

        crashes = 0
        for k in range(1, 200):
            if not await self.cut_run(k, prep, again, own_version_is_there):
                break
            crashes += 1
        self.assertGreater(crashes, 2)

    async def test_a_power_cut_while_a_failed_try_is_deleted_leaves_nothing_in_the_way_of_updates(self):
        async def fails(fy):
            with mock.patch.object(fy, "starts", return_value=False):
                await fy.install_loader("build-12", "b" * 40, tried=True)

        crashes = 0
        for k in range(1, 200):
            if not await self.cut_run(k, None, fails):
                break
            crashes += 1
        self.assertGreater(crashes, 1)

    async def test_a_power_cut_at_every_step_of_a_repair_leaves_nothing_in_the_way_of_updates(self):
        async def prep(fy):
            self.assertEqual((await fy.install_loader("v9.0.0", "b" * 40))["ok"], "framey")
            (fy.ROOT / "framey.py").write_text("")

        async def repair(fy):
            await fy.install_loader("v9.0.0", "c" * 40, repair=True)

        crashes = 0
        for k in range(1, 200):
            if not await self.cut_run(k, prep, repair):
                break
            crashes += 1
        self.assertGreater(crashes, 2)

    async def test_a_power_cut_at_every_step_of_a_loader_rollback_leaves_a_recoverable_tree(self):
        async def prep(fy):
            self.assertEqual((await fy.install_loader("v9.0.0", "b" * 40))["ok"], "framey")

        crashes = 0
        for k in range(1, 200):
            if not await self.cut_run(k, prep, lambda fy: fy.loader_roll(None)):
                break
            crashes += 1
        self.assertGreater(crashes, 2)

    async def test_recovery_restores_the_old_loader_when_the_live_tree_is_gone(self):
        loader = await self.fresh()
        self.addAsyncCleanup(loader.close)
        fy, root, bak = loader.fy, loader.root, loader.home / "framey.bak"
        shutil.move(str(root), str(bak))
        fy.recover()
        self.healthy(loader, "live tree missing")
        self.assertFalse(bak.exists())

    async def test_an_unfinished_plugin_folder_is_not_resurrected_by_recovery(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        fy = loader.fy
        (loader.plugins / ".old-zz").mkdir()
        (loader.plugins / ".old-zz" / "main.js").write_text("1")
        fy.recover()
        self.assertFalse((loader.plugins / "zz").exists())

    async def test_interrupted_same_version_repair_preserves_the_original_rollback(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        live = loader.plugin("a", {"version": "1.0.0"})
        old = loader.plugins / ".old-a"
        hold = loader.plugins / ".hold-a"
        shutil.copytree(live, old)
        shutil.copytree(live, hold)
        (old / "generation").write_text("damaged same-version copy")
        (hold / "generation").write_text("original rollback")
        (hold / "plugin.json").write_text(json.dumps({"id": "a", "name": "a", "version": "0.9.0"}))
        (live / "generation").write_text("repaired live copy")

        loader.fy.recover()
        loader.fy.recover()

        self.assertEqual((live / "generation").read_text(), "repaired live copy")
        self.assertEqual((old / "generation").read_text(), "original rollback")
        self.assertFalse(hold.exists())
        loader.fy.restore(live)
        self.assertEqual((live / "generation").read_text(), "original rollback")

    async def test_interrupted_repair_recovers_live_before_promoting_the_original_rollback(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        live = loader.plugin("a", {"version": "1.0.0"})
        old = loader.plugins / ".old-a"
        hold = loader.plugins / ".hold-a"
        live.rename(old)
        shutil.copytree(old, hold)
        (old / "generation").write_text("previous live copy")
        (hold / "generation").write_text("original rollback")
        (hold / "plugin.json").write_text(json.dumps({"id": "a", "name": "a", "version": "0.9.0"}))

        loader.fy.recover()

        self.assertEqual((live / "generation").read_text(), "previous live copy")
        self.assertEqual((old / "generation").read_text(), "original rollback")
        self.assertFalse(hold.exists())
        loader.fy.recover()
        self.assertEqual((old / "generation").read_text(), "original rollback")

    async def test_finishing_a_loader_update_preserves_unmigrated_backup_content(self):
        for name, live_present in (("store", False), ("store", True), ("plugins", True)):
            with self.subTest(folder=name, live_present=live_present):
                loader = H.Loader()
                try:
                    bak = loader.home / "framey.bak"
                    kept = bak / name
                    kept.mkdir(parents=True)
                    (kept / "keep.txt").write_text("unmigrated content")
                    if not live_present:
                        shutil.rmtree(loader.root / name)

                    result = await loader.core("loader_done")

                    self.assertIn("error", result)
                    self.assertEqual((kept / "keep.txt").read_text(), "unmigrated content")
                finally:
                    await loader.close()

    async def test_uninstall_clears_held_copies_before_removing_the_plugin(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        loader.plugin("a", {"api": 1})
        (loader.plugins / ".old-a").mkdir()
        (loader.plugins / ".old-a" / "plugin.json").write_text(json.dumps({"id": "a", "name": "a", "version": "0.9"}))
        self.assertEqual(await loader.core("uninstall", {"id": "a", "purge": False}), {"ok": True})
        self.assertFalse((loader.plugins / ".old-a").exists())
        self.assertFalse((loader.plugins / "a").exists())

    async def test_a_plugin_that_was_removed_comes_back_where_it_was_unless_its_settings_went_too(self):
        for purge in (False, True):
            with self.subTest(purge=purge):
                loader = H.Loader()
                self.addAsyncCleanup(loader.close)
                for pid in ("a", "b", "c"):
                    loader.plugin(pid, {"api": 1, "name": pid})
                await loader.core("mod_order", {"ids": ["c", "a", "b"]})
                await loader.core("mod_hide", {"id": "a", "hidden": True})
                self.assertEqual(await loader.core("uninstall", {"id": "a", "purge": purge}), {"ok": True})
                self.assertEqual((await loader.core("state_get"))["order"], ["c", "b"])
                loader.plugin("a", {"api": 1, "name": "a"})
                back = await loader.core("state_get")
                self.assertEqual(back["order"], ["c", "b", "a"] if purge else ["c", "a", "b"])
                self.assertEqual(back["hidden"], [] if purge else ["a"])


class SettingsTests(unittest.IsolatedAsyncioTestCase):
    async def test_an_unreadable_settings_file_is_never_overwritten(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        loader.plugin("a", {"api": 1})
        conf = loader.fy.CONF
        conf.mkdir(parents=True)
        self.addCleanup(lambda: conf.is_dir() and conf.rmdir())
        with self.assertRaises(Exception) as cm:
            await loader.core("disable", "a")
        self.assertEqual(getattr(cm.exception, "code", ""), "unreadable")
        self.assertTrue(conf.is_dir())


if __name__ == "__main__":
    unittest.main()
