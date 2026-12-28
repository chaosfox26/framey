"""An update that fails or is cut off never loses a working version. Runs the real loader code."""

import base64
import errno
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

INSTALLED, NEW, OLDER = "1" * 40, "2" * 40, "0" * 40
FILES = ("main.js", "data.txt", "plugin.json")


def meta(version, **extra):
    return json.dumps({"id": "a", "name": "A", "version": version, "short": "s", "source": "https://github.com/o/a", **extra})


def whole(folder):
    """The version of a complete plugin folder, or None when a file is missing or from another version."""
    try:
        version = json.loads((folder / "plugin.json").read_text())["version"]
        good = all((folder / name).read_text() == name + " " + version for name in FILES[:2])
    except (OSError, ValueError):
        return None
    return version if good else None


class SafetyBase(unittest.IsolatedAsyncioTestCase):
    async def start(self, kept="0.9.0"):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        self.plugins = loader.plugins
        self.live, self.old = loader.plugins / "a", loader.plugins / ".old-a"
        self.put(self.live, "1.0.0", INSTALLED)
        if kept:
            self.put(self.old, kept, OLDER)
        loader.fy.load_backends()
        return loader

    def put(self, folder, version, sha):
        folder.mkdir()
        (folder / "plugin.json").write_text(meta(version))
        for name in FILES[:2]:
            (folder / name).write_text(name + " " + version)
        (folder / ".version").write_text(sha)
        (folder / ".source").write_text("https://github.com/o/a")

    def serve(self, loader, version, sha=NEW, ref="HEAD", files=None, **extra):
        loader.net.commit("o", "a", ref, sha)
        tree = {"plugin.json": meta(version, **extra), **{n: n + " " + version for n in FILES[:2]}, **(files or {})}
        loader.net.archive("o", "a", sha, H.mkzip(tree, top="a-" + sha))
        loader.net.json("o/a/contents/plugin.json?ref=" + sha, {"content": base64.b64encode(tree["plugin.json"].encode()).decode()})

    def versions(self):
        return whole(self.live), whole(self.old)

    def leftovers(self):
        return sorted(p.name for p in self.plugins.iterdir() if p.name.startswith("."))


class FailedUpdateTests(SafetyBase):
    async def test_a_full_disk_while_unpacking_keeps_both_versions(self):
        loader = await self.start()
        self.serve(loader, "1.1.0")

        def full(*_):
            def fill(stage):
                stage.mkdir()
                (stage / "main.js").write_text("half")
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

            return fill

        with mock.patch.object(loader.fy, "unpack", full):
            r = await loader.core("update", "a")
        self.assertIn("error", r)
        self.assertEqual(self.versions(), ("1.0.0", "0.9.0"))
        self.assertEqual(self.leftovers(), [".old-a"])
        self.assertEqual((await loader.core("update", "a"))["version"], "1.1.0")
        self.assertEqual(self.versions(), ("1.1.0", "1.0.0"))

    async def test_a_swap_that_cannot_finish_keeps_both_versions(self):
        loader = await self.start()
        self.serve(loader, "1.1.0")
        rename = Path.rename

        def refuse(path, target):
            if path.name == ".stage-a":
                raise OSError(errno.EIO, os.strerror(errno.EIO))
            return rename(path, target)

        with mock.patch.object(Path, "rename", refuse):
            self.assertIn("error", await loader.core("update", "a"))
        self.assertEqual(self.versions(), ("1.0.0", "0.9.0"))
        self.assertEqual(self.leftovers(), [".old-a"])

    async def test_a_new_version_that_does_not_start_leaves_both_versions_as_they_were(self):
        loader = await self.start()
        self.serve(loader, "1.1.0")

        async def broken(pid):
            return "it stopped"

        with mock.patch.object(loader.fy, "backend_check", broken, create=True), mock.patch.object(type(loader.fy.host), "backend_check", staticmethod(broken), create=True):
            r = await loader.core("update", "a")
        self.assertEqual(r.get("code"), "start_failed")
        self.assertEqual(self.versions(), ("1.0.0", "0.9.0"))
        self.assertEqual(self.leftovers(), [".old-a"])

    async def test_a_new_commit_with_the_same_version_keeps_the_copy_it_replaced(self):
        loader = await self.start()
        self.serve(loader, "1.0.0")
        self.assertEqual((await loader.core("update", "a"))["version"], "1.0.0")
        self.assertEqual((self.live / ".version").read_text(), NEW)
        self.assertEqual((self.old / ".version").read_text(), INSTALLED)
        self.assertEqual(self.leftovers(), [".old-a"])


