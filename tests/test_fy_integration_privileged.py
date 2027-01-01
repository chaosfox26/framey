import asyncio
import contextlib
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

KEYGEN = shutil.which("ssh-keygen") or shutil.which("ssh-keygen", path=r"C:\Windows\System32\OpenSSH")
NS = "test-ns"
SHA = "3" * 40
DL = "https://github.com/o/relpkg/releases/download/v1.1.0/"
RELAPI = "o/relpkg/releases/latest"


def meta(version, priv, **extra):
    return json.dumps(dict({"id": "rel", "name": "Rel", "version": version, "short": "Rel", "source": "https://github.com/o/relpkg", "privileged": priv}, **extra))


@unittest.skipUnless(KEYGEN, "ssh-keygen is not installed on this machine")
class PrivilegedTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = pathlib.Path(tempfile.mkdtemp(prefix="fyj-keys-"))
        for name in ("good", "evil"):
            subprocess.run([KEYGEN, "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(cls.keys / name)], check=True, capture_output=True)
        cls.pub = " ".join((cls.keys / "good.pub").read_text().split()[:2])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.keys, ignore_errors=True)

    def sign(self, data, key="good", ns=NS):
        f = self.keys / "payload"
        f.write_bytes(data)
        sig = self.keys / "payload.sig"
        sig.unlink(missing_ok=True)
        subprocess.run([KEYGEN, "-Y", "sign", "-q", "-f", str(self.keys / key), "-n", ns, str(f)], check=True, capture_output=True)
        return sig.read_bytes()

    def setUp(self):
        if os.name == "nt":
            import fy_update_base

            patcher = mock.patch.object(fy_update_base, "posixpath", os.path)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def start(self, marker="1.0.0", files=None, tag="v1.1.0", key="good", ns=NS, digest=None, newmeta=None, prefs=None):
        loader = H.Loader(prefs=prefs)
        self.addAsyncCleanup(loader.close)
        fy = loader.fy
        etc = loader.base / "etc" / "relpkg"
        etc.mkdir(parents=True)
        helper = etc / "update-helper"
        helper.write_text("#!/bin/sh\n")
        mk = etc / ".version"
        mk.write_text(marker)
        (etc / "allowed_signers").write_text('framey-release namespaces="%s" %s\n' % (NS, self.pub))
        priv = {"installed": str(mk), "helper": str(helper)}
        d = loader.plugin("rel", {"version": "1.0.0", "source": "https://github.com/o/relpkg", "privileged": priv}, main="OLD", extra={"data.txt": "old data", ".version": "1" * 40})
        loader.dir, loader.priv, loader.marker = d, priv, mk
        fy.save(dict(fy.settings(), disabled=["rel"]))
        self.cfg = loader.base / "sudo.json"
        self.sudo_log = loader.base / "sudo.log"
        self.cfg.write_text(json.dumps({"log": str(self.sudo_log), "marker": str(mk), "update": {"write": "1.1.0"}, "rollback": {"write": "1.0.0"}}))
        fy.ETC = str(loader.base / "etc") + os.sep
        fy.root_ok = lambda s, k: k(s.st_mode)
        fy.KEYGEN = KEYGEN
        fy.SUDO = [sys.executable, str(HERE / "fixtures" / "j" / "fake_sudo.py")]
        fy.ENV = dict(os.environ, FAKE_SUDO_CFG=str(self.cfg))
        files = files or {"plugin.json": newmeta or meta("1.1.0", priv), "main.js": "NEW", "backend.py": "async def call(m, a):\n    return 1\n", "install.sh": "#!/bin/sh\n"}
        data = H.mktar(files) if isinstance(files, dict) else files
        asset = {"name": "relpkg.tar.gz", "browser_download_url": DL + "relpkg.tar.gz"}
        if digest:
            asset["digest"] = digest(data)
        loader.net.json(RELAPI, {"tag_name": tag, "body": "Release notes. " * 60, "assets": [asset, {"name": "relpkg.tar.gz.sig", "browser_download_url": DL + "relpkg.tar.gz.sig"}]})
        loader.net.commit("o", "relpkg", tag, SHA)
        loader.net.routes[DL + "relpkg.tar.gz"] = data
        loader.net.routes[DL + "relpkg.tar.gz.sig"] = self.sign(data, key, ns)
        return loader

    def sudo_calls(self):
        return [json.loads(x) for x in self.sudo_log.read_text().splitlines()] if self.sudo_log.exists() else []

    def tree(self, p):
        p = pathlib.Path(p)
        return {str(f.relative_to(p)).replace("\\", "/"): f.read_bytes() for f in sorted(p.rglob("*")) if f.is_file()}

    def untouched(self, loader, before):
        return self.tree(loader.dir) == before and not any(p.name.startswith((".old-", ".stage-")) for p in loader.plugins.iterdir())

    async def test_the_privileged_constants_are_exactly_as_built(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        fy = loader.fy
        self.assertEqual(fy.SUDO, ["sudo", "-n"])
        self.assertEqual(fy.ENV, {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
        self.assertEqual((fy.KEYGEN, fy.PRINCIPAL, fy.ETC), ("/usr/bin/ssh-keygen", "framey-release", "/etc/"))
        self.assertEqual(fy.HOSTS, ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"))

    async def test_check_reads_the_release_and_runs_neither_a_download_nor_sudo(self):
        loader = await self.start()
        c = (await loader.core("check"))["checked"]["rel"]
        self.assertEqual((c["state"], c["latest"], c["known"]), ("update", "v1.1.0", True))
        self.assertEqual(len(c["notes"]), 600)
        self.assertFalse(any("relpkg.tar.gz" in u for u in loader.net.calls))
        self.assertEqual(self.sudo_calls(), [])

    async def test_a_signed_release_is_verified_then_the_helper_runs_through_sudo(self):
        loader = await self.start()
        fy = loader.fy
        r = await loader.core("update", "rel")
        self.assertEqual(r, {"ok": "rel", "version": "1.1.0"})
        t = self.tree(loader.dir)
        self.assertEqual((t["main.js"], t[".version"]), (b"NEW", b"v1.1.0"))
        self.assertNotIn("data.txt", t)
        self.assertIn("install.sh", t)
        calls = self.sudo_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["argv"][1:], ["update"])
        self.assertEqual(loader.marker.read_text(), "1.1.0")
        self.assertEqual(sorted(p.name for p in loader.plugins.iterdir() if p.name.startswith(".")), [".old-rel"])
        self.assertEqual(json.loads((loader.plugins / ".old-rel" / "plugin.json").read_text())["version"], "1.0.0")
        ident = json.loads((loader.dir / ".identity.json").read_text())
        self.assertEqual(ident, {"commit": SHA, "kind": "release", "source": "o/relpkg", "tag": "v1.1.0", "v": 1})
        self.assertEqual(fy.settings()["disabled"], ["rel"])
        self.assertEqual(fy.settings()["updates"]["plugins"]["rel"], {"latest": "1.1.0", "state": "current"})

    async def test_a_person_s_own_linked_folder_survives_two_updates_and_the_done_after_each(self):
        for done in (False, True):
            with self.subTest(done=done):
                loader = await self.start()
                live = loader.home / "work" / "rel"
                live.parent.mkdir()
                loader.dir.rename(live)
                loader.dir.symlink_to(live)
                (live / ".version").unlink()
                (live / "unsaved.txt").write_text("my work")
                self.assertEqual(await loader.core("update", "rel"), {"ok": "rel", "version": "1.1.0"})
                if done:
                    self.assertEqual((await loader.core("finish", "rel")).get("ok"), "rel")
                self.release(loader, "1.2.0")
                self.assertEqual((await loader.core("update", "rel")).get("version"), "1.2.0")
                self.assertEqual((await loader.core("finish", "rel")).get("ok"), "rel")
                kept = [p.read_text() for p in live.parent.rglob("unsaved.txt")]
                self.assertEqual(kept, ["my work"])
                self.assertEqual(json.loads((live / "plugin.json").read_text())["version"], "1.2.0")

    def release(self, loader, version):
        """GitHub now offers this version, signed."""
        data, tag = H.mktar({"plugin.json": meta(version, loader.priv), "main.js": version}), "v" + version
        assets = [{"name": name, "browser_download_url": DL + name} for name in ("relpkg.tar.gz", "relpkg.tar.gz.sig")]
        loader.net.json(RELAPI, {"tag_name": tag, "body": "", "assets": assets})
        loader.net.commit("o", "relpkg", tag, SHA)
        loader.net.routes[DL + "relpkg.tar.gz"] = data
        loader.net.routes[DL + "relpkg.tar.gz.sig"] = self.sign(data)
        config = json.loads(self.cfg.read_text())
        config["update"] = {"write": version}
        self.cfg.write_text(json.dumps(config))

    async def test_a_signature_from_the_wrong_key_or_namespace_or_for_other_data_is_refused_before_anything_changes(self):
        for kw in ({"key": "evil"}, {"ns": "other-ns"}):
            loader = await self.start(**kw)
            before = self.tree(loader.dir)
            r = await loader.core("update", "rel")
            self.assertEqual((set(r), r["code"], r["detail"]), ({"error", "code", "detail"}, "signature", "not signed by the Framey publisher"), kw)
            self.assertIn("not signed", r["error"])
            self.assertTrue(self.untouched(loader, before))
            self.assertEqual(self.sudo_calls(), [])
        loader = await self.start()
        before = self.tree(loader.dir)
        other = self.sign(b"something else")
        loader.net.routes[DL + "relpkg.tar.gz.sig"] = other
        r = await loader.core("update", "rel")
        self.assertEqual((set(r), r["code"], r["detail"]), ({"error", "code", "detail"}, "signature", "not signed by the Framey publisher"))
        loader.net.routes[DL + "relpkg.tar.gz.sig"] = b""
        self.assertIn("no usable signature", (await loader.core("update", "rel"))["detail"])
        self.assertTrue(self.untouched(loader, before))
        self.assertEqual(self.sudo_calls(), [])

    async def test_the_digest_github_published_must_match_when_there_is_one(self):
        loader = await self.start(digest=lambda data: "sha256:" + "0" * 64)
        before = self.tree(loader.dir)
        r = await loader.core("update", "rel")
        self.assertEqual((set(r), r["code"]), ({"error", "code", "detail"}, "digest_mismatch"))
        self.assertTrue(self.untouched(loader, before))
        self.assertEqual(self.sudo_calls(), [])
        loader = await self.start(digest=lambda data: "sha256:" + hashlib.sha256(data).hexdigest().upper())
        self.assertEqual((await loader.core("update", "rel"))["ok"], "rel")
        loader = await self.start(digest=lambda data: "sha512:abc")
        self.assertEqual((await loader.core("update", "rel"))["ok"], "rel")

    async def test_a_package_that_fails_the_checks_is_refused_before_the_swap(self):
        cases = {
            "different plugin": lambda p: meta("1.1.0", p, id="evil"),
            "not newer": lambda p: meta("1.0.0", p),
            "no privileged declaration": lambda p: json.dumps({"id": "rel", "name": "Rel", "version": "1.1.0", "short": "x"}),
            "framey.min too high": lambda p: meta("1.1.0", p, framey={"min": "9.0.0"}),
        }
        codes = {"different plugin": "wrong_plugin", "not newer": "wrong_version", "no privileged declaration": "not_protected", "framey.min too high": "incompatible"}
        for label, make in cases.items():
            probe = await self.start()
            loader = await self.start(newmeta=make(probe.priv))
            before = self.tree(loader.dir)
            r = await loader.core("update", "rel")
            self.assertIn("error", r, label)
            self.assertEqual(r["code"], codes[label], r)
            self.assertTrue(self.untouched(loader, before), label)
            self.assertEqual(self.sudo_calls(), [], label)

    async def test_release_not_newer_than_the_marker_is_current_and_a_hostile_tag_is_refused(self):
        loader = await self.start(tag="v1.0.0")
        self.assertEqual(await loader.core("update", "rel"), {"current": True})
        loader = await self.start(tag="vX")
        self.assertEqual((await loader.core("update", "rel"))["code"], "bad_tag")
        self.assertEqual(self.sudo_calls(), [])

    async def test_a_missing_helper_or_untrusted_signers_file_says_what_to_do(self):
        loader = await self.start()
        pathlib.Path(loader.priv["helper"]).unlink()
        self.assertEqual(await loader.core("update", "rel"), {"error": loader.fy.NOSETUP})
        loader = await self.start()
        (pathlib.Path(loader.priv["installed"]).parent / "allowed_signers").unlink()
        r = await loader.core("update", "rel")
        self.assertEqual(r["code"], "no_key")
        self.assertIn("Run Install / Update in the Framey App once", r["error"])

    async def test_a_missing_updater_module_refuses_every_protected_step_and_changes_nothing(self):
        loader = await self.start()
        before = {p.name: p.read_bytes() for p in loader.dir.iterdir() if p.is_file()}
        loader.fy.MODS["fy_protected"] = None
        self.assertEqual(await loader.core("update", "rel"), {"error": "fy_protected unavailable"})
        self.assertEqual({p.name: p.read_bytes() for p in loader.dir.iterdir() if p.is_file()}, before)
        self.assertFalse(loader.dir.with_name(".old-rel").exists())

    async def test_a_failing_helper_leaves_a_partial_update_that_can_be_retried_or_rolled_back(self):
        loader = await self.start()
        fy = loader.fy
        cfg = json.loads(self.cfg.read_text())
        cfg["update"] = {"code": 1, "out": "boom"}
        self.cfg.write_text(json.dumps(cfg))
        r = await loader.core("update", "rel")
        self.assertEqual(r, {"error": "Partial update: The protected updater failed (exit 1): boom"})
        row = (await loader.core("list"))[0]
        self.assertEqual(row["pending"], {"installed": loader.priv["installed"]})
        self.assertTrue((loader.plugins / ".old-rel").is_dir())
        self.assertEqual(await loader.core("update", "rel"), {"error": "finish or roll back the pending update first"})
        self.assertEqual(await loader.core("finish", "rel"), {"pending": {"installed": loader.priv["installed"]}})
        cfg["update"] = {"write": "1.1.0"}
        self.cfg.write_text(json.dumps(cfg))
        self.assertEqual(await loader.core("retry", "rel"), {"ok": "rel", "version": "1.1.0"})
        self.assertTrue((loader.plugins / ".old-rel").is_dir())

    async def test_rollback_runs_the_helper_rollback_then_restores_the_previous_copy(self):
        loader = await self.start()
        cfg = json.loads(self.cfg.read_text())
        cfg["update"] = {"write": "1.0.5", "code": 0}
        self.cfg.write_text(json.dumps(cfg))
        r = await loader.core("update", "rel")
        self.assertIn("Partial update", r["error"])
        self.assertEqual(await loader.core("rollback", "rel"), {"ok": "rel"})
        self.assertEqual([c["argv"][1:] for c in self.sudo_calls()], [["update"], ["rollback"]])
        self.assertEqual(loader.marker.read_text(), "1.0.0")
        self.assertEqual((loader.dir / "main.js").read_text(), "OLD")
        self.assertFalse((loader.plugins / ".old-rel").exists())

    async def test_only_the_old_way_goes_back_and_it_takes_the_system_part_along(self):
        """Fan Control: "Go back" on its page must never exchange the files alone."""
        loader = await self.start()
        self.assertEqual((await loader.core("update", "rel"))["ok"], "rel")
        [row] = await loader.core("list")
        self.assertEqual((row["held"], row["kept"], row["own_way"]), (True, None, True))
        self.sudo_log.unlink()
        reply = await loader.core("versions_back", {"id": "rel"})
        self.assertEqual(reply.get("code"), "own_way", reply)
        self.assertEqual((loader.dir / "main.js").read_text(), "NEW")
        self.assertFalse(self.sudo_log.exists(), "nothing was asked of the helper")
        found = await loader.core("versions_list", {"id": "rel"})
        self.assertFalse([x for x in found.get("versions", []) if x["kept"]], found)
        self.assertEqual(await loader.core("rollback", "rel"), {"ok": "rel"})
        self.assertEqual([c["argv"][1:] for c in self.sudo_calls()], [["rollback"]])
        self.assertEqual((loader.marker.read_text(), (loader.dir / "main.js").read_text()), ("1.0.0", "OLD"))
        self.assertEqual(loader.fy.settings()["modules"]["frozen"], {}, "it takes updates as before")

    async def test_sudo_is_never_run_through_a_shell_and_always_gets_the_fixed_environment(self):
        loader = await self.start()
        seen = []
        orig = subprocess.Popen

        def spy(*a, **kw):
            if "env" in kw:
                seen.append((a[0], kw))
            return orig(*a, **kw)

        subprocess.Popen = spy
        try:
            await loader.core("update", "rel")
        finally:
            subprocess.Popen = orig
        self.assertEqual(len(seen), 2)
        for argv, kw in seen:
            self.assertIsInstance(argv, list)
            self.assertIsNone(kw.get("shell"))
            self.assertIs(kw["env"], loader.fy.ENV)
        self.assertEqual(seen[0][0][1:3], ["-Y", "verify"])
        self.assertEqual(seen[1][0], loader.fy.SUDO + [loader.priv["helper"], "update"])

    async def test_batch_update_of_a_protected_plugin_goes_through_the_same_signed_flow(self):
        loader = await self.start()
        r = await loader.core("batch_apply", {"ids": ["rel"]})
        self.assertEqual([(x["id"], x["state"], x["reason"]) for x in r["results"]], [("rel", "skipped", "protected: updates from its own card")])
        await loader.core("enable", "rel")
        plan = await loader.core("batch_plan", {"ids": ["rel"]})
        row = plan["items"][0]
        self.assertEqual((row["id"], row["eligible"], row.get("reason")), ("rel", False, "protected: updates from its own card"), row)
        r = await loader.core("batch_apply", {"ids": ["rel"]})
        self.assertEqual([(x["id"], x["state"], x["reason"]) for x in r["results"]], [("rel", "skipped", "protected: updates from its own card")])
        self.assertEqual(self.sudo_calls(), [])
        self.assertEqual(loader.marker.read_text(), "1.0.0")

    async def test_the_same_protected_plugin_updates_from_its_own_card_through_the_signed_flow(self):
        loader = await self.start()
        await loader.core("enable", "rel")
        await loader.core("batch_apply", {"ids": ["rel"]})
        self.assertEqual(self.sudo_calls(), [])
        r = await loader.core("update", "rel")
        self.assertEqual(r, {"ok": "rel", "version": "1.1.0"})
        self.assertEqual([c["argv"][1:] for c in self.sudo_calls()], [["update"]])
        self.assertEqual(loader.marker.read_text(), "1.1.0")

    async def test_the_protected_plugin_cannot_be_repaired_or_moved_back_from_the_version_list(self):
        loader = await self.start()
        r = await loader.core("repair", {"id": "rel"})
        self.assertEqual(r["code"], "protected")
        r = await loader.core("ver_install", {"id": "rel", "tag": "v0.5.0"})
        self.assertEqual(r["code"], "protected")
        self.assertEqual(self.sudo_calls(), [])

    async def test_signed_package_version_must_match_the_selected_release_before_swap(self):
        loader = await self.start()
        data = H.mktar({"plugin.json": meta("1.2.0", loader.priv), "main.js": "NEW"})
        loader.net.routes[DL + "relpkg.tar.gz"] = data
        loader.net.routes[DL + "relpkg.tar.gz.sig"] = self.sign(data)
        before = self.tree(loader.dir)
        result = await loader.core("update", "rel")
        self.assertIn("error", result)
        self.assertEqual(result["code"], "wrong_version")
        self.assertTrue(self.untouched(loader, before))
        self.assertEqual(self.sudo_calls(), [])
        self.assertEqual(loader.marker.read_text(), "1.0.0")

    async def test_root_rollback_version_mismatch_keeps_the_user_copy_and_backup(self):
        loader = await self.start()
        self.assertEqual((await loader.core("update", "rel"))["ok"], "rel")
        cfg = json.loads(self.cfg.read_text())
        cfg["rollback"] = {"write": "0.9.0"}
        self.cfg.write_text(json.dumps(cfg))
        before = self.tree(loader.dir)
        old = loader.plugins / ".old-rel"
        previous = self.tree(old)
        result = await loader.core("rollback", "rel")
        self.assertIn("error", result)
        self.assertEqual(self.tree(loader.dir), before)
        self.assertEqual(self.tree(old), previous)
        self.assertEqual(loader.marker.read_text(), "0.9.0")
        self.assertIsNotNone(loader.fy.pending("rel"))

    @unittest.skipUnless(os.name == "posix", "directory links require POSIX in this fixture")
    async def test_protected_rollback_restores_an_accepted_linked_destination_basename(self):
        loader = await self.start()
        destination = loader.home / "Fan Control"
        loader.dir.rename(destination)
        loader.dir.symlink_to(destination, target_is_directory=True)
        self.assertEqual(loader.fy.real("rel"), destination)
        self.assertEqual((await loader.core("update", "rel"))["ok"], "rel")
        result = await loader.core("rollback", "rel")
        self.assertEqual(result, {"ok": "rel"})
        self.assertTrue(loader.dir.is_symlink())
        self.assertEqual((destination / "main.js").read_text(), "OLD")
        self.assertEqual(loader.marker.read_text(), "1.0.0")
        self.assertFalse(destination.with_name(".old-" + destination.name).exists())

    async def test_newer_root_release_stays_pending_instead_of_reporting_success(self):
        loader = await self.start()
        cfg = json.loads(self.cfg.read_text())
        cfg["update"] = {"write": "1.2.0"}
        self.cfg.write_text(json.dumps(cfg))
        for operation in ("update", "retry"):
            result = await loader.core(operation, "rel")
            self.assertIn("Partial update", result["error"])
            self.assertEqual((loader.dir / "main.js").read_text(), "NEW")
            self.assertEqual(json.loads((loader.dir / "plugin.json").read_text())["version"], "1.1.0")
            self.assertEqual(loader.marker.read_text(), "1.2.0")
            self.assertIsNotNone(loader.fy.pending("rel"))
            self.assertTrue((loader.plugins / ".old-rel").is_dir())

    @unittest.skipUnless(os.name == "posix", "directory links require POSIX in this fixture")
    async def test_invalid_user_backup_is_refused_before_root_rollback(self):
        loader = await self.start()
        self.assertEqual((await loader.core("update", "rel"))["ok"], "rel")
        old = loader.plugins / ".old-rel"
        retained = loader.home / "retained-backup"
        old.rename(retained)
        old.symlink_to(retained, target_is_directory=True)
        before = self.tree(loader.dir)
        result = await loader.core("rollback", "rel")
        self.assertIn("error", result)
        self.assertEqual(self.sudo_calls()[0]["argv"][1:], ["update"])
        self.assertEqual(len(self.sudo_calls()), 1)
        self.assertEqual(loader.marker.read_text(), "1.1.0")
        self.assertEqual(self.tree(loader.dir), before)
        self.assertTrue(old.is_symlink())
        self.assertEqual((retained / "main.js").read_text(), "OLD")

    async def test_a_refused_package_keeps_the_earlier_kept_copy(self):
        loader = await self.start()
        old = loader.plugins / ".old-rel"
        shutil.copytree(loader.dir, old)
        (old / "plugin.json").write_text(meta("0.9.0", loader.priv))
        before = self.tree(old)
        data = H.mktar({"plugin.json": meta("1.2.0", loader.priv), "main.js": "NEW"})
        loader.net.routes[DL + "relpkg.tar.gz"] = data
        loader.net.routes[DL + "relpkg.tar.gz.sig"] = self.sign(data)
        self.assertIn("error", await loader.core("update", "rel"))
        self.assertEqual(self.tree(old), before)
        self.assertEqual(sorted(p.name for p in loader.plugins.iterdir()), [".old-rel", "rel"])

    async def test_an_older_release_never_replaces_an_installed_prerelease(self):
        loader = await self.start(marker="1.2.0-rc.1")
        (loader.dir / "plugin.json").write_text(meta("1.2.0-rc.1", loader.priv))
        before = self.tree(loader.dir)
        self.assertEqual(await loader.core("update", "rel"), {"current": True})
        self.assertTrue(self.untouched(loader, before))
        self.assertEqual(self.sudo_calls(), [])

    async def test_a_package_cannot_bring_framey_own_records(self):
        probe = await self.start()
        loader = await self.start(files={"plugin.json": meta("1.1.0", probe.priv), "main.js": "NEW", ".catalog.json": "{}"})
        await loader.core("update", "rel")
        self.assertEqual((loader.dir / "main.js").read_text(), "NEW")
        self.assertFalse((loader.dir / ".catalog.json").exists())

    async def test_a_slow_helper_that_cannot_be_stopped_is_waited_for_and_its_result_counts(self):
        loader = await self.start()
        mod = loader.fy.use("fy_protected")
        cfg = json.loads(self.cfg.read_text())
        cfg["update"] = {"write": "1.1.0", "wait": 1.0, "out": "done"}
        self.cfg.write_text(json.dumps(cfg))
        with mock.patch.object(mod, "HELPER_S", 0.1), mock.patch.object(subprocess.Popen, "kill", side_effect=PermissionError(1, "not permitted")):
            r = await loader.core("update", "rel")
        self.assertEqual(r, {"ok": "rel", "version": "1.1.0"})

    async def test_a_slow_helper_that_can_be_stopped_says_it_took_too_long(self):
        loader = await self.start()
        mod = loader.fy.use("fy_protected")
        cfg = json.loads(self.cfg.read_text())
        cfg["update"] = {"write": "1.1.0", "wait": 30}
        self.cfg.write_text(json.dumps(cfg))
        with mock.patch.object(mod, "HELPER_S", 0.2):
            r = await loader.core("update", "rel")
        self.assertIn("took longer than 3 minutes", r["error"])

    def beside(self, loader, name):
        """Moves the plugin to a folder of the person's own, linked into Framey."""
        home = loader.home / "dev"
        home.mkdir()
        target = home / "Fan Control"
        loader.dir.rename(target)
        loader.dir.symlink_to(target, target_is_directory=True)
        return target, home / name

    @unittest.skipUnless(os.name == "posix", "directory links require POSIX in this fixture")
    async def test_a_persons_own_folder_beside_a_linked_plugin_is_never_touched(self):
        for name in (".old-Fan Control", ".hold-Fan Control", ".stage-Fan Control", ".stage-Fan Control.kept"):
            with self.subTest(name):
                loader = await self.start()
                target, own = self.beside(loader, name)
                own.mkdir()
                (own / "notes.txt").write_text("mine")
                before = self.tree(target.parent)
                r = await loader.core("update", "rel")
                self.assertEqual(self.tree(target.parent), before)
                self.assertEqual(r["code"], "not_framey", r)
                self.assertIn(name, r["error"])
                self.assertIn("did not make", r["error"])
                self.assertEqual(self.sudo_calls(), [])

    @unittest.skipUnless(os.name == "posix", "directory links require POSIX in this fixture")
    async def test_a_link_or_a_file_with_a_waiting_name_beside_a_linked_plugin_is_refused(self):
        for make in ("link", "file"):
            with self.subTest(make):
                loader = await self.start()
                target, own = self.beside(loader, ".hold-Fan Control")
                if make == "link":
                    elsewhere = loader.home / "elsewhere"
                    shutil.copytree(target, elsewhere)
                    own.symlink_to(elsewhere, target_is_directory=True)
                else:
                    own.write_text("mine")
                before = self.tree(target)
                self.assertEqual((await loader.core("update", "rel"))["code"], "not_framey")
                self.assertTrue(os.path.lexists(own))
                self.assertEqual(self.tree(target), before)

    @unittest.skipUnless(os.name == "posix", "directory links require POSIX in this fixture")
    async def test_a_copy_framey_kept_beside_a_linked_plugin_does_not_stop_updates(self):
        loader = await self.start()
        target, old = self.beside(loader, ".old-Fan Control")
        shutil.copytree(target, old)
        (old / "plugin.json").write_text(meta("0.9.0", loader.priv))
        self.assertEqual(await loader.core("update", "rel"), {"ok": "rel", "version": "1.1.0"})
        self.assertEqual(json.loads((old / "plugin.json").read_text())["version"], "1.0.0")
        # The copy before that may hold the person's own work, so it gets a plain name and stays.
        beside = {p.name: json.loads((p / "plugin.json").read_text())["version"] for p in target.parent.iterdir()}
        self.assertEqual(beside, {".old-Fan Control": "1.0.0", "Fan Control": "1.1.0", "Fan Control.kept.before-framey": "0.9.0"})

    @unittest.skipUnless(os.name == "posix", "directory links require POSIX in this fixture")
    async def test_a_power_cut_while_a_linked_plugin_unpacks_does_not_block_later_updates(self):
        loader = await self.start()
        target, stage = self.beside(loader, ".stage-Fan Control")
        half = loader.base / "half"
        real = tarfile.TarFile.extractfile

        def cut(tar, member):
            # Only once something is unpacked: Framey may clear an empty folder without its mark.
            if not half.exists() and stage.is_dir() and any(p.name != ".version" for p in stage.iterdir()):
                shutil.copytree(stage, half)
            return real(tar, member)

        with mock.patch.object(tarfile.TarFile, "extractfile", cut):
            self.assertEqual((await loader.core("update", "rel"))["ok"], "rel")
        self.assertEqual(await loader.core("rollback", "rel"), {"ok": "rel"})
        shutil.copytree(half, stage)
        self.assertEqual(await loader.core("update", "rel"), {"ok": "rel", "version": "1.1.0"})
        self.assertFalse(stage.exists())

    @unittest.skipUnless(os.name == "posix", "directory links require POSIX in this fixture")
    async def test_a_power_cut_at_any_point_of_deleting_an_old_copy_does_not_block_later_updates(self):
        loader = await self.start()
        target, old = self.beside(loader, ".old-Fan Control")
        shutil.copytree(target, old)
        (old / ".version").write_text("0.9.0")
        cuts, place = [], target.parent
        one, tree = pathlib.Path.unlink, shutil.rmtree

        def snap():
            # The protected part is outside the folder, so what it said at this moment is kept too.
            cuts.append((loader.base / ("cut%d" % len(cuts)), loader.marker.read_text()))
            shutil.copytree(place, cuts[-1][0])

        def unlink(path, *a, **k):
            one(path, *a, **k)
            if place in path.parents:
                snap()

        def rmtree(path, *a, **k):
            # The system may delete in any order, so the worst is assumed: .version goes first.
            if place in pathlib.Path(path).parents and (pathlib.Path(path) / ".version").exists():
                one(pathlib.Path(path) / ".version")
                snap()
            return tree(path, *a, **k)

        with mock.patch.object(pathlib.Path, "unlink", unlink), mock.patch.object(shutil, "rmtree", rmtree):
            self.assertEqual((await loader.core("update", "rel")).get("ok"), "rel")
        self.assertGreater(len(cuts), 2)
        for cut, marker in cuts:
            with self.subTest(sorted(str(p.relative_to(cut)) for p in cut.rglob("*"))):
                shutil.rmtree(place)
                shutil.copytree(cut, place)
                loader.marker.write_text(marker)
                loader.fy.recover()
                # Cut after the swap: the new files wait for the protected step, and that must finish.
                waiting = loader.fy.pending("rel")
                self.assertEqual(bool(waiting), marker != json.loads((target / "plugin.json").read_text())["version"])
                reply = await loader.core("retry" if waiting else "update", "rel")
                self.assertTrue(reply.get("ok") == "rel" or reply.get("current"), reply)

    async def test_a_checkout_is_refused_in_true_words_before_anything_is_downloaded(self):
        for linked in (True, False):
            with self.subTest(linked=linked):
                loader = await self.start()
                target = self.beside(loader, "unused")[0] if linked else loader.dir
                (target / ".git").mkdir()
                before = self.tree(target)
                reply = await loader.core("update", "rel")
                self.assertIn("git checkout", reply["error"])
                self.assertIn("nothing was changed", reply["error"])
                self.assertIn("Update it with git", reply["error"])
                self.assertEqual(reply["code"], "checkout")
                self.assertEqual(self.tree(target), before)
                self.assertFalse([url for url in loader.net.calls if url.startswith(DL)])
                if linked:
                    # The message says that removing it here takes only the link away.
                    self.assertEqual((await loader.core("uninstall", "rel")).get("ok"), True)
                    self.assertEqual(self.tree(target), before)

    async def test_only_the_swap_keeps_other_changes_waiting_and_the_plugin_is_looked_at_again(self):
        changes = {
            "nothing": lambda loader: None,
            "removed": lambda loader: shutil.rmtree(loader.dir),
            "changed": lambda loader: (loader.dir / ".version").write_text("2" * 40),
            "frozen": lambda loader: loader.fy.save({**loader.fy.settings(), "modules": {"frozen": {"rel": {"at": 1, "version": "1.0.0"}}}}),
        }
        for what, change in changes.items():
            with self.subTest(what):
                loader = await self.start()
                fetch, swap, settle = loader.fy.fetch, loader.fy.stage_swap, loader.fy.use("fy_protected").settle
                held = {}

                def while_downloading(url, *a, **k):
                    if url == DL + "relpkg.tar.gz":
                        held["download"] = loader.fy.LOCK.locked()
                        change(loader)
                    return fetch(url, *a, **k)

                def swapping(*a, **k):
                    held["swap"] = loader.fy.LOCK.locked()
                    return swap(*a, **k)

                async def settling(*a):
                    held["protected step"] = loader.fy.LOCK.locked()
                    return await settle(*a)

                with mock.patch.object(loader.fy, "fetch", while_downloading), mock.patch.object(loader.fy, "stage_swap", swapping), mock.patch.object(loader.fy.use("fy_protected"), "settle", settling):
                    reply = await loader.core("update", "rel")
                if what == "nothing":
                    self.assertEqual(reply.get("ok"), "rel", reply)
                    self.assertEqual(held, {"download": False, "swap": True, "protected step": True})
                else:
                    self.assertEqual(reply.get("code"), what, reply)
                    self.assertEqual(held, {"download": False})
                    self.assertEqual(self.sudo_calls(), [])

    async def half_finished(self):
        loader = await self.start()
        cfg = json.loads(self.cfg.read_text())
        cfg["update"] = {"write": "1.0.5"}
        self.cfg.write_text(json.dumps(cfg))
        self.assertIn("Partial update", (await loader.core("update", "rel"))["error"])
        cfg["update"] = {"write": "1.1.0"}
        self.cfg.write_text(json.dumps(cfg))
        return loader

    @contextlib.contextmanager
    def damaged(self, loader, *names):
        """Framey starts again with these files missing."""

        def forget():
            for name in ("fy_updates", "fy_protected"):
                loader.fy.MODS.pop(name, None)
            loader.fy.updates = None

        parts = [n for n in sys.modules if n.startswith(("fy_update", "fy_protected"))]
        fresh = {n: m for n, m in sys.modules.items() if n not in parts}
        with mock.patch.dict(sys.modules, {**fresh, **dict.fromkeys(names)}, clear=True):
            forget()
            yield
        forget()

    async def test_a_half_finished_update_can_be_undone_or_finished_with_any_update_file_broken(self):
        files = sorted(p.stem for p in HERE.parent.glob("fy_update*.py"))
        self.assertIn("fy_update_words", files)
        for broken in (["fy_update_words"], ["fy_update_base"], ["fy_update_keep"], files):
            for step, result, code in (("rollback", {"ok": "rel"}, "OLD"), ("retry", {"ok": "rel", "version": "1.1.0"}, "NEW")):
                with self.subTest(step, broken=broken):
                    loader = await self.half_finished()
                    with self.damaged(loader, *broken):
                        self.assertEqual(await loader.core(step, "rel"), result)
                    self.assertEqual((loader.dir / "main.js").read_text(), code)
                    self.assertIsNone(loader.fy.pending("rel"))

    async def test_a_protected_update_with_a_broken_part_says_so_and_changes_nothing(self):
        for broken in ("fy_update_words", "fy_update_base", "fy_update_keep"):
            with self.subTest(broken):
                loader = await self.start()
                before = self.tree(loader.dir)
                with self.damaged(loader, broken):
                    r = await loader.core("update", "rel")
                self.assertEqual(r["code"], "unavailable", r)
                self.assertIn("Update Framey in Settings", r["error"])
                self.assertTrue(self.untouched(loader, before))
                self.assertEqual(self.sudo_calls(), [])

    async def test_a_frozen_protected_plugin_is_left_alone(self):
        loader = await self.start()
        await loader.core("mod_freeze", {"id": "rel", "frozen": True})
        before, calls = self.tree(loader.dir), len(loader.net.calls)
        r = await loader.core("update", "rel")
        self.assertEqual(r["code"], "frozen", r)
        self.assertIn("Unfreeze", r["error"])
        self.assertTrue(self.untouched(loader, before))
        self.assertEqual((self.sudo_calls(), len(loader.net.calls)), ([], calls))

    async def test_freezing_never_stops_a_half_finished_update_from_being_finished_or_undone(self):
        for step in ("retry", "rollback"):
            with self.subTest(step):
                loader = await self.half_finished()
                await loader.core("mod_freeze", {"id": "rel", "frozen": True})
                self.assertEqual((await loader.core(step, "rel")).get("ok"), "rel")
                self.assertIsNone(loader.fy.pending("rel"))


if __name__ == "__main__":
    unittest.main()
