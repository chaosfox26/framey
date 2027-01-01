"""A press on a plugin's message leads somewhere, its picture is the plugin's own, and a restart of Steam takes nothing."""

import asyncio
import base64
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fy_calls
import fy_message_box as box
import fy_pictures
import fy_steam_messages as messages
import fy_steam_places as places
import fy_store
from home_fixture import own_home
from picture_fixture import png
from steam_page_fixture import NODE, Host

# Steam with the message in hand: `then(message, tell)` does what a person would, before Steam's answer comes back.
STEAM = """
const list = %s, event = type => (window.event = type && {type});
const bar = {fyCall: text => done.push(JSON.parse(text))};
window.SteamUIStore = {WindowStore: {GamepadUIMainWindowInstance: {VRDashboardBarWindow: bar}}};
window.NotificationStore = {
  GetNotificationsInTray: () => [list],
  async ProcessNotification(def, message, state) {
    def.fnTray(message, list);
    done.push({number: message.notificationID, popup: def.showToast, at: message.rtCreated,
      words: JSON.parse(message.data.item.body_data)});
    %s
  },
};
"""
PRESSED = "event('click'); for (let n = 0; n < 2; n++) done.push({read: message.data.item.read}); event(null);"


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        home = own_home(self)
        self.host = host = Host(STEAM % ("[]", ""))
        host.HOME, host.PLUGINS = home, home / "framey/plugins"
        host.CONF = home / ".config/framey/settings.json"
        host.CONF.parent.mkdir(parents=True)
        (host.PLUGINS / "lamp").mkdir(parents=True)
        host.PANEL, host.MODS, host.quiet, host.tasks = False, {}, [], []
        host.settings = lambda: {"modules": {"quiet": host.quiet}}
        host.plugin_dir = lambda pid: host.PLUGINS / pid
        host.ok_id = host.plugins.__contains__
        host.manifest = lambda folder: host.plugins.get(folder.name)
        host.loop = asyncio.get_running_loop
        host.ui_sender = lambda: None
        host.said, host.pages = [], host.pages

        def spawn(work):
            host.tasks.append(asyncio.create_task(work))
            return host.tasks[-1]

        async def say_note(note, words, read):
            host.said.append((words, read))

        host.spawn, host.say_note = spawn, say_note
        host.backend = mock.AsyncMock()
        host.parts = {
            "fy_steam_messages": messages,
            "fy_message_box": box,
            "fy_pictures": fy_pictures,
            "fy_steam_places": places,
            "fy_store": fy_store,
        }
        self.opened = []

        async def own_page(host, route):
            self.opened.append(route)

        for patch in (
            mock.patch.object(places, "own_page", own_page),
            mock.patch.object(places, "open_place", mock.AsyncMock(return_value={"opened": True})),
            mock.patch.object(box, "AGAIN", (0, 0)),
            mock.patch.object(messages.Allowance, "begin"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.stop_timer)

    def stop_timer(self):
        timer = getattr(getattr(self.host, "message_box", None), "timer", None)
        if timer:
            timer.cancel()

    async def notify(self, title="Tea", pid="lamp", **more):
        return await messages.METHODS["steam_notify"](self.host, {"pid": pid, "title": title, **more})

    def kept(self):
        return json.loads((self.host.CONF.parent / box.FILE).read_text())["messages"]

    async def press(self, key=None, **more):
        """As Steam's page tells it: by the call of Framey's button."""
        await fy_calls.toggle(self.host, {"message": key or self.kept()[-1]["key"], **more})
        await asyncio.gather(*self.host.tasks)

    def afresh(self):
        """Framey has restarted: what it knows is what stands in its file."""
        self.stop_timer()
        self.host.message_box = None


# Steam's list with messages of three: each stands in a group of its own, as Steam keeps them.
TRAY = """
const say = (n, plugin) => ({eType: 31, notifications: [{notificationID: n, frameysPlugin: plugin}]});
const list = [say(1, "lamp"), say(2, "clock"), say(3, "lamp"), {eType: 2, notifications: [{notificationID: 4}]}, {notifications: []}];
window.NotificationStore = {
  GetNotificationsInTray: () => [list],
  %s
};
"""
REMOVES = "RemoveGroupFromTray(group) { list.splice(list.indexOf(group), 1); done.push(group.notifications[0].notificationID); },"


class Removed(Case):
    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_the_messages_of_a_removed_plugin_leave_steams_list_and_no_others(self):
        self.host.world = TRAY % REMOVES
        box.forget(self.host, "lamp")
        await asyncio.gather(*self.host.tasks)
        self.assertEqual(self.host.done, [1, 3], "also those that Framey does not remember any more")
        self.assertEqual(self.host.lines, [])

    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_a_steam_that_cannot_is_only_noted(self):
        for world in (TRAY % "", "window.NotificationStore = {};", ""):
            self.host.world, self.host.lines = world, []
            box.forget(self.host, "lamp")
            await asyncio.gather(*self.host.tasks)
            self.assertIn("stay in Steam's list", " ".join(self.host.lines))
        self.host.pages, self.host.lines = [], []
        box.forget(self.host, "lamp")
        await asyncio.gather(*self.host.tasks)
        self.assertEqual(len(self.host.lines), 1)

    async def test_without_the_part_that_speaks_with_steam_they_are_forgotten_all_the_same(self):
        await self.notify()
        self.host.parts["fy_steam_messages"] = None
        box.forget(self.host, "lamp")
        await asyncio.gather(*self.host.tasks)
        self.assertEqual(self.kept(), [])


class Press(Case):
    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_steams_page_tells_of_a_press_once_and_with_a_key_nobody_else_knows(self):
        self.host.world = STEAM % ("[]", PRESSED)
        self.assertEqual(await self.notify(), {"requested": True})
        told = [it for it in self.host.done if "method" in it]
        self.assertEqual(
            told,
            [{"id": 0, "plugin": "_core", "method": "toggle", "arg": {"message": self.kept()[0]["key"], "plugin": "lamp"}}],
        )
        self.assertGreaterEqual(len(told[0]["arg"]["message"]), 32)
        self.assertEqual([it["read"] for it in self.host.done if "read" in it], [True, True])

    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_steam_looking_without_a_press_tells_nothing_and_a_look_at_the_list_is_no_press(self):
        look = "JSON.stringify(message); event('mousemove'); message.data.item.read; message.rtMenuFirstViewed = 5;"
        self.host.world = STEAM % ("[]", look + "message.rtMenuFirstViewed = 6;")
        await self.notify()
        key = self.kept()[0]["key"]
        self.assertEqual(
            [it["arg"] for it in self.host.done if "method" in it], [{"message": key, "seen": True}]
        )
        await self.press(key, seen=True)
        self.assertEqual(self.opened, [])

    async def test_a_press_opens_the_plugins_page_without_a_word_from_the_maker(self):
        await self.notify()
        await self.press()
        self.assertEqual(self.opened, ["lamp"])
        await self.press("0" * 32)
        self.assertEqual(self.opened, ["lamp"], "a key that nobody gave out does nothing")

    async def test_the_maker_names_a_page_a_place_a_function_or_nothing(self):
        for press in ({"page": "timers"}, {"place": "game", "appId": 620}, {"call": "stop", "arg": [1]}, False):
            with mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})):
                self.assertEqual(await self.notify(press=press), {"requested": True}, press)
            await self.press()
        self.assertEqual(self.opened, ["lamp:timers"])
        places.open_place.assert_awaited_once_with(
            self.host, {"place": "game", "appId": 620, "pid": "lamp"}
        )
        self.host.backend.assert_awaited_once_with("lamp", "stop", [1])

    async def test_a_press_that_cannot_lead_anywhere_is_said_at_once(self):
        for press, code in (
            ({"page": "a b"}, "invalid_arguments"),
            ({"page": "a", "call": "b"}, "invalid_arguments"),
            ({"call": ""}, "invalid_arguments"),
            ({"call": "x", "arg": "y" * 5000}, "invalid_arguments"),
            ("timers", "invalid_arguments"),
            ({"place": "nowhere"}, "bad_place"),
            ({"place": "back"}, "bad_place"),
        ):
            self.assertEqual((await self.notify(press=press)).get("code"), code, press)
        self.assertEqual(self.host.sent, [])

    async def test_what_fails_leads_to_the_plugins_page(self):
        self.host.backend.side_effect = LookupError("backend not loaded")
        places.open_place.return_value = {"error": "Steam did not open it", "code": "place_gone"}
        for press in ({"call": "stop"}, {"place": "settings", "page": "storage"}):
            await self.notify(press=press)
            await self.press()
        self.assertEqual(self.opened, ["lamp", "lamp"])
        self.host.disabled.add("lamp")
        await self.press()
        self.assertEqual(self.opened[-1], "#plugins", "it is off, so its switch is shown")

    async def test_a_card_that_is_being_tried_is_on_the_screen_already(self):
        self.host.GUEST = SimpleNamespace(pid="lamp")
        await self.notify()
        await self.press()
        self.assertEqual((self.opened, self.host.lines), ([], []))
        self.host.GUEST = None
        self.host.disabled.add("lamp")
        await self.press()
        self.assertEqual(self.opened, ["#plugins"], "it has ended, and Framey opens all the same")

    async def test_a_page_that_is_there_takes_the_press_itself(self):
        heard = []

        def tell(host, pid, name, told):
            heard.append((pid, name, told))
            self.assertFalse(box.heard(host, "clock", told), "only the plugin itself can take it")
            self.host.spawn(self.notify(None, heard=told))

        self.host.MODS["fy_rooms"] = SimpleNamespace(hearing=lambda host: ["lamp"], tell=tell)
        await self.notify(told="abc")
        await self.press()
        self.assertEqual((heard, self.opened), ([("lamp", "steam:press", "abc")], []))

    async def test_a_page_that_has_gone_or_says_nothing_gives_way_to_the_plugins_page(self):
        await self.notify(told="abc")
        await self.press()
        self.assertEqual(self.opened, ["lamp"], "at once, as no page is there")
        silent = SimpleNamespace(hearing=lambda host: ["lamp"], tell=lambda *_: None)
        self.host.MODS["fy_rooms"] = silent
        with mock.patch.object(box, "HEARD", 0.01):
            await self.press()
        self.assertEqual(self.opened, ["lamp", "lamp"])


