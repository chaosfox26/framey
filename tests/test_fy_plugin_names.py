"""A name of the person's own for a plugin: how it is kept, where it is shown, and where the maker's name stays."""

import json
import pathlib
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE / "fixtures/j")]

import fy_plugins
import fy_state as fs
import jharness as H

ROWS = [("clock", "Night Clock"), ("lamp", "Desk Lamp"), ("map", "Wrist Map")]


class Kept(unittest.TestCase):
    def setUp(self):
        self.state = fs.defaults()

    def name(self, pid, name, maker=""):
        fs.set_name(self.state, pid, name, maker)

    def test_a_name_is_kept_clean_and_on_one_line(self):
        for given, kept in (
            ("Bedroom", "Bedroom"),
            ("  Bed   room \n two\t", "Bed room two"),
            ("a\u202eb\u2066c\u200f\x00\x1b", "abc"),
            ("\u200dx\u200d", "x"),
            ("Größe 日本 👩‍🚀", "Größe 日本 👩‍🚀"),
            ("n" * 40, "n" * 40),
            ("Bed\u3164room\u2800", "Bed room"),
        ):
            with self.subTest(given):
                self.name("clock", given)
                self.assertEqual(self.state["modules"]["names"], {"clock": kept})

    def test_what_is_no_name_is_refused(self):
        for pid, given in (("clock", "n" * 41), ("clock", 5), ("clock", None), ("../x", "Bedroom")):
            with self.subTest(given), self.assertRaises(fs.StateError):
                self.name(pid, given)
        self.assertEqual(self.state["modules"]["names"], {})

    def test_an_empty_name_or_the_makers_own_means_the_makers(self):
        for given in ("", "  ", "\u202e", "\u3164", "\u2800\u115f\u1160\uffa0", "Night Clock"):
            with self.subTest(given):
                self.name("clock", "Bedroom")
                self.name("clock", given, "Night Clock")
                self.assertEqual(self.state["modules"]["names"], {})

    def test_damaged_ones_are_left_out_one_by_one(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "settings.json"
            bad = {
                "lamp": 5,
                "map": "a\u202eb",
                "../x": "x",
                "one": "",
                "two": "n" * 41,
                "three": " x",
            }
            path.write_text(json.dumps({"modules": {"names": {**bad, "clock": "Bedroom"}}}))
            state = fs.load(path)
            self.assertEqual(state["modules"]["names"], {"clock": "Bedroom"})
            self.assertTrue(state["repaired"])
            for damaged in (None, [], "x"):
                path.write_text(json.dumps({"modules": {"names": damaged, "hidden": ["lamp"]}}))
                self.assertEqual(fs.load(path)["modules"]["names"], {})
                self.assertEqual(fs.load(path)["modules"]["hidden"], ["lamp"])

    def test_it_stays_with_the_plugins_settings_and_goes_with_them(self):
        self.name("clock", "Bedroom")
        self.name("lamp", "Reading")
        fs.forget_module(self.state, "clock", keep=True)
        self.assertEqual(self.state["modules"]["names"], {"clock": "Bedroom", "lamp": "Reading"})
        fs.forget_module(self.state, "clock")
        self.assertEqual(self.state["modules"]["names"], {"lamp": "Reading"})

    def test_the_second_of_two_equal_names_shows_its_makers_name_beside_it(self):
        self.name("lamp", "Bedroom")
        self.name("clock", "bedroom")
        both = {"lamp": "Bedroom", "clock": "bedroom (Night Clock)"}
        self.assertEqual(fs.shown_names(ROWS, self.state), both)
        self.name("lamp", "Bedroom")  # Saved again as it was, so it stays the first.
        self.assertEqual(fs.shown_names(ROWS, self.state), both)
        self.name("clock", "Wrist Map")  # A name that a plugin has from its maker is taken too.
        self.assertEqual(fs.shown_names(ROWS, self.state)["clock"], "Wrist Map (Night Clock)")

    def test_a_plugin_that_calls_itself_what_the_person_calls_another_one_is_told_apart(self):
        self.name("clock", "Bedroom")
        for maker, said in (
            ("Bedroom", "Bedroom"),
            (" bedROOM" + "\u200b" * 90, "bedROOM"),
            ("Bedroom\u3164", "Bedroom"),
        ):
            with self.subTest(maker):
                rows = [("clock", "Night Clock"), ("other", maker), ("lamp", "Desk Lamp")]
                self.assertEqual(
                    fs.trusted_names(rows, self.state),
                    {"clock": "Night Clock (Bedroom)", "other": said + " (other)"},
                )
                self.assertEqual(
                    fs.shown_names(rows, self.state), {"clock": "Bedroom (Night Clock)"}
                )

    def test_a_plugin_that_is_not_there_takes_no_name(self):
        self.name("gone", "Bedroom")
        self.name("clock", "Bedroom")
        self.assertEqual(fs.shown_names(ROWS, self.state), {"clock": "Bedroom"})

    def test_sorting_by_name_uses_what_the_person_sees(self):
        self.name("map", "Atlas")
        self.assertEqual(fs.effective_order(ROWS, self.state), ["map", "lamp", "clock"])
        fs.set_sort(self.state, "name")
        self.assertEqual(fs.effective_order(ROWS, self.state), ["map", "lamp", "clock"])
        fs.set_order(self.state, ["clock", "map", "lamp"])
        fs.set_sort(self.state, "custom")
        self.assertEqual(fs.effective_order(ROWS, self.state), ["clock", "map", "lamp"])


class Service(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.host = self.loader.fy, self.loader.fy.host
        source = "https://github.com/example-maker/clock"
        self.loader.plugin("clock", {"name": "Night Clock", "source": source})
        self.loader.plugin("lamp", {"name": "Desk Lamp", "author": "A Maker"})

    async def rows(self):
        return {x["id"]: x for x in await self.loader.core("list")}

    async def rename(self, pid="clock", name="Bedroom"):
        reply = await self.loader.core("mod_name", {"id": pid, "name": name})
        self.assertNotIn("error", reply)
        return reply

    def meta(self, pid="clock"):
        return self.host.manifest(self.host.PLUGINS / pid)


class Shown(Service):
    async def test_the_list_has_both_names_and_the_others_stay_as_they_were(self):
        before = await self.rows()
        state = await self.loader.core("state_get")
        self.assertEqual(state["names"], {})
        reply = await self.rename()
        self.assertEqual(reply["names"], {"clock": "Bedroom"})
        self.assertEqual(reply["order"], ["clock", "lamp"])
        after = await self.rows()
        self.assertEqual(after["lamp"], before["lamp"])
        own = {
            "name": "Bedroom",
            "own_name": "Bedroom",
            "maker_name": "Night Clock",
            "maker": "example-maker",
        }
        self.assertEqual(after["clock"], {**before["clock"], **own})
        await self.rename(name="")
        self.assertEqual(await self.rows(), before)

    async def test_the_field_gets_the_name_without_what_stands_beside_it(self):
        await self.rename("clock", "Bedroom")
        await self.rename("lamp", "Bedroom")
        row = (await self.rows())["lamp"]
        self.assertEqual((row["name"], row["own_name"]), ("Bedroom (Desk Lamp)", "Bedroom"))
        self.assertEqual(row["maker"], "A Maker")

    async def test_a_plugin_cannot_say_that_the_person_named_it(self):
        self.loader.plugin("lamp", {"name": "Desk Lamp", "own_name": "x", "maker_name": "y"})
        self.assertFalse({"own_name", "maker_name"} & set((await self.rows())["lamp"]))

    async def test_only_an_installed_plugin_gets_a_name(self):
        for arg in (
            {"id": "gone", "name": "x"},
            {"id": "clock"},
            {"id": "clock", "name": "n" * 41},
            None,
        ):
            with self.subTest(arg):
                self.assertIn("error", await self.loader.core("mod_name", arg))
        self.assertEqual(self.host.settings()["modules"]["names"], {})

    async def test_the_page_comes_only_when_it_is_asked_for(self):
        self.assertNotIn("fy-home-rename.js", self.host.PANEL_JS)
        sent = []

        async def send_part(file):
            sent.append(file)

        with mock.patch.object(self.fy, "send_part", send_part, create=True):
            self.assertEqual(
                await self.loader.core("mod_name", {"id": "clock", "page": True}), {"ok": True}
            )
        self.assertEqual(sent, ["fy-home-rename.js"])

    async def test_a_removed_plugin_keeps_its_name_with_its_settings(self):
        for purge, kept in ((False, {"clock": "Bedroom"}), (True, {})):
            with self.subTest(purge=purge):
                self.loader.plugin("clock", {"name": "Night Clock"})
                await self.rename()
                self.assertIn(
                    "ok", await self.loader.core("uninstall", {"id": "clock", "purge": purge})
                )
                self.assertEqual(self.host.settings()["modules"]["names"], kept)

    async def test_the_settings_page_reads_each_plugin_once(self):
        await self.rename()
        for method, arg in (("state_get", None), ("mod_name", {"id": "clock", "name": "Kitchen"})):
            with (
                self.subTest(method),
                mock.patch.object(self.fy, "manifests", wraps=self.fy.manifests) as read,
            ):
                await self.loader.core(method, arg)
                self.assertLessEqual(read.call_count, 1 if method == "state_get" else 2)

    async def test_a_name_that_is_too_long_is_said_in_the_persons_language(self):
        reply = await self.loader.core("mod_name", {"id": "clock", "name": "n" * 41})
        words = json.loads((HERE.parent / "words/de.json").read_text())
        self.assertIn(reply["error"], words["said"])

    async def test_a_message_in_steam_the_update_and_the_crash_card_say_the_own_name(self):
        import fy_steam_error
        import fy_steam_messages
        import fy_way_out

        await self.rename()
        said = fy_steam_messages._words(self.host, "clock", {"title": "Tea"})
        self.assertEqual(said["display_name"], "Bedroom (Framey plugin)")
        self.assertEqual(fy_steam_error.name(self.host, "clock"), "Bedroom")
        self.assertEqual(fy_way_out.name(self.host, "clock"), "Bedroom")
        with mock.patch.object(self.host.upd().batch, "skip_reason", return_value="made up"):
            plan = await self.loader.core("batch_plan", {})
            done = await self.loader.core("batch_apply", {"ids": ["clock", "lamp"]})
        self.assertEqual([x["name"] for x in plan["items"]], ["Bedroom", "Desk Lamp"])
        self.assertEqual([x["name"] for x in done["results"]], ["Bedroom", "Desk Lamp"])

    async def test_without_the_settings_everything_has_its_makers_name(self):
        await self.rename()
        with mock.patch.dict(self.fy.MODS, {"fy_state": None}):
            self.assertEqual(fy_plugins.shown_name(self.host, self.meta()), "Night Clock")
            self.assertEqual(fy_plugins.trusted_name(self.host, self.meta()), "Night Clock")


class MakersNameStays(Service):
    """What leaves the headset, the logs, the plugin itself, and every question about trust."""

    BOTH = "Night Clock (Bedroom)"

    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.rename()

    async def test_a_question_about_trust_begins_with_it(self):
        import fy_file_install
        import fy_rooms

        self.assertEqual(fy_plugins.trusted_name(self.host, self.meta()), self.BOTH)
        self.assertEqual(fy_plugins.trusted_name(self.host, self.meta("lamp")), "Desk Lamp")
        self.loader.plugin("other", {"name": "Bedroom"})
        self.assertEqual(fy_plugins.trusted_name(self.host, self.meta("other")), "Bedroom (other)")
        trusted = {"clock": self.BOTH, "other": "Bedroom (other)"}
        self.assertEqual((await self.loader.core("state_get"))["trusted"], trusted)
        asked = []

        async def look(host, pid, name, kind):
            asked.append(name)

        with (
            mock.patch.object(fy_rooms, "_kind_of", return_value="framey"),
            mock.patch.object(fy_rooms, "_kind", return_value=object()),
            mock.patch.object(fy_rooms, "ready", return_value=True),
            mock.patch.object(fy_rooms, "_look", look),
        ):
            await fy_rooms.question(self.host, self.meta())
        self.assertEqual(asked, [self.BOTH])
        other = {"name": "Steam Helper", "author": "Somebody else"}
        self.assertEqual(
            fy_file_install._replaces(self.host, self.meta(), other, "clock"),
            self.BOTH + " by example-maker",
        )
        same = {"name": "night clock", "author": "example-maker"}
        self.assertEqual(fy_file_install._replaces(self.host, self.meta(), same, "clock"), "")

    async def test_steams_windows_and_devices_at_home_ask_with_it(self):
        import fy_decky_runtime

        asked = []

        class Rooms:
            async def scripts_answer(self, host, pid, name, answer):
                asked.append(name)
                return {"ok": True}

        use = self.host.use
        with (
            mock.patch.object(
                self.fy, "use", lambda name: Rooms() if name == "fy_rooms" else use(name)
            ),
            mock.patch.object(self.fy, "decky_managed", lambda meta: True, create=True),
        ):
            await fy_decky_runtime._scripts(self.host, {"id": "clock"})
        self.assertEqual(asked, [self.BOTH])
        self.loader.plugin(
            "clock", {"name": "Night Clock", "api": 1, "home": {"lamp": {"label": "your lamp"}}}
        )
        ask = await self.loader.core("home_ask", {"id": "clock", "key": "lamp"})
        self.assertEqual(ask["plugin"], self.BOTH)

    async def test_the_plugin_the_store_and_the_log_know_only_it(self):
        from fy_frontend import plugin_args

        self.assertEqual(self.meta()["name"], "Night Clock")
        self.assertNotIn("Bedroom", json.dumps(plugin_args(self.host, self.meta())))
        self.assertNotIn("Bedroom", json.dumps(await self.loader.core("diag"), default=str))
        self.assertNotIn("Bedroom", "\n".join(map(str, self.fy.TAIL)))
        self.assertNotIn("Bedroom", json.dumps(await self.loader.core("store")))

    async def test_no_report_no_copied_log_and_no_address_has_the_own_name(self):
        """The service's part. What the window sends for a problem report is in tests/browser/home-rename.spec.mjs."""
        opened = []

        async def browse(_, url):
            opened.append(urllib.parse.unquote_plus(url))
            return "steam"

        source = {"repository": "https://github.com/example/clock", "commit": "0" * 40, "path": ""}
        for pid in ("clock", "lamp"):
            receipt = {"v": 1, "id": pid, "source": source}
            (self.loader.plugins / pid / ".catalog.json").write_text(json.dumps(receipt))
        await self.rename("lamp", "Kitchen corner")
        self.fy.use("fy_report").browse = browse
        await self.loader.core(
            "fail", {"id": "clock", "what": "render", "msg": "TypeError: made up"}
        )
        folder = self.fy.dirs("clock").logs
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "plugin.log").write_text("Error: made up\n")
        out = {"list": await self.loader.core("log_list")}
        for pid in ("clock", "lamp", ""):
            out["log " + pid] = await self.loader.core("log_read", {"id": pid})
        for pid in ("clock", "lamp"):
            asked = {"tried": pid, "went": "partly", "line": "", "names": True, "mistakes": True}
            made = out["report " + pid] = await self.loader.core("report_draft", asked)
            self.assertIn("Plugin and version", made["text"])
            out["opened " + pid] = await self.loader.core(
                "report_open", {"tried": pid, "made": made["made"]}
            )
        self.assertEqual(len(opened), 2)
        self.assertIn(
            "Desk Lamp", out["report clock"]["text"], "the others are named by their makers' names"
        )
        for where, value in {**out, "addresses": opened}.items():
            for own in ("Bedroom", "Kitchen corner"):
                with self.subTest(where, own=own):
                    self.assertNotIn(own, json.dumps(value, default=str))


if __name__ == "__main__":
    unittest.main()
