"""The person's choice between finished and test versions of Framey (Settings > Updates > Test versions)."""

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from test_fy_integration_update import Base as LoaderBase
from updates_fixture import LOADER_NEW, SHA_C, Base, rel_json

import fy_state
import fy_update_words

REPO = "chaosfox26/framey"
LATEST, LIST = REPO + "/releases/latest", REPO + "/releases?per_page=10"


class OfferTests(Base):
    def setUp(self):
        super().setUp()
        self.host.api[LATEST] = rel_json("v1.1.0")
        self.offers(rel_json("v1.2.0-rc.1", pre=True), rel_json("v1.1.0"))

    def offers(self, *releases):
        self.host.api[LIST] = self.host.api[LIST + "&page=1"] = list(releases)
        for one in releases:
            self.host.shas[("chaosfox26", "framey", one["tag_name"])] = SHA_C if one["prerelease"] else LOADER_NEW

    async def test_the_choice_alone_offers_test_versions(self):
        self.assertEqual((await self.up.loader_candidate())["tag"], "v1.1.0")
        self.host.prefs(test_versions=True)
        found = await self.up.loader_candidate()
        self.assertEqual((found["tag"], found["label"], found["channel"]), ("v1.2.0-rc.1", "Test version", "prerelease"))
        self.assertIsNone(self.up.loader_allowed(found))

    async def test_plugins_keep_their_own_rule(self):
        self.host.prefs(test_versions=True)
        self.assertEqual(self.up.ctx.plugin_channel(), "stable")

    async def test_a_choice_for_plugins_is_enough_without_a_file_and_is_not_about_framey(self):
        self.assertEqual(self.up.ctx.plugin_channel(), "stable")
        self.host.prefs(test_plugins=True)
        self.assertEqual(self.up.ctx.plugin_channel(), "prerelease")
        self.assertEqual(self.up.ctx.loader_channel(), "stable")
        self.assertEqual((await self.up.loader_candidate())["tag"], "v1.1.0")
        self.host.prefs(test_plugins=False)
        self.assertEqual(self.up.ctx.plugin_channel(), "stable")

    async def test_the_file_still_counts_for_makers(self):
        self.host.prefs(channel="prerelease")
        self.assertEqual(self.up.ctx.plugin_channel(), "stable")
        self.host.prefs(dev={"enabled": True})
        self.assertEqual(self.up.ctx.plugin_channel(), "prerelease")

    def test_what_is_refused_names_the_switch(self):
        self.assertIn("Settings > Updates", fy_update_words.NEEDS_CHANNEL)
        self.assertNotIn("developer", fy_update_words.NEEDS_CHANNEL)

    async def test_the_list_of_versions_follows_the_choice(self):
        async def reason():
            rows = (await self.up.versions("_loader"))["versions"]
            return next(row["reason"] for row in rows if row["prerelease"])

        self.assertIn("Settings > Updates", await reason())
        self.host.prefs(test_versions=True)
        self.assertEqual(await reason(), "")

    async def test_the_highest_version_wins_not_the_last_one_made(self):
        self.host.prefs(test_versions=True)
        self.offers(rel_json("v1.0.3"), rel_json("odd-name"), rel_json("v1.1.0-rc.1", pre=True), rel_json("v1.1.0"))
        self.assertEqual((await self.up.loader_candidate())["tag"], "v1.1.0")

    async def test_turning_it_off_leads_back_to_the_finished_version(self):
        self.host.VERSION = "1.2.0-rc.1"
        self.host.prefs(test_versions=False)
        loader = (await self.up.loader_check())["loader"]
        self.assertEqual((loader["latest"], loader["downgrade"]), ("v1.1.0", True))
        self.assertIn("v1.1.0", self.up.loader_allowed(loader["candidate"])["confirm"])
        self.assertIsNone(self.up.loader_allowed(loader["candidate"], True))

    async def test_a_test_version_is_refused_without_the_choice_and_says_where_it_is(self):
        refused = self.up.loader_allowed({"tag": "v1.2.0-rc.1", "commit": SHA_C, "prerelease": True})
        self.assertEqual(refused["code"], "prerelease")
        self.assertIn("Settings > Updates", refused["error"])


class AddressTests(Base):
    def test_neither_choice_reads_the_experimental_branch(self):
        for file in HERE.parent.glob("fy_update*.py"):
            self.assertNotIn("experimental", file.read_text(), file.name)


class KeptTests(LoaderBase):
    async def test_the_choice_survives_an_update(self):
        loader = await self.start()
        self.assertIs((await loader.core("prefs_set", {"test_versions": True}))["prefs"]["test_versions"], True)
        net, tag, sha = loader.net, "v2.0.0-rc.1", "b" * 40
        net.json(LIST, [dict(made(tag), prerelease=True)])
        net.commit("chaosfox26", "framey", tag, sha)
        net.archive("chaosfox26", "framey", sha, H.mkzip(H.full_tree(), top="framey-" + sha))
        reply = await loader.core("loader_update")
        self.assertNotIn("error", reply)
        self.assertEqual((loader.root / ".version").read_text(), sha)
        self.assertIs(fy_state.load(loader.fy.CONF)["prefs"]["test_versions"], True)

    async def test_only_framey_itself_can_change_it(self):
        loader = await self.start()
        loader.plugin("lamp")
        token = loader.fy.new_tok("lamp")
        for asks in ({"t": token}, {"t": token, "plugin": "lamp"}, {}, {"t": "guess"}):
            for name in ("test_versions", "test_plugins"):
                request = {"method": "prefs_set", "arg": {name: True}, **asks}
                self.assertFalse(loader.fy.authorize(request)[0])

    async def test_a_version_from_before_1_0_2_says_where_the_way_back_is(self):
        loader = await self.start()
        net, sha = loader.net, "b" * 40
        net.json(LATEST, made("v2.0.0"))
        net.commit("chaosfox26", "framey", "v2.0.0", sha)
        net.archive("chaosfox26", "framey", sha, H.mkzip({"framey.py": "VERSION = '1.0.1'\n", "inject.js": "1"}, top="f"))
        error = (await loader.core("loader_update"))["error"]
        self.assertIn("Versions and notes", error)
        self.assertNotIn("native core file list", error)


def made(tag):
    return rel_json(tag, pre="-" in tag)


class DamagedChoiceTests(Base):
    def test_a_damaged_choice_means_finished_versions(self):
        for odd in ("yes", 1, None, [True], {}):
            state, _ = fy_state.validate({"prefs": {"test_versions": odd, "test_plugins": odd}})
            self.assertIs(state["prefs"]["test_versions"], False)
            self.assertIs(state["prefs"]["test_plugins"], False)
