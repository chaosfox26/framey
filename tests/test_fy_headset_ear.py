"""What the system says of the headset: it goes to sleep, wakes up, comes off the charger, loses the network.

With a made-up bus over a real socket. The real bus is never asked here.
"""

import asyncio
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import bus_fixture as made_up
import fy_headset_ear as ears
import fy_system_bus


async def until(true, seconds=30):
    end = time.monotonic() + seconds
    while not true():
        if time.monotonic() > end:
            return False
        await asyncio.sleep(0.01)
    return True


class PlaceOfTheBus(unittest.TestCase):
    def test_it_is_the_usual_one_unless_the_computer_names_another(self):
        for named, found in (
            ("", "/run/dbus/system_bus_socket"),
            ("unix:path=/made/up", "/made/up"),
            ("unix:path=/made/up,guid=12", "/made/up"),
            ("tcp:host=made.example", "/run/dbus/system_bus_socket"),
        ):
            with mock.patch.dict("os.environ", DBUS_SYSTEM_BUS_ADDRESS=named):
                self.assertEqual(fy_system_bus.address(), found)


class EarCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bus = made_up.MadeUpBus(folder.name)
        await self.bus.start()
        self.said, self.logged, self.slow = [], [], 0
        self.clock = {"all": 1000.0, "awake": 1000.0}
        self.ear = ears.Ear(
            self.news,
            lambda *words: self.logged.append(" ".join(map(str, words))),
            address=self.bus.path,
            clock=lambda: (self.clock["all"], self.clock["awake"]),
            pauses=(0.05, 0.1),
            hold=0.4,
        )

    async def asyncTearDown(self):
        await self.ear.close()
        await self.bus.end()
        self.bus.close_locks()

    async def news(self, name, value):
        self.said.append((name, value))
        await asyncio.sleep(self.slow)

    async def begin(self, *kinds):
        self.ear.want(set(kinds))
        self.assertTrue(await until(lambda: self.hears(*kinds)), self.ear.facts)
        if "sleep" in kinds and "Inhibit" not in self.bus.refuse:
            self.assertTrue(await until(lambda: self.bus.held()))

    def hears(self, *kinds):
        """Is everything there that these need, so that the next news is heard?"""
        facts = {"sleep": "sleep", "wake": "sleep", "power": "charge", "network": "online"}
        return all(self.ear.facts[facts[kind]] not in (None, False) for kind in kinds)

    def heard(self, *what):
        return until(lambda: self.said == list(what))


