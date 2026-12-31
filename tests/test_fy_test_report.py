"""A report about how a plugin did: the form of the guide, filled in, and nothing about the person in it."""

import json
import pathlib
import re
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE / "fixtures" / "j"), str(ROOT)]

import jharness as H

COMMIT, PACKAGE = "0123456789abcdef0123456789abcdef01234567", "ab" * 32
LIST = "https://github.com/chaosfox26/framey/issues/new?"


def the_form():
    """The labels of the test report in the guide, found the way a reader finds it: over the link in get-listed.md."""
    guide = ROOT / "docs/get-listed.md"
    link = re.search(r"\]\(([\w-]+\.md)#a-test-report\)", guide.read_text())
    page = (guide.parent / link[1]).read_text().split("\n## A test report\n")[1]
    return re.findall(r"(?m)^> \*\*(.+?):\*\*", page)


def filled_in():
    """The labels that get-listed.md says Framey adds."""
    part = (ROOT / "docs/get-listed.md").read_text().split("\n### Let Framey write it\n")[1]
    return re.findall(r"(?m)^- \*\*(.+?):\*\*", part.split("\n#")[0])


class ReportCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.loader.plugin("my-lamp", {"name": "My lamp"})
        self.opened = []

        async def browse(_, url):
            self.opened.append(url)
            return "steam"

        self.fy.use("fy_report").browse = browse
        versions = mock.patch.object(
            self.fy.use("fy_platform"), "versions", return_value={"steamos": "3.9.1"}
        )
        versions.start()
        self.addCleanup(versions.stop)

    def receipt(self, value, pid="my-lamp"):
        value = {"v": 1, "id": pid, **value}
        (self.loader.plugins / pid / ".catalog.json").write_text(json.dumps(value))

    def from_store(self, **more):
        source = {"repository": "https://github.com/example/my-lamp", "commit": COMMIT, "path": ""}
        self.receipt({"source": source, **more})

    def from_link(self, address, pid="my-lamp"):
        (self.loader.plugins / pid / ".source").write_text(address)

    def log(self, *lines, pid="my-lamp"):
        folder = self.fy.host.dirs(pid).logs
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "plugin.log").write_text("".join(line + "\n" for line in lines))

    async def made(self, went="works", **more):
        reply = await self.loader.core("report_draft", {"tried": "my-lamp", "went": went, **more})
        self.assertNotIn("error", reply)
        return reply

    async def text(self, *args, **more):
        return (await self.made(*args, **more))["text"]

    async def about(self):
        return await self.loader.core("report_draft", {"tried": "my-lamp"})


class FormTests(ReportCase):
    async def test_it_has_the_lines_of_the_guide_in_their_order(self):
        self.log("2027-02-02T10:00:00Z ERROR OSError: made up")
        self.assertEqual(len(the_form()), 5)
        self.assertEqual(len(filled_in()), 6)
        with mock.patch.object(
            self.fy.use("fy_admin_window"), "card", return_value={"right": "backend", "on": True}
        ):
            text = await self.text("partly", line="After sleep, the first press does nothing.")
        labels = re.findall(r"(?m)^(?:- )?\*\*(.+?):\*\*", text)
        self.assertEqual(labels, the_form() + filled_in())

    async def test_what_framey_knows_is_there(self):
        day = self.fy.use("fy_test_report").datetime.date(2027, 2, 2)
        with mock.patch.object(self.fy.use("fy_test_report"), "today", return_value=day):
            text = await self.text(line="On and off.")
        self.assertIn("**Plugin and version:** My lamp 1.0.0\n", text)
        self.assertIn("**Framey and SteamOS:** %s, 3.9.1\n" % self.fy.VERSION, text)
        self.assertIn("**Day:** 2 February 2027\n", text)
        self.assertIn("**In my words:** On and off.\n", text)

    async def test_each_answer_says_something_else_and_is_one_the_list_knows(self):
        part = self.fy.use("fy_test_report")
        self.assertEqual(list(part.WENT), list(self.fy.use("fy_catalog_notes").RESULTS))
        self.assertEqual(len({await self.text(went) for went in part.WENT}), 3)
        self.assertNotIn("In my words", await self.text())

    async def test_an_answer_nobody_can_give_makes_no_report(self):
        for arg in ({"tried": "my-lamp", "went": "super"}, {"tried": "gone", "went": "works"}):
            reply = await self.loader.core("report_draft", arg)
            self.assertTrue(reply["error"])
            self.assertNotIn("text", reply)
        for pid in ("../my-lamp", None, 5, ["my-lamp"]):
            self.assertTrue((await self.loader.core("report_draft", {"tried": pid}))["error"])


