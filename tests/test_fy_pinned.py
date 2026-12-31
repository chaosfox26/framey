"""Pinned plugins: first in every list, in an order of their own, and gone with the plugin."""

import asyncio
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fy_state as fs

NAMES = {"a": "Zebra", "b": "Apple", "c": "Mango", "d": "Pear"}


class Pinned(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "settings.json"
        self.there = list(NAMES)
        self.host = types.SimpleNamespace(
            CONF=self.path,
            now=lambda: 1234,
            manifests=lambda: [{"id": x, "name": NAMES[x], "version": "1"} for x in self.there],
        )

    def ask(self, method, arg=None):
        return asyncio.run(fs.METHODS[method](self.host, arg))

    def pin(self, pid, on=True):
        reply = self.ask("mod_order", {"id": pid, "pinned": on})
        self.assertNotIn("error", reply)
        return reply

    def saved(self):
        return json.loads(self.path.read_text())

    def test_a_pinned_plugin_stands_first_whatever_sorting_is_chosen(self):
        self.ask("mod_order", {"ids": ["a", "b", "c", "d"]})
        self.assertEqual(self.pin("d")["order"], ["d", "a", "b", "c"])
        self.assertEqual(self.pin("c")["order"], ["d", "c", "a", "b"])
        self.assertEqual(self.ask("mod_sort", "name")["order"], ["d", "c", "b", "a"])
        self.assertEqual(self.ask("state_get")["pinned"], ["d", "c"])

    def test_without_its_pin_it_goes_back_to_where_it_was(self):
        self.ask("mod_order", {"ids": ["a", "b", "c", "d"]})
        self.pin("c")
        self.assertEqual(self.saved()["modules"]["order"], ["a", "b", "c", "d"])
        reply = self.pin("c", False)
        self.assertEqual((reply["order"], reply["pinned"]), (["a", "b", "c", "d"], []))

    def test_pinning_twice_changes_nothing(self):
        self.pin("c")
        self.pin("b")
        self.assertEqual(self.pin("c")["pinned"], ["c", "b"])

    def test_pinned_ones_move_among_themselves_and_the_others_among_themselves(self):
        self.ask("mod_order", {"ids": ["a", "b", "c", "d"]})
        self.pin("b")
        self.pin("d")

        def move(pid, delta):
            return self.ask("mod_order", {"id": pid, "delta": delta})["order"]

        self.assertEqual(move("d", -1), ["d", "b", "a", "c"])
        self.assertEqual(move("d", -1), ["d", "b", "a", "c"], "it is first already")
        self.assertEqual(move("b", 1), ["d", "b", "a", "c"], "the last pinned one stays pinned")
        self.assertEqual(move("a", -1), ["d", "b", "a", "c"], "nothing slips in among them")
        self.assertEqual(move("c", -1), ["d", "b", "c", "a"], "one press is one visible step")
        self.assertEqual(self.saved()["modules"]["order"], ["c", "b", "a", "d"])

    def test_pinned_ones_can_be_moved_while_the_rest_is_sorted_by_name(self):
        self.ask("mod_sort", "name")
        self.pin("a")
        self.pin("c")
        reply = self.ask("mod_order", {"id": "c", "delta": -1})
        self.assertEqual(reply["order"], ["c", "a", "b", "d"])
        self.assertEqual(reply["sort"], "name")

    def test_removing_a_plugin_removes_its_pin_unless_its_settings_stay(self):
        for keep, left in ((True, ["a", "b"]), (False, ["b"])):
            with self.subTest(keep=keep):
                state = fs.defaults()
                fs.set_pinned(state, "a", True)
                fs.set_pinned(state, "b", True)
                fs.forget_module(state, "a", keep=keep)
                self.assertEqual(state["modules"]["pinned"], left)

    def test_one_that_is_away_for_a_while_keeps_its_pin_and_is_not_listed(self):
        self.pin("c")
        self.there.remove("c")
        self.assertNotIn("c", self.ask("mod_sort", "custom")["order"])
        self.there.append("c")
        self.assertEqual(self.ask("state_get")["order"][0], "c")

    def test_a_hidden_plugin_can_be_pinned_and_both_choices_stay(self):
        self.ask("mod_hide", {"id": "c", "hidden": True})
        reply = self.pin("c")
        self.assertEqual((reply["hidden"], reply["pinned"], reply["order"][0]), (["c"], ["c"], "c"))
        self.assertEqual(self.ask("mod_hide", {"id": "c", "hidden": False})["pinned"], ["c"])

    def test_a_wrong_request_says_so_and_changes_nothing(self):
        self.pin("a")
        before = self.path.read_bytes()
        for arg in (
            {"id": "ghost", "pinned": True},
            {"id": "a", "pinned": 1},
            {"id": "a", "pinned": None},
            {"id": "A", "pinned": True},
            {"id": ["a"], "pinned": True},
            {"pinned": True},
            {"id": "a", "pinned": False, "delta": 1},
        ):
            with self.subTest(arg=arg):
                self.assertIn("error", self.ask("mod_order", arg))
                self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn("error", self.ask("mod_order", {"id": "ghost", "pinned": False}))

    def test_a_file_from_before_pins_means_what_it_meant(self):
        old = {"v": 1, "disabled": ["b"], "modules": {"order": ["c", "a"], "hidden": ["a"]}}
        self.path.write_text(json.dumps(old))
        state = fs.load(self.path)
        self.assertIs(state["repaired"], False)
        self.assertEqual(state["modules"]["pinned"], [])
        self.assertEqual(self.ask("state_get")["order"], ["c", "a", "b", "d"])

    def test_damaged_pins_cost_nothing_but_themselves(self):
        for bad, left in (
            ("a", []),
            (None, []),
            ({"a": 1}, []),
            (["a", 5, "BAD", "a", None, "c"], ["a", "c"]),
            (["p%d" % i for i in range(300)], ["p%d" % i for i in range(200)]),
        ):
            with self.subTest(bad=repr(bad)[:30]):
                self.path.write_text(json.dumps({"modules": {"order": ["b"], "pinned": bad}}))
                state = fs.load(self.path)
                self.assertEqual(state["modules"]["pinned"], left)
                self.assertEqual(state["modules"]["order"], ["b"])

    def test_going_back_to_framey_1_0_and_forward_again_loses_nothing(self):
        """1.0 reads the file, changes `disabled` and writes everything else back as it found it."""
        self.ask("mod_order", {"ids": ["b", "a"]})
        self.pin("d")
        found = self.saved()
        self.path.write_text(json.dumps({**found, "disabled": ["a"]}))
        reply = self.ask("state_get")
        self.assertEqual(reply["order"], ["d", "b", "a", "c"])
        self.assertEqual(fs.load(self.path)["disabled"], ["a"])

    def test_an_experimental_framey_that_drops_the_pins_loses_nothing_else(self):
        self.ask("mod_order", {"ids": ["b", "a"]})
        self.ask("mod_hide", {"id": "b", "hidden": True})
        self.pin("d")
        found = self.saved()
        del found["modules"]["pinned"]
        self.path.write_text(json.dumps(found))
        reply = self.ask("state_get")
        self.assertEqual((reply["order"], reply["hidden"]), (["b", "a", "c", "d"], ["b"]))


if __name__ == "__main__":
    unittest.main()
