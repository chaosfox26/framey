"""One file with a mistake never takes the rest of Framey with it: tried with a real browser and each file in turn.

The files come from the lists that Framey itself uses, so a new one is tried from its first day. A made-up page cannot
stand in here: a browser hands out the error of a script it refused as if it were the script's own answer, and Framey
once took that for its window, gave the plugins the blame and turned them all off.

One browser and one Framey serve all tests here, because starting them takes longest. Each file fails once alone. Finding
one that is no script means asking about every file, so there several are damaged together, and each must be named.
"""

import asyncio
import contextlib
import functools
import itertools
import json
import sys
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures/j")]
import jharness as H  # noqa: E402
import steam_standin as standin  # noqa: E402

MISTAKES = {
    "does not parse": "this is (not code\n",
    "fails at once": "throw new Error('made up');\n",
}
KEY = "/routes/?vrOverlayKey=valve.steam.gamepadui."
# Without these the window opens, but only these of the two plugins have their page. No other file may come in here.
NO_PAGES = {"fy-registry.js": [], "fy-old-plugins.js": ["new"]}
PAGE = "Framey.register({ render(box) { box.textContent = 'made up'; } });"
SEEN = """JSON.stringify([window.Framey ? Framey.plugins.map(x => x.id) : null, !!window.FYBar?.button, !!window.FYBar?.badge,
    document.getElementById('framey-rescue')?.textContent || ""])"""
PRESS = """(() => { const button = [...document.querySelectorAll('#framey-rescue button')]
    .find(it => it.textContent === 'Framey reparieren'); button?.click(); return !!button; })()"""
# These do not go into Framey's window or Steam's bar by themselves: the card, and two switches for makers.
APART = {"fy-rescue.js", "fy-inside.js", "fy-react-tools.js"}
TOGETHER = 8
ENOUGH = 3  # So many failures say it. Each waits its whole time, and the others would only hide the reason.


class EmptySteam(standin.StandIn):
    """A browser with Steam's two pages, and nothing in them."""

    def __init__(self):
        self.files = {"/": "<!doctype html><title>SharedJSContext</title><body><div>Steam</div>"}
        self.plugins, self.ready = {}, "true"

    def __enter__(self):
        super().__enter__()
        for name in ("main", "bar"):
            at = "http://127.0.0.1:%d/json/new?%s%s%s" % (self.port, self.origin, KEY, name)
            urllib.request.urlopen(urllib.request.Request(at, method="PUT"), timeout=10).close()
        return self


def in_one_framey(test):
    """Framey goes on from one test to the next, on the same loop. Each begins with a whole one."""

    async def begin(self):
        await self.fy.refresh()
        await self.until(self.works, "a whole Framey", 30)
        await test(self)

    return functools.wraps(test)(lambda self: self.runner.run(begin(self)))


