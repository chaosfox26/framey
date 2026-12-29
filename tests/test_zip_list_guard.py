"""A plugin's ZIP with a very long list of files is refused before Python reads the list.

Python's reader takes in the whole list: one of 20 MB took 180 MB of memory, more than Framey may
use. The way of a plugin's own update and of an install by address had no such limit.
"""

import io
import json
import pathlib
import struct
import sys
import tracemalloc
import unittest
import zipfile
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures" / "j")]
import fy_pkg
import jharness as H
from test_zip_long_form import long_form

COMMIT = b"0123456789abcdef0123456789abcdef01234567"


def as_from_github(comment=COMMIT, extra=()):
    """An archive as GitHub makes it: folders listed too, and the commit as its comment."""
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder in ("sample-abc/", "sample-abc/assets/"):
            archive.writestr(folder, b"")
        meta = {"id": "sample", "name": "Sample", "version": "3.0.0"}
        archive.writestr("sample-abc/plugin.json", json.dumps(meta))
        for name in ("main.js", "assets/a.txt", *extra):
            archive.writestr("sample-abc/" + name, "x")
        archive.comment = comment
    return raw.getvalue()


def short_form(entries):
    """The same entry named again and again. Its record tells the truth about how many."""
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        archive.writestr("p/plugin.json", "{}")
    data = raw.getvalue()
    end = len(data) - 22
    (start,) = struct.unpack("<L", data[end + 16 : end + 20])
    listed = data[start:end] * entries
    said = min(entries, 65535)
    record = struct.pack("<4s4H2LH", b"PK\5\6", 0, 0, said, said, len(listed), start, 0)
    return data[:start] + listed + record


class ListGuard(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy

    def both(self, data):
        """As bytes and as an open file: Framey hands over either."""
        return (data, io.BytesIO(data))

    async def test_an_archive_from_github_goes_in(self):
        for comment in (b"", COMMIT, b"c" * 65535):
            for package in self.both(as_from_github(comment)):
                with self.subTest((len(comment), type(package).__name__)):
                    _, infos, base, pid, _ = self.fy.vet(package)
                    self.assertEqual((base, pid, len(infos)), ("sample-abc/", "sample", 3))
        self.assertEqual(await self.fy.install_zip(as_from_github()), {"ok": "sample"})
        self.assertEqual((self.loader.plugins / "sample/assets/a.txt").read_text(), "x")

    async def test_as_many_files_as_allowed_go_in(self):
        names = ["f/%d" % number for number in range(self.fy.ENTRIES - 5)]
        self.assertIsInstance(self.fy.vet(as_from_github(extra=names)), tuple)
        self.assertIn("error", self.fy.vet(as_from_github(extra=[*names, "one-more"])))

    async def test_both_long_lists_are_refused_unread(self):
        never = mock.patch.object(
            zipfile, "ZipFile", side_effect=AssertionError("Python read the list")
        )
        for data in (long_form(5000), short_form(5000), short_form(70000)):
            for package in self.both(data):
                with self.subTest((len(data), type(package).__name__)), never:
                    self.assertIn("error", self.fy.vet(package))
            with never:
                self.assertIn("error", await self.fy.install_zip(data))
        self.assertFalse((self.loader.plugins / "p").exists())

    async def test_a_long_list_costs_no_memory(self):
        data = short_form(70000)
        self.fy.vet(b"")  # What it loads the first time is not the list.
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertIn("error", self.fy.vet(io.BytesIO(data)))
        self.assertLess(tracemalloc.get_traced_memory()[1], 2_000_000)

    async def test_an_older_decky_package_finds_the_name_it_calls(self):
        """It is updated apart from Framey, and called this until December 2026, always with bytes."""
        with self.assertRaises(fy_pkg.PkgError):
            fy_pkg._zip_end_ok(short_form(5000))
        self.assertIsNone(fy_pkg._zip_end_ok(as_from_github()))

    async def test_what_is_no_zip_is_still_called_so(self):
        for data in (b"", b"half a zip", as_from_github()[:200]):
            self.assertEqual(self.fy.vet(data), {"error": "not a zip"})


if __name__ == "__main__":
    unittest.main()
