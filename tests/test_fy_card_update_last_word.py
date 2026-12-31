"""While the card about an error in Steam updates a plugin, a person may use Framey's window as well. Their last word about
the plugin counts, and no plugin that Framey turned off stays off without a word."""

import asyncio
import json
from unittest import mock

import test_fy_card_update_ways as W

H, ZIP, UPDATED = W.H, W.ZIP, W.UPDATED
BY_HAND = "Clock stays off, because it was turned off in Framey meanwhile."


class LastWordTests(W.EndedTests):
    async def by_hand(self, *switches, pid="clock"):
        """Presses in Framey's window."""
        for method in switches:
            self.assertIn("ok", await self.loader.core(method, pid))

    async def while_it_loads(self, works=True):
        """The card's update waits for the download."""
        self.published()
        await self.offered()
        gate = self.gate(ZIP % "clock")
        if not works:
            gate.data = b"made up"
        self.press(self.main, "suspect_update")
        self.assertTrue(await H.settle(lambda: gate.asked))
        self.assertEqual(self.off(), ["clock"])
        return gate

    async def ends(self, gate):
        gate.go.set()
        await self.over()
        return self.card().get("problem")

    async def stays_as_it_is(self, off):
        """Also at the next start, and the window has nothing to say."""
        self.assertEqual(self.off(), off)
        await self.starts_again()
        await asyncio.sleep(0.2)
        self.assertEqual(self.off(), off)
        self.assertEqual(await self.opens(), [])
        self.assertNotIn("card_update", self.fy.settings())

    async def test_turned_on_and_off_again_while_it_loads_it_stays_off(self):
        gate = await self.while_it_loads()
        await self.by_hand("enable", "disable")
        self.assertEqual(await self.ends(gate), BY_HAND)
        self.assertEqual(self.version(), "2.0.0")
        await self.stays_as_it_is(["clock"])

    async def test_so_does_one_that_somebody_turned_off_once_more(self):
        gate = await self.while_it_loads()
        await self.by_hand("disable")
        self.assertEqual(await self.ends(gate), BY_HAND)
        await self.stays_as_it_is(["clock"])

    async def test_turned_on_while_it_loads_it_stays_on_whatever_came_of_the_update(self):
        for works, says in (
            (True, UPDATED),
            (False, "Clock is on, but could not be updated: "),
        ):
            with self.subTest(works=works):
                await self.asyncSetUp()
                gate = await self.while_it_loads(works)
                await self.by_hand("enable")
                said = await self.ends(gate)
                self.assertTrue(said.startswith(says), said)
                self.assertEqual(self.version(), "2.0.0" if works else "1.0.0")
                await self.stays_as_it_is([])

    async def test_removed_while_it_loads_it_stays_removed(self):
        gate = await self.while_it_loads()
        self.assertIn("ok", await self.loader.core("uninstall", "clock"))
        await self.ends(gate)
        self.assertFalse((self.loader.plugins / "clock").exists())
        self.assertEqual(self.card(), {"close": 1})
        await self.stays_as_it_is([])

    async def test_frozen_while_it_loads_it_keeps_its_version_and_the_card_says_so(self):
        gate = await self.while_it_loads()
        frozen = await self.loader.core("mod_freeze", {"id": "clock", "frozen": True})
        self.assertNotIn("error", frozen)
        said = await self.ends(gate)
        self.assertIn("stays off, because it could not be updated: This plugin is frozen.", said)
        self.assertEqual((self.off(), self.version()), (["clock"], "1.0.0"))

    async def presses_before(self, step, *switches):
        """These presses come first in the line, just before Framey's own."""
        core, waits = self.fy.core, [1]

        async def later(method, arg=None):
            if method == step and waits:
                waits.pop()
                await self.by_hand(*switches)
            return await core(method, arg)

        self.fy.core = later
        said = await self.done()
        self.fy.core = core
        return said

    async def test_a_press_that_was_in_the_line_before_framey_s_own_counts_too(self):
        self.published()
        await self.offered()
        self.assertEqual(await self.presses_before("enable", "enable", "disable"), BY_HAND)
        await self.stays_as_it_is(["clock"])

    async def test_turned_off_while_framey_looks_whether_it_starts(self):
        self.published()
        await self.offered()

        async def looks(pid):
            if self.version() == "2.0.0" and not self.off():
                await self.by_hand("disable")
            return ""

        with mock.patch.object(self.fy, "backend_check", looks):
            self.assertEqual(await self.done(), BY_HAND)
        await self.stays_as_it_is(["clock"])

    async def test_turned_on_and_off_after_framey_ended_and_before_the_next_start(self):
        for before in ("update", "enable"):
            with self.subTest(before=before):
                await self.asyncSetUp()
                await self.cut_off(before)
                await self.by_hand("enable", "disable")
                await self.stays_as_it_is(["clock"])


