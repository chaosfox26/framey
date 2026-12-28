import hashlib
import io
import os
import sys
import tarfile
import unittest
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_pkg as pk
from pkg_fixture import POSIX, Tmp, tar_bytes, zip_bytes


def good_spec(archive, **over):
    spec = {"name": "tool", "version": "1.2.0", "platform": "linux-aarch64", "asset": "tool-linux-aarch64.tar.gz", "sha256": hashlib.sha256(archive).hexdigest(), "size": len(archive), "exec": ["tool"]}
    spec.update(over)
    return spec


class Companions(Tmp):
    def decl(self, **over):
        d = {"name": "tool", "version": "1.2.0", "platform": "linux-aarch64", "asset": "tool.tar.gz", "sha256": "b" * 64, "size": 10, "exec": ["tool"]}
        d.update(over)
        return d

    def test_companions_filter_by_platform_and_validity(self):
        m = {"companions": [self.decl(), self.decl(name="other", platform="linux-x86_64"), self.decl(name="bad", sha256="zz"), "junk", self.decl(name="tool", version="2.0.0")]}
        got = pk.companions(m, "linux-aarch64")
        self.assertEqual([c["name"] for c in got], ["tool"])
        self.assertEqual(got[0]["version"], "1.2.0")
        self.assertEqual([c["name"] for c in pk.companions(m, "linux-x86_64")], ["other"])
        self.assertEqual(pk.companions(m, "linux-riscv64"), [])
        for junk in (None, {}, {"companions": "x"}, {"companions": None}, [], "x", 5):
            self.assertEqual(pk.companions(junk, "linux-aarch64"), [])

    def test_companions_default_platform_is_this_machine(self):
        self.assertTrue(pk.PLATFORM.startswith("linux-"))
        got = pk.companions({"companions": [self.decl(platform=pk.PLATFORM)]})
        self.assertEqual(len(got), 1)

    def test_declaration_validation_table(self):
        bad = [
            {"name": "Tool"},
            {"name": ""},
            {"name": 5},
            {"name": "x" * 33},
            {"version": "banana"},
            {"version": None},
            {"platform": "windows-x86"},
            {"platform": "linux-"},
            {"platform": 5},
            {"asset": "../tool.tar.gz"},
            {"asset": "dir/tool.tar.gz"},
            {"asset": "tool.exe"},
            {"asset": "tool"},
            {"asset": ".hidden.tar.gz"},
            {"asset": "a b.tar.gz"},
            {"asset": 5},
            {"asset": "x" * 200 + ".tar.gz"},
            {"sha256": "a" * 63},
            {"sha256": "a" * 65},
            {"sha256": "g" * 64},
            {"sha256": "sha256:" + "a" * 64},
            {"sha256": None},
            {"size": 0},
            {"size": -1},
            {"size": pk.ARCHIVE_MAX + 1},
            {"size": "10"},
            {"size": True},
            {"size": 1.5},
            {"exec": "tool"},
            {"exec": [5]},
            {"exec": ["../tool"]},
            {"exec": ["/bin/sh"]},
            {"exec": ["a\\b"]},
            {"exec": ["a%d" % i for i in range(9)]},
        ]
        for over in bad:
            with self.subTest(over=repr(over)[:50]):
                self.assertEqual(pk.companions({"companions": [self.decl(**over)]}, "linux-aarch64"), [])
                r = pk.normalize_manifest({"id": "a", "companions": [self.decl(**over)]})
                self.assertFalse(r["ok"])

    def test_declaration_normalisation(self):
        d = pk.companions({"companions": [self.decl(sha256="AB" * 32, version="v1.2.0", exec=["bin/tool", "bin/tool", "x"])]}, "linux-aarch64")[0]
        self.assertEqual(d["sha256"], "ab" * 32)
        self.assertEqual(d["version"], "1.2.0")
        self.assertEqual(d["exec"], ["bin/tool", "x"])
        d = pk.companions({"companions": [self.decl(exec=[])]}, "linux-aarch64")[0]
        self.assertEqual(d["exec"], [])
        d = pk.companions({"companions": [{k: v for k, v in self.decl().items() if k != "exec"}]}, "linux-aarch64")[0]
        self.assertEqual(d["exec"], [])

    def test_install_tar_with_top_folder(self):
        arc = tar_bytes([("tool-1.2.0/", "dir"), ("tool-1.2.0/tool", "file", b"#!bin"), ("tool-1.2.0/lib/x.so", "file", b"lib"), ("tool-1.2.0/README", "file", b"hi")])
        r = pk.install_companion(arc, good_spec(arc), self.dest, platform_id="linux-aarch64")
        self.assertEqual(r["files"], ["README", "lib/x.so", "tool"])
        self.assertEqual(r["exec"], ["tool"])
        final = self.dest / "tool-1.2.0"
        self.assertEqual((final / "tool").read_bytes(), b"#!bin")
        self.assertEqual((final / "lib" / "x.so").read_bytes(), b"lib")
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["tool-1.2.0"])

    def test_install_zip_flat(self):
        arc = zip_bytes([("tool", b"bin"), ("data/a.txt", b"a")])
        spec = good_spec(arc, asset="tool-linux-aarch64.zip")
        r = pk.install_companion(arc, spec, self.dest, platform_id="linux-aarch64")
        self.assertEqual(r["files"], ["data/a.txt", "tool"])
        self.assertTrue((self.dest / "tool-1.2.0" / "tool").is_file())

    def test_install_replaces_previous_copy_atomically(self):
        a1 = tar_bytes([("tool", "file", b"v1")])
        a2 = tar_bytes([("tool", "file", b"v2"), ("extra", "file", b"e")])
        pk.install_companion(a1, good_spec(a1), self.dest, platform_id="linux-aarch64")
        pk.install_companion(a2, good_spec(a2), self.dest, platform_id="linux-aarch64")
        final = self.dest / "tool-1.2.0"
        self.assertEqual((final / "tool").read_bytes(), b"v2")
        self.assertTrue((final / "extra").exists())
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["tool-1.2.0"])

    def test_wrong_digest_extracts_nothing(self):
        arc = tar_bytes([("tool", "file", b"x")])
        for sha in ("0" * 64, hashlib.sha256(arc + b"x").hexdigest()):
            with self.assertRaises(pk.PkgError) as cm:
                pk.install_companion(arc, good_spec(arc, sha256=sha), self.dest, platform_id="linux-aarch64")
            self.assertEqual(cm.exception.code, "digest")
        self.assertEqual(self.tree(), ["out"] if self.dest.exists() else [])

    def test_wrong_size_and_oversize(self):
        arc = tar_bytes([("tool", "file", b"x")])
        for size in (len(arc) + 1, len(arc) - 1):
            with self.assertRaises(pk.PkgError) as cm:
                pk.install_companion(arc, good_spec(arc, size=size), self.dest, platform_id="linux-aarch64")
            self.assertEqual(cm.exception.code, "size")
        big = b"\x00" * (pk.ARCHIVE_MAX + 1)
        with self.assertRaises(pk.PkgError) as cm:
            pk.install_companion(big, good_spec(big, size=pk.ARCHIVE_MAX), self.dest, platform_id="linux-aarch64")
        self.assertEqual(cm.exception.code, "too_large")

    def test_wrong_platform(self):
        arc = tar_bytes([("tool", "file", b"x")])
        with self.assertRaises(pk.PkgError) as cm:
            pk.install_companion(arc, good_spec(arc), self.dest, platform_id="linux-x86_64")
        self.assertEqual(cm.exception.code, "platform")
        self.assertIn("linux-aarch64", cm.exception.message)
        self.assertEqual(self.tree(), [])

    def test_invalid_spec_and_missing_exec(self):
        arc = tar_bytes([("tool", "file", b"x")])
        with self.assertRaises(pk.PkgError) as cm:
            pk.install_companion(arc, good_spec(arc, sha256="zz"), self.dest, platform_id="linux-aarch64")
        self.assertEqual(cm.exception.code, "bad_spec")
        with self.assertRaises(pk.PkgError) as cm:
            pk.install_companion(arc, "not a dict", self.dest, platform_id="linux-aarch64")
        self.assertEqual(cm.exception.code, "bad_spec")
        with self.assertRaises(pk.PkgError) as cm:
            pk.install_companion(arc, good_spec(arc, exec=["nothere"]), self.dest, platform_id="linux-aarch64")
        self.assertEqual(cm.exception.code, "missing_exec")
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), [])

    def test_hostile_archives_are_refused_after_digest_check(self):
        for entries in (
            [("tool", "file", b"x"), ("link", "symlink", "/etc/passwd")],
            [("../escape", "file", b"x"), ("tool", "file", b"x")],
            [("tool", "file", b"x"), ("tool", "file", b"y")],
            [("tool", "file", b"x"), ("TOOL", "file", b"y")],
        ):
            arc = tar_bytes(entries)
            with self.assertRaises(pk.PkgError):
                pk.install_companion(arc, good_spec(arc), self.dest, platform_id="linux-aarch64")
            self.assertEqual(sorted(p.name for p in self.dest.iterdir()), [])
        self.assertFalse((self.root / "escape").exists())

    def test_failed_install_keeps_previous_copy(self):
        a1 = tar_bytes([("tool", "file", b"v1")])
        pk.install_companion(a1, good_spec(a1), self.dest, platform_id="linux-aarch64")
        bad = tar_bytes([("tool", "file", b"v2"), ("evil", "symlink", "x")])
        with self.assertRaises(pk.PkgError):
            pk.install_companion(bad, good_spec(bad), self.dest, platform_id="linux-aarch64")
        self.assertEqual((self.dest / "tool-1.2.0" / "tool").read_bytes(), b"v1")
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["tool-1.2.0"])

    @POSIX
    def test_exec_bit_only_for_declared_names_and_never_setuid(self):
        arc = tar_bytes([("tool", "file", b"bin", 0o4755), ("other", "file", b"o", 0o4777), ("bin/helper", "file", b"h", 0o755)])
        r = pk.install_companion(arc, good_spec(arc, exec=["tool", "bin/helper"]), self.dest, platform_id="linux-aarch64")
        final = self.dest / "tool-1.2.0"
        self.assertEqual((final / "tool").stat().st_mode & 0o7777, 0o755)
        self.assertEqual((final / "bin" / "helper").stat().st_mode & 0o7777, 0o755)
        self.assertEqual((final / "other").stat().st_mode & 0o7111, 0)
        self.assertEqual(sorted(r["exec"]), ["bin/helper", "tool"])
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o700)

    @POSIX
    def test_zip_exec_bit_and_symlink_member(self):
        arc = zip_bytes([("tool", b"bin", 0o100755), ("other", b"o", 0o104777)])
        pk.install_companion(arc, good_spec(arc, asset="t.zip"), self.dest, platform_id="linux-aarch64")
        final = self.dest / "tool-1.2.0"
        self.assertEqual((final / "tool").stat().st_mode & 0o7777, 0o755)
        self.assertEqual((final / "other").stat().st_mode & 0o7111, 0)


