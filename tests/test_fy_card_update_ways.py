"""The card about an error in Steam always leaves a way out: when another update is quicker, when Framey ends in the middle,
when a plugin cannot be turned off, and when the look for a newer version is slow."""

import asyncio
import json
import threading
from unittest import mock

import test_fy_card_update as T
from test_fy_card_in_use import cards
from test_fy_panel_parts import FIRST, ParsingPage
from test_fy_steam_error import SteamPage

H, NEW, NEXT, OLD = T.H, T.NEW, T.NEXT, T.OLD
HEAD = "https://api.github.com/repos/made-up/%s/commits/HEAD"
ZIP = "https://github.com/made-up/%s/archive/" + NEW + ".zip"
UPDATED = "Clock was updated to 2.0.0 and is on again."
FULL = OSError(28, "No space left on device")


class Gate:
    """A route on GitHub that answers when it is told to."""

    def __init__(self, data):
        self.data, self.go, self.asked = data, threading.Event(), False

    def __call__(self):
        self.asked = True
        self.go.wait(20)
        return self.data


class Ways(T.UpdateCase):
    def gate(self, url):
        gate = self.loader.net.routes[url] = Gate(self.loader.net.routes[url])
        self.addCleanup(gate.go.set)
        return gate

    async def over(self):
        """What was pressed has come to its end."""

        def still():
            return self.part.state(self.fy).acting or "repairing" in self.fy.NOTED

        await asyncio.sleep(0.05)
        self.assertTrue(await H.settle(lambda: not still()), self.card())
        await asyncio.sleep(0.05)

    async def busy(self):
        self.assertTrue(await H.settle(lambda: self.card().get("steam", {}).get("busy")))

    def drawn(self):
        """The card itself. What it says under its buttons may have come after it."""
        return next(c for c in reversed(cards(self.main)) if "steam" in c)

    def freeze(self):
        s = self.fy.settings()
        s["modules"]["frozen"]["clock"] = {"at": 1, "version": "1.0.0"}
        self.fy.save(s)


class QuickerTests(Ways):
    """Another update brings the new version while the card's own waits for its turn."""

    async def ends_well(self, other):
        self.press(self.main, "suspect_update")
        await self.busy()
        self.gated.go.set()
        await other
        await self.over()
        self.assertEqual((self.version(), self.off()), ("2.0.0", []))
        self.assertEqual(self.card()["problem"], UPDATED)

    async def test_the_window_s_own_update(self):
        self.published()
        await self.offered()
        self.gated = self.gate(ZIP % "clock")
        window = asyncio.ensure_future(self.fy.core("update", "clock"))
        await H.settle(lambda: self.gated.asked)
        await self.ends_well(window)

    async def test_update_all(self):
        self.published()
        self.published(pid="lamp")
        await self.offered()
        self.gated = self.gate(ZIP % "lamp")
        batch = asyncio.ensure_future(self.fy.core("batch_apply", {"ids": ["lamp", "clock"]}))
        await H.settle(lambda: self.gated.asked)
        await self.ends_well(batch)

    async def test_it_was_over_before_the_press_and_then_the_network_went(self):
        self.published()
        await self.offered()
        await self.fy.core("update", "clock")
        self.loader.net.routes.clear()
        self.assertEqual(await self.done(), UPDATED)
        self.assertEqual(self.off(), [])