class TwoTests(W.EndedTests):
    """Clock's update was cut off and nobody has read that yet. Then Lamp breaks Steam and is updated as well."""

    LAMP = tuple(text.replace("Clock", "Lamp") for text in W.EndedTests.SAID)

    async def both(self, arrives=False):
        await self.cut_off()
        await self.starts_again()
        if arrives:  # By a press on its page, with the message unread.
            self.assertIn("ok", await self.loader.core("update", "clock"))
        await self.lamp_breaks_steam()
        gate = self.gate(ZIP % "lamp")
        self.press(self.main, "suspect_update")
        self.assertTrue(await H.settle(lambda: gate.asked))
        self.assertEqual(self.off(), ["clock", "lamp"])
        return gate

    async def lamp_breaks_steam(self):
        self.published(pid="lamp")
        await self.error("lamp")
        self.assertTrue(await H.settle(lambda: self.offer() == "2.0.0"), self.card())

    async def test_the_window_may_open_at_any_moment_of_the_second_and_its_note_is_not_lost(self):
        """Also while Lamp is on for a moment. A version that does not start is turned off all the same."""
        for step in ("disable", "enable"):
            with self.subTest(before=step):
                await self.asyncSetUp()
                await self.cut_off()
                await self.starts_again()
                await self.lamp_breaks_steam()
                core = self.fy.core

                async def opened(method, arg=None):
                    if method == step:  # noqa: B023
                        self.assertEqual(await self.opens(), [self.SAID])
                    return await core(method, arg)  # noqa: B023

                async def looks(pid):
                    if pid in self.off() or self.version(pid) == "1.0.0":
                        return ""
                    self.assertEqual(await self.opens(), [self.SAID])
                    return "made-up"

                self.fy.core = opened
                with mock.patch.object(self.fy, "backend_check", looks):
                    said = await self.done()
                self.fy.core = core
                self.assertEqual(said, "Lamp stays off, because its new version does not start.")
                self.assertEqual(self.off(), ["clock", "lamp"])

    async def test_the_window_says_what_is_true_during_the_second_and_after_it(self):
        gate = await self.both()
        self.assertEqual(await self.opens(), [self.SAID], "Lamp is still being updated")
        gate.go.set()
        await self.over()
        self.assertEqual(self.card()["problem"], UPDATED.replace("Clock", "Lamp"))
        self.assertEqual(self.off(), ["clock"])
        for _ in range(2):
            self.assertEqual(await self.opens(), [self.SAID])
            await self.starts_again()
        self.assertEqual(await self.opens(reads=True), [self.SAID])
        self.assertNotIn("card_update", self.fy.settings())

    async def test_when_framey_ends_in_the_second_too_both_are_said_until_each_was_read(self):
        await self.both()
        await self.starts_again()
        self.assertEqual(sorted(await self.opens()), sorted([self.SAID, self.LAMP]))
        await self.fy.note_read("card-update-clock|")
        self.assertEqual(await self.opens(), [self.LAMP])
        await self.starts_again()
        self.assertEqual(await self.opens(reads=True), [self.LAMP])
        await self.starts_again()
        self.assertEqual(await self.opens(), [])
        self.assertEqual(self.off(), ["clock", "lamp"])

    async def test_the_one_whose_new_version_was_there_is_turned_on_and_the_other_is_said(self):
        await self.both(arrives=True)
        await self.starts_again()
        self.assertTrue(await H.settle(lambda: self.off() == ["lamp"]))
        self.assertEqual(await self.opens(), [self.LAMP])

    async def test_with_too_many_unread_nothing_more_is_turned_off_without_a_word(self):
        most = self.fy.use("fy_state").NOTES_MAX
        many = {"made-up-%d" % n: {"name": "X", "was": []} for n in range(most)}
        self.published()
        await self.offered()
        self.fy.save({**self.fy.settings(), "card_update": many})
        self.press(self.main, "suspect_update")
        await self.over()
        self.assertEqual(self.off(), [])
        self.assertIn("Open Framey first.", self.status())
        self.assertEqual(self.fy.settings()["card_update"], many)