class SleepTests(EarCase):
    async def test_nobody_asks_and_nothing_is_opened(self):
        self.ear.want(set())
        await asyncio.sleep(0.1)
        self.assertEqual(self.bus.opened, 0)
        self.assertIsNone(self.ear.task)

    async def test_it_hears_sleep_and_wake_and_how_long_it_slept(self):
        await self.begin("sleep")
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)), self.said)
        self.clock["all"] += 3605  # Asleep for an hour,
        self.clock["awake"] += 5  # and five seconds of it were the way there and back.
        await self.bus.sleep(False)
        self.assertTrue(await self.heard(("sleep", None), ("wake", 3600)), self.said)

    async def test_the_same_news_twice_counts_once(self):
        await self.begin("sleep")
        for on in (True, True, False, False):
            await self.bus.sleep(on)
        self.assertTrue(await self.heard(("sleep", None), ("wake", 0)), self.said)
        await asyncio.sleep(0.1)
        self.assertEqual(len(self.said), 2)

    async def test_the_way_to_sleep_waits_for_plugins_but_never_long(self):
        await self.begin("sleep")
        self.assertEqual(self.bus.held(), 1)
        self.assertIn(("Inhibit", "sleep", *ears.WHY, "delay"), self.bus.asked)
        self.slow = 1000
        await self.bus.sleep(True)
        self.assertTrue(await until(lambda: self.bus.held() == 0))
        self.assertEqual(self.said, [("sleep", None)])
        self.assertLessEqual(ears.HOLD, 1)

    async def test_plugins_that_are_done_do_not_hold_it_up(self):
        self.ear.hold = 1000
        await self.begin("sleep")
        await self.bus.sleep(True)
        self.assertTrue(await until(lambda: self.bus.held() == 0))
        await self.bus.sleep(False)
        self.assertTrue(await until(lambda: self.bus.held() == 1), "no lock for the next sleep")

    async def test_who_only_wants_to_hear_of_waking_holds_nothing_up(self):
        await self.begin("wake")
        self.assertEqual(self.bus.held(), 0)
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        self.assertTrue(await until(lambda: ("wake", 0) in self.said), self.said)

    async def test_without_the_lock_it_still_hears(self):
        self.bus.refuse.add("Inhibit")
        await self.begin("sleep")
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)), self.said)

    async def test_waking_comes_after_a_slow_goodbye(self):
        await self.begin("sleep")
        self.slow = 0.2
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        self.assertTrue(await self.heard(("sleep", None), ("wake", 0)), self.said)

    async def test_another_program_cannot_say_it(self):
        await self.begin("sleep")
        await self.bus.sleep(True, sender=":1.77")
        await asyncio.sleep(0.1)
        self.assertEqual(self.said, [])

    async def test_a_failing_plugin_changes_nothing(self):
        async def broken(name, value):
            raise RuntimeError("made up")

        self.ear.news = broken
        await self.begin("sleep")
        await self.bus.sleep(True)
        self.assertTrue(await until(lambda: self.bus.held() == 0))
        self.ear.news = self.news
        await self.bus.sleep(False)
        self.assertTrue(await self.heard(("wake", 0)), self.said)

    async def test_a_plugin_that_is_still_at_waking_holds_up_no_second_sleep(self):
        self.ear.hold = 0.2
        freed = asyncio.Event()

        async def slow_to_end(name, value):
            self.said.append((name, value))
            try:
                await asyncio.sleep(1000 if name == "wake" else 0)
            finally:
                if name == "wake":
                    await freed.wait()

        self.ear.news = slow_to_end
        await self.begin("sleep")
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        self.assertTrue(await until(lambda: ("wake", 0) in self.said and self.bus.held() == 1))
        await self.bus.sleep(True)
        self.assertTrue(await until(lambda: self.bus.held() == 0))
        self.assertFalse(freed.is_set())
        freed.set()

    async def test_an_answer_that_comes_too_late_leaves_no_lock(self):
        """It comes in the same turn of the loop in which the time for it ends."""
        await self.begin("wake")
        bus, ask = self.ear.bus, (ears.LOGIN, ears.LOGIN_AT, ears.MANAGER, "Inhibit")
        bus.limit, self.bus.blocks = 0.2, 0.4
        with self.assertRaises(asyncio.TimeoutError):
            await bus.call_for_file(*ask, "sleep", *ears.WHY, "delay")
        self.assertEqual((len(self.bus.locks), self.bus.held()), (1, 0))

    async def test_an_answer_for_somebody_who_was_ended_leaves_no_lock(self):
        await self.begin("wake")
        bus, ask = self.ear.bus, (ears.LOGIN, ears.LOGIN_AT, ears.MANAGER, "Inhibit")
        asking = asyncio.ensure_future(bus.call_for_file(*ask, "sleep", *ears.WHY, "delay"))
        take = bus._take

        def then_end(*message):
            take(*message)
            asking.cancel()

        bus._take = then_end
        with self.assertRaises(asyncio.CancelledError):
            await asking
        self.assertEqual((len(self.bus.locks), self.bus.held()), (1, 0))

    async def test_waking_is_told_while_the_next_lock_is_not_answered(self):
        self.ear.limit = 1000
        await self.begin("sleep")
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)), self.said)
        self.bus.mute.add("Inhibit")
        await self.bus.sleep(False)
        self.assertTrue(await self.heard(("sleep", None), ("wake", 0)), self.said)

    async def test_nobody_wants_it_any_more(self):
        await self.begin("sleep")
        self.ear.want(set())
        self.assertTrue(await until(lambda: self.bus.held() == 0 and not self.bus.lines))
        self.assertTrue(await until(lambda: self.ear.task is None))
        self.assertFalse(self.ear.facts["sleep"])


