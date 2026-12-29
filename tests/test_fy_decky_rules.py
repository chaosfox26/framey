"""The Decky rules stand on their own: helpers load only them, and every part shares them."""

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT)]
import fy_decky_manager
import fy_decky_package
import fy_decky_runtime
import fy_decky_update
from optional_backend_fixture import install_runtime, unlock

FILES = {"__init__.py": b"", "runtime.py": b"ABI = 1\n"}
ALONE = """
import importlib.util, json, sys
before = set(sys.modules)
spec = importlib.util.spec_from_file_location("only_the_rules", sys.argv[1])
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)
descriptor = json.loads(sys.argv[2])
manifest = rules.validate_worker_descriptor(descriptor, home=sys.argv[3])
print(manifest["version"], sorted(n for n in set(sys.modules) - before if n.startswith("fy")))
"""
HELPER = """
import json, sys
sys.path.insert(0, sys.argv[1])
import fy_sdk
try:
    print(fy_sdk.validate_decky_runtime_descriptor(json.loads(sys.argv[2]))["version"])
except fy_sdk.FrameyApiError as error:
    print(error.code)
print(sorted(n for n in sys.modules if "decky" in n))
"""


class RulesAlone(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.descriptor = install_runtime(self.home, FILES)
        self.addCleanup(unlock, self.descriptor["root"])
        self.folder = Path(temporary.name) / "worker"
        self.folder.mkdir()

    def ask(self, program, *words):
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", program, *map(str, words)],
            env={"HOME": str(self.home)},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.split("\n")[:-1]

    def copy(self, *names):
        for name in names:
            shutil.copy(ROOT / name, self.folder / name)

    def test_the_rules_need_no_other_part_of_framey(self):
        self.copy("fy_decky_rules.py")
        said = self.ask(
            ALONE, self.folder / "fy_decky_rules.py", json.dumps(self.descriptor), self.home
        )
        self.assertEqual(said, ["0.1.0 []"])

    def test_a_helper_loads_the_rules_and_not_the_service(self):
        self.copy("fy_sdk.py", "fy_store.py", "fy_decky_rules.py")
        version, loaded = self.ask(HELPER, self.folder, json.dumps(self.descriptor))
        self.assertEqual(version, "0.1.0")
        self.assertNotIn("fy_decky_runtime", loaded)

    def test_a_helper_without_the_rules_is_refused(self):
        self.copy("fy_sdk.py", "fy_store.py")
        refused, _ = self.ask(HELPER, self.folder, json.dumps(self.descriptor))
        self.assertEqual(refused, "runtime_unavailable")


class SharedRules(unittest.TestCase):
    def test_all_four_parts_ask_the_same_rules(self):
        import fy_decky_rules

        for part in (fy_decky_manager, fy_decky_package, fy_decky_runtime, fy_decky_update):
            self.assertIs(part.rules, fy_decky_rules, part.__name__)

    def test_an_error_is_the_same_kind_by_either_name(self):
        import fy_decky_rules

        self.assertIs(fy_decky_runtime.RuntimeError, fy_decky_rules.RuntimeError)
        with self.assertRaises(fy_decky_runtime.RuntimeError):
            fy_decky_package.release(b"{}")

    def test_the_service_offers_what_others_use(self):
        import fy_decky_rules

        for name in ("METADATA_URL", "verify_revision", "validate_worker_descriptor"):
            self.assertIs(getattr(fy_decky_runtime, name), getattr(fy_decky_rules, name), name)


class StopDuringADownload(unittest.TestCase):
    def test_a_late_answer_after_framey_has_stopped_is_not_an_error(self):
        asked, answer, trouble = threading.Event(), threading.Event(), []

        class Host:
            def fetch(self, *_):
                asked.set()
                answer.wait(30)
                return b"late"

        with tempfile.TemporaryDirectory() as folder:
            host = Host()
            host.HOME = Path(folder)
            host.CONF = host.HOME / ".config/framey/settings.json"

            async def begin():
                manager = fy_decky_manager.Manager(host)
                waiting = asyncio.create_task(manager.fetch("https://example.com/x", 10))
                await asyncio.to_thread(asked.wait, 30)
                waiting.cancel()
                return manager

            with mock.patch.object(threading, "excepthook", trouble.append):
                manager = asyncio.run(begin())
                answer.set()
                for thread in manager.requests:
                    thread.join(30)
        self.assertEqual(trouble, [])


if __name__ == "__main__":
    unittest.main()
