"""Runs Fan Control's own tests with Framey's. Fan Control is optional, so a copy without it is fine."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "fixtures" / "a"))

import fy_pkg
import harness

FAN = ROOT / "modules" / "fan"


@unittest.skipUnless(FAN.is_dir(), "this copy of Framey has no Fan Control module")
class FanModule(unittest.TestCase):
    def test_its_own_tests_pass(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=FAN,
            env={k: v for k, v in os.environ.items() if k != "LD_PRELOAD"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=300,
        )
        self.assertEqual(result.returncode, 0, result.stdout[-4000:])
        self.assertNotIn("Ran 0 tests", result.stdout)
        skipped = [line for line in result.stdout.splitlines() if " ... skipped " in line]
        if skipped:  # the others passed, but safety tests that did not run must not look like a pass
            self.skipTest("%d of Fan Control's own tests did NOT run:\n%s" % (len(skipped), "\n".join(skipped)))

    def test_framey_does_not_depend_on_it(self):
        listed = (ROOT / "core-files.txt").read_text().split()
        self.assertEqual([name for name in listed if name.startswith("modules/")], [])

    def test_framey_accepts_it_as_a_plugin_with_a_protected_part(self):
        checked = fy_pkg.normalize_manifest(json.loads((FAN / "plugin.json").read_text()))
        self.assertTrue(checked["ok"], checked["errors"])
        self.assertEqual(checked["value"]["id"], "fan")
        self.assertEqual(checked["value"]["privileged"]["helper"], "/etc/frame-fan/update-helper")

    def test_its_backend_answers_in_framey_s_own_worker(self):
        """Only asks for the state, which reads and never writes."""
        root = Path(tempfile.mkdtemp(prefix="fyh-"))
        self.addCleanup(shutil.rmtree, str(root), True)
        for name in ("fy_worker.py", "fy_proto.py", "fy_sdk.py", "fy_store.py"):
            shutil.copy(ROOT / name, root / name)
        wire = harness.Wire(root)
        self.addCleanup(wire.close)
        start = harness.startup_message(1, "fan", FAN / "backend.py", root)
        start["meta"] = {"id": "fan", "version": "1.0.0", "plugin_dir": str(FAN)}
        self.assertTrue(wire.request(start)["ok"])
        reply = wire.request({"op": "call", "id": 2, "method": "get", "arg": None})
        self.assertTrue(reply["ok"], reply)
        self.assertEqual([p["name"] for p in reply["result"]["profiles"][:4]], ["Stock", "Cool", "Cooler", "100%"])
        self.assertIn(reply["result"]["control"], ("ours", "valve", "none", "unknown"))


if __name__ == "__main__":
    unittest.main()
