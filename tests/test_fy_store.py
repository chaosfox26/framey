"""Plugin folders, settings files and translations."""

import errno
import json
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from store_fixture import Base, DIRLINKS, POSIX, POSIX_ONLY, SYMLINKS, SYMLINK_ONLY, link_dir
import fy_store


class DirsTest(Base):
    def test_layout(self):
        d = self.dirs
        self.assertEqual(d.config, self.home / ".config" / "framey" / "plugins" / "demo")
        self.assertEqual(d.data, self.home / ".local" / "share" / "framey" / "demo")
        self.assertEqual(d.runtime, self.run_base / "framey" / "demo")
        self.assertEqual(d.logs, self.home / ".local" / "state" / "framey" / "demo")

    def test_no_runtime_without_xdg_and_no_tmp_fallback(self):
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(fy_store, "runtime_root", return_value=None):
            os.environ.pop("XDG_RUNTIME_DIR", None)
            d = fy_store.dirs("demo", home=self.home)
        self.assertIsNone(d.runtime)
        self.assertEqual(d.data, self.home / ".local" / "share" / "framey" / "demo")
        with self.assertRaisesRegex(RuntimeError, "XDG_RUNTIME_DIR"):
            fy_store.ensure(d.runtime)
        self.assertEqual(fy_store.clean_tmp(d.runtime), 0)
        self.assertEqual(fy_store.purge(d, ("runtime",)), {"removed": [], "failed": [{"name": "runtime", "reason": "unavailable"}]})

    def test_bad_ids(self):
        for bad in ("", "A", "a b", "../x", "a/b", "x" * 33, "é", "a\n", None, 5):
            with self.assertRaises(ValueError, msg=repr(bad)):
                fy_store.dirs(bad, home=self.home, runtime_base=self.run_base)

    def test_nothing_created_by_dirs(self):
        self.assertFalse(self.home.exists())
        self.assertFalse(self.run_base.exists())

    def test_lazy_creation_on_first_write(self):
        s = fy_store.Settings(self.dirs.config / "settings.json")
        self.assertFalse(self.dirs.config.exists())
        self.assertEqual(s.get("a", 7), 7)
        self.assertFalse(self.dirs.config.exists())
        s.set("a", 1)
        self.assertTrue(self.dirs.config.is_dir())
        log = fy_store.Log("demo", self.dirs.logs)
        self.assertFalse(self.dirs.logs.exists())
        log.info("x")
        self.assertTrue((self.dirs.logs / "plugin.log").is_file())

    @unittest.skipUnless(POSIX, POSIX_ONLY)
    def test_lazy_creation_modes(self):
        fy_store.Settings(self.dirs.config / "settings.json").set("a", 1)
        fy_store.Log("demo", self.dirs.logs).info("x")
        fy_store.ensure(self.dirs.data)
        fy_store.ensure(self.dirs.runtime)
        for d in (self.dirs.config, self.dirs.data, self.dirs.runtime, self.dirs.logs, self.dirs.config.parent, self.dirs.data.parent):
            self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700, str(d))
        self.assertEqual(stat.S_IMODE((self.dirs.config / "settings.json").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.dirs.logs / "plugin.log").stat().st_mode), 0o600)

    def test_ensure_idempotent_and_file_conflict(self):
        p = fy_store.ensure(self.dirs.data)
        self.assertEqual(fy_store.ensure(p), p)
        f = self.tmp / "afile"
        f.write_text("x")
        with self.assertRaises(OSError):
            fy_store.ensure(f)

    @unittest.skipUnless(POSIX and DIRLINKS, POSIX_ONLY)
    def test_ensure_refuses_symlinked_anchor(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        base = self.tmp / "tmpbase"
        base.mkdir()
        link_dir(outside, base / "framey-1000")
        with self.assertRaises(PermissionError):
            fy_store.ensure(base / "framey-1000" / "demo")
        self.assertEqual(list(outside.iterdir()), [])


class JsonTest(Base):
    def test_read_defaults(self):
        p = self.tmp / "x.json"
        self.assertEqual(fy_store.read_json(p, "d"), "d")
        p.write_bytes(b"{bad")
        self.assertEqual(fy_store.read_json(p, "d"), "d")
        p.write_bytes(b"\xff\xfe")
        self.assertEqual(fy_store.read_json(p, "d"), "d")
        p.write_bytes(b"[" * 200000)
        self.assertEqual(fy_store.read_json(p, "d"), "d")
        p.write_text(json.dumps({"a": "x" * 100}))
        self.assertEqual(fy_store.read_json(p, "d", max_bytes=50), "d")
        self.assertEqual(fy_store.read_json(self.tmp, "d"), "d")

    def test_roundtrip_unicode(self):
        p = self.tmp / "sub" / "x.json"
        fy_store.write_json_atomic(p, {"k": "héllo ✓", "n": [1, 2.5, None, True]})
        self.assertEqual(fy_store.read_json(p), {"k": "héllo ✓", "n": [1, 2.5, None, True]})

    def test_rejects_unserialisable_and_oversize(self):
        p = self.tmp / "x.json"
        fy_store.write_json_atomic(p, {"ok": 1})
        for bad in ({"a": object()}, {"a": float("nan")}, {"a": "\ud800"}, {1, 2}):
            with self.assertRaises(ValueError):
                fy_store.write_json_atomic(p, bad)
        with self.assertRaises(ValueError):
            fy_store.write_json_atomic(p, {"a": "x" * 300000})
        self.assertEqual(fy_store.read_json(p), {"ok": 1})
        self.assertEqual(self.names(self.tmp), ["x.json"])

    def test_size_cap_boundary(self):
        p = self.tmp / "x.json"
        overhead = len(json.dumps({"a": ""}, separators=(",", ":")))
        fy_store.write_json_atomic(p, {"a": "x" * (50 - overhead)}, max_bytes=50)
        self.assertEqual(p.stat().st_size, 50)
        with self.assertRaises(ValueError):
            fy_store.write_json_atomic(p, {"a": "x" * (51 - overhead)}, max_bytes=50)
        self.assertEqual(p.stat().st_size, 50)

    def test_interrupted_replace_keeps_old_file(self):
        p = self.tmp / "x.json"
        fy_store.write_json_atomic(p, {"v": "old"})
        for exc in (OSError(errno.EIO, "boom"), KeyboardInterrupt()):
            with mock.patch.object(fy_store.os, "replace", side_effect=exc):
                with self.assertRaises(type(exc)):
                    fy_store.write_json_atomic(p, {"v": "new"})
            self.assertEqual(fy_store.read_json(p), {"v": "old"})
            self.assertEqual(self.names(self.tmp), ["x.json"])

    def test_interrupted_fsync_keeps_old_file(self):
        p = self.tmp / "x.json"
        fy_store.write_json_atomic(p, {"v": "old"})
        with mock.patch.object(fy_store.os, "fsync", side_effect=OSError(errno.EIO, "boom")):
            with self.assertRaises(OSError):
                fy_store.write_json_atomic(p, {"v": "new"})
        self.assertEqual(fy_store.read_json(p), {"v": "old"})
        self.assertEqual(self.names(self.tmp), ["x.json"])

    def test_interrupted_write_keeps_old_file(self):
        p = self.tmp / "x.json"
        fy_store.write_json_atomic(p, {"v": "old"})
        real = os.fdopen

        class Half:
            def __init__(self, f):
                self.f = f

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.f.close()
                return False

            def write(self, data):
                self.f.write(data[: len(data) // 2])
                raise OSError(errno.ENOSPC, "disk full")

        def broken(fd, mode):
            return Half(real(fd, mode))

        with mock.patch.object(fy_store.os, "fdopen", broken):
            with self.assertRaises(OSError):
                fy_store.write_json_atomic(p, {"v": "new" * 100})
        self.assertEqual(fy_store.read_json(p), {"v": "old"})
        self.assertEqual(self.names(self.tmp), ["x.json"])


class NonFiniteJsonTest(Base):
    def test_nan_and_infinity_in_a_file_make_it_unreadable(self):
        p = self.dirs.config / "settings.json"
        p.parent.mkdir(parents=True)
        for text in ('{"a": NaN}', '{"a": Infinity}', '{"a": -Infinity}', '[NaN]', '{"a": {"b": [1, NaN]}}'):
            with self.subTest(text=text):
                p.write_text(text)
                self.assertEqual(fy_store.read_json(p, "d"), "d")
                self.assertEqual(fy_store.Settings(p).all(), {})
        p.write_text('{"a": 1.5}')
        self.assertEqual(fy_store.read_json(p), {"a": 1.5})


class SettingsTest(Base):
    def setUp(self):
        super().setUp()
        self.path = self.dirs.config / "settings.json"
        self.s = fy_store.Settings(self.path)

    def test_basic_ops(self):
        self.assertEqual(self.s.all(), {})
        self.s.set("a", 1)
        self.s.update({"b": [1, 2], "c": {"d": None}})
        self.assertEqual(self.s.get("b"), [1, 2])
        self.assertEqual(self.s.get("zz", "dflt"), "dflt")
        self.s.delete("a")
        self.s.delete("missing")
        self.assertEqual(self.s.all(), {"b": [1, 2], "c": {"d": None}})
        self.s.reset()
        self.assertEqual(self.s.all(), {})
        self.assertEqual(json.loads(self.path.read_text()), {})

    def test_all_returns_copy(self):
        self.s.set("a", [1])
        got = self.s.all()
        got["a"].append(2)
        self.assertEqual(self.s.get("a"), [1])

    def test_true_to_one_is_written(self):
        self.s.set("a", True)
        self.s.set("a", 1)
        self.assertIs(type(self.s.get("a")), int)

    def test_delete_missing_does_not_create_file(self):
        self.s.delete("nope")
        self.assertFalse(self.path.exists())

    def test_key_rules(self):
        for bad in ("", "k" * 65, 5, None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.s.set(bad, 1)
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.s.update({bad: 1})
        self.s.set("k" * 64, 1)
        self.assertEqual(self.s.get("k" * 64), 1)

    def test_key_count_cap(self):
        self.s.update({"k%d" % i: i for i in range(200)})
        with self.assertRaises(ValueError):
            self.s.set("extra", 1)
        self.s.set("k5", "changed")
        self.assertEqual(len(self.s.all()), 200)
        with self.assertRaises(ValueError):
            self.s.update({"x1": 1, "x2": 2})
        self.assertNotIn("x1", self.s.all())

    def test_size_cap_keeps_old_data(self):
        self.s.set("a", "keep")
        with self.assertRaises(ValueError):
            self.s.set("big", "x" * 262144)
        self.assertEqual(self.s.all(), {"a": "keep"})
        small = fy_store.Settings(self.path, max_bytes=40)
        with self.assertRaises(ValueError):
            small.set("b", "y" * 40)
        self.assertEqual(self.s.all(), {"a": "keep"})

    def test_update_is_all_or_nothing(self):
        self.s.set("a", 1)
        with self.assertRaises(ValueError):
            self.s.update({"b": 2, "": 3})
        with self.assertRaises(ValueError):
            self.s.update({"b": 2, "c": object()})
        self.assertEqual(self.s.all(), {"a": 1})

    def test_corrupt_or_non_object_file_reads_empty(self):
        fy_store.ensure(self.dirs.config)
        self.path.write_text("[1, 2]")
        self.assertEqual(self.s.all(), {})
        self.path.write_text("{oops")
        self.assertEqual(self.s.get("a", "d"), "d")
        self.s.set("a", 1)
        self.assertEqual(self.s.all(), {"a": 1})

    def test_failed_write_changes_nothing(self):
        self.s.set("a", 1)
        with mock.patch.object(fy_store.os, "replace", side_effect=OSError(errno.EIO, "x")):
            with self.assertRaises(OSError):
                self.s.set("a", 2)
        self.assertEqual(self.s.get("a"), 1)

    def test_concurrent_set_from_two_threads(self):
        other = fy_store.Settings(self.path)
        errors = []

        def work(store, tag):
            try:
                for i in range(50):
                    store.set("%s%d" % (tag, i), i)
                    store.get("%s%d" % (tag, i))
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=work, args=(self.s, "a")), threading.Thread(target=work, args=(other, "b"))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        data = fy_store.read_json(self.path)
        self.assertEqual(len(data), 100)
        self.assertEqual(data["a49"], 49)
        self.assertEqual(data["b49"], 49)
        self.assertEqual(self.names(self.dirs.config), ["settings.json"])

    @unittest.skipUnless(POSIX, "readers outside the lock can block os.replace on Windows; run on Linux: python3 -I -m unittest discover -s tests -p 'test_fy_store*.py'")
    def test_concurrent_update_and_reset_never_corrupt(self):
        stop = threading.Event()
        bad = []

        def reader():
            while not stop.is_set():
                if fy_store.read_json(self.path, "missing") == "missing" and self.path.exists():
                    bad.append(1)

        self.s.set("seed", 1)
        r = threading.Thread(target=reader)
        r.start()
        try:
            for i in range(40):
                self.s.update({"k": i})
                if i % 10 == 0:
                    self.s.reset()
        finally:
            stop.set()
            r.join(10)
        self.assertEqual(bad, [])


class SettingsWriteGuardTests(unittest.TestCase):
    def test_an_unreadable_settings_file_refuses_writes_and_a_corrupt_one_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            p.write_text('{"a": 1}')
            s = fy_store.Settings(p)
            with mock.patch("builtins.open", side_effect=OSError(errno.EMFILE, "too many open files")):
                with self.assertRaises(OSError):
                    s.set("b", 2)
            self.assertEqual(json.loads(p.read_text()), {"a": 1})
            p.write_bytes(b"{broken")
            s.set("b", 2)
            self.assertEqual((Path(d) / "settings.json.bad").read_bytes(), b"{broken")
            self.assertEqual(json.loads(p.read_text()), {"b": 2})

    def test_discard_held_removes_downgrade_and_stage_copies_before_uninstall(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".old-fan").mkdir()
            (root / ".old-fan" / "plugin.json").write_text("{}")
            (root / ".stage-fan").mkdir()
            (root / "fan").mkdir()
            fy_store.discard_held(root, "fan")
            self.assertEqual(sorted(x.name for x in root.iterdir()), ["fan"])
            with self.assertRaises(ValueError):
                fy_store.discard_held(root, "../x")

    def test_sync_runs_in_a_thread_and_never_blocks_the_loop(self):
        import asyncio
        import fy_net
        with mock.patch.object(fy_net.os, "sync", create=True) as sync:
            asyncio.run(fy_net.sync_disk())
        sync.assert_called_once_with()


class LocaleTest(Base):
    def put(self, name, content):
        d = self.tmp / "plugin" / "locales"
        d.mkdir(parents=True, exist_ok=True)
        data = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
        (d / name).write_bytes(data)

    def read(self, lang):
        return fy_store.read_locale(self.tmp / "plugin", lang)

    def test_reads_valid(self):
        self.put("en.json", {"hello": "Hello", "bye": "Goodbye ✓"})
        self.put("pt-BR.json", {"hello": "Olá"})
        self.assertEqual(self.read("en"), {"hello": "Hello", "bye": "Goodbye ✓"})
        self.assertEqual(self.read("pt-BR"), {"hello": "Olá"})

    def test_missing_and_bad_lang(self):
        self.put("en.json", {"a": "b"})
        self.assertEqual(self.read("de"), {})
        for bad in ("", "e", "english", "en_US", "../en", "en/../en", "en.json", "en-", "en-x", "en-" + "a" * 9, None, 5, "en\n"):
            self.assertEqual(self.read(bad), {}, repr(bad))
        self.assertEqual(fy_store.read_locale(self.tmp / "nowhere", "en"), {})

    def test_size_cap(self):
        ok = json.dumps({"k": "x" * (65536 - 10)}).encode()
        self.assertLessEqual(len(ok), 65536)
        self.put("en.json", ok)
        self.assertEqual(len(self.read("en")["k"]), 65536 - 10)
        self.put("en.json", json.dumps({"k": "x" * 65536}).encode())
        self.assertEqual(self.read("en"), {})

    def test_key_cap(self):
        self.put("en.json", {"k%d" % i: "v" for i in range(2000)})
        self.assertEqual(len(self.read("en")), 2000)
        self.put("en.json", {"k%d" % i: "v" for i in range(2001)})
        self.assertEqual(self.read("en"), {})

    def test_shape_rules(self):
        for bad in ({"a": 1}, {"a": {"b": "c"}}, {"a": None}, {"a": ["x"]}, ["a"], "str", 3, None):
            self.put("en.json", bad)
            self.assertEqual(self.read("en"), {}, repr(bad))
        self.put("en.json", b"{broken")
        self.assertEqual(self.read("en"), {})
        self.put("en.json", b"\xff\xfe\x00")
        self.assertEqual(self.read("en"), {})

    @unittest.skipUnless(SYMLINKS, SYMLINK_ONLY)
    def test_symlinked_locale_file_is_ignored(self):
        target = self.tmp / "secret.json"
        target.write_text(json.dumps({"s": "secret"}))
        d = self.tmp / "plugin" / "locales"
        d.mkdir(parents=True)
        os.symlink(target, d / "en.json")
        self.assertEqual(self.read("en"), {})


if __name__ == "__main__":
    unittest.main()
