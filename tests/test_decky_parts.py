"""Python parts that a Decky helper expects and this system may lack, lent by Framey."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from decky_runtime.compat import decky_backend

PARTS = ROOT / "decky_runtime/compat/parts"


def tree(folder):
    return sorted(str(path) for path in folder.rglob("*"))


class LentParts(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        # Another copy of click on this computer must not decide these tests.
        self.path, self.modules = list(sys.path), set(sys.modules)
        self.assertNotIn("click", sys.modules)

    async def started(self, source, **extra):
        root = self.base / "original"
        root.mkdir()
        (root / "plugin.json").write_text(json.dumps({"name": "Twin", "flags": [], "api_version": 1}))
        for name, text in {"main.py": source, **extra}.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(text))
        backend = decky_backend.DeckyBackend(root, *(self.base / n for n in ("config", "data", "logs")))
        self.addAsyncCleanup(backend.stop)
        await backend.start()
        return backend

    async def test_a_helper_that_uses_click_for_a_folder_starts(self):
        before = tree(ROOT / "decky_runtime")
        backend = await self.started(
            """
            from click import get_app_dir
            class Plugin:
                async def where(self): return get_app_dir("Two Words")
            """
        )
        where = await backend.call("where", [])
        config = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        self.assertEqual(where, os.path.join(config, "two-words"))
        await backend.stop()
        self.assertEqual(tree(ROOT / "decky_runtime"), before)  # One stray file makes Framey refuse it.
        self.assertNotIn("click", sys.modules)
        self.assertEqual(sys.path, self.path)
        with self.assertRaises(ImportError):
            __import__("click")

    async def test_deckys_own_folder_is_there_and_belongs_to_the_plugin(self):
        backend = await self.started(
            """
            import decky, os
            from settings import SettingsManager
            kept = SettingsManager("twin", os.path.join(decky.DECKY_HOME, "settings"))
            class Plugin:
                async def look(self):
                    os.mkdir(os.path.join(decky.DECKY_HOME, "sounds"))
                    kept.setSetting("a", 1)
                    return [decky.DECKY_HOME, os.environ["DECKY_HOME"], sorted(os.listdir(decky.DECKY_HOME))]
            """
        )
        home = str(self.base / "data/decky-home")
        self.assertEqual(await backend.call("look", []), [home, home, ["data", "logs", "settings", "sounds"]])
        self.assertEqual(json.loads((self.base / "data/decky-home/settings/twin.json").read_text()), {"a": 1})
        self.assertFalse((self.base / "legacy-decky").exists())

    async def test_a_plugin_can_watch_a_folder_with_watchdog(self):
        backend = await self.started(
            """
            import os
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
            class Seen(FileSystemEventHandler):
                def __init__(self): self.what = []
                def on_modified(self, event): self.what.append(["modified", event.src_path, event.is_directory])
                def on_created(self, event): self.what.append(["created", event.src_path, event.is_directory])
                def on_deleted(self, event): raise OSError("a handler's own fault")
            class Plugin:
                async def start(self, folder):
                    self.seen, self.observer = Seen(), Observer()
                    self.observer.schedule(self.seen, folder, recursive=True)
                    self.observer.start()
                async def look(self): return self.seen.what
                async def end(self):
                    self.observer.stop()
                    self.observer.join(5)
                    return self.observer.is_alive()
            """
        )
        folder = self.base / "themes"
        (folder / "one").mkdir(parents=True)
        style = folder / "one/shared.css"
        style.write_text("a")
        gone = folder / "gone.css"
        gone.write_text("a")
        with mock.patch.object(sys.modules["watchdog.observers"], "PAUSE", 0.02):
            await backend.call("start", [str(folder)])
            gone.unlink()
            await asyncio.sleep(0.1)
            style.write_text("longer")
            (folder / "two.css").write_text("b")
            for _ in range(200):
                seen = await backend.call("look", [])
                if ["modified", str(style), False] in seen and ["created", str(folder / "two.css"), False] in seen:
                    break
                await asyncio.sleep(0.02)
            else:
                self.fail(seen)
            self.assertFalse(await backend.call("end", []))
        await backend.stop()
        self.assertFalse([name for name in sys.modules if name.split(".")[0] == "watchdog"])

    async def test_a_plugins_own_click_comes_first(self):
        own = {"py_modules/click/__init__.py": "NAME = 'its own'\n"}
        source = """
            import click
            class Plugin:
                async def name(self): return click.NAME
            """
        self.assertEqual(await (await self.started(source, **own)).call("name", []), "its own")

    async def test_a_click_from_a_folder_the_plugin_adds_itself_comes_first(self):
        source = """
            import os, sys
            sys.path.append(os.path.join(os.path.dirname(__file__), "deps"))
            import click
            class Plugin:
                async def name(self): return click.NAME
            """
        backend = await self.started(source, **{"deps/click.py": "NAME = 'added'\n"})
        self.assertEqual(await backend.call("name", []), "added")

    async def test_a_part_that_framey_lacks_is_named(self):
        with self.assertRaisesRegex(ImportError, "cannot import name 'command' from 'click'"):
            await self.started("from click import command\nclass Plugin: pass\n")
        self.assertNotIn("click", sys.modules)

    async def test_an_unknown_module_is_still_missing(self):
        with self.assertRaisesRegex(ModuleNotFoundError, "no_such_part"):
            await self.started("import no_such_part\nclass Plugin: pass\n")


class Folders(unittest.TestCase):
    def folder(self, *args, platform="linux", **env):
        script = (
            "import runpy, sys; sys.platform = %r; "
            "print(runpy.run_path(%r)['get_app_dir'](*%r), end='')"
            % (platform, str(PARTS / "click.py"), args)
        )
        run = subprocess.run(
            [sys.executable, "-I", "-B", "-c", script],
            env={"HOME": "/made/up", **env},
            capture_output=True,
            text=True,
            check=True,
        )
        return run.stdout

    def test_the_folder_is_where_click_would_put_it(self):
        self.assertEqual(self.folder("Foo Bar"), "/made/up/.config/foo-bar")
        self.assertEqual(self.folder("Foo Bar", XDG_CONFIG_HOME="/other"), "/other/foo-bar")
        self.assertEqual(self.folder("Foo Bar", True, True), "/made/up/.foo-bar")


if __name__ == "__main__":
    unittest.main()
