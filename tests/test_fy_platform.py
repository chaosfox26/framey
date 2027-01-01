"""What Framey does when Steam or SteamOS is not the way it expects."""

import ast
import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_dev
import fy_overlay_browser
import fy_platform as platform
from home_fixture import own_home


def page(title="SharedJSContext", path="/routes/", identifier="PAGE1"):
    return {
        "id": identifier,
        "type": "page",
        "title": title,
        "url": "https://steamloopback.host" + path,
        "webSocketDebuggerUrl": "ws://127.0.0.1:8080/devtools/page/" + identifier,
    }


# Files that keep their own copy, because they must work without fy_platform. The loader is
# one group: its parts move between files, and one missing part must not stop it.
LOADER = ("framey.py", "fy_access.py", "fy_cdp.py", "fy_rescue.py", "fy_surface.py", "fy_way_in.py")
DECKY_PORT = "1337"  # Decky's own address, where its plugins look for their files. Not Steam's.
COPIES = {
    LOADER: {
        platform.DEBUG_HOST,
        platform.DEBUG_PORT,
        platform.PAGE_HOST,
        platform.MAIN_OVERLAY,
        platform.BAR_OVERLAY,
        platform.OVERLAY_KEY,
    },
    ("fy_dev.py",): {
        platform.DEBUG_PORT,
        platform.MAIN_OVERLAY,
        platform.BAR_OVERLAY,
        platform.OVERLAY_KEY,
    },
    ("fy_report.py",): {platform.LINK_OPENER},
    ("decky_runtime/code.py",): {platform.PAGE_HOST},
}
# How to recognise a copy of each fact, whatever its value has become.
SHAPES = {
    r"[\w.-]*steamloopback[\w.-]*": {platform.PAGE_HOST},
    r"valve\.[\w.-]+": {platform.MAIN_OVERLAY, platform.BAR_OVERLAY},
    r"\w*(?:vr|VR)OverlayKey\w*": {platform.OVERLAY_KEY},
    r"/usr/bin/xdg\S*": {platform.LINK_OPENER},
    r"/opt/steamvr/\S*": {platform.OVERLAY_LIBRARY},
    r"127\.0\.0\.1:(\d+)": {str(platform.DEBUG_PORT), DECKY_PORT},
}


def constants(name):
    """Every fixed text and number in a file, and nothing from its comments."""
    docs = set()
    found = []
    for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                docs.add(id(node.body[0].value))
        if isinstance(node, ast.Constant) and id(node) not in docs:
            value = node.value.decode("latin-1") if isinstance(node.value, bytes) else node.value
            if type(value) in (str, int):
                found.append(value)
    return found


def disagreements(sources):
    """Copies that differ from fy_platform, as (file, value). `sources` maps a file to its constants."""
    wrong = []
    for name, values in sources.items():
        for value in values:
            if type(value) is str:
                for shape, right in SHAPES.items():
                    wrong += [
                        (name, text) for text in re.findall(shape, value) if text not in right
                    ]
    for group, facts in COPIES.items():
        values = [value for name in group for value in sources.get(name, ())]
        texts = " ".join(value for value in values if type(value) is str)
        for fact in facts:
            here = fact in values if type(fact) is int else fact in texts
            if not here:
                wrong.append((group[0], fact))
    return wrong