@unittest.skipIf(not standin.browser(), "NOT RUN: no Chromium for tests")
class BrokenFileTests(unittest.TestCase):
    failures = 0

    @classmethod
    def setUpClass(cls):
        steam = cls.enterClassContext(EmptySteam())
        cls.runner = cls.enterClassContext(asyncio.Runner())
        # With German and the pages for makers, so that no file of the window is left out.
        cls.loader = H.Loader(prefs={"dev.enabled": True, "lang": "de"})
        cls.addClassCleanup(lambda: cls.runner.run(cls.loader.close()))
        cls.fy = cls.loader.fy
        cls.fy.CDP = ("127.0.0.1", steam.port)
        cls.loader.plugin("new", {"api": 1}, PAGE)
        cls.loader.plugin("old", {}, PAGE)
        running = cls.runner.run(cls.start())
        cls.addClassCleanup(lambda: cls.runner.run(cls.end(running)))

    @classmethod
    async def start(cls):
        with mock.patch.object(asyncio.get_running_loop(), "add_signal_handler"):
            running = asyncio.ensure_future(cls.fy.main())
            await asyncio.sleep(0.05)
        return running

    @staticmethod
    async def end(task):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def seen(self, page):
        """What is in this page now, or None while there is no line to it."""
        line = self.fy.LIVE.get(page)
        try:
            return json.loads(await line.look(SEEN)) if line else None
        except (OSError, TypeError, asyncio.TimeoutError):
            return None

    async def works(self):
        main, bar = await self.seen("main"), await self.seen("bar")
        return main and bar and sorted(main[0] or ()) == ["new", "old"] and bar[1] and bar[2]

    async def until(self, true, what, seconds=12):
        end = asyncio.get_running_loop().time() + seconds
        while not await true():
            self.assertLess(asyncio.get_running_loop().time(), end, what + " did not happen")
            await asyncio.sleep(0.03)

    @contextlib.contextmanager
    def broken(self, kind, *files):
        """These files with this mistake, and whole again afterwards. What was said about others is forgotten."""
        if self.failures >= ENOUGH:
            self.fail("%d files failed, so the others were not tried" % self.failures)
        paths, fy = [self.loader.root / file for file in files], self.fy
        whole = [path.read_text() for path in paths]
        for path in paths:
            path.write_text(MISTAKES[kind])
        self.loader.errors.seek(0)
        self.loader.errors.truncate()
        fy.NOTED -= {it for it in fy.NOTED if it[0] == "damaged"}
        fy.CARD = fy.UNREPAIRED = None
        try:
            with self.subTest(files=files, kind=kind):
                try:
                    yield
                except Exception:
                    type(self).failures += 1
                    raise
        finally:
            for path, text in zip(paths, whole):
                path.write_text(text)

    def each(self, files):
        self.assertTrue(files)
        return itertools.product(files, MISTAKES)

    async def named(self, file):
        """On the card that offers the repair, in Steam's main page, and in the log."""

        async def there():
            main = await self.seen("main")
            return main and file in main[3] and file in self.loader.errors.getvalue()

        await self.until(there, "naming " + file)

    def nobody_is_blamed(self):
        fy = self.fy
        ours = fy.use("fy_session").PART_LOST
        said = [it["msg"] for it in fy.FAILS.values() if not it["msg"].startswith(ours)]
        self.assertEqual((said, fy.safe(), self.loader.restarts), ([], False, 0))
        self.assertEqual(fy.use("fy_way_out").state(fy.host).bad, 0)

    def later(self):
        """The files that come only when a page first needs them."""
        first = {*self.fy.wanted_parts(), "bar.js", "fy-badge.js"} | APART
        return [f for f in self.fy.MANIFEST if f.startswith("fy-") and f not in first]

    async def repair_can_be_asked_for(self):
        """The button on the card reaches Framey, which is how a person gets a whole file."""
        asked = mock.AsyncMock(return_value={"error": "made up"})
        with mock.patch.object(self.fy.use("fy_rescue"), "ask_framey", asked):
            self.assertTrue(await self.fy.LIVE["main"].look(PRESS))

            async def came():
                return asked.await_count

            await self.until(came, "the press")
        self.assertEqual(asked.await_args.args[1], "loader_update")

    async def without(self, kind, *files):
        """The window opens without these files, names each, and has the page of every plugin that can do without them."""
        want = NO_PAGES.get(files[0], ["new", "old"])

        async def there():
            main = await self.seen("main")
            return main and main[0] is not None and sorted(main[0]) == want

        with self.broken(kind, *files):
            await self.fy.refresh()
            for file in files:
                await self.named(file)
            await self.until(there, "the window without " + ", ".join(files))
            self.nobody_is_blamed()

    @in_one_framey
    async def test_a_window_file_that_fails_is_left_out_alone(self):
        for file in self.fy.wanted_parts()[1:]:
            await self.without("fails at once", file)

    @in_one_framey
    async def test_window_files_that_are_no_script_are_all_found_and_left_out(self):
        others = [file for file in self.fy.wanted_parts()[1:] if file not in NO_PAGES]
        for file in NO_PAGES:
            await self.without("does not parse", file)
        for at in range(0, len(others), TOGETHER):
            await self.without("does not parse", *others[at : at + TOGETHER])

    @in_one_framey
    async def test_a_file_that_comes_later_is_named_and_the_window_goes_on(self):
        for file, kind in self.each(self.later()):
            with self.broken(kind, file):
                await self.fy.send_part(file)
                await self.named(file)
                self.assertTrue(await self.works())
                self.nobody_is_blamed()

    @in_one_framey
    async def test_files_that_come_together_are_named_together(self):
        for name, files in self.fy.use("fy_frontend").PARTS.items():
            if len(files) < 2:
                continue
            for file, kind in self.each(files):
                with self.broken(kind, file):
                    await self.fy.send_family(name)
                    for one in files:
                        await self.named(one)
                    self.assertTrue(await self.works())
                    self.nobody_is_blamed()

    @in_one_framey
    async def test_a_mistake_in_the_bar_leaves_the_window(self):
        async def load():
            await self.fy.LIVE["bar"]("Runtime.evaluate", expression=self.fy.WIPE_BAR)
            await self.fy.LIVE["bar"].ping()

        for file, kind in self.each(["bar.js", "fy-badge.js"]):
            with self.broken(kind, file):
                await load()
                await self.named(file)
                main, there = await self.seen("main"), await self.seen("bar")
                self.assertEqual((sorted(main[0]), there[1]), (["new", "old"], file != "bar.js"))
                self.nobody_is_blamed()
            await load()
            await self.until(self.works, "the mended bar")
            # Framey sees it too, and so ends its count of looks without a button.
            await self.fy.LIVE["bar"].ping()
            await self.seen("bar")

    @in_one_framey
    async def test_without_the_first_file_the_card_offers_the_ways_back_and_nothing_is_sent_again(
        self,
    ):
        first = self.fy.wanted_parts()[0]
        sent = mock.Mock(wraps=self.fy.main_code)
        self.fy.main_code = sent
        for _, kind in self.each([first]):
            with self.broken(kind, first):
                sent.reset_mock()
                await self.fy.refresh()
                await self.named(first)
                main = await self.seen("main")
                self.assertIsNone(main[0])
                self.assertIn("Framey reparieren", main[3])
                self.assertIn("1.0.1", main[3])
                self.nobody_is_blamed()
                await self.repair_can_be_asked_for()
                times = sent.call_count
                await self.fy.LIVE["main"].ping()
                await asyncio.sleep(0.3)
                # A script that failed may work the next time. One that does not parse cannot.
                if kind == "does not parse":
                    self.assertEqual(sent.call_count, times)
        await self.fy.LIVE["main"].ping()
        await self.until(self.works, "the mended window")


if __name__ == "__main__":
    unittest.main()
