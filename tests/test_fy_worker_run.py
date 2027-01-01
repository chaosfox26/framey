"""Functions of a plugin's Python that its page runs by name, for as long as they take: fy_worker_run, in real processes."""

import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures" / "a"))

import harness

PARTS = "fy_give_back.py fy_sdk.py fy_store.py fy_worker_run.py".split()

LINUX = unittest.skipUnless(sys.platform.startswith("linux"), "needs Linux")


@LINUX
class Runs(unittest.TestCase):
    def setUp(self):
        self.root = harness.make_root()
        self.addCleanup(shutil.rmtree, self.root, True)
        for name in PARTS:
            if (harness.REPO / name).exists():
                shutil.copy(harness.REPO / name, self.root / name)
        self.ids = iter(range(1, 100000))
        self.answers, self.said = {}, []
        self.boot()

    def boot(self, extra=""):
        folder, _ = harness.make_plugin(self.root, "p", "runs")
        file = folder / "backend.py"
        file.write_text(file.read_text() + extra)
        dirs = {name: str(self.root / name) for name in ("config", "data", "runtime", "logs")}
        self.data = Path(dirs["data"])
        self.data.mkdir(exist_ok=True)
        self.wire = harness.Wire(self.root)
        self.addCleanup(self.wire.close)
        start = {"op": "startup", "id": next(self.ids), "plugin": "p", "file": str(file)}
        started = self.wire.request({**start, "dirs": dirs, "meta": {"id": "p"}, "limits": {}})
        self.assertTrue(started["ok"], started)

    def send(self, op, **more):
        number = next(self.ids)
        self.wire.send({"op": op, "id": number, **more})
        return number

    def run_(self, name, *args):
        return self.send("run", method=name, args=list(args))

    def until(self, ready):
        """Reads what the plugin says until that is so."""
        while not (found := ready()):
            said = self.wire.recv()
            self.assertIsNotNone(said, "the plugin's process ended")
            if "re" in said:
                self.answers[said["re"]] = said
            elif said.get("ev") == "work":
                self.said.append(said["said"])
        return found

    def answer(self, number):
        return self.until(lambda: self.answers.pop(number, None))

    def whole(self, name, *args):
        return self.answer(self.run_(name, *args))

    def wrong(self, name, *args):
        said = self.whole(name, *args)
        self.assertFalse(said["ok"], said)
        return said["error"]

    def words(self, number):
        return [it[3] for said in self.said for it in said if it[0] == number]

    def test_any_function_with_ordinary_arguments(self):
        for name, thread in (("add", True), ("add_soon", False)):
            self.assertEqual(self.whole(name, 2, 5)["result"], {"sum": 7, "thread": thread})
            self.assertEqual(self.whole(name, 2)["result"]["sum"], 3)

    def test_what_is_not_for_the_page_cannot_be_run(self):
        for name in ("_secret", "getcwd", "unload", "call", "gate", "fy", "Nothing", None, 5):
            self.assertEqual(self.wrong(name)["code"], "no_function", name)
        self.assertIn('Did you mean "add_soon"?', self.wrong("ad_soon")["message"])
        self.assertNotIn("_secret", self.wrong("secret")["message"])

    def test_a_list_of_its_own_says_exactly_what_the_page_may_run(self):
        self.wire.close()
        self.boot('\n__all__ = ["getcwd", "call"]\n')
        self.assertTrue(self.whole("getcwd")["ok"])
        self.assertEqual(self.wrong("add", 1)["code"], "no_function")
        self.assertEqual(self.wrong("call")["code"], "no_function")

    def test_mistakes_come_back_in_words(self):
        self.assertEqual(self.wrong("fails")["message"], "The folder is gone")
        self.assertEqual(self.wrong("fails")["code"], "exception")
        self.assertEqual(self.wrong("refuses")["code"], "no_card")
        self.assertEqual(self.wrong("leaves")["code"], "exit")
        self.assertEqual(self.wrong("odd")["code"], "bad_result")
        self.assertIn("missing 1 required", self.wrong("add")["message"])
        self.assertIn("40% is 0.4", self.wrong("wrong_part")["message"])
        self.assertTrue(self.whole("add", 1)["ok"], "and the plugin goes on")

    def test_much_progress_is_little_news_and_the_last_word_counts(self):
        number = self.run_("many")
        self.until(lambda: self.said and [number, "running", 1, "Number 4999"] in self.said[-1])
        # It takes far less than a second, and four times a second is the most.
        self.assertLess(len(self.said), 200)
        self.whole("open_gate")
        self.assertEqual(self.answer(number)["result"], "all")

    def test_progress_from_a_helper_thread_and_outside_of_a_job(self):
        self.assertIs(self.whole("in_a_helper")["result"], True)
        called = self.answer(self.send("call", method="x", arg=None))
        self.assertEqual(called["result"], {"told": False})

    def test_thirty_two_at_once_of_both_kinds_and_the_next_waits(self):
        for name in ("behind_the_gate", "behind_the_gate_soon"):
            with self.subTest(name):
                self.wire.close()
                self.boot()
                # One place stays free for the question how many are inside.
                numbers = [self.run_(name, at) for at in range(31)]
                while self.whole("how_many")["result"] < 31:
                    self.assertFalse(set(numbers) & set(self.answers), "none of them ended")
                last = [self.run_(name, 31), self.run_("add", 1)]
                self.until(
                    lambda: any([last[1], "waiting", None, ""] in said for said in self.said)
                )
                self.assertTrue(self.answer(self.send("ping"))["result"]["pong"])
                self.assertTrue(self.answer(self.send("call", method="x", arg=None))["ok"])
                stopped = self.send("stop", target=last[1])
                self.assertTrue(self.answer(stopped)["result"])
                self.assertEqual(self.answer(last[1])["error"]["code"], "stopped")
                self.answer(self.send("stop", target=numbers[0]))
                self.wire.close()

    def test_one_that_waits_begins_when_another_ends(self):
        first = [self.run_("copies_soon") for _ in range(32)]
        last = self.run_("add", 1)
        self.send("stop", target=first[0])
        self.assertTrue(self.answer(last)["ok"])

    def test_a_stop_is_heard_and_tidied_up_after(self):
        for name in ("copies", "copies_soon"):
            with self.subTest(name):
                (self.data / "tidy.txt").unlink(missing_ok=True)
                number = self.run_(name)
                self.until(lambda: "Copying" in self.words(number))
                self.send("stop", target=number)
                self.assertEqual(self.answer(number)["error"]["code"], "stopped")
                self.assertTrue((self.data / "tidy.txt").exists())
        self.assertFalse(self.answer(self.send("stop", target=99999))["result"])

    def test_what_it_gives_back_after_a_stop_still_counts(self):
        number = self.run_("so_far")
        self.until(lambda: self.words(number))
        self.send("stop", target=number)
        self.assertEqual(self.answer(number)["result"], {"copied": True})

    def test_one_that_is_stopped_before_it_began_is_answered(self):
        number = next(self.ids)
        stop = next(self.ids)
        both = [
            {"op": "run", "id": number, "method": "copies_soon", "args": []},
            {"op": "stop", "id": stop, "target": number},
        ]
        self.wire.send_raw(b"".join(harness.fy_proto.encode(it) for it in both))
        self.assertEqual(self.answer(number)["error"]["code"], "stopped")

    def test_all_end_before_the_plugin_says_goodbye(self):
        for name in ("copies", "copies_soon"):
            with self.subTest(name):
                number = self.run_(name)
                self.until(lambda: "Copying" in self.words(number))
                bye = self.send("unload", reason="update")
                self.assertTrue(self.answer(bye)["ok"])
                self.assertEqual((self.data / "unloaded.txt").read_text(), "after")
                self.wire.close()
                (self.data / "tidy.txt").unlink()
                self.boot()

    def test_one_that_does_not_listen_does_not_hold_up_the_end(self):
        number = self.run_("deaf")
        self.until(lambda: "Started" in self.words(number))
        self.assertTrue(self.answer(self.send("unload", reason="disable"))["ok"])

    def test_without_that_part_a_run_says_so_and_calls_go_on(self):
        (self.root / "fy_worker_run.py").unlink()
        self.assertEqual(self.wrong("add", 1)["code"], "unavailable")
        self.assertTrue(self.answer(self.send("call", method="x", arg=None))["ok"])


if __name__ == "__main__":
    unittest.main()