class SourceTests(ReportCase):
    async def test_from_the_store_it_goes_to_the_list_with_the_exact_commit(self):
        self.from_store()
        self.assertEqual(
            (await self.about())["to"], {"kind": "list", "where": "github.com/chaosfox26/framey"}
        )
        self.assertIn(
            "Framey's Store, github.com/example/my-lamp, commit " + COMMIT, await self.text()
        )

    async def test_from_a_link_it_goes_to_its_maker(self):
        self.from_link("https://github.com/example/my-lamp/tree/main")
        (self.loader.plugins / "my-lamp" / ".version").write_text(COMMIT)
        self.assertEqual(
            (await self.about())["to"], {"kind": "maker", "where": "github.com/example/my-lamp"}
        )
        self.assertIn("github.com/example/my-lamp, commit " + COMMIT, await self.text())

    async def test_from_somebodys_own_list_it_goes_to_the_maker_and_does_not_name_the_list(self):
        self.from_store()
        receipts = self.fy.use("fy_receipts")
        own = {"source": "custom", "url": "https://lists.example/private.json"}
        found = {**receipts.read_receipt(self.loader.plugins / "my-lamp"), "list": own}
        with mock.patch.object(receipts, "read_receipt", return_value=found):
            self.assertEqual((await self.about())["to"]["kind"], "maker")
            text = await self.text()
        self.assertIn("another list", text)
        self.assertNotIn("lists.example", text)

    async def test_from_deckys_store_it_names_the_exact_package(self):
        self.receipt({"format": "decky", "source": {"id": "decky_stable"}, "hash": PACKAGE})
        self.assertEqual((await self.about())["to"]["kind"], "list")
        text = await self.text()
        self.assertIn("Decky Store, package " + PACKAGE, text)
        self.assertRegex(text, r"\*\*Decky support:\*\* [a-z ,]*this plugin uses it")

    async def test_from_another_decky_list_there_is_no_page_to_open(self):
        self.receipt({"format": "decky", "source": {"id": "decky_custom"}, "hash": PACKAGE})
        self.assertEqual((await self.about())["to"], {"kind": "none", "where": ""})
        self.assertIn("another Decky list", await self.text())

    async def nobody(self):
        """No page is named or opened for it."""
        self.assertEqual((await self.about())["to"], {"kind": "none", "where": ""})
        reply = await self.made()
        self.assertFalse(reply["opens"])
        await self.loader.core("report_open", {"tried": "my-lamp", "made": reply["made"]})
        self.assertEqual(self.opened, [])

    async def test_no_report_goes_to_deckys_makers_whatever_a_plugin_says(self):
        for address in (
            "https://github.com/SteamDeckHomebrew/decky-loader",
            "https://github.com/steamdeckhomebrew/decky-loader.git",
            "https://GitHub.com/STEAMDECKHOMEBREW/some-plugin/tree/main",
            "https://github.com/%53teamDeckHomebrew/decky-loader",
        ):
            with self.subTest(address):
                self.from_link(address)
                await self.nobody()
                self.from_link("")
                self.loader.plugin("my-lamp", {"name": "My lamp", "source": address})
                await self.nobody()

    async def test_nor_from_somebodys_own_list(self):
        source = {"repository": "https://github.com/SteamDeckHomebrew/x", "commit": COMMIT}
        found = {"source": source, "list": {"source": "custom"}}
        with mock.patch.object(self.fy.use("fy_receipts"), "read_receipt", return_value=found):
            await self.nobody()

    async def test_of_a_file_it_is_only_there_to_copy(self):
        self.assertEqual((await self.about())["to"], {"kind": "none", "where": ""})
        reply = await self.made()
        self.assertFalse(reply["opens"])
        reply = await self.loader.core("report_open", {"tried": "my-lamp", "made": reply["made"]})
        self.assertTrue(reply["error"])
        self.assertEqual(self.opened, [])