class FactTests(unittest.TestCase):
    """Some files keep their own copy of a fact. Every copy must match fy_platform."""

    def sources(self):
        files = [*ROOT.glob("*.py"), *(ROOT / "inside_steam").glob("*.py"), *(ROOT / "decky_runtime").rglob("*.py")]
        names = [path.relative_to(ROOT).as_posix() for path in files]
        return {name: constants(name) for name in names if name != "fy_platform.py"}

    def test_copies_elsewhere_agree_with_this_module(self):
        self.assertEqual(disagreements(self.sources()), [])

    def test_the_button_looks_for_the_picture_that_the_checking_tool_checks(self):
        self.assertIn('querySelector("img.%s")' % platform.BAR_PICTURE, (ROOT / "bar.js").read_text())
        self.assertIn("platform.BAR_PICTURE", (ROOT / "tools/check_steam.py").read_text())

    def test_changing_any_single_copy_is_noticed(self):
        sources = self.sources()
        changed = 0
        for name, values in sources.items():
            for index, value in enumerate(values):
                for shape, right in SHAPES.items():
                    if type(value) is not str or not re.search(shape, value):
                        continue
                    for fact in right:
                        if fact in value:
                            other = [*values]
                            other[index] = value.replace(fact, fact + "2")
                            with self.subTest(file=name, fact=fact):
                                self.assertTrue(disagreements({**sources, name: other}))
                            changed += 1
        self.assertGreater(changed, 8)

    def test_the_developer_tools_use_these_facts_and_work_without_them(self):
        key = platform.OVERLAY_KEY + "="
        today = platform.DEBUG_PORT, (key + platform.MAIN_OVERLAY, key + platform.BAR_OVERLAY)
        moved = types.SimpleNamespace(
            OVERLAY_KEY="k", DEBUG_PORT=1, MAIN_OVERLAY="main", BAR_OVERLAY="bar"
        )
        for part, facts in ((platform, today), (None, today), (moved, (1, ("k=main", "k=bar")))):
            host = types.SimpleNamespace(use=lambda name, part=part: part)
            self.assertEqual(fy_dev.steam_facts(host), facts)
        page = {"id": "a", "url": "about:blank?k=bar"}
        self.assertEqual(fy_dev.list_targets([page], 1, {}, ("k=main", "k=bar"))[0]["name"], "bar")

    def test_my_own_modules_keep_no_copies(self):
        mine = ("fy_browser", "fy_overlay", "fy_overlay_browser", "fy_panel")
        mine += ("fy_panel_trouble", "fy_panel_window")
        mine += ("fy_steam", "fy_steam_data", "fy_steam_transport", "fy_targets")
        mine += ("fy_steam_page", "fy_steam_places", "fy_steam_messages")
        for name in mine:
            source = (ROOT / (name + ".py")).read_text()
            for fact in (
                *platform.PAGE_NAMES.values(),
                platform.MAIN_OVERLAY,
                platform.BAR_OVERLAY,
            ):
                if fact not in ("Close", "URL", platform.PAGE_NAMES["FOCUS_GETTERS"]):
                    with self.subTest(file=name, fact=fact):
                        self.assertIsNone(
                            re.search(r"(?<![\w$])%s(?![\w$])" % re.escape(fact), source)
                        )

    def test_the_decky_table_calls_steams_windows_the_same(self):
        """The Decky package carries its own table, because it is updated by itself."""
        table = ROOT / "inside_steam/layout-table.json"
        if not table.is_file():
            self.skipTest("this copy has no such table yet")
        parts = json.loads(table.read_text(encoding="utf-8"))["parts"]
        names = platform.PAGE_NAMES
        window = parts["main-window"]
        self.assertEqual(window["path"], names["WINDOWS_ROOT"] + "." + names["WINDOWS"])
        self.assertEqual(window["first_of"], [names["VR_WINDOW"], names["FLAT_WINDOW"]])
        self.assertIn(names["WINDOW_PAGES"], window["has"])
        self.assertEqual(parts["games"]["path"], names["APP_STORE"])

    def test_every_code_the_window_adapters_use_has_words(self):
        codes = set()
        files = "fy_overlay.py", "fy_overlay_browser.py", "fy_panel.py", "fy_panel_window.py"
        for name in files:
            source = (ROOT / name).read_text()
            codes |= set(re.findall(r"""failure\(\s*(?:[^()]*\? ?)?['"]([a-z_]+)['"]""", source, re.I))
            codes |= set(re.findall(r"""Failure\([^()]*["']([a-z]+_[a-z_]+)["']""", source))
            codes |= set(re.findall(r""": failure\('([a-z_]+)'\)""", source))
        # A game in front is ordinary, and the last two only follow a mistake in Framey itself.
        ordinary = {"app_target_unavailable", "invalid_layout", "invalid_launcher_width"}
        self.assertGreater(len(codes), 20)
        self.assertEqual(codes - ordinary - set(platform.WINDOW_PROBLEMS), set())
        for code, problem in platform.WINDOW_PROBLEMS.items():
            with self.subTest(code=code):
                self.assertIn(problem.check, platform.CHECKS)
                self.assertTrue(problem.words.endswith("."))

    def test_no_placeholder_is_left_in_a_page_script(self):
        import fy_steam_data as data

        scripts = [data.PROBE, data.FOCUS, data.VISIBLE_APPS, data._LOOKUP]
        scripts += [fy_overlay_browser._expression(a) for a in ("probe", "ensure", "target")]
        for script in scripts:
            self.assertNotIn("@", script)


