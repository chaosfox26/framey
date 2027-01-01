"""Old files and `helpers`, from a real plugin's start in its own process to the page that is told about it."""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from decky_runtime import runtime
from test_decky_backend_limits import ImportedCase  # Real importer, supervisor, workers.

PLUGIN = """
import os
import decky
from helpers import get_homebrew_path
from settings import SettingsManager
settings = SettingsManager("settings", decky.DECKY_PLUGIN_SETTINGS_DIR)
class Plugin:
    async def _migration(self):
        decky.migrate_settings(os.path.join(decky.DECKY_USER_HOME, ".config", "example"))
    async def _main(self):
        settings.read()
    async def ping(self):
        return [settings.getSetting("mine"), get_homebrew_path() == decky.DECKY_HOME]
"""
NEWS = "decky.framey.news"


class OldFiles(ImportedCase):
    def news(self):
        return [e["payload"] for e in self.supervisor.events.take(99) if e["name"] == NEWS]

    async def test_the_old_settings_count_and_a_page_is_told_until_it_has_shown_it(self):
        old = Path(self.host.HOME, ".config/example")
        old.mkdir(parents=True)
        (old / "settings.json").write_text('{"mine": "from before"}')
        self.install("one", PLUGIN)
        for _ in range(2):  # Also after another start, because no page has said that it shows it.
            self.assertEqual(await self.call("one", "ping"), ["from before", True])
            await self.call("one", "ping")
            (said,) = self.news()
            self.assertRegex(said, r"A copy is in ~/\S+/older-files\.$")
            await self.supervisor.stop("one", "idle")
        self.assertFalse(old.exists())
        await self.supervisor.call("one", "framey_news", {"heard": True})
        await self.supervisor.stop("one", "idle")
        await self.call("one", "ping")
        self.assertEqual(self.news(), [])

    async def test_a_plugin_without_old_files_says_nothing_and_gets_no_folder(self):
        self.install("one", PLUGIN)
        self.assertEqual(await self.call("one", "ping"), [None, True])
        self.assertEqual(self.news(), [])
        self.assertEqual([*Path(self.host.HOME).rglob("older-files")], [])


class Downloads(unittest.TestCase):
    def test_helpers_download_with_frameys_own(self):
        fy = types.SimpleNamespace(
            PLUGIN="example",
            dirs=types.SimpleNamespace(config="/x/config", data="/x/data", logs="/x/logs"),
            log=mock.Mock(),
            events=mock.Mock(),
            download=mock.Mock(),
        )
        self.assertIs(runtime._BackendAdapter(Path("/x/p"), fy)._bridge._download, fy.download)
        del fy.download
        self.assertIsNone(runtime._BackendAdapter(Path("/x/p"), fy)._bridge._download)


if __name__ == "__main__":
    unittest.main()
