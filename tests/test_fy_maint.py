import ast
import inspect
import json
import sys
import tokenize
import types
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_maint as fm
from maint_fixture import A, B, Base, DAY, FIXTURES, NOW, SRC, api_for, commit, decl_text, iso


class ClassifyTests(unittest.TestCase):
    def facts(self, **kw):
        f = {"repo": "acme/widget", "branch": "main", "path": "", "archived": False, "fork_of": "", "commit_at": iso(10), "author_at": "", "release_at": "", "release_tag": "", "decl": None, "decl_note": ""}
        f.update(kw)
        return f

    def label(self, window=365, **kw):
        return fm.classify(self.facts(**kw), NOW, window)["label"]

    def test_precedence_archived_declared_recent(self):
        d = {"by": "example-maintainer", "note": "", "date": "", "file": "plugin.json", "commit": A}
        self.assertEqual(self.label(archived=True, decl=d, commit_at=iso(1)), "archived")
        self.assertEqual(self.label(decl=d, commit_at=iso(1)), "declared")
        self.assertEqual(self.label(commit_at=iso(1)), "recent")
        self.assertEqual(self.label(commit_at=iso(900)), "none")
        self.assertEqual(fm.classify({"unknown": "network"}, NOW, 365)["label"], "unknown")

    def test_exactly_five_labels(self):
        self.assertEqual(set(fm.TITLES), {"archived", "declared", "recent", "none", "unknown"})
        self.assertEqual(fm.TITLES["declared"], "Maintainer-declared unmaintained")
        self.assertEqual(fm.TITLES["recent"], "Recent activity")
        self.assertEqual(fm.TITLES["none"], "No recent activity")

    def test_window_edge(self):
        self.assertEqual(self.label(commit_at=fm.fmt(NOW - 365 * DAY)), "recent")
        self.assertEqual(self.label(commit_at=fm.fmt(NOW - 365 * DAY - 1)), "none")

    def test_window_bounds(self):
        self.assertEqual(fm.window(1), 30)
        self.assertEqual(fm.window(29), 30)
        self.assertEqual(fm.window(30), 30)
        self.assertEqual(fm.window(1825), 1825)
        self.assertEqual(fm.window(10**9), 1825)
        for bad in ("x", None, True, 365.5, [], {}):
            self.assertEqual(fm.window(bad), 365)
        self.assertEqual(self.label(window=1, commit_at=iso(20)), "recent")
        self.assertEqual(self.label(window=10**6, commit_at=iso(1800)), "recent")
        self.assertEqual(self.label(window=10**6, commit_at=iso(1900)), "none")
        self.assertEqual(self.label(window="x", commit_at=iso(300)), "recent")

    def test_none_says_not_abandonment(self):
        r = fm.classify(self.facts(commit_at=iso(900)), NOW, 365)
        self.assertIn("does not establish abandonment", r["reason"])
        self.assertIn("stable software may need few changes", r["reason"])

    def test_future_dates_are_ignored(self):
        r = fm.classify(self.facts(commit_at=fm.fmt(NOW + 30 * DAY)), NOW, 365)
        self.assertEqual(r["label"], "none")
        self.assertTrue(any("future" in e for e in r["evidence"]))
        self.assertEqual(self.label(commit_at=iso(800), release_at=fm.fmt(NOW + 30 * DAY)), "none")

    def test_release_counts_for_whole_repository_only(self):
        self.assertEqual(self.label(commit_at=iso(900), release_at=iso(10)), "recent")
        r = fm.classify(self.facts(path="plugins/x", commit_at=iso(900), release_at=iso(10), release_tag="v2"), NOW, 365)
        self.assertEqual(r["label"], "none")
        self.assertTrue(any("repository-wide" in e for e in r["evidence"]))
        self.assertTrue(any("under plugins/x" in e for e in r["evidence"]))

    def test_whole_repository_evidence(self):
        r = fm.classify(self.facts(), NOW, 365)
        self.assertTrue(any("whole repository" in e for e in r["evidence"]))

    def test_unknown_wording(self):
        zip_ = fm.classify({"unknown": "no_source"}, NOW, 365)["reason"]
        self.assertIn("ZIP with no upstream source", zip_)
        for code in ("unavailable", "rate_limited", "network"):
            self.assertTrue(fm.classify({"unknown": code}, NOW, 365)["reason"].startswith("Could not check"), code)
        self.assertIn("not proof", fm.classify({"unknown": "unavailable"}, NOW, 365)["reason"])
        self.assertEqual(fm.classify(None, NOW, 365)["label"], "unknown")
        self.assertEqual(fm.classify({"unknown": "bogus"}, NOW, 365)["reason"], fm.UNKNOWN["unchecked"])

    def test_author_date_shown_only_when_different(self):
        r = fm.classify(self.facts(commit_at=iso(10), author_at=iso(40)), NOW, 365)
        self.assertTrue(any("authored" in e for e in r["evidence"]))
        r = fm.classify(self.facts(commit_at=iso(10)), NOW, 365)
        self.assertFalse(any("authored" in e for e in r["evidence"]))

    def test_stamp_parsing(self):
        self.assertEqual(fm.parse_stamp("2026-10-09T00:00:00Z"), NOW)
        self.assertEqual(fm.parse_stamp("2026-10-09T02:00:00+02:00"), NOW)
        self.assertEqual(fm.parse_stamp("2026-10-09T00:00:00.123Z"), NOW)
        for bad in ("2026-13-09T00:00:00Z", "2026-10-09", "", None, 5, "2026-10-09T25:00:00Z", "0001-01-01T00:00:00Z", "9999-01-01T00:00:00Z"):
            self.assertIsNone(fm.parse_stamp(bad), bad)


