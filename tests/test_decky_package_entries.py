"""Which files of a Decky package count: notes for developers do not, equal repeats count once."""

import contextlib
import hashlib
import io
import json
import stat
import sys
import tracemalloc
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_pkg
from decky_runtime import catalog

BASE = [
    ("sample/plugin.json", json.dumps({"name": "Sample", "flags": []})),
    ("sample/package.json", '{"version": "1.0.0"}'),
    ("sample/dist/index.js", "export default () => ({});"),
]
UNPACKED = 5_000_000
BIG = b"x" * (UNPACKED + 1)


def packed(*entries):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as bundle, warnings.catch_warnings():
        warnings.simplefilter("ignore")  # zipfile warns when a name comes twice, as meant here.
        for name, data in (*BASE, *entries):
            bundle.writestr(name, data)
    return raw.getvalue()


def inspect(data):
    return catalog.inspect_archive(data, hashlib.sha256(data).hexdigest())


def special(name, mode):
    info = zipfile.ZipInfo(name)
    info.create_system, info.external_attr = 3, mode << 16
    return info


class PackageCase(unittest.TestCase):
    def setUp(self):
        # The real limit is 150 MB. The rule is the same, and the tests stay small.
        patched = mock.patch.object(catalog.package, "UNPACKED_MAX", UNPACKED)
        patched.start()
        self.addCleanup(patched.stop)

    def refused(self, *entries):
        with self.assertRaises(catalog.CatalogError) as caught:
            inspect(packed(*entries))
        self.assertEqual(caught.exception.code, "bad_archive")

    def names(self, *entries):
        with zipfile.ZipFile(io.BytesIO(packed(*entries))) as archive:
            return sorted(catalog.package_entries(archive))


class SampleProgram(PackageCase):
    """Decky's template for plugins has a program that only says hello. Some makers left it in."""

    HELLO = b"\x7fELF\x02\x01\x01" + bytes(9) + b"\x02\x00\x3e\x00\x01\x00\x00\x00" + bytes(28)
    HELLO += b"\x40\x00" + bytes(10)

    def setUp(self):
        known = mock.patch.object(catalog, "SAMPLES", {hashlib.sha256(self.HELLO).hexdigest()})
        known.start()
        self.addCleanup(known.stop)

    def count(self, *entries):
        return inspect(packed(*entries))["native_binary_count"]

    def test_the_known_sample_is_no_reason_to_refuse_a_plugin(self):
        self.assertEqual(self.count(("sample/bin/hello", self.HELLO)), 0)

    def test_any_other_program_still_is(self):
        self.assertEqual(self.count(("sample/bin/hello", self.HELLO + b"!")), 1)
        self.assertEqual(self.count(("sample/bin/a", self.HELLO), ("sample/bin/b", self.HELLO + b"x")), 1)

    def test_a_large_program_is_not_read_to_find_out(self):
        large = self.HELLO + bytes(catalog.SAMPLE_MAX)
        with mock.patch.object(catalog, "SAMPLES", {hashlib.sha256(large).hexdigest()}):
            self.assertEqual(self.count(("sample/bin/hello", large)), 1)


