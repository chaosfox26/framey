import ast
import json
import os
import random
import sys
import tempfile
import tokenize
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_pkg as pk
from pkg_fixture import Tmp


class VersionParsing(unittest.TestCase):
    def test_valid_table(self):
        for text, shown, pre in (
            ("1.2.3", "1.2.3", False),
            ("v1.2.3", "1.2.3", False),
            ("1", "1", False),
            ("1.2", "1.2", False),
            ("1.2.3.4", "1.2.3.4", False),
            ("1.2.3-rc.1", "1.2.3-rc.1", True),
            ("v2.0.0-beta", "2.0.0-beta", True),
            ("1.0.0-0.3.7", "1.0.0-0.3.7", True),
            ("1.0.0-x-y-z", "1.0.0-x-y-z", True),
            ("1.0.0+build.5", "1.0.0+build.5", False),
            ("1.0.0-rc.1+build", "1.0.0-rc.1+build", True),
            ("0.0.0", "0.0.0", False),
            ("999999999.0", "999999999.0", False),
        ):
            with self.subTest(text=text):
                v = pk.parse_version(text)
                self.assertIsNotNone(v)
                self.assertEqual(str(v), shown)
                self.assertEqual(v.prerelease, pre)

    def test_invalid_table(self):
        for text in (None, 5, 1.5, [], {}, b"1.0", "", " ", "v", "vv1.0", "V1.0", " 1.0", "1.0 ", "1..2", ".1", "1.", "1.2.3.4.5", "1.0-", "1.0-rc..1", "1.0-rc.", "1.0+", "1.0-rc_1", "a.b.c", "1.x", "-1.0", "1.0\n", "1.0\x00", "1" * 10, "1.0-" + "a" * 33, "1.0-" + ".".join(["a"] * 9), "\u0663.\u0664", "1.0 beta", "latest", "1,0", "1.0;rm", "x" * 1000):
            with self.subTest(text=repr(text)[:30]):
                self.assertIsNone(pk.parse_version(text))

    def test_padding_and_equality(self):
        v = pk.parse_version
        self.assertEqual(v("1.0"), v("1.0.0"))
        self.assertEqual(v("1"), v("1.0.0.0"))
        self.assertEqual(v("v1.2.0"), v("1.2"))
        self.assertEqual(v("1.0.0+a"), v("1.0.0+b"))
        self.assertEqual(hash(v("1.0")), hash(v("1.0.0")))
        self.assertGreater(v("1.2.3.4"), v("1.2.3"))
        self.assertLess(v("1.2.3"), v("1.2.3.1"))
        self.assertGreater(v("1.10"), v("1.9"))
        self.assertGreater(v("2"), v("1.99.99.99"))

    def test_semver_style_ordering(self):
        ordered = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1", "1.1", "1.10", "2"]
        parsed = [pk.parse_version(t) for t in ordered]
        rng = random.Random(7)
        for _ in range(20):
            shuffled = parsed[:]
            rng.shuffle(shuffled)
            self.assertEqual([str(x) for x in sorted(shuffled)], ordered)

    def test_prerelease_is_below_its_release_and_above_the_previous(self):
        v = pk.parse_version
        self.assertLess(v("1.2.3-rc.1"), v("1.2.3"))
        self.assertGreater(v("1.2.3-rc.1"), v("1.2.2"))
        self.assertLess(v("1.2.3-rc.1"), v("1.2.3-rc.2"))
        self.assertLess(v("1.2.3-rc.2"), v("1.2.3-rc.10"))
        self.assertLess(v("1.2.3-9"), v("1.2.3-a"))
        self.assertLess(v("1.2.3-rc"), v("1.2.3-rc.1"))
        self.assertLess(v("1.2-rc.1"), v("1.2.0"))
        self.assertGreater(v("1.2.0"), v("1.2.0-0"))

    def test_loader_style_tags(self):
        self.assertGreater(pk.parse_version("v1.0.3"), pk.parse_version("1.0.2"))
        self.assertLess(pk.parse_version("1.0.2"), pk.parse_version("v1.1.0-rc.1"))


