"""A plugin's worker gets nothing from sudo, because Linux itself refuses.

This proves something only where sudo would otherwise say yes, as on GitHub. The test room
replaces sudo by a program that always says no, so there the test is skipped.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import offline
import test_fy_supervisor as supervisor

ASK = """
import subprocess


def call(method, arg):
    asked = ["env", "LC_ALL=C", "sudo", "-n", "true"]
    done = subprocess.run(asked, capture_output=True, text=True, timeout=5)
    return [done.returncode, done.stderr]
"""


@unittest.skipIf(offline.inside(), "the test room's sudo always refuses")
class Sudo(supervisor.SupCase):
    async def test_sudo_refuses_because_a_plugin_may_gain_nothing(self):
        folder, _ = self.reg("sample", "sudo")
        (Path(folder) / "backend.py").write_text(ASK)
        code, said = await self.sup.call("sample", "ask", None)
        self.assertNotEqual(code, 0)
        self.assertIn('"no new privileges" flag is set', said)


if __name__ == "__main__":
    unittest.main()
