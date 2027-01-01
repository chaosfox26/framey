"""A plugin's message is shown by Steam while Framey is closed: signed, limited, and off when the person wants."""

import asyncio
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fy_backend_requests
import fy_backends
import fy_calls
import fy_platform
import fy_sdk
import fy_state
import fy_steam_messages as messages
import fy_steam_page
import fy_store
from fy_access import SCOPED
from home_fixture import own_home
from steam_page_fixture import NODE, Host

STEAM = """
window.NotificationStore = {calls: 0, ProcessNotification(def, notification, state) {
  if (this !== window.NotificationStore) throw new Error('called without its store');
  done.push({def, notification, state});
}};
"""


# As Steam does it, read in its files: into the list first, then the question whether to show it, then the sound.
LISTS = """
const old = %s;
const list = old.map(([frameysPlugin, rtCreated]) => ({eType: 31, notifications: [{frameysPlugin, rtCreated}]}));
const kinds = {31: {sound: 'usual', eFeature: 0}};
window.NotificationStore = {
  GetNotificationTargets: () => kinds,
  GetNotificationsInTray: () => [list],
  ProcessNotification(def, notification, state) {
    def.fnTray(notification, list);
    const heard = it => typeof kinds[31].sound === 'function' ? kinds[31].sound(def, it) : kinds[31].sound;
    done.push({list: list.map(it => [it.notifications[0].frameysPlugin, it.notifications[0].rtCreated]),
      popup: def.showToast, shown: def.toastDurationMS, sound: heard(notification), others: heard({})});
  },
};
"""


class MessageHost(Host):
    def __init__(self, world=STEAM, quiet=()):
        super().__init__(world)
        self.quiet = list(quiet)

    def settings(self):
        return {"modules": {"quiet": self.quiet}}


