"""A network address is hidden wherever it stands in a sentence. All values are made up."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import fy_redact

ADDRESSES = ("192.168.1.5", "192.0.2.44")
AROUND = (
    "Could not reach %s.",
    "Could not reach %s. Try again",
    "Could not reach %s...",
    "Looking for ...%s",
    "from ip_%s_old",
    "%s.",
    "(%s).",
    "%s, then",
    "http is %s:80.",
)
# Not an address: a part of a longer number, or of a word.
KEPT = ("version 1.2.3.4.5 here", "version 3.9.1.", "build v1.2.3.4a", "1.2.3")


class AddressTests(unittest.TestCase):
    def test_an_address_is_hidden_beside_a_dot_or_a_line_below(self):
        for address in ADDRESSES:
            for around in AROUND:
                for clean in (fy_redact.strict, fy_redact.readable):
                    with self.subTest(around=around, clean=clean.__name__):
                        self.assertNotIn(address, clean(around % address))

    def test_a_version_stays(self):
        for text in KEPT:
            for clean in (fy_redact.strict, fy_redact.readable):
                with self.subTest(text=text, clean=clean.__name__):
                    self.assertEqual(clean(text), text)


if __name__ == "__main__":
    unittest.main()