class EndedTests(Ways):
    """Framey ends while the update runs: switched off, restarted or stopped."""

    async def cut_off(self, before="update"):
        """Everything up to this step happens. Then a new Framey starts, with a new page of Steam's."""
        self.published()
        await self.offered()
        core, reached = self.fy.core, asyncio.Event()

        async def ends(method, arg=None):
            if method == before:
                reached.set()
                await asyncio.Event().wait()
            return await core(method, arg)

        self.fy.core = ends
        self.press(self.main, "suspect_update")
        await asyncio.wait_for(reached.wait(), 10)
        self.assertEqual(self.off(), ["clock"])
        self.fy.core = core

    async def starts_again(self):
        self.fy.STEAM_ERROR = self.fy.CARD_UPDATE = None
        self.main = await self.attach("main", SteamPage())
        await self.look()

    async def opens(self, reads=False):
        """Framey's window opens. What it says."""
        page = await self.attach("panel", ParsingPage(FIRST))
        await self.healthy("panel")
        await self.fy.panel(True)
        await asyncio.sleep(0.1)
        said = [e[2] for e in page.events() if e[1] == "notice"]
        for one in said if reads else ():
            await self.fy.note_read(one["note"])
        await self.fy.panel(False)
        return [(one["title"], one["body"]) for one in said]

    SAID = (
        "Clock is off",
        "It was turned off because of an error in Steam, and Framey ended before its update was done. "
        "On the Plugins page you can update it, turn it on or remove it.",
    )

    async def test_before_the_new_version_was_there_it_stays_off_and_says_so_until_it_was_read(
        self,
    ):
        await self.cut_off()
        for reads in (False, True):
            await self.starts_again()
            await asyncio.sleep(0.1)
            self.assertEqual((self.off(), self.version()), (["clock"], "1.0.0"))
            self.assertEqual(await self.opens(reads), [self.SAID])
        self.assertEqual(await self.opens(), [])
        await self.starts_again()
        self.assertEqual(await self.opens(), [])
        self.assertEqual(self.off(), ["clock"])

    async def test_it_is_said_also_when_framey_s_window_opens_before_steam_s_page_was_looked_at(
        self,
    ):
        await self.cut_off()
        self.fy.STEAM_ERROR = self.fy.CARD_UPDATE = None
        self.assertEqual(await self.opens(), [self.SAID])

    async def test_with_the_new_version_in_place_it_is_turned_on_again(self):
        await self.cut_off(before="enable")
        self.assertEqual(self.version(), "2.0.0")
        await self.starts_again()
        self.assertTrue(await H.settle(lambda: self.off() == []))
        self.assertEqual(await self.opens(), [])
        await self.loader.core("disable", "clock")
        await self.starts_again()
        await asyncio.sleep(0.1)
        self.assertEqual(self.off(), ["clock"], "turned off by hand later: that stays")
        self.assertEqual(await self.opens(), [])

    async def test_a_new_version_that_does_not_start_stays_off_and_says_so(self):
        await self.cut_off(before="enable")
        with mock.patch.object(self.fy, "backend_check", mock.AsyncMock(return_value="made-up")):
            await self.starts_again()
            await asyncio.sleep(0.3)
        ((title, body),) = await self.opens()
        self.assertEqual((title, self.off()), ("Clock is off", ["clock"]))
        self.assertIn("its new version does not start. On the Plugins page you can", body)

    async def test_it_holds_when_the_note_of_what_broke_steam_is_damaged_or_cannot_be_written(self):
        for before in ("update", "enable"):
            for harm in ("damaged", "cannot be written"):
                with self.subTest(before=before, harm=harm):
                    await self.asyncSetUp()
                    note = self.fy.CONF.parent / self.fy.use("fy_card_update").FILE
                    if harm != "damaged":
                        note.mkdir()
                    await self.cut_off(before)
                    if harm == "damaged":
                        note.write_text('{"clock": ["aa')
                    await self.starts_again()
                    if before == "enable":
                        self.assertTrue(await H.settle(lambda: self.off() == []))
                    else:
                        self.assertEqual(await self.opens(), [self.SAID])

    async def test_nothing_is_said_or_changed_when_somebody_has_seen_to_it(self):
        for name, sees_to_it in {
            "on": lambda: self.loader.core("enable", "clock"),
            "gone": lambda: self.loader.core("uninstall", "clock"),
        }.items():
            with self.subTest(name):
                await self.asyncSetUp()
                await self.cut_off()
                await self.starts_again()
                await sees_to_it()
                self.assertEqual(await self.opens(), [])
                self.assertNotIn("card_update", self.fy.settings())

    async def test_an_update_that_went_well_leaves_no_note_and_one_that_failed_leaves_it_until_it_was_read(
        self,
    ):
        for works in (True, False):
            with self.subTest(works=works):
                await self.asyncSetUp()
                self.published()
                await self.offered()
                if not works:
                    self.loader.net.routes.pop(ZIP % "clock")
                await self.done()
                await self.over()
                self.assertEqual("card_update" in self.fy.settings(), not works)
                if not works:
                    self.press(self.main, "card_done", self.card()["token"])
                    self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
                    self.assertNotIn("card_update", self.fy.settings())

    async def test_while_it_runs_the_window_says_nothing_of_an_end(self):
        self.published()
        await self.offered()
        gate = self.gate(ZIP % "clock")
        self.press(self.main, "suspect_update")
        await H.settle(lambda: gate.asked)
        self.assertEqual(await self.opens(), [])
        gate.go.set()
        await self.over()
        self.assertEqual(self.off(), [])

    async def test_a_damaged_note_changes_nothing(self):
        await self.loader.core("disable", "clock")
        for note in (1, [], {}, {"id": "clock"}, {"id": "../x", "name": "X", "was": []}):
            with self.subTest(note=note):
                self.fy.save({**self.fy.settings(), "card_update": note})
                await self.starts_again()
                self.assertEqual(await self.opens(), [])
                self.assertEqual(self.off(), ["clock"])


