"""With any one of its modules broken, Framey starts, helps the person and stops.

Broken means: the file is there and does not load. test_module_failures.py says the rest.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

from module_cases import files, problem_with


class BrokenModuleTests(unittest.TestCase):
    def test_with_any_one_module_broken(self):
        for name in files(".py"):
            with self.subTest(file=name):
                self.assertIsNone(problem_with(name, "def broken(:\n"))


if __name__ == "__main__":
    unittest.main()
