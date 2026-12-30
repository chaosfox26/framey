import asyncio
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_update_base
import fy_update_words
import fy_updates as fu
from updates_fixture import (
    Base,
    InstallBase,
    http_error,
    rel_json,
    releases_path,
)

MODULES = sorted(Path(fu.__file__).parent.glob("fy_update*.py"))


class VersionTests(unittest.TestCase):
    def test_table(self):
        p = fy_update_base.parse_version
        self.assertEqual(p("v1.2.3"), p("1.2.3.0"))
        self.assertEqual(p("1.0"), p("1.0.0"))
        self.assertIsNone(p("release-1"))
        self.assertIsNone(p(None))
        self.assertIsNone(p("1.2.3.4.5"))
        self.assertTrue(p("1.0.0-rc.1") < p("1.0.0"))
        self.assertTrue(p("1.0.0-rc.1") < p("1.0.0-rc.2") < p("1.0.0-rc.10"))
        self.assertTrue(p("1.0.0-rc.2") < p("1.0.0-rc.2.1"))
        self.assertTrue(p("1.0.0-1") < p("1.0.0-alpha"))
        self.assertTrue(p("1.0.0") < p("1.0.1-rc.1"))
        self.assertTrue(p("1.9.0") < p("1.10.0"))
        self.assertTrue(fy_update_base.is_pre("v2.0.0-beta") and not fy_update_base.is_pre("2.0.0"))

    def test_digest(self):
        data = b"payload"
        good = "sha256:" + hashlib.sha256(data).hexdigest()
        self.assertEqual(fy_update_base.check_digest(data, good), "verified")
        self.assertEqual(fy_update_base.check_digest(data, good.upper().replace("SHA256", "sha256")), "verified")
        self.assertEqual(fy_update_base.check_digest(data, "sha256:" + "0" * 64), "mismatch")
        self.assertEqual(fy_update_base.check_digest(data, ""), "absent")
        self.assertEqual(fy_update_base.check_digest(data, None), "absent")
        self.assertEqual(fy_update_base.check_digest(data, "md5:abc"), "unsupported")
        self.assertEqual(fy_update_base.check_digest(data, "sha256:xyz"), "unsupported")

    def test_rate_limit_is_told_apart_from_other_refusals(self):
        explain = fy_update_words.explain
        self.assertIn("rate limit", explain(http_error(429))[0])
        self.assertIn("rate limit", explain(http_error(403, "0"))[0])
        self.assertNotIn("rate limit", explain(http_error(403, "5"))[0])
        self.assertEqual(explain(http_error(403, "5"))[1], "HTTP 403")
        self.assertIn("could not find", explain(http_error(404))[0])


class FreshInterpreterTests(unittest.TestCase):
    def test_urllib_submodules_import_alone(self):
        import subprocess

        repo = str(Path(__file__).resolve().parent.parent)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        code = (
            "import sys, types, pathlib\n"
            "sys.path.insert(0, %r)\n"
            "import fy_updates as f\n"
            "d = pathlib.Path(%r)\n"
            "h = types.SimpleNamespace(plugin_dir=lambda p: d, api_json=lambda path: {'tag_name': 'v1', 'assets': [{'name': 'a.bin', 'browser_download_url': 'https://github.com/o/r/releases/download/v1/a.bin'}]})\n"
            "print(f.Updates(h).companions.find_asset(('o', 'r'), {'id': 'x', 'version': '1'}, {'asset': 'a.bin'})[0])\n"
        ) % (repo, folder.name)
        out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "https://github.com/o/r/releases/download/v1/a.bin")