class SlowLookTests(Ways):
    async def test_turned_off_before_the_look_ends_the_update_is_still_offered(self):
        for known in (False, True):
            with self.subTest(known=known):
                await self.asyncSetUp()
                self.published()
                gate = self.gate(HEAD % "clock")
                if known:
                    self.found_earlier()
                await self.error("clock")
                await H.settle(lambda: gate.asked)  # noqa: B023
                await self.pressed("suspect_off")
                gate.go.set()
                self.assertTrue(await H.settle(lambda: self.offer() == "2.0.0"), self.card())
                self.assertEqual(self.card()["steam"]["done"], "off")

    async def test_updated_before_the_look_ends_one_can_try_again_after_a_failure(self):
        self.published()
        self.found_earlier()
        gate = self.gate(HEAD % "clock")
        await self.error("clock")
        await H.settle(lambda: gate.asked and self.offer() is not None)
        self.loader.net.routes.pop(ZIP % "clock")
        self.press(self.main, "suspect_update")
        await self.busy()
        gate.go.set()
        await self.over()
        self.assertTrue(await H.settle(lambda: self.offer() == "2.0.0"), self.card())
        self.assertIn("could not be updated", self.card()["problem"])

    async def test_the_card_comes_before_anything_about_updates_is_loaded_or_read(self):
        self.published()
        self.found_earlier()
        part, seen = self.fy.use("fy_card_update"), []
        for work in ("broke", "known", "find"):
            real = getattr(part, work)

            def watched(*args, real=real):
                seen.append(self.shows())
                return real(*args)

            patched = mock.patch.object(part, work, watched)
            patched.start()
            self.addCleanup(patched.stop)
        await self.error("clock")
        self.assertTrue(await H.settle(lambda: self.offer() == "2.0.0"))
        self.assertEqual(seen, [True] * 3)

    async def test_a_question_that_is_open_on_the_card_is_not_taken_away(self):
        self.published()
        self.main.question = True
        with mock.patch.object(SteamPage, "send", asks_too(SteamPage.send)):
            await self.error("clock")
            await asyncio.sleep(0.7)
            self.assertIsNone(self.offer())
            self.main.question = False
            self.assertTrue(await H.settle(lambda: self.offer() == "2.0.0"), self.card())


def asks_too(send):
    """The page answers whether its card has a question open."""

    async def answers(page, obj):
        text = obj["params"].get("expression", "")
        if "data-part" not in text or "Framey needs a repair" in text:
            return await send(page, obj)
        value = {"result": {"value": getattr(page, "question", False)}}
        page.q.put_nowait(json.dumps({"id": obj["id"], "result": value}))

    return answers