class RepairTests(SafetyBase):
    async def repairable(self):
        loader = await self.start()
        self.serve(loader, "1.0.0", sha=INSTALLED)
        self.settings = loader.fy.dirs("a").config
        self.settings.mkdir(parents=True)
        (self.settings / "settings.json").write_text("{}")
        return loader

    async def test_a_repair_that_can_neither_finish_nor_undo_keeps_the_current_version(self):
        loader = await self.repairable()
        rename = Path.rename

        def refuse(path, target):
            if Path(target).name == "a":
                raise OSError(errno.EIO, os.strerror(errno.EIO))
            return rename(path, target)

        with mock.patch.object(Path, "rename", refuse):
            self.assertIn("error", await loader.core("repair", {"id": "a"}))
        loader.fy.recover()
        self.assertEqual(self.versions(), ("1.0.0", "0.9.0"))

    async def test_a_reset_that_does_not_start_puts_the_settings_back(self):
        loader = await self.repairable()

        async def broken(pid):
            self.assertFalse((self.settings / "settings.json").exists())
            self.settings.mkdir(exist_ok=True)
            (self.settings / "settings.json").write_text("made by the failed start")
            return "it stopped"

        with mock.patch.object(loader.fy, "backend_check", broken, create=True), mock.patch.object(type(loader.fy.host), "backend_check", staticmethod(broken), create=True):
            r = await loader.core("repair", {"id": "a", "reset": True, "confirm": True})
        self.assertEqual(r.get("code"), "start_failed")
        self.assertEqual((self.settings / "settings.json").read_text(), "{}")
        self.assertEqual(sorted(p.name for p in self.settings.parent.iterdir()), ["a"])

    async def reset(self, loader):
        return await loader.core("repair", {"id": "a", "reset": True, "confirm": True})

    async def test_a_power_cut_while_a_reset_deletes_the_settings_never_brings_back_half_of_them(self):
        loader = await self.repairable()
        (self.settings / "more.json").write_text("{}")
        copy, remove = loader.base / "cut", shutil.rmtree

        def cut(path, *a, **k):
            if (Path(path) / "more.json").exists():
                (Path(path) / "more.json").unlink()
                shutil.copytree(self.settings.parent, copy)
            return remove(path, *a, **k)

        with mock.patch.object(shutil, "rmtree", cut):
            self.assertEqual((await self.reset(loader)).get("ok"), "a")
        remove(self.settings.parent)
        shutil.copytree(copy, self.settings.parent)
        loader.fy.recover()
        self.assertEqual([p.name for p in self.settings.parent.rglob("*") if p.is_file()], [])

    async def test_a_reset_works_beside_something_an_earlier_reset_left(self):
        loader = await self.repairable()
        left = self.settings.with_name(".drop-a")
        left.mkdir()
        (left / "settings.json").write_text("older")
        self.assertEqual((await self.reset(loader)).get("ok"), "a")
        self.assertEqual([p.name for p in self.settings.parent.rglob("*") if p.is_file()], [])


class UpdateRuleTests(SafetyBase):
    async def refused(self, loader, method, arg, code):
        r = await loader.core(method, arg)
        self.assertEqual(r.get("code"), code, r)
        self.assertEqual(self.versions(), ("1.0.0", "0.9.0"))
        self.assertEqual(self.leftovers(), [".old-a"])
        return r

    async def test_update_never_goes_back_to_an_older_version_without_asking(self):
        loader = await self.start()
        self.serve(loader, "0.5.0")
        r = await self.refused(loader, "update", "a", "downgrade")
        self.assertIn("0.5.0", r["error"])
        self.assertIn("Versions", r["error"])

    async def test_a_version_that_cannot_be_compared_is_not_called_older(self):
        for version in ("", "1.2.0.1.5"):
            with self.subTest(version):
                loader = await self.start()
                self.serve(loader, version)
                r = await self.refused(loader, "update", "a", "not_comparable")
                self.assertNotIn("older", r["error"])
                self.assertIn("cannot", r["error"])
                self.assertIn("1.0.0", r["error"])
                ask = await loader.core("ver_install", {"id": "a", "tag": NEW})
                self.assertNotIn("older", ask["confirm"])
                self.assertNotIn("Going back", ask["confirm"])

    async def test_a_decky_statement_in_a_package_is_kept_but_never_becomes_framey_own_record(self):
        loader = await self.start()
        claim = json.dumps({"format": "decky", "sha256": "f" * 64, "commit": "9" * 40, "source": "https://github.com/x/y", "version": "9.9.9", "original_files": {}})
        self.serve(loader, "1.1.0", files={"decky-provenance.json": claim})
        allowed = mock.patch.object(loader.fy, "runtime_allows", lambda meta: True)
        with allowed, mock.patch.object(type(loader.fy.host), "runtime_allows", staticmethod(lambda meta: True), create=True):
            r = await loader.core("update", "a")
        self.assertEqual(r, {"ok": "a", "version": "1.1.0"})
        self.assertEqual((self.live / "decky-provenance.json").read_text(), claim)
        self.assertEqual((self.live / ".version").read_text(), NEW)
        self.assertEqual((self.live / ".source").read_text(), "https://github.com/o/a")
        identity = json.loads((self.live / ".identity.json").read_text())
        self.assertEqual((identity["commit"], identity["source"]), (NEW, "o/a"))
        self.assertFalse((self.live / ".catalog.json").exists())
        shown = json.dumps(await loader.core("list"))
        for word in ("9.9.9", "f" * 64, "9" * 40, "x/y"):
            self.assertNotIn(word, shown)

    async def test_update_leaves_a_frozen_plugin_alone(self):
        loader = await self.start()
        self.serve(loader, "1.1.0")
        await loader.core("mod_freeze", {"id": "a", "frozen": True})
        calls = len(loader.net.calls)
        await self.refused(loader, "update", "a", "frozen")
        self.assertEqual(len(loader.net.calls), calls)

    async def test_update_may_still_add_a_version_number_to_a_plugin_without_one(self):
        loader = await self.start()
        (self.live / "plugin.json").write_text(json.dumps({"id": "a", "name": "A"}))
        self.serve(loader, "1.1.0")
        self.assertEqual((await loader.core("update", "a"))["version"], "1.1.0")

    async def test_an_ordinary_plugin_cannot_become_a_protected_one_unsigned(self):
        loader = await self.start()
        self.serve(loader, "1.1.0", privileged={"installed": "/etc/made-up/.version", "helper": "/etc/made-up/helper"})
        await self.refused(loader, "update", "a", "protected")
        await self.refused(loader, "ver_install", {"id": "a", "tag": NEW}, "protected")

    async def test_a_package_cannot_bring_framey_own_records(self):
        loader = await self.start()
        self.serve(loader, "1.1.0", files={".catalog.json": "{}", ".source": "https://github.com/x/y", ".version": "9" * 40})
        self.assertEqual((await loader.core("update", "a"))["version"], "1.1.0")
        self.assertFalse((self.live / ".catalog.json").exists())
        self.assertEqual((self.live / ".source").read_text(), "https://github.com/o/a")
        self.assertEqual((self.live / ".version").read_text(), NEW)

    async def test_a_release_github_marks_as_prerelease_needs_the_prerelease_channel(self):
        loader = await self.start()
        self.serve(loader, "2.0.0", ref="v2.0.0")
        loader.net.json("o/a/releases/tags/v2.0.0", {"tag_name": "v2.0.0", "prerelease": True})
        await self.refused(loader, "ver_install", {"id": "a", "tag": "v2.0.0"}, "prerelease")


