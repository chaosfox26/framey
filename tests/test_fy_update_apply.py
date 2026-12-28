import asyncio
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_update_base
import fy_update_words
from updates_fixture import (
    InstallBase,
    SHA_A,
    SHA_B,
    SHA_C,
    SHA_D,
    http_error,
    plugin_zip,
)


class InstallVersionTests(InstallBase):
    async def test_upgrade_installs_and_keeps_one_previous(self):
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r, {"ok": "demo", "version": "1.3.0"})
        self.assertEqual(self.plugin_version(), "1.3.0")
        self.assertEqual((self.host.PLUGINS / "demo/.version").read_text(), SHA_B)
        self.assertEqual(json.loads((self.host.PLUGINS / ".old-demo/plugin.json").read_text())["version"], "1.2.0")
        self.assertEqual(self.host.reloads, ["demo"])
        ident = json.loads((self.host.PLUGINS / "demo/.identity.json").read_text())
        self.assertEqual(ident, {"kind": "release", "source": "o/r", "commit": SHA_B, "tag": "v1.3.0"})
        self.assertEqual((self.host.PLUGINS / "demo/.source").read_text(), "https://github.com/o/r")
        self.assertEqual(self.host.state["updates"]["plugins"]["demo"], {"latest": SHA_B[:7], "state": "current"})

    async def test_later_install_replaces_the_kept_previous(self):
        (self.host.PLUGINS / ".old-demo").mkdir()
        (self.host.PLUGINS / ".old-demo/plugin.json").write_text(json.dumps({"version": "1.0.0"}))
        await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(json.loads((self.host.PLUGINS / ".old-demo/plugin.json").read_text())["version"], "1.2.0")

    async def test_update_emits_the_batch_stages_and_keeps_previous(self):
        r = await self.up.update("demo")
        self.assertEqual(r, {"ok": "demo", "version": "1.3.0"})
        self.assertEqual(self.host.stages(1), [(s, st) for s in fy_update_base.STAGES for st in ("running", "ok")])
        self.assertEqual({e["id"] for e in self.host.events}, {"demo"})
        self.assertEqual(json.loads((self.host.PLUGINS / ".old-demo/plugin.json").read_text())["version"], "1.2.0")

    async def test_update_current_and_pending(self):
        self.host.shas[("o", "r", "HEAD")] = SHA_A
        self.assertEqual(await self.up.update("demo"), {"current": True})
        (self.host.PLUGINS / ".old-demo").mkdir()
        self.host.pending = lambda pid: True
        self.assertEqual((await self.up.update("demo"))["code"], "pending")

    async def test_downgrade_requires_confirm_and_changes_nothing(self):
        before = self.tree()
        r = await self.up.install_version("demo", "v1.1.0")
        self.assertTrue(r["downgrade"])
        self.assertIn("Going back to 1.1.0 keeps your settings and data", r["confirm"])
        self.assertIn("kept until you choose Keep this version", r["confirm"])
        self.assertEqual(self.tree(), before)
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))
        self.assertEqual(self.plugin_version(), "1.2.0")

    async def test_confirmed_downgrade_keeps_previous_copy(self):
        r = await self.up.install_version("demo", "v1.1.0", True)
        self.assertEqual(r, {"ok": "demo", "version": "1.1.0", "kept_previous": True})
        self.assertEqual(self.plugin_version(), "1.1.0")
        old = self.host.PLUGINS / ".old-demo"
        self.assertEqual(json.loads((old / "plugin.json").read_text())["version"], "1.2.0")
        self.assertEqual(self.host.stages(1)[-2:], [("reload", "running"), ("reload", "ok")])

    async def test_confirm_must_be_true_bool(self):
        r = await self.host_call("ver_install", {"id": "demo", "tag": "v1.1.0", "confirm": "yes"})
        self.assertIn("confirm", r)

    async def host_call(self, name, arg):
        return await self.up.METHODS[name](self.host, arg)

    async def test_incompatible_rejected_before_any_change(self):
        self.host.archives[SHA_B] = plugin_zip("demo", "1.3.0", _blocked="needs Framey 9 or newer; you have 1.0.2")
        before = self.tree()
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["code"], "incompatible")
        self.assertIn("needs Framey 9", r["error"])
        self.assertEqual(r["stage"], "verify")
        self.assertEqual(self.tree(), before)
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))

    async def test_incompatible_downgrade_is_not_even_offered_confirm(self):
        self.host.archives[SHA_C] = plugin_zip("demo", "1.1.0", _blocked="built for linux-x86_64")
        r = await self.up.install_version("demo", "v1.1.0")
        self.assertEqual(r["code"], "incompatible")
        self.assertNotIn("confirm", r)

    async def test_privileged_refused(self):
        self.host.add("fan", "1.2.0", privileged={"installed": "/etc/x/.version", "helper": "/etc/x/h"})
        self.host.shas[("o", "r", "v1.0.0")] = SHA_C
        r = await self.up.install_version("fan", "v1.0.0", True)
        self.assertEqual((r["code"], r["error"]), ("protected", fy_update_words.FORWARD_ONLY))
        r = await self.up.install_version("fan", "v1.5.0", True)
        self.assertEqual((r["code"], r["error"]), ("protected", fy_update_words.PROTECTED_UPDATE))
        self.assertEqual(self.host.swaps, [])
        self.assertEqual((self.host.PLUGINS / "fan/plugin.json").exists(), True)

    async def test_frozen_refused(self):
        self.host.freeze("demo", "1.2.0")
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["code"], "frozen")
        self.assertIn("Unfreeze", r["error"])
        self.assertEqual(self.host.swaps, [])

    async def test_prerelease_needs_channel(self):
        self.host.shas[("o", "r", "v1.4.0-rc.1")] = SHA_D
        self.host.archives[SHA_D] = plugin_zip("demo", "1.4.0-rc.1")
        r = await self.up.install_version("demo", "v1.4.0-rc.1")
        self.assertEqual(r["code"], "prerelease")
        self.host.prefs(channel="prerelease")
        self.assertEqual((await self.up.install_version("demo", "v1.4.0-rc.1"))["code"], "prerelease")
        self.host.prefs(channel="prerelease", dev={"enabled": True})
        self.assertEqual((await self.up.install_version("demo", "v1.4.0-rc.1"))["version"], "1.4.0-rc.1")

    async def test_every_successful_path_pushes_badge_once(self):
        pushes = []

        async def after(badge):
            pushes.append(badge)

        self.up.after = after
        await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(len(pushes), 1)
        await self.up.repair("demo")
        self.assertEqual(len(pushes), 2)
        self.host.shas[("o", "r", "HEAD")] = SHA_C
        await self.up.update("demo")
        self.assertEqual(len(pushes), 3)

    async def test_same_commit_is_current(self):
        self.assertEqual(await self.up.install_version("demo", "v1.2.0"), {"current": True})
        self.assertEqual(self.host.swaps, [])

    async def test_commit_hash_tag_allowed(self):
        r = await self.up.install_version("demo", SHA_B)
        self.assertEqual(r["version"], "1.3.0")
        self.assertEqual(self.host.latest_calls, [])
        ident = json.loads((self.host.PLUGINS / "demo/.identity.json").read_text())
        self.assertEqual(ident["kind"], "commit")
        self.assertNotIn("tag", ident)

    async def test_bad_tags(self):
        for t in (None, 5, "", "../x", "a b", "x" * 65, "latest"):
            self.assertEqual((await self.up.install_version("demo", t))["code"], "bad_tag", t)
        self.assertEqual(self.host.swaps, [])

    async def test_wrong_plugin_package_rejected(self):
        self.host.archives[SHA_B] = plugin_zip("other", "1.3.0")
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["code"], "wrong_plugin")
        self.assertEqual(self.plugin_version(), "1.2.0")

    async def test_download_error_reports_check_or_download_stage(self):
        self.host.fail_archive.add(SHA_B)
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["stage"], "download")
        self.assertEqual(r["detail"], "HTTP 500")
        self.assertEqual(self.host.stages(), [("check", "running"), ("check", "ok"), ("download", "running"), ("download", "fail")])

    async def test_tag_resolution_error_is_check_stage(self):
        self.host.shas[("o", "r", "v1.3.0")] = http_error(429)
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["stage"], "check")
        self.assertIn("rate limit", r["error"])
        self.assertEqual(self.host.stages(), [("check", "running"), ("check", "fail")])

    async def test_reload_failure_restores_previous_version(self):
        self.host.fail_reload.add("demo")
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["stage"], "reload")
        self.assertEqual(self.plugin_version(), "1.2.0")
        self.assertEqual(self.host.reloads, ["demo", "demo"])
        self.assertEqual(self.host.stages()[-1], ("reload", "fail"))

    async def test_swap_failure_leaves_current_untouched(self):
        self.host.fail_swap = True
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["stage"], "swap")
        self.assertEqual(self.plugin_version(), "1.2.0")
        self.assertEqual(self.host.reloads, [])
        self.assertEqual(self.host.stages()[-2:], [("swap", "running"), ("swap", "fail")])

    async def test_unpack_failure_stage(self):
        self.host.fail_unpack = True
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r["stage"], "unpack")
        self.assertEqual(self.host.stages()[-2:], [("unpack", "running"), ("unpack", "fail")])
        self.assertNotIn(("swap", "running"), self.host.stages())

    async def test_bad_zip_fails_verify_and_stops(self):
        self.host.archives[SHA_B] = b"not a zip"
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual((r["stage"], r["code"]), ("verify", "bad_package"))
        self.assertEqual([s for s, st in self.host.stages() if st == "running"], ["check", "download", "verify"])

    async def test_stage_order_and_indexes(self):
        await self.up.install_version("demo", "v1.3.0")
        order = self.host.stages()
        want = []
        for s in fy_update_base.STAGES:
            want += [(s, "running"), (s, "ok")]
        self.assertEqual(order, want)
        self.assertEqual([e["index"] for e in self.host.events if e["state"] == "ok"], [1, 2, 3, 4, 5, 6])
        self.assertTrue(all(e["total"] == 6 and e["id"] == "demo" and e["job"] == 1 for e in self.host.events))
        self.assertTrue(all(set(e) == {"job", "id", "stage", "index", "total", "label", "state", "measured", "error"} for e in self.host.events))
        self.assertEqual({e["label"] for e in self.host.events}, {"Checking", "Downloading", "Verifying", "Unpacking", "Installing", "Reloading"})

    async def test_measured_only_when_bytes_counted(self):
        self.host.archive_progress = False
        await self.up.install_version("demo", "v1.3.0")
        self.assertTrue(all(e["measured"] is None for e in self.host.events))

    async def test_measured_when_bytes_counted(self):
        await self.up.install_version("demo", "v1.3.0")
        dl = [e for e in self.host.events if e["stage"] == "download"]
        self.assertEqual(dl[0]["measured"], None)
        ok = dl[-1]
        self.assertEqual(ok["state"], "ok")
        size = len(self.host.archives[SHA_B])
        self.assertEqual(ok["measured"], {"done": size, "total": size})
        self.assertTrue(all(e["measured"] is None for e in self.host.events if e["stage"] != "download"))

    async def test_measured_none_without_known_total(self):
        def fetch(g, sha, job, _file):
            job.progress(100, None)
            return self.host.archives[sha]

        self.up.installer.archive = fetch
        await self.up.install_version("demo", "v1.3.0")
        self.assertTrue(all(e["measured"] is None for e in self.host.events))

    async def test_archive_without_progress_parameter(self):
        def archive(owner, repo, sha):
            return self.host.archives[sha]

        self.host.archive = archive
        self.assertEqual((await self.up.install_version("demo", "v1.3.0"))["version"], "1.3.0")
        self.assertTrue(all(e["measured"] is None for e in self.host.events))

    async def test_progress_callback_throttled(self):
        job = self.up.ctx.job("demo", fy_update_base.STAGES)
        for i in range(1, 101):
            await asyncio.to_thread(job.progress, i, 100)
        self.assertEqual(len(self.host.events), 1)
        self.host.mono_clock += 1
        await asyncio.to_thread(job.progress, 100, 100)
        self.assertEqual(len(self.host.events), 2)

    async def test_progress_failure_never_breaks_job(self):
        async def boom(job, ev):
            raise RuntimeError("page gone")

        self.host.progress = boom
        self.assertEqual((await self.up.install_version("demo", "v1.3.0"))["version"], "1.3.0")


