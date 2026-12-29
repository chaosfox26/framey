"""The example plugin examples/home-lamp: Framey accepts it, and it asks only for what it uses."""

import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fy_home_ask
import fy_home_fetch
import fy_pkg

FOLDER = ROOT / "examples" / "home-lamp"


class HomeLampTests(unittest.TestCase):
    def setUp(self):
        self.about = json.loads((FOLDER / "plugin.json").read_text())
        self.page = (FOLDER / "main.js").read_text()

    def test_framey_accepts_it_and_reads_every_word_of_what_it_asks_for(self):
        said = fy_pkg.normalize_manifest(self.about)
        self.assertTrue(said["ok"], said["errors"])
        self.assertEqual(said["value"]["id"], FOLDER.name)
        self.assertEqual(self.about["api"], 1)
        asked = fy_home_ask.declared(self.about)
        self.assertEqual(list(asked), list(self.about["home"]))
        for key, says in self.about["home"].items():
            self.assertEqual({k: asked[key][k] for k in says}, says)

    def test_the_page_uses_exactly_the_device_it_asks_for(self):
        links = re.findall(r'"(home://[^"]*)"', self.page)
        self.assertTrue(links)
        used = {fy_home_fetch.URL.fullmatch(link).group(1) for link in links}
        used |= set(re.findall(r'home\.\w+\("(\w+)"\)', self.page))
        self.assertEqual(used, set(self.about["home"]))

    def test_no_address_stands_in_it_and_it_reads_in_a_minute(self):
        for file in FOLDER.iterdir():
            self.assertNotRegex(file.read_text(), r"\d+\.\d+\.\d+\.\d+|https?://", file.name)
        self.assertLess(len(self.page.splitlines()), 45)


if __name__ == "__main__":
    unittest.main()
