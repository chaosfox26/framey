"""A part of Framey that is gone or damaged is named to the person, and a press is never silent.

What the person can see here: the button's own words, Framey opening, the repair card in Steam,
or a message in Framey's window. A line in the log does not count.
"""

import asyncio
import json
import pathlib
import re
import sys
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from fresh_fixture import MODULES, FreshCase

STEAM = "https://steamloopback.host/routes/?vrOverlayKey=valve.steam.gamepadui."
LOST = ("missing", "empty", "damaged", "zeros")
PROGRAM = "def call(method, arg):\n    return 'hello'\n"
PATIENCE = 60  # Seconds until a wait gives up. It ends at once when the answer comes, so only a fault takes this long.
CARD = re.compile(r"\}\)\((\{.*\})\)$", re.S)


class LostCase(FreshCase):
    async def started(self, name=None, kind="damaged", prepare=None):
        """Framey as it runs with this file lost, connected to stand-ins for Steam's two pages."""
        loader, finish = self.start_fresh(name, kind, prepare)
        self.addAsyncCleanup(finish)
        fy = self.fy = loader.fy
        self.pages = {page: H.Page() for page in ("main", "bar")}
        for page in self.pages.values():
            page.fy = fy

        async def tabs():
            return [
                {"url": STEAM + n, "webSocketDebuggerUrl": "ws://made-up/" + n} for n in self.pages
            ]

        async def connect(cls, url):
            return self.pages[url.rsplit("/", 1)[1]]

        fy.tabs = tabs
        fy.WS.open = classmethod(connect)
        self.stops = []
        with mock.patch.object(
            asyncio.get_running_loop(),
            "add_signal_handler",
            lambda name, call: self.stops.append(call),
        ):
            self.task = asyncio.ensure_future(fy.main())
            await asyncio.sleep(0.05)
        self.addAsyncCleanup(self.end, self.task)
        return loader

    async def connected(self):
        self.assertTrue(await H.settle(lambda: {"main", "bar"} <= set(self.fy.LIVE), PATIENCE))
        self.assertTrue(
            await H.settle(lambda: getattr(self.fy.LIVE["main"], "core", None), PATIENCE)
        )

    def problems(self):
        """What each repair card drawn so far says is wrong."""
        found = (
            CARD.search(text) for text in self.pages["main"].exprs() if "framey-rescue" in text
        )
        return [json.loads(match[1]).get("problem", "") for match in found if match]

    async def card_names(self, name):
        part = name.rsplit(".", 1)[0]
        return await H.settle(lambda: any(part in text for text in self.problems()), PATIENCE)

    def notices(self):
        """The messages in Framey's own window."""
        return [e[2] for e in self.pages["main"].events() if e[1] == "notice"]

    async def press(self):
        """Press Framey's button. Return the new scripts that reached each of Steam's pages."""
        before = {name: len(page.told()) for name, page in self.pages.items()}
        self.pages["bar"].bind(id=0, plugin="_core", method="toggle", arg={"anchor_x": 0.5}, t=None)

        def new(name):
            return self.pages[name].told()[before[name] :]

        def answered():
            return self.words(new("bar")) and (not self.fy.CARD or len(new("main")) > 1)

        await H.settle(answered, PATIENCE)
        return new("bar"), new("main")

    def words(self, scripts):
        """What the button itself was told to say."""
        return [
            json.loads(t[t.index("FYBar.say(") + 10 : -1]) for t in scripts if "FYBar.say(" in t
        ]


