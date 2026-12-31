"""The supervisor's look through Decky's whole list, with made-up plugins, makers and answers."""

import importlib.util
import io
import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from maint_fixture import http_error
from test_fy_decky_catalog_flow import upstream_plugin

spec = importlib.util.spec_from_file_location("closed_check", ROOT / "tools/closed_check.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def project(name, archived=True, **more):
    return {
        "name": name,
        "archived": archived,
        "fork": False,
        "pushed_at": "2026-03-20T00:00:00Z",
        "html_url": "https://github.com/example-maker/" + name,
        **more,
    }


class ClosedCheck(unittest.TestCase):
    def setUp(self):
        self.clock, self.asked, self.answers, self.plugins = 1_790_000_000.0, [], {}, []

    def add(self, name, maker, updated="2026-04-02T00:00:00Z"):
        self.plugins.append(
            upstream_plugin(len(self.plugins) + 1, name, "Made up", [], updated, author=maker)
        )

    def sleep(self, seconds):
        self.assertGreaterEqual(seconds, 0)
        self.clock += seconds

    def fetch(self, url, headers, hosts, limit):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0]
        maker = query.split()[0].removeprefix("user:").casefold()
        self.asked.append((maker, self.clock))
        answer = self.answers.get(maker, [])
        if isinstance(answer, list) and answer and isinstance(answer[0], Exception):
            raise answer.pop(0)
        if isinstance(answer, list):
            count = len(answer)
            answer = {"total_count": count, "incomplete_results": False, "items": answer}
        return json.dumps(answer).encode()

    def run_it(self):
        out = io.StringIO()
        whole = tool.run(
            json.dumps(self.plugins).encode(), out, self.fetch, lambda: self.clock, self.sleep
        )
        return whole, out.getvalue()

    def test_what_would_be_marked_is_written_down_with_its_reason(self):
        self.add("Desk Lamp", "example-maker")
        self.add("Night Clock", "Example-Maker")
        self.add("Rain", "other-maker")
        self.add("Fog", "Somebody Else")
        self.answers["example-maker"] = [
            project("decky-desk-lamp"),
            project("night-clock"),
            project("night-clock-2", archived=False),
        ]
        whole, said = self.run_it()
        self.assertTrue(whole)
        self.assertIn(
            "Desk Lamp, by example-maker, changed 2026-04-02\n"
            "  https://github.com/example-maker/decky-desk-lamp is closed, last work 2026-03-20\n",
            said,
        )
        self.assertNotIn("Night Clock", said)
        self.assertNotIn("Rain", said)
        self.assertIn("Not asked, the maker's name is no GitHub name: Fog", said)
        self.assertIn("4 plugins, 2 makers asked about, 1 would be marked", said)

    def test_one_question_for_a_maker_and_at_most_six_in_a_minute(self):
        for n in range(80):  # More than Framey remembers at once.
            self.add("Lamp", "maker-%d" % n)
        for n in range(80):
            self.add("Clock", "maker-%d" % n)
        self.run_it()
        self.assertEqual(len(self.asked), len({maker for maker, _ in self.asked}))
        self.assertEqual(len(self.asked), 80)
        times = [at for _, at in self.asked]
        self.assertTrue(all(b - a >= 10 for a, b in zip(times, times[1:], strict=False)))

    def test_a_no_is_waited_out_and_asked_once_more(self):
        self.add("Desk Lamp", "example-maker")
        no = http_error(
            403, X_RateLimit_Remaining=0, X_RateLimit_Reset=int(self.clock) + 1200
        )
        self.answers["example-maker"] = [no, project("desk-lamp")]
        whole, said = self.run_it()
        self.assertTrue(whole)
        self.assertEqual(len(self.asked), 2)
        self.assertGreaterEqual(self.asked[1][1] - self.asked[0][1], 1200)
        self.assertIn("1 would be marked", said)

    def test_what_stays_unknown_is_named(self):
        self.add("Desk Lamp", "example-maker")
        self.add("Night Clock", "example-maker")
        self.add("Rain", "other-maker")
        full = {"total_count": 101, "incomplete_results": False, "items": [project("desk-lamp")]}
        half = {"total_count": 1, "incomplete_results": True, "items": [project("rain")]}
        self.answers = {"example-maker": full, "other-maker": half}
        whole, said = self.run_it()
        self.assertTrue(whole)
        self.assertIn("Not known, more than 100 projects: Desk Lamp, Night Clock", said)
        self.assertIn("Not known, no usable answer: Rain", said)
        self.assertIn("0 would be marked", said)

    def test_without_a_connection_it_stops_and_says_so(self):
        for n in range(9):
            self.add("Lamp", "maker-%d" % n)
            self.answers["maker-%d" % n] = [OSError("offline")] * 9
        whole, said = self.run_it()
        self.assertFalse(whole)
        self.assertEqual(len({maker for maker, _ in self.asked}), 3)
        self.assertIn("STOPPED: 3 makers in a row without an answer. 6 plugins were not looked at", said)

    def test_an_older_result_is_never_written_over(self):
        with tempfile.TemporaryDirectory(prefix="fy-closed-check-") as folder:
            old = Path(folder) / "result.txt"
            old.write_text("mine")
            with self.assertRaises(FileExistsError):
                tool.main([str(old), str(old)])
            self.assertEqual(old.read_text(), "mine")


if __name__ == "__main__":
    unittest.main()