class Picture(Case):
    def shown(self):
        return messages.ask.await_args.args[2]["words"].get("image")

    async def notify(self, **more):
        with mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})):
            self.assertEqual(await super().notify(**more), {"requested": True}, "the words go in any case")
            return self.shown()

    async def test_the_plugins_icon_by_itself_and_another_file_by_its_name(self):
        self.assertIsNone(await self.notify())
        self.host.plugins["lamp"]["icon"] = "icon.png"
        for name, side in (("icon.png", 8), ("done.png", 9)):
            (self.host.PLUGINS / "lamp" / name).write_bytes(png(side, side))
        start = "data:image/png;base64,"
        self.assertEqual(await self.notify(), start + base64.b64encode(png(8, 8)).decode())
        done = await self.notify(picture="done.png")
        self.assertEqual(done, start + base64.b64encode(png(9, 9)).decode())
        self.assertEqual(await self.notify(picture=done), done, "one that its page has painted")

    async def test_what_is_no_small_picture_of_the_plugin_is_left_out_and_noted(self):
        (self.host.PLUGINS / "lamp/words.png").write_text("no picture")
        (self.host.PLUGINS.parent / "secret.png").write_bytes(png(8, 8))
        for name in (
            "https://example.invalid/a.png",
            "../../secret.png",
            "words.png",
            "gone.png",
            "data:image/png;base64,bm8=",
            "data:image/svg+xml,<svg/>",
        ):
            self.assertIsNone(await self.notify(picture=name), name)
        self.assertEqual(len(self.host.lines), 6, self.host.lines)
        self.assertNotIn("base64", " ".join(self.host.lines))


