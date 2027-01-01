"""One damaged or missing window file is left out and named. The others still load."""

import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

MISTAKE = "/*made-up mistake*/ (("
FIRST = (H.REPO / "inject.js").read_text()


class ParsingPage(H.Page):
    """Answers as a browser does when a script does not parse, or when the first file is absent."""

    def __init__(self, first):
        super().__init__()
        self.first = first

    async def send(self, obj):
        script = obj["params"].get("expression", "")
        error = None
        if MISTAKE in script:
            error = "SyntaxError: made-up"
        elif script.startswith("(function(__fyt){") and self.first not in script:
            error = "ReferenceError: __FY is not defined"
        if error is None:
            await super().send(obj)
            return
        self.sent.append(obj)
        self.q.put_nowait(json.dumps({"id": obj["id"], "result": H.refusal(error)}))

    def panels(self):
        return [e for e in self.exprs() if e.startswith("(function(__fyt){")]

    def checks(self):
        return [e for e in self.exprs() if e.startswith("(function(){") and e.endswith("\n})")]

    def cards(self):
        return [e for e in self.exprs() if "Framey needs a repair" in e and "left out" in e]


class PanelPartTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy

    def spoil(self, name, kind="damaged"):
        path = self.loader.root / name
        if kind == "missing":
            path.unlink()
        elif kind == "not text":
            path.write_bytes(b"\xff\xfe\x00")
        else:
            path.write_text(path.read_text() + "\n" + MISTAKE)

    async def restart(self):
        await self.loader.close()
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy

    async def attach(self):
        page, task = await H.attach(self.loader, "main", ParsingPage(FIRST))
        self.addCleanup(task.cancel)
        return page

    def loaded(self):
        return getattr(self.fy.LIVE.get("main"), "core", None)

    async def test_each_broken_file_is_left_out_named_and_the_rest_still_load(self):
        for name in self.fy.PANEL_JS[1:]:
            for kind in ("damaged", "missing", "not text"):
                with self.subTest(file=name, kind=kind):
                    await self.restart()
                    others = [f for f in self.fy.PANEL_JS if f != name]
                    self.spoil(name, kind)
                    page = await self.attach()
                    self.assertTrue(await H.settle(self.loaded))
                    self.assertTrue(await H.settle(page.cards))
                    self.assertIn(name, page.cards()[-1])
                    self.assertIn(name, self.loader.errors.getvalue())
                    # Only a file that has to be found costs a second try.
                    self.assertEqual(len(page.panels()), 2 if kind == "damaged" else 1)
                    for other in others:
                        self.assertIn((self.loader.root / other).read_text(), page.panels()[-1])

    async def test_two_damaged_files_are_both_named(self):
        self.spoil("fy-catalog.js")
        self.spoil("fy-picker.js")
        page = await self.attach()
        self.assertTrue(await H.settle(page.cards))
        self.assertIn("fy-catalog.js, fy-picker.js", page.cards()[-1])

    async def test_a_repaired_file_is_used_again_without_a_restart(self):
        whole = (self.loader.root / "fy-catalog.js").read_text()
        self.spoil("fy-catalog.js")
        await self.attach()
        self.assertTrue(await H.settle(self.loaded))
        self.assertNotIn(whole, self.fy.main_code()[0][0])
        (self.loader.root / "fy-catalog.js").write_text(whole)
        self.assertIn(whole, self.fy.main_code()[0][0])

    async def test_with_german_a_broken_file_of_its_sentences_leaves_the_window_and_the_way_to_english(self):
        said = "fy-said.js"
        for kind in ("damaged", "cut off", "missing", "not text"):
            with self.subTest(kind=kind):
                await self.restart()
                await self.loader.core("prefs_set", {"lang": "de"})
                path = self.loader.root / said
                if kind == "cut off":
                    path.write_text(path.read_text()[:900] + MISTAKE)
                else:
                    self.spoil(said, kind)
                page = await self.attach()
                self.assertTrue(await H.settle(self.loaded), "the window stayed shut")
                self.assertTrue(await H.settle(page.cards))
                self.assertIn(said, page.cards()[-1])
                window = page.panels()[-1]
                self.assertNotIn("core.saying = ", window)
                self.assertIn(json.dumps("Schließen"), window, "the words of the list are still German")
                for other in self.fy.PANEL_JS:
                    self.assertIn((self.loader.root / other).read_text(), window)
                self.assertEqual(await self.loader.core("language_set", {"code": "en"}), {"ok": True})
                self.assertNotIn("words/", self.fy.main_code()[0][0])

    async def test_a_broken_first_file_is_named_with_a_way_back(self):
        first = self.fy.PANEL_JS[0]
        for kind in ("damaged", "missing", "not text"):
            with self.subTest(kind=kind):
                await self.restart()
                self.spoil(first, kind)
                with mock.patch.object(self.fy, "kept_works", return_value=True):
                    page = await self.attach()
                    self.assertTrue(
                        await H.settle(
                            lambda: [e for e in page.exprs() if "Framey needs a repair" in e]
                        )
                    )
                card = [e for e in page.exprs() if "Framey needs a repair" in e][-1]
                self.assertIn(first, card)
                self.assertIn(self.fy.CARD_TOKEN, card)
                self.assertIn('"previous": true', card)
                self.assertIsNone(self.loaded())

    async def without_the_first_file(self):
        """Its page, and what was asked to bring the version of before back."""
        self.spoil(self.fy.PANEL_JS[0])
        kept = self.loader.root.with_name("framey.bak")
        kept.mkdir()
        (kept / self.fy.PANEL_JS[0]).write_text(FIRST)
        roll = mock.AsyncMock(return_value={"ok": True, "restart": True})
        with (
            mock.patch.object(self.fy, "kept_works", return_value=self.kept),
            mock.patch.object(self.fy.use("fy_rescue"), "ask_framey", roll),
        ):
            page = await self.attach()
            card = lambda: [e for e in page.exprs() if "Framey needs a repair" in e]
            self.assertTrue(await H.settle(lambda: self.loader.restarts or card()))
        return card(), [call.args[1] for call in roll.await_args_list]

    async def test_without_the_first_file_the_version_of_before_comes_back_by_itself(self):
        self.kept = True
        card, asked = await self.without_the_first_file()
        self.assertEqual((card, asked, self.loader.restarts), ([], ["loader_roll"], 1))
        self.assertIn("goes back to its previous version", self.loader.errors.getvalue())

    async def test_without_a_whole_version_of_before_the_card_asks(self):
        self.kept = False
        card, asked = await self.without_the_first_file()
        self.assertEqual((bool(card), asked, self.loader.restarts), (True, [], 0))

    async def test_a_persons_own_working_copy_is_never_replaced(self):
        self.kept = True
        (self.loader.root / ".git").mkdir()
        card, asked = await self.without_the_first_file()
        self.assertEqual((bool(card), asked, self.loader.restarts), (True, [], 0))

    async def test_a_window_that_stays_broken_is_searched_only_once(self):
        session = self.fy.use("fy_session")
        real = session.asyncio

        class Quick:
            def __getattr__(self, name):
                return getattr(real, name)

            async def sleep(self, seconds):
                await real.sleep(0.05 if seconds == 5 else seconds)

        session.asyncio = Quick()
        self.addCleanup(setattr, session, "asyncio", real)
        self.spoil(self.fy.PANEL_JS[0])
        page = await self.attach()
        cards = lambda: [e for e in page.exprs() if "Framey needs a repair" in e]
        self.assertTrue(await H.settle(cards))
        # The others are not asked about: nothing works without the first file. That one is looked at again, and each
        # time the page is asked about a harmless script too.
        times = 2 * (1 + self.fy.use("fy_rescue").LOOKS)
        self.assertTrue(await H.settle(lambda: len(page.checks()) == times))
        searched, shown = page.checks(), len(cards())
        self.assertTrue(all(MISTAKE in it or it == "(function(){\n})" for it in searched))
        self.assertTrue(await H.settle(lambda: len(cards()) > shown + 2))
        self.assertEqual(page.checks(), searched)

    async def test_a_healthy_window_is_sent_once_with_no_extra_questions(self):
        page = await self.attach()
        self.assertTrue(await H.settle(self.loaded))
        self.assertEqual(len(page.panels()), 1)
        self.assertEqual(page.checks(), [])


if __name__ == "__main__":
    unittest.main()
