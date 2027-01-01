"""A Decky helper that reaches into Steam's page by itself stays closed until Framey can ask the person."""

import json
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decky_runtime import catalog, runtime
from decky_runtime.compat import steam_door
from inside_steam import ready
from test_decky_flags import HELPER, Packages

# Made-up helpers, each with one of the ways that the real ones use.
PORT = "http://" + "127.0.0.1" + ":8080/json/version"
OPENS = {
    "the address": "URL = '%s'\n" % PORT,
    "the address by its other name": "URL = 'http://" + "localhost" + ":8080/json'\n",
    "the connection": "def find(tab):\n    return tab['webSocketDebuggerUrl']\n",
    "Decky's own way": "from injector import get_tab\n",
    "Decky's own way, inside a function": "def later():\n    import injector\n    return injector\n",
    "Decky's own way, after another part": "import json, injector\n",
    "Decky's own way, later in the line": "try: import injector\nexcept ImportError: pass\n",
    "Decky's own way, by its name": "import importlib\nimportlib.import_module('injector')\n",
}
LEAVES_ALONE = {
    "an example in a library's words": "# For example 'localhost:8080'.\n",
    "a server of its own": "URL = 'http://" + "localhost" + ":18080/'\n",
    "another part with such a name": "from my_injector import get_tab\nfrom injectors import x\nimport json, my.injector\n",
}


class SteamDoorTests(Packages):
    def test_a_helper_that_opens_it_is_not_let_in_and_the_check_says_so(self):
        for name, code in OPENS.items():
            for file in ("main.py", "py_modules/deep/part.py"):
                with self.subTest(name=name, file=file):
                    data, sha = self.package(
                        [], {file: code + (HELPER if file == "main.py" else "")}
                    )
                    self.assertTrue(catalog.inspect_archive(data, sha)["steam_door"])
                    self.assertIn(steam_door.NOTE, self.refused(data, sha))

    def test_a_python_script_without_the_ending_is_read_too(self):
        script = "#!/usr/bin/env python3\n" + OPENS["the connection"]
        data, sha = self.package([], {"bin/inject": script})
        self.assertTrue(catalog.inspect_archive(data, sha)["steam_door"])
        self.assertIn(steam_door.NOTE, self.refused(data, sha))
        data, sha = self.package([], {"bin/inject": "#!/usr/bin/env python3\nprint(1)\n"})
        root = self.bring_in(data, sha) / "vendor/decky"
        runtime.closed_door(root)
        (root / "bin/inject").write_text(script)
        with self.assertRaisesRegex(ValueError, "Steam's own pages"):
            runtime.closed_door(root)

    def test_others_are_let_in(self):
        for number, (name, code) in enumerate(LEAVES_ALONE.items()):
            with self.subTest(name=name):
                data, sha = self.package(
                    [], {"main.py": code.replace("from ", "# from ") + HELPER, "part.py": code}
                )
                self.assertFalse(catalog.inspect_archive(data, sha)["steam_door"])
                self.bring_in(data, sha, "other-%d" % number)

    def test_one_that_an_older_framey_let_in_does_not_start(self):
        data, sha = self.package([], {"py_modules/part.py": "VALUE = 1\n"})
        folder = self.bring_in(data, sha)
        root = folder / "vendor/decky"
        runtime.closed_door(root)
        (root / "py_modules/part.py").write_text(OPENS["the connection"])
        with self.assertRaisesRegex(ValueError, "Steam's own pages"):
            runtime.closed_door(root)
        with self.assertRaisesRegex(ValueError, "Steam's own pages"):
            runtime.backend_adapter(root, None)

    def test_once_framey_can_ask_it_comes_in_and_may_start(self):
        data, sha = self.package([], {"main.py": OPENS["the connection"] + HELPER})
        self.assertIn(steam_door.NOTE, self.refused(data, sha))
        with mock.patch.object(ready, "READY", True):
            root = self.bring_in(data, sha) / "vendor/decky"
            runtime.closed_door(root)
        with self.assertRaisesRegex(ValueError, "Steam's own pages"):
            runtime.closed_door(root)

    def test_a_missing_or_damaged_switch_means_that_it_cannot_ask(self):
        for damage in (
            mock.patch.object(ready, "READY", "yes"),
            mock.patch.dict(
                sys.modules, {"inside_steam": None, "inside_steam.ready": None, "fy_proto": None}
            ),
        ):
            with damage:
                self.assertIs(steam_door.framey_asks(), False)

    def test_a_helper_s_own_process_finds_the_switch_by_its_place(self):
        """There Framey's folder is not where Python looks for parts, so that a plugin cannot get at it by a name."""
        core = self.base / "core"
        (core / "inside_steam").mkdir(parents=True)
        (core / "fy_proto.py").write_text("")
        look = """
            import sys
            sys.path.insert(0, sys.argv[1]); import fy_proto; sys.path.remove(sys.argv[1])
            sys.path.insert(0, sys.argv[2]); import steam_door; print(steam_door.framey_asks())
        """
        folder = Path(steam_door.__file__).parent
        for text, said in (
            ("READY = True\n", "True"),
            ("READY = False\n", "False"),
            ("READY =", "False"),
            (None, "False"),
        ):
            file = core / "inside_steam/ready.py"
            file.unlink(missing_ok=True)
            if text:
                file.write_text(text)
            command = [sys.executable, "-I", "-B", "-c", textwrap.dedent(look), core, folder]
            run = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual((run.stdout.strip(), run.stderr), (said, ""), text)

    def test_the_words_say_what_and_why(self):
        self.assertIn(
            "It looks as if its helper changes Steam's own pages by itself", steam_door.NOTE
        )
        self.assertIn("ask you", steam_door.NOTE)
        self.assertLess(len(steam_door.NOTE), 200)
        self.assertNotIn("8080", json.dumps(steam_door.NOTE))


if __name__ == "__main__":
    unittest.main()
