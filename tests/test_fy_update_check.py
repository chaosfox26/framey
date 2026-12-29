import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_update_check
import fy_update_words
from updates_fixture import (
    Base,
    LOADER_NEW,
    LOADER_SHA,
    SHA_A,
    SHA_B,
    SHA_C,
    SHA_D,
    http_error,
    rel_json,
    releases_path,
)


class LoaderTests(Base):
    def setUp(self):
        super().setUp()
        h = self.host
        h.api["chaosfox26/framey/releases/latest"] = rel_json("v1.1.0")
        h.api["chaosfox26/framey/releases?per_page=10"] = [rel_json("v1.2.0-rc.1", pre=True, draft=True), rel_json("v1.2.0-rc.1", pre=True), rel_json("v1.1.0")]
        h.shas[("chaosfox26", "framey", "v1.1.0")] = LOADER_NEW
        h.shas[("chaosfox26", "framey", "v1.2.0-rc.1")] = SHA_C

    async def test_stable_uses_latest(self):
        c = await self.up.loader_candidate()
        self.assertEqual((c["tag"], c["commit"], c["prerelease"], c["channel"]), ("v1.1.0", LOADER_NEW, False, "stable"))
        self.assertEqual(c["published"], "2026-01-01T00:00:00Z")
        self.assertEqual(self.host.api_calls, ["chaosfox26/framey/releases/latest"])

    async def test_prerelease_takes_first_non_draft(self):
        self.host.prefs(channel="prerelease", dev={"enabled": True})
        c = await self.up.loader_candidate()
        self.assertEqual((c["tag"], c["prerelease"], c["channel"]), ("v1.2.0-rc.1", True, "prerelease"))
        self.assertEqual(c["label"], "Testing build")

    async def test_testing_build_label_only_in_dev(self):
        self.host.prefs(channel="prerelease", dev={"enabled": True})
        self.assertEqual((await self.up.loader_candidate())["label"], "Testing build")
        self.host.prefs(dev={"enabled": False})
        self.assertEqual((await self.up.loader_candidate())["tag"], "v1.1.0")
        self.assertEqual((await self.up.loader_candidate())["label"], "")

    async def test_bad_channel_falls_back_to_stable(self):
        self.host.prefs(channel="nightly")
        self.assertEqual((await self.up.loader_candidate())["channel"], "stable")

    async def test_explicit_channel_argument(self):
        self.host.prefs(dev={"enabled": True})
        c = await self.up.loader_candidate("prerelease")
        self.assertEqual(c["tag"], "v1.2.0-rc.1")

    async def test_error_reported(self):
        self.host.api["chaosfox26/framey/releases/latest"] = http_error(429)
        c = await self.up.loader_candidate()
        self.assertIn("rate limit", c["error"])

    async def test_check_shows_both_identities_and_never_installs(self):
        r = await self.up.loader_check()
        L = r["loader"]
        self.assertEqual(L["state"], "update")
        self.assertEqual(L["installed"], LOADER_SHA[:7])
        self.assertEqual(L["latest"], "v1.1.0")
        self.assertEqual(r["candidate"], {"tag": "v1.1.0", "commit": LOADER_NEW, "prerelease": False, "published": "2026-01-01T00:00:00Z", "label": "", "channel": "stable"})
        self.assertEqual(r["installed"], {"version": "1.0.2", "commit": LOADER_SHA[:7], "tag": ""})
        self.assertFalse(L["downgrade"])
        self.assertEqual(L["notes"], "notes")
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))
        self.assertEqual(self.host.state["updates"]["loader"], {"tag": "v1.1.0", "state": "update"})

    async def test_prerelease_channel_without_developer_mode_falls_back_and_says_so(self):
        self.host.prefs(channel="prerelease")
        r = await self.up.loader_check()
        self.assertEqual(r["candidate"]["channel"], "stable")
        self.assertEqual(r["candidate"]["tag"], "v1.1.0")
        self.assertTrue(r["loader"]["channel_fallback"])
        self.host.prefs(channel="prerelease", dev={"enabled": True})
        r = await self.up.loader_check()
        self.assertEqual(r["candidate"]["channel"], "prerelease")
        self.assertFalse(r["loader"]["channel_fallback"])

    async def test_loader_check_pushes_badge_once(self):
        pushes = []

        async def after(badge):
            pushes.append(badge)

        self.up.after = after
        await self.up.loader_check()
        self.assertEqual(len(pushes), 1)
        self.assertEqual(pushes[0], {"n": 1, "loader": True})

    async def test_check_current(self):
        self.host.shas[("chaosfox26", "framey", "v1.1.0")] = LOADER_SHA
        r = await self.up.loader_check()
        self.assertEqual(r["loader"]["state"], "current")
        self.assertEqual(r["loader"]["installed"], "v1.1.0")
        self.assertNotIn("notes", r["loader"])

    async def both(self):
        """What the check says that a person starts, and what the one that runs by itself keeps."""
        shown = (await self.up.loader_check())["loader"]
        first = self.host.state["updates"]["loader"]["state"]
        self.host.state["updates"] = {}
        await self.up.auto.check_all(self.host.now())
        kept = self.host.state["updates"]["loader"]["state"]
        self.assertEqual(first, kept, "both checks have to say the same")
        self.assertEqual(shown["state"], "current" if kept == "current" else "update")
        self.assertEqual(shown["downgrade"], kept == "downgrade")
        self.assertEqual(self.up.badge()["loader"], kept == "update")
        return kept

    async def test_the_version_somebody_has_is_not_offered_again(self):
        """The desktop app installs the newest main, which may be some commits after the release."""
        self.host.VERSION = "1.1.0"
        self.host.prefs(notify_loader=True)
        self.assertEqual(await self.both(), "current")
        self.assertEqual(self.host.notices, [])
        r = await self.up.loader_check()
        self.assertEqual(r["installed"], {"version": "1.1.0", "commit": LOADER_SHA[:7], "tag": "v1.1.0"})
        self.assertNotIn("notes", r["loader"])

    async def test_a_copy_that_does_not_know_its_commit_goes_by_its_version(self):
        """Who installs by hand has no .version file."""
        for damaged in (False, True):
            (self.host.ROOT / ".version").unlink()
            if damaged:
                (self.host.ROOT / ".version").write_text("not a commit")
            for version, state in (("1.1.0", "current"), ("1.0.1", "update"), ("1.2.0", "downgrade")):
                with self.subTest(version=version, damaged=damaged):
                    self.host.VERSION = version
                    self.assertEqual(await self.both(), state)
            (self.host.ROOT / ".version").touch()

    async def test_every_older_version_is_still_offered_the_release(self):
        for version in ("1.0.0", "1.0.1", "1.0.2", "1.1.0-rc.1"):
            with self.subTest(version):
                self.host.VERSION = version
                self.assertEqual(await self.both(), "update")

    async def test_the_release_itself_is_current_whatever_its_files_call_themselves(self):
        self.host.shas[("chaosfox26", "framey", "v1.1.0")] = LOADER_SHA
        for version in ("1.0.2", "1.1.0", "1.2.0", "unreadable"):
            with self.subTest(version):
                self.host.VERSION = version
                self.assertEqual(await self.both(), "current")

    async def test_versions_that_cannot_be_read_are_not_taken_for_the_same(self):
        self.host.VERSION = "unreadable"
        self.assertEqual(await self.both(), "update")
        self.host.api["chaosfox26/framey/releases/latest"] = rel_json("new-year")
        self.host.shas[("chaosfox26", "framey", "new-year")] = LOADER_NEW
        self.assertEqual(await self.both(), "update")

    async def test_channel_switch_changes_offer_not_install(self):
        a = await self.up.loader_check()
        self.host.prefs(channel="prerelease", dev={"enabled": True})
        b = await self.up.loader_check()
        self.assertEqual((a["candidate"]["tag"], b["candidate"]["tag"]), ("v1.1.0", "v1.2.0-rc.1"))
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))

    async def test_downgrade_flag_when_switching_to_lower_stable(self):
        self.host.VERSION = "1.2.0-rc.2"
        r = await self.up.loader_check()
        self.assertTrue(r["loader"]["downgrade"])
        self.assertEqual(self.host.state["updates"]["loader"]["state"], "downgrade")
        self.assertEqual(self.up.badge()["loader"], False)

    async def test_prerelease_suffix_compare_is_update(self):
        self.host.VERSION = "1.1.0-rc.1"
        r = await self.up.loader_check()
        self.assertFalse(r["loader"]["downgrade"])
        self.host.VERSION = "1.1.0"
        self.host.api["chaosfox26/framey/releases/latest"] = rel_json("v1.1.0-rc.2", pre=True)
        self.host.shas[("chaosfox26", "framey", "v1.1.0-rc.2")] = SHA_D
        r = await self.up.loader_check()
        self.assertTrue(r["loader"]["downgrade"])

    async def test_loader_allowed_rules(self):
        cand = {"tag": "v1.2.0-rc.1", "commit": SHA_C, "prerelease": True}
        self.assertEqual(self.up.loader_allowed(cand)["code"], "prerelease")
        self.host.prefs(channel="prerelease")
        self.assertEqual(self.up.loader_allowed(cand)["code"], "prerelease")
        self.host.prefs(channel="prerelease", dev={"enabled": True})
        self.assertIsNone(self.up.loader_allowed(cand))
        low = {"tag": "v0.9.0", "commit": SHA_C, "prerelease": False}
        self.assertIn("confirm", self.up.loader_allowed(low))
        self.assertIsNone(self.up.loader_allowed(low, True))
        self.assertEqual(self.up.loader_allowed({})["code"], "no_candidate")
        ask = self.up.loader_allowed({"tag": "nightly", "prerelease": False})["confirm"]
        self.assertIn("nightly", ask)
        self.assertNotIn("older", ask)

    async def test_loader_version_install_needs_hook_and_guards(self):
        r = await self.up.install_version("_loader", "v1.1.0", False)
        self.assertEqual(r["code"], "unavailable")
        calls = []

        async def install(tag, sha):
            calls.append((tag, sha))
            return {"ok": "framey"}

        self.host.install_loader = install
        self.assertEqual(await self.up.install_version("_loader", "v1.1.0", False), {"ok": "framey"})
        self.assertEqual(calls, [("v1.1.0", LOADER_NEW)])
        self.assertEqual((await self.up.install_version("_loader", "v1.2.0-rc.1", False))["code"], "prerelease")
        self.host.shas[("chaosfox26", "framey", "v0.9.0")] = SHA_D
        self.assertIn("confirm", await self.up.install_version("_loader", "v0.9.0", False))
        self.assertEqual(len(calls), 1)


