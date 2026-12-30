"""Which files of a Decky package may run: marked ones, and scripts for an interpreter of the system."""

import hashlib
import json
import stat
import struct
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decky_runtime import catalog, importer, renewal
from test_decky_flags import Packages

SCRIPT = "#!/bin/sh\necho done\n"
# The start of a program for ARM, which holds nothing else.
PROGRAM = struct.pack(
    "<4s5B7xHHIQQQIHHHHHH", b"\x7fELF", 2, 1, 1, 0, 0, 2, 183, 1, *[0] * 4, 64, *[0] * 5
)
GOOD = (
    "#!/bin/sh",
    "#! /bin/bash",
    "#!/usr/bin/bash -eu",
    "#!/usr/bin/python3 -I",
    "#!/usr/bin/env bash",
    "#!/usr/bin/env python3",
)
# Each would hand the start to a file of the package, or to a program that starts whatever it is told.
BAD = (
    "#!tool",
    "#!./tool",
    "#!/tmp/tool",
    "#!/bin/../tmp/tool",
    "#!/usr/bin/../../tmp/sh",
    "#!/usr/local/bin/sh",
    "#!/home/" + "someone/bin/sh",
    "#!/bin/sh ./tool",
    "#!/bin/sh -c ./tool",
    "#!/usr/bin/python3 -mtool",
    "#!/bin/sh -c\t./tool",
    "#!/usr/bin/env ./tool",
    "#!/usr/bin/env tool",
    "#!/usr/bin/env -S ./tool",
    "#!/usr/bin/env PATH=. sh",
    "#!/usr/bin/env",
    "#!/usr/bin/setsid ./tool",
    "#!/usr/bin/timeout",
    "#!/lib/ld-linux-aarch64.so.1 ./tool",
    "#!/usr/bin/sudo sh",
    "#!/bin/sh\0./tool",
    "#!/bin/sh\r",
    "#!/bin/sh " + " " * 300,
    "#!",
)


class ScriptTests(Packages):
    def mode(self, folder, name):
        return stat.S_IMODE((folder / "vendor/decky" / name).stat().st_mode)

    def test_an_unmarked_script_for_the_systems_interpreter_runs(self):
        data, sha = self.package(
            [], {"on.sh": SCRIPT, "notes.txt": "#1 of the notes\n", "empty": ""}
        )
        folder = self.bring_in(data, sha)
        path = folder / "vendor/decky/on.sh"
        self.assertEqual(subprocess.run([path], capture_output=True, text=True).stdout, "done\n")
        for name in ("notes.txt", "empty", "main.py", "dist/index.js", "plugin.json"):
            self.assertEqual(self.mode(folder, name) & 0o111, 0, name)

    def test_only_the_systems_interpreters_count(self):
        lines = {"good/%d" % n: line for n, line in enumerate(GOOD)}
        lines.update({"bad/%d" % n: line for n, line in enumerate(BAD)})
        data, sha = self.package([], {name: line + "\necho\n" for name, line in lines.items()})
        folder = self.bring_in(data, sha)
        for name, line in lines.items():
            with self.subTest(line=line):
                self.assertEqual(bool(self.mode(folder, name) & 0o111), name.startswith("good/"))

    def test_a_bundled_program_stays_refused_beside_a_script_that_names_it(self):
        # As text, its number for the processor is no longer the one of this headset.
        for name in ("tool", "on.sh"):
            with self.subTest(name=name):
                files = {"start.sh": "#!/bin/sh\n./tool\n", name: PROGRAM.decode("latin-1")}
                data, sha = self.package([], files)
                self.assertIn("cannot run", self.refused(data, sha))

    def test_only_the_bytes_that_were_checked_get_the_right(self):
        data, sha = self.package([], {"on.sh": SCRIPT, "off.sh": SCRIPT})
        folder = self.bring_in(data, sha)
        root = folder / "vendor/decky"
        listed = json.loads((folder / "decky-provenance.json").read_text())["original_files"]
        self.assertEqual(hashlib.sha256((root / "on.sh").read_bytes()).hexdigest(), listed["on.sh"])
        (root / "on.sh").unlink()
        for name in ("on.sh", "new.sh"):
            (root / name).write_text(SCRIPT)
        renewal.renew(folder)
        for name in ("on.sh", "new.sh"):
            self.assertEqual(self.mode(folder, name) & 0o111, 0, name)
        self.assertEqual(self.mode(folder, "off.sh"), 0o755)

    def test_a_link_to_a_script_is_refused(self):
        data, sha = self.package([], {"on.sh": SCRIPT, "link.sh": "on.sh"}, links=["link.sh"])
        with self.assertRaisesRegex(importer.ImportError, "could not be verified"):
            importer.inspect_package(data, sha)

    def test_a_script_gets_the_ordinary_right_only_and_administrators_stay_refused(self):
        script = "#!/bin/sh\nsudo id\n"
        data, sha = self.package(["root"], {"on.sh": script})
        self.assertIn("administrator rights", self.refused(data, sha))
        data, sha = self.package([], {"on.sh": script})
        self.assertEqual(self.mode(self.bring_in(data, sha), "on.sh"), 0o755)

    def test_the_check_before_an_import_counts_the_scripts_that_will_run(self):
        files = {"on.sh": SCRIPT, "marked.sh": SCRIPT, "own.sh": "#!./tool\n", "notes.txt": "x"}
        data, sha = self.package([], files, runnable=["marked.sh"])
        found = catalog.inspect_archive(data, sha)
        self.assertEqual(found["own_scripts"], 2)
        folder = self.bring_in(data, sha)
        self.assertEqual(sum(bool(self.mode(folder, name) & 0o111) for name in files), 2)
        data, sha = self.package([])
        self.assertEqual(catalog.inspect_archive(data, sha)["own_scripts"], 0)

    def test_a_marked_shell_file_without_a_first_line_is_counted_too(self):
        files = {"run.sh": "echo done\n", "unmarked.sh": "echo no\n", "part.py": "", ".keep": ""}
        data, sha = self.package([], files, runnable=["run.sh", "part.py", ".keep"])
        self.assertEqual(catalog.inspect_archive(data, sha)["own_scripts"], 1)
        self.assertEqual(self.mode(self.bring_in(data, sha), "run.sh"), 0o755)


if __name__ == "__main__":
    unittest.main()
