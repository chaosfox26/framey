"""Developer methods: Steam's debug targets and who can reach its port."""

import ast
import asyncio
import inspect
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import tokenize
import types
import unittest
from unittest import mock

from dev_fixture import Base, LINUX, ROOT
import fy_dev

PROC_HEAD = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"


def row(n, local, st="0A"):
    return "   %d: %s 00000000:0000 %s 00000000:00000000 00:00000000 00000000  1000        0 12345 1 0000000000000000 100 0 0 10 0\n" % (n, local, st)


class ExposureTests(unittest.TestCase):
    def test_closed(self):
        self.assertEqual(fy_dev.remote_exposure("", ""), {"state": "closed", "addresses": []})
        self.assertEqual(fy_dev.remote_exposure(PROC_HEAD, PROC_HEAD)["state"], "closed")
        other = PROC_HEAD + row(0, "0100007F:0050") + row(1, "00000000:1F91")
        self.assertEqual(fy_dev.remote_exposure(other, "")["state"], "closed")

    def test_loopback_only(self):
        tcp = PROC_HEAD + row(0, "0100007F:1F90")
        self.assertEqual(fy_dev.remote_exposure(tcp, ""), {"state": "loopback", "addresses": ["127.0.0.1:8080"]})
        tcp = PROC_HEAD + row(0, "0200007F:1F90")
        self.assertEqual(fy_dev.remote_exposure(tcp, "")["state"], "loopback")

    def test_all_interfaces_is_exposed(self):
        tcp = PROC_HEAD + row(0, "00000000:1F90")
        self.assertEqual(fy_dev.remote_exposure(tcp, ""), {"state": "exposed", "addresses": ["0.0.0.0:8080"]})

    def test_loopback_and_wildcard_together_is_exposed(self):
        tcp = PROC_HEAD + row(0, "0100007F:1F90") + row(1, "00000000:1F90")
        r = fy_dev.remote_exposure(tcp, "")
        self.assertEqual(r["state"], "exposed")
        self.assertEqual(r["addresses"], ["0.0.0.0:8080", "127.0.0.1:8080"])

    def test_lan_address_is_exposed(self):
        tcp = PROC_HEAD + row(0, "0A00A8C0:1F90")
        self.assertEqual(fy_dev.remote_exposure(tcp, ""), {"state": "exposed", "addresses": ["192.168.0.10:8080"]})

    def test_ipv6(self):
        loop6 = PROC_HEAD + row(0, "00000000000000000000000001000000:1F90")
        self.assertEqual(fy_dev.remote_exposure("", loop6), {"state": "loopback", "addresses": ["[::1]:8080"]})
        mapped = PROC_HEAD + row(0, "0000000000000000FFFF00000100007F:1F90")
        self.assertEqual(fy_dev.remote_exposure("", mapped)["state"], "loopback")
        wild6 = PROC_HEAD + row(0, "00000000000000000000000000000000:1F90")
        self.assertEqual(fy_dev.remote_exposure("", wild6), {"state": "exposed", "addresses": ["[::]:8080"]})
        mapped_any = PROC_HEAD + row(0, "0000000000000000FFFF000000000000:1F90")
        self.assertEqual(fy_dev.remote_exposure("", mapped_any)["state"], "exposed")
        self.assertEqual(fy_dev.remote_exposure(PROC_HEAD + row(0, "0100007F:1F90"), wild6)["state"], "exposed")

    def test_only_listening_rows_count(self):
        tcp = PROC_HEAD + row(0, "00000000:1F90", "01") + row(1, "00000000:1F90", "06")
        self.assertEqual(fy_dev.remote_exposure(tcp, "")["state"], "closed")

    def test_garbage_is_ignored(self):
        tcp = PROC_HEAD + "garbage\n\n   9: ZZZZZZZZ:1F90 00000000:0000 0A\n   8: 0100007F 0 0A\n   7: 0100007F:XX 0 0A\n   6: 0102:1F90 0 0A\n" + row(0, "0100007F:1F90")
        self.assertEqual(fy_dev.remote_exposure(tcp, "")["state"], "loopback")
        self.assertEqual(fy_dev.remote_exposure(None, None)["state"], "closed")
        self.assertEqual(fy_dev.remote_exposure(b"x", 5)["state"], "closed")

    def test_port_argument(self):
        tcp = PROC_HEAD + row(0, "00000000:0050")
        self.assertEqual(fy_dev.remote_exposure(tcp, "", port=80)["state"], "exposed")
        self.assertEqual(fy_dev.remote_exposure(tcp, "")["state"], "closed")

    def test_address_list_is_bounded(self):
        tcp = PROC_HEAD + "".join(row(i, "%02X00A8C0:1F90" % i) for i in range(40))
        r = fy_dev.remote_exposure(tcp, "")
        self.assertEqual(len(r["addresses"]), 16)
        self.assertEqual(r["state"], "exposed")

    def test_exposure_now_reads_both_files(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fy_dev.exposure_now(d), {"state": "unknown", "addresses": []})
            with open(os.path.join(d, "tcp"), "w") as f:
                f.write(PROC_HEAD + row(0, "0100007F:1F90"))
            self.assertEqual(fy_dev.exposure_now(d)["state"], "unknown")
            with open(os.path.join(d, "tcp6"), "w") as f:
                f.write(PROC_HEAD)
            self.assertEqual(fy_dev.exposure_now(d)["state"], "loopback")
            with open(os.path.join(d, "tcp6"), "w") as f:
                f.write(PROC_HEAD + row(0, "00000000000000000000000000000000:1F90"))
            self.assertEqual(fy_dev.exposure_now(d)["state"], "exposed")

    def test_truncated_proc_table_cannot_claim_loopback_only(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("tcp", "tcp6"):
                with open(os.path.join(d, name), "w") as f:
                    f.write(PROC_HEAD + row(0, "0100007F:1F90") + " " * 300)
            with mock.patch.object(fy_dev, "PROC_MAX", len(PROC_HEAD) + 200):
                self.assertEqual(fy_dev.exposure_now(d)["state"], "unknown")

    @unittest.skipUnless(LINUX, "needs Linux /proc/net (pending Linux run)")
    def test_exposure_now_on_this_machine(self):
        self.assertIn(fy_dev.exposure_now()["state"], ("closed", "loopback", "exposed"))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class DevtoolsTests(unittest.IsolatedAsyncioTestCase):
    async def serve(self, body, status=b"200 OK", delay=0):
        async def handle(r, w):
            try:
                await r.readuntil(b"\r\n\r\n")
                if delay:
                    await asyncio.sleep(delay)
                w.write(b"HTTP/1.1 " + status + b"\r\nContent-Length: " + str(len(body)).encode() + b"\r\nContent-Type: application/json\r\n\r\n" + body)
                await w.drain()
            except (ConnectionError, asyncio.IncompleteReadError):
                pass
            finally:
                w.close()

        srv = await asyncio.start_server(handle, "127.0.0.1", 0)
        self.addAsyncCleanup(srv.wait_closed)
        self.addCleanup(srv.close)
        return srv.sockets[0].getsockname()[1]

    def host(self, targets=None):
        return types.SimpleNamespace(settings=lambda: {"prefs": {"dev": {"enabled": True, "targets": targets or {}}}})

    async def test_lists_targets_with_inspector_urls(self):
        body = json.dumps([
            {"id": "AAA1", "title": "Steam", "url": "https://steamloopback.host/routes/?vrOverlayKey=valve.steam.gamepadui.main&x=1", "type": "page"},
            {"id": "BBB2", "title": "Bar", "url": "https://steamloopback.host/?vrOverlayKey=valve.steam.gamepadui.bar", "type": "page"},
            {"id": "CCC3", "title": "Other " + "t" * 300, "url": "https://x.test/" + "u" * 400},
            {"id": "DDD4", "title": "Mine", "url": "https://steamloopback.host/mine/zone"},
            {"id": "bad id!", "title": "skipped", "url": "u"},
            {"title": "no id"},
            "junk",
        ]).encode()
        port = await self.serve(body)
        r = await fy_dev.devtools_info(self.host({"mine": "/mine/"}), port=port)
        self.assertTrue(r["available"])
        self.assertIsNone(r["error"])
        self.assertEqual(r["port"], port)
        self.assertEqual([t["name"] for t in r["targets"]], ["main", "bar", "", "mine"])
        self.assertEqual(r["targets"][0]["inspector"], "http://127.0.0.1:%d/devtools/inspector.html?ws=127.0.0.1:%d/devtools/page/AAA1" % (port, port))
        self.assertEqual(len(r["targets"][2]["title"]), 120)
        self.assertEqual(len(r["targets"][2]["url"]), 300)
        self.assertIn("ssh -L %d:127.0.0.1:%d steamos@<headset>" % (port, port), r["hint"])
        self.assertIn("not verified", r["hint"])

    async def test_target_list_is_bounded(self):
        port = await self.serve(json.dumps([{"id": "t%d" % i, "title": "x", "url": "u"} for i in range(100)]).encode())
        r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertEqual(len(r["targets"]), 32)

    async def test_refused_port_gives_a_readable_error(self):
        port = free_port()
        r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertFalse(r["available"])
        self.assertEqual(r["targets"], [])
        self.assertIn("Nothing is listening on port %d" % port, r["error"])
        self.assertIn("ssh -L", r["hint"])

    async def test_non_json_and_non_list_replies(self):
        for body in (b"<html>no</html>", b"{\"a\": 1}", b"", b"\xff\xfe"):
            port = await self.serve(body)
            r = await fy_dev.devtools_info(self.host(), port=port)
            self.assertFalse(r["available"], body)
            self.assertIn("not with a list", r["error"])

    async def test_non_finite_constants_in_the_reply_are_refused(self):
        for body in (b'[{"id": "a", "title": NaN, "url": "u"}]', b'[Infinity]', b'[{"id": "a", "n": -Infinity}]'):
            port = await self.serve(body)
            r = await fy_dev.devtools_info(self.host(), port=port)
            self.assertFalse(r["available"], body)
            self.assertIn("not with a list", r["error"])

    async def test_error_status_is_not_trusted(self):
        port = await self.serve(b"[]", status=b"500 Internal Server Error")
        r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertFalse(r["available"])
        self.assertIn("not with a list", r["error"])

    async def test_status_code_must_be_exactly_200(self):
        port = await self.serve(b"[]", status=b"2000 Invalid")
        r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertFalse(r["available"])

    async def test_json_decoder_recursion_error_is_a_readable_error(self):
        port = await self.serve(b"[]")
        with mock.patch.object(fy_dev.json, "loads", side_effect=RecursionError):
            r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertFalse(r["available"])
        self.assertIn("not with a list", r["error"])

    async def test_non_string_target_text_is_not_stringified(self):
        port = await self.serve(b'[{"id":"a","title":{"x":1},"url":["x"]}]')
        r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertTrue(r["available"])
        self.assertEqual(r["targets"][0]["title"], "")
        self.assertEqual(r["targets"][0]["url"], "")

    async def test_slow_port_times_out(self):
        port = await self.serve(b"[]", delay=1)
        with mock.patch.object(fy_dev, "TIMEOUT", 0.2):
            r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertFalse(r["available"])
        self.assertIn("did not answer within 0.2 s", r["error"])

    async def test_oversize_reply_is_refused(self):
        port = await self.serve(json.dumps([{"id": "a", "title": "x" * 5000, "url": "u"}]).encode())
        with mock.patch.object(fy_dev, "JSON_MAX", 1000):
            r = await fy_dev.devtools_info(self.host(), port=port)
        self.assertFalse(r["available"])

    async def test_host_without_dev_table_is_fine(self):
        port = await self.serve(b"[]")
        r = await fy_dev.devtools_info(types.SimpleNamespace(settings=lambda: {}), port=port)
        self.assertTrue(r["available"])
        r = await fy_dev.devtools_info(types.SimpleNamespace(settings=lambda: 1 / 0), port=port)
        self.assertTrue(r["available"])


class MethodTests(Base):
    def run_method(self, name, arg=None):
        return asyncio.run(fy_dev.METHODS[name](self.host, arg))

    def test_method_names(self):
        self.assertEqual(set(fy_dev.METHODS), {"dev_set", "dev_status", "devtools_info"})
        for fn in fy_dev.METHODS.values():
            self.assertTrue(inspect.iscoroutinefunction(fn))

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(fy_dev, "load_libc", return_value=self.libc)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: fy_dev.shutdown(self.host))

    def test_status_without_hot_reload(self):
        s = self.run_method("dev_status")
        self.assertTrue(s["enabled"])
        self.assertEqual(s["hot"], [])
        self.assertIn(s["exposure"]["state"], ("unknown", "closed", "loopback", "exposed"))
        self.assertFalse(hasattr(self.host, "hot"))

    def test_switch_on_and_off(self):
        s = self.run_method("dev_set", {"id": "p", "hot": True})
        self.assertEqual([h["id"] for h in s["hot"]], ["p"])
        self.assertEqual(s["hot"][0]["mode"], "inotify")
        s = self.run_method("dev_set", {"id": "p", "hot": False})
        self.assertEqual(s["hot"], [])

    def test_save_failure_is_visible_in_status(self):
        self.host.save = lambda s: (_ for _ in ()).throw(OSError("disk full"))
        r = self.run_method("dev_set", {"id": "p", "hot": True})
        self.assertEqual(r["hot"][0]["id"], "p")
        self.assertIn("could not be saved", r["warning"])

    def test_switch_all_off(self):
        self.run_method("dev_set", {"id": "p", "hot": True})
        self.run_method("dev_set", {"id": "q", "hot": True})
        s = self.run_method("dev_set", {"hot": False})
        self.assertEqual(s["hot"], [])
        self.assertEqual(self.host.hot_state["hot"], [])

    def test_errors_are_replies_not_exceptions(self):
        for arg in (None, {}, {"id": "p"}, {"id": "p", "hot": 1}, {"hot": True}, {"id": 5, "hot": False}, [], "x"):
            r = self.run_method("dev_set", arg)
            self.assertEqual(r["code"], "bad_arg", arg)
        r = self.run_method("dev_set", {"id": "nope", "hot": True})
        self.assertEqual(r["code"], "not_found")
        self.host.state["prefs"]["dev"]["enabled"] = False
        r = self.run_method("dev_set", {"id": "p", "hot": True})
        self.assertEqual(r["code"], "dev_off")

    def test_switching_off_works_when_developer_mode_was_turned_off(self):
        self.run_method("dev_set", {"id": "p", "hot": True})
        self.host.state["prefs"]["dev"]["enabled"] = False
        s = self.run_method("dev_set", {"id": "p", "hot": False})
        self.assertEqual(s["hot"], [])
        self.assertFalse(s["enabled"])

    def test_devtools_info_method(self):
        method = fy_dev.METHODS["devtools_info"]
        asked = []

        async def stand_in(port):
            asked.append(port)
            return []

        with mock.patch.object(fy_dev, "fetch_json", stand_in):
            r = asyncio.run(method(self.host, None))
        self.assertEqual(asked, [8080])
        self.assertEqual((r["port"], r["available"], r["targets"]), (8080, True, []))


class HygieneTests(unittest.TestCase):
    path = os.path.join(ROOT, "fy_dev.py")

    def source(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def test_no_comments_or_docstrings(self):
        src = self.source()
        kinds = {t.type for t in tokenize.generate_tokens(io.StringIO(src).readline)}
        self.assertNotIn(tokenize.COMMENT, kinds)
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                self.assertIsNone(ast.get_docstring(node))

    def test_no_sleep_loops_and_stdlib_only(self):
        tree_ = ast.parse(self.source())
        names = set()
        for node in ast.walk(tree_):
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module.split(".")[0])
            elif isinstance(node, ast.Attribute) and node.attr == "sleep":
                self.fail("sleep used")
        self.assertLessEqual(names, {"asyncio", "ipaddress", "json", "os", "re", "struct", "sys", "ctypes"})
        self.assertNotIn("framey", names)

    def test_import_has_no_side_effects(self):
        code = "import sys; sys.path.insert(0, %r); import fy_dev; print(sorted(m for m in ('ctypes', 'framey') if m in sys.modules))" % ROOT
        out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.stdout.strip(), "[]", out.stderr)

    def test_python_39_syntax(self):
        ast.parse(self.source(), feature_version=(3, 9))


if __name__ == "__main__":
    unittest.main()
