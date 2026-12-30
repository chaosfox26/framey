"""What the fetcher brings from the made-up store, and what it says when it cannot."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
FRAMEY = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2]), str(HERE)]
import fetch
import made_up
import place
from decky_runtime.compat import decky_flags


class Fetched(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.room = Path(temporary.name)
        (self.room / "cache").mkdir()
        self.store = made_up.Store(self.room / "store")
        for owner, name, value in (
            (fetch, "download", self.store.download),
            (decky_flags, "LIST", decky_flags.LIST),
        ):
            swapped = mock.patch.object(owner, name, value)
            swapped.start()
            self.addCleanup(swapped.stop)

    def ask(self, plugin=made_up.ID):
        out = io.BytesIO()
        with io.TextIOWrapper(out, write_through=True) as text, contextlib.redirect_stdout(text):
            fetch.answer(plugin if type(plugin) is dict else {"id": plugin}, self.room / "cache")
            said = out.getvalue()
        self.assertEqual(list((self.room / "cache").iterdir()), [], "nothing is left behind")
        lines = []
        while said.startswith(b"{"):
            line, _, said = said.partition(b"\n")
            lines.append(json.loads(line))
            if "files" in lines[-1]:
                break
        return lines, said

    def test_it_brings_the_newest_version_with_its_right_and_its_program(self):
        self.store.offer("1.0.0")
        data = self.store.offer("2.0.0")
        lines, rest = self.ask()
        about = lines[-1]
        self.assertEqual(
            (about["version"], about["right"], about["package"]),
            ("2.0.0", "network", made_up.sha(data)),
        )
        self.assertEqual(
            [x["name"] for x in about["files"]], ["package.zip", "reviewed.json", "bin/join"]
        )
        self.assertEqual(rest, data + made_up.reviewed(data) + made_up.PROGRAM)
        self.assertEqual(
            [made_up.sha(data), made_up.sha(made_up.PROGRAM)],
            [about["files"][0]["sha256"], about["files"][2]["sha256"]],
        )
        self.assertIn({"done": len(data), "total": len(data)}, lines)

    def test_a_plugin_made_for_framey_comes_from_framey_s_own_store(self):
        self.assertEqual(self.ask(made_up.OWN)[0], [{"error": "offline"}])
        data = self.store.offer_own("2.0.0")
        lines, rest = self.ask(made_up.OWN)
        about = lines[-1]
        self.assertEqual(
            [about[x] for x in ("version", "right", "package", "path")],
            ["2.0.0", "network", made_up.commit("2.0.0"), "plugin"],
        )
        self.assertEqual(rest, data)
        self.assertEqual(self.ask("another")[0], [{"error": "withdrawn"}])
        self.store.offer_own("3.0.0", right="")
        self.assertEqual(self.ask(made_up.OWN)[0], [{"error": "not_yet"}])

    def test_the_part_itself_comes_from_main_and_only_when_it_is_newer(self):
        files = {str(x.relative_to(FRAMEY)): x.read_bytes() for x in place.files(FRAMEY).values()}
        self.store.offer_framey("1.10", files)
        lines, rest = self.ask({"newer_than": "1.9.1"})
        names = {x["name"] for x in lines[-1]["files"]}
        self.assertEqual((lines[-1]["version"], names), ("1.10", set(place.files(FRAMEY))))
        self.assertEqual(len(rest), sum(x["size"] for x in lines[-1]["files"]))
        for than in ("1.10", "1.10.0", "2.0", "odd"):
            self.assertEqual(self.ask({"newer_than": than})[0], [{"error": "newest"}], than)

    def test_it_says_why_it_brings_nothing(self):
        self.assertEqual(self.ask()[0], [{"error": "offline"}])
        data = self.store.offer("1.0.0")
        self.assertEqual(self.ask("decky-32")[0], [{"error": "withdrawn"}])
        self.store.put(made_up.LIST, made_up.reviewed(b"another package"))
        self.assertEqual(self.ask()[0], [{"error": "not_yet"}])
        self.store.put(made_up.LIST, made_up.reviewed(data, right="everything"))
        self.assertEqual(self.ask()[0], [{"error": "not_yet"}])
        self.store.put(made_up.LIST, made_up.reviewed(data))
        self.store.put(made_up.TOOL, b"#!/bin/sh\necho another program\n")
        self.assertEqual(self.ask()[0][-1], {"error": "fingerprint"})
        self.store.put(made_up.CDN + made_up.sha(data) + ".zip", b"another package")
        self.assertEqual(self.ask()[0][-1], {"error": "fingerprint"})


if __name__ == "__main__":
    unittest.main()
