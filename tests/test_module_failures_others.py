"""With any one of its other files missing, Framey starts, helps the person and stops.

Those are the window's scripts, the icon and the lists. test_module_failures.py says the rest.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

from module_cases import files, problem_with


class OtherFileTests(unittest.TestCase):
    def test_with_any_one_missing(self):
        others = sorted(set(files()) - set(files(".py")))
        self.assertGreater(len(others), 40)
        for name in others:
            with self.subTest(file=name):
                self.assertIsNone(problem_with(name, None))


if __name__ == "__main__":
    unittest.main()
