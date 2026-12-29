"""Fan Control as Framey sees it. Its own tests are in modules/fan/tests, and tools/check.py runs those too.

Fan Control is optional, so a copy without it is fine.
"""

import json
import shutil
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
