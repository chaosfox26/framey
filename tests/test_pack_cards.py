"""The cards in "Make your own" are one file in the download. Each stays a file of its own in the project.

Here: the one file is up to date, a plugin made from a card is the card's own files to the last
byte, and damage to the one file costs only cards.
"""

import asyncio
import json
import pathlib
import shutil
import sys
import tempfile
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures/j"), str(HERE.parent), str(HERE.parent / "tools")]

import jharness as H
import pack_cards
from test_fy_guest import GuestCase

import fy_starters

ROOT = HERE.parent
AGAIN = "Run `python3 -B tools/pack_cards.py` and commit starters/cards.jsonl"


def host(root):
    return types.SimpleNamespace(ROOT=root, API_GENERATION=1, VERSION="1.1.0")


class TheOneFile(unittest.TestCase):
    def setUp(self):
        """An installed Framey has the one file and none of the others."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.installed = pathlib.Path(folder.name)
        (self.installed / "starters").mkdir()
        shutil.copy(ROOT / fy_starters.FILE, self.installed / fy_starters.FILE)

    def test_it_is_up_to_date(self):
        there = (ROOT / fy_starters.FILE).read_bytes()
        self.assertTrue(there == pack_cards.pack(ROOT / "starters"), AGAIN)

    def test_a_plugin_made_from_a_card_is_the_cards_own_files_to_the_last_byte(self):
        rows = json.loads((ROOT / "starters/index.json").read_text(encoding="utf-8"))
        self.assertGreater(len(rows), 30)
        for row in rows:
            with self.subTest(card=row["id"]), tempfile.TemporaryDirectory() as folder:
                folder = pathlib.Path(folder)
                fy_starters.write(host(self.installed), folder, row["id"], "my-lamp", "My lamp")
                made = {f.name: f.read_bytes() for f in folder.iterdir()}
                about = json.loads(made.pop("plugin.json"))
                self.assertEqual((about["id"], about["name"]), ("my-lamp", "My lamp"))
                own = {"main.js": row["id"] + ".js", "backend.py": row["id"] + ".py"}
                wanted = {n: ROOT / "starters" / own[n] for n in own}
                wanted = {n: f.read_bytes() for n, f in wanted.items() if f.is_file()}
                self.assertEqual(made, wanted)

    def test_every_card_is_a_line_of_its_own(self):
        """So a damaged line costs one card, and two people who add cards rarely meet."""
        rows = json.loads((ROOT / "starters/index.json").read_text(encoding="utf-8"))
        lines = (ROOT / fy_starters.FILE).read_bytes().splitlines()
        self.assertEqual([json.loads(x)["id"] for x in lines], [x["id"] for x in rows])


class MadeFromAFolder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.rows = [{"id": "lamp", "title": "A lamp"}, {"id": "bell", "title": "A bell"}]
        self.put("lamp.js", 'say("on");\n')
        self.put("lamp.py", "ON = True\n")
        self.put("bell.js", 'say("ding \u2028 \U0001f514");\n')

    def put(self, name, text):
        (self.folder / name).write_text(text, encoding="utf-8")

    def pack(self):
        self.put("index.json", json.dumps(self.rows))
        return pack_cards.pack(self.folder)

    def test_a_card_is_its_row_and_its_code(self):
        lamp, bell = map(json.loads, self.pack().decode().removesuffix("\n").split("\n"))
        code = {"main.js": 'say("on");\n', "backend.py": "ON = True\n"}
        self.assertEqual(lamp, {"id": "lamp", "title": "A lamp", "code": code})
        self.assertEqual(bell["code"], {"main.js": 'say("ding \u2028 \U0001f514");\n'})

    def test_a_mistake_is_named_and_nothing_is_made(self):
        def without_a_script():
            self.rows.append({"id": "horn"})

        def without_a_row():
            self.put("horn.js", "1;\n")

        def twice():
            self.rows.append({"id": "lamp"})

        def a_name_that_leads_elsewhere():
            self.rows.append({"id": "../lamp"})

        for mistake, said in (
            (without_a_script, "horn.js"),
            (without_a_row, "horn.js"),
            (twice, "lamp"),
            (a_name_that_leads_elsewhere, "../lamp"),
        ):
            with self.subTest(mistake.__name__):
                self.setUp()
                mistake()
                with self.assertRaisesRegex(ValueError, said.replace(".", r"\.")):
                    self.pack()


class InACheckout(unittest.TestCase):
    """Whoever writes a card has the project itself, and Framey runs from there."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        shutil.copytree(ROOT / "starters", self.root / "starters")
        (self.root / "tools").mkdir()
        shutil.copy(ROOT / "tools/pack_cards.py", self.root / "tools")
        (self.root / ".git").mkdir()
        self.said = []
        self.host = host(self.root)
        self.host.log = lambda *words: self.said.append(" ".join(map(str, words)))

    def script(self, card="slider"):
        found = [c["code"]["main.js"] for c in fy_starters.cards(self.host) if c["id"] == card]
        return found[0] if found else None

    def test_a_changed_card_is_seen_at_once(self):
        (self.root / "starters/slider.js").write_text('"changed";\n')
        self.assertEqual(self.script(), '"changed";\n')
        made = self.root / "made"
        made.mkdir()
        fy_starters.write(self.host, made, "slider", "my-lamp", "My lamp")
        self.assertEqual((made / "main.js").read_text(), '"changed";\n')

    def test_a_mistake_is_logged_and_the_cards_of_before_stay(self):
        before = self.script()
        (self.root / "starters/horn.js").write_text("1;\n")
        self.assertEqual(self.script(), before)
        self.assertIn("horn.js", " ".join(self.said))

    def test_an_installed_framey_reads_only_the_one_file(self):
        """Files of an older version that somebody left there are not cards of this one."""
        (self.root / ".git").rmdir()
        before = self.script()
        (self.root / "starters/slider.js").write_text('"left over";\n')
        self.assertEqual(self.script(), before)

    def test_reading_the_cards_again_and_again_leaves_nothing_behind(self):
        before = list(sys.path)
        for _ in range(3):
            fy_starters.cards(self.host)
        self.assertLessEqual(len(sys.path), len(before) + 1)


