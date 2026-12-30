"""What may be asked, and how checked files are kept. Made-up plugins in a temporary folder."""

import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

MODULE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(MODULE), str(MODULE.parents[1])]  # In the part, Framey's own files lie beside its programs.
import asked
import door
import shelf


def told(data):
    return hashlib.sha256(data).hexdigest()


class Asked(unittest.TestCase):
    def test_every_request_is_read_with_exactly_its_parts(self):
        for name, needs in asked.KNOWN.items():
            wanted = {"do": name, **{x: "decky-99" for x in needs}}
            self.assertEqual(asked.read(json.dumps(wanted)), wanted)

    def test_anything_else_is_refused(self):
        for line in (
            "", "no", "[]", "7", '{"do": 7}', '{"do": "run"}', '{"do": "fetch"}', '{"do": "version", "id": "a"}',
            '{"do": "fetch", "id": "../a"}', '{"do": "fetch", "id": 7}',
            '{"do": "fetch", "id": "a", "address": "https://example.com"}',
            '{"do": "remove", "id": ""}', '{"do": "remove", "id": "a\\n"}', '{"do": "version"' + " " * 600 + "}",
        ):  # fmt: skip
            with self.assertRaises(asked.Refused, msg=line) as refused:
                asked.read(line)
            self.assertEqual(refused.exception.answer(), {"error": "bad_request"})


class Kept(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.shelf = shelf.Shelf(Path(temporary.name) / "plugins")

    def put(self, version, data, wanted=None):
        files = {wanted or told(data): ("package.zip", [data[:3], data[3:]])}
        self.shelf.put("example", {"version": version, "right": "backend"}, files)
        self.shelf.use("example")
        self.shelf.keep("example")

    def names(self):
        return {x.name for x in (self.shelf.folder / "example").iterdir()}

    def test_a_new_version_keeps_the_one_before_and_no_older_one(self):
        for number in (b"first", b"second", b"third"):
            self.put(number.decode(), number)
        self.assertEqual(self.shelf.now("example")["version"], "third")
        self.assertEqual(self.names(), {"now.json", "before.json", told(b"second"), told(b"third")})
        self.assertEqual(self.shelf.restore("example")["version"], "second")
        self.assertEqual(self.shelf.now("example", "before")["version"], "third")

    def test_a_fetched_version_waits_until_it_is_used(self):
        self.put("1", b"first")
        self.shelf.put("example", {"version": "2"}, {told(b"second"): ("package.zip", [b"second"])})
        self.assertEqual(self.shelf.now("example")["version"], "1")
        self.assertEqual(self.shelf.use("example")["version"], "2")
        self.assertEqual(
            self.shelf.use("example")["version"], "2"
        )  # The answer may have been lost.
        self.assertEqual(self.shelf.now("example", "before")["version"], "1")

    def test_the_same_version_again_does_not_lose_the_one_before(self):
        for number in (b"first", b"second", b"second"):
            self.put(number.decode(), number)
        self.assertEqual(self.shelf.now("example", "before")["version"], "first")

    def test_undo_brings_back_all_there_was_also_the_version_before(self):
        self.put("1", b"first")
        self.put("2", b"second")
        self.shelf.put("example", {"version": "3"}, {told(b"third"): ("package.zip", [b"third"])})
        self.shelf.use("example")
        self.assertEqual(self.shelf.undo("example")["version"], "2")
        self.assertEqual(self.shelf.now("example", "before")["version"], "1")
        self.assertEqual(self.names(), {"now.json", "before.json", told(b"first"), told(b"second")})
        self.assertEqual(self.shelf.undo("example")["version"], "2", "asked twice, it does nothing")

    def test_a_file_with_another_fingerprint_changes_nothing(self):
        for before in (False, True):
            if before:
                self.put("1", b"first")
            with self.assertRaises(asked.Refused) as refused:
                self.put("2", b"other", told(b"wanted"))
            self.assertEqual(refused.exception.code, "fingerprint")
            self.assertEqual(
                (self.shelf.now("example") or {}).get("version"), "1" if before else None
            )
        self.assertEqual(self.names(), {"now.json", told(b"first")})

    def test_a_full_disk_leaves_the_old_version_and_no_rest(self):
        self.put("1", b"first")
        with (
            mock.patch.object(shelf.os, "fsync", side_effect=OSError(28, "full")),
            self.assertRaises(OSError),
        ):
            self.put("2", b"second")
        self.assertEqual(self.shelf.now("example")["version"], "1")
        self.assertEqual(self.names(), {"now.json", told(b"first")})

    def test_a_plugin_whose_file_is_missing_or_whose_note_is_damaged_does_not_count(self):
        self.put("1", b"first")
        place = self.shelf.folder / "example"
        (place / told(b"first")).unlink()
        self.assertEqual(self.shelf.all(), {})
        self.put("1", b"first")
        self.assertEqual(list(self.shelf.all()), ["example"])
        (place / "now.json").write_text("{")
        self.assertIsNone(self.shelf.now("example"))

    def test_remove_leaves_nothing_and_going_back_needs_a_version_before(self):
        self.put("1", b"first")
        with self.assertRaises(asked.Refused):
            self.shelf.restore("example")
        with self.assertRaises(asked.Refused):
            self.shelf.use("unknown")
        self.shelf.remove("example")
        self.assertEqual(list(self.shelf.folder.iterdir()), [])
        self.shelf.remove("example")


class Turns(unittest.TestCase):
    """The door while something else is going on there."""

    def test_remove_waits_its_turn_instead_of_leaving_the_rights(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "account").write_text("made-up")
            quiet = mock.Mock(folder=home / "units")
            held, free = threading.Event(), threading.Event()

            def other():
                with door.Door(home, systemd=quiet).alone():
                    held.set()
                    free.wait(10)

            busy = threading.Thread(target=other)
            busy.start()
            held.wait(10)
            threading.Timer(0.5, free.set).start()
            said = door.Door(home, systemd=quiet).answer(b'{"do": "remove", "id": "decky-31"}')
            busy.join()
        self.assertEqual(said, {"ok": True})

    def test_a_copy_that_breaks_off_never_takes_the_place_of_the_settings(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (home / "account").write_text("made-up")
        kept = home / "room/kept/decky-31"
        kept.mkdir(parents=True)
        part = door.Door(home, systemd=mock.Mock(folder=home / "units"))

        def ask(what):
            return part.answer(json.dumps({"do": what, "id": "decky-31"}))

        def wait(number, data):
            about = {"version": number, "right": "backend"}
            part.shelf.put("decky-31", about, {told(data): ("package.zip", [data])})

        (kept / "one").write_text("old")
        wait("1", b"first")
        self.assertTrue(ask("use")["ok"])  # The word that it works never came.
        (kept / "one").write_text("newer")
        (kept / "two").write_text("newer")
        wait("2", b"second")

        def half(words, **_):
            Path(words[-1]).mkdir()
            (Path(words[-1]) / "one").write_text("newer")
            raise subprocess.CalledProcessError(1, words)

        with mock.patch.object(door.subprocess, "run", half):
            self.assertEqual(ask("use"), {"error": "failed"})
        self.assertEqual(ask("undo"), {"ok": True, "version": "1"})
        self.assertEqual(sorted(x.name for x in kept.iterdir()), ["one", "two"])


if __name__ == "__main__":
    unittest.main()
