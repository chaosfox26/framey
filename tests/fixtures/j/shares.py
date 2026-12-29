"""Shares one long list of cases out over several test files, because each file has its own time limit.

test_NAME_share1.py, test_NAME_share2.py and so on each take every Nth case, N being how many such
files there are. So a new file of Framey finds its place by itself. Are the shares too long, copy one
of them under the next number, and each gets shorter. test_shares.py holds that no case is left out.
"""

import pathlib
import re

TESTS = pathlib.Path(__file__).resolve().parents[2]
NAME = re.compile(r"(test_\w+_share)(\d+)\.py")


def share(file, cases):
    """The cases for this test file."""
    family, number = NAME.fullmatch(pathlib.Path(file).name).groups()
    return list(cases)[int(number) - 1 :: len(list(TESTS.glob(family + "*.py")))]
