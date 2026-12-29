"""A Decky helper that reaches into Steam's page by itself stays closed until Framey can ask the person."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decky_runtime import catalog, importer, runtime
from decky_runtime.compat import steam_door
from test_decky_flags import HELPER, Packages

# Made-up helpers, each with one of the ways that the real ones use.
PORT = "http://" + "127.0.0.1" + ":8080/json/version"
OPENS = {
    "the address": "URL = '%s'\n" % PORT,
    "the address by its other name": "URL = 'http://" + "localhost" + ":8080/json'\n",
    "the connection": "def find(tab):\n    return tab['webSocketDebuggerUrl']\n",
    "Decky's own way": "from injector import get_tab\n",
    "Decky's own way, inside a function": "def later():\n    import injector\n    return injector\n",
}
LEAVES_ALONE = {
    "an example in a library's words": "# For example 'localhost:8080'.\n",
    "a server of its own": "URL = 'http://" + "localhost" + ":18080/'\n",
    "another part with such a name": "from my_injector import get_tab\nfrom injectors import x\n",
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

    def test_the_words_say_what_and_why(self):
        self.assertIn("It looks as if its helper changes Steam's own pages by itself", steam_door.NOTE)
        self.assertIn("ask you", steam_door.NOTE)
        self.assertLess(len(steam_door.NOTE), 200)
        self.assertNotIn("8080", json.dumps(steam_door.NOTE))


if __name__ == "__main__":
    unittest.main()
