"""One question before a Decky plugin works inside Steam for the first time, and nothing of it runs before the yes.

The whole way through the real service, with made-up plugins. Steam's page is not touched here."""

import pathlib
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H  # noqa: E402

import fy_rooms  # noqa: E402
from decky_runtime import runtime  # noqa: E402
from inside_steam import home, ready, rooms, words  # noqa: E402

GAMES = "SteamClient.Apps.RegisterForAppDetails(1, f)"
MARK = {"decky_compat": {"profile": 1, "runtime_abi": 1, "wrapper_version": 2}}


def plugin(uses=("your games",), helper=False, name="Clock"):
    return rooms.Plugin("clock", name, uses, helper, None)


class Words(unittest.TestCase):
    def said(self, **more):
        ask = words.question(plugin(**more))
        return " ".join([ask["trust"], ask["may"], ask["more"], *(line for _, line in ask["out"])])

    def test_it_says_what_the_plugin_may_do_and_every_way_out(self):
        said = self.said()
        for part in (
            "Nothing stops it from doing more",
            "Only turn it on if you trust",
            "It may use your games.",
            "tries to end a freeze",
            "Restart the headset",
            "Turn it off",
            "Changes may stay until the headset restarts",
            "Start without plugins",
        ):
            self.assertIn(part, said)
        self.assertNotIn("your files", said)
        self.assertIn("use your games and your files.", self.said(helper=True))

    def test_it_names_what_it_may_change_and_what_it_may_use(self):
        for uses, may in {
            (home.PAGES,): "It may change Steam's pages.",
            (home.PAGES, home.GAMES): "It may change Steam's pages, and use your games.",
            (
                home.GAMES,
                home.ACCOUNT,
                home.DEVICE,
            ): "It may use your games, your account and the headset.",
            (home.OTHER,): "It may use other parts of Steam.",
            (home.GAMES, home.OTHER): "It may use your games.",
        }.items():
            self.assertEqual(words.question(plugin(uses))["may"], may)

    def test_a_helper_that_reaches_steam_s_windows_is_said_with_what_that_means(self):
        for uses, may, more in (
            (
                (home.PAGES, home.WINDOWS),
                "It may change Steam's pages and windows.",
                "Framey cannot see or undo that, and it can reach your login.",
            ),
            (
                (home.WINDOWS,),
                "It may change Steam's windows.",
                "Framey cannot see or undo that, and it can reach your login.",
            ),
            (
                (home.PAGES, home.GAMES, home.WINDOWS, home.OTHER),
                "It may change Steam's pages and windows, and use your games.",
                "Your login and other parts of Steam too. Framey cannot undo it.",
            ),
        ):
            ask = words.question(plugin(uses))
            self.assertEqual((ask["may"], ask["more"]), (may, more))
            self.assertIn(home.WINDOWS, ask["answer"].split("|"))
        self.assertEqual(
            words.still_allowed((home.PAGES, home.WINDOWS), False)[1],
            "It may still change Steam's pages and windows.",
        )

    def test_a_long_list_says_your_once_and_leaves_nothing_out(self):
        for uses, helper, listed in (
            (home.ORDER[:-1], True, "your games, account, headset, settings and files."),
            (home.ORDER[2:5], True, "your account, headset, settings and files."),
            (home.ORDER[3:5], True, "the headset, settings and your files."),
        ):
            self.assertTrue(words.question(plugin(uses, helper))["may"].endswith("use " + listed))
        self.assertTrue(
            words.still_allowed((home.GAMES, home.ACCOUNT, home.DEVICE, home.OTHER), False)[
                1
            ].endswith("use your games, account, headset and other parts of Steam.")
        )

    def test_a_part_of_steam_without_a_name_is_said_and_agreed_to(self):
        ask = words.question(plugin((home.GAMES, home.OTHER)))
        self.assertEqual(ask["more"], "Other parts of Steam too. Nothing limits it.")
        self.assertEqual(ask["answer"], "your games|other parts of Steam")
        self.assertIn("Nothing stops it", words.question(plugin((home.OTHER,)))["more"])

    def test_every_line_is_short_enough_for_the_window(self):
        ask = words.question(plugin(home.ORDER, True))
        self.assertLessEqual(len(ask["may"]), 108)
        for _, line in ask["out"]:
            self.assertLessEqual(len(line), 43)

    def test_an_update_says_in_one_sentence_what_stays_allowed(self):
        pages, games = "It may still change Steam's pages", "It may still use your games"
        for uses, helper, whole, short in (
            ([home.PAGES], False, pages + ".", pages + "."),
            ([home.GAMES], True, games + " and your files.", games + ", and more."),
            (
                [home.OTHER, home.GAMES],
                False,
                games + " and other parts of Steam.",
                games + ", and more.",
            ),
        ):
            said = words.still_allowed(uses, helper)
            more = " If Framey finds that it wants more, it waits for your yes."
            self.assertEqual(said, [whole + more, whole, short])
        spec = (HERE / "browser/catalog-window.spec.mjs").read_text()
        for said in (*words.still_allowed(home.ORDER, True)[1:], more):
            self.assertIn(said, spec, "the browser tries the longest one")

    def test_an_older_page_shows_a_sentence_and_not_a_success(self):
        self.assertIn("Clock", words.question(plugin())["elsewhere"])