class MethodTableTests(Base):
    async def test_names_and_shapes(self):
        want = {"ver_list", "ver_install", "repair", "notes", "batch_plan", "batch_apply", "loader_check", "badge", "autocheck_status", "companion_fetch"}
        self.assertEqual(set(self.up.METHODS), want)
        for fn in self.up.METHODS.values():
            self.assertTrue(asyncio.iscoroutinefunction(fn))

    async def test_garbage_arguments_never_raise(self):
        for name, fn in self.up.METHODS.items():
            for arg in (None, 5, "x", [], {}, {"id": 5}, {"id": "../x", "tag": ["a"], "ids": "no"}):
                r = await fn(self.host, arg)
                self.assertIsInstance(r, dict, name)

    async def test_error_shape(self):
        r = await self.up.METHODS["ver_list"](self.host, {"id": "nope"})
        self.assertEqual(set(r), {"error", "code"})
        self.assertLessEqual(len(r["error"]), 300)

    async def test_ver_list_and_notes_through_table(self):
        self.host.add("demo", "1.2.0")
        self.host.api[releases_path()] = [rel_json("v1.3.0")]
        r = await self.up.METHODS["ver_list"](self.host, {"id": "demo", "page": 1})
        self.assertEqual(r["versions"][0]["tag"], "v1.3.0")
        r = await self.up.METHODS["notes"](self.host, {"id": "demo", "tag": "v1.3.0"})
        self.assertEqual(r["notes"], "notes")

    async def test_no_comments_or_docstrings_in_module(self):
        import ast
        import tokenize

        path = Path(fu.__file__)
        with tokenize.open(path) as f:
            self.assertFalse([t for t in tokenize.generate_tokens(f.readline) if t.type == tokenize.COMMENT])
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                self.assertIsNone(ast.get_docstring(node))

    async def test_module_has_no_import_time_side_effects_or_foreign_imports(self):
        import ast

        for path in MODULES:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            top = {n.names[0].name.split(".")[0] for n in tree.body if isinstance(n, ast.Import)}
            top |= {n.module for n in tree.body if isinstance(n, ast.ImportFrom)}
            self.assertFalse(top & {"framey", "fy_pkg", "fy_state", "fy_net", "requests", "aiohttp"}, path.name)

    async def test_no_polling_loops(self):
        for path in MODULES:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("while True", text, path.name)
            self.assertNotIn("call_repeating", text, path.name)

    async def test_every_module_states_its_one_job(self):
        import ast

        for path in MODULES:
            if path.name != "fy_updates.py":
                self.assertTrue(ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))), path.name)


class PartFailureTests(InstallBase):
    """One broken part never takes the others with it."""

    def without(self, module):
        broken = mock.patch.dict(sys.modules, {module: None})
        broken.start()  # For the whole test, because a part loads at its first use.
        self.addCleanup(broken.stop)
        self.up = fu.Updates(self.host)
        self.host.api[releases_path()] = [rel_json("v1.3.0")]

    async def test_without_the_batch_part_a_single_update_still_works(self):
        self.without("fy_update_batch")
        self.assertEqual((await self.up.METHODS["batch_plan"](self.host, {}))["code"], "unavailable")
        self.assertEqual((await self.up.update("demo"))["version"], "1.3.0")

    async def test_without_the_apply_part_checking_still_works_and_nothing_is_installed(self):
        self.without("fy_update_apply")
        for r in (await self.up.update("demo"), await self.up.repair("demo"), await self.up.install_version("demo", "v1.3.0")):
            self.assertEqual(r["code"], "unavailable")
        r = await self.up.batch_apply(["demo"])
        self.assertEqual((r["ok"], r["failed"], r["results"][0]["state"]), (0, 1, "failed"))
        self.assertEqual((await self.up.versions("demo"))["versions"][0]["tag"], "v1.3.0")
        self.assertEqual(self.plugin_version(), "1.2.0")

    async def test_without_the_automatic_part_every_call_the_loader_makes_is_safe(self):
        self.without("fy_update_auto")
        self.up.cycled = lambda: None
        self.up.arm_autocheck()
        self.up.disarm()
        await self.up.on_panel_open()
        self.assertEqual((await self.up.METHODS["autocheck_status"](self.host, {}))["code"], "unavailable")
        self.assertEqual((await self.up.update("demo"))["version"], "1.3.0")

    async def test_without_the_companion_part_only_companions_are_refused(self):
        self.without("fy_update_companion")
        self.assertEqual((await self.up.companion_fetch("demo", "tool"))["code"], "unavailable")
        self.assertEqual((await self.up.update("demo"))["version"], "1.3.0")

    async def test_without_the_package_rules_no_plugin_is_updated_and_the_reason_is_said(self):
        """Nobody can tell then whether a plugin wants administrator rights. Framey itself can still be updated."""
        self.without("fy_pkg")
        for module in ("fy_update_apply", "fy_update_batch"):
            sys.modules.pop(module, None)
        r = await self.up.update("demo")
        self.assertEqual((r["code"], r["error"]), ("administrator", fy_update_words.RIGHT_UNKNOWN))
        row = (await self.up.METHODS["batch_plan"](self.host, {}))["items"][0]
        self.assertEqual((row["eligible"], row["reason"]), (False, fy_update_words.RIGHT_UNKNOWN))
        self.assertEqual(self.plugin_version(), "1.2.0")

    def test_a_broken_essential_part_leaves_the_loader_its_own_fallback(self):
        import importlib

        for module in ("fy_update_words", "fy_update_base", "fy_update_check", "fy_update_record"):
            with mock.patch.dict(sys.modules, {module: None}):
                sys.modules.pop("fy_updates")
                with self.assertRaises(ImportError, msg=module):
                    importlib.import_module("fy_updates")


if __name__ == "__main__":
    unittest.main()