class ButtonTests(LostCase):
    """fy_way_in opens Framey inside Steam when its own window cannot open."""

    async def test_framey_s_own_window_opens_without_the_part_for_the_other_way(self):
        for kind in ("missing", "damaged"):
            with self.subTest(kind=kind):
                await self.started("fy_way_in.py", kind)
                await self.connected()
                asked = []

                async def toggle_launcher(anchor_x):
                    asked.append(anchor_x)

                window = types.SimpleNamespace(toggle_launcher=toggle_launcher)
                self.fy.MODS["fy_panel"] = types.SimpleNamespace(get=lambda host: window)
                self.pages["bar"].bind(
                    id=0, plugin="_core", method="toggle", arg={"anchor_x": 0.5}, t=None
                )
                self.assertTrue(await H.settle(lambda: asked == [0.5]), "the press did nothing")

    async def test_a_press_that_can_open_nothing_says_so_and_brings_the_card_back(self):
        for kind in ("missing", "damaged"):
            with self.subTest(kind=kind):
                await self.started("fy_way_in.py", kind)
                await self.connected()
                self.assertTrue(await self.card_names("fy_way_in.py"), "no repair card")
                self.fy.MODS["fy_panel"] = None
                bar, main = await self.press()
                said = self.words(bar)
                self.assertEqual(len(said), 1, "the button stays silent")
                self.assertIn("Repair Framey", said[0])
                self.assertLessEqual(len(said[0]), 62, "what fits at the button")
                self.assertEqual(
                    main[:1], ["delete window.FYRescueLater"], "Later was for that time"
                )
                self.assertIn("framey-rescue", main[1])

    async def test_a_press_sends_nobody_to_a_card_that_is_not_there(self):
        for card in ("fy_rescue.py", "fy-rescue.js"):
            for kind in LOST:
                with self.subTest(card=card, kind=kind):
                    await self.started("fy_way_in.py+" + card, kind)
                    await self.connected()
                    # Not just any card: a slow bar has one of its own for a moment.
                    named = lambda: "fy_way_in" in (self.fy.CARD or "")
                    self.assertTrue(await H.settle(named, PATIENCE), "the damage is not named")
                    self.fy.MODS["fy_panel"] = None
                    said = self.words((await self.press())[0])
                    self.assertEqual(len(said), 1, "the button stays silent")
                    self.assertNotIn("card", said[0])
                    self.assertIn("Framey App", said[0])
                    self.assertLessEqual(len(said[0]), 62, "what fits at the button")

    async def test_the_button_speaks_when_steam_s_main_page_does_not_answer(self):
        async def gone():
            raise ConnectionError("debugger session was replaced")

        for why, answer in (("gone", gone), ("stuck", asyncio.Event().wait)):
            with self.subTest(page=why):
                await self.started("fy_way_in.py")
                await self.connected()
                self.assertTrue(await self.card_names("fy_way_in.py"), "no repair card")
                self.fy.MODS["fy_panel"] = None
                send = self.fy.send

                async def only_the_bar(target, text, send=send, answer=answer):
                    await (answer() if target == "main" else send(target, text))

                self.fy.send = only_the_bar
                said = self.words((await self.press())[0])
                self.assertEqual(len(said), 1, "the button stays silent")
                self.assertIn("Framey App", said[0])

    async def test_a_press_that_fails_in_a_whole_framey_asks_to_press_again(self):
        await self.started()
        await self.connected()

        async def fails(anchor_x):
            raise ConnectionError("Framey surface changed")

        self.fy.launcher = fails
        self.fy.MODS["fy_panel"] = None
        bar, main = await self.press()
        self.assertIn("Press again", "".join(bar))
        self.assertEqual(main, [], "there is nothing to repair")


