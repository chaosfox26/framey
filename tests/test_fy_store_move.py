"""Settings snapshots, moving old data and deleting a plugin's folders."""

import errno
import os
import unittest
from pathlib import Path
from unittest import mock

from store_fixture import Base, DIRLINKS, DIRLINK_ONLY, SYMLINKS, SYMLINK_ONLY, link_dir
import fy_store


class SnapshotTest(Base):
    def test_snapshot_restore_drop(self):
        cfg = self.dirs.config
        self.assertIsNone(fy_store.snapshot_settings(cfg))
        self.assertFalse(fy_store.restore_snapshot(cfg))
        s = fy_store.Settings(cfg / "settings.json")
        s.set("a", 1)
        snap = fy_store.snapshot_settings(cfg)
        self.assertEqual(snap, cfg / "settings.json.premigrate")
        s.set("a", 2)
        s.set("b", 3)
        self.assertEqual(fy_store.read_json(snap), {"a": 1})
        self.assertTrue(fy_store.restore_snapshot(cfg))
        self.assertEqual(s.all(), {"a": 1})
        self.assertTrue(snap.exists())
        s.set("a", 9)
        self.assertEqual(fy_store.snapshot_settings(cfg), snap)
        self.assertEqual(fy_store.read_json(snap), {"a": 1})
        fy_store.drop_snapshot(cfg)
        fy_store.drop_snapshot(cfg)
        self.assertFalse(snap.exists())
        fy_store.snapshot_settings(cfg)
        self.assertEqual(fy_store.read_json(snap), {"a": 9})
        fy_store.drop_snapshot(cfg)
        self.assertFalse(fy_store.restore_snapshot(cfg))
        self.assertEqual(self.names(cfg), ["settings.json"])


class RetrySnapshotTest(Base):
    def test_a_retry_keeps_the_original_snapshot_and_restore_brings_it_back(self):
        cfg = self.dirs.config
        s = fy_store.Settings(cfg / "settings.json")
        s.update({"old_key": 1, "keep": 2})
        snap = fy_store.snapshot_settings(cfg)
        s.delete("old_key")
        s.set("half_migrated", True)
        self.assertEqual(fy_store.snapshot_settings(cfg), snap)
        self.assertEqual(fy_store.read_json(snap), {"old_key": 1, "keep": 2})
        self.assertTrue(fy_store.restore_snapshot(cfg))
        self.assertEqual(s.all(), {"old_key": 1, "keep": 2})
        self.assertEqual(fy_store.read_json(snap), {"old_key": 1, "keep": 2})
        self.assertEqual(self.names(cfg), ["settings.json", "settings.json.premigrate"])