class FixtureTests(Base):
    async def test_every_fixture(self):
        files = sorted(FIXTURES.glob("*.json"))
        self.assertGreaterEqual(len(files), 12)
        for f in files:
            with self.subTest(fixture=f.name):
                fx = json.loads(f.read_text())
                self.setUp()
                h = self.h
                h.api, h.t = fx["api"], fm.parse_stamp(fx["now"])
                p = dict(fx["plugin"])
                h.add(p.pop("id"), **p)
                r = await fm.check_one(h, "demo")
                e = fx["expect"]
                self.assertEqual(r["label"], e["label"], fx["note"])
                for k in ("scope", "fork_of", "repo", "path", "release_at", "commit_at"):
                    if k in e:
                        self.assertEqual(r[k], e[k], k)
                if "declaration" in e:
                    if e["declaration"] is None:
                        self.assertIsNone(r["declaration"])
                    else:
                        for k, v in e["declaration"].items():
                            self.assertEqual(r["declaration"][k], v, k)
                for part in e.get("reason_has", []):
                    self.assertIn(part, r["reason"])
                for part in e.get("evidence_has", []):
                    self.assertTrue(any(part in x for x in r["evidence"]), part)
                if "note_has" in e:
                    self.assertIn(e["note_has"], r["declaration_note"])
                    self.assertTrue(any(e["note_has"] in x for x in r["evidence"]))
                for part in e.get("no_calls", []):
                    self.assertEqual(h.calls_with(part), [], part)
                for part in e.get("calls_have", []):
                    self.assertTrue(h.calls_with(part), part)
                if "all_calls_have" in e:
                    self.assertTrue(all(e["all_calls_have"] in c for c in h.calls))
                self.assertFalse(r["stale"])
                self.assertIsNone(r["failure"])
                self.assertEqual(r["checked_at"], h.t)

    async def test_archived_stops_before_declaration_and_still_reads_commit_and_release(self):
        h = self.host(api_for(archived=True, plugin_text=decl_text(status="unmaintained", by="x")))
        h.add("demo", source=SRC)
        r = await fm.check_one(h, "demo")
        self.assertEqual(r["label"], "archived")
        self.assertEqual(len(h.calls), 3)
        self.assertEqual(h.calls_with("contents"), [])
        self.assertTrue(r["archived"])