class FailedTests(W.EndedTests):
    """The update failed while Framey goes on. The card says why, and so does the window once the card is gone unread."""

    async def fails(self, heals=True):
        self.published()
        await self.offered()
        self.main.heals = heals
        self.kept = self.loader.net.routes.pop(ZIP % "clock")
        said = await self.done()
        await self.over()
        self.assertTrue(said.startswith("Clock stays off, because it could not be updated: "), said)
        self.assertEqual(self.off(), ["clock"])
        return [("Clock is off", said + " " + self.part.WHAT_NOW.strip())]

    async def goes_by_itself(self):
        self.main.box = False
        self.clock += self.part.KEEP + 1
        await self.look()
        self.assertEqual(self.card(), {"close": 1})

    async def nothing_is_left(self):
        for _ in range(2):
            self.assertEqual(await self.opens(), [])
            self.assertNotIn("card_update", self.fy.settings())
            await self.starts_again()

    async def test_whoever_read_it_on_the_card_does_not_get_it_again(self):
        await self.fails()
        self.assertEqual(await self.opens(), [], "the card still says it")
        self.press(self.main, "card_done", self.card()["token"])
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
        await self.nothing_is_left()
        self.assertEqual(self.off(), ["clock"])

    async def test_when_the_card_goes_by_itself_the_window_says_it_until_it_was_read(self):
        for heals in (True, False):
            with self.subTest(heals=heals):
                await self.asyncSetUp()
                said = await self.fails(heals)
                await self.goes_by_itself()
                for reads in (False, True):
                    self.assertEqual(await self.opens(reads), said)
                await self.nothing_is_left()
                self.assertEqual(self.off(), ["clock"])

    async def test_a_restart_changes_nothing_about_it(self):
        said = await self.fails()
        for reads in (False, True):
            await self.starts_again()
            self.assertEqual(await self.opens(reads), said)
        await self.nothing_is_left()

    async def test_later_is_not_done(self):
        said = await self.fails(heals=False)
        self.press(self.main, "card_later", self.card()["token"])
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
        await self.goes_by_itself()
        self.assertEqual(await self.opens(), said)

    async def test_nothing_is_said_once_it_is_on_again_or_gone_or_was_switched(self):
        for method in ("enable", "disable", "uninstall"):
            with self.subTest(method):
                await self.asyncSetUp()
                await self.fails()
                self.assertIn("ok", await self.loader.core(method, "clock"))
                await self.goes_by_itself()
                await self.nothing_is_left()

    async def test_a_second_try_on_the_card_that_goes_well_leaves_nothing(self):
        await self.fails()
        self.loader.net.routes[ZIP % "clock"] = self.kept
        self.assertEqual(await self.done(), UPDATED)
        await self.nothing_is_left()
        self.assertEqual(self.off(), [])

    async def test_a_second_try_turns_it_off_again_if_somebody_turned_it_on(self):
        await self.fails(heals=False)
        self.assertIn("ok", await self.loader.core("enable", "clock"))
        self.loader.net.routes[ZIP % "clock"] = self.kept
        gate = self.gate(ZIP % "clock")
        self.press(self.main, "suspect_update", self.card()["token"])
        self.assertTrue(await H.settle(lambda: gate.asked))
        self.assertEqual(self.off(), ["clock"], "the card says that it is off meanwhile")
        gate.go.set()
        await self.over()
        said = "Clock was updated to 2.0.0 and is on again. The error is still there."
        self.assertEqual((self.card().get("problem"), self.off()), (said, []))

    async def test_updated_in_the_window_meanwhile_the_reason_is_not_said_any_more(self):
        await self.fails()
        self.loader.net.routes[ZIP % "clock"] = self.kept
        self.assertIn("ok", await self.loader.core("update", "clock"))
        await self.goes_by_itself()
        ((title, body),) = await self.opens()
        self.assertEqual((title, self.off()), ("Clock is off", ["clock"]))
        self.assertTrue(body.startswith("It was turned off because of an error in Steam. On"), body)

    async def test_an_error_of_framey_s_own_is_no_different(self):
        self.published()
        await self.offered()
        part = self.fy.use("fy_card_update")
        with mock.patch.object(part, "bring", side_effect=RuntimeError("made-up")):
            said = await self.done()
        await self.goes_by_itself()
        ((_, body),) = await self.opens()
        self.assertTrue(
            body.startswith("Clock stays off, because its update did not finish."), body
        )
        self.assertTrue(body.startswith(said))

    async def test_one_that_has_a_question_is_not_asked_again_at_each_start(self):
        self.published()
        await self.offered()
        core, asked = self.fy.core, []

        async def asks(method, arg=None):
            if method == "enable":
                asked.append(arg)
                return {"error": "Made up", "ask": {"id": "clock"}}
            return await core(method, arg)

        self.fy.core = asks
        await self.done()
        for _ in range(2):
            await self.starts_again()
            ((_, body),) = await self.opens()
            self.assertIn("stays off for now: Made up. On the Plugins page", body)
        self.assertEqual(len(asked), 1)