class VersionListTests(Base):
    def setUp(self):
        super().setUp()
        self.host.add("demo", "1.2.0")
        self.host.api[releases_path()] = [rel_json("v1.3.0"), rel_json("v1.2.0"), rel_json("v1.1.0", body=""), rel_json("v1.4.0-rc.1", pre=True), rel_json("v9", draft=True), rel_json("odd name")]

    async def test_list_flags(self):
        r = await self.up.versions("demo")
        by = {v["tag"]: v for v in r["versions"]}
        self.assertEqual(set(by), {"v1.3.0", "v1.2.0", "v1.1.0", "v1.4.0-rc.1"})
        self.assertTrue(by["v1.2.0"]["current"] and not by["v1.2.0"]["eligible"])
        self.assertTrue(by["v1.1.0"]["downgrade"] and by["v1.1.0"]["eligible"])
        self.assertFalse(by["v1.3.0"]["downgrade"])
        self.assertTrue(by["v1.3.0"]["eligible"])
        self.assertFalse(by["v1.4.0-rc.1"]["eligible"])
        self.assertTrue(by["v1.4.0-rc.1"]["prerelease"])
        self.assertEqual(by["v1.3.0"]["version"], "1.3.0")
        self.assertEqual(by["v1.3.0"]["compat"]["badge"], "unknown")
        self.assertEqual(by["v1.2.0"]["compat"]["badge"], "ok")
        self.assertFalse(r["more"])

    async def test_prerelease_eligible_on_prerelease_channel(self):
        self.host.prefs(channel="prerelease", dev={"enabled": True})
        by = {v["tag"]: v for v in (await self.up.versions("demo"))["versions"]}
        self.assertTrue(by["v1.4.0-rc.1"]["eligible"])

    async def test_paging_and_more(self):
        self.host.api[releases_path()] = [rel_json("v1.%d.0" % i) for i in range(10)]
        self.host.api[releases_path(2)] = [rel_json("v0.5.0")]
        r = await self.up.versions("demo", 1)
        self.assertTrue(r["more"])
        self.assertEqual(len(r["versions"]), 10)
        r2 = await self.up.versions("demo", 2)
        self.assertFalse(r2["more"])
        self.assertEqual(r2["versions"][0]["tag"], "v0.5.0")

    async def test_cache_five_minutes_in_memory(self):
        await self.up.versions("demo")
        await self.up.versions("demo")
        self.assertEqual(self.host.api_calls.count(releases_path()), 1)
        self.host.mono_clock += 299
        await self.up.versions("demo")
        self.assertEqual(self.host.api_calls.count(releases_path()), 1)
        self.host.mono_clock += 2
        await self.up.versions("demo")
        self.assertEqual(self.host.api_calls.count(releases_path()), 2)

    async def test_cache_is_bounded(self):
        for i in range(fy_update_check.CACHE_MAX + 5):
            self.up.releases.cache[("o", "r", i + 50)] = (0, [], False)
        await self.up.versions("demo")
        self.assertLessEqual(len(self.up.releases.cache), fy_update_check.CACHE_MAX)

    async def test_no_releases_falls_back_to_latest_commit(self):
        self.host.api[releases_path()] = []
        self.host.shas[("o", "r", "HEAD")] = SHA_B
        r = await self.up.versions("demo")
        self.assertEqual(len(r["versions"]), 1)
        self.assertEqual(r["versions"][0]["commit"], SHA_B)
        self.assertIn("unavailable", r["note"])
        self.assertFalse(r["more"])

    async def test_404_falls_back_too(self):
        del self.host.api[releases_path()]
        self.host.shas[("o", "r", "HEAD")] = SHA_A
        r = await self.up.versions("demo")
        self.assertTrue(r["versions"][0]["current"])

    async def test_other_http_error_is_reported(self):
        self.host.api[releases_path()] = http_error(429)
        r = await self.up.versions("demo")
        self.assertIn("rate limit", r["error"])

    async def test_privileged_entries_never_eligible(self):
        self.host.add("fan", "1.2.0", privileged={"installed": "/etc/x/.version", "helper": "/etc/x/h"})
        by = {v["tag"]: v for v in (await self.up.versions("fan"))["versions"]}
        self.assertFalse(by["v1.1.0"]["eligible"])
        self.assertEqual(by["v1.1.0"]["reason"], fy_update_words.FORWARD_ONLY)
        self.assertFalse(by["v1.3.0"]["eligible"])
        self.assertEqual(by["v1.3.0"]["reason"], fy_update_words.PROTECTED_UPDATE)

    async def test_no_source_and_unknown(self):
        self.host.add("lone", "1.0.0", source=None)
        self.assertEqual((await self.up.versions("lone"))["code"], "no_source")
        self.assertEqual((await self.up.versions("nope"))["code"], "unknown_plugin")
        self.assertEqual((await self.up.versions("../x"))["code"], "unknown_plugin")

    async def test_loader_history(self):
        self.host.api["chaosfox26/framey/releases?per_page=10&page=1"] = [rel_json("v1.1.0"), rel_json("v1.0.2"), rel_json("v1.0.0")]
        r = await self.up.versions("_loader")
        by = {v["tag"]: v for v in r["versions"]}
        self.assertTrue(by["v1.0.2"]["current"])
        self.assertTrue(by["v1.0.0"]["downgrade"])
        self.assertFalse(by["v1.1.0"]["downgrade"])

    async def test_testing_build_label(self):
        self.host.prefs(dev={"enabled": True}, channel="prerelease")
        by = {v["tag"]: v for v in (await self.up.versions("demo"))["versions"]}
        self.assertEqual(by["v1.4.0-rc.1"]["label"], "Testing build")
        self.assertEqual(by["v1.3.0"]["label"], "")