class Service(unittest.IsolatedAsyncioTestCase):
    """Framey's real service with Decky support on, as if rooms were ready."""

    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.addAsyncCleanup(runtime.shutdown, self.fy.host)
        self.manager = self.fy.use("fy_decky_runtime")
        for change in (
            mock.patch.object(self.manager, "allowed", lambda host, meta: True),
            mock.patch.object(
                self.manager, "handle_of", lambda host: SimpleNamespace(entry=runtime)
            ),
            mock.patch.object(ready, "READY", True),
        ):
            change.start()
            self.addCleanup(change.stop)

    def decky(self, code=GAMES, pid="clock"):
        folder = self.loader.plugin(pid, {"name": "Night Clock", **MARK})
        (folder / "vendor/decky/dist").mkdir(parents=True, exist_ok=True)
        (folder / "vendor/decky/dist/index.js").write_text(code)
        return folder


class Asking(Service):
    async def off(self, pid="clock"):
        await self.fy.core("disable", pid)

    def is_on(self, pid="clock"):
        return pid not in self.fy.settings()["disabled"]

    async def test_nothing_is_on_before_the_yes_and_it_is_asked_once(self):
        self.decky()
        await self.off()
        with mock.patch.object(self.fy, "reload") as loads:
            reply = await self.fy.core("enable", "clock")
            self.assertEqual(reply["ask"]["title"], "Night Clock")
            self.assertIn("Night Clock", reply["error"])
            self.assertFalse(self.is_on())
            loads.assert_not_called()
        yes = {"id": "clock", "yes": reply["ask"]["answer"]}
        self.assertEqual(await self.fy.core("enable", yes), {"ok": True})
        self.assertTrue(self.is_on())
        await self.off()
        self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True}, "once is enough")

    async def test_a_yes_counts_only_for_what_was_shown(self):
        self.decky()
        await self.off()
        old = (await self.fy.core("enable", "clock"))["ask"]["answer"]
        self.decky(GAMES + ";friendStore.x")
        for wrong in (old, True, "", ["your games"]):
            with self.subTest(wrong):
                reply = await self.fy.core("enable", {"id": "clock", "yes": wrong})
                self.assertIn("your account", reply["ask"]["may"])
                self.assertFalse(self.is_on())

    async def test_an_update_that_asks_for_more_is_asked_about_again(self):
        self.decky()
        await self.off()
        ask = (await self.fy.core("enable", "clock"))["ask"]
        await self.fy.core("enable", {"id": "clock", "yes": ask["answer"]})
        await self.off()
        self.decky(GAMES + ";x.addPatch('/', f)")
        self.assertIn("ask", await self.fy.core("enable", "clock"))

    async def test_a_helper_that_reaches_steam_s_windows_by_itself_is_asked_about(self):
        folder = self.decky("run()")
        await self.off()
        self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True})
        await self.off()
        # Its new version does.
        (folder / "vendor/decky/main.py").write_text(
            "def f(tab):\n    return tab['webSocketDebuggerUrl']\n"
        )
        reply = await self.fy.core("enable", "clock")
        self.assertIn("Steam's windows", reply["ask"]["may"])
        self.assertIn("your login", reply["ask"]["more"])
        self.assertFalse(self.is_on())
        yes = {"id": "clock", "yes": reply["ask"]["answer"]}
        self.assertEqual(await self.fy.core("enable", yes), {"ok": True})

    async def test_a_plugin_that_needs_nothing_of_steam_is_not_asked_about(self):
        self.decky("run()")
        await self.off()
        self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True})

    async def test_one_that_only_goes_on_by_itself_is_not_asked_about_and_its_card_says_so(self):
        async def row():
            return next(it for it in await self.fy.core("list", None) if it["id"] == "clock")

        self.decky("toaster.toast({ title: 'made up' })")
        await self.off()
        self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True})
        self.assertNotIn("background", await row(), "nothing of it runs yet")
        with mock.patch.object(fy_rooms, "hearing", lambda host: ["clock"]):
            self.assertIs((await row())["background"], True)
            await self.off()
            self.assertNotIn("background", await row())

    async def test_framey_s_own_plugins_are_never_asked_about(self):
        folder = self.loader.plugin("lamp")
        (folder / "main.js").write_text(GAMES)
        await self.off("lamp")
        with mock.patch.object(fy_rooms, "_look", side_effect=AssertionError):
            self.assertEqual(await self.fy.core("enable", "lamp"), {"ok": True})

    async def test_while_rooms_are_not_ready_everything_is_as_before(self):
        self.decky()
        await self.off()
        with (
            mock.patch.object(ready, "READY", False),
            mock.patch.object(home, "look", side_effect=AssertionError),
        ):
            self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True})

    async def test_an_emptied_switch_leaves_decky_plugins_their_page(self):
        with mock.patch.object(ready, "READY"):
            del ready.READY
            self.assertIn("const FRAMEY_DECKY_ROOMS = false;", runtime.frontend_bundle())
            self.assertIs(runtime.starts_early(), False)

    async def test_if_framey_cannot_ask_the_plugin_stays_off(self):
        self.decky()
        await self.off()
        with mock.patch.object(fy_rooms, "_look", side_effect=OSError("made up")):
            with self.assertRaises(OSError):  # The page's request then ends as failed.
                await self.fy.core("enable", "clock")
        self.assertFalse(self.is_on())

    async def test_without_decky_support_the_switch_works_as_before(self):
        self.decky()
        await self.off()
        with mock.patch.object(self.manager, "handle_of", lambda host: None):
            self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True})

    async def test_a_decky_part_from_before_the_question_works_as_before(self):
        self.decky()
        await self.off()
        with mock.patch.object(
            self.manager, "handle_of", lambda host: SimpleNamespace(entry=SimpleNamespace())
        ):
            self.assertEqual(await self.fy.core("enable", "clock"), {"ok": True})

    async def test_a_new_install_forgets_an_older_yes(self):
        folder = self.decky()
        await self.off()
        ask = (await self.fy.core("enable", "clock"))["ask"]
        await self.fy.core("enable", {"id": "clock", "yes": ask["answer"]})
        await runtime.before_install(self.fy.host, "clock", folder)
        await self.off()
        self.assertIn("ask", await self.fy.core("enable", "clock"))


if __name__ == "__main__":
    unittest.main()
