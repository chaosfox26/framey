"""The launcher by itself: the kept files become a running helper that speaks through its connection."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEY = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(HERE)]
import made_up
import place


class Launched(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        # Only what place.py brings lies here, so a file it forgets is missed.
        for name, source in place.files(FRAMEY).items():
            (self.home / "part" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, self.home / "part" / name)
        kept = self.home / "room/plugins" / made_up.ID
        kept.mkdir(parents=True)
        self.keep(made_up.package("1.0.0"))
        self.places = {
            "STATE_DIRECTORY": self.home / "state",
            "CACHE_DIRECTORY": self.home / "cache",
        }
        for folder in self.places.values():
            folder.mkdir()

    def keep(self, data):
        self.data, kept = data, self.home / "room/plugins" / made_up.ID
        files = {
            "package.zip": self.data,
            "bin/join": made_up.PROGRAM,
        }
        for data in files.values():
            (kept / made_up.sha(data)).write_bytes(data)
        about = {
            "package": made_up.sha(self.data),
            "files": {made_up.sha(data): name for name, data in files.items()},
        }
        (kept / "now.json").write_text(json.dumps(about))

    def keep_own(self):
        data, kept = made_up.own_package("1.0.0"), self.home / "room/plugins" / made_up.OWN
        kept.mkdir()
        (kept / made_up.sha(data)).write_bytes(data)
        about = {
            "version": "1.0.0",
            "right": "backend",
            "package": made_up.commit("1.0.0"),
            "path": "plugin",
            "files": {made_up.sha(data): "package.zip"},
        }
        (kept / "now.json").write_text(json.dumps(about))

    def start(self, sha256=None, plugin=made_up.ID, version="1.0.0"):
        ours, its = socket.socketpair()
        ours.settimeout(20)
        env = {
            **{k: str(v) for k, v in self.places.items()},
            "PATH": os.environ["PATH"],
            "HOME": str(self.home / "state"),
        }
        words = [sys.executable, "-I", "-B", str(self.home / "part/launch.py"), plugin]
        run = subprocess.Popen(words, stdin=its, stdout=its, env=env)
        its.close()
        self.line, self.answers, self.number = ours, ours.makefile("rb"), 0
        self.greeting = json.loads(self.answers.readline())["settings"]
        errors, end = os.pipe()
        socket.send_fds(ours, [b'{"files": []}\n'], [end])
        os.close(end)
        self.errors = open(errors, "rb", buffering=0)
        self.addCleanup(self.errors.close)
        self.addCleanup(lambda: (run.kill(), run.wait(), self.answers.close(), ours.close()))
        wrong = {x: "/nowhere" for x in ("config", "data", "runtime", "logs")}
        marker = {"decky_compat": {"sha256": sha256 or made_up.sha(self.data)}}
        meta = marker if plugin == made_up.ID else {"id": plugin, "version": version}
        first = self.ask(op="startup", plugin=plugin, file="/nowhere.py", dirs=wrong, meta=meta)
        return run, first

    def ask(self, **message):
        self.number += 1
        self.line.sendall(json.dumps({"id": self.number, **message}).encode() + b"\n")
        while said := json.loads(self.answers.readline()):
            if said.get("re") == self.number:
                return said

    def call(self, method, *args):
        said = self.ask(op="call", method=method, arg={"args": args, "legacy": False})
        return said["result"]["value"] if said["ok"] else said

    def test_it_runs_the_kept_package_in_its_own_places_and_ends_with_the_connection(self):
        for kept in (None, "a value"):
            run, first = self.start()
            self.assertTrue(first["ok"], first)
            about = self.call("about", str(self.home))
            self.assertEqual((about["version"], about["kept"]), ("1.0.0", kept))
            self.assertRegex(self.call("join", "made-up"), "joined")
            self.call("shout", "made-up words")
            self.assertEqual(self.errors.read(100), b"made-up words\n")
            self.call("keep", "a value")
            self.line.shutdown(socket.SHUT_WR)
            self.assertEqual(run.wait(20), 0)

    def test_one_that_hangs_ends_soon_after_framey_lets_go_and_starts_again(self):
        """It waits inside its own code, so nothing that it is asked reaches it any more."""
        run, first = self.start()
        self.assertTrue(first["ok"], first)
        self.call("keep", "a value")
        asked = {"op": "call", "id": 99, "method": "hang", "arg": {"args": [], "legacy": False}}
        self.line.sendall(json.dumps(asked).encode() + b"\n")
        self.assertEqual(self.errors.read(100), b"it hangs\n")
        self.line.shutdown(socket.SHUT_WR)
        _, first = self.start()  # At once, while the old one is still there.
        self.assertTrue(first["ok"], first)
        self.assertIsNotNone(run.poll(), "never two at once")
        self.assertEqual(self.call("about", "/")["kept"], "a value")

    def test_what_a_plugin_changed_in_its_own_folder_stays_until_another_package_comes(self):
        mine = self.home / "cache/plugin/vendor/decky/mine.txt"
        for expected in (False, True, False):
            run, first = self.start()
            self.assertTrue(first["ok"], first)
            self.assertEqual(mine.exists(), expected)
            self.call("write", str(mine), "a change")
            self.line.shutdown(socket.SHUT_WR)
            self.assertEqual(run.wait(20), 0)
            if expected:
                now = self.home / "room/plugins" / made_up.ID / "now.json"
                now.write_text(json.dumps({**json.loads(now.read_text()), "version": "1.0.1"}))

    def test_one_that_reaches_steam_s_windows_starts_once_framey_asks_about_that(self):
        self.keep(made_up.package("1.0.0", before="from os import path as webSocketDebuggerUrl\n"))
        (self.home / "part/inside_steam/ready.py").write_text("READY = True\n")
        _, first = self.start()
        self.assertTrue(first["ok"], first)
        self.assertEqual(self.call("about", "/")["version"], "1.0.0")

    def test_a_plugin_made_for_framey_runs_the_same_way(self):
        self.keep_own()
        run, first = self.start(plugin=made_up.OWN)
        self.assertTrue(first["ok"], first)
        said = self.ask(op="call", method="keep", arg="a value")["result"]
        self.assertEqual((said["version"], said["kept"]), ("1.0.0", "a value"))
        long = self.ask(op="run", method="count", args=[4])  # As api.run asks for it.
        self.assertEqual(long.get("result"), 6, long)
        self.line.shutdown(socket.SHUT_WR)
        self.assertEqual(run.wait(20), 0)
        _, first = self.start(plugin=made_up.OWN, version="2.0.0")
        self.assertIn("not the same version", first["error"]["message"])

    def test_the_two_copies_of_a_plugin_have_to_be_the_same_version(self):
        _, first = self.start("0" * 64)
        self.assertFalse(first["ok"])
        self.assertIn("not the same version", first["error"]["message"])


if __name__ == "__main__":
    unittest.main()