class OpenTests(ReportCase):
    async def test_what_was_read_is_what_opens(self):
        self.from_store()
        reply = await self.made("fails", line="It stays dark.")
        self.assertEqual(self.opened, [], "making it opens nothing")
        self.log("2027-02-02T10:00:00Z ERROR came later")
        done = await self.loader.core("report_open", {"tried": "my-lamp", "made": reply["made"]})
        self.assertNotIn("error", done)
        self.assertTrue(self.opened[0].startswith(LIST))
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.opened[0]).query)
        self.assertEqual(query["body"], [reply["text"]])
        self.assertEqual(query["title"], ["Test report: My lamp 1.0.0 does not work"])

    async def test_an_older_one_does_not_open(self):
        self.from_store()
        old = await self.made()
        await self.made("fails")
        for made in (old["made"], None, True):
            reply = await self.loader.core("report_open", {"tried": "my-lamp", "made": made})
            self.assertTrue(reply["error"])
        self.assertEqual(self.opened, [])

    async def test_a_page_that_did_not_open_is_said(self):
        async def browse(*_):
            return "no_browser"

        self.from_store()
        self.fy.use("fy_report").browse = browse
        made = (await self.made())["made"]
        reply = await self.loader.core("report_open", {"tried": "my-lamp", "made": made})
        self.assertEqual(reply["code"], "no_browser")
        self.assertTrue(reply["error"])

    async def test_one_too_long_for_a_link_can_be_copied(self):
        self.from_store()
        for i in range(60):
            self.loader.plugin("p%d" % i, {"name": "\u00e4" * 60 + str(i)})
            self.from_link("https://github.com/example/p%d" % i, "p%d" % i)
        reply = await self.made(names=True)
        self.assertFalse(reply["opens"])
        self.assertIn("Other plugins that are on:** 60", reply["text"])

    async def test_without_its_part_the_others_go_on(self):
        self.fy.use("fy_test_report")
        with mock.patch.dict(self.fy.MODS, {"fy_test_report": None}):
            self.assertTrue((await self.about())["error"])
            self.assertIn("body", await self.loader.core("report_draft", {"error": "x"}))

    async def test_the_page_comes_only_when_it_is_asked_for(self):
        sent = []

        async def send_part(file):
            sent.append(file)

        with mock.patch.object(self.fy, "send_part", send_part):
            await self.made()
            self.assertEqual(sent, [])
            await self.about()
        self.assertEqual(sent, ["fy-home-verdict.js"])
        self.assertNotIn("homeVerdict = ", self.fy.main_code()[0][0])


class OthersTests(ReportCase):
    async def test_only_their_number_until_the_person_wants_the_names(self):
        self.loader.plugin("clock", {"name": "Night Clock"})
        self.from_link("https://github.com/example/clock", "clock")
        self.loader.plugin("rain", {"name": "Rain Window"})
        await self.loader.core("disable", "rain")
        self.assertEqual((await self.about())["others"], 1)
        text = await self.text()
        self.assertIn("**Other plugins that are on:** 1\n", text)
        self.assertNotIn("Night Clock", text)
        text = await self.text(names=True)
        self.assertIn("**Other plugins that are on:** 1: Night Clock\n", text)
        self.assertNotIn("Rain Window", text)
        self.assertNotIn("Night Clock", await self.text(names="yes"))

    async def test_one_that_nobody_knows_the_origin_of_is_counted_and_never_named(self):
        self.loader.plugin("mine", {"name": "Tax Helper"})
        about = await self.about()
        self.assertEqual((about["others"], about["named"]), (1, 0))
        text = await self.text(names=True)
        self.assertIn("**Other plugins that are on:** 1 of unknown origin\n", text)
        self.loader.plugin("clock", {"name": "Night Clock"})
        self.from_link("https://github.com/example/clock", "clock")
        self.assertEqual((await self.about())["named"], 1)
        text = await self.text(names=True)
        self.assertIn("**Other plugins that are on:** 2: Night Clock, 1 of unknown origin\n", text)
        self.assertNotIn("Tax Helper", text)