class PowerCutTests(SafetyBase):
    """Copies the plugin folder after every change on disk, then starts from each copy."""

    async def cuts(self, loader, run):
        found, base = [], loader.base / "cuts"
        base.mkdir()

        def snap(what):
            copy = base / str(len(found))
            shutil.copytree(self.plugins, copy)
            found.append((what, copy))

        rename, remove, write = Path.rename, shutil.rmtree, Path.write_text

        def renamed(path, target):
            r = rename(path, target)
            snap("renamed %s to %s" % (path.name, Path(target).name))
            return r

        def removed(path, *a, **k):
            path = Path(path)
            there = path.parent == self.plugins and path.exists()
            if there:
                (path / "main.js").unlink(missing_ok=True)
                snap("half removed " + path.name)
            r = remove(path, *a, **k)
            if there:
                snap("removed " + path.name)
            return r

        def written(path, *a, **k):
            r = write(path, *a, **k)
            if path.parent.name == ".stage-a":
                snap("wrote " + path.name)
            return r

        with mock.patch.object(Path, "rename", renamed), mock.patch.object(shutil, "rmtree", removed), mock.patch.object(Path, "write_text", written):
            result = await run()
        self.assertGreater(len(found), 5)
        return result, found

    def restart_from(self, loader, copy):
        shutil.rmtree(self.plugins)
        shutil.copytree(copy, self.plugins)
        loader.fy.recover()
        return self.versions()

    async def check(self, loader, run, new):
        result, found = await self.cuts(loader, run)
        for what, copy in found:
            with self.subTest(cut=what):
                live, old = self.restart_from(loader, copy)
                self.assertIn(live, ("1.0.0", new))
                if live != "1.0.0":
                    self.assertEqual(old, "1.0.0")
                self.assertIn(self.leftovers(), ([], [".old-a"]))
        return result

    async def test_a_power_cut_at_any_step_of_an_update_leaves_a_working_plugin(self):
        loader = await self.start()
        self.serve(loader, "1.1.0")
        r = await self.check(loader, lambda: loader.core("update", "a"), "1.1.0")
        self.assertEqual(r["version"], "1.1.0")

    async def test_a_power_cut_while_a_failing_update_unpacks_keeps_the_kept_copy(self):
        loader = await self.start()
        self.serve(loader, "1.1.0")
        _, found = await self.cuts(loader, lambda: loader.core("update", "a"))
        for what, copy in found:
            if what.startswith("wrote"):
                with self.subTest(cut=what):
                    self.assertEqual(self.restart_from(loader, copy), ("1.0.0", "0.9.0"))


if __name__ == "__main__":
    unittest.main()