@unittest.skipUnless(NODE, "Node is required to run the page script")
class Shown(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        own_home(self)
        self.host = MessageHost()

    async def notify(self, title=None, body=None, pid="lamp", **more):
        return await messages.METHODS["steam_notify"](
            self.host, {"pid": pid, "title": title, "body": body, **more}
        )

    def words(self, index=-1):
        return json.loads(self.host.done[index]["notification"]["data"]["item"]["body_data"])

    async def test_steam_gets_a_general_message_signed_with_the_plugins_name(self):
        self.assertEqual(
            await self.notify("Tea is ready", "Four minutes are over"), {"requested": True}
        )
        (call,) = self.host.done
        self.assertEqual(
            self.words(),
            {
                "display_name": "Lamp plugin (Framey plugin)",
                "body": "Tea is ready: Four minutes are over",
            },
        )
        self.assertEqual(call["state"], 0)
        self.assertEqual(call["notification"]["eType"], 31)
        self.assertEqual(call["notification"]["data"]["item"]["notification_type"], 10)
        self.assertTrue(self.host.links[0].closed)

    async def test_the_persons_own_steam_settings_stay_in_charge(self):
        """No "critical" mark, and a click tells Steam's servers nothing."""
        await self.notify("Tea")
        call = self.host.done[0]
        self.assertNotIn("bCritical", call["def"])
        self.assertIs(call["notification"]["data"]["item"]["read"], True)

    async def test_it_goes_into_steams_list_newest_first_and_a_few_for_each_plugin(self):
        """Steam puts it there before it asks whether anybody wears the headset, so nothing is lost."""
        self.host.world = LISTS % json.dumps(
            [["clock", 10], *(["lamp", at] for at in (9, 8, 7, 6, 5)), [None, 4]]
        )
        await self.notify("Tea")
        listed = self.host.done[-1]["list"]
        self.assertEqual(
            [plugin for plugin, _ in listed], ["lamp", "clock", *["lamp"] * 4, None], listed
        )
        self.assertEqual([at for _, at in listed[1:]], [10, 9, 8, 7, 6, 4], "the oldest one went")

    async def test_popup_sound_and_time_are_the_makers_and_ordinary_without_a_word(self):
        self.host.world = LISTS % "[]"
        for more, popup, shown, sound in (
            ({}, True, 5000, "usual"),
            ({"popup": False}, False, 5000, "usual"),
            ({"sound": False}, True, 5000, 0),
            ({"sound": 7, "duration": 99999999}, True, 15000, 7),
            ({"sound": True, "duration": 1}, True, 1000, "usual"),
        ):
            with self.subTest(more=more), mock.patch.object(messages.Allowance, "begin"):
                self.assertEqual(await self.notify("Tea", **more), {"requested": True})
                got = self.host.done[-1]
                self.assertEqual(
                    (got["popup"], got["shown"], got["sound"]), (popup, shown, sound)
                )
                self.assertEqual(got["others"], "usual", "other messages of this kind keep theirs")
        for more in ({"popup": 1.5}, {"sound": 0}, {"sound": "x"}, {"duration": "5"}, {"picture": 5}):
            self.assertEqual((await self.notify("Tea", **more))["code"], "invalid_arguments", more)

    async def test_two_messages_are_two_for_steam(self):
        await self.notify("One")
        await self.notify("Two")
        first, second = (call["notification"] for call in self.host.done)
        self.assertNotEqual(first["notificationID"], second["notificationID"])
        self.assertNotEqual(
            first["data"]["item"]["notification_id"], second["data"]["item"]["notification_id"]
        )

    async def test_text_is_one_plain_line_and_never_code(self):
        nasty = "\"});CONFIG;@CLIENT@</script>'`${1}\u2028\x00\nend"
        self.assertEqual(await self.notify(nasty, "x" * 999), {"requested": True})
        shown = self.words()["body"]
        self.assertNotIn("\n", shown)
        self.assertIn("CONFIG;@CLIENT@</script>'`${1} end", shown)
        self.assertLessEqual(len(shown), messages.TITLE_MAX + messages.BODY_MAX + 2)

    async def test_a_text_cannot_pose_as_one_of_steams_own(self):
        await self.notify("#Notification_Title", "")
        self.assertFalse(self.words()["body"].startswith("#"))
        self.assertTrue(self.words()["body"].endswith("#Notification_Title"))

    async def test_no_name_poses_as_steam_or_framey(self):
        """The name is free text from plugin.json, so Framey's own words stand in every heading."""
        long = "W" * 500
        for name in (
            "Steam",
            "Framey",
            "#Steam",
            "St\u0435am",
            long,
            "x (" * 60,
            "\u202emaetS",
            "",
            None,
            5,
        ):
            with self.subTest(name=str(name)[:20]):
                self.host = MessageHost()
                self.host.plugins["lamp"]["name"] = name
                await self.notify("Your account is locked")
                heading = self.words()["display_name"]
                self.assertTrue(heading.endswith(" (Framey plugin)"), heading)
                self.assertLessEqual(
                    len(heading), messages.NAME_MAX + len("\u2060 (Framey plugin)")
                )
                self.assertFalse(heading.startswith(("#", " ", "\u202e")))
        self.assertEqual(heading, "lamp (Framey plugin)", "without a name, its id")

    async def test_joined_signs_stay_joined(self):
        family, persian = (
            "\U0001f468\u200d\U0001f469\u200d\U0001f467",
            "\u0645\u06cc\u200c\u0631\u0648\u0645",
        )
        await self.notify(family, persian)
        self.assertEqual(self.words()["body"], family + ": " + persian)
        self.assertEqual((await self.notify("\u200d \u200c"))["code"], "invalid_arguments")
        await self.notify("\u200d#Notification_Title")
        self.assertFalse(self.words()["body"].startswith("#"))

    async def test_nothing_is_sent_unless_the_page_is_steams_own(self):
        self.host.cdp_owner_ok = lambda: False
        self.assertEqual((await self.notify("Tea"))["code"], "steam_unavailable")
        self.assertEqual((self.host.sent, self.host.links), ([], []))
        self.host = MessageHost(STEAM + "location.origin = 'https://example.invalid';")
        self.assertEqual((await self.notify("Tea"))["code"], "steam_unavailable")
        self.assertEqual(len(self.host.sent), 1)
        self.assertEqual(self.host.done, [])

    async def test_the_title_and_the_text_read_as_one_sentence(self):
        for title, body, shown in (
            ("Done", None, "Done"),
            (None, "Only a text", "Only a text"),
            ("Done!", "Next one?", "Done! Next one?"),
        ):
            self.host = MessageHost()
            await self.notify(title, body)
            self.assertEqual(self.words()["body"], shown)

    async def test_what_is_not_a_message_is_refused(self):
        for title, body in ((None, None), ("", " \n "), (5, "x"), ("x", ["y"])):
            self.assertEqual((await self.notify(title, body))["code"], "invalid_arguments")
        self.assertEqual(self.host.sent, [])

    async def test_off_for_one_plugin_only(self):
        self.host.quiet = ["lamp"]
        self.assertEqual((await self.notify("Tea"))["code"], "turned_off")
        self.assertEqual(self.host.sent, [])
        self.assertTrue(messages.asked(self.host, "lamp"), "so its switch can be shown")
        self.assertEqual(await self.notify("Tea", pid="clock"), {"requested": True})

    async def test_steam_without_messages_gives_a_plain_answer_and_a_record(self):
        for change in ("delete window.NotificationStore;", "window.NotificationStore = {};"):
            self.host = MessageHost(STEAM + change)
            self.assertEqual((await self.notify("Tea"))["code"], "messages_gone")
            self.assertEqual(
                [p["check"] for p in fy_platform.get(self.host).problems()], ["messages"]
            )

    async def test_steam_away_or_a_plugin_that_is_off(self):
        self.host.pages = []
        self.assertEqual((await self.notify("Tea"))["code"], "steam_unavailable")
        self.host.disabled.add("lamp")
        self.assertEqual((await self.notify("Tea"))["code"], "not_allowed")
        self.assertEqual((await self.notify("Tea", pid="nobody"))["code"], "not_allowed")

    async def test_limits_for_one_plugin_and_for_all_together(self):
        now = [1000.0]
        self.host.plugins["third"] = {"id": "third", "name": "Third"}
        self.host.plugins["fourth"] = {"id": "fourth", "name": "Fourth"}
        with (
            mock.patch.object(fy_steam_page, "monotonic", lambda: now[0]),
            mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})) as asked,
        ):
            got = [(await self.notify("x")).get("code") for _ in range(5)]
            self.assertEqual(got, [None] * 3 + ["rate_limited"] * 2)
            got = [
                (await self.notify("x", pid=p)).get("code")
                for p in ("clock", "third", "fourth", "clock")
            ]
            self.assertEqual(got, [None] * 3 + ["rate_limited"], "six a minute for all")
            while asked.await_count < 100 and now[0] < 1000 + 3599:
                now[0] += 61
                await self.notify("x")
            self.assertEqual(asked.await_count, 20 + 3, "twenty an hour for one plugin")
            now[0] = 1000 + 3 * 3600
            self.assertEqual(await self.notify("x"), {"requested": True})

    async def test_one_at_a_time(self):
        gate = asyncio.Event()

        async def slow(*_):
            await gate.wait()
            return {"ok": True}

        with mock.patch.object(messages, "ask", slow):
            first = asyncio.create_task(self.notify("x"))
            await asyncio.sleep(0)
            self.assertEqual((await self.notify("y"))["code"], "busy")
            gate.set()
            self.assertEqual(await first, {"requested": True})


