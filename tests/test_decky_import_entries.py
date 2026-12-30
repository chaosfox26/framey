"""What the import writes to the disk: only files that the package check has seen."""

import errno
import hashlib
import io
import json
import struct
import sys
import tempfile
import tracemalloc
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_pkg
import fy_update_sources
from decky_runtime import catalog, importer

BASE = (
    ("sample/plugin.json", json.dumps({"name": "Sample", "flags": []})),
    ("sample/package.json", '{"version": "1.0.0"}'),
    ("sample/dist/index.js", "export default () => ({});"),
)
MAP = "sample/dist/index.js.map"
# The start of a program for ARM, which holds nothing else.
PROGRAM = struct.pack("<4s5B7xHHIQQQIHHHHHH", b"\x7fELF", 2, 1, 1, 0, 0, 2, 183, 1, *[0] * 4, 64, *[0] * 5)


def packed(*entries):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as bundle, warnings.catch_warnings():
        warnings.simplefilter("ignore")  # zipfile warns when a name comes twice, as meant here.
        for name, data in (*BASE, *entries):
            bundle.writestr(name, data)
    return raw.getvalue()


def runnable(name):
    info = zipfile.ZipInfo(name)
    info.create_system, info.external_attr = 3, 0o100755 << 16
    return info


class ImportedFiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.plugin = Path(folder.name, "decky-sample")

    def bring_in(self, *entries):
        """Import a package. Return its own files on the disk, and what Framey noted about it."""
        data = packed(*entries)
        importer.import_plugin(data, hashlib.sha256(data).hexdigest(), self.plugin, "decky-sample")
        root = self.plugin / "vendor/decky"
        files = {path.relative_to(root).as_posix(): path for path in root.rglob("*") if path.is_file()}
        return files, json.loads((self.plugin / "decky-provenance.json").read_text())

    def test_a_program_named_as_a_map_is_not_installed(self):
        files, notes = self.bring_in((runnable(MAP), PROGRAM))
        self.assertEqual(sorted(files), ["dist/index.js", "package.json", "plugin.json"])
        self.assertEqual(sorted(notes["original_files"]), sorted(files))
        self.assertEqual(notes["left_out"], 1)

    def test_the_same_program_under_its_own_name_is_installed_and_may_run(self):
        files, notes = self.bring_in((runnable("sample/dist/tool"), PROGRAM))
        self.assertTrue(files["dist/tool"].stat().st_mode & 0o100)
        self.assertEqual(notes["left_out"], 0)

    def test_a_huge_map_is_never_unpacked(self):
        data = packed((MAP, b"\0" * 40_000_000))
        digest = hashlib.sha256(data).hexdigest()
        real, opened = zipfile.ZipFile.open, []

        def watched(archive, name, *args, **options):
            opened.append(getattr(name, "filename", name))
            return real(archive, name, *args, **options)

        zipfile.ZipFile.open = watched
        self.addCleanup(setattr, zipfile.ZipFile, "open", real)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        importer.import_plugin(data, digest, self.plugin, "decky-sample")
        self.assertLess(tracemalloc.get_traced_memory()[1], 2_000_000)
        self.assertNotIn(MAP, opened)
        self.assertLess(sum(path.stat().st_size for path in self.plugin.rglob("*")), 100_000)

    def test_a_package_shaped_like_bluetooth_is_inspected_and_imported(self):
        entries = (
            (MAP, b"x" * (fy_pkg.ENTRY_MAX + 1)),
            ("sample/main.py", "class Plugin:\n    pass\n"),
            ("sample/dist/look.css", "a {}"),
            ("sample/dist/look.css.map", "{}"),
            ("sample/world.map", "level"),
        )
        data = packed(*entries)
        self.assertEqual(catalog.inspect_archive(data, hashlib.sha256(data).hexdigest())["files"], 6)
        files, notes = self.bring_in(*entries)
        self.assertEqual(files["world.map"].read_text(), "level")
        self.assertNotIn("dist/index.js.map", files)
        self.assertNotIn("dist/look.css.map", files)
        self.assertEqual((len(files), notes["left_out"]), (6, 2))

    def test_of_two_equal_copies_the_checked_one_is_written(self):
        name = "sample/py_modules/tool.py"
        files, notes = self.bring_in((name, "VALUE = 1\n"), (runnable(name), "VALUE = 1\n"))
        self.assertEqual(files["py_modules/tool.py"].read_text(), "VALUE = 1\n")
        self.assertFalse(files["py_modules/tool.py"].stat().st_mode & 0o111)  # as the first says
        self.assertEqual(notes["left_out"], 1)

    def test_a_package_without_extras_leaves_nothing_out(self):
        self.assertEqual(self.bring_in()[1]["left_out"], 0)

    def test_a_damaged_file_is_still_refused(self):
        data = bytearray(packed(("sample/part.bin", bytes(range(256)) * 40)))
        data[data.index(b"sample/part.bin") + 20] ^= 0xFF
        with self.assertRaises(importer.ImportError) as caught:
            importer.import_plugin(
                bytes(data), hashlib.sha256(data).hexdigest(), self.plugin, "decky-sample"
            )
        self.assertEqual(caught.exception.code, "bad_package")
        self.assertFalse(self.plugin.exists())

    def failing(self, error):
        """The code of an import whose package cannot be read, for this reason."""
        with (
            mock.patch.object(catalog, "package_entries", side_effect=error),
            self.assertRaises(importer.ImportError) as caught,
        ):
            self.bring_in()
        self.assertFalse(self.plugin.exists())
        return caught.exception

    def test_a_read_error_is_not_the_fault_of_the_package(self):
        found = self.failing(OSError(errno.EIO, "made up"))
        self.assertEqual(found.code, "read_failed")
        self.assertIn("Try again", str(found))
        self.assertNotIn(found.code, fy_update_sources.REFUSED)

    def test_a_place_that_no_file_has_is_the_fault_of_the_package(self):
        found = self.failing(OSError(errno.EINVAL, "made up"))
        self.assertEqual(found.code, "bad_package")

    def test_a_package_that_changed_on_its_way_may_be_fetched_again(self):
        with self.assertRaises(importer.ImportError) as caught:
            importer.import_plugin(packed(), "0" * 64, self.plugin, "decky-sample")
        self.assertEqual(caught.exception.code, "digest_mismatch")


if __name__ == "__main__":
    unittest.main()
