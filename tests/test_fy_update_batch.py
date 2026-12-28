import base64
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_update_batch
from updates_fixture import (
    InstallBase,
    SHA_A,
    SHA_B,
    SHA_C,
    SHA_D,
    http_error,
    plugin_zip,
)


class BatchTests(InstallBase):
    def setUp(self):
        super().setUp()
        h = self.host
        h.add("fresh", "1.0.0", sha=SHA_A, source="https://github.com/o/fresh")
        h.add("same", "1.0.0", sha=SHA_B, source="https://github.com/o/same")
        h.add("lone", "1.0.0", sha=SHA_A, source=None)
        h.add("off", "1.0.0", sha=SHA_A, source="https://github.com/o/off")
        h.add("ice", "1.0.0", sha=SHA_A, source="https://github.com/o/ice")
        h.add("old", "1.0.0", sha=SHA_A, source="https://github.com/o/old", privileged={"installed": "/etc/x/.version", "helper": "/etc/x/h"})
        (h.PLUGINS / ".old-old").mkdir()
        h.add("bad", "1.0.0", sha=SHA_A, source="https://github.com/o/bad")
        h.state["disabled"] = ["off"]
        h.freeze("ice")
        remote = {"id": "fresh", "name": "Fresh", "version": "2.0.0", "short": "x"}
        h.shas[("o", "fresh", "HEAD")] = SHA_C
        h.shas[("o", "same", "HEAD")] = SHA_B
        h.shas[("o", "off", "HEAD")] = SHA_C
        h.shas[("o", "ice", "HEAD")] = SHA_C
        h.shas[("o", "old", "HEAD")] = SHA_C
        h.shas[("o", "bad", "HEAD")] = SHA_D
        h.api["o/fresh/contents/plugin.json?ref=" + SHA_C] = {"content": base64.b64encode(json.dumps(remote).encode()).decode(), "encoding": "base64"}
        self.rows = {}

    async def plan(self, ids=None):
        r = await self.up.batch_plan(ids)
        self.rows = {x["id"]: x for x in r["items"]}
        return r["items"]

    async def test_matrix_order_first_match_wins(self):
        await self.plan()
        self.assertEqual(self.rows["lone"]["reason"], "no source")
        self.assertEqual(self.rows["off"]["reason"], "disabled")
        self.assertEqual(self.rows["ice"]["reason"], "frozen")
        self.assertEqual(self.rows["old"]["reason"], "protected: updates from its own card")
        self.assertEqual(self.rows["same"]["reason"], "current")
        self.assertFalse(self.rows["same"]["eligible"])
        self.assertTrue(self.rows["fresh"]["eligible"])
        self.assertEqual(self.rows["fresh"]["reason"], "")
        self.assertEqual((self.rows["fresh"]["name"], self.rows["fresh"]["from"], self.rows["fresh"]["to"]), ("Fresh", "1.0.0", "2.0.0"))

    async def test_frozen_and_disabled_make_no_network_calls(self):
        await self.plan(["off", "ice", "lone", "old"])
        self.assertEqual(self.host.latest_calls, [])
        self.assertEqual(self.host.api_calls, [])

    async def test_incompatible_reported_from_target_manifest(self):
        remote = {"id": "fresh", "version": "2.0.0", "short": "x", "name": "Fresh", "_blocked": "needs Framey 1.5.0 or newer; you have 1.0.2"}
        self.host.api["o/fresh/contents/plugin.json?ref=" + SHA_C] = {"content": base64.b64encode(json.dumps(remote).encode()).decode()}
        await self.plan(["fresh"])
        r = self.rows["fresh"]
        self.assertFalse(r["eligible"])
        self.assertEqual(r["reason"], "incompatible: needs Framey 1.5.0 or newer; you have 1.0.2")

    async def test_target_without_manifest_falls_back_to_commit(self):
        del self.host.api["o/fresh/contents/plugin.json?ref=" + SHA_C]
        await self.plan(["fresh"])
        self.assertEqual(self.rows["fresh"]["to"], SHA_C[:7])
        self.assertTrue(self.rows["fresh"]["eligible"])

    async def test_lookup_error_marks_row_only(self):
        self.host.shas[("o", "fresh", "HEAD")] = http_error(429)
        items = await self.plan(["fresh", "same"])
        self.assertIn("rate limit", self.rows["fresh"]["reason"])
        self.assertEqual(self.rows["same"]["reason"], "current")
        self.assertEqual(len(items), 2)

    async def test_ids_validation_and_unknown(self):
        self.assertEqual((await self.up.batch_plan(["x"] * 33))["code"], "bad_batch")
        self.assertEqual((await self.up.batch_plan(["../x"]))["code"], "bad_batch")
        self.assertEqual((await self.up.batch_plan("fresh"))["code"], "bad_batch")
        await self.plan(["ghost", "fresh", "fresh"])
        self.assertEqual(self.rows["ghost"]["reason"], "not installed")

    async def test_protected_is_never_eligible_or_applied(self):
        self.host.state["disabled"] = []
        (self.host.PLUGINS / ".old-old").rmdir()
        self.host.releases[("o", "old")] = {"tag": "v2.0.0", "assets": {}, "notes": ""}
        await self.plan(["old"])
        self.assertFalse(self.rows["old"]["eligible"])
        self.assertEqual(self.rows["old"]["reason"], "protected: updates from its own card")
        res = await self.up.batch_apply(["old"])
        self.assertEqual((res["results"][0]["state"], res["results"][0]["reason"]), ("skipped", "protected: updates from its own card"))
        self.assertEqual(self.host.swaps, [])

    async def test_lookup_budget_is_bounded(self):
        for i in range(40):
            self.host.add("bulk%02d" % i, "1.0.0", sha=SHA_A, source="https://github.com/o/bulk%02d" % i)
            self.host.shas[("o", "bulk%02d" % i, "HEAD")] = SHA_B
        items = await self.plan()
        checked = [x for x in items if x["reason"] != "not checked: limit of 32 reached" and x["id"].startswith(("bulk", "fresh", "same", "bad"))]
        self.assertLessEqual(len(self.host.latest_calls), fy_update_batch.BATCH_MAX)
        self.assertTrue(any(x["reason"] == "not checked: limit of 32 reached" for x in items))
        self.assertLessEqual(sum(x["eligible"] for x in items), fy_update_batch.BATCH_MAX)
        self.assertTrue(checked)

    async def test_apply_mixed_results_do_not_hide_successes(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0")
        self.host.archives[SHA_D] = b"junk"
        res = await self.up.batch_apply(["fresh", "same", "bad", "ice", "off", "lone", "old", "ghost"])
        rows = {r["id"]: r for r in res["results"]}
        self.assertEqual([r["id"] for r in res["results"]], ["fresh", "same", "bad", "ice", "off", "lone", "old", "ghost"])
        self.assertEqual(rows["fresh"]["state"], "ok")
        self.assertEqual((rows["fresh"]["from"], rows["fresh"]["to"], rows["fresh"]["name"]), ("1.0.0", "2.0.0", "Fresh"))
        self.assertEqual(rows["same"]["state"], "current")
        self.assertEqual(rows["bad"]["state"], "failed")
        self.assertIn("refused the package", rows["bad"]["error"])
        self.assertEqual(rows["bad"]["detail"], "not a zip")
        self.assertEqual([rows[x]["state"] for x in ("ice", "off", "lone", "old", "ghost")], ["skipped"] * 5)
        self.assertEqual([rows[x]["reason"] for x in ("ice", "off", "lone", "old", "ghost")], ["frozen", "disabled", "no source", "protected: updates from its own card", "not installed"])
        self.assertEqual((res["ok"], res["failed"]), (1, 1))
        self.assertEqual(json.loads((self.host.PLUGINS / "fresh/plugin.json").read_text())["version"], "2.0.0")
        self.assertEqual((self.host.PLUGINS / "bad/plugin.json").exists(), True)
        self.assertEqual(self.host.reloads, ["fresh"])

    async def test_failure_first_does_not_stop_the_rest(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0")
        self.host.archives[SHA_D] = b"junk"
        res = await self.up.batch_apply(["bad", "fresh"])
        self.assertEqual([r["state"] for r in res["results"]], ["failed", "ok"])

    async def test_one_stage_stream_per_module(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0")
        self.host.archives[SHA_D] = plugin_zip("bad", "1.1.0")
        await self.up.batch_apply(["fresh", "bad"])
        self.assertEqual({e["job"]: e["id"] for e in self.host.events}, {1: "fresh", 2: "bad"})
        self.assertEqual(self.host.stages(1), self.host.stages(2))

    async def test_exception_in_one_module_is_contained(self):
        self.host.shas[("o", "fresh", "HEAD")] = RuntimeError("boom")
        res = await self.up.batch_apply(["fresh", "same"])
        self.assertEqual([r["state"] for r in res["results"]], ["failed", "current"])
        self.assertEqual(res["results"][0]["detail"], "RuntimeError: boom")

    async def test_incompatible_at_apply_is_skipped_not_failed(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0", _blocked="built for linux-x86_64")
        res = await self.up.batch_apply(["fresh"])
        self.assertEqual(res["results"][0]["state"], "skipped")
        self.assertEqual((res["ok"], res["failed"]), (0, 0))
        self.assertEqual(self.host.swaps, [])

    async def test_apply_never_downgrades(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "0.9.0")
        res = await self.up.batch_apply(["fresh"])
        self.assertEqual(res["results"][0]["state"], "skipped")
        self.assertEqual(json.loads((self.host.PLUGINS / "fresh/plugin.json").read_text())["version"], "1.0.0")

    async def test_apply_validation(self):
        for bad in (None, [], "fresh", ["x"] * 33, ["../x"], [1]):
            self.assertEqual((await self.up.batch_apply(bad))["code"], "bad_batch", bad)

    async def test_apply_dedupes_ids(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0")
        res = await self.up.batch_apply(["fresh", "fresh"])
        self.assertEqual(len(res["results"]), 1)

    async def test_batch_keeps_previous_copy_of_each_update(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0")
        res = await self.up.batch_apply(["fresh"])
        self.assertEqual(res["results"][0]["state"], "ok")
        self.assertEqual(json.loads((self.host.PLUGINS / ".old-fresh/plugin.json").read_text())["version"], "1.0.0")

    async def test_batch_pushes_badge_once(self):
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0")
        pushes = []

        async def after(badge):
            pushes.append(badge)

        self.up.after = after
        await self.up.batch_apply(["fresh", "same"])
        self.assertEqual(len(pushes), 1)



    async def test_pending_uses_host_hook_when_present(self):
        self.host.pending = lambda pid: pid == "same"
        await self.plan(["same", "old"])
        self.assertEqual(self.rows["same"]["reason"], "pending update")
        self.assertNotEqual(self.rows["old"]["reason"], "pending update")

    async def test_batch_updates_badge_state(self):
        self.host.state["updates"] = {"plugins": {"fresh": {"latest": SHA_C[:7], "state": "update"}}}
        self.host.archives[SHA_C] = plugin_zip("fresh", "2.0.0")
        self.assertEqual(self.up.badge()["n"], 1)
        await self.up.batch_apply(["fresh"])
        self.assertEqual(self.up.badge()["n"], 0)


if __name__ == "__main__":
    unittest.main()
