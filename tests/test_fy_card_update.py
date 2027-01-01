"""The card about an error in Steam can also mend the plugin it names, by that plugin's ordinary update."""

import asyncio
import base64
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_language
import jharness as H
from test_fy_card_in_use import cards
from test_fy_steam_error import Case

OLD, NEW, NEXT = "a" * 40, "b" * 40, "c" * 40
PRINT, OTHER = "d" * 64, "e" * 64


class UpdateCase(Case):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.loader.prefs(autocheck=True)
        for pid in ("clock", "lamp"):
            folder = self.loader.plugins / pid
            (folder / ".source").write_text("https://github.com/made-up/" + pid)
            (folder / ".version").write_text(OLD)

    def published(self, version="2.0.0", sha=NEW, pid="clock", files=None, **manifest):
        """Its maker has put this version on GitHub."""
        meta = json.dumps({"id": pid, "name": pid.title(), "version": version, **manifest})
        net, inside = self.loader.net, {"plugin.json": meta, "main.js": "2", **(files or {})}
        net.commit("made-up", pid, "HEAD", sha)
        content = base64.b64encode(meta.encode()).decode()
        net.json("made-up/%s/contents/plugin.json?ref=%s" % (pid, sha), {"content": content})
        net.archive("made-up", pid, sha, H.mkzip(inside, top=pid + "-" + sha))

    def found_earlier(self, sha=NEW, pid="clock"):
        """The daily look has seen it."""
        self.fy.upd().record.mark(pid, sha[:7], "update")

    def offer(self):
        return self.card().get("steam", {}).get("update")

    async def offered(self, version="2.0.0"):
        await self.error("clock")
        self.assertTrue(await H.settle(lambda: self.offer() == version), self.card())

    async def done(self):
        """Pressed, and it is over. The part in between can be very short here."""
        told = len(cards(self.main))
        self.press(self.main, "suspect_update")

        def busy():
            return [bool(c.get("steam", {}).get("busy")) for c in cards(self.main)[told:]]

        self.assertTrue(await H.settle(lambda: True in busy() and not busy()[-1]), self.card())
        return self.card()["problem"]

    def version(self, pid="clock"):
        return json.loads((self.loader.plugins / pid / "plugin.json").read_text())["version"]

    async def look_is_over(self):
        """The look for a newer version has failed. Until then it would see whatever a test publishes next."""
        said = "no newer version could be looked for"
        self.assertTrue(await H.settle(lambda: said in self.loader.errors.getvalue()))

    async def quiet_for_a_moment(self):
        """Long enough for a look for updates to have come to its end."""
        await asyncio.sleep(0.3)