class CardTests(LostCase):
    async def test_without_the_start_up_part_the_card_says_so(self):
        """Nothing would start the programs of plugins, or clear Steam's pages at the end."""
        for kind in LOST:
            with self.subTest(kind=kind):
                shown = []

                async def run(host, names, shown=shown):
                    shown.extend(names)
                    await asyncio.Event().wait()

                loader, finish = self.start_fresh("fy_startup.py", kind)
                try:
                    loader.fy.use("fy_rescue").run = run
                    task = await self.running(loader.fy)
                    self.assertEqual(shown, ["fy_startup"])
                    await self.end(task)
                finally:
                    await finish()

    async def test_a_lost_part_is_on_the_card_before_anything_needs_it(self):
        for name in ("fy_install.py", "fy_worker.py", "fy_decky_package.py"):
            for kind in LOST:
                with self.subTest(part=name, kind=kind):
                    await self.started(name, kind)
                    self.assertTrue(await self.card_names(name), "no repair card")
                    self.assertFalse(self.task.done())

    async def test_a_whole_framey_shows_no_card(self):
        await self.started()
        await self.connected()

        def looking():
            return [t for t in self.fy.BG if t.get_coro().__name__ == "name_damaged_parts"]

        self.assertTrue(await H.settle(looking, PATIENCE), "nothing looks for damaged parts")
        await asyncio.wait_for(asyncio.gather(*looking()), 20)
        self.assertEqual((self.problems(), self.fy.CARD, self.fy.UNREPAIRED), ([], None, None))

    async def test_without_the_card_itself_framey_s_window_says_so(self):
        for name in ("fy_rescue.py", "fy-rescue.js"):
            for kind in (*LOST, "cut short"):
                with self.subTest(part=name, kind=kind):
                    await self.started(name, kind)
                    await self.connected()

                    def told(name=name):
                        return [n for n in self.notices() if name in n["body"]]

                    self.assertTrue(await H.settle(told, PATIENCE), "nobody is told")
                    self.assertIn("Framey App", told()[0]["body"])
                    self.assertEqual(told()[0]["duration"], 0, "it stays until dismissed")

    async def test_without_the_start_up_part_and_the_card_the_window_opens_and_says_so(self):
        """A power cut can empty several files. Waiting for a card that cannot come would be silent."""
        for card in ("fy_rescue.py", "fy-rescue.js"):
            for kind in LOST:
                with self.subTest(card=card, kind=kind):
                    await self.started("fy_startup.py+" + card, kind)
                    await self.connected()
                    self.assertTrue(await H.settle(self.notices, PATIENCE), "nobody is told")
                    self.assertIn("fy_startup", self.notices()[0]["body"])
                    self.assertIn("Framey App", self.notices()[0]["body"])
                    self.assertFalse(self.task.done())