class TroubleTests(EarCase):
    async def test_no_bus_at_all(self):
        self.ear.address += "-nowhere"
        self.ear.want({"sleep"})
        self.assertTrue(await until(lambda: self.logged))
        await asyncio.sleep(0.4)
        self.assertFalse(self.ear.facts["sleep"])
        self.assertEqual(len(self.logged), 1, "said again and again")

    async def test_a_silent_bus_is_given_up_and_tried_again(self):
        self.bus.silent = True
        self.ear.limit = 0.1
        self.ear.want({"sleep"})
        self.assertTrue(await until(lambda: self.bus.opened > 1))
        self.assertFalse(self.ear.facts["sleep"])
        self.bus.silent = False
        self.assertTrue(await until(lambda: self.ear.facts["sleep"]))

    async def test_the_bus_starts_again(self):
        await self.begin("sleep")
        await self.bus.end()
        self.assertTrue(await until(lambda: not self.ear.facts["sleep"]))
        await self.bus.start()
        self.assertTrue(await until(lambda: self.ear.facts["sleep"]))
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)), self.said)

    async def test_waking_that_was_missed_is_told_later(self):
        await self.begin("sleep")
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)))
        await self.bus.end()
        self.bus.facts["PreparingForSleep"] = ("b", 0)
        self.clock["all"] += 60
        await self.bus.start()
        self.assertTrue(await self.heard(("sleep", None), ("wake", 60)), self.said)

    async def test_waking_while_the_wishes_change_is_not_lost(self):
        """A plugin that ends at night takes its wish along. Framey then opens a new line, and waking may come between."""
        await self.begin("sleep", "wake")
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)))
        self.ear.want(("wake",))
        while self.ear.bus is not None:
            await asyncio.sleep(0)
        await self.bus.sleep(False)
        self.assertTrue(await self.heard(("sleep", None), ("wake", 0)), self.said)

    async def test_the_service_starts_again(self):
        await self.begin("sleep")
        await self.bus.new_owner(made_up.LOGIN, ":1.8")
        self.assertTrue(await until(lambda: self.bus.opened == 2 and self.ear.facts["sleep"]))
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)), self.said)

    async def test_after_a_good_time_the_pauses_are_short_again(self):
        self.ear.pauses = (0.05, 1000)
        await self.begin("sleep")
        for number in range(2, 6):
            await self.bus.new_owner(made_up.LOGIN, ":1.%d" % (10 + number))
            again = await until(lambda: self.bus.opened == number and self.ear.facts["sleep"])
            self.assertTrue(again, "deaf after interruption %d" % (number - 1))

    async def test_an_answer_without_a_value_is_tried_again(self):
        self.bus.empty.add("Get")
        self.ear.want({"sleep"})
        self.assertTrue(await until(lambda: self.logged))
        self.bus.empty.clear()
        self.assertTrue(await until(lambda: self.ear.facts["sleep"]))

    async def test_trouble_with_power_or_network_does_not_touch_sleep(self):
        self.ear.limit = 0.2
        for trouble in ("refuse", "mute", "empty"):
            for service, kind, other in (
                (made_up.UPOWER, "power", "network"),
                (made_up.NETWORK, "network", "power"),
            ):
                with self.subTest(trouble + " " + kind):
                    names, opened = getattr(self.bus, trouble), self.bus.opened
                    names.add(service)
                    await self.ears_open({"sleep", "power", "network"}, other)
                    await self.bus.sleep(True)
                    self.assertTrue(await self.heard(("sleep", None)), self.said)
                    await self.bus.sleep(False)
                    self.assertTrue(await self.heard(("sleep", None), ("wake", 0)), self.said)
                    names.clear()
                    self.assertTrue(await until(lambda: self.hears(kind)), "never tried again")
                    self.assertEqual(self.bus.opened, opened + 1, "sleep was let go of for it")
                    self.ear.want(set())
                    self.assertTrue(await until(lambda: self.ear.task is None))
                    self.said.clear()

    async def ears_open(self, kinds, also):
        self.ear.want(kinds)
        self.assertTrue(await until(lambda: self.hears("sleep", also)), self.ear.facts)
        self.assertTrue(await until(lambda: self.bus.held() == 1))

    async def test_power_that_starts_again_does_not_touch_sleep(self):
        await self.begin("sleep", "power")
        for number in (20, 21):
            await self.bus.new_owner(made_up.UPOWER, "")
            self.assertTrue(await until(lambda: self.ear.facts["charge"] is None))
            await self.bus.new_owner(made_up.UPOWER, ":1.%d" % number)
            self.assertTrue(await until(lambda: self.hears("power")))
        self.assertEqual((self.bus.opened, len(self.bus.locks), self.bus.held()), (1, 1, 1))
        await self.bus.power(OnBattery=0)
        self.assertTrue(await self.heard(("power", {"plugged": True, "charge": 71})), self.said)

    async def test_one_look_knows_the_rest_when_one_service_says_no(self):
        self.ear.limit = 0.2
        for trouble in (self.bus.refuse, self.bus.mute, self.bus.empty):
            trouble.add(made_up.UPOWER)
            now = await self.ear.look()
            trouble.clear()
            self.assertEqual(now, {"sleep": True, "plugged": None, "charge": None, "online": True})

    async def test_what_it_hears_while_it_asks_is_younger_than_the_answer(self):
        news = {"PreparingForSleep": lambda: self.bus.sleep(True), "State": lambda: self.bus.network(20)}
        answer = self.bus._answer

        async def both(line, number, flags, fields, words):
            await answer(line, number, flags, fields, words)
            if fields[3] == "Get" and words[1] in news:
                await news.pop(words[1])()  # Framey finds the answer and the news at once.

        self.bus._answer = both
        self.ear.want({"sleep", "network"})
        self.assertTrue(await until(lambda: len(self.said) >= 2), self.said)
        self.assertTrue(await until(lambda: self.ear.facts["sleep"] and not news))
        self.assertEqual((self.ear.asleep, self.ear.facts["online"]), (True, False))
        self.assertEqual(sorted(name for name, _ in self.said), ["network", "sleep"])
        self.assertEqual(self.bus.held(), 0)

    async def test_the_service_is_not_there(self):
        del self.bus.owners[made_up.LOGIN]
        self.ear.want({"sleep", "network"})
        self.assertTrue(await until(lambda: self.ear.facts["online"] is True))
        self.assertFalse(self.ear.facts["sleep"])

    async def test_rubbish_ends_nothing_but_this_line(self):
        for raw in (
            b"\0" * 64,
            b"l\4\1\1" + b"\xff" * 60,
            made_up.message(4, 7, b"\1\0", "b", path="/x", member="M", sender=":1.2"),
            made_up.message(4, 7, b"\xff" * 12, "a{sv}", path="/x", member="M", sender=":1.2"),
            made_up.message(4, 7, b"\0" * 4, "((((", path="/x", member="M", sender=":1.2"),
        ):
            with self.subTest(raw[:20]):
                await self.begin("sleep")
                opened = self.bus.opened
                await self.bus.send(raw)
                self.assertTrue(await until(lambda: self.bus.opened > opened))
                self.assertTrue(await until(lambda: self.ear.facts["sleep"]))
        self.assertEqual(self.said, [])

    async def test_the_right_words_with_wrong_values_say_nothing(self):
        await self.begin("sleep")
        await self.bus.news(
            made_up.LOGIN, "/org/freedesktop/login1", "PrepareForSleep", "s", made_up.text("yes")
        )
        await self.bus.news(made_up.LOGIN, "/org/freedesktop/login1", "PrepareForSleep", "", b"")
        await asyncio.sleep(0.1)
        self.assertEqual(self.said, [])
        await self.bus.sleep(True)
        self.assertTrue(await self.heard(("sleep", None)), self.said)

    async def test_the_log_never_says_when_somebody_slept(self):
        await self.begin("sleep")
        before = list(self.logged)
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        self.assertTrue(await self.heard(("sleep", None), ("wake", 0)))
        self.assertEqual(self.logged, before)
        self.assertEqual(len(before), 1)

    async def test_nor_when_the_news_did_not_reach_the_plugins(self):
        async def broken(name, value):
            self.said.append((name, value))
            raise RuntimeError("made up")

        self.ear.news = broken
        await self.begin("sleep")
        before = list(self.logged)
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        self.assertTrue(await self.heard(("sleep", None), ("wake", 0)))
        self.assertTrue(await until(lambda: self.bus.held() == 1))
        self.assertEqual(self.logged, before)

    async def test_nor_when_a_service_starts_again_at_waking(self):
        await self.begin("sleep")
        before = list(self.logged)
        await self.bus.new_owner(made_up.LOGIN, ":1.8")
        self.assertTrue(await until(lambda: self.bus.opened == 2 and self.ear.facts["sleep"]))
        self.assertTrue(await until(lambda: self.bus.held() == 1))
        self.assertEqual(self.logged, before)