class SharedPageTests(unittest.TestCase):
    def test_usual_name_wins_over_the_others(self):
        usual = page()
        self.assertIs(platform.shared_page([page("Steam", identifier="OLD"), usual]), usual)

    def test_every_title_decky_accepts_is_accepted(self):
        for title in platform.SHARED_TITLES:
            with self.subTest(title=title):
                found = page(title)
                self.assertIs(platform.shared_page([page("Other", identifier="X"), found]), found)

    def test_the_other_titles_need_a_steam_interface_address(self):
        self.assertIsNone(platform.shared_page([page("Steam", "/chat/")]))
        self.assertIsNotNone(platform.shared_page([page("Steam", "/index.html?x=1")]))

    def test_steams_own_windows_are_never_taken_for_the_shared_page(self):
        for title in platform.SHARED_TITLES:
            for name in (platform.MAIN_OVERLAY, platform.BAR_OVERLAY, "valve.steam.other"):
                for mark in ("?", "?x=1&", "#"):
                    with self.subTest(title=title, name=name, mark=mark):
                        window = page(title, "/routes/%svrOverlayKey=%s" % (mark, name), "WINDOW")
                        self.assertIsNone(platform.shared_page([window]))
                        shared = page()
                        self.assertIs(platform.shared_page([window, shared]), shared)

    def test_unknown_unclear_and_malformed_lists_find_nothing(self):
        for targets in (
            [],
            [page("New name")],
            [page(), page(identifier="B")],
            [None, 1, {}],
            [page(["x"])],
        ):
            with self.subTest(targets=targets):
                self.assertIsNone(platform.shared_page(targets))


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.lines = []
        self.host = types.SimpleNamespace(log=lambda *a: self.lines.append(" ".join(map(str, a))))
        versions = mock.patch.object(platform, "versions", return_value={"steamos": "9.9.9"})
        versions.start()
        self.addCleanup(versions.stop)
        self.record = platform.get(self.host)

    def test_one_record_per_host(self):
        self.assertIs(platform.get(self.host), self.record)

    def test_a_problem_is_logged_once_until_it_changes(self):
        for _ in range(5):
            self.record.failed("popup", "missing", "factory_unavailable")
        self.assertEqual(len(self.lines), 1)
        self.assertIn("popup", self.lines[0])
        self.assertIn("9.9.9", self.lines[0])
        self.record.worked("popup")
        self.record.worked("popup")
        self.assertEqual(len(self.lines), 2)

    def test_a_flapping_problem_cannot_fill_the_log(self):
        for _ in range(100):
            self.record.failed("popup", "missing", "factory_unavailable")
            self.record.worked("popup")
        self.assertLessEqual(len(self.lines), 6)

    def test_working_from_the_start_is_silent(self):
        self.record.worked("popup", "shared_page")
        self.assertEqual(self.lines, [])
        self.assertEqual(self.record.problems(), [])

    def test_report_and_log_never_carry_free_text(self):
        self.record.failed("popup", "missing", "private words from Steam")
        self.record.failed("made-up", "missing", "x")
        text = json.dumps(self.record.report()) + "".join(self.lines)
        self.assertNotIn("private", text)
        self.assertNotIn("words", text)
        self.assertNotIn("made-up", text)

    def test_the_pages_the_loader_misses_can_be_recorded(self):
        # fy_way_in.py records these two when Steam stops listing its window or its bottom bar.
        host = types.SimpleNamespace(log=lambda *words: None)
        for name in ("main_page", "bar_page"):
            platform.get(host).failed(name, "missing", "not_listed")
        platform.get(host).failed("bar_place", "changed", "place_moved")  # Told by bar.js.
        self.assertEqual(
            [problem["check"] for problem in platform.get(host).problems()],
            ["main_page", "bar_page", "bar_place"],
        )
        self.assertIn("button is missing", platform.CHECKS["bar_page"].without)

    def test_problems_are_told_in_plain_words(self):
        for name in platform.CHECKS:
            self.record.failed(name, "missing", "gone")
        problems = self.record.problems()
        self.assertEqual(len(problems), len(platform.CHECKS))
        for problem in problems:
            self.assertRegex(problem["message"], r"^[A-Z].*\.$")
            self.assertNotRegex(problem["message"], r"(?i)cdp|json|popup|overlay|abi|undefined|_")

    def test_a_failing_log_does_not_break_the_caller(self):
        self.host.log = mock.Mock(side_effect=OSError("full"))
        self.record.failed("popup", "missing", "gone")
        self.assertEqual(len(self.record.problems()), 1)


