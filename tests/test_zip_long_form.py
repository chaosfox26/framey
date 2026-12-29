"""The long form of a ZIP's list (ZIP64) is refused before Python reads the list.

Framey limits the list by the short record at the end of the file. With the long form Python
follows another record, which can name a far longer list, so the limit would not hold.
"""

import hashlib
import io
import struct
import sys
import tempfile
import tracemalloc
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_pkg
from decky_runtime import package
from fy_catalog import CatalogError


def long_form(files=3, comment=b""):
    """A made-up ZIP whose short record names three files, and whose long one names all of them."""
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        for number in range(files):
            archive.writestr("p/%d.txt" % number, "x")
    data = raw.getvalue()
    end = len(data) - 22
    size, start = struct.unpack("<LL", data[end + 12 : end + 20])
    long = struct.pack("<4sQ2H2L4Q", b"PK\6\6", 44, 45, 45, 0, 0, files, files, size, start)
    locator = struct.pack("<4sLQL", b"PK\6\7", 0, end, 1)
    short = struct.pack("<4s4H2LH", b"PK\5\6", 0, 0, 3, 3, 150, start, len(comment))
    return data[:end] + long + locator + short + comment


# The longest comment pushes the record to the edge of what is read from the end of the file.
COMMENTS = (b"", b"made up", b"c" * 65535)


class LongForm(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.never = mock.patch.object(
            zipfile, "ZipFile", side_effect=AssertionError("Python read the list")
        )

    def test_python_would_follow_the_long_record(self):
        with zipfile.ZipFile(io.BytesIO(long_form(5000))) as archive:
            self.assertEqual(len(archive.infolist()), 5000)

    def test_framey_packages_companions_and_store_plugins_refuse_it(self):
        for comment in COMMENTS:
            data = long_form(5000, comment)
            with self.subTest(len(comment)), self.never:
                with self.assertRaisesRegex(fy_pkg.PkgError, "long form") as refused:
                    fy_pkg.safe_extract_zip(data, self.folder / "out")
                self.assertEqual(refused.exception.code, "bad_archive")
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_decky_packages_refuse_it_from_the_disk_and_from_memory(self):
        for comment in COMMENTS:
            data = long_form(5000, comment)
            file = self.folder / "package.zip"
            file.write_bytes(data)
            for source in (file, data):
                with self.subTest((len(comment), type(source).__name__)), self.never:
                    with self.assertRaisesRegex(CatalogError, "long form"):
                        package.verify(source, hashlib.sha256(data).hexdigest())

    def test_a_long_list_costs_no_memory(self):
        data = long_form(60000)
        sha = hashlib.sha256(data).hexdigest()
        file = self.folder / "package.zip"
        file.write_bytes(data)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        with self.assertRaises(CatalogError):
            package.verify(file, sha)
        self.assertLess(tracemalloc.get_traced_memory()[1], 2_000_000)

    def test_an_ordinary_package_with_a_comment_still_goes_in(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            archive.writestr("a.txt", "PK\6\7 in a file is only text")
            archive.comment = b"c" * 65535
        self.assertEqual(fy_pkg.safe_extract_zip(raw.getvalue(), self.folder / "out"), ["a.txt"])


if __name__ == "__main__":
    unittest.main()