class DeveloperNotes(PackageCase):
    def test_a_large_map_beside_its_script_or_style_does_not_count(self):
        result = inspect(
            packed(
                ("sample/dist/index.js.map", BIG),
                ("sample/dist/look.css", "a{}"),
                ("sample/dist/look.css.map", BIG),
            )
        )
        self.assertEqual(result["files"], 4)

    def test_a_map_that_belongs_to_nothing_is_the_plugins_own(self):
        own = (
            "sample/world.map",
            "sample/dist/gone.js.map",
            "sample/data.bin",
            "sample/data.bin.map",
        )
        self.assertEqual(self.names(*((name, "level") for name in own))[:2], ["data.bin", "data.bin.map"])
        self.assertIn("world.map", self.names(*((name, "level") for name in own)))
        self.assertIn("dist/gone.js.map", self.names(*((name, "level") for name in own)))
        self.refused(("sample/world.map", BIG))

    def test_a_folder_does_not_make_a_map_a_note(self):
        entries = (("sample/tools.js/", ""), ("sample/tools.js.map", "level"))
        self.assertIn("tools.js.map", self.names(*entries))

    def test_a_note_still_has_to_be_an_ordinary_file(self):
        name = "sample/dist/index.js.map"
        self.refused((special(name, stat.S_IFLNK | 0o777), "index.js"))
        locked = bytearray(packed((name, "note")))
        for mark, place in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            at = locked.rfind(mark) + place
            locked[at] |= 1  # says that the entry is encrypted
        with self.assertRaises(catalog.CatalogError):
            inspect(bytes(locked))
        self.refused(("sample/../dist/index.js", ""), ("sample/../dist/index.js.map", ""))

    def test_notes_still_count_as_entries(self):
        pairs = [
            (f"sample/dist/{n}{end}", "") for n in range(fy_pkg.ENTRIES // 2) for end in (".js", ".js.map")
        ]
        self.refused(*pairs)
        inspect(packed(*pairs[: fy_pkg.ENTRIES - len(BASE)]))


class Repeats(PackageCase):
    def test_equal_repeats_count_once(self):
        again = ("sample/py_modules/feed.py", "VALUE = 1\n")
        folder = ("sample/py_modules/", "")
        self.assertEqual(
            self.names(folder, again, folder, again, again),
            ["dist/index.js", "package.json", "plugin.json", "py_modules/feed.py"],
        )
        self.assertEqual(inspect(packed(folder, again, folder, again))["files"], 4)

    def test_repeats_that_differ_are_refused(self):
        name = "sample/py_modules/feed.py"
        self.refused((name, "VALUE = 1\n"), (name, "VALUE = 2\n"))
        self.refused((name, "VALUE = 1\n"), (name, "VALUE = 10\n"))
        self.refused((name, "VALUE = 1\n"), (name, "VALUE = 1\n"), (name, "VALUE = 2\n"))

    def test_the_contents_decide_and_not_the_archives_own_checksum(self):
        name = "sample/py_modules/feed.py"
        data = bytearray(packed((name, "VALUE = 1\n"), (name, "VALUE = 2\n")))
        first = data.index(name.encode())  # the first entry's own header, then the two in the list
        listed = [at - 46 for at in places(data, name.encode()) if data[at - 46 : at - 42] == b"PK\x01\x02"]
        header = first - 30
        data[listed[1] + 16 : listed[1] + 20] = data[listed[0] + 16 : listed[0] + 20]
        self.assertEqual(data[header : header + 4], b"PK\x03\x04")
        with self.assertRaises(catalog.CatalogError):
            inspect(bytes(data))

    def test_a_copy_that_ends_before_its_claimed_size_is_not_equal(self):
        name, text = "sample/py_modules/feed.py", "VALUE = 1\n"
        data = bytearray(packed((name, ""), (name, text)))
        listed = [at - 46 for at in places(data, name.encode()) if data[at - 46 : at - 42] == b"PK\x01\x02"]
        data[listed[0] + 24 : listed[0] + 28] = len(text).to_bytes(4, "little")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            first, second = [info for info in archive.infolist() if info.filename == name]
            self.assertEqual(first.file_size, second.file_size)
            self.assertEqual((archive.open(first).read(), archive.open(second).read()), (b"", text.encode()))
        with self.assertRaises(catalog.CatalogError):
            inspect(bytes(data))

    def test_names_that_differ_only_in_capitals_are_refused(self):
        self.refused(("sample/Feed.py", "same"), ("sample/feed.py", "same"))

    def test_repeats_count_towards_the_size(self):
        part = ("sample/part.bin", b"x" * (UNPACKED // 4))
        self.assertEqual(inspect(packed(*[part] * 3))["files"], 4)
        self.refused(*[part] * 5)


def places(data, word):
    at = data.find(word)
    while at >= 0:
        yield at
        at = data.find(word, at + 1)


class Cost(unittest.TestCase):
    def test_large_repeats_and_notes_are_never_held_whole(self):
        part = ("sample/part.bin", b"x" * 4_000_000)
        data = packed(part, part, ("sample/dist/index.js.map", BIG))
        digest = hashlib.sha256(data).hexdigest()
        tracemalloc.start()
        with contextlib.ExitStack() as after:
            after.callback(tracemalloc.stop)
            catalog.inspect_archive(data, digest)
            peak = tracemalloc.get_traced_memory()[1]
        self.assertLess(peak, 1_500_000)


if __name__ == "__main__":
    unittest.main()