class OnceTests(W.EndedTests):
    """A new version whose program does not start."""

    async def test_it_is_tried_once_and_then_only_said_until_it_was_read(self):
        await self.cut_off(before="enable")
        core, tried = self.fy.core, []

        async def counted(method, arg=None):
            tried.append(method)
            return await core(method, arg)

        self.fy.core = counted
        with mock.patch.object(self.fy, "backend_check", mock.AsyncMock(return_value="made-up")):
            for _ in range(4):
                await self.starts_again()
                await asyncio.sleep(0.2)
                ((title, body),) = await self.opens()
                self.assertEqual((title, self.off()), ("Clock is off", ["clock"]))
                self.assertIn("its new version does not start.", body)
        self.assertEqual(tried.count("enable"), 1)
        self.published("2.0.1", W.NEXT)
        self.assertIn("ok", await core("update", "clock"))
        await self.starts_again()
        self.assertTrue(await H.settle(lambda: self.off() == []), "a newer one is another matter")

    async def test_back_at_the_older_version_the_next_start_does_not_blame_an_end_of_framey(self):
        await self.cut_off(before="enable")
        with mock.patch.object(self.fy, "backend_check", mock.AsyncMock(return_value="made-up")):
            await self.starts_again()
            await asyncio.sleep(0.2)
        self.assertEqual(self.version(), "2.0.0")
        self.assertIn("ok", await self.fy.core("rollback", "clock"))
        self.assertEqual(self.version(), "1.0.0")
        for _ in range(2):
            ((_, body),) = await self.opens()
            self.assertTrue(body.startswith(self.fy.use("fy_card_update").WAS_OFF), body)
            await self.starts_again()
            await asyncio.sleep(0.2)


class OlderNoteTests(W.EndedTests):
    async def test_a_note_as_the_version_before_wrote_it_is_read(self):
        await self.loader.core("disable", "clock")
        note = {"id": "clock", "name": "Clock", "was": [W.OLD[:7]]}
        saved = json.loads(self.fy.CONF.read_text())
        self.fy.CONF.write_text(json.dumps({**saved, "card_update": note}))
        await self.starts_again()
        self.assertEqual(await self.opens(), [self.SAID])
        await self.starts_again()
        self.assertEqual(await self.opens(reads=True), [self.SAID])
        self.assertNotIn("card_update", json.loads(self.fy.CONF.read_text()))


for name in [n for n in dir(W.EndedTests) if n.startswith("test_")]:
    for case in (LastWordTests, TwoTests, FailedTests, OnceTests, OlderNoteTests):
        setattr(case, name, None)  # They run in their own file.


if __name__ == "__main__":
    import unittest

    unittest.main()