class OfferTests(UpdateCase):
    async def test_one_that_is_known_is_offered_at_once_without_a_network(self):
        self.found_earlier()
        with mock.patch.object(self.loader.net, "routes", {}):
            await self.error("clock")
            offered = [
                c["steam"].get("update") for c in map(self.whole, self.told()) if "steam" in c
            ]
            self.assertTrue(await H.settle(lambda: self.offer() == ""), "its number is not known")
            await self.look_is_over()
        self.assertIn(offered[0], (None, ""), "the card itself waits for nothing")
        self.assertEqual(self.offer(), "", "without a network it stays")

    def told(self):
        return [text for text in self.main.exprs() if "Framey needs a repair" in text]

    @staticmethod
    def whole(text):
        return json.loads(text.rsplit("})(", 1)[-1][:-1])

    async def test_the_number_of_a_known_one_is_added(self):
        self.published()
        self.found_earlier()
        await self.offered("2.0.0")

    async def test_one_that_is_not_known_comes_later_and_holds_nothing_up(self):
        self.published()
        await self.error("clock")
        first = next(c for c in map(self.whole, self.told()) if "steam" in c)
        self.assertNotIn("update", first["steam"])
        self.assertTrue(await H.settle(lambda: self.offer() == "2.0.0"), self.card())

    async def test_without_a_network_or_anything_newer_the_card_is_as_before(self):
        for case in ("no network", "the same", "older"):
            with self.subTest(case):
                await self.asyncSetUp()
                if case != "no network":
                    self.published(
                        "0.9.0" if case == "older" else "1.0.0", NEW if case == "older" else OLD
                    )
                await self.error("clock")
                await self.quiet_for_a_moment()
                self.assertTrue(self.shows())
                self.assertIsNone(self.offer())

    async def test_it_looks_once_while_errors_come_and_go(self):
        self.published()
        await self.offered()
        asked = len(self.loader.net.calls)
        for _ in range(3):
            self.main.box = False
            await self.look()
            self.main.box = True
            await self.look(2)
        await self.quiet_for_a_moment()
        self.assertEqual(self.offer(), "2.0.0")
        self.assertEqual(len(self.loader.net.calls), asked)

    async def test_whoever_turned_the_daily_look_off_is_not_looked_up(self):
        self.loader.prefs(autocheck=False)
        self.published()
        self.loader.net.calls.clear()
        await self.error("clock")
        await self.quiet_for_a_moment()
        self.assertEqual((self.offer(), self.loader.net.calls), (None, []))

    async def test_nobody_is_named_so_nothing_is_updated(self):
        self.published()
        self.found_earlier()
        await self.error("clock", "lamp")
        await self.quiet_for_a_moment()
        self.assertIsNone(self.offer())
        self.press(self.main, "suspect_update")
        await self.quiet_for_a_moment()
        self.assertEqual((self.off(), self.version()), ([], "1.0.0"))

    async def test_what_the_ordinary_update_would_leave_alone_is_not_offered(self):
        folder = self.loader.plugins / "clock"

        def frozen():
            s = self.fy.settings()
            s["modules"]["frozen"]["clock"] = {"at": 1, "version": "1.0.0"}
            self.fy.save(s)

        for name, change in {
            "frozen": frozen,
            "a git checkout": lambda: (folder / ".git").mkdir(),
            "administrator rights": lambda: self.loader.plugin(
                "clock", {"name": "Clock", "backend": {"administrator": "root"}}, backend="1"
            ),
            "for another Framey": lambda: self.published(framey={"min": "99.0.0"}),
        }.items():
            with self.subTest(name):
                await self.asyncSetUp()
                folder = self.loader.plugins / "clock"
                self.published()
                self.found_earlier()
                change()
                await self.error("clock")
                await self.quiet_for_a_moment()
                self.assertTrue(self.shows())
                self.assertIsNone(self.offer())

    async def test_a_missing_or_faulty_part_leaves_the_card_as_it_was(self):
        for name in ("fy_card_update", "fy_updates", "fy_update_news", "faulty"):
            with self.subTest(name):
                await self.asyncSetUp()
                self.published()
                if name == "faulty":
                    part = self.fy.use("fy_card_update")
                    for work in ("broke", "known", "find"):
                        broken = mock.patch.object(part, work, side_effect=RuntimeError("made-up"))
                        broken.start()
                        self.addCleanup(broken.stop)
                else:
                    self.fy.MODS[name] = None
                await self.error("clock")
                self.assertTrue(self.shows())
                await self.pressed("suspect_off")
                self.assertEqual(self.card()["problem"], "Clock is off now.")


