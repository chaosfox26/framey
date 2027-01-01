"""Framey goes back to the version of before only when the file its window needs is damaged on the disk, and then says so.

A real kept copy and the real way back. The page is made up and answers as a browser does.
"""

import asyncio
import json
import pathlib
import shutil
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures/j")]

import jharness as H
import test_fy_panel_parts as parts

OLD, HARMLESS = "b" * 40, "(function(){\n})"
WINDOW = "(function(__fyt){"


class Quick:
    """The clock of the part that is tested, with the five seconds between two looks made short."""

    def __getattr__(self, name):
        return getattr(asyncio, name)

    @staticmethod
    async def sleep(seconds):
        await asyncio.sleep(0.03 if seconds == 5 else seconds)

    @staticmethod
    async def wait_for(it, seconds):
        return await asyncio.wait_for(it, 0.2 if seconds == 5 else seconds)


class OddPage(parts.ParsingPage):
    """odd(script): what this page answers instead of the truth, or None. "silent" is no answer at all."""

    def __init__(self, odd):
        super().__init__(parts.FIRST)
        self.odd = odd

    async def send(self, obj):
        script = obj["params"].get("expression", "")
        kind = "window" if script.startswith(WINDOW) else None
        if script.startswith("(function(){") and script.endswith("\n})"):
            kind = "harmless" if script == HARMLESS else "check"
        said = self.odd(kind) if kind else None
        if said is None and "\0" in script:
            said = refused("SyntaxError: Invalid or unexpected token")
        if said is None:
            return await super().send(obj)
        self.sent.append(obj)
        if said != "silent":
            self.q.put_nowait(json.dumps({"id": obj["id"], **said}))


def refused(why):
    return {"result": H.refusal(why)}


class GoesBackCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await self.begin()

    async def begin(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.first = self.root / self.fy.PANEL_JS[0]
        self.kept = self.root.with_name("framey.bak")
        shutil.copytree(self.root, self.kept, ignore=shutil.ignore_patterns("plugins", "store"))
        (self.kept / ".version").write_text(OLD)
        self.loader.plugin("mine", {"api": 1}, "1")
        session = self.fy.use("fy_session")
        self.enterContext(mock.patch.object(session, "asyncio", Quick()))
        self.enterContext(mock.patch.object(self.fy.use("fy_rescue"), "BETWEEN", 0, create=True))
        self.fy.before_restart = mock.AsyncMock()  # It waits a second for the page.

    def spoil(self, folder=None):
        path = (folder or self.root) / self.first.name
        path.write_text(path.read_text() + "\n" + parts.MISTAKE)

    async def open(self, odd=lambda kind: None):
        page, task = await H.attach(self.loader, "main", OddPage(odd))
        self.addCleanup(task.cancel)
        return page

    def loaded(self):
        return getattr(self.fy.LIVE.get("main"), "core", None)

    def log(self):
        return self.loader.errors.getvalue()

    async def card(self, page):
        shown = lambda: [e for e in page.exprs() if "Framey needs a repair" in e]
        self.assertTrue(await H.settle(shown), self.log())
        return shown()[-1]

    def nothing_was_replaced(self):
        self.assertEqual(self.fy.loader_sha(), H.SHA, self.log())
        self.assertEqual((self.kept / ".version").read_text(), OLD)
        self.assertEqual(self.loader.restarts, 0)

    async def went_back(self):
        self.assertTrue(await H.settle(lambda: self.loader.restarts, 60), self.log())
        self.assertEqual((self.fy.loader_sha(), self.kept.exists()), (OLD, False))


class NotForNothing(GoesBackCase):
    async def test_a_whole_file_that_once_could_not_be_read(self):
        real, failed = pathlib.Path.read_text, []

        def read(path, *args, **more):
            if path == self.first and not failed:
                failed.append(path)
                raise OSError(5, "Input/output error")
            return real(path, *args, **more)

        with mock.patch.object(pathlib.Path, "read_text", read):
            await self.open()
            self.assertTrue(await H.settle(self.loaded), self.log())
        self.nothing_was_replaced()

    async def test_a_whole_file_that_the_page_once_refused(self):
        for why in ("SyntaxError: x", "Error: stopped"):
            for kinds in (["window"], ["window", "check"]):
                with self.subTest(why=why, kinds=kinds):
                    await self.begin()
                    left = list(kinds)

                    def odd(kind, left=left, why=why):
                        if kind in left:
                            left.remove(kind)
                            return refused(why)

                    await self.open(odd)
                    self.assertTrue(await H.settle(self.loaded), self.log())
                    self.assertEqual(left, [])
                    self.nothing_was_replaced()

    async def test_a_page_that_refuses_everything_or_is_gone_or_answers_late(self):
        """Also when the file really is damaged: only a page that takes a harmless script can say so."""
        gone = {"error": {"message": "Cannot find default execution context"}}
        for name, answer in (("all", refused("SyntaxError: x")), ("gone", gone), ("late", "silent")):
            with self.subTest(name):
                await self.begin()
                state = {"well": False, "asked": 0}

                def odd(kind, state=state, answer=answer):
                    if state["well"]:
                        return None
                    state["asked"] += kind == "check"
                    return refused("SyntaxError: x") if kind == "window" else answer

                await self.open(odd)
                self.assertTrue(await H.settle(lambda state=state: state["asked"] > 2), self.log())
                self.nothing_was_replaced()
                state["well"] = True
                self.assertTrue(await H.settle(self.loaded), self.log())
                self.nothing_was_replaced()

    async def test_a_disk_that_does_not_answer_brings_the_card_and_the_window_once_it_does(self):
        real_text, real_bytes, bad = pathlib.Path.read_text, pathlib.Path.read_bytes, [True]

        def failing(real):
            def read(path, *args, **more):
                if path == self.first and bad:
                    raise OSError(5, "Input/output error")
                return real(path, *args, **more)

            return read

        with (
            mock.patch.object(pathlib.Path, "read_text", failing(real_text)),
            mock.patch.object(pathlib.Path, "read_bytes", failing(real_bytes)),
        ):
            page = await self.open()
            self.assertIn(self.first.name, await self.card(page))
            probes = lambda: sum("typeof window.Framey" in e for e in page.exprs())
            seen = probes()
            self.assertTrue(await H.settle(lambda: probes() > seen + 3))
            self.assertEqual(len(page.panels()), 1, "the window is not sent again meanwhile")
            self.nothing_was_replaced()
            bad.clear()
            self.assertTrue(await H.settle(self.loaded), self.log())
        self.nothing_was_replaced()

    async def test_a_newer_version_that_an_update_puts_in_meanwhile_stays(self):
        whole = self.first.read_text()
        self.spoil()
        self.fy.UPDATING = asyncio.Lock()
        await self.fy.UPDATING.acquire()
        page = await self.open()
        await self.card(page)  # It waits, and says why the window is shut.
        self.first.write_text(whole)
        self.fy.UPDATING.release()
        self.assertTrue(await H.settle(self.loaded), self.log())
        self.nothing_was_replaced()

    async def test_a_kept_version_whose_own_file_is_damaged_too(self):
        self.spoil()
        self.spoil(self.kept)
        page = await self.open()
        self.assertIn(self.first.name, await self.card(page))
        self.nothing_was_replaced()


class Told(GoesBackCase):
    async def test_a_damaged_file_brings_the_version_of_before_back_and_a_page_says_so(self):
        cases = {
            "no script": self.spoil,
            "zeros": lambda: self.first.write_bytes(b"\0" * 5000),
            "not text": lambda: self.first.write_bytes(b"\xff\xfe\x00"),
            "empty": lambda: self.first.write_text(""),
            "missing": lambda: self.first.unlink(),
        }
        for name, damage in cases.items():
            with self.subTest(name):
                await self.begin()
                damage()
                await self.open()
                await self.went_back()
                page = self.root / "plugins/framey-before"
                about = json.loads((page / "plugin.json").read_text())
                self.assertEqual((about["name"], about["kept"]), ("Framey went back", OLD))
                said = (page / "main.js").read_text()
                for words in ("was damaged", "version from before", "plugins and settings", "Settings"):
                    self.assertIn(words, said)
                self.assertTrue((self.root / "plugins/mine/main.js").is_file())

    async def test_the_page_stays_with_that_version_and_goes_with_the_next(self):
        part, page = self.fy.use("fy_first_minute"), self.root / "plugins/framey-before"
        part.leave_page(self.fy.host, part.BEFORE, part.before_page(self.fy.host, H.SHA))
        part.remove_went_back(self.fy.host)
        self.assertTrue(page.is_dir())
        (self.root / ".version").write_text("c" * 40)
        part.remove_went_back(self.fy.host)
        self.assertFalse(page.exists())

    async def test_the_page_speaks_german(self):
        await self.loader.core("prefs_set", {"lang": "de"})
        part = self.fy.use("fy_first_minute")
        files = part.before_page(self.fy.host, OLD)
        for words in part.BEFORE_WORDS:
            self.assertNotIn(json.dumps(words), files["main.js"])
        self.assertEqual(json.loads(files["plugin.json"])["name"], "Die alte Version ist zurück")

    async def test_the_same_version_is_not_offered_again_at_once(self):
        tag = "v" + self.fy.VERSION
        for before, state in ((tag, ""), ("", ""), ("v99.0.0", "update")):
            with self.subTest(before):
                await self.begin()
                self.loader.prefs(autocheck=True, notify_loader=True)
                settings = self.fy.settings()
                settings["updates"] = {"loader": {"tag": before, "state": "update"}}
                self.fy.save(settings)
                self.spoil()
                await self.open()
                await self.went_back()
                kept = self.fy.settings()["updates"]
                self.assertEqual(kept["loader"].get("state", ""), state)
                self.assertEqual(kept["seen"]["loader"], tag)
                self.assertFalse(self.fy.upd().auto.due(self.fy.now() + 3600))
                self.assertEqual(self.fy.badge_n(), int(state == "update"), "another version still counts")

    async def test_a_restart_that_fails_is_not_called_a_failed_way_back(self):
        self.spoil()
        refuses = mock.Mock(side_effect=FileNotFoundError("systemctl"))
        with mock.patch.object(self.fy, "restart", refuses):
            await self.open()
            self.assertTrue(await H.settle(lambda: "could not restart" in self.log()), self.log())
        self.assertEqual(self.fy.loader_sha(), OLD)
        self.assertNotIn("could not be put back", self.log())
        self.assertEqual(refuses.call_count, 1)


class Blame(GoesBackCase):
    async def test_a_plugins_own_error_stays_the_plugins_while_a_file_is_missing(self):
        lost = self.fy.use("fy_session").PART_LOST
        (self.root / "fy-news.js").unlink()
        for why, want in (
            ("SyntaxError: Unexpected identifier 'x'", "SyntaxError: Unexpected identifier 'x'"),
            ("TypeError: y is not a function", lost + " TypeError: y is not a function"),
        ):
            with self.subTest(why):

                class Page(OddPage):
                    async def send(self, obj, why=why):
                        text = json.dumps(obj["params"])
                        if "function(){return this.lostFiles()}" in text:
                            said = {"result": {"value": ["fy-news.js"]}}
                        elif "(function(Framey){" in text:
                            said = H.refusal(why)
                        else:
                            return await super().send(obj)
                        self.sent.append(obj)
                        self.q.put_nowait(json.dumps({"id": obj["id"], "result": said}))

                self.fy.FAILS.clear()
                page, task = await H.attach(self.loader, "main", Page(lambda kind: None))
                said = lambda page=page: any(e.startswith("Framey.fail(") for e in page.exprs())
                self.assertTrue(await H.settle(said), self.log())
                self.assertEqual(self.fy.FAILS["mine"]["msg"], want)
                notice = [e for e in page.exprs() if e.startswith("Framey.fail(")][-1]
                self.assertIn(json.dumps(want if want == why else "Part of Framey is missing or damaged."), notice, "a long notice is cut off")
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)


if __name__ == "__main__":
    unittest.main()
