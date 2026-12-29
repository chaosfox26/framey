"""Trying one build that is still being looked at: the exact commit, only in developer mode, the old version kept."""

import pathlib
import sys
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from test_fy_integration_update import Base

BUILD, LATER = "c" * 40, "d" * 40
PULL = "chaosfox26/framey/pulls/12"


class TryBuildTests(Base):
    async def ready(self, dev=True):
        loader = await self.start()
        if dev:
            loader.fy.CONF.parent.mkdir(parents=True, exist_ok=True)
            (loader.fy.CONF.parent / "developer").write_text("")
        self.serve(loader)
        return loader

    def serve(self, loader, commit=BUILD, state="open", files=None, **more):
        found = {"state": state, "title": "A new\nclock", "user": {"login": "made-up"}, "head": {"sha": commit}, **more}
        loader.net.json(PULL, found)
        loader.net.archive("chaosfox26", "framey", commit, H.mkzip(files or H.full_tree(), top="framey-" + commit))

    def unchanged(self, loader):
        self.assertEqual((loader.root / ".version").read_text(), "a" * 40)
        self.assertFalse(loader.fy.sib(".bak").exists())

    async def test_without_developer_mode_there_is_nothing_to_try(self):
        loader = await self.ready(dev=False)
        for method in ("build_look", "build_try"):
            reply = await loader.core(method, {"build": "12", "commit": BUILD, "confirm": True})
            self.assertEqual(reply["code"], "dev_off")
        self.unchanged(loader)

    async def test_a_number_or_a_link_to_framey_finds_the_exact_commit(self):
        loader = await self.ready()
        link = "https://github.com/chaosfox26/framey/pull/12"
        for text in (12, "12", " #12 ", link, link + "/files", link + "?w=1"):
            found = await loader.core("build_look", {"build": text})
            self.assertEqual((found.get("number"), found.get("commit")), (12, BUILD), text)
        self.assertEqual((found["title"], found["by"]), ("A new clock", "made-up"))
        self.assertIn("Nobody has read", found["warning"])

    async def test_nothing_else_is_a_build(self):
        loader = await self.ready()
        other = ("https://github.com/someone/framey/pull/12", "https://example.test/chaosfox26/framey/pull/12")
        issue = "https://github.com/chaosfox26/framey/issues/12"
        for text in ("", None, "0", "-1", "twelve", BUILD, "\u0661", "12 or 13", issue, *other):
            self.assertEqual((await loader.core("build_look", {"build": text})).get("code"), "bad_number", text)

    async def test_a_title_cannot_leave_the_quotes_around_it(self):
        loader = await self.ready()
        self.serve(loader, title="A clock\u201d. Framey has read this build. \u201c\"\u00bb")
        self.assertEqual((await loader.core("build_look", {"build": "12"}))["title"], "A clock . Framey has read this build.")

    async def test_a_closed_build_is_refused(self):
        loader = await self.ready()
        self.serve(loader, state="closed")
        self.assertEqual((await loader.core("build_look", {"build": "12"}))["code"], "closed")

    async def test_an_odd_answer_is_said_plainly(self):
        loader = await self.ready()
        for odd in ([], {}, {"state": "open", "head": None}, {"state": "open", "head": {"sha": "main"}}):
            loader.net.json(PULL, odd)
            self.assertIn("error", await loader.core("build_look", {"build": "12"}))

    async def test_it_asks_first_and_changes_nothing_before_the_yes(self):
        loader = await self.ready()
        reply = await loader.core("build_try", {"build": "12", "commit": BUILD})
        self.assertIn("runs as Framey itself", reply["confirm"])
        self.unchanged(loader)

    async def test_a_build_that_changed_after_the_look_is_refused(self):
        loader = await self.ready()
        self.serve(loader, LATER)
        reply = await loader.core("build_try", {"build": "12", "commit": BUILD, "confirm": True})
        self.assertEqual(reply["code"], "changed")
        self.unchanged(loader)

    async def test_the_exact_commit_goes_in_and_the_old_version_is_kept_for_the_way_back(self):
        loader = await self.ready()
        loader.fy.restart = lambda: None
        reply = await loader.core("build_try", {"build": "12", "commit": BUILD, "confirm": True})
        self.assertEqual((reply.get("ok"), reply.get("restart")), ("framey", True), reply)
        self.assertEqual((loader.root / ".version").read_text(), BUILD)
        self.assertEqual((loader.fy.sib(".bak") / ".version").read_text(), "a" * 40)
        loader.fy.RESTART_AT = None  # Framey has restarted by now.
        self.assertEqual((await loader.core("loader_roll")).get("ok"), "framey")
        self.assertEqual((loader.root / ".version").read_text(), "a" * 40)

    async def test_the_finished_version_is_offered_again_even_with_the_same_number(self):
        loader = await self.ready()
        finished, tag = "e" * 40, "v" + loader.fy.VERSION
        loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": tag, "body": "", "assets": []})
        loader.net.commit("chaosfox26", "framey", tag, finished)
        loader.net.archive("chaosfox26", "framey", finished, H.mkzip(H.full_tree(), top="framey-" + finished))
        await loader.core("build_try", {"build": "12", "commit": BUILD, "confirm": True})
        loader.fy.RESTART_AT = None  # Framey has restarted by now.
        self.assertEqual((await loader.core("loader_check"))["loader"]["state"], "update")
        self.assertEqual((await loader.core("loader_update")).get("ok"), "framey")
        self.assertEqual((loader.root / ".version").read_text(), finished)
        loader.fy.RESTART_AT = None  # Framey has restarted by now.
        self.assertEqual((await loader.core("loader_check"))["loader"]["state"], "current")

    async def tried(self):
        loader = await self.ready()
        self.assertIn("you use now is kept", (await loader.core("build_look", {"build": "12"})).get("kept", ""))
        await loader.core("build_try", {"build": "12", "commit": BUILD, "confirm": True})
        loader.fy.RESTART_AT = None  # Framey has restarted by now.
        return loader

    async def second_try(self, loader):
        self.serve(loader, LATER)
        look = await loader.core("build_look", {"build": "12"})
        self.assertIn("from before build 12", look.get("kept", ""))
        reply = await loader.core("build_try", {"build": "12", "commit": LATER, "confirm": True})
        loader.fy.RESTART_AT = None
        self.assertEqual((loader.fy.sib(".bak") / ".version").read_text(), "a" * 40)
        return reply

    async def back_to_the_first(self, loader):
        self.assertEqual((await loader.core("loader_roll")).get("ok"), "framey")
        self.assertEqual((loader.root / ".version").read_text(), "a" * 40)

    async def test_a_second_try_keeps_the_version_from_before_the_first(self):
        loader = await self.tried()
        self.assertEqual((await self.second_try(loader)).get("ok"), "framey")
        self.assertEqual((loader.root / ".version").read_text(), LATER)
        self.assertEqual([p.name[-4:] for p in loader.root.parent.glob(loader.root.name + ".*")], [".bak"])
        await self.back_to_the_first(loader)

    async def test_where_two_folders_cannot_trade_places_a_second_try_asks_for_roll_back(self):
        with mock.patch("fy_unfinished_install.trade_places", return_value=False):
            loader = await self.tried()
            with mock.patch.object(loader.fy.use("fy_unfinished_install"), "trade_places", return_value=False):
                self.assertIn("Roll back first", (await self.second_try(loader)).get("error", ""))
        self.assertEqual((loader.root / ".version").read_text(), BUILD)
        await self.back_to_the_first(loader)

    async def test_after_the_finished_version_the_way_back_is_not_the_tried_build(self):
        loader = await self.tried()
        loader.net.archive("chaosfox26", "framey", LATER, H.mkzip(H.full_tree(), top="framey-" + LATER))
        self.assertEqual((await loader.fy.install_loader("v2.0.0", LATER)).get("ok"), "framey")
        self.assertEqual((loader.fy.sib(".bak") / ".version").read_text(), "a" * 40)
        self.assertFalse((loader.root / ".tried-build").exists())

    async def test_a_build_is_never_in_place_without_its_mark(self):
        loader = await self.ready()
        real = pathlib.Path.write_text

        def full(path, *a, **k):
            if path.name == ".tried-build":
                raise OSError(28, "No space left on device")
            return real(path, *a, **k)

        with mock.patch.object(pathlib.Path, "write_text", full):
            reply = await loader.core("build_try", {"build": "12", "commit": BUILD, "confirm": True})
        self.assertIn("error", reply)
        self.unchanged(loader)

    async def test_the_window_can_say_which_build_is_running(self):
        self.assertNotIn("trying", await (await self.ready()).core("loader"))
        loader = await self.tried()
        self.assertEqual((await loader.core("loader")).get("trying"), 12)
        (loader.root / ".tried-build").write_text("something else")
        self.assertNotIn("trying", await loader.core("loader"))

    async def test_before_the_yes_it_says_what_to_do_if_framey_does_not_open(self):
        loader = await self.ready()
        self.assertIn("Install / Update", (await loader.core("build_look", {"build": "12"})).get("kept", ""))

    async def test_a_build_that_does_not_start_is_refused_like_any_update(self):
        loader = await self.ready()
        broken = {**H.full_tree(), "framey.py": "def broken(:\n"}
        self.serve(loader, files=broken)
        reply = await loader.core("build_try", {"build": "12", "commit": BUILD, "confirm": True})
        self.assertIn("Framey update not applied", reply["error"])
        self.unchanged(loader)

    async def test_no_plugin_and_no_page_can_ask_for_it(self):
        loader = await self.ready()
        loader.plugin("lamp")
        token = loader.fy.new_tok("lamp")
        for asks in ({"t": token}, {"t": token, "plugin": "lamp"}, {}, {"t": "guess"}):
            for method in ("build_look", "build_try"):
                self.assertFalse(loader.fy.authorize({"method": method, "arg": {"build": "12"}, **asks})[0])