class Decide(unittest.TestCase):
    LOADER = "1.0.2"
    PLAT = "linux-aarch64"

    def d(self, m, loader=None, plat=None, api=1):
        return pk.decide(m, loader or self.LOADER, plat or self.PLAT, api)

    def test_shape(self):
        r = self.d({})
        self.assertEqual(sorted(r), ["badge", "msg", "reasons", "state"])
        self.assertIsInstance(r["reasons"], list)

    def test_unknown_when_nothing_declared(self):
        for m in ({}, {"name": "x", "version": "1.0"}, {"framey": {}}, {"framey": None}, {"platform": []}, {"framey": {}, "platform": [], "api": None}):
            with self.subTest(m=m):
                r = self.d(m)
                self.assertEqual((r["state"], r["badge"], r["msg"], r["reasons"]), ("unknown", "unknown", "Compatibility not declared", []))

    def test_ok_when_every_declared_constraint_holds(self):
        for m in (
            {"framey": {"min": "1.0.2"}},
            {"framey": {"min": "1.0.0", "max": "1.0.2"}},
            {"framey": {"max": "2"}},
            {"platform": ["linux-aarch64"]},
            {"platform": ["linux-x86_64", "linux-aarch64"]},
            {"api": 1},
            {"api": 1, "framey": {"min": "1.0.2"}, "platform": ["linux-aarch64"]},
        ):
            with self.subTest(m=m):
                r = self.d(m)
                self.assertEqual((r["state"], r["badge"], r["msg"], r["reasons"]), ("ok", "ok", "", []))

    def test_framey_older_than_needed(self):
        r = self.d({"framey": {"min": "1.1.0"}})
        self.assertEqual((r["state"], r["badge"]), ("incompatible", "newer"))
        self.assertEqual(r["reasons"], ["needs Framey 1.1.0 or newer; you have 1.0.2"])
        self.assertEqual(r["msg"], "Needs Framey 1.1.0 or newer; you have 1.0.2")
        self.assertEqual(self.d({"framey": {"min": "v1.0.3"}})["badge"], "newer")
        self.assertEqual(self.d({"framey": {"min": "1.0.2"}}, loader="1.0.2-rc.1")["badge"], "newer")

    def test_framey_newer_than_supported(self):
        r = self.d({"framey": {"max": "1.0.1"}})
        self.assertEqual((r["state"], r["badge"]), ("incompatible", "older"))
        self.assertEqual(r["reasons"], ["supports Framey up to 1.0.1; you have 1.0.2"])

    def test_max_with_fewer_than_three_parts_admits_the_whole_series(self):
        self.assertEqual(self.d({"framey": {"max": "1.9"}}, loader="1.9")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9"}}, loader="1.9.0")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9"}}, loader="1.9.1")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9"}}, loader="1.9.99.1")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "v1.9"}}, loader="1.9.3-rc.1")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9"}}, loader="1.10.0")["badge"], "older")
        self.assertEqual(self.d({"framey": {"max": "1.9"}}, loader="2.0")["badge"], "older")
        self.assertEqual(self.d({"framey": {"max": "1"}}, loader="1.99.9")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1"}}, loader="2.0.0")["badge"], "older")

    def test_min_may_sit_inside_a_series_named_by_a_short_max(self):
        self.assertEqual(self.d({"framey": {"min": "1.9.2", "max": "1.9"}}, loader="1.9.4")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"min": "1.0.2", "max": "1.0"}})["badge"], "ok")
        self.assertEqual(pk.normalize_manifest({"id": "a", "framey": {"min": "1.9.2", "max": "1.9"}})["ok"], True)
        self.assertEqual(pk.normalize_manifest({"id": "a", "framey": {"min": "1.10", "max": "1.9"}})["ok"], False)
        self.assertEqual(pk.normalize_manifest({"id": "a", "framey": {"min": "1.9.3", "max": "1.9.2"}})["ok"], False)

    def test_max_with_three_or_more_parts_is_exact_and_inclusive(self):
        self.assertEqual(self.d({"framey": {"max": "1.9.2"}}, loader="1.9.2")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9.2"}}, loader="1.9.1")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9.2"}}, loader="1.9.3")["badge"], "older")
        self.assertEqual(self.d({"framey": {"max": "1.9.2"}}, loader="1.9.2.1")["badge"], "older")
        self.assertEqual(self.d({"framey": {"max": "1.9.2.0"}}, loader="1.9.2")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9.5"}}, loader="1.9.5")["badge"], "ok")
        self.assertEqual(self.d({"framey": {"max": "1.9.0"}}, loader="1.9.1")["badge"], "older")

    def test_wrong_platform(self):
        r = self.d({"platform": ["linux-aarch64"]}, plat="linux-x86_64")
        self.assertEqual((r["state"], r["badge"]), ("incompatible", "platform"))
        self.assertEqual(r["reasons"], ["built for linux-aarch64; this headset is linux-x86_64"])
        r = self.d({"platform": ["linux-aarch64", "linux-riscv64"]}, plat="linux-x86_64")
        self.assertIn("linux-aarch64 or linux-riscv64", r["reasons"][0])

    def test_api_generation(self):
        r = self.d({"api": 2})
        self.assertEqual((r["state"], r["badge"]), ("incompatible", "api"))
        self.assertEqual(r["reasons"], ["needs API generation 2; this Framey provides 1"])
        self.assertEqual(self.d({"api": 2}, api=2)["badge"], "ok")
        self.assertEqual(self.d({"api": 1}, api=2)["badge"], "ok")

    def test_default_api_generation_is_one(self):
        self.assertEqual(pk.API_GENERATION, 1)
        self.assertEqual(pk.decide({"api": 2}, "1.0.2", "linux-aarch64")["badge"], "api")
        self.assertEqual(pk.decide({"api": 1}, "1.0.2", "linux-aarch64")["badge"], "ok")

    def test_several_reasons_are_all_listed_and_first_wins_badge(self):
        r = self.d({"framey": {"min": "2.0"}, "api": 2, "platform": ["linux-riscv64"]})
        self.assertEqual(len(r["reasons"]), 3)
        self.assertEqual(r["badge"], "newer")
        self.assertEqual(r["state"], "incompatible")
        r = self.d({"api": 2, "platform": ["linux-riscv64"]})
        self.assertEqual(r["badge"], "api")
        self.assertEqual(len(r["reasons"]), 2)

    def test_invalid_declarations_are_not_ok(self):
        for m in (
            {"api": 0},
            {"api": -1},
            {"api": "1"},
            {"api": True},
            {"api": 1.0},
            {"api": 10**9},
            {"framey": "1.0"},
            {"framey": []},
            {"framey": {"min": "banana"}},
            {"framey": {"min": 1}},
            {"framey": {"max": ["1"]}},
            {"framey": {"min": "2.0", "max": "1.0"}},
            {"platform": "linux-aarch64"},
            {"platform": [1]},
            {"platform": ["Linux-ARM"]},
            {"platform": ["windows"]},
            {"platform": ["linux-aarch64"] * 9},
        ):
            with self.subTest(m=m):
                r = self.d(m)
                self.assertEqual((r["state"], r["badge"]), ("incompatible", "unknown"))
                self.assertTrue(r["reasons"])

    def test_non_dict_manifest(self):
        for m in (None, [], "x", 5):
            r = pk.decide(m, "1.0.2", "linux-aarch64")
            self.assertEqual(r["state"], "incompatible")

    def test_unparsable_loader_version_with_framey_constraint(self):
        r = pk.decide({"framey": {"min": "1.0"}}, "garbage", "linux-aarch64")
        self.assertNotEqual(r["state"], "ok")
        self.assertEqual(pk.decide({"platform": ["linux-aarch64"]}, "garbage", "linux-aarch64")["state"], "ok")

    def test_existing_fan_manifest(self):
        fan = {"id": "fan", "name": "Fan Control", "version": "1.0.1", "framey": {"min": "1.0.2"}, "platform": ["linux-aarch64"], "privileged": {"installed": "/etc/frame-fan/.version", "helper": "/etc/frame-fan/update-helper"}}
        self.assertEqual(self.d(fan)["badge"], "ok")
        self.assertEqual(self.d(fan, plat="linux-x86_64")["badge"], "platform")
        self.assertEqual(self.d(fan, loader="1.0.1")["badge"], "newer")

    def test_hostile_manifest_does_not_raise(self):
        cyc = {}
        cyc["framey"] = cyc
        cyc["platform"] = [cyc]
        for m in (cyc, {"framey": {"min": "9" * 100000}}, {"platform": ["linux-x"] * 100000}, {"api": 5}):
            pk.decide(m, "1.0.2", "linux-aarch64")


class Normalize(unittest.TestCase):
    def test_minimal_manifest_defaults(self):
        r = pk.normalize_manifest({"id": "hello"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["errors"], [])
        v = r["value"]
        self.assertEqual((v["id"], v["name"], v["version"], v["short"], v["source"]), ("hello", "hello", "", "", ""))
        self.assertEqual(v["backend"], {"timeout": 10, "idle": 120, "keepalive": False, "concurrency": 1, "memory_mb": 32, "startup_timeout": 10})
        self.assertEqual(v["timeout"], 10)
        self.assertIsNone(v["api"])
        self.assertEqual(v["framey"], {"min": None, "max": None})
        self.assertIsNone(v["platform"])
        self.assertEqual((v["data_version"], v["i18n"], v["companions"], v["privileged"]), (0, {"default": "en"}, [], None))

    def test_full_manifest(self):
        m = {
            "id": "tool",
            "name": "Tool",
            "version": "1.2.0",
            "short": "does things",
            "source": "https://github.com/chaosfox26/tool",
            "api": 1,
            "framey": {"min": "1.0.2", "max": "1.9"},
            "platform": ["linux-aarch64"],
            "backend": {"timeout": 15, "idle": 300, "keepalive": True, "concurrency": 3, "memory_mb": 48, "startup_timeout": 20},
            "data_version": 2,
            "i18n": {"default": "pt-BR"},
            "privileged": {"installed": "/etc/x/.version", "helper": "/etc/x/update-helper"},
            "unknown_field": {"a": 1},
        }
        r = pk.normalize_manifest(m)
        self.assertTrue(r["ok"], r["errors"])
        v = r["value"]
        self.assertEqual(v["api"], 1)
        self.assertEqual(v["framey"], {"min": "1.0.2", "max": "1.9"})
        self.assertEqual(v["backend"], {"timeout": 15, "idle": 300, "keepalive": True, "concurrency": 3, "memory_mb": 48, "startup_timeout": 20})
        self.assertEqual(v["data_version"], 2)
        self.assertEqual(v["i18n"], {"default": "pt-BR"})
        self.assertEqual(v["privileged"], m["privileged"])
        self.assertNotIn("unknown_field", v)

    def test_top_level_timeout_is_alias_and_backend_wins(self):
        self.assertEqual(pk.normalize_manifest({"id": "a", "timeout": 25})["value"]["backend"]["timeout"], 25)
        r = pk.normalize_manifest({"id": "a", "timeout": 25, "backend": {"timeout": 7}})["value"]
        self.assertEqual((r["backend"]["timeout"], r["timeout"]), (7, 7))
        r = pk.normalize_manifest({"id": "a", "timeout": 25, "backend": {"idle": 50}})["value"]
        self.assertEqual(r["backend"]["timeout"], 25)
        self.assertEqual(pk.normalize_manifest({"id": "a", "timeout": 1.5})["value"]["timeout"], 1.5)

    def test_clamps(self):
        for key, low, high, lo_v, hi_v in (
            ("timeout", 0, 500, 1, 60),
            ("idle", 1, 99999, 10, 3600),
            ("concurrency", 0, 50, 1, 8),
            ("startup_timeout", 0, 600, 1, 60),
        ):
            for given, want in ((low, lo_v), (high, hi_v)):
                with self.subTest(key=key, given=given):
                    r = pk.normalize_manifest({"id": "a", "backend": {key: given}})
                    self.assertTrue(r["ok"], r["errors"])
                    self.assertEqual(r["value"]["backend"][key], want)
        r = pk.normalize_manifest({"id": "a", "backend": {"timeout": -5}})
        self.assertEqual(r["value"]["backend"]["timeout"], 1)

    def test_memory_limit_rejects_above_64_and_accepts_64(self):
        r = pk.normalize_manifest({"id": "a", "backend": {"memory_mb": 65}})
        self.assertFalse(r["ok"])
        self.assertIn("backend.memory_mb must be 64 or less", r["errors"])
        r = pk.normalize_manifest({"id": "a", "backend": {"memory_mb": 1e9}})
        self.assertFalse(r["ok"])
        r = pk.normalize_manifest({"id": "a", "backend": {"memory_mb": 64}})
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["value"]["backend"]["memory_mb"], 64)
        self.assertEqual(pk.normalize_manifest({"id": "a", "backend": {"memory_mb": 1}})["value"]["backend"]["memory_mb"], 16)
        self.assertEqual(pk.normalize_manifest({"id": "a"})["value"]["backend"]["memory_mb"], 32)

    def test_wrong_types_are_errors_with_safe_defaults(self):
        for field, bad in (
            ("backend", "x"),
            ("backend", {"timeout": "5"}),
            ("backend", {"timeout": True}),
            ("backend", {"timeout": float("nan")}),
            ("backend", {"timeout": float("inf")}),
            ("backend", {"concurrency": 2.5}),
            ("backend", {"concurrency": True}),
            ("backend", {"memory_mb": "64"}),
            ("backend", {"keepalive": 1}),
            ("backend", {"idle": [120]}),
            ("timeout", "10"),
            ("data_version", "1"),
            ("data_version", -1),
            ("data_version", True),
            ("data_version", 1.5),
            ("i18n", "en"),
            ("i18n", {"default": 5}),
            ("i18n", {"default": "not a locale"}),
            ("name", 5),
            ("version", ["1"]),
            ("short", {}),
            ("source", 5),
            ("companions", "x"),
            ("companions", [5]),
            ("companions", [{}]),
            ("privileged", "x"),
            ("privileged", {"helper": "relative/path"}),
            ("privileged", {"helper": 5}),
            ("id", None),
            ("id", "Bad Id"),
            ("id", "_core"),
            ("id", "x" * 33),
            ("api", 0),
            ("api", "1"),
            ("framey", {"min": "x"}),
            ("platform", ["x"]),
        ):
            with self.subTest(field=field, bad=repr(bad)[:40]):
                m = {"id": "a"}
                m[field] = bad
                r = pk.normalize_manifest(m)
                self.assertFalse(r["ok"])
                self.assertTrue(r["errors"])
                self.assertTrue(all(len(e) <= 300 for e in r["errors"]))
                self.assertIn("backend", r["value"])
                self.assertGreaterEqual(r["value"]["backend"]["timeout"], 1)
                self.assertLessEqual(r["value"]["backend"]["timeout"], 60)

    def test_non_dict_and_garbage_never_raise(self):
        for m in (None, [], "x", 5, b"x", object()):
            r = pk.normalize_manifest(m)
            self.assertEqual((r["ok"], r["value"]), (False, {}))
            self.assertTrue(r["errors"])
        cyc = {"id": "a"}
        cyc["backend"] = cyc
        cyc["companions"] = [cyc]
        cyc["framey"] = cyc
        cyc["privileged"] = cyc
        cyc["i18n"] = cyc
        self.assertFalse(pk.normalize_manifest(cyc)["ok"])
        nasty = [None, True, 0, -1, 10**100, 1.5, float("nan"), "", "x" * 10000, "\x00", [], {}, [[]], {"a": {"b": {}}}, [None] * 1000]
        for key in ("id", "name", "version", "short", "source", "api", "framey", "platform", "timeout", "backend", "data_version", "i18n", "companions", "privileged"):
            for n in nasty:
                r = pk.normalize_manifest({"id": "a", key: n} if key != "id" else {key: n})
                self.assertIn("ok", r)
                self.assertIsInstance(r["errors"], list)
                self.assertLessEqual(len(r["errors"]), 20)

    def test_text_fields_are_cleaned_and_capped(self):
        r = pk.normalize_manifest({"id": "a", "name": "N\x00a\nme" + "x" * 200, "short": "s" * 500, "version": "1.0\x07", "source": "u" * 900})["value"]
        self.assertTrue(r["name"].startswith("Name"))
        self.assertLessEqual(len(r["name"]), 80)
        self.assertEqual(len(r["short"]), 200)
        self.assertEqual(r["version"], "1.0")
        self.assertEqual(len(r["source"]), 300)

    def test_legacy_manifest_still_ok(self):
        r = pk.normalize_manifest({"id": "hello", "name": "Hello", "version": "1.0.0", "short": "hi", "timeout": 5, "main": "main.js"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["value"]["timeout"], 5)

    def test_manifest_with_unparsable_version_text_is_not_rejected(self):
        self.assertTrue(pk.normalize_manifest({"id": "a", "version": "banana"})["ok"])

    def test_companion_declarations_in_manifest(self):
        good = {"name": "tool", "version": "1.2.0", "platform": "linux-aarch64", "asset": "tool-linux-aarch64.tar.gz", "sha256": "a" * 64, "size": 100, "exec": ["tool"]}
        r = pk.normalize_manifest({"id": "a", "companions": [good]})
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["value"]["companions"], [good])
        twice = pk.normalize_manifest({"id": "a", "companions": [good, dict(good)]})
        self.assertFalse(twice["ok"])
        other_platform = dict(good, platform="linux-x86_64", asset="tool-linux-x86_64.tar.gz")
        self.assertTrue(pk.normalize_manifest({"id": "a", "companions": [good, other_platform]})["ok"])
        self.assertFalse(pk.normalize_manifest({"id": "a", "companions": [good] * 17})["ok"])


class Identity(Tmp):
    FULL = {"source": "https://github.com/chaosfox26/frame-fan", "tag": "v1.0.1", "commit": "a" * 40, "digest": "sha256:" + "b" * 64}

    def test_kinds_and_required_fields(self):
        r = pk.identity("release", **self.FULL)
        self.assertEqual(r, {"v": 1, "kind": "release", **self.FULL})
        self.assertEqual(pk.identity("commit", source=self.FULL["source"], commit="abc1234")["kind"], "commit")
        self.assertEqual(pk.identity("branch", source=self.FULL["source"], tag="main")["tag"], "main")
        self.assertEqual(pk.identity("url", url="https://example.com/p.zip")["url"], "https://example.com/p.zip")
        self.assertEqual(pk.identity("local"), {"v": 1, "kind": "local"})
        for kind, kw in (("release", {"source": "s"}), ("release", {"source": "s", "tag": "t"}), ("commit", {"source": "s"}), ("commit", {"commit": "abc1234"}), ("branch", {"source": "s"}), ("url", {}), ("url", {"source": "s"})):
            with self.subTest(kind=kind, kw=kw):
                with self.assertRaises(pk.PkgError) as cm:
                    pk.identity(kind, **kw)
                self.assertEqual(cm.exception.code, "bad_identity")

    def test_invalid_fields(self):
        base = dict(self.FULL)
        for key, bad in (
            ("commit", "ABCDEF1"),
            ("commit", "abc12"),
            ("commit", "g" * 40),
            ("commit", "a" * 65),
            ("commit", 5),
            ("digest", "sha256:" + "z" * 64),
            ("digest", "md5:abc"),
            ("digest", "b" * 63),
            ("digest", 5),
            ("tag", "has space"),
            ("tag", "x" * 101),
            ("tag", "new\nline"),
            ("tag", 5),
            ("source", "a b"),
            ("source", "x" * 301),
            ("source", ["x"]),
        ):
            with self.subTest(key=key, bad=repr(bad)[:20]):
                with self.assertRaises(pk.PkgError):
                    pk.identity("release", **{**base, key: bad})
        for u in ("http://example.com/p.zip", "ftp://x/y", "https://x y", "x" * 600, 5):
            with self.assertRaises(pk.PkgError):
                pk.identity("url", url=u)
        for kind in ("Release", "", None, 5, ["release"], "zip"):
            with self.assertRaises(pk.PkgError):
                pk.identity(kind)

    def test_digest_is_normalised(self):
        h = "AB" * 32
        self.assertEqual(pk.identity("release", **{**self.FULL, "digest": h})["digest"], "sha256:" + h.lower())
        self.assertEqual(pk.identity("release", **{**self.FULL, "digest": "sha256:" + h})["digest"], "sha256:" + h.lower())

    def test_empty_strings_count_as_absent(self):
        r = pk.identity("local", source="", tag="", commit="", digest="", url="")
        self.assertEqual(r, {"v": 1, "kind": "local"})

    def test_write_read_round_trip_without_touching_source_and_version(self):
        stage = self.root / "stage"
        stage.mkdir()
        (stage / ".source").write_bytes(b"https://github.com/chaosfox26/frame-fan\n")
        (stage / ".version").write_bytes(b"0123456789abcdef0123456789abcdef01234567")
        before = {n: ((stage / n).read_bytes(), (stage / n).stat().st_mtime_ns) for n in (".source", ".version")}
        ident = pk.identity("release", **self.FULL)
        pk.write_identity(stage, ident)
        self.assertEqual(pk.read_identity(stage), ident)
        after = {n: ((stage / n).read_bytes(), (stage / n).stat().st_mtime_ns) for n in (".source", ".version")}
        self.assertEqual(before, after)
        self.assertEqual(sorted(p.name for p in stage.iterdir()), [".identity.json", ".source", ".version"])
        self.assertLessEqual((stage / ".identity.json").stat().st_size, 4096)

    def test_write_is_deterministic_and_overwrites(self):
        pk.write_identity(self.root, pk.identity("local"))
        first = (self.root / ".identity.json").read_bytes()
        pk.write_identity(self.root, pk.identity("local"))
        self.assertEqual((self.root / ".identity.json").read_bytes(), first)
        pk.write_identity(self.root, pk.identity("commit", source="s", commit="abcdef1"))
        self.assertEqual(pk.read_identity(self.root)["commit"], "abcdef1")

    def test_write_validates_and_fails_cleanly(self):
        for bad in (None, [], "x", {}, {"kind": "release"}, {"kind": "local", "commit": "NOPE"}):
            with self.assertRaises(pk.PkgError):
                pk.write_identity(self.root, bad)
        self.assertEqual(self.tree(), [])
        with self.assertRaises(pk.PkgError):
            pk.write_identity(self.root / "missing", pk.identity("local"))

    def test_write_ignores_unknown_keys_in_given_dict(self):
        pk.write_identity(self.root, {**pk.identity("local"), "evil": "x" * 10000, "v": 99})
        self.assertEqual(json.loads((self.root / ".identity.json").read_text()), {"kind": "local", "v": 1})

    def test_read_rejects_bad_files(self):
        p = self.root / ".identity.json"
        self.assertIsNone(pk.read_identity(self.root))
        for data in (b"", b"[]", b"7", b"nope", b'{"v":1}', b'{"v":2,"kind":"local"}', b'{"v":1,"kind":"zip"}', b'{"v":1,"kind":"commit","source":"s","commit":"NOPE"}', b'{"v":1,"kind":"local","pad":"' + b"x" * 5000 + b'"}', b"[" * 50000):
            p.write_bytes(data)
            self.assertIsNone(pk.read_identity(self.root), data[:30])
        p.unlink()
        p.mkdir()
        self.assertIsNone(pk.read_identity(self.root))

    def test_read_ignores_unknown_keys(self):
        (self.root / ".identity.json").write_text('{"v":1,"kind":"local","extra":1}')
        self.assertEqual(pk.read_identity(self.root), {"v": 1, "kind": "local"})

    def test_read_refuses_symlink(self):
        real = self.root / "real.json"
        real.write_text('{"v":1,"kind":"local"}')
        try:
            os.symlink(real, self.root / ".identity.json")
        except (OSError, NotImplementedError):
            self.skipTest("this account cannot create symlinks; runs on Linux")
        self.assertIsNone(pk.read_identity(self.root))


class Hygiene(unittest.TestCase):
    def test_modules_have_no_comments_or_docstrings_and_use_stdlib_only(self):
        stdlib = {"ast", "asyncio", "copy", "gzip", "hashlib", "hmac", "io", "json", "math", "os", "platform", "re", "shutil", "stat", "tarfile", "tempfile", "time", "unicodedata", "urllib", "zipfile", "zlib", "pathlib"}
        for mod in (pk, __import__("fy_state")):
            src = Path(mod.__file__).read_text(encoding="utf-8")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    self.assertIsNone(ast.get_docstring(node), mod.__name__)
                if isinstance(node, ast.Import):
                    self.assertTrue({a.name.split(".")[0] for a in node.names} <= stdlib, mod.__name__)
                if isinstance(node, ast.ImportFrom):
                    self.assertIn(node.module.split(".")[0], stdlib, mod.__name__)
            toks = tokenize.generate_tokens(iter(src.splitlines(True)).__next__)
            self.assertEqual([t.string for t in toks if t.type == tokenize.COMMENT], [], mod.__name__)

    def test_import_has_no_side_effects(self):
        import subprocess

        code = "import sys; sys.path.insert(0, %r); import fy_pkg, fy_state; print(sorted(m for m in sys.modules if m in ('ssl','asyncio','urllib.request','http.client','subprocess')))" % str(Path(pk.__file__).parent)
        out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=30, cwd=tempfile.gettempdir())
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")


class LinkedTreeTests(unittest.TestCase):
    def test_a_linked_git_checkout_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            real = Path(d) / "dev"
            (real / ".git").mkdir(parents=True)
            link = Path(d) / "fan"
            try:
                os.symlink(real, link, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not permitted here")
            with self.assertRaises(pk.PkgError) as c:
                pk.replace_guard(link)
            self.assertEqual(c.exception.code, "linked_tree")
            pk.replace_guard(Path(d) / "absent")
            self.assertTrue((real / ".git").is_dir())


if __name__ == "__main__":
    unittest.main()