class RepairTests(InstallBase):
    def config(self):
        return self.host.HOME / ".config/framey/plugins/demo/settings.json"

    def corrupt(self):
        (self.host.PLUGINS / "demo/main.js").write_text("broken")

    async def test_repair_from_version_file_keeps_dirs(self):
        self.corrupt()
        r = await self.up.repair("demo")
        self.assertEqual(r, {"ok": "demo", "version": "1.2.0"})
        self.assertEqual((self.host.PLUGINS / "demo/main.js").read_text(), "// 1.2.0")
        self.assertTrue(self.config().exists())
        self.assertTrue((self.host.HOME / ".local/share/framey/demo").is_dir())
        self.assertEqual(json.loads((self.host.PLUGINS / ".old-demo/plugin.json").read_text())["version"], "1.2.0")
        self.assertEqual(self.host.reloads, ["demo"])
        self.assertEqual(self.host.latest_calls, [])

    async def test_repair_of_same_version_keeps_older_rollback_copy(self):
        old = self.host.PLUGINS / ".old-demo"
        old.mkdir()
        (old / "plugin.json").write_text(json.dumps({"version": "1.1.0"}))
        self.corrupt()
        r = await self.up.repair("demo")
        self.assertEqual(r["ok"], "demo")
        self.assertEqual(json.loads((old / "plugin.json").read_text())["version"], "1.1.0")
        self.assertFalse((self.host.PLUGINS / ".hold-demo").exists())

    async def test_failed_repair_keeps_older_rollback_copy(self):
        old = self.host.PLUGINS / ".old-demo"
        old.mkdir()
        (old / "plugin.json").write_text(json.dumps({"version": "1.1.0"}))
        self.corrupt()
        self.host.fail_reload.add("demo")
        r = await self.up.repair("demo")
        self.assertEqual(r["stage"], "reload")
        self.assertEqual(json.loads((old / "plugin.json").read_text())["version"], "1.1.0")
        self.assertFalse((self.host.PLUGINS / ".hold-demo").exists())

    async def test_repair_uses_identity_commit(self):
        ident = {"kind": "release", "source": "o/r", "commit": SHA_C, "tag": "v1.1.0"}
        (self.host.PLUGINS / "demo/.identity.json").write_text(json.dumps(ident))
        r = await self.up.repair("demo")
        self.assertEqual(r["version"], "1.1.0")
        self.assertTrue(r["kept_previous"])
        self.assertEqual(json.loads((self.host.PLUGINS / "demo/.identity.json").read_text()), ident)

    async def test_repair_refuses_without_immutable_source(self):
        (self.host.PLUGINS / "demo/.version").unlink()
        r = await self.up.repair("demo")
        self.assertEqual(r["code"], "no_identity")
        self.assertIn("cannot repair", r["error"])
        self.assertEqual(self.host.swaps, [])

    async def test_repair_refuses_branch_url_local_identities(self):
        for kind in ("branch", "url", "local", "weird"):
            (self.host.PLUGINS / "demo/.identity.json").write_text(json.dumps({"kind": kind, "commit": SHA_A}))
            self.assertEqual((await self.up.repair("demo"))["code"], "no_identity", kind)
        (self.host.PLUGINS / "demo/.identity.json").write_text("{not json")
        self.assertEqual((await self.up.repair("demo"))["ok"], "demo")
        (self.host.PLUGINS / "demo/.identity.json").write_text(json.dumps({"kind": "commit", "commit": "zz"}))
        self.assertEqual((await self.up.repair("demo"))["code"], "no_identity")

    async def test_repair_refuses_privileged(self):
        self.host.add("fan", "1.0.0", privileged={"installed": "/etc/x/.version", "helper": "/etc/x/h"})
        r = await self.up.repair("fan")
        self.assertEqual(r["code"], "protected")
        self.assertEqual(self.host.swaps, [])

    async def test_repair_allowed_when_frozen(self):
        self.host.freeze("demo", "1.2.0")
        self.assertEqual((await self.up.repair("demo"))["ok"], "demo")

    async def test_failed_verify_rolls_nothing_forward(self):
        self.host.archives[SHA_A] = b"junk"
        self.corrupt()
        r = await self.up.repair("demo")
        self.assertEqual(r["stage"], "verify")
        self.assertEqual((self.host.PLUGINS / "demo/main.js").read_text(), "broken")
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))
        self.assertTrue(self.config().exists())

    async def test_failed_swap_keeps_installed_copy(self):
        self.host.fail_swap = True
        r = await self.up.repair("demo")
        self.assertEqual(r["stage"], "swap")
        self.assertEqual(self.plugin_version(), "1.2.0")
        self.assertFalse((self.host.PLUGINS / ".stage-demo").exists())

    async def test_failed_reload_restores_previous_copy(self):
        self.corrupt()
        self.host.fail_reload.add("demo")
        r = await self.up.repair("demo")
        self.assertEqual(r["stage"], "reload")
        self.assertEqual((self.host.PLUGINS / "demo/main.js").read_text(), "broken")
        self.assertTrue(self.config().exists())

    async def test_reset_needs_second_confirmation(self):
        r = await self.up.repair("demo", True)
        self.assertIn("confirm", r)
        self.assertTrue(self.config().exists())
        self.assertEqual(self.host.swaps, [])

    async def test_confirmed_reset_purges_only_config(self):
        r = await self.up.repair("demo", True, True)
        self.assertEqual(r["ok"], "demo")
        self.assertFalse(self.config().parent.exists())
        self.assertTrue((self.host.HOME / ".local/share/framey/demo").is_dir())

    async def test_reset_not_applied_when_repair_fails(self):
        self.host.archives[SHA_A] = b"junk"
        await self.up.repair("demo", True, True)
        self.assertTrue(self.config().exists())

    async def test_reset_refuses_symlinked_config_folder(self):
        target = Path(self.tmp) / "elsewhere"
        target.mkdir()
        (target / "keep").write_text("1")
        shutil.rmtree(self.config().parent)
        try:
            os.symlink(target, self.config().parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        r = await self.up.repair("demo", True, True)
        self.assertEqual(r["code"], "bad_link")
        self.assertTrue((target / "keep").exists())

    async def test_repair_through_methods_table(self):
        r = await self.up.METHODS["repair"](self.host, {"id": "demo", "reset": True})
        self.assertIn("confirm", r)
        r = await self.up.METHODS["repair"](self.host, {"id": "demo", "reset": True, "confirm": True})
        self.assertEqual(r["ok"], "demo")


class LinkedFolderTests(InstallBase):
    def setUp(self):
        super().setUp()
        h = self.host
        h.add("tool", "1.2.0", sha=SHA_A)
        self.work = Path(self.tmp) / "work"
        self.work.mkdir()
        shutil.move(str(h.PLUGINS / "tool"), str(self.work / "tool"))
        try:
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "mklink", "/J", str(h.PLUGINS / "tool"), str(self.work / "tool")], check=True, capture_output=True)
            else:
                os.symlink(self.work / "tool", h.PLUGINS / "tool", target_is_directory=True)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("links unavailable here")

    def snapshot(self):
        return sorted((p.relative_to(self.work).as_posix(), p.read_bytes() if p.is_file() else None) for p in self.work.rglob("*"))

    async def test_version_install_refused_on_linked_folder(self):
        before = self.snapshot()
        r = await self.up.install_version("tool", "v1.3.0")
        self.assertEqual((r["code"], r["error"]), ("bad_link", fy_update_words.LINKED))
        self.assertEqual(self.host.swaps, [])
        self.assertEqual(self.snapshot(), before)

    async def test_repair_refused_on_linked_folder(self):
        (self.work / "tool/main.js").write_text("broken")
        before = self.snapshot()
        r = await self.up.repair("tool")
        self.assertEqual((r["code"], r["error"]), ("bad_link", fy_update_words.LINKED))
        self.assertEqual(self.host.swaps, [])
        self.assertEqual(self.snapshot(), before)

    async def test_single_update_refused_on_linked_folder(self):
        before = self.snapshot()
        r = await self.up.update("tool")
        self.assertEqual((r["code"], r["error"]), ("bad_link", fy_update_words.LINKED))
        self.assertEqual(self.snapshot(), before)

    async def test_companion_refused_on_linked_folder(self):
        r = await self.up.companion_fetch("tool", "helper")
        self.assertEqual((r["code"], r["error"]), ("bad_link", fy_update_words.LINKED))
        self.assertEqual(self.host.swaps, [])

    async def test_batch_skips_linked_folder(self):
        plan = await self.up.batch_plan(["tool"])
        self.assertEqual(plan["items"][0]["reason"], "linked folder")

    async def test_normal_plugin_still_installs_beside_a_linked_one(self):
        r = await self.up.install_version("demo", "v1.3.0")
        self.assertEqual(r, {"ok": "demo", "version": "1.3.0"})
        self.assertEqual(self.plugin_version("demo"), "1.3.0")


if __name__ == "__main__":
    unittest.main()
