"""Where a Decky plugin runs, found out from its own code: Steam's page, or Framey's window as before.

The plugins here are made up. The comparison with the real ones is in the report of step 11."""

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decky_runtime.steam import decky_plugins  # noqa: E402
from inside_steam import home  # noqa: E402


def uses(code):
    return home.choose(code).uses


class ChooseTests(unittest.TestCase):
    def test_a_plugin_with_only_a_panel_stays_in_the_window(self):
        code = """import { definePlugin, callable, toaster } from "@decky/api";
        const volume = callable("volume");
        export default definePlugin(() => { const t = setInterval(volume, 1000);
          return { content: DFL.staticClasses.Title, onDismount() { clearInterval(t); } }; });"""
        found = home.choose(code)
        self.assertFalse(found.steam)
        self.assertEqual(found.uses, ())

    def test_a_plugin_that_works_while_nobody_looks_needs_a_room_but_no_question(self):
        for code in (
            "toaster.toast({ title: 'Done' })",
            "e.toaster.toast (x)",
            'addEventListener("tick", f)',
            "serverApi.addEventListener('tick', f)",
            "new Audio(url)",
            "const c = new (window.AudioContext || window.webkitAudioContext)()",
            'h("audio", { src })',
            "return { alwaysRender: true, content }",
            "return { alwaysRender:!0, content }",
            "new WebSocket('ws://127.0.0.1:5000')",
        ):
            with self.subTest(code):
                found = home.choose(code)
                self.assertEqual((found.steam, found.stays, found.uses), (True, True, ()))

    def test_what_only_resembles_such_work_does_not_count(self):
        for code in (
            "// toaster.toast(x)",
            "window.addEventListener('resize', f)",
            "document.addEventListener('keydown', f)",
            "toaster; toasted(1); AudioBook(); myAudioContextual",
            "return { alwaysRender: false, content }",
            "h('b', null, 'audio')",
        ):
            with self.subTest(code):
                self.assertEqual(home.choose(code), home.Home(False))

    def test_the_headset_going_to_sleep_is_steam_s(self):
        self.assertEqual(uses("SuspendResumeStore[sym].values_"), ("the headset",))

    def test_what_a_plugin_asks_of_steam_is_said_in_words(self):
        for code, words in {
            "SteamClient.Apps.RunGame(1)": ("your games",),
            "SteamClient?.GameSessions?.RegisterForAppLifetimeNotifications(f)": ("your games",),
            "const a=window.appStore.GetAppOverviewByAppID(4)": ("your games",),
            "DFL.Router.MainRunningApp?.appid": ("your games",),
            "SteamClient.User.GetLoginUsers()": ("your account",),
            "friendStore.allFriends": ("your account",),
            "window.App?.m_CurrentUser.strSteamID": ("your account",),
            "SteamClient.System.Audio.SetVolume(1)": ("the headset",),
            "SteamClient.Input.RegisterForControllerStateChanges(f)": ("the headset",),
            "SteamClient.Settings.SetSetting(x)": ("settings",),
            "r.addPatch('/library/app/:appid', f)": ("Steam's pages",),
            "tabsHook.add({ id: 1 })": ("Steam's pages",),
            "tabsHook$1.add(t)": ("Steam's pages",),
            "r.addGlobalComponent('Bar', Bar)": ("Steam's pages",),
            "DFL.afterPatch(menu, 'type', f)": ("Steam's pages",),
        }.items():
            with self.subTest(code):
                self.assertTrue(home.choose(code).steam)
                self.assertEqual(uses(code), words)

    def test_several_uses_come_once_each_and_always_in_the_same_order(self):
        code = "SteamClient.Input.a();appStore.b;SteamClient.Apps.c();x.addPatch('/',f)"
        self.assertEqual(uses(code), ("Steam's pages", "your games", "the headset"))

    def test_a_part_of_steam_framey_has_no_word_for_still_counts(self):
        for code in (
            "SteamClient.Brandnew.Thing()",
            "const s=SteamClient,t=s.Apps",
            "window['SteamClient']",
            "SteamClient.User.StartRestart(false)",
        ):
            with self.subTest(code):
                self.assertEqual(uses(code), ("other parts of Steam",))

    def test_such_a_part_is_named_beside_the_others_too(self):
        """Or the yes would be wider than the list that was shown."""
        code = "SteamClient.Apps.x();const s=SteamClient;s.User.y()"
        self.assertEqual(uses(code), ("your games", "other parts of Steam"))

    def test_looking_whether_steam_is_there_is_not_a_use(self):
        for code in (
            "typeof SteamClient",
            "SteamClient&&run()",
            "window.SteamClient !== undefined",
            "SteamClient == null",
        ):
            with self.subTest(code):
                self.assertFalse(home.choose(code).steam)
                self.assertEqual(uses(code + ";SteamClient.Apps.x()"), ("your games",))

    def test_a_name_in_a_comment_is_not_a_use(self):
        for code in (
            "/* see SteamClient.d.ts */ run()",
            "// SteamClient.Apps.RunGame\nrun()",
            "run(); // appStore\nrun()",
            "/** @see addPatch('x') */",
        ):
            with self.subTest(code):
                self.assertFalse(home.choose(code).steam)

    def test_what_only_looks_like_a_comment_hides_nothing(self):
        for code in (
            'get("https://example.org/a");SteamClient.Apps.a()',
            'type="image/*";SteamClient.Apps.a()',
            r"u.replace(/^https?:\/\//,'');SteamClient.Apps.a()",
            "t=`// ${1}`;SteamClient.Apps.a()",
            'm=/[\'"]/;type="image/*";SteamClient.Apps.a()',
        ):
            with self.subTest(code):
                self.assertEqual(uses(code), ("your games",))

    def test_words_that_only_contain_the_names_do_not_count(self):
        self.assertFalse(
            home.choose("myappStore.x; appStores; notSteamClientX.y; addPatchwork(1)").steam
        )

    def test_code_made_to_be_slow_is_read_quickly(self):
        for piece in ("/*", '"\\', "`\\", "'", "//", "SteamClient?", '\\"'):
            with self.subTest(piece):
                began = time.monotonic()
                home.choose(piece * (500_000 // len(piece)))
                self.assertLess(time.monotonic() - began, 10)


class LookTests(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name) / "clock"
        self.dist = self.folder / "vendor/decky/dist"
        self.dist.mkdir(parents=True)

    def test_every_file_of_the_page_is_read(self):
        (self.dist / "index.js").write_text("import './part.js'")
        (self.dist / "chunks").mkdir()
        (self.dist / "chunks/part.js").write_text("SteamClient.Apps.a()")
        self.assertEqual(home.look(self.folder, decky_plugins).uses, ("your games",))

    def test_a_map_or_a_text_beside_the_code_is_not_code(self):
        (self.dist / "index.js").write_text("run()")
        (self.dist / "index.js.map").write_text("SteamClient.Apps")
        self.assertFalse(home.look(self.folder, decky_plugins).steam)

    def test_it_says_whether_the_plugin_has_a_program_of_its_own(self):
        (self.dist / "index.js").write_text("run()")
        self.assertFalse(home.look(self.folder, decky_plugins).helper)
        (self.folder / "vendor/decky/main.py").write_text("")
        self.assertTrue(home.look(self.folder, decky_plugins).helper)

    def test_what_cannot_be_read_stays_in_the_window_and_is_asked_about(self):
        found = home.look(self.folder / "missing", decky_plugins)
        self.assertEqual((found.steam, found.uses), (False, (home.OTHER,)))
        (self.dist / "index.js").symlink_to(self.folder / "elsewhere.js")
        found = home.look(self.folder, decky_plugins)
        self.assertEqual((found.steam, found.uses), (False, (home.OTHER,)))
        (self.folder / "elsewhere.js").write_text("SteamClient.Apps")
        self.assertEqual(home.look(self.folder, decky_plugins).uses, (home.GAMES, home.OTHER))

    def test_a_broken_letter_does_not_hide_the_rest(self):
        (self.dist / "index.js").write_bytes(b"'\xff\xfe';SteamClient.Apps.a()")
        self.assertTrue(home.look(self.folder, decky_plugins).steam)


if __name__ == "__main__":
    unittest.main()