class StuckTests(Ways):
    async def stays_on(self, button, fails):
        self.published()
        await self.offered()
        core = self.fy.core

        async def cannot(method, arg=None):
            if method != "disable":
                return await core(method, arg)
            if isinstance(fails, Exception):
                raise fails
            return fails

        self.fy.core = cannot
        self.press(self.main, button)
        await self.over()
        self.fy.core = core

    async def test_when_it_cannot_be_turned_off_it_can_be_removed_and_framey_started_plain(self):
        for button in ("suspect_update", "suspect_off"):
            for fails in (FULL, {"error": "Made up."}):
                with self.subTest(button=button, fails=fails):
                    await self.asyncSetUp()
                    await self.stays_on(button, fails)
                    card = self.drawn()
                    self.assertEqual(self.off(), [])
                    self.assertNotIn("update", card["steam"])
                    self.assertEqual((card["steam"]["name"], card["plain"]), ("Clock", True))
                    said = "No space left" if fails is FULL else "Made up."
                    self.assertIn(said, self.status(), "said on the new card")
                    self.assertIn("status", cards(self.main)[-1])
                    self.press(self.main, "suspect_remove")
                    await self.over()
                    self.assertFalse((self.loader.plugins / "clock").exists())

    async def test_with_a_full_disk_nothing_is_turned_off_and_remove_works(self):
        self.published()
        await self.offered()
        with mock.patch.object(self.fy, "save", side_effect=FULL):
            self.press(self.main, "suspect_update")
            await self.over()
            self.assertEqual(self.off(), [])
            self.assertNotIn("update", self.drawn()["steam"])
            self.press(self.main, "suspect_remove")
            await self.over()
        self.assertFalse((self.loader.plugins / "clock").exists())

    async def test_once_it_is_off_after_all_the_update_is_offered_again(self):
        await self.stays_on("suspect_off", FULL)
        self.assertNotIn("update", self.drawn()["steam"])
        await self.pressed("suspect_off")
        self.assertEqual(self.offer(), "2.0.0")

    async def test_other_work_is_no_failure(self):
        self.published()
        await self.offered()
        core, busy = self.fy.core, [self.fy.BUSY] * 2

        async def first_busy(method, arg=None):
            return busy.pop() if method == "disable" and busy else await core(method, arg)

        self.fy.core = first_busy
        self.assertEqual(await self.done(), UPDATED)
        first = [c["steam"] for c in cards(self.main) if "steam" in c and not c["steam"]["done"]]
        self.assertIn("update", first[-1])


class SmallerTests(Ways):
    async def test_a_new_version_that_wants_administrator_rights_is_not_offered_again(self):
        self.published(backend={"administrator": "root"}, files={"backend.py": "1"})
        await self.offered()
        self.assertIn("could not be updated", await self.done())
        self.assertEqual((self.off(), self.offer()), (["clock"], None))
        await self.loader.core("enable", "clock")
        self.main.box = False
        await self.look()
        await self.error("clock")
        await self.quiet_for_a_moment()
        self.assertTrue(self.shows())
        self.assertIsNone(self.offer())

    async def test_nor_is_any_other_that_would_be_refused_again(self):
        good = self.fy.use("fy_card_update").FOR_GOOD
        for code in "administrator protected wrong_plugin downgrade not_comparable".split():
            self.assertIn(code, good)
        self.assertNotIn("changed", good)

    async def test_new_files_under_the_same_number_do_not_promise_a_new_number(self):
        self.published("1.0.0")
        await self.offered("")

    async def test_a_new_version_that_breaks_steam_at_once_gets_no_good_news(self):
        self.published()
        await self.offered()
        core = self.fy.core

        async def breaks(method, arg=None):
            reply = await core(method, arg)
            if method == "enable":
                await self.puts_code("clock")
                self.main.box = True
            return reply

        self.fy.core = breaks
        self.assertEqual(await self.done(), UPDATED + " Steam shows an error again.")
        steam = self.card()["steam"]
        self.assertEqual((steam["over"], steam["title"]), (False, "Steam ran into an error"))
        self.assertNotIn("update", steam)
        self.assertIn(NEW[:7], self.fy.use("fy_card_update").broken(self.fy)["clock"])
        await self.pressed("suspect_off")
        self.assertEqual(self.card()["problem"], "Clock is off, and Steam's error is gone.")

    async def test_a_window_that_closes_at_the_end_does_not_leave_the_card_updating(self):
        self.published()
        await self.offered()
        real, times = self.fy.refresh, []

        async def closes():
            times.append(1)
            if len(times) > 1:
                raise ConnectionError("made-up")
            await real()

        with mock.patch.object(self.fy, "refresh", closes):
            self.assertEqual(await self.done(), UPDATED)


class FrozenDeckyTests(T.StoreTests, Ways):
    """The Store's own way does not ask whether a plugin is frozen."""

    async def test_one_that_was_frozen_after_the_offer_is_not_updated(self):
        self.from_decky_s()
        await self.offered()
        self.freeze()
        self.assertEqual(
            await self.done(),
            "Clock stays off, because it could not be updated: "
            "This plugin is frozen. Unfreeze it first.",
        )
        self.assertNotIn("catalog_import", self.sent)


for name in [n for n in dir(T.StoreTests) if n.startswith("test_")]:
    setattr(FrozenDeckyTests, name, None)  # They run in their own file.


if __name__ == "__main__":
    import unittest

    unittest.main()
