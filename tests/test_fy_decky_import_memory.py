"""Importing a Decky plugin must not hold the whole unpacked package in memory at once."""

import hashlib
import io
import json
import random
import sys
import tempfile
import tracemalloc
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from decky_runtime import importer

BLOB = random.Random(5).randbytes(4_000_000)


def package():
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("p/plugin.json", json.dumps({"name": "Made up", "flags": []}))
        archive.writestr("p/package.json", json.dumps({"version": "1.0.0"}))
        archive.writestr("p/dist/index.js", "export default () => 1;")
        archive.writestr("p/data.bin", BLOB)
    return output.getvalue()


class ImportMemory(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-decky-import-memory-")
        self.addCleanup(temporary.cleanup)
        self.dest = Path(temporary.name) / "plugin"

    def bring_in(self, data):
        return importer.import_plugin(data, hashlib.sha256(data).hexdigest(), self.dest, "decky-1")

    def test_a_large_file_is_copied_in_pieces_and_arrives_whole(self):
        data = package()
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.bring_in(data)
        self.assertLess(tracemalloc.get_traced_memory()[1], 2_500_000)
        self.assertEqual((self.dest / "vendor/decky/data.bin").read_bytes(), BLOB)
        listed = json.loads((self.dest / "decky-provenance.json").read_text())["original_files"]
        self.assertEqual(listed["data.bin"], hashlib.sha256(BLOB).hexdigest())
        self.assertEqual(set(listed), {"plugin.json", "package.json", "dist/index.js", "data.bin"})

    def test_a_damaged_file_is_found_before_anything_is_written(self):
        data = bytearray(package())
        data[len(data) // 2] ^= 0xFF
        with self.assertRaises(importer.ImportError) as refused:
            self.bring_in(bytes(data))
        self.assertEqual(refused.exception.code, "bad_package")
        self.assertEqual(list(self.dest.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
