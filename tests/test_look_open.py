"""Opening somebody's plugin in the closed room, with made-up plugins: what goes wrong is said, and nothing of the
person's can be read there. Each of these starts a whole Framey in a room of its own."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import look_open

PAGE = """Framey.register({ render(box, api) {
	const say = Framey.el("", "Made up");
	box.append(say);
	api.call("%s").then(answer => (say.textContent = JSON.stringify(answer)));
} });"""
# It answers with an error that names what of the home folders it can see.
CURIOUS = """import os, subprocess
from pathlib import Path
async def call(method, arg):
    if method == "leave":
        subprocess.Popen(["sleep", "300"], start_new_session=True)
        return {}
    kept, seen = [Path(x) for x in %r], []
    for top in ("/home", "/root", "/mnt"):
        for at, folders, files in os.walk(top):
            # It does not look into what it may see: that is this whole project, and takes too long on a busy computer.
            folders[:] = [x for x in folders if Path(at, x) not in kept]
            seen += [x for x in folders + files if not any(Path(at, x) in [k, *k.parents] for k in kept)]
    return {"error": "sees %%d others and %%s" %% (len(seen), "a network" if os.path.exists("/sys/class/net/none") else "no network")}
"""


def kept():
    node, jsdom = look_open._browser()
    return [str(ROOT), os.path.dirname(node), jsdom, *look_open._python()]


@unittest.skipUnless(look_open._browser(), "Node.js and jsdom are needed to open a plugin")
class Opening(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-look-open-")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name, "lamp")
        self.folder.mkdir()

    def opened(self, main, backend=None, **how):
        meta = {"id": "lamp", "name": "Lamp", "version": "1.0.0", "api": 1}
        (self.folder / "plugin.json").write_text(json.dumps(meta))
        if main:
            (self.folder / "main.js").write_text(main)
        if backend:
            (self.folder / "backend.py").write_text(backend)
        return look_open.opened(self.folder, "lamp", **how)

    def test_it_opens_and_can_read_nothing_of_the_persons(self):
        ended = self.opened(PAGE % "look", CURIOUS % kept())
        self.assertEqual(ended, {"end": "note", "names": ["look: sees 0 others and no network"]})

    def test_framey_ends_what_the_plugin_left_running(self):
        self.assertEqual(
            self.opened(PAGE % "leave", CURIOUS % kept()), {"end": "fine", "names": []}
        )

    def test_a_page_that_fails_or_stays_empty_went_wrong(self):
        ended = self.opened('Framey.register({ render() { throw new Error("made up"); } });')
        self.assertEqual(ended["end"], "fault")
        self.assertTrue(ended["names"][0].startswith("open: "), ended)
        self.assertEqual(
            self.opened("Framey.register({ render() {} });")["names"][0],
            "open: its page stayed empty",
        )

    def test_one_without_a_page_is_started_by_a_call(self):
        self.assertEqual(
            self.opened(None, "async def call(method, arg):\n    return {}"),
            {"end": "fine", "names": []},
        )
        ended = self.opened(None, "raise ValueError('made up')")
        self.assertEqual(ended["end"], "fault")
        self.assertIn("made up", ended["names"][0])

    def test_one_that_hangs_ends_with_the_room(self):
        ended = self.opened(
            'Framey.register({ render(box) { box.append("x"); for (;;); } });', limit=25
        )
        self.assertEqual(ended["end"], "fault")
        self.assertIn("it hung or ended after: load", ended["names"])


class NotRun(unittest.TestCase):
    def homes(self):
        """A made-up home folder that is a Python's own folder too, with a letter of the person in it."""
        temporary = tempfile.TemporaryDirectory(prefix="fy-look-python-")
        self.addCleanup(temporary.cleanup)
        home = Path(os.path.realpath(temporary.name), "home")
        for folder in ("bin", "lib"):
            (home / folder).mkdir(parents=True)
        for file in ("bin/python", "pyvenv.cfg", "letter.txt"):
            (home / file).touch()
        change = mock.patch.object(look_open, "HOMES", (temporary.name,))
        change.start()
        self.addCleanup(change.stop)
        return home

    def test_a_python_among_the_home_folders_is_still_there_in_the_room(self):
        # Seen on 31 December 2026: with a Python of its own in the home folder nothing was ever opened.
        home = self.homes()
        with mock.patch.multiple(sys, prefix=str(home), base_prefix="/usr"):
            needed = [str(home / part) for part in ("bin", "lib", "pyvenv.cfg")]
            self.assertEqual(look_open._python(), needed, "and nothing else that lies beside it")
        with mock.patch.multiple(sys, prefix="/usr", base_prefix="/usr"):
            self.assertEqual(look_open._python(), [])

    def test_a_python_that_is_reached_by_a_link_is_started_where_it_is(self):
        home = self.homes()
        link = home.parent / "link"
        link.symlink_to(home)
        with (
            mock.patch.object(sys, "executable", str(link / "bin/python")),
            mock.patch.object(look_open, "_browser", return_value=("/usr/bin/node", "/usr")),
            mock.patch.object(look_open.subprocess, "run") as run,
        ):
            run.return_value.stdout = look_open.NO_ROOM
            look_open.opened(home / "lib", "lamp")
        started = [word for word in run.call_args[0][0] if word.endswith("bin/python")]
        self.assertEqual(started, [str(home / "bin/python")] * 3)

    def test_without_a_browser_or_a_room_it_did_not_run(self):
        with mock.patch.object(look_open, "_browser", return_value=None):
            self.assertEqual(
                look_open.opened("/nowhere", "lamp"), {"end": "not_run", "why": "browser"}
            )
        began = look_open.SEEN + json.dumps(
            {"started": True, "steps": [], "faults": [], "notes": [], "done": False}
        )
        for said in ("", look_open.NO_ROOM + " for tests: no", began + "\n" + look_open.NO_ROOM):
            self.assertEqual(look_open._told(said), {"end": "not_run", "why": "room"}, said)
        self.assertEqual(look_open._told(began)["end"], "fault", "it began, and then it ended")

    def test_what_the_room_says_counts_as_well(self):
        whole = look_open.SEEN + json.dumps(
            {"started": True, "steps": ["open"], "faults": [], "notes": [], "done": True}
        )
        self.assertEqual(look_open._told(whole), {"end": "fine", "names": []})
        said = look_open._told(whole + "\nSTRAYED: left a program running: made-up 5")
        self.assertEqual(said, {"end": "fault", "names": ["left a program running: made-up 5"]})

    def test_it_opens_nothing_outside_the_room(self):
        script = "import runpy, sys\nsys.path.insert(0, %r)\nimport offline\noffline.inside = lambda: False\nsys.argv = ['x', '/nowhere', 'lamp', 'node', 'jsdom']\nrunpy.run_path(%r, run_name='__main__')"
        run = subprocess.run(
            [sys.executable, "-B", "-c", script % (str(ROOT / "tests"), str(ROOT / "tools/look_inside.py"))],
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("runs only in the closed room", run.stderr)


if __name__ == "__main__":
    unittest.main()