class PurgeTest(Base):
    def fill(self):
        for name in fy_store.Dirs._fields:
            d = Path(getattr(self.dirs, name))
            fy_store.ensure(d)
            (d / "f.txt").write_text(name)
            (d / "sub").mkdir()
            (d / "sub" / "g.txt").write_text(name)

    def test_purge_all(self):
        self.fill()
        r = fy_store.purge(self.dirs)
        self.assertEqual(sorted(r["removed"]), ["config", "data", "logs", "runtime"])
        self.assertEqual(r["failed"], [])
        for name in fy_store.Dirs._fields:
            self.assertFalse(Path(getattr(self.dirs, name)).exists())
        self.assertTrue(self.dirs.config.parent.is_dir())
        self.assertEqual(fy_store.purge(self.dirs), {"removed": [], "failed": []})

    def test_purge_subset_and_unknown(self):
        self.fill()
        r = fy_store.purge(self.dirs, ("logs", "bogus"))
        self.assertEqual(r["removed"], ["logs"])
        self.assertEqual(r["failed"], [{"name": "bogus", "reason": "unknown"}])
        self.assertTrue(self.dirs.data.exists())

    def test_purge_leaves_siblings(self):
        self.fill()
        other = fy_store.dirs("other", home=self.home, runtime_base=self.run_base)
        for name in fy_store.Dirs._fields:
            fy_store.ensure(getattr(other, name))
        fy_store.purge(self.dirs)
        for name in fy_store.Dirs._fields:
            self.assertTrue(Path(getattr(other, name)).is_dir())

    def test_purge_refuses_foreign_layouts(self):
        self.home.mkdir()
        victim = self.tmp / "documents"
        victim.mkdir()
        (victim / "keep.txt").write_text("keep")
        ok = fy_store.Dirs(victim, victim, victim, victim)
        r = fy_store.purge(ok)
        self.assertEqual(r["removed"], [])
        self.assertEqual(len(r["failed"]), 4)
        self.assertTrue((victim / "keep.txt").exists())
        for forged in (self.home, self.tmp, Path(self.tmp.anchor or "/")):
            r = fy_store.purge(fy_store.Dirs(forged, forged, forged, forged))
            self.assertEqual(r["removed"], [])
            self.assertTrue(forged.exists())

    def test_purge_refuses_wrong_depth_for_config(self):
        d = self.home / "framey" / "demo"
        d.mkdir(parents=True)
        r = fy_store.purge(fy_store.Dirs(d, d, d, d), ("config",))
        self.assertEqual(r["failed"], [{"name": "config", "reason": "bad_path"}])
        self.assertTrue(d.exists())

    def test_purge_refuses_regular_file(self):
        fy_store.ensure(self.dirs.data.parent)
        self.dirs.data.write_text("not a dir")
        r = fy_store.purge(self.dirs, ("data",))
        self.assertEqual(r["failed"], [{"name": "data", "reason": "not_directory"}])
        self.assertTrue(self.dirs.data.exists())

    @unittest.skipUnless(DIRLINKS, DIRLINK_ONLY)
    def test_purge_refuses_symlinked_plugin_dir(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "precious.txt").write_text("x")
        fy_store.ensure(self.dirs.data.parent)
        link_dir(outside, self.dirs.data)
        r = fy_store.purge(self.dirs, ("data",))
        self.assertEqual(r["removed"], [])
        self.assertEqual(r["failed"], [{"name": "data", "reason": "symlink"}])
        self.assertTrue((outside / "precious.txt").exists())

    @unittest.skipUnless(DIRLINKS, DIRLINK_ONLY)
    def test_purge_refuses_symlinked_parent(self):
        outside = self.tmp / "outside"
        (outside / "demo").mkdir(parents=True)
        (outside / "demo" / "precious.txt").write_text("x")
        self.dirs.data.parent.parent.mkdir(parents=True)
        link_dir(outside, self.dirs.data.parent)
        r = fy_store.purge(self.dirs, ("data",))
        self.assertEqual(r["failed"], [{"name": "data", "reason": "symlink"}])
        self.assertTrue((outside / "demo" / "precious.txt").exists())

    @unittest.skipUnless(DIRLINKS, DIRLINK_ONLY)
    def test_purge_refuses_symlinked_grandparent_for_config(self):
        outside = self.tmp / "outside"
        (outside / "plugins" / "demo").mkdir(parents=True)
        (outside / "plugins" / "demo" / "precious.txt").write_text("x")
        self.dirs.config.parent.parent.parent.mkdir(parents=True)
        link_dir(outside, self.dirs.config.parent.parent)
        r = fy_store.purge(self.dirs, ("config",))
        self.assertEqual(r["failed"], [{"name": "config", "reason": "symlink"}])
        self.assertTrue((outside / "plugins" / "demo" / "precious.txt").exists())

    @unittest.skipUnless(DIRLINKS, DIRLINK_ONLY)
    def test_purge_does_not_follow_links_inside(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "precious.txt").write_text("x")
        fy_store.ensure(self.dirs.data)
        link_dir(outside, self.dirs.data / "link")
        if SYMLINKS:
            os.symlink(outside / "precious.txt", self.dirs.data / "flink")
        r = fy_store.purge(self.dirs, ("data",))
        self.assertEqual(r["removed"], ["data"])
        self.assertTrue((outside / "precious.txt").exists())

    @unittest.skipUnless(DIRLINKS, DIRLINK_ONLY)
    def test_clean_tmp_ignores_symlinked_runtime(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "tmp-keep").write_text("x")
        link = self.tmp / "rtlink"
        link_dir(outside, link)
        self.assertEqual(fy_store.clean_tmp(link), 0)
        self.assertTrue((outside / "tmp-keep").exists())

    def test_clean_tmp(self):
        rt = fy_store.ensure(self.dirs.runtime)
        (rt / "tmp-a").write_text("x")
        (rt / "tmp-dir").mkdir()
        (rt / "tmp-dir" / "f").write_text("x")
        (rt / "keep.sock").write_text("x")
        (rt / "tmpnot").write_text("x")
        self.assertEqual(fy_store.clean_tmp(rt), 2)
        self.assertEqual(self.names(rt), ["keep.sock", "tmpnot"])
        self.assertEqual(fy_store.clean_tmp(rt), 0)
        self.assertEqual(fy_store.clean_tmp(self.tmp / "absent"), 0)