class ReaderTests(unittest.IsolatedAsyncioTestCase):
    """Plugin reads and links report to the same record."""

    def setUp(self):
        own_home(self)
        self.host = types.SimpleNamespace(
            log=mock.Mock(), steam_caller=lambda pid: ("fixture", pid)
        )

    async def read(self, operation, answer):
        import fy_steam

        class Host(types.SimpleNamespace):
            __hash__ = object.__hash__

        host = Host(**vars(self.host))
        with mock.patch.object(
            fy_steam.SteamReadProvider, "read", mock.AsyncMock(return_value=answer)
        ):
            result = await fy_steam.steam_read(host, {"pid": "sample", "operation": operation})
        await fy_steam.shutdown(host)
        self.assertEqual(result, answer)
        return platform.get(host).report()["checks"]

    async def test_steam_data_that_moved_or_changed_shape_is_recorded(self):
        for code, state in (
            ("capability_unavailable", "missing"),
            ("invalid_provider_result", "changed"),
        ):
            answer = {"ok": False, "available": False, "code": code}
            self.assertEqual(
                await self.read("visibleApps", answer),
                {"steam_data": {"state": state, "code": code}},
            )
            self.assertEqual(
                await self.read("focus", answer), {"focus": {"state": state, "code": code}}
            )

    async def test_ordinary_refusals_are_not_steam_changes(self):
        for code in ("stale_context", "provider_timeout"):
            self.assertEqual(
                await self.read("focus", {"ok": False, "available": False, "code": code}), {}
            )
        good = {"ok": True, "available": True, "data": {}}
        self.assertEqual(await self.read("focus", good), {"focus": {"state": "ok"}})

    async def test_a_missing_link_opener_is_recorded_and_explained(self):
        import fy_browser

        class Host:
            log = mock.Mock()
            enabled = staticmethod(lambda pid: True)
            plugin_dir = staticmethod(Path)
            manifest = staticmethod(lambda folder: {"id": folder.name})

        host = Host()
        with (
            mock.patch.object(platform, "LINK_OPENER", "/nonexistent/opener"),
            mock.patch.object(platform, "has_browser", lambda: True),
        ):
            result = await fy_browser.open_url(
                host, {"pid": "sample", "url": "https://example.com/"}
            )
        await fy_browser.shutdown(host)
        self.assertEqual(result["code"], "browser_unavailable")
        self.assertEqual(result["error"], platform.CHECKS["links"].without)
        self.assertEqual(platform.get(host).report()["checks"]["links"]["state"], "missing")


class SteamVRStartTests(unittest.TestCase):
    def test_every_start_of_steamvr_has_its_own_mark(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            self.assertIsNone(platform.steamvr_started(proc))

            def program(pid, name, began):
                (proc / pid).mkdir(exist_ok=True)
                (proc / pid / "comm").write_text(name + "\n")
                fields = " ".join(["S"] + ["0"] * 18 + [began, "0"])
                (proc / pid / "stat").write_text("%s (odd ) name) %s\n" % (pid, fields))

            program("70", "other", "5")
            (proc / "self").mkdir()
            (proc / "71").mkdir()  # It has just ended.
            self.assertIsNone(platform.steamvr_started(proc))
            program("72", "vrserver", "100")
            first = platform.steamvr_started(proc)
            self.assertTrue(first)
            self.assertEqual(platform.steamvr_started(proc), first)
            program("72", "vrserver", "900")
            self.assertNotEqual(platform.steamvr_started(proc), first)
            self.assertIsNone(platform.steamvr_started(proc / "nothing"))
            self.assertIsNone(platform.steam_started(proc))
            program("73", "steamwebhelper", "200")
            self.assertIsNone(platform.steam_started(proc), "its pages are another program")
            program("74", "steam", "300")
            self.assertEqual(platform.steam_started(proc), "74-300")


class VersionTests(unittest.TestCase):
    def test_reads_only_version_fields_and_survives_missing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(platform.versions(root, root), {})
            (root / "etc").mkdir()
            (root / "etc/os-release").write_text(
                'NAME="SteamOS"\nVERSION_ID=9.9.9\nBUILD_ID="20990101.1"\nVARIANT_ID=vr\nHOME_URL="https://x.invalid/?user=a"\n'
            )
            vr = root / "opt/steamvr/bin"
            vr.mkdir(parents=True)
            (vr / "version.txt").write_text("1234567890\n")
            package = root / ".local/share/Steam/package"
            package.mkdir(parents=True)
            (package / "steam_client_test.manifest").write_text(
                '"test"\n{\n\t"version"\t\t"42"\n}\n'
            )
            self.assertEqual(
                platform.versions(root, root),
                {
                    "steamos": "9.9.9",
                    "build": "20990101.1",
                    "variant": "vr",
                    "steamvr": "1234567890",
                    "steam": "42",
                },
            )

    def test_odd_contents_are_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "etc").mkdir()
            (root / "etc/os-release").write_bytes(
                b"VERSION_ID=/not/a/version\nBUILD_ID=\xff\xfe" + b"1" * 90
            )
            self.assertEqual(platform.versions(root, root), {})


if __name__ == "__main__":
    unittest.main()
