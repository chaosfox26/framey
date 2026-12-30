"""New words in the window belong in fy-strings-en.js, so that Framey can speak other languages one day."""

import unittest

import loose_words as lw

HELP = """
%s has %d texts written in the code; %d were known.
Put the new ones into fy-strings-en.js and use core.word("key", {name}).
To see them: python3 tests/loose_words.py --show %s
Only when a branch from before this rule joins: python3 tests/loose_words.py --write
"""


# These show when a file of the window did not load, or before any did, so they cannot ask the list.
WITHOUT_LIST = ("fy-rescue.js", "inject.js", "bar.js", "fy-badge.js")
STAYS = """
%s has %d texts written in the code; %d were known.
Its texts stay in English there: it must work when no other file of the window does.
If the new ones are meant: python3 tests/loose_words.py --write
"""


def advice(name, count, known):
    if name in WITHOUT_LIST:
        return STAYS % (name, count, known)
    return HELP % (name, count, known, name)


def js(source):
    return [text for _, text in lw.js_words(source)[0]]


def py(source):
    return [text for _, text in lw.py_words(source)[0]]


class Reader(unittest.TestCase):
    def test_sentences_and_labels_are_found_in_a_script(self):
        self.assertEqual(js('act("Update all", go); act("Remove", go)'), ["Update all", "Remove"])
        self.assertEqual(js("say(name + ' was not turned on')"), [" was not turned on"])

    def test_a_template_gives_its_written_pieces(self):
        source = "say(`Going back to ${list.map(x => { return `${x} or so`; })} now`); act('Close')"
        self.assertEqual(js(source), ["Going back to ", " or so", "Close"])

    def test_code_is_not_taken_for_words(self):
        source = """
        // A comment with "Quoted words"
        const rule = /"It's not a string"/, half = total / 2 / 1;
        el("display:flex;gap:6px"); el("0 12px 36px #0006"); q(".fy-panel > button");
        if (event.key === "Enter" || kind === "Some kind") go("application/json", "fy-panel-header");
        const FONT = '"Some Font",system-ui,sans-serif';
        svg("M5 8h14l1 13H4L5 8Z"); T("m.title"); console.log("Only for the log");
        """
        self.assertEqual(js(source), [])

    def test_errors_for_makers_are_counted_apart(self):
        shown, thrown = lw.js_words('throw new TypeError("Only public methods are callable")')
        self.assertEqual((shown, thrown), ([], [(1, "Only public methods are callable")]))
        shown, thrown = lw.py_words("raise ValueError('That link is not valid')")
        self.assertEqual((shown, thrown), ([], [(1, "That link is not valid")]))

    def test_the_line_is_right(self):
        self.assertEqual(lw.js_words('/* one\ntwo */\nact("Try again")')[0], [(3, "Try again")])

    def test_python_without_its_descriptions_and_log(self):
        source = '"""About this file."""\ndef f():\n "What it does."\n log("Only for the log")\n return {"error": "Try again later."}'
        self.assertEqual(py(source), ["Try again later."])

    def test_it_still_sees_nearly_everything_in_the_list(self):
        words = list(lw.listed().values())
        seen = [w for w in words if lw.reads_as_words(w)]
        self.assertGreater(len(words), 300)
        self.assertGreater(len(seen) / len(words), 0.9)


class Advice(unittest.TestCase):
    def test_what_must_work_without_the_list_stays_in_english(self):
        for name in ("fy-rescue.js", "inject.js", "bar.js", "fy-badge.js"):
            with self.subTest(name):
                self.assertIn("stay in English", advice(name, 2, 1))
                self.assertNotIn("core.word", advice(name, 2, 1))
        self.assertIn("core.word", advice("fy-home.js", 2, 1))


class Window(unittest.TestCase):
    def test_no_script_of_the_window_has_new_loose_words(self):
        known = lw.known()
        for name, count in lw.window_counts().items():
            with self.subTest(name):
                self.assertLessEqual(
                    count, known.get(name, 0), advice(name, count, known.get(name, 0))
                )


if __name__ == "__main__":
    unittest.main()