class MigrateMoveTest(Base):
    def test_move_file_idempotent(self):
        src = self.tmp / "old" / "a.json"
        src.parent.mkdir()
        src.write_text("data")
        dst = self.tmp / "new" / "deep" / "a.json"
        self.assertEqual(fy_store.migrate_move(src, dst), {"moved": True, "reason": "ok"})
        self.assertEqual(dst.read_text(), "data")
        self.assertFalse(src.exists())
        again = fy_store.migrate_move(src, dst)
        self.assertEqual(again, {"moved": False, "reason": "missing_source"})
        self.assertEqual(dst.read_text(), "data")

    def test_move_never_overwrites_by_default(self):
        src = self.tmp / "a"
        dst = self.tmp / "b"
        src.write_text("new")
        dst.write_text("mine")
        self.assertEqual(fy_store.migrate_move(src, dst), {"moved": False, "reason": "exists"})
        self.assertEqual((src.read_text(), dst.read_text()), ("new", "mine"))
        self.assertEqual(fy_store.migrate_move(src, dst, overwrite=True)["moved"], True)
        self.assertEqual(dst.read_text(), "new")
        self.assertFalse(src.exists())

    def test_move_directory_and_refuse_directory_overwrite(self):
        src = self.tmp / "d1"
        (src / "x").mkdir(parents=True)
        (src / "x" / "f").write_text("1")
        dst = self.tmp / "d2"
        self.assertTrue(fy_store.migrate_move(src, dst)["moved"])
        self.assertEqual((dst / "x" / "f").read_text(), "1")
        other = self.tmp / "d3"
        other.mkdir()
        (other / "g").write_text("2")
        self.assertEqual(fy_store.migrate_move(other, dst, overwrite=True), {"moved": False, "reason": "exists"})
        self.assertEqual((dst / "x" / "f").read_text(), "1")

    def test_move_same_file(self):
        f = self.tmp / "f"
        f.write_text("x")
        self.assertEqual(fy_store.migrate_move(f, f), {"moved": False, "reason": "same"})
        self.assertEqual(f.read_text(), "x")

    @unittest.skipUnless(SYMLINKS, SYMLINK_ONLY)
    def test_move_refuses_symlink_source(self):
        t = self.tmp / "t"
        t.write_text("x")
        link = self.tmp / "l"
        os.symlink(t, link)
        self.assertEqual(fy_store.migrate_move(link, self.tmp / "z"), {"moved": False, "reason": "link"})
        self.assertTrue(link.is_symlink())

    def test_cross_device_fallback_copies_verifies_and_removes(self):
        src = self.tmp / "a.bin"
        src.write_bytes(b"0123456789")
        dst = self.tmp / "dest" / "a.bin"
        real = os.replace
        calls = []

        def fake(a, b):
            calls.append((str(a), str(b)))
            if str(a) == str(src):
                raise OSError(errno.EXDEV, "cross-device")
            return real(a, b)

        with mock.patch.object(fy_store.os, "replace", fake):
            r = fy_store.migrate_move(src, dst)
        self.assertEqual(r, {"moved": True, "reason": "ok"})
        self.assertEqual(dst.read_bytes(), b"0123456789")
        self.assertFalse(src.exists())
        self.assertEqual(self.names(dst.parent), ["a.bin"])

    def test_cross_device_directory(self):
        src = self.tmp / "tree"
        (src / "a" / "b").mkdir(parents=True)
        (src / "a" / "b" / "f").write_text("deep")
        (src / "top").write_text("t")
        dst = self.tmp / "moved"
        real = os.replace

        def fake(a, b):
            if str(a) == str(src):
                raise OSError(errno.EXDEV, "cross-device")
            return real(a, b)

        with mock.patch.object(fy_store.os, "replace", fake):
            self.assertTrue(fy_store.migrate_move(src, dst)["moved"])
        self.assertEqual((dst / "a" / "b" / "f").read_text(), "deep")
        self.assertFalse(src.exists())

    def test_crash_midway_leaves_source_and_no_partial_destination(self):
        src = self.tmp / "a.bin"
        src.write_bytes(b"x" * 5000)
        dst = self.tmp / "dest" / "a.bin"
        real = os.replace

        def fake(a, b):
            if str(a) == str(src):
                raise OSError(errno.EXDEV, "cross-device")
            return real(a, b)

        def dying(fsrc, fdst, length=0):
            fdst.write(fsrc.read(1000))
            raise OSError(errno.EIO, "power cut")

        with mock.patch.object(fy_store.os, "replace", fake), mock.patch.object(fy_store.shutil, "copyfileobj", dying):
            r = fy_store.migrate_move(src, dst)
        self.assertFalse(r["moved"])
        self.assertTrue(r["reason"].startswith("error:"))
        self.assertEqual(src.read_bytes(), b"x" * 5000)
        self.assertFalse(dst.exists())
        self.assertEqual(self.names(dst.parent), [])
        with mock.patch.object(fy_store.os, "replace", fake):
            self.assertTrue(fy_store.migrate_move(src, dst)["moved"])
        self.assertEqual(dst.read_bytes(), b"x" * 5000)

    def test_legacy_part_file_is_preserved_as_unowned_data(self):
        src = self.tmp / "a.bin"
        src.write_bytes(b"good")
        dst = self.tmp / "dest" / "a.bin"
        dst.parent.mkdir()
        (dst.parent / "a.bin.fy-part").write_bytes(b"half")
        real = os.replace

        def fake(a, b):
            if str(a) == str(src):
                raise OSError(errno.EXDEV, "cross-device")
            return real(a, b)

        with mock.patch.object(fy_store.os, "replace", fake):
            self.assertTrue(fy_store.migrate_move(src, dst)["moved"])
        self.assertEqual(dst.read_bytes(), b"good")
        self.assertEqual(self.names(dst.parent), ["a.bin", "a.bin.fy-part"])
        self.assertEqual((dst.parent / "a.bin.fy-part").read_bytes(), b"half")

    def test_copy_verification_failure_is_reported(self):
        src = self.tmp / "a.bin"
        src.write_bytes(b"abcd")
        dst = self.tmp / "dest" / "a.bin"
        real = os.replace

        def fake(a, b):
            if str(a) == str(src):
                raise OSError(errno.EXDEV, "cross-device")
            return real(a, b)

        def short(fsrc, fdst, length=0):
            fdst.write(b"ab")

        with mock.patch.object(fy_store.os, "replace", fake), mock.patch.object(fy_store.shutil, "copyfileobj", short):
            r = fy_store.migrate_move(src, dst)
        self.assertEqual(r, {"moved": False, "reason": "error:EIO"})
        self.assertEqual(src.read_bytes(), b"abcd")
        self.assertFalse(dst.exists())


