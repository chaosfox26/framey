"""With any one of its modules missing, Framey starts, helps the person and stops.

What "helps" means is in fixtures/j/module_cases.py. The files come from the loader's own
MANIFEST, so a new module is covered at once. test_module_failures_broken.py does the same for
modules that are there and do not load, test_module_failures_others.py for files that are not
Python. They are apart because each start takes a second or two, and there are many. That Framey can also repair itself is tested for each part
in test_fy_any_part_update.py. The window's scripts are loaded damaged in
tests/js/module-failures.test.js.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

import jharness as H
from module_cases import files, problem_with


class MissingModuleTests(unittest.TestCase):
    def test_a_whole_framey_does_all_of_it(self):
        """Otherwise the test below could pass or fail for a reason of its own."""
        self.assertIsNone(problem_with("icon.svg", (H.REPO / "icon.svg").read_text()))

    def test_with_any_one_module_missing(self):
        for name in files(".py"):
            with self.subTest(file=name):
                self.assertIsNone(problem_with(name, None))


if __name__ == "__main__":
    unittest.main()