class Damage(GuestCase):
    """What a person still has when the one file is damaged on their headset."""

    def file(self):
        return self.loader.root / fy_starters.FILE

    async def cards(self):
        return [c["id"] for c in (await self.loader.core("try_cards"))["cards"]]

    async def test_a_damaged_line_costs_that_card_and_no_other(self):
        whole = await self.cards()
        lines = self.file().read_bytes().split(b"\n")
        for damage in (b"", b"{", b"\xff" * 40, b"[]", b'{"id": "lamp"}', lines[2][:-40]):
            with self.subTest(damage=damage[:20]):
                self.file().write_bytes(b"\n".join([*lines[:2], damage, *lines[3:]]))
                self.assertEqual(await self.cards(), whole[:2] + whole[3:])

    async def test_a_file_that_was_cut_off_keeps_the_cards_before_the_cut(self):
        whole = await self.cards()
        data = self.file().read_bytes()
        self.file().write_bytes(data[: len(data) // 2])
        self.assertEqual(await self.cards(), whole[: len(await self.cards())])
        self.assertGreater(len(await self.cards()), 5)

    async def test_a_damaged_file_is_named_and_the_repair_offered(self):
        """Some cards are gone. Without a word, nobody would know that there were more."""
        startup = self.loader.fy.use("fy_startup")
        await self.cards()
        self.assertIsNone(self.loader.fy.UNREPAIRED)
        data = self.file().read_bytes()
        self.file().write_bytes(data[: len(data) // 2])
        self.assertGreater(len(await self.cards()), 5)
        async with asyncio.timeout(20):
            while not self.loader.fy.UNREPAIRED:
                await asyncio.sleep(0.01)
        self.assertEqual(self.loader.fy.UNREPAIRED, startup.words([fy_starters.FILE]))

    async def test_code_under_another_name_is_no_card(self):
        """What is written into a new plugin are these two files and no others."""
        card = {"id": "lamp", "title": "A lamp", "code": {"main.js": "1", "../x.js": "2"}}
        self.file().write_text(json.dumps(card) + "\n")
        self.assertEqual(await self.cards(), [])

    async def test_without_the_file_there_are_no_cards_and_the_rest_works(self):
        self.loader.plugin("lamp")
        self.file().unlink()
        self.assertEqual(await self.cards(), [])
        self.assertEqual((await self.loader.core("try_start", "slider"))["code"], "no_card")
        new = await self.loader.core("own_make", {"card": "slider", "name": "My lamp"})
        self.assertEqual(new["code"], "no_card")
        self.assertEqual([x["id"] for x in await self.loader.core("list")], ["lamp"])


class DamagedFromTheStart(unittest.IsolatedAsyncioTestCase):
    async def test_framey_starts_and_offers_the_repair(self):
        for damage in (None, b"", b"\x00\xff no cards"):
            with self.subTest(damage=damage):

                def spoil(loader, damage=damage):
                    file = loader.root / fy_starters.FILE
                    file.unlink() if damage is None else file.write_bytes(damage)

                loader = H.Loader(prepare=spoil)
                self.addAsyncCleanup(loader.close)
                self.assertEqual(loader.fy.damaged(), [])
                loader.fy.use("fy_startup").name_lost_files(loader.fy.host)
                named = fy_starters.FILE in (loader.fy.UNREPAIRED or "")
                self.assertEqual(named, not damage)
                self.assertEqual((await loader.core("try_cards"))["cards"], [])


if __name__ == "__main__":
    unittest.main()