class MigrateKeysTest(Base):
    def test_rename_skip_and_idempotent(self):
        s = {"old": 1, "keep": 2, "a": 3, "b": 4}
        r = fy_store.migrate_keys(s, {"old": "new", "missing": "x", "a": "b", "keep": "keep"})
        self.assertEqual(r, {"renamed": [["old", "new"]]})
        self.assertEqual(s, {"new": 1, "keep": 2, "a": 3, "b": 4})
        self.assertEqual(fy_store.migrate_keys(s, {"old": "new", "a": "b"}), {"renamed": []})
        self.assertEqual(s, {"new": 1, "keep": 2, "a": 3, "b": 4})

    def test_bad_mapping(self):
        for bad in ([("a", "b")], {"a": 1}, {1: "b"}, {"": "b"}, {"a": "k" * 65}, {"k%d" % i: "v%d" % i for i in range(201)}):
            with self.assertRaises(ValueError, msg=repr(bad)[:40]):
                fy_store.migrate_keys({}, bad)


class CopyOnceTest(Base):
    def test_copies_once(self):
        src = self.tmp / "legacy.json"
        src.write_text("one")
        dst = self.tmp / "new" / "settings.json"
        self.assertTrue(fy_store.copy_once(src, dst, ".migrated-legacy"))
        self.assertEqual(dst.read_text(), "one")
        self.assertTrue((dst.parent / ".migrated-legacy").exists())
        dst.write_text("edited")
        src.write_text("two")
        self.assertFalse(fy_store.copy_once(src, dst, ".migrated-legacy"))
        self.assertEqual(dst.read_text(), "edited")
        dst.unlink()
        self.assertFalse(fy_store.copy_once(src, dst, ".migrated-legacy"))
        self.assertFalse(dst.exists())
        self.assertTrue(src.exists())

    def test_missing_source_writes_no_marker(self):
        dst = self.tmp / "new" / "x"
        self.assertFalse(fy_store.copy_once(self.tmp / "nope", dst, "m"))
        self.assertFalse((dst.parent / "m").exists())

    def test_existing_destination_is_never_overwritten_and_marker_completes(self):
        src = self.tmp / "s"
        src.write_text("src")
        dst = self.tmp / "d"
        dst.write_text("mine")
        self.assertFalse(fy_store.copy_once(src, dst, "m"))
        self.assertEqual(dst.read_text(), "mine")
        self.assertTrue((self.tmp / "m").exists())

    def test_crash_before_marker_is_completed_on_rerun(self):
        src = self.tmp / "s"
        src.write_text("src")
        dst = self.tmp / "out" / "d"
        real_open = os.open

        def fail_marker(path, flags, *args, **kwargs):
            if Path(path) == dst.parent / "m":
                raise OSError(errno.EIO, "x")
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.object(fy_store.os, "open", side_effect=fail_marker):
            with self.assertRaises(OSError):
                fy_store.copy_once(src, dst, "m")
        self.assertEqual(dst.read_text(), "src")
        self.assertFalse((dst.parent / "m").exists())
        self.assertFalse(fy_store.copy_once(src, dst, "m"))
        self.assertTrue((dst.parent / "m").exists())
        self.assertEqual(dst.read_text(), "src")

    def test_failed_copy_leaves_no_marker_or_partial(self):
        src = self.tmp / "s"
        src.write_text("src")
        dst = self.tmp / "out" / "d"

        def dying(fsrc, fdst, length=0):
            fdst.write(b"s")
            raise OSError(errno.EIO, "x")

        with mock.patch.object(fy_store.shutil, "copyfileobj", dying):
            with self.assertRaises(OSError):
                fy_store.copy_once(src, dst, "m")
        self.assertEqual(self.names(dst.parent), [])
        self.assertTrue(fy_store.copy_once(src, dst, "m"))

    def test_copies_directories(self):
        src = self.tmp / "sd"
        (src / "n").mkdir(parents=True)
        (src / "n" / "f").write_text("1")
        dst = self.tmp / "out" / "dd"
        self.assertTrue(fy_store.copy_once(src, dst, "m"))
        self.assertEqual((dst / "n" / "f").read_text(), "1")
        self.assertTrue(src.exists())

    def test_marker_name_rules(self):
        src = self.tmp / "s"
        src.write_text("x")
        for bad in ("", ".", "..", "a/b", "a\\b", "x" * 65, None, "a b", "..x"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                fy_store.copy_once(src, self.tmp / "d", bad)
        self.assertFalse((self.tmp / "d").exists())


if __name__ == "__main__":
    unittest.main()