class MistakeTests(ReportCase):
    async def test_the_last_three_with_their_day_and_no_others(self):
        self.log(
            *("2027-02-0%dT10:00:00Z ERROR mistake %d\\nTraceback" % (n, n) for n in range(1, 6)),
            "2027-02-06T10:00:00Z INFO all is well",
            "not a line of the log",
        )
        self.assertEqual((await self.about())["mistakes"], 3)
        text = await self.text()
        self.assertEqual(
            re.findall(r"`(2027.*?)`", text), ["2027-02-0%d mistake %d" % (n, n) for n in (3, 4, 5)]
        )
        self.assertNotIn("Traceback", text)
        self.assertNotIn("all is well", text)

    async def test_what_the_card_shows_is_one_of_them(self):
        self.fy.mark(
            "my-lamp", "render", "TypeError: made up", place={"file": "main.js", "line": 12}
        )
        self.assertRegex(await self.text(), r"`\d{4}-\d\d-\d\d main\.js:12 TypeError: made up`")

    async def test_each_is_shown_once_with_its_last_day(self):
        self.log(
            "2027-02-01T10:00:00Z ERROR older",
            "2027-02-02T10:00:00Z ERROR TypeError: made up\\nTraceback one",
            "2027-02-03T10:00:00Z ERROR no file /srv/fixture-person/a",
            "2027-02-04T10:00:00Z ERROR no file /srv/fixture-person/b",
            "2027-02-05T10:00:00Z ERROR TypeError:  made up\\nTraceback two",
        )
        shown = [
            "2027-02-01 older",
            "2027-02-04 no file [path removed]",
            "2027-02-05 TypeError: made up",
        ]
        self.assertEqual(re.findall(r"`(.*?)`", await self.text()), shown)
        self.fy.mark(
            "my-lamp", "render", "TypeError: made up", place={"file": "main.js", "line": 3}
        )
        found = re.findall(r"`(.*?)`", await self.text())
        self.assertEqual(found[:2], shown[:2])
        self.assertRegex(found[2], r"^\d{4}-\d\d-\d\d main\.js:3 TypeError: made up$")

    async def test_the_person_can_leave_them_out(self):
        self.log("2027-02-02T10:00:00Z ERROR OSError: made up")
        text = await self.text(mistakes=False)
        self.assertNotIn("OSError", text)
        self.assertIn("**Last errors:** left out\n", text + "\n")

    async def test_without_any_it_says_so(self):
        self.assertEqual((await self.about())["mistakes"], 0)
        self.assertIn("**Last errors:** none that Framey knows of", await self.text())


