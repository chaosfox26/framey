"""What Framey keeps in memory: only the parts it needs."""

import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fy_update_news

ROOT = Path(__file__).resolve().parent.parent
# Parts for downloads, packages and installs. They took 2.5 MB after the first look at the window.
HEAVY = {
    "email", "fy_catalog_format", "fy_net", "fy_pkg", "fy_update_apply", "fy_update_auto", "fy_update_batch",
    "fy_update_companion", "http.client", "zipfile",
}  # fmt: skip

ASK = """
import asyncio, json, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import fy_update_news, fy_updates
home = Path(sys.argv[2])
kept = {"updates": {"plugins": {"sample": {"latest": "b" * 7, "state": "update"}}}}
host = SimpleNamespace(
    PLUGINS=home, updates=None, settings=lambda: kept, save=kept.update, log=print, push_badge=None,
    manifests=lambda: [{"id": "sample", "name": "Sample"}], plugin_dir=lambda pid: home / pid,
)
host.upd = lambda: fy_updates.shared(host)
async def ask():
    return [await fy_update_news.METHODS[name](host, None) for name in ("update_ask", "update_news")]
found = asyncio.run(ask())
host.upd().disarm()
print(json.dumps([found, sorted(sys.modules)]))
"""


class Light(unittest.TestCase):
    def test_the_questions_of_an_opening_window_load_nothing_for_downloads_or_installs(self):
        with tempfile.TemporaryDirectory() as folder:
            plugin = Path(folder) / "sample"
            plugin.mkdir()
            source = {
                "repository": "https://github.com/example/plugins",
                "commit": "a" * 40,
                "path": "sample",
            }
            (plugin / ".catalog.json").write_text(
                json.dumps({"v": 1, "id": "sample", "source": source})
            )
            done = subprocess.run(
                [sys.executable, "-B", "-c", ASK, str(ROOT), folder],
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        (ask, news), loaded = json.loads(done.stdout.splitlines()[-1])
        self.assertEqual(ask, {"ask": True})
        self.assertEqual((news["n"], news["plugins"], news["store"]), (1, ["sample"], ["sample"]))
        self.assertEqual(HEAVY & set(loaded), set())

    def test_without_a_plugin_from_a_store_the_look_for_updates_does_not_load_the_store(self):
        with tempfile.TemporaryDirectory() as folder:
            host = SimpleNamespace(PLUGINS=Path(folder), use=mock.Mock())
            self.assertEqual(asyncio.run(fy_update_news.from_store(host, [{"id": "sample"}])), {})
        host.use.assert_not_called()


if __name__ == "__main__":
    unittest.main()