class NotesTests(Base):
    def setUp(self):
        super().setUp()
        self.host.add("demo", "1.2.0")

    async def test_notes_from_cache_after_list(self):
        self.host.api[releases_path()] = [rel_json("v1.3.0", body="Fixed things")]
        await self.up.versions("demo")
        n = len(self.host.api_calls)
        r = await self.up.notes("demo", "v1.3.0")
        self.assertEqual(r, {"notes": "Fixed things", "url": "https://github.com/o/r/releases/tag/v1.3.0"})
        self.assertEqual(len(self.host.api_calls), n)

    async def test_notes_fetched_by_tag(self):
        self.host.api["o/r/releases/tags/v1.3.0"] = rel_json("v1.3.0", body="Body")
        self.assertEqual((await self.up.notes("demo", "v1.3.0"))["notes"], "Body")

    async def test_empty_and_absent_notes(self):
        self.host.api["o/r/releases/tags/v1.3.0"] = rel_json("v1.3.0", body=None)
        self.assertEqual((await self.up.notes("demo", "v1.3.0"))["notes"], "")
        self.assertEqual(await self.up.notes("demo", "v7.7.7"), {"notes": "", "url": ""})

    async def test_oversized_and_control_characters(self):
        self.host.api["o/r/releases/tags/v1.3.0"] = rel_json("v1.3.0", body="x" * 20000)
        self.assertEqual(len((await self.up.notes("demo", "v1.3.0"))["notes"]), fy_update_check.NOTES_MAX)
        self.host.api["o/r/releases/tags/v1.4.0"] = rel_json("v1.4.0", body="a\x1b[31mb\r\nc\x00\td")
        self.assertEqual((await self.up.notes("demo", "v1.4.0"))["notes"], "a[31mb\nc\td")

    async def test_bad_tag_and_error(self):
        self.assertEqual((await self.up.notes("demo", "../x"))["code"], "bad_tag")
        self.assertEqual((await self.up.notes("demo", 5))["code"], "bad_tag")
        self.host.api["o/r/releases/tags/v2.0.0"] = http_error(500)
        self.assertEqual((await self.up.notes("demo", "v2.0.0"))["detail"], "HTTP 500")

    async def test_loader_notes(self):
        self.host.api["chaosfox26/framey/releases/tags/v1.1.0"] = rel_json("v1.1.0", body="Loader")
        self.assertEqual((await self.up.notes("_loader", "v1.1.0"))["notes"], "Loader")


if __name__ == "__main__":
    unittest.main()