class SourceTests(Base):
    async def test_zip_install_has_no_source(self):
        h = self.host()
        h.add("demo")
        r = await fm.check_one(h, "demo")
        self.assertEqual(r["label"], "unknown")
        self.assertIn("ZIP with no upstream source", r["reason"])
        self.assertEqual(h.calls, [])
        self.assertFalse(r["stale"])
        self.assertEqual(r["repo"], "")

    async def test_non_github_sources_are_unsupported(self):
        for src in ("https://gitlab.com/acme/widget", "http://github.com/acme/widget", "https://github.com/acme", "https://github.com/acme/widget/blob/main/x", "ftp://github.com/acme/widget", "git@github.com:acme/widget.git", "https://example.com/github.com/acme/widget", "https://github.com:8080/acme/widget", "https://user@github.com/acme/widget", "not a url", "https://github.com/../widget", "https://github.com/acme/..", "https://github.com/acme/widget/tree/../x"):
            with self.subTest(src=src):
                self.setUp()
                h = self.host()
                h.add("demo", source=src)
                r = await fm.check_one(h, "demo")
                self.assertEqual(r["label"], "unknown")
                self.assertIn("not a GitHub repository", r["reason"])
                self.assertEqual(h.calls, [])
                self.assertEqual(r["source"], fm.text(src, 200))

    async def test_dot_source_file_is_read(self):
        h = self.host(api_for())
        h.add("demo", dot_source=SRC + "\n")
        r = await fm.check_one(h, "demo")
        self.assertEqual(r["repo"], "acme/widget")

    async def test_first_usable_source_wins(self):
        h = self.host(api_for())
        h.add("demo", source=SRC, dot_source="https://gitlab.com/x/y")
        r = await fm.check_one(h, "demo")
        self.assertEqual(r["repo"], "acme/widget")

    async def test_git_suffix_and_case(self):
        h = self.host(api_for())
        h.add("demo", source="https://github.com/Acme/Widget.git")
        await fm.check_one(h, "demo")
        self.assertTrue(h.calls[0].endswith("/repos/Acme/Widget"))

    async def test_source_path_from_manifest(self):
        h = self.host()
        h.api.update({"repos/acme/suite": {"full_name": "acme/suite", "archived": False, "default_branch": "main"}, "repos/acme/suite/commits?path=tools/demo": [commit(B, iso(5))]})
        h.add("demo", source="https://github.com/acme/suite", source_path="tools/demo")
        r = await fm.check_one(h, "demo")
        self.assertEqual(r["scope"], "plugin path")
        self.assertEqual(r["path"], "tools/demo")
        self.assertTrue(h.calls_with("contents/tools/demo/plugin.json"))

    async def test_hostile_source_path_is_not_checked_as_whole_repository(self):
        for p in ("../x", "a/../b", 5, "a b", "x" * 300, "a\\b", "a?b=c"):
            with self.subTest(p=p):
                self.setUp()
                h = self.host(api_for())
                h.add("demo", source=SRC, source_path=p)
                r = await fm.check_one(h, "demo")
                self.assertEqual(r["scope"], "")
                self.assertEqual(r["label"], "unknown")
                self.assertIn("source path", r["reason"])
                self.assertEqual(h.calls, [])

    async def test_branch_from_tree_link(self):
        h = self.host(api_for())
        h.api["repos/acme/widget/commits"] = [commit(A, iso(3))]
        h.add("demo", source=SRC + "/tree/dev")
        r = await fm.check_one(h, "demo")
        self.assertEqual(r["branch"], "dev")
        self.assertTrue(h.calls_with("sha=dev"))

    async def test_default_branch_is_recorded(self):
        h = self.host(api_for())
        h.add("demo", source=SRC)
        r = await fm.check_one(h, "demo")
        self.assertEqual(r["branch"], "main")
        self.assertTrue(h.calls_with("sha=main"))

    async def test_monorepo_and_whole_repository_scopes(self):
        h = self.host(api_for("acme/suite"))
        h.api["repos/acme/suite/commits?path=plugins/a"] = [commit(B, iso(2000))]
        h.add("a", source="https://github.com/acme/suite/tree/main/plugins/a")
        h.add("b", source="https://github.com/acme/suite")
        out = await fm.check_all(h, h.manifests())
        self.assertEqual(out["a"]["scope"], "plugin path")
        self.assertEqual(out["a"]["label"], "none")
        self.assertEqual(out["b"]["scope"], "whole repository")
        self.assertEqual(out["b"]["label"], "recent")
        self.assertTrue(any("whole repository" in e for e in out["b"]["evidence"]))
        self.assertTrue(any("under plugins/a" in e for e in out["a"]["evidence"]))

    async def test_unknown_plugin_id_helpers(self):
        h = self.host()
        self.assertEqual(fm.describe(h, 5)["unknown"], "no_source")
        self.assertEqual(fm.describe(h, "_core")["unknown"], "unsupported")


class ForkTests(Base):
    async def test_fork_is_assessed_itself(self):
        h = self.host(api_for("forker/widget", fork=True, parent="upstream/widget", commit_at=iso(900)))
        h.api.update(api_for("upstream/widget", commit_at=iso(2)))
        h.add("demo", source="https://github.com/forker/widget")
        r = await fm.check_one(h, "demo")
        self.assertEqual((r["repo"], r["fork_of"], r["label"]), ("forker/widget", "upstream/widget", "none"))
        self.assertEqual(h.calls_with("upstream/widget"), [])

    async def test_fork_flag_without_parent_records_nothing(self):
        h = self.host(api_for(fork=True))
        h.add("demo", source=SRC)
        self.assertEqual((await fm.check_one(h, "demo"))["fork_of"], "")

    async def test_renamed_repository_uses_reported_name(self):
        h = self.host(api_for())
        h.api["repos/acme/widget"]["full_name"] = "acme/widget-new"
        h.add("demo", source=SRC)
        self.assertEqual((await fm.check_one(h, "demo"))["repo"], "acme/widget-new")


