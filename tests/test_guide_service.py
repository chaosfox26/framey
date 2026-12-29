"""The service file in docs/using.md is the one that the Framey App writes, and its repair line works as written.

The App has a repository of its own, so the two cannot be compared here. SAME is the SHA-256 of the file the App writes
(kUnit in its src/service_file.cpp). Whoever changes one of the two changes the other, and then this number.
"""

import hashlib
import re
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

SAME = "cf627046fc5334d4bd9d85b892f899116cc5e3084076f426a50c72aa93d1cdaa"
GUIDE = (Path(__file__).resolve().parents[1] / "docs" / "using.md").read_text("utf-8")
SERVICE = re.search(r"```ini\n(\[Unit\]\nDescription=Framey\n.*?)```", GUIDE, re.DOTALL)[1]


class GuideTests(unittest.TestCase):
    def test_the_guide_shows_the_service_file_that_the_app_writes(self):
        self.assertEqual(hashlib.sha256(SERVICE.encode()).hexdigest(), SAME, "see the top of this file")

    def test_its_repair_line_brings_back_an_older_copy_with_the_plugins(self):
        found = re.search(r"^ExecStartPre=-(.*)$", SERVICE, re.MULTILINE)
        self.assertIsNotNone(found, "the guide has no repair line")
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            for name, code in (("framey", "def halfway(:\n"), ("framey.bak", "print('older')\n")):
                (home / name).mkdir()
                (home / name / "framey.py").write_text(code)
            (home / "framey" / "plugins").symlink_to("../a-disk-that-is-away")
            command = shlex.split(found[1].replace("%h", folder).replace("$$", "$"))
            subprocess.run(command, check=True, timeout=60)
            self.assertEqual((home / "framey" / "framey.py").read_text(), "print('older')\n")
            self.assertEqual(str((home / "framey" / "plugins").readlink()), "../a-disk-that-is-away")
            self.assertTrue((home / "framey.broken" / "framey.py").is_file())


if __name__ == "__main__":
    unittest.main()