class PressTests(UpdateCase):
    async def test_off_at_once_then_updated_then_on_again(self):
        self.published()
        await self.offered()
        archive, seen = self.fy.archive, []

        def watched(*args, **more):
            seen.append((self.off(), self.main.refreshed, self.main.box))
            return archive(*args, **more)

        self.fy.archive = watched
        said = await self.done()
        self.assertEqual(
            seen, [(["clock"], 1, False)], "off, and Steam's page is back, before the download"
        )
        self.assertEqual((self.version(), self.off()), ("2.0.0", []))
        self.assertEqual(said, "Clock was updated to 2.0.0 and is on again.")
        steam = self.card()["steam"]
        self.assertEqual(
            (steam["done"], steam["over"], steam["title"]),
            ("updated", True, "Steam's error is gone"),
        )
        self.assertNotIn("update", steam)

    async def test_while_it_runs_the_card_says_so_and_hears_no_other_button(self):
        self.published()
        await self.offered()
        go, core = asyncio.Event(), self.fy.core

        async def waits(method, arg=None):
            if method == "update":
                await go.wait()
            return await core(method, arg)

        self.fy.core = waits
        self.press(self.main, "suspect_update")
        self.assertTrue(await H.settle(lambda: self.card().get("steam", {}).get("busy")))
        self.assertEqual(self.card()["steam"]["title"], "Updating Clock")
        self.assertEqual(
            self.card()["problem"], "Clock is off meanwhile. This card says when it is done."
        )
        for button in ("suspect_remove", "suspect_update", "steam_again"):
            self.press(self.main, button)
        await asyncio.sleep(0.1)
        self.assertTrue((self.loader.plugins / "clock").exists())
        self.press(self.main, "card_later")
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
        self.part.loaded_again(self.fy, "main")
        go.set()
        self.assertTrue(
            await H.settle(self.shows), "hidden and after a new page, the end is still said"
        )
        self.assertIn("is on again", self.card()["problem"])

    async def test_a_page_that_loads_anew_right_after_the_press_still_hears_how_it_ended(self):
        self.published()
        await self.offered()
        ask = self.part.ask

        async def reloads(host, page, script):
            self.part.loaded_again(host, page)
            return await ask(host, page, script)

        with mock.patch.object(self.part, "ask", new=reloads):
            self.assertIn("is on again", await self.done())

    async def test_when_it_fails_the_plugin_stays_off_and_one_can_try_again(self):
        self.published()
        await self.offered()
        address = "https://github.com/made-up/clock/archive/%s.zip" % NEW
        package = self.loader.net.routes.pop(address)
        said = await self.done()
        self.assertTrue(
            said.startswith("Clock stays off, because it could not be updated: GitHub could"), said
        )
        self.assertEqual((self.version(), self.off()), ("1.0.0", ["clock"]))
        self.assertEqual((self.card()["steam"]["done"], self.offer()), ("off", "2.0.0"))
        self.loader.net.routes[address] = package
        self.assertIn("is on again", await self.done())
        self.assertEqual((self.version(), self.off()), ("2.0.0", []))

    async def test_when_nothing_newer_came_after_all_it_stays_off(self):
        self.found_earlier()
        await self.error("clock")
        await self.look_is_over()
        self.assertEqual(self.offer(), "")
        self.loader.net.commit("made-up", "clock", "HEAD", OLD)
        self.assertIn("There is no newer version after all.", await self.done())
        self.assertEqual((self.off(), self.offer()), (["clock"], None))

    async def test_a_new_version_whose_program_does_not_start_stays_off(self):
        self.published()
        await self.offered()
        with mock.patch.object(
            self.fy, "backend_check", mock.AsyncMock(side_effect=["", "made-up"])
        ):
            said = await self.done()
        self.assertEqual(said, "Clock stays off, because its new version does not start.")
        self.assertEqual((self.off(), self.offer()), (["clock"], None))

    async def test_a_question_about_the_new_version_is_left_to_the_person(self):
        self.published()
        await self.offered()
        core = self.fy.core

        async def asks(method, arg=None):
            if method == "enable":
                return {"error": "Made up. Turn it on there.", "ask": {"id": "clock"}}
            return await core(method, arg)

        self.fy.core = asks
        self.assertEqual(
            await self.done(), "Clock was updated and stays off for now: Made up. Turn it on there."
        )
        self.assertEqual((self.off(), self.version()), (["clock"], "2.0.0"))

    async def test_when_steam_s_error_stays_the_card_says_so_and_nobody_is_blamed_again(self):
        self.published()
        await self.offered()
        self.main.heals = False
        said = await self.done()
        self.assertEqual(
            said, "Clock was updated to 2.0.0 and is on again. The error is still there."
        )
        self.assertEqual((self.main.refreshed, self.card()["steam"]["over"]), (2, False))
        await self.puts_code("clock")
        await self.look(4)
        self.assertEqual(self.card()["problem"], said)
        self.main.box = False
        await self.look()
        self.assertEqual(self.card(), {"close": 1})

    async def test_when_the_error_goes_after_the_update_nobody_is_said_to_be_removed(self):
        self.published()
        await self.offered()
        self.main.heals = False
        await self.done()
        self.main.heals = True
        self.press(self.main, "steam_again")
        self.assertTrue(await H.settle(lambda: self.card()["steam"]["over"]), self.card())
        self.assertEqual(self.card()["problem"], "Clock was updated.")
        self.assertEqual((self.off(), self.version()), ([], "2.0.0"))

    async def test_one_that_was_removed_meanwhile_leaves_no_card(self):
        self.published()
        await self.offered()
        core = self.fy.core

        async def gone(method, arg=None):
            if method == "update":
                await core("uninstall", "clock")
            return await core(method, arg)

        self.fy.core = gone
        self.press(self.main, "suspect_update")
        self.assertTrue(await H.settle(lambda: not (self.loader.plugins / "clock").exists()))
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}), self.card())

    async def test_it_waits_while_another_check_runs(self):
        self.published()
        await self.offered()
        core, busy = self.fy.core, [self.fy.BUSY]

        async def first_busy(method, arg=None):
            return busy.pop() if method == "update" and busy else await core(method, arg)

        self.fy.core = first_busy
        self.assertIn("is on again", await self.done())

    async def test_turning_it_off_first_still_leaves_the_update(self):
        self.published()
        await self.offered()
        await self.pressed("suspect_off")
        self.assertEqual(self.offer(), "2.0.0")
        self.assertIn("is on again", await self.done())