class BlameTests(LostCase):
    """A plugin is never blamed, turned off or counted against for damage in Framey itself."""

    async def called(self, name, kind, program=PROGRAM, times=4):
        """A plugin asks its program this many times. Return what each answer said."""
        loader = await self.started(
            name, kind, lambda loader: loader.plugin("a", {"api": 1}, backend=program)
        )
        said = []
        for _ in range(times):
            try:
                said.append(await asyncio.wait_for(self.fy.backend("a", "greet", None), 20))
            except Exception as e:
                said.append(str(e))
        rows = {row["id"]: row for row in await loader.core("list")}
        return said, rows["a"], self.fy.supervisor and self.fy.supervisor.status()["a"]

    async def test_a_damaged_program_for_plugins_is_framey_s_own_fault(self):
        for name in ("fy_worker.py", "fy_sdk.py"):
            for kind in LOST:
                with self.subTest(part=name, kind=kind):
                    said, row, program = await self.called(name, kind)
                    self.assertEqual(len(set(said)), 1, said)
                    self.assertRegex(said[0], "Framey itself is damaged")
                    self.assertEqual(
                        (row["fail"], row["stuck"], row["enabled"]), (None, False, True)
                    )
                    self.assertEqual((program["crashes"], program["last_error"]), (0, None))
                    self.assertEqual(
                        await self.fy.backend_check("a"), "", "an update looks at this"
                    )
                    self.assertTrue(await self.card_names(name), "no repair card")

    async def test_a_damaged_program_for_1_0_stops_only_plugins_made_for_1_0(self):
        for kind in LOST:
            with self.subTest(kind=kind):

                def prepare(loader):
                    loader.plugin("new", {"api": 1}, backend=PROGRAM)
                    loader.plugin("old", {}, backend=PROGRAM)

                loader = await self.started("fy_old_worker.py", kind, prepare)
                self.assertEqual(await self.fy.backend("new", "greet", None), "hello")
                with self.assertRaisesRegex(RuntimeError, "Framey itself is damaged"):
                    await self.fy.backend("old", "greet", None)
                row = next(r for r in await loader.core("list") if r["id"] == "old")
                self.assertEqual((row["fail"], row["enabled"]), (None, True))
                self.assertTrue(await self.card_names("fy_old_worker.py"), "no repair card")

    async def test_a_part_that_the_supervisor_needs_is_framey_s_own_fault_too(self):
        for name in ("fy_supervisor.py", "fy_proto.py", "fy_backend_start.py", "fy_store.py"):
            with self.subTest(part=name):
                said, row, _ = await self.called(name, "damaged", times=2)
                self.assertRegex(said[0], "fy_supervisor unavailable")
                self.assertIsNone(row["fail"])
                self.assertTrue(await self.card_names(name), "no repair card")

    async def test_a_program_that_breaks_while_framey_runs_is_framey_s_own_fault_too(self):
        for name in ("fy_worker.py", "fy_proto.py", "fy_sdk.py", "fy_store.py"):
            for kind in ("missing", "damaged"):
                with self.subTest(part=name, kind=kind):

                    def prepare(loader):
                        for pid in ("a", "b"):
                            loader.plugin(pid, {"api": 1}, backend=PROGRAM)

                    loader = await self.started(prepare=prepare)
                    self.assertEqual(await self.fy.backend("a", "greet", None), "hello")
                    whole = (loader.root / name).read_bytes()
                    self.damage(loader, name, kind)
                    startup, looks = self.fy.use("fy_startup"), []
                    look = startup.reads_whole
                    startup.reads_whole = lambda host, part: looks.append(part) or look(host, part)
                    for _ in range(3):
                        with self.assertRaisesRegex(RuntimeError, "Framey itself is damaged"):
                            await self.fy.backend("b", "greet", None)
                    self.assertEqual(len(looks), len(set(looks)), "read again for every call")
                    row = next(r for r in await loader.core("list") if r["id"] == "b")
                    self.assertEqual((row["fail"], row["enabled"]), (None, True))
                    self.assertEqual(self.fy.supervisor.status()["b"]["crashes"], 0)
                    self.assertTrue(await self.card_names(name), "no repair card")
                    (loader.root / name).write_bytes(whole)
                    self.assertEqual(await self.fy.backend("b", "greet", None), "hello")

    async def test_the_list_of_names_from_an_older_framey_blames_nobody(self):
        """Nothing in it says who owns the newer functions."""
        newer = ("is_whole", "name_damaged_parts", "program_whole")

        def prepare(loader):
            loader.plugin("a", {"api": 1}, backend=PROGRAM)
            path = loader.root / "fy_names.py"
            path.write_text(re.sub(r"\b(%s) " % "|".join(newer), "", path.read_text()))

        await self.started(prepare=prepare)
        self.assertFalse(set(newer) & set(self.fy.LENT))
        await self.connected()
        send = self.fy.LIVE["main"]
        self.assertEqual(await self.fy.backend("a", "greet", None), "hello")
        await asyncio.sleep(0.5)
        self.assertIs(self.fy.LIVE.get("main"), send, "Steam's page was connected again")

    async def test_a_plugin_s_own_mistake_is_still_its_own(self):
        said, row, program = await self.called(None, "", "raise SystemExit(1)\n", times=1)
        self.assertNotIn("Framey itself", said[0])
        self.assertEqual(row["fail"]["what"], "backend")
        self.assertIsNotNone(program["last_error"])

    async def test_a_whole_framey_runs_the_program(self):
        said, row, _ = await self.called(None, "", times=1)
        self.assertEqual((said, row["fail"]), (["hello"], None))


class EveryPartTests(FreshCase):
    async def test_each_lost_part_is_found_and_a_whole_one_is_not(self):
        loader, finish = self.start_fresh(None)
        self.addAsyncCleanup(finish)
        startup = loader.fy.use("fy_startup")
        for name in MODULES:
            whole = (loader.root / name).read_bytes()
            loader.fy.MODS.pop(name[:-3], None)
            sys.modules.pop(name[:-3], None)
            self.assertTrue(startup.is_whole(loader.fy.host, name), name)
            for kind in LOST:
                with self.subTest(part=name, kind=kind):
                    self.damage(loader, name, kind)
                    self.assertFalse(startup.is_whole(loader.fy.host, name))
                    (loader.root / name).write_bytes(whole)

    async def test_a_part_cut_short_between_two_functions_is_found_by_the_names_it_lacks(self):
        loader, finish = self.start_fresh("fy_install.py", "cut short")
        self.addAsyncCleanup(finish)
        self.assertFalse(loader.fy.use("fy_startup").is_whole(loader.fy.host, "fy_install.py"))


if __name__ == "__main__":
    unittest.main()