class Kept(Case):
    async def back(self):
        box.put_back(self.host)
        await asyncio.gather(*self.host.tasks)

    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_after_a_restart_of_steam_what_nobody_saw_is_in_its_list_again_without_a_popup(self):
        for title in ("One", "Two", "Three"):
            await self.notify(title)
        one, two, three = self.kept()
        await self.press(two["key"], seen=True)
        there = [{"notifications": [{"notificationID": 1_000_000_000 + three["number"]}]}]
        self.host.world, self.host.done = STEAM % (json.dumps(there), ""), []
        await self.back()
        (put,) = self.host.done
        self.assertEqual((put["number"], put["at"]), (1_000_000_000 + one["number"], one["at"]))
        self.assertEqual((put["popup"], put["words"]), (False, one["words"]))

    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_what_came_while_steam_was_away_is_there_afterwards_also_after_a_restart_of_framey(self):
        pages, self.host.pages = self.host.pages, []
        for _ in range(2):
            self.assertEqual((await self.notify("Away"))["code"], "steam_unavailable")
        self.assertEqual([it["state"] for it in self.kept()], [box.WAITS], "the same one, tried twice")
        self.afresh()
        await self.back()
        self.assertEqual(self.kept()[0]["state"], box.WAITS, "Steam is still away")
        self.host.pages = pages
        await self.back()
        self.assertEqual([it["words"]["body"] for it in self.host.done], ["Away"])
        self.assertEqual(self.kept()[0]["state"], box.LISTED)
        await self.press()
        self.assertEqual(self.opened, ["lamp"])

    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_a_steam_that_takes_no_messages_leaves_the_words_for_framey_s_window(self):
        self.host.world = "window.NotificationStore = {};"
        self.assertEqual((await self.notify("Tea"))["code"], "messages_gone")
        self.assertEqual(self.host.said, [], "the window is closed")
        await box.tell(self.host)
        ((words, read),) = self.host.said
        self.assertEqual((words["title"], words["body"]), ("Lamp plugin (Framey plugin)", "Tea"))
        read()
        self.assertEqual(self.kept(), [])

    @unittest.skipUnless(NODE, "Node is required to run the page script")
    async def test_what_the_window_has_shown_already_is_not_said_there_again(self):
        self.host.world = "window.NotificationStore = {};"
        self.assertEqual((await self.notify("Tea", seen=True))["code"], "messages_gone")
        await box.tell(self.host)
        self.assertEqual(self.host.said, [])

    async def test_only_a_few_and_not_for_long(self):
        self.host.pages = []
        for n in range(9):
            await self.notify("Lamp %d" % n)
        self.assertEqual([it["words"]["body"] for it in self.kept()], ["Lamp %d" % n for n in range(4, 9)])
        later = time.time() + box.AGE + 60
        with mock.patch.object(box.time, "time", lambda: later):
            self.assertEqual(box._of(self.host).due(), [])
            await self.notify("New", pid="clock")
        self.assertEqual([it["pid"] for it in self.kept()], ["clock"])

    async def test_off_or_removed_nothing_comes_back(self):
        self.host.pages = []
        await self.notify()
        self.assertTrue(box.has_any(self.host, "lamp"))
        for off, on in (
            (lambda: self.host.quiet.append("lamp"), self.host.quiet.clear),
            (lambda: self.host.disabled.add("lamp"), self.host.disabled.clear),
        ):
            off()
            self.assertEqual(box._of(self.host).due(), [])
            on()
        box.forget(self.host, "lamp")
        self.assertEqual((self.kept(), box.has_any(self.host, "lamp")), ([], False))

    async def test_one_that_a_busy_steam_did_not_take_comes_without_a_new_bar(self):
        late = messages.Refused("timeout", "Steam was busy")
        with (
            mock.patch.object(messages, "ask", mock.AsyncMock(side_effect=late)),
            mock.patch.object(box, "AGAIN", (0, 0)),
        ):
            await self.notify()
            self.assertEqual(self.kept()[0]["state"], box.WAITS)
        await asyncio.gather(*self.host.tasks)
        self.assertEqual(self.kept()[0]["state"], box.LISTED)
        self.assertEqual(len([it for it in self.host.done if "words" in it]), 1)

    async def test_what_is_left_for_the_window_obeys_the_persons_switches(self):
        self.host.world = "window.NotificationStore = {};"  # A Steam that takes no messages.
        await self.notify()
        for turn in (self.host.quiet.append, self.host.disabled.add):
            turn("lamp")
            await box.tell(self.host)
            self.assertEqual(self.host.said, [])
            self.host.quiet.clear()
            self.host.disabled.clear()
        await box.tell(self.host)
        self.assertEqual(len(self.host.said), 1)

    async def test_a_press_on_one_that_is_no_longer_known_still_opens_something(self):
        await self.press("gone", plugin="lamp")
        self.host.plugins.pop("clock")
        await self.press("gone", plugin="clock")
        await self.press("gone", plugin="lamp", seen=True)
        self.assertEqual(len(self.opened), 2, self.opened)

    async def test_a_damaged_file_is_no_reason_to_lose_the_next_message(self):
        for text in ("{", "[]", '{"messages": [5, {"key": "x"}]}', '{"messages": 7}'):
            (self.host.CONF.parent / box.FILE).write_text(text)
            self.afresh()
            self.host.pages = []
            await self.notify()
            self.assertEqual(len(self.kept()), 1, text)

    async def test_without_this_part_a_message_goes_as_before(self):
        del self.host.parts["fy_message_box"]
        with mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})):
            self.assertEqual(await self.notify(), {"requested": True})
            self.assertIsNone(messages.ask.await_args.args[2]["key"])
        await fy_calls.toggle(self.host, {"message": "x"})
        self.assertFalse((self.host.CONF.parent / box.FILE).exists())


if __name__ == "__main__":
    unittest.main()