class NoCircleTests(UpdateCase):
    async def breaks_again(self):
        """The new version has broken Steam as well, and somebody has gone back to the old one."""
        self.published()
        await self.offered()
        await self.done()
        await self.error("clock")
        await self.quiet_for_a_moment()
        self.assertIn("Only Clock", self.card()["problem"])
        self.assertIsNone(self.offer(), "the newest one is the one that broke it")
        self.main.box = False
        await self.look()
        self.fy.restore(self.loader.plugins / "clock")
        self.assertEqual(self.version(), "1.0.0")
        self.found_earlier()

    async def test_a_version_that_broke_steam_is_never_offered_again(self):
        await self.breaks_again()
        for restarted in (False, True):
            with self.subTest(restarted=restarted):
                if restarted:
                    self.fy.STEAM_ERROR = None
                    await self.look()
                self.main.box = False
                await self.look()
                await self.error("clock")
                await self.quiet_for_a_moment()
                self.assertTrue(self.shows())
                self.assertIsNone(self.offer())

    async def test_but_the_one_after_it_is(self):
        await self.breaks_again()
        self.published("2.0.1", NEXT)
        self.clock += 3600
        await self.offered("2.0.1")

    async def test_a_damaged_note_is_as_good_as_none(self):
        part = self.fy.use("fy_card_update")
        for text in ("{", "[1]", '{"clock": 1}', '{"clock": [1]}', '{"../x": ["bbbbbbb"]}'):
            with self.subTest(text):
                (self.fy.CONF.parent / part.FILE).write_text(text)
                self.assertEqual(part.broken(self.fy), {})