class PowerAndNetworkTests(EarCase):
    async def test_on_and_off_the_charger(self):
        await self.begin("power")
        self.assertEqual((self.ear.facts["plugged"], self.ear.facts["charge"]), (False, 71))
        await self.bus.power(OnBattery=0)
        self.assertTrue(await self.heard(("power", {"plugged": True, "charge": 71})), self.said)

    async def test_a_full_battery_that_wobbles_is_told_once(self):
        """Seen on the headset: on the charger its gauge says 100, 99, 100, 99 all the time."""
        self.bus.facts.update(OnBattery=("b", 0), Percentage=("d", 99.0))
        await self.begin("power")
        for charge in (100.0, 99.0, 100.0, 99.0, 98.0):
            await self.bus.power(Percentage=charge)
        await self.bus.power(OnBattery=1)
        await self.bus.power(Percentage=99.0)
        await self.bus.power(Percentage=97.0)
        told = [(True, 100), (True, 98), (False, 98), (False, 97)]
        self.assertTrue(await until(lambda: len(self.said) >= len(told)))
        await asyncio.sleep(0.05)
        self.assertEqual([(now["plugged"], now["charge"]) for _, now in self.said], told)

    async def test_the_charge_is_told_only_when_the_number_changes(self):
        await self.begin("power")
        await self.bus.power(Percentage=71.3)
        await self.bus.power(Percentage=70.2)
        self.assertTrue(await self.heard(("power", {"plugged": False, "charge": 70})), self.said)

    async def test_the_network_goes_and_comes(self):
        await self.begin("network")
        self.assertIs(self.ear.facts["online"], True)
        for state in (60, 40, 20, 40, 70, 70):
            await self.bus.network(state)
        self.assertTrue(await self.heard(("network", False), ("network", True)), self.said)

    async def test_only_what_is_wanted_is_listened_to(self):
        await self.begin("network")
        self.assertFalse([rule for rule in self.bus.rules if "UPower" in rule or "login1" in rule])

    async def test_one_look_at_everything_leaves_nothing_open(self):
        now = await self.ear.look()
        self.assertEqual(now, {"sleep": True, "plugged": False, "charge": 71, "online": True})
        self.assertTrue(await until(lambda: not self.bus.lines))
        self.assertEqual((self.bus.rules, self.bus.locks), ([], []))

    async def test_one_look_without_a_bus_knows_nothing(self):
        self.ear.address += "-nowhere"
        nothing = {"sleep": False, "plugged": None, "charge": None, "online": None}
        self.assertEqual(await self.ear.look(), nothing)


if __name__ == "__main__":
    unittest.main()