class BackgroundAndMethodsTests(Base):
    async def test_background_off_by_default_does_nothing(self):
        h = self.host(api_for())
        h.add("demo", source=SRC)
        self.assertIsNone(await fm.background(h, h.manifests()))
        self.assertEqual(h.calls, [])
        self.assertEqual(await fm.METHODS["maint_prefs"](h, None), {"maint.enabled_background": False, "maint.window_days": 365})

    async def test_background_runs_at_most_weekly_with_jitter(self):
        h = self.host(api_for())
        h.add("demo", source=SRC)
        await fm.METHODS["maint_prefs"](h, {"maint.enabled_background": True})
        h.rnd = 0.5
        out = await fm.background(h, h.manifests(), NOW)
        self.assertEqual(out["demo"]["label"], "recent")
        self.assertEqual(h.stored()["bg_next"], int(NOW + 7 * DAY + 0.5 * DAY))
        n = len(h.calls)
        self.assertIsNone(await fm.background(h, h.manifests(), NOW + 7 * DAY))
        self.assertIsNone(await fm.background(h, h.manifests(), NOW + 7 * DAY + DAY // 2 - 1))
        self.assertEqual(len(h.calls), n)
        self.assertIsNotNone(await fm.background(h, h.manifests(), NOW + 7 * DAY + DAY // 2))
        self.assertGreater(len(h.calls), n)
        for r in (0.0, 0.999999):
            h.rnd = r
            await fm.background(h, h.manifests(), NOW + 100 * DAY)
            nxt = h.stored()["bg_next"]
            self.assertTrue(NOW + 107 * DAY <= nxt < NOW + 108 * DAY)
            h.t = NOW
            s = fm.load(h)
            s["bg_next"] = 0
            fm.save(h, s)

    async def test_methods_table(self):
        self.assertEqual(set(fm.METHODS), {"maint_get", "maint_refresh", "maint_prefs"})
        for fn in fm.METHODS.values():
            self.assertTrue(inspect.iscoroutinefunction(fn))

    async def test_maint_get(self):
        h = self.host(api_for())
        h.add("demo", source=SRC)
        h.add("zipped")
        r = await fm.METHODS["maint_get"](h, {"id": "demo"})
        self.assertEqual((r["id"], r["label"], r["stale"]), ("demo", "unknown", True))
        self.assertEqual(h.calls, [])
        r = await fm.METHODS["maint_get"](h, {"ids": ["demo", "zipped"]})
        self.assertEqual(set(r["records"]), {"demo", "zipped"})
        self.assertEqual(r["records"]["zipped"]["label"], "unknown")
        r = await fm.METHODS["maint_get"](h, {"source": SRC})
        self.assertEqual(r["source"], SRC)
        for bad in (None, {}, {"id": "nope"}, {"id": 5}, {"id": "_core"}, {"ids": "demo"}, {"ids": ["nope"]}, {"ids": ["demo"] * 65}, "demo", []):
            r = await fm.METHODS["maint_get"](h, bad)
            self.assertIn("error", r, bad)
            self.assertIn("code", r)
        self.assertEqual(h.calls, [])

    async def test_maint_refresh_one_and_all(self):
        h = self.host(api_for())
        h.add("demo", source=SRC)
        h.add("zipped")
        r = await fm.METHODS["maint_refresh"](h, {"id": "demo"})
        self.assertEqual(r["label"], "recent")
        n = len(h.calls)
        r = await fm.METHODS["maint_refresh"](h, {"id": "all"})
        self.assertEqual(set(r["records"]), {"demo", "zipped"})
        self.assertGreater(len(h.calls), n)
        for bad in (None, {}, {"id": "nope"}, {"id": 5}, {"id": "ALL"}):
            self.assertIn("error", await fm.METHODS["maint_refresh"](h, bad))

    async def test_maint_refresh_while_busy(self):
        h = self.host(api_for())
        h.add("demo", source=SRC)
        fm.BUSY["on"] = True
        r = await fm.METHODS["maint_refresh"](h, {"id": "demo"})
        self.assertEqual(r["code"], "busy")
        self.assertEqual(h.calls, [])

    async def test_maint_prefs_validation_and_persistence(self):
        h = self.host()
        p = fm.METHODS["maint_prefs"]
        r = await p(h, {"maint.window_days": 90, "maint.enabled_background": True})
        self.assertEqual(r, {"maint.enabled_background": True, "maint.window_days": 90})
        self.assertEqual(await p(h, {}), r)
        self.assertEqual(h.stored()["prefs"], {"enabled_background": True, "window_days": 90})
        for bad in ({"maint.window_days": 29}, {"maint.window_days": 1826}, {"maint.window_days": "90"}, {"maint.window_days": True}, {"maint.window_days": 90.5}, {"maint.enabled_background": 1}, {"maint.enabled_background": "yes"}, {"window_days": 90}, {"maint.other": 1}, {"maint.window_days": 100, "x": 1}):
            r = await p(h, bad)
            self.assertIn("error", r, bad)
        self.assertEqual(h.stored()["prefs"], {"enabled_background": True, "window_days": 90})
        self.assertEqual((await p(h, {"maint.window_days": 30}))["maint.window_days"], 30)
        self.assertEqual((await p(h, {"maint.window_days": 1825}))["maint.window_days"], 1825)

    async def test_an_address_without_a_plugin(self):
        h = self.host(api_for("acme/catalog", commit_at=iso(4)))
        r = await fm.check_one(h, {"source": "https://github.com/acme/catalog"}, force=False)
        self.assertEqual((r["id"], r["label"], r["repo"]), (None, "recent", "acme/catalog"))
        n = len(h.calls)
        await fm.check_one(h, {"source": "https://github.com/acme/catalog"}, force=False)
        self.assertEqual(len(h.calls), n)
        r = await fm.check_one(h, {"source": "https://example.org/x"}, force=False)
        self.assertEqual(r["label"], "unknown")
        self.assertEqual(len(h.calls), n)

    async def test_methods_never_raise(self):
        h = self.host()
        h.manifest = lambda d: (_ for _ in ()).throw(RuntimeError("boom"))
        r = await fm.METHODS["maint_get"](h, {"id": "demo"})
        self.assertEqual(r["code"], "failed")


class SourceCodeTests(unittest.TestCase):
    path = Path(__file__).resolve().parent.parent / "fy_maint.py"

    def test_no_comments_and_no_docstrings(self):
        src = self.path.read_text()
        with open(self.path, "rb") as f:
            self.assertEqual([t for t in tokenize.tokenize(f.readline) if t.type == tokenize.COMMENT], [])
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                self.assertIsNone(ast.get_docstring(node))

    def test_python39_grammar_and_stdlib_only(self):
        tree = ast.parse(self.path.read_text(), feature_version=(3, 9))
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                mods.add((n.module or "").split(".")[0])
        self.assertTrue(mods <= set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else True, mods)
        self.assertFalse({m for m in mods if m.startswith("fy_") or m == "framey"})

    def test_no_pushed_at_no_timers_no_polling(self):
        src = self.path.read_text()
        for word in ("pushed_at", "updated_at", "call_later", "call_at", "while True", "Authorization", "token", "threading"):
            self.assertNotIn(word, src, word)
        self.assertNotIn("asyncio.sleep", src)

    def test_no_side_effects_at_import(self):
        self.assertEqual(fm.BUSY, {"on": False})


class ClockSkewTests(unittest.TestCase):
    def test_timestamps_from_the_future_are_clamped_to_now(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            conf = Path(d) / "config.json"
            far = 4_000_000_000
            (Path(d) / "maint.json").write_text(json.dumps({
                "bg_next": far,
                "limit": {"until": far, "at": far, "reason": "x"},
                "entries": {"a/b@main#": {"ok_at": far, "facts": None, "fail": None, "retry_after": far}},
            }))
            host = types.SimpleNamespace(CONF=conf, now=lambda: 1_000_000)
            s = fm.load(host)
            self.assertLessEqual(s["bg_next"], 1_000_000 + fm.WEEK + fm.DAY)
            self.assertLessEqual(s["limit"]["until"], 1_000_000 + fm.WAIT_MAX)
            self.assertLessEqual(s["limit"]["at"], 1_000_000)
            for e in s["entries"].values():
                self.assertLessEqual(e["ok_at"], 1_000_000)
                self.assertLessEqual(e["retry_after"], 1_000_000 + fm.WEEK)


if __name__ == "__main__":
    unittest.main()