class FileCountTests(Tmp):
    def test_a_package_may_hold_2000_files_and_not_one_more(self):
        def names(count):
            return ["d%d/f%d" % (i % 20, i) for i in range(count)]

        for kind, unpack, pack in (
            ("zip", pk.safe_extract_zip, lambda n: zip_bytes([(x, b"x") for x in names(n)])),
            ("tar", pk.safe_extract_tar, lambda n: tar_bytes([(x, "file", b"x") for x in names(n)])),
        ):
            with self.subTest(kind):
                self.assertEqual(len(unpack(pack(2000), self.root / kind)), 2000)
                with self.assertRaises(pk.PkgError) as caught:
                    unpack(pack(2001), self.root / (kind + "-over"))
                self.assertEqual(caught.exception.code, "too_many")
                self.assertFalse((self.root / (kind + "-over")).exists())


class TarHostile(Tmp):
    def extract(self, entries, **kw):
        return pk.safe_extract_tar(tar_bytes(entries), self.dest, **kw)

    def refused(self, entries, code=None, **kw):
        with self.assertRaises(pk.PkgError) as cm:
            self.extract(entries, **kw)
        if code:
            self.assertEqual(cm.exception.code, code)
        self.assertEqual(self.listing(), [])
        self.assertEqual([p for p in self.tree() if not p.startswith("out")], [])

    def test_plain_extraction(self):
        files = self.extract([("a.txt", "file", b"A"), ("sub/", "dir"), ("sub/b.txt", "file", b"B"), ("sub/deeper/c.txt", "file", b"C")])
        self.assertEqual(files, ["a.txt", "sub/b.txt", "sub/deeper/c.txt"])
        self.assertEqual((self.dest / "sub" / "deeper" / "c.txt").read_bytes(), b"C")

    def test_dot_slash_prefix_is_accepted(self):
        files = self.extract([("./", "dir"), ("./tool", "file", b"t"), ("./lib/", "dir"), ("./lib/x", "file", b"x")])
        self.assertEqual(files, ["lib/x", "tool"])

    def test_top_and_strip(self):
        entries = [("repo-1/", "dir"), ("repo-1/a.txt", "file", b"A"), ("repo-1/sub/b.txt", "file", b"B")]
        self.assertEqual(self.extract(entries, top="repo-1"), ["a.txt", "sub/b.txt"])
        second = self.root / "out2"
        self.assertEqual(pk.safe_extract_tar(tar_bytes(entries), second, strip=1), ["a.txt", "sub/b.txt"])
        self.assertEqual(pk.safe_extract_tar(tar_bytes(entries), self.root / "out3", strip="auto"), ["a.txt", "sub/b.txt"])
        self.assertEqual(pk.safe_extract_tar(tar_bytes(entries), self.root / "out4"), ["repo-1/a.txt", "repo-1/sub/b.txt"])

    def test_auto_strip_leaves_mixed_roots_alone(self):
        files = pk.safe_extract_tar(tar_bytes([("a/x", "file", b"1"), ("b/y", "file", b"2")]), self.dest, strip="auto")
        self.assertEqual(files, ["a/x", "b/y"])
        files = pk.safe_extract_tar(tar_bytes([("top", "file", b"1"), ("d/y", "file", b"2")]), self.root / "o2", strip="auto")
        self.assertEqual(files, ["d/y", "top"])

    def test_top_mismatch_refused(self):
        self.refused([("other/a", "file", b"x")], "unsafe_path", top="repo-1")
        self.refused([("repo-1", "file", b"x")], "unsafe_path", top="repo-1")

    def test_strip_validation(self):
        for bad in (-1, 5, "2", None, 1.0, True):
            with self.subTest(strip=bad):
                with self.assertRaises(pk.PkgError):
                    self.extract([("a/b", "file", b"x")], strip=bad)

    def test_traversal_and_absolute_paths(self):
        for name in ("../evil", "a/../../evil", "/etc/passwd", "a/../b", "..", "a/./b", "a//b", "..\\evil", "a\\b", "C:\\x", "C:/x", "a/b:stream", "a/b*", 'a/"b', "a/<b", "a/b|c", "a/b?", "con./x", "trail.", "trail ", "x" * 256, "a\x01b", "a\x7fb"):
            with self.subTest(name=name):
                self.refused([("ok.txt", "file", b"x"), (name, "file", b"x")], "unsafe_path")
        self.assertFalse((self.root / "evil").exists())

    def test_too_deep(self):
        self.extract([("/".join("abcdefgh"), "file", b"x")])
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_tar(tar_bytes([("/".join("abcdefghi"), "file", b"x")]), self.root / "deep")
        self.assertEqual(cm.exception.code, "unsafe_path")

    def test_symlink_hardlink_device_fifo_refused(self):
        self.refused([("ok", "file", b"x"), ("l", "symlink", "/etc/passwd")], "unsafe_type")
        self.refused([("ok", "file", b"x"), ("l", "symlink", "ok")], "unsafe_type")
        self.refused([("ok", "file", b"x"), ("h", "hardlink", "ok")], "unsafe_type")
        self.refused([("ok", "file", b"x"), ("c", "chr")], "unsafe_type")
        self.refused([("ok", "file", b"x"), ("b", "blk")], "unsafe_type")
        self.refused([("ok", "file", b"x"), ("f", "fifo")], "unsafe_type")

    def test_symlink_dir_trick_cannot_write_outside(self):
        self.refused([("link", "symlink", ".."), ("link/evil", "file", b"x")], "unsafe_type")
        self.assertFalse((self.root / "evil").exists())

    def test_duplicate_names(self):
        self.refused([("a", "file", b"1"), ("a", "file", b"2")], "duplicate")
        self.refused([("d/a", "file", b"1"), ("d/a", "file", b"2")], "duplicate")

    def test_case_collisions(self):
        self.refused([("a.txt", "file", b"1"), ("A.TXT", "file", b"2")], "case_collision")
        self.refused([("Dir/a", "file", b"1"), ("dir/b", "file", b"2")], "case_collision")
        self.refused([("dir/", "dir"), ("DIR/x", "file", b"2")], "case_collision")
        self.refused([("caf\u00e9", "file", b"1"), ("cafe\u0301", "file", b"2")], "case_collision")
        self.refused([("stra\u00dfe", "file", b"1"), ("STRASSE", "file", b"2")], "case_collision")

    def test_file_folder_conflicts(self):
        self.refused([("a", "file", b"1"), ("a/b", "file", b"2")], "duplicate")
        self.refused([("a/b", "file", b"2"), ("a", "file", b"1")], "duplicate")
        self.refused([("a/", "dir"), ("a", "file", b"1")], "duplicate")

    def test_same_folder_listed_twice_is_fine(self):
        self.assertEqual(self.extract([("a/", "dir"), ("a/", "dir"), ("a/x", "file", b"1")]), ["a/x"])

    def test_entry_count_cap(self):
        ok = [("f%d" % i, "file", b"") for i in range(pk.ENTRIES)]
        self.assertEqual(len(self.extract(ok)), pk.ENTRIES)
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_tar(tar_bytes([("g%d" % i, "file", b"") for i in range(pk.ENTRIES + 1)]), self.root / "many")
        self.assertEqual(cm.exception.code, "too_many")
        self.assertFalse((self.root / "many").exists())

    def test_dirs_count_toward_entry_cap(self):
        entries = [("d%d/" % i, "dir") for i in range(pk.ENTRIES + 1)]
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_tar(tar_bytes(entries), self.root / "dirs")
        self.assertEqual(cm.exception.code, "too_many")

    def test_entry_size_cap(self):
        edge = b"\x00" * pk.ENTRY_MAX
        self.assertEqual(self.extract([("edge", "file", edge)]), ["edge"])
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_tar(tar_bytes([("big", "file", edge + b"\x00")]), self.root / "big")
        self.assertEqual(cm.exception.code, "too_large")
        self.assertFalse((self.root / "big").exists())

    def test_total_unpacked_cap(self):
        chunk = b"\x00" * (pk.TOTAL_MAX // 4 + 1)
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_tar(tar_bytes([("f%d" % i, "file", chunk) for i in range(4)] + [("g", "file", b"x")]), self.root / "total")
        self.assertEqual(cm.exception.code, "too_large")
        self.assertFalse((self.root / "total").exists())

    def test_archive_size_cap_and_wrong_types(self):
        for data in (b"\x00" * (pk.ARCHIVE_MAX + 1), None, "text", 5, []):
            with self.assertRaises(pk.PkgError):
                pk.safe_extract_tar(data, self.dest)
        self.assertEqual(self.tree(), [])

    def test_not_a_gzip_tar(self):
        for data in (b"", b"hello", b"\x1f\x8b" + b"\x00" * 20, tar_bytes([("a", "file", b"x")])[:-10], b"PK\x03\x04" + b"\x00" * 30):
            with self.assertRaises(pk.PkgError) as cm:
                pk.safe_extract_tar(data, self.dest)
            self.assertEqual(cm.exception.code, "bad_archive")

    def test_uncompressed_tar_is_not_accepted(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tf:
            ti = tarfile.TarInfo("a")
            ti.size = 1
            tf.addfile(ti, io.BytesIO(b"x"))
        with self.assertRaises(pk.PkgError):
            pk.safe_extract_tar(buf.getvalue(), self.dest)

    def test_decompression_cap_wrapper(self):
        cap = pk._Cap(io.BytesIO(b"x" * 100), 50)
        self.assertEqual(len(cap.read(10)), 10)
        with self.assertRaises(pk.PkgError) as cm:
            while cap.read(64):
                pass
        self.assertEqual(cm.exception.code, "too_large")

    def test_long_names_within_limits_work(self):
        name = "d/" + "n" * 200
        self.assertEqual(self.extract([(name, "file", b"x")]), [name])

    def test_existing_file_is_never_overwritten(self):
        self.dest.mkdir()
        (self.dest / "a").write_bytes(b"mine")
        with self.assertRaises(pk.PkgError):
            self.extract([("a", "file", b"theirs")])
        self.assertEqual((self.dest / "a").read_bytes(), b"mine")

    def test_empty_archive_extracts_nothing(self):
        self.assertEqual(self.extract([]), [])

    @POSIX
    def test_symlink_in_destination_is_not_followed(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.dest.mkdir()
        os.symlink(outside, self.dest / "sub")
        with self.assertRaises(pk.PkgError):
            self.extract([("sub/evil", "file", b"x")])
        self.assertEqual(list(outside.iterdir()), [])

    @POSIX
    def test_symlink_parent_cannot_create_outside_directories(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.dest.mkdir()
        os.symlink(outside, self.dest / "sub")
        with self.assertRaises(pk.PkgError) as cm:
            self.extract([("sub/new/nested/file", "file", b"x")])
        self.assertEqual(cm.exception.code, "unsafe_path")
        self.assertEqual(list(outside.iterdir()), [])

    @POSIX
    def test_modes_ignore_archive_bits(self):
        self.extract([("a", "file", b"x", 0o4777), ("b", "file", b"x", 0o2755), ("c", "file", b"x", 0o1777), ("run", "file", b"x", 0o600)], exec_names=("run",))
        for n in "abc":
            self.assertEqual((self.dest / n).stat().st_mode & 0o7111, 0, n)
        self.assertEqual((self.dest / "run").stat().st_mode & 0o7777, 0o755)

    @POSIX
    def test_exec_names_match_relative_path_after_strip(self):
        files = self.extract([("top/bin/tool", "file", b"x"), ("top/tool", "file", b"y")], top="top", exec_names=("bin/tool",))
        self.assertEqual(files, ["bin/tool", "tool"])
        self.assertEqual((self.dest / "bin" / "tool").stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.dest / "tool").stat().st_mode & 0o111, 0)


def patch_flags(data, bit):
    i = data.find(b"PK\x01\x02")
    flags = int.from_bytes(data[i + 8:i + 10], "little") | bit
    return data[:i + 8] + flags.to_bytes(2, "little") + data[i + 10:]


def patch_eocd(data, offset, value, width):
    i = data.rfind(b"PK\x05\x06")
    return data[:i + offset] + value.to_bytes(width, "little") + data[i + offset + width:]


class ZipHostile(Tmp):
    def extract(self, entries, **kw):
        return pk.safe_extract_zip(zip_bytes(entries), self.dest, **kw)

    def refused(self, data_or_entries, code=None, **kw):
        data = data_or_entries if isinstance(data_or_entries, bytes) else zip_bytes(data_or_entries)
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_zip(data, self.dest, **kw)
        if code:
            self.assertEqual(cm.exception.code, code)
        self.assertEqual(self.listing(), [])
        self.assertEqual([p for p in self.tree() if not p.startswith("out")], [])

    def test_plain_and_auto_strip(self):
        self.assertEqual(self.extract([("repo-1/", b""), ("repo-1/a.txt", b"A"), ("repo-1/sub/b.txt", b"B")]), ["a.txt", "sub/b.txt"])
        out = self.root / "o2"
        self.assertEqual(pk.safe_extract_zip(zip_bytes([("repo-1/a.txt", b"A")]), out, strip=0), ["repo-1/a.txt"])
        out = self.root / "o3"
        self.assertEqual(pk.safe_extract_zip(zip_bytes([("a.txt", b"A"), ("d/b", b"B")]), out), ["a.txt", "d/b"])

    def test_traversal_and_absolute(self):
        for name in ("../evil", "a/../../evil", "/etc/passwd", "a/./b", "a//b", "..\\evil", "C:/x", "a/b:s", "a/b|c", "x" * 256, "trail."):
            with self.subTest(name=name):
                self.refused([("ok", b"x"), (name, b"x")], "unsafe_path")
        self.assertFalse((self.root / "evil").exists())

    def test_symlink_and_special_modes_refused(self):
        self.refused([("ok", b"x"), ("l", b"/etc/passwd", 0o120777)], "unsafe_type")
        self.refused([("ok", b"x"), ("c", b"", 0o020666)], "unsafe_type")
        self.refused([("ok", b"x"), ("f", b"", 0o010644)], "unsafe_type")
        self.refused([("ok", b"x"), ("s", b"", 0o140755)], "unsafe_type")
        self.refused([("d/", b"", 0o100644)], "unsafe_type")
        self.refused([("notdir", b"", 0o040755)], "unsafe_type")

    def test_encrypted_and_exotic_compression_refused(self):
        self.refused(patch_flags(zip_bytes([("a", b"x")]), 1), "unsafe_type")
        self.refused(zip_bytes([("a", b"x")], zipfile.ZIP_BZIP2), "unsafe_type")
        self.refused(zip_bytes([("a", b"x")], zipfile.ZIP_LZMA), "unsafe_type")

    def test_duplicates_and_case_collisions(self):
        self.refused([("a", b"1"), ("a", b"2")], "duplicate")
        self.refused([("a.txt", b"1"), ("A.TXT", b"2")], "case_collision")
        self.refused([("Dir/a", b"1"), ("dir/b", b"2")], "case_collision")
        self.refused([("a", b"1"), ("a/b", b"2")], "duplicate")
        self.refused([("a/b", b"2"), ("a", b"1")], "duplicate")

    def test_entry_and_total_caps(self):
        self.assertEqual(self.extract([("edge", b"\x00" * pk.ENTRY_MAX)]), ["edge"])
        out = self.root / "big"
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_zip(zip_bytes([("big", b"\x00" * (pk.ENTRY_MAX + 1))]), out)
        self.assertEqual(cm.exception.code, "too_large")
        self.assertFalse(out.exists())
        chunk = b"\x00" * (pk.TOTAL_MAX // 4 + 1)
        out = self.root / "total"
        with self.assertRaises(pk.PkgError) as cm:
            pk.safe_extract_zip(zip_bytes([("f%d" % i, chunk) for i in range(4)] + [("g", b"x")]), out)
        self.assertEqual(cm.exception.code, "too_large")
        self.assertFalse(out.exists())

    def test_entry_count_cap_and_central_directory_lies(self):
        out = self.root / "ok"
        self.assertEqual(len(pk.safe_extract_zip(zip_bytes([("f%d" % i, b"") for i in range(pk.ENTRIES)]), out)), pk.ENTRIES)
        many = zip_bytes([("g%d" % i, b"") for i in range(pk.ENTRIES + 1)])
        for data in (many, patch_eocd(zip_bytes([("a", b"x")]), 10, 0xFFFF, 2), patch_eocd(zip_bytes([("a", b"x")]), 12, 2_000_000, 4)):
            with self.assertRaises(pk.PkgError) as cm:
                pk.safe_extract_zip(data, self.root / "many")
            self.assertEqual(cm.exception.code, "too_many")
            self.assertFalse((self.root / "many").exists())

    def test_not_a_zip_and_oversize(self):
        for data in (b"", b"hello", b"PK\x05\x06" + b"\x00" * 5, tar_bytes([("a", "file", b"x")]), zip_bytes([("a", b"x" * 100)])[:-30], b"\x00" * (pk.ARCHIVE_MAX + 1), None, "x"):
            with self.assertRaises(pk.PkgError):
                pk.safe_extract_zip(data, self.dest)
        self.assertEqual(self.tree(), [])

    def test_damaged_member_data_is_refused(self):
        data = bytearray(zip_bytes([("a", b"hello world" * 50)]))
        data[40] ^= 0xFF
        with self.assertRaises(pk.PkgError):
            pk.safe_extract_zip(bytes(data), self.dest)

    def test_lying_size_in_header_cannot_exceed_declared(self):
        data = zip_bytes([("a", b"x" * 1000)])
        i = data.find(b"PK\x01\x02")
        lie = data[:i + 24] + (10).to_bytes(4, "little") + data[i + 28:]
        j = lie.find(b"PK\x03\x04")
        lie = lie[:j + 22] + (10).to_bytes(4, "little") + lie[j + 26:]
        with self.assertRaises(pk.PkgError):
            pk.safe_extract_zip(lie, self.dest)

    def test_existing_file_is_never_overwritten(self):
        self.dest.mkdir()
        (self.dest / "a").write_bytes(b"mine")
        with self.assertRaises(pk.PkgError):
            self.extract([("a", b"theirs")])
        self.assertEqual((self.dest / "a").read_bytes(), b"mine")

    @POSIX
    def test_symlink_parent_cannot_create_outside_directories(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.dest.mkdir()
        os.symlink(outside, self.dest / "sub")
        with self.assertRaises(pk.PkgError) as cm:
            self.extract([("sub/new/nested/file", b"x")], strip=0)
        self.assertEqual(cm.exception.code, "unsafe_path")
        self.assertEqual(list(outside.iterdir()), [])

    @POSIX
    def test_modes_ignore_archive_bits(self):
        self.extract([("a", b"x", 0o104777), ("run", b"x", 0o100600)], exec_names=["run"], strip=0)
        self.assertEqual((self.dest / "a").stat().st_mode & 0o7111, 0)
        self.assertEqual((self.dest / "run").stat().st_mode & 0o7777, 0o755)


if __name__ == "__main__":
    unittest.main()