class FromPython(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fymessage-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.host = MessageHost()
        self.host.parts["fy_steam_messages"] = messages
        self.host.hostcalls = {
            "steam_message": fy_backends.hostcall(self.host, "fy_steam_messages")
        }
        test = self

        class Rpc:
            async def host(self, op, arg):
                test.assertIn(op, fy_backend_requests.HOST_OPS)
                result, error = await fy_backend_requests.answer(test.host, "lamp", op, arg)
                if error:
                    raise fy_sdk.FrameyApiError(error["code"], error["message"])
                return result

        folders = fy_store.dirs("lamp", home=self.tmp / "home", runtime_base=self.tmp / "run")
        self.api = fy_sdk.build("lamp", {"id": "lamp"}, folders._asdict(), {}, Rpc())

    async def test_a_timer_in_the_backend_can_send_one(self):
        with mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})) as asked:
            self.assertEqual(await self.api.steam_notify("Tea is ready"), {"requested": True})
        self.assertEqual(
            asked.await_args.args[2]["words"],
            {"display_name": "Lamp plugin (Framey plugin)", "body": "Tea is ready"},
        )

    async def test_the_same_choices_as_on_the_page(self):
        with mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})) as asked:
            await self.api.steam_notify("Tea", sound=False, popup=False, duration=2000)
        sent = asked.await_args.args[2]
        self.assertEqual((sent["sound"], sent["popup"], sent["shown"]), (0, False, 2000))
        with self.assertRaises(TypeError):
            await self.api.steam_notify("Tea", colour="red")

    async def test_a_refusal_is_an_error_with_a_code(self):
        self.host.quiet = ["lamp"]
        with self.assertRaises(fy_sdk.FrameyApiError) as caught:
            await self.api.steam_notify("Tea is ready", body="Now")
        self.assertEqual(caught.exception.code, "turned_off")
        self.assertIn("turned off in Framey", caught.exception.message)

    async def test_a_missing_part_is_an_error_with_a_code(self):
        self.host.use = lambda name: None
        with self.assertRaises(fy_sdk.FrameyApiError) as caught:
            await self.api.steam_notify("Tea is ready")
        self.assertEqual(caught.exception.code, "unavailable")


class Switch(unittest.TestCase):
    def test_the_choice_is_saved_for_one_plugin_and_forgotten_with_it(self):
        state = fy_state.defaults()
        self.assertEqual(state["modules"]["quiet"], [])
        fy_state.set_quiet(state, "lamp", True)
        fy_state.set_quiet(state, "lamp", True)
        self.assertEqual(state["modules"]["quiet"], ["lamp"])
        self.assertEqual(fy_state.validate(state), (state, False))
        fy_state.set_quiet(state, "lamp", False)
        self.assertEqual(state["modules"]["quiet"], [])
        fy_state.set_quiet(state, "lamp", True)
        fy_state.forget_module(state, "lamp")
        self.assertEqual(state["modules"]["quiet"], [])
        for pid, flag in (("Not ok", True), ("lamp", 1)):
            with self.assertRaises(fy_state.StateError):
                fy_state.set_quiet(state, pid, flag)

    def test_only_framey_itself_can_change_it(self):
        self.assertEqual(fy_calls.OWNER["mod_quiet"], "fy_state")
        self.assertNotIn("mod_quiet", SCOPED)
        self.assertIn("steam_notify", SCOPED)
        self.assertEqual(fy_calls.OWNER["steam_notify"], "fy_steam_messages")

    def test_the_list_says_who_has_sent_one(self):
        host = MessageHost()
        self.assertFalse(messages.asked(host, "lamp"))


if __name__ == "__main__":
    unittest.main()