class PrivateCase(ReportCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.steam = steam = self.loader.home / ".local/share/Steam"
        more = self.loader.base / "card"
        for place, number, name in (
            (steam, 4812345, "Made Up Quest"),
            (more, 4812346, "Second (Demo) Game"),
        ):
            self.game(name, number, place)
        (steam / "config").mkdir()
        (steam / "config/libraryfolders.vdf").write_text('"0"\n{\n\t"path"\t"%s"\n}' % more)
        (steam / "config/loginusers.vdf").write_text(
            '"users"{"76561190000000001"{"AccountName" "quietfox77"\n"PersonaName" "Quiet Fox"}}'
        )

    def game(self, name, number=4812347, place=None, folder="made-up-folder"):
        apps = (place or self.steam) / "steamapps"
        apps.mkdir(parents=True, exist_ok=True)
        said = {"appid": number, "name": name.replace('"', '\\"'), "installdir": folder}
        lines = "".join('\t"%s"\t\t"%s"\n' % one for one in said.items())
        (apps / ("appmanifest_%d.acf" % number)).write_text('"AppState"\n{\n' + lines + "}\n")

    async def everywhere(self, said):
        """The report when the log, the card and the person say this."""
        self.log("2027-02-02T10:00:00Z ERROR " + said)
        self.fy.mark("my-lamp", "render", "Card: " + said)
        return await self.text("partly", line=said)


class PrivateTests(PrivateCase):
    PRIVATE = {
        "a folder": ("/srv/fixture-person/Documents/list.txt", "fixture-person"),
        "an email": ("someone@example.org", "someone"),
        "an address": ("192.0.2.7", "192.0.2.7"),
        "a long address": ("2001:db8::7", "2001:db8"),
        "a network card": ("02:00:00:00:00:01", "02:00:00"),
        "a Steam number": ("76561190000000001", "7656119"),
        "a web address": ("https://private.example/x?y=1", "private.example"),
        "a password": ("password=hunter2", "hunter2"),
        "a serial number": ("serial number: FRAME123", "FRAME123"),
        "a name": ("logged in as Example", "Example"),
        "a login": ("quietfox77", "quietfox77"),
        "a shown name": ("quiet fox", "quiet fox"),
        "a game": ("Made Up Quest", "Made Up Quest"),
        "a game on a card": ("Second (Demo) Game", "Second (Demo)"),
        "a game's number": ("app 4812345", "4812345"),
    }

    async def test_no_private_kind_gets_in_by_any_way(self):
        for kind, (said, never) in self.PRIVATE.items():
            with self.subTest(kind):
                self.log("2027-02-02T10:00:00Z ERROR It broke at %s" % said)
                self.fy.mark("my-lamp", "render", "Stopped at " + said)
                reply = await self.made("partly", line="It went dark: " + said, names=True)
                self.assertNotIn(never.lower(), reply["text"].lower())
                self.assertIn("It broke at", reply["text"])
                self.assertIn("It went dark", reply["text"])

    # The name of the game, what is written, and what must not be left of it.
    WRITTEN = (
        ("Made Up Tale\u2122", "Made Up Tale\u2122", "Tale"),
        ("Made Up Tale\u2122", "Made Up Tale", "Tale"),
        ("Pretend\u00ae Racer", "Pretend Racer", "Racer"),
        ("Pretend Racer", "Pretend\u00ae Racer\u2122", "Racer"),
        ("Pretend(TM) Racer", "Pretend Racer", "Racer"),
        ("It\u2019s Pretend", "It's Pretend", "Pretend"),
        ('Say "Pretend" Now', 'Say "Pretend" Now', "Pretend"),
        ("Pretend: Racer", "pretend_racer.exe", "racer"),
        (
            "\u30bc\u30eb\u30df\u30ca\u7269\u8a9e",
            "\u6628\u65e5\u30bc\u30eb\u30df\u30ca\u7269\u8a9e\u3092\u8d77\u52d5",
            "\u30bc\u30eb\u30df\u30ca",
        ),
        ("Pretend Racer", "\u6628\u65e5Pretend Racer\u3092\u8d77\u52d5", "Racer"),
        ("\u5e7b\u5883", "\u5728\u5e7b\u5883\u4e2d", "\u5e7b\u5883"),
        ("\u00c9toile Feinte", "in \u00c9TOILE FEINTE now", "feinte"),
    )

    async def test_a_game_is_left_out_however_its_name_is_written(self):
        for name, said, never in self.WRITTEN:
            with self.subTest(name=name, said=said):
                self.game(name)
                text = await self.everywhere("It broke in %s there" % said)
                self.assertNotIn(never.lower(), text.lower())
                self.assertEqual(text.count("It broke in"), 3)

    async def test_the_folder_of_a_game_is_left_out_too(self):
        self.game("Pretend Racer", folder="PRacer_build")
        self.assertNotIn("PRacer", await self.everywhere("It broke in PRacer_build there"))

    async def test_a_login_with_more_behind_it_is_left_out(self):
        text = await self.everywhere("It broke in quietfox77_save there")
        self.assertNotIn("quietfox77", text)

    async def test_no_half_of_a_name_stays_where_a_long_error_is_cut(self):
        name = "Pretend " + "Very " * 12 + "Long Racer"
        self.game(name)
        for start in (150, 190, 197):
            with self.subTest(start):
                self.log("2027-02-02T10:00:00Z ERROR " + "ab " * (start // 3) + name + " end")
                text = await self.text()
                self.assertNotIn("Pretend", text)
                self.assertNotIn("Very", text)
                self.assertLess(len(re.findall("`(.*?)`", text)[0]), 220)

    async def test_an_ordinary_line_stays_whole_beside_a_game_with_an_everyday_name(self):
        lines = (
            "It broke on opening home, the file is not found",
            "TypeError: It is not on. On and off do nothing",
            "Home: a problem in home.js on line 12 (it was undefined)",
        )
        for name in ("It", "On", "Home", "Not Found", "Main", "N", "home", "7", "\u2122"):
            self.game(name, folder=name)
            for line in lines:
                with self.subTest(name=name, line=line):
                    self.assertEqual((await self.everywhere(line)).count(line), 3)

    async def test_an_everyday_name_is_left_out_where_it_is_written_as_a_name(self):
        for name in ("It", "On", "Home", "Not Found"):
            self.game(name, folder=name)
            for said in ("It stopped while %s was open", 'It stopped in "%s"'):
                with self.subTest(name=name, said=said):
                    text = await self.everywhere(said % name)
                    self.assertNotRegex(text, r'(?:while |")%s' % name)
                    self.assertEqual(text.count("It stopped"), 3)

    async def test_a_plugins_own_name_keeps_the_person_out(self):
        with mock.patch.object(
            self.fy.use("fy_test_report").os, "uname", return_value=mock.Mock(nodename="foxden")
        ):
            for name in ("Lamp of quietfox77", "Quiet Fox's lamp", "Lamp at foxden"):
                with self.subTest(name):
                    self.from_store()
                    self.loader.plugin("my-lamp", {"name": name})
                    self.loader.plugin("clock", {"name": "Clock: " + name})
                    self.from_link("https://github.com/example/clock", "clock")
                    reply = await self.made(names=True)
                    await self.loader.core(
                        "report_open", {"tried": "my-lamp", "made": reply["made"]}
                    )
                    sent = (
                        reply["title"] + reply["text"] + urllib.parse.unquote_plus(self.opened[-1])
                    )
                    self.assertNotRegex(sent, "(?i)quiet ?fox|foxden")
                    self.assertIn("Lamp", sent.title())

    async def test_a_number_does_not_become_a_link_to_an_issue(self):
        self.loader.plugin("my-lamp", {"name": "Lamp #7", "version": "beta #8"})
        text = await self.text("partly", line="As in #12, example/lamp#13 and GH-14")
        self.assertNotRegex(text, r"(?i)#\d|gh-\d")
        for number in (7, 8, 12, 13, 14):
            self.assertIn(str(number), text)
        self.log("2027-02-02T10:00:00Z ERROR Problem #15 here")
        self.assertRegex(await self.text(), "`.*#15 here`", "GitHub makes no link between these")

    async def test_nobody_is_called_by_it_and_nothing_breaks_its_form(self):
        self.log("2027-02-02T10:00:00Z ERROR no `@example/ui` here")
        text = await self.text("fails", line="ask @example\n**Day:** never `x")
        self.assertEqual(text.count("`"), 2, "one error, whole between its signs")
        self.assertNotRegex(re.sub("`.*?`", "", text), "[@`]")
        self.assertEqual(len(re.findall(r"(?m)^\*\*Day:", text)), 1)

    async def test_a_damaged_steam_folder_stops_nothing(self):
        config = self.loader.home / ".local/share/Steam/config"
        (config / "libraryfolders.vdf").write_bytes(b'"path" "\xff\x00"')
        (config / "loginusers.vdf").unlink()
        (config / "loginusers.vdf").mkdir()
        self.assertIn("**Day:**", await self.text())


if __name__ == "__main__":
    unittest.main()