class StoreTests(UpdateCase):
    """Plugins of the Stores are updated by the Stores, with the questions they have."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.sent, self.asked, self.answers = [], [], {}
        catalog = self.fy.use("fy_catalog")

        def answer(name):
            async def call(host, arg):
                self.sent.append(name)
                self.asked.append(arg)
                return self.answers.get(name) or {"ok": arg["id"], "version": "2.0.0", "job": 1}

            return call

        names = ("catalog_details", "catalog_install", "catalog_import")
        patched = mock.patch.dict(catalog.METHODS, {name: answer(name) for name in names})

        async def offered(host, where, ids, refresh=True):
            self.sent.append(where)
            return {pid: self.answers["catalog_details"]["entry"] for pid in ids}

        for one in (patched, mock.patch.object(catalog, "offered", offered)):
            one.start()
            self.addCleanup(one.stop)
        (self.loader.plugins / "clock" / ".source").unlink()
        # As with Decky support turned on.
        allows = mock.patch.object(self.fy.use("fy_access"), "runtime_allows", return_value=True)
        allows.start()
        self.addCleanup(allows.stop)

    def came_from(self, receipt, **entry):
        (self.loader.plugins / "clock" / ".catalog.json").write_text(
            json.dumps({"v": 1, "id": "clock", **receipt})
        )
        version = {"name": "2.0.0", "identity": PRINT, "hash": OTHER, "inspectable": True}
        self.answers["catalog_details"] = {
            "entry": {
                "id": "clock",
                "version": "2.0.0",
                "identity": OTHER,
                "hash": OTHER,
                "source": {"commit": NEW},
                "author": "Someone",
                "update_available": True,
                "eligible": True,
                "reason": "",
                "versions": [version],
                **entry,
            }
        }

    def from_framey_s(self, **entry):
        source = {
            "repository": "https://github.com/made-up/plugins",
            "commit": OLD,
            "path": "clock",
        }
        self.came_from({"source": source}, **entry)

    def from_decky_s(self, author="Someone", **entry):
        receipt = {
            "format": "decky",
            "source": {"id": "decky_stable"},
            "hash": PRINT,
            "author": author,
        }
        (self.loader.plugins / "clock" / ".version").unlink()
        self.came_from(receipt, **entry)

    async def test_each_by_its_own_store(self):
        for way, method in (
            (self.from_framey_s, "catalog_install"),
            (self.from_decky_s, "catalog_import"),
        ):
            with self.subTest(method):
                await self.asyncSetUp()
                getattr(self, way.__name__)()
                await self.offered()
                self.assertEqual(await self.done(), "Clock was updated to 2.0.0 and is on again.")
                self.assertEqual(self.sent.count(method), 1)
                self.assertEqual(self.off(), [])

    async def test_only_the_list_that_it_came_from_is_asked(self):
        own = {"source": "custom", "url": "https://example.com/plugins.json"}
        for where in ({"source": "testing"}, own):
            with self.subTest(where=where):
                await self.asyncSetUp()
                self.from_framey_s()
                receipt = self.loader.plugins / "clock" / ".catalog.json"
                receipt.write_text(json.dumps({**json.loads(receipt.read_text()), "list": where}))
                await self.offered()
                await self.done()
                self.assertGreater(len(self.asked), 2)
                for arg in self.asked:
                    self.assertEqual({**arg, **where}, arg)

    async def test_another_maker_is_not_accepted_by_a_press_on_the_card(self):
        self.from_decky_s(author="Somebody Else")
        await self.offered()
        said = await self.done()
        self.assertEqual(
            said,
            "Clock stays off. Look at its new version in the Store first: "
            "Its maker is now Someone. It was Somebody Else.",
        )
        self.assertNotIn("catalog_import", self.sent)
        self.assertEqual((self.off(), self.offer()), (["clock"], None))

    async def test_what_the_store_does_not_let_in_is_not_offered(self):
        self.from_framey_s(eligible=False, reason="Made up.")
        await self.error("clock")
        await self.quiet_for_a_moment()
        self.assertIsNone(self.offer())

    async def test_the_version_that_broke_it_is_known_by_its_store_s_mark(self):
        for way in ("from_framey_s", "from_decky_s"):
            with self.subTest(way):
                await self.asyncSetUp()
                getattr(self, way)()
                part = self.fy.use("fy_card_update")
                part.broke(self.fy, "clock")
                self.assertEqual(
                    part.broken(self.fy),
                    {"clock": [(OLD if way == "from_framey_s" else PRINT)[:7]]},
                )


class LanguageTests(unittest.TestCase):
    def test_all_that_the_card_says_is_german_too(self):
        import fy_calls as calls
        import fy_card_update as part
        import fy_steam_error as card
        import fy_update_words as words

        texts = {
            part.ON % "Clock": "Clock ist aktualisiert und wieder an.",
            part.ON_AT % ("Clock", "2.0.0"): "Clock ist auf 2.0.0 aktualisiert und wieder an.",
            part.ON_AT % ("Clock", "2.0.0")
            + " "
            + card.STILL: "Clock ist auf 2.0.0 aktualisiert und wieder an. Der Fehler ist noch da.",
            part.NOT_UPDATED
            % (
                "Clock",
                part.NOT_NEWER,
            ): "Clock bleibt aus, weil es nicht aktualisiert werden konnte: "
            "Es gibt doch keine neuere Version.",
            part.NOT_STARTED % "Clock": "Clock bleibt aus, weil seine neue Version nicht startet.",
            part.ON_AT % ("Clock", "2.0.0")
            + " "
            + card.AGAIN: "Clock ist auf 2.0.0 aktualisiert und wieder an. Steam zeigt wieder einen Fehler.",
            card.IS_OFF % "Clock": "Clock ist aus",
            part.CUT_OFF
            + card.WHAT_NOW: "Es wurde wegen eines Fehlers in Steam ausgeschaltet, und Framey endete, "
            "bevor seine Aktualisierung fertig war. Auf der Seite Plugins kannst du es aktualisieren, "
            "einschalten oder entfernen.",
            part.WAS_OFF
            + card.WHAT_NOW: "Es wurde wegen eines Fehlers in Steam ausgeschaltet. Auf der Seite Plugins kannst du es "
            "aktualisieren, einschalten oder entfernen.",
            part.NOT_STARTED % "Clock"
            + card.WHAT_NOW: "Clock bleibt aus, weil seine neue Version nicht startet. "
            "Auf der Seite Plugins kannst du es aktualisieren, einschalten oder entfernen.",
            part.BY_HAND
            % "Clock": "Clock bleibt aus, weil es inzwischen in Framey ausgeschaltet wurde.",
            "That did not finish: "
            + part.TOO_MANY: "Das wurde nicht fertig: Öffne zuerst Framey. Dort steht etwas über andere Plugins, die aus sind.",
            calls.SOMEBODY: "Es wurde inzwischen in Framey ein- oder ausgeschaltet, und das gilt.",
            card.UPDATING % "Clock": "Clock wird aktualisiert",
            card.MEANWHILE
            % "Clock": "Clock ist solange aus. Diese Karte sagt, wenn es fertig ist.",
            card.UNFINISHED
            % "Clock": "Clock bleibt aus, weil seine Aktualisierung nicht fertig wurde.",
        }
        reasons = [
            words.OFFLINE,
            words.FROZEN,
            words.RATE_LIMIT,
            "Its maker is now Someone. It was Somebody Else.",
        ]
        mixed = [
            text % ("Clock", why)
            for text in (part.NOT_UPDATED, part.IS_ON, part.READ_FIRST, part.ASKS, part.NOT_ON)
            for why in reasons
        ]
        host = types.SimpleNamespace(ROOT=HERE.parent, pref=lambda key, default: "de", log=print)
        said = fy_language.said(host, [*texts, *mixed])
        self.assertEqual({text: said.get(text) for text in texts}, texts)
        for text in mixed:
            with self.subTest(text):
                self.assertNotRegex(
                    said.get(text, text), "stays|updated|is on|This|Framey could|limiting|maker"
                )


if __name__ == "__main__":
    unittest.main()
