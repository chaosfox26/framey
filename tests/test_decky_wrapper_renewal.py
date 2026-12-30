"""Plugins imported by an earlier Decky package get today's wrapper files, and nothing else changes."""

import asyncio
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import fy_decky_runtime
from decky_runtime import importer, renewal, runtime, wrapper
from optional_backend_fixture import install_runtime, package_files, unlock

EARLIER, TODAY = "a" * 64, "b" * 64
OWN = ("backend.py", "decky-provenance.json", "main.js", "plugin.json")


def package(name="Twin", flags=(), size=0):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as bundle:
        bundle.writestr(
            zipfile.ZipInfo("t/plugin.json"), json.dumps({"name": name, "flags": list(flags)})
        )
        bundle.writestr(zipfile.ZipInfo("t/package.json"), '{"version": "1.0.0"}')
        bundle.writestr(zipfile.ZipInfo("t/dist/index.js"), "export default 1;")
        bundle.writestr(zipfile.ZipInfo("t/main.py"), "class Plugin:\n    pass\n")
        bundle.writestr(zipfile.ZipInfo("t/part.bin"), b"x" * size)
    return raw.getvalue()


def snapshot(folder):
    """Every file with its contents and the time it was last written."""
    files = [path for path in folder.rglob("*") if path.is_file()]
    return {str(p.relative_to(folder)): (p.read_bytes(), p.stat().st_mtime_ns) for p in files}


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.plugins = Path(folder.name, "plugins")
        self.plugins.mkdir()
        self.lines = []
        self.host = types.SimpleNamespace(
            PLUGINS=self.plugins,
            CONF=self.plugins.parent / "loader.json",
            log=lambda *words: self.lines.append(" ".join(map(str, words))),
            use=lambda name: None,  # As Framey answers for a part that is missing or damaged.
        )
        self.generation = 5
        status = mock.patch.object(
            fy_decky_runtime, "status", lambda host: {"generation": self.generation}
        )
        status.start()
        self.addCleanup(status.stop)

    def made_by(self, mark):
        patch = mock.patch.object(wrapper, "made_by", lambda: mark)
        patch.start()
        self.addCleanup(patch.stop)

    def old(self, pid="decky-1", **what):
        """A plugin imported by the package before today's, whose page file was a little different."""
        data, path = package(**what), self.plugins / pid
        with mock.patch.object(wrapper, "made_by", lambda: EARLIER):
            importer.import_plugin(data, hashlib.sha256(data).hexdigest(), path, pid)
        with (path / "main.js").open("a") as page:
            page.write("// from an earlier version\n")
        (path / ".catalog.json").write_text('{"format": "decky"}')
        return path

    def mark(self, path):
        return json.loads((path / "plugin.json").read_text())["decky_compat"]["made_by"]


class OnePlugin(Case):
    def setUp(self):
        super().setUp()
        self.path = self.old()
        self.made_by(TODAY)

    def test_an_old_wrapper_becomes_the_one_an_import_would_write_today(self):
        before = snapshot(self.path)
        self.assertEqual(renewal.renew(self.path), "renewed")
        data = package()
        fresh = self.plugins / "fresh"
        importer.import_plugin(data, hashlib.sha256(data).hexdigest(), fresh, "decky-1")
        after = snapshot(self.path)
        for name in OWN:
            self.assertEqual(after[name][0], (fresh / name).read_bytes(), name)
        for name in before.keys() - OWN:
            self.assertEqual(after[name], before[name], name)
        self.assertEqual(after.keys(), before.keys())
        self.assertEqual(self.path.joinpath("main.js").stat().st_mode & 0o777, 0o644)

    def test_the_record_can_tell_later_whether_somebody_changed_frameys_files(self):
        def differing():
            record = json.loads((self.path / "decky-provenance.json").read_text())
            noted = record["framey_files"]
            self.assertEqual(sorted(noted), ["backend.py", "main.js"])
            return [
                name
                for name, digest in noted.items()
                if hashlib.sha256((self.path / name).read_bytes()).hexdigest() != digest
            ]

        self.assertEqual(differing(), ["main.js"], "it got one line more after the import")
        self.assertEqual(renewal.renew(self.path), "renewed")
        self.assertEqual(differing(), [])

    def test_a_second_time_writes_nothing(self):
        renewal.renew(self.path)
        before = snapshot(self.path)
        with mock.patch.object(wrapper, "texts", side_effect=AssertionError("written again")):
            self.assertEqual(renewal.renew(self.path), "same")
        self.assertEqual(snapshot(self.path), before)

    def test_a_record_from_before_files_were_left_out_is_understood(self):
        record = self.path / "decky-provenance.json"
        value = json.loads(record.read_text())
        del value["left_out"]
        record.write_text(json.dumps(value))
        self.assertEqual(renewal.renew(self.path), "renewed")
        self.assertEqual(json.loads(record.read_text())["left_out"], 0)

    def test_a_changed_or_missing_plugin_file_leaves_everything_alone(self):
        for damage in (lambda p: p.write_bytes(b"export default 2;"), Path.unlink):
            with self.subTest(damage=damage):
                damage(self.path / "vendor/decky/dist/index.js")
                before = snapshot(self.path)
                self.assertEqual(renewal.renew(self.path), "changed")
                self.assertEqual(snapshot(self.path), before)

    def test_a_link_in_place_of_a_plugin_file_is_a_change(self):
        original = self.path / "vendor/decky/part.bin"
        other = self.plugins / "same"
        other.write_bytes(original.read_bytes())
        original.unlink()
        original.symlink_to(other)
        self.assertEqual(renewal.renew(self.path), "changed")

    def test_a_plugin_that_may_no_longer_come_in_keeps_its_wrapper(self):
        before = snapshot(self.path)
        answer = {"allowed": False, "code": "held", "note": "Not yet: made up"}
        with mock.patch.object(renewal.decky_flags, "decide", return_value=answer):
            self.assertEqual(renewal.renew(self.path), "refused")
        self.assertEqual(snapshot(self.path), before)

    def test_a_right_on_the_list_is_only_noted_and_gives_nothing(self):
        """What a plugin has is decided by the switch on its card, see fy_admin.py."""
        allowed = {"allowed": True, "code": "administrator", "note": "", "right": "backend"}
        with mock.patch.object(renewal.decky_flags, "decide", return_value=allowed):
            self.assertEqual(renewal.renew(self.path), "renewed")
        manifest = json.loads((self.path / "plugin.json").read_text())
        self.assertEqual(manifest["decky_compat"]["administrator"], "backend")

    def test_todays_note_about_the_plugin_is_taken_over(self):
        answer = {"allowed": True, "code": "administrator", "note": "A new note", "right": "backend"}
        with mock.patch.object(renewal.decky_flags, "decide", return_value=answer) as decide:
            renewal.renew(self.path)
        self.assertEqual(decide.call_args.args, ([], hashlib.sha256(package()).hexdigest(), "Twin"))
        manifest = json.loads((self.path / "plugin.json").read_text())
        self.assertEqual(manifest["decky_compat"]["note"], "A new note")
        # A plugin that came in before there was a switch gets one too.
        self.assertEqual(manifest["decky_compat"]["administrator"], "backend")

    def test_stopped_after_each_file_the_next_start_finishes_it(self):
        real, whole = renewal._put, None
        for stop in range(1, len(OWN)):
            with self.subTest(files_written=stop):
                shutil.rmtree(self.path)
                with mock.patch.object(wrapper, "made_by", lambda: EARLIER):
                    self.old()
                written = []

                def put(folder, name, text):
                    if len(written) == stop:
                        raise OSError("power cut")
                    written.append(name)
                    real(folder, name, text)

                with mock.patch.object(renewal, "_put", put), self.assertRaises(OSError):
                    renewal.renew(self.path)
                self.assertNotIn(
                    "plugin.json", written
                )  # So the next start sees that it is not done.
                self.assertEqual(self.mark(self.path), EARLIER)
                self.assertEqual(renewal.renew(self.path), "renewed")
                contents = {name: data for name, (data, _) in snapshot(self.path).items()}
                whole = whole or contents
                self.assertEqual(contents, whole)

    def test_a_file_left_by_a_power_cut_is_no_obstacle(self):
        (self.path / ".main.js.new").write_text("half")
        self.assertEqual(renewal.renew(self.path), "renewed")
        self.assertFalse((self.path / ".main.js.new").exists())

    def test_every_file_is_safe_on_the_disk_before_plugin_json_says_so(self):
        steps, fsync, replace = [], os.fsync, os.replace

        def synced(number):
            steps.append("folder" if os.path.isdir("/proc/self/fd/%d" % number) else "file")
            fsync(number)

        def replaced(old, new, **where):
            steps.append(new)
            replace(old, new, **where)

        with mock.patch("os.fsync", synced), mock.patch("os.replace", replaced):
            renewal.renew(self.path)
        last = steps.index("plugin.json")
        self.assertEqual(steps[last - 2 : last + 2], ["folder", "file", "plugin.json", "folder"])
        self.assertEqual(steps.count("file"), len(OWN))

    def test_a_plugin_removed_between_two_files_stays_removed(self):
        for away in ("deleted", "moved"):
            with self.subTest(away=away):
                if not self.path.exists():
                    with mock.patch.object(wrapper, "made_by", lambda: EARLIER):
                        self.old()
                real, calls = renewal._put, []

                def put(folder, name, text):
                    calls.append(name)
                    if len(calls) == 2:
                        aside = self.plugins / ".aside"
                        self.path.rename(aside)
                        if away == "deleted":
                            shutil.rmtree(aside)
                    real(folder, name, text)

                with mock.patch.object(renewal, "_put", put):
                    self.assertEqual(renewal.renew(self.path), "gone")
                self.assertFalse(self.path.exists())

    def test_a_plugin_installed_again_meanwhile_is_not_touched(self):
        real = renewal._put
        another = {}

        def put(folder, name, text):
            if not another:
                self.path.rename(self.plugins / ".aside")
                self.path.mkdir()
                (self.path / "plugin.json").write_text("{}")
                another.update(snapshot(self.path))
            real(folder, name, text)

        with mock.patch.object(renewal, "_put", put):
            self.assertEqual(renewal.renew(self.path), "gone")
        self.assertEqual(snapshot(self.path), another)

    def test_other_folders_are_left_alone(self):
        native = self.plugins / "native"
        native.mkdir()
        (native / "plugin.json").write_text('{"id": "native", "name": "Native"}')
        linked = self.plugins / "linked"
        linked.symlink_to(self.path)
        before = snapshot(self.path)
        self.assertEqual(renewal.renew(native), "same")
        self.assertEqual(renewal.renew(linked), "gone")
        self.assertEqual(renewal.renew(self.plugins / "nothing"), "gone")
        self.assertEqual(snapshot(self.path), before)

    def test_two_at_once_is_one_too_many(self):
        inside, go = threading.Event(), threading.Event()
        real = renewal._put

        def put(folder, name, text):
            inside.set()
            go.wait(5)
            real(folder, name, text)

        answers = []
        with mock.patch.object(renewal, "_put", put):
            first = threading.Thread(target=lambda: answers.append(renewal.renew(self.path)))
            first.start()
            self.assertTrue(inside.wait(5))
            self.assertEqual(renewal.renew(self.path), "busy")
            go.set()
            first.join(5)
        self.assertEqual(answers, ["renewed"])

    def test_a_package_without_its_own_list_renews_nothing(self):
        with mock.patch.object(wrapper, "made_by", lambda: ""):
            self.assertEqual(renewal.renew(self.path), "same")


class ManyPlugins(Case):
    def fill(self, count, **what):
        paths = [self.old("decky-%02d" % number, **what) for number in range(count)]
        self.made_by(TODAY)
        return paths

    async def test_all_are_renewed_when_decky_starts(self):
        paths = self.fill(3)
        await runtime.startup(self.host)
        self.assertEqual({self.mark(path) for path in paths}, {TODAY})

    async def test_a_broken_one_never_stops_the_others(self):
        paths = self.fill(10)
        (paths[4] / "plugin.json").write_text("{")
        (paths[5] / "decky-provenance.json").write_text("[]")
        await runtime.startup(self.host)
        self.assertEqual(sum('"%s"' % TODAY in (p / "plugin.json").read_text() for p in paths), 8)
        self.assertTrue(any("decky-04" in line for line in self.lines), self.lines)
        self.assertTrue(any("decky-05" in line for line in self.lines), self.lines)

    async def test_it_stops_when_decky_is_switched_off(self):
        paths = self.fill(4)
        real = renewal.renew

        def renew(path):
            self.generation += 1  # Switched off while the first one is in hand.
            return real(path)

        with mock.patch.object(renewal, "renew", renew):
            await runtime.startup(self.host)
        self.assertEqual([self.mark(path) for path in paths], [TODAY] + [EARLIER] * 3)

    async def test_a_slow_disk_never_keeps_decky_from_starting(self):
        paths = self.fill(10)
        real = renewal.renew

        def slow(path):
            time.sleep(0.05)
            return real(path)

        started = time.monotonic()
        with mock.patch.object(renewal, "renew", slow), mock.patch.object(renewal, "LONGEST", 0.12):
            await runtime.startup(self.host)
        self.assertLess(time.monotonic() - started, 1)
        marks = [self.mark(path) for path in paths]
        self.assertIn(TODAY, marks)
        self.assertIn(EARLIER, marks)
        self.assertTrue(any("next start" in line for line in self.lines), self.lines)
        await runtime.startup(self.host)
        self.assertEqual({self.mark(path) for path in paths}, {TODAY})

    async def test_the_loop_stays_free_meanwhile(self):
        self.fill(1)
        ticks = []

        async def tick():
            while True:
                ticks.append(1)
                await asyncio.sleep(0.01)

        def slow(path):
            time.sleep(0.2)
            return "same"

        clock = asyncio.create_task(tick())
        with mock.patch.object(renewal, "renew", slow):
            await runtime.startup(self.host)
        clock.cancel()
        self.assertGreater(len(ticks), 5)

    async def test_nothing_to_do_costs_next_to_nothing(self):
        self.fill(10, size=1_000_000)
        await runtime.startup(self.host)
        self.lines.clear()
        started = time.monotonic()
        with mock.patch.object(wrapper, "texts", side_effect=AssertionError("written again")):
            await runtime.startup(self.host)
        self.assertLess(
            time.monotonic() - started, 0.2
        )  # 0.05 s is the goal; slow cores measure this.
        self.assertEqual(self.lines, [])

    async def test_what_fails_beside_it_never_keeps_decky_from_starting(self):
        async def broken(host, only=None):
            raise RuntimeError("made up")

        front = types.SimpleNamespace(DECKY="decky", ready=lambda: False, look_again=broken)
        self.host.use = lambda name: front
        with mock.patch.object(renewal, "renew_all", broken):
            await runtime.startup(self.host)
        self.assertEqual(sum("made up" in line for line in self.lines), 2, self.lines)

    async def test_a_host_without_plugins_starts(self):
        self.made_by(TODAY)
        shutil.rmtree(self.plugins)
        await runtime.startup(self.host)
        await runtime.startup(types.SimpleNamespace(log=self.host.log, CONF=self.host.CONF, use=self.host.use))


class WithFramey(unittest.IsolatedAsyncioTestCase):
    async def test_the_new_page_file_is_there_before_framey_loads_the_plugins(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        plugins = home / "plugins"
        plugins.mkdir()
        data, path = package(), plugins / "decky-1"
        with mock.patch.object(wrapper, "made_by", lambda: EARLIER):
            importer.import_plugin(data, hashlib.sha256(data).hexdigest(), path, "decky-1")
        today = (path / "main.js").read_text()
        (path / "main.js").write_text("// from an earlier version")
        descriptor = install_runtime(home, package_files())
        self.addCleanup(unlock, descriptor["root"])
        loaded = []

        class Host:
            HOME, CONF, PLUGINS = home, home / ".config/framey/settings.json", plugins
            API_GENERATION, PLATFORM = 1, "linux-aarch64"

            def log(self, *words):
                pass

            def use(self, name):
                return None

            def decky_runtime_start(self):
                manifest = json.loads((path / "plugin.json").read_text())
                loaded.append(((path / "main.js").read_text(), manifest["decky_compat"]["made_by"]))

        host = Host()
        try:
            state = await fy_decky_runtime.resume(host)
            self.assertTrue(state["enabled"], state)
        finally:
            await fy_decky_runtime.shutdown(host)
        self.assertEqual(loaded, [(today, descriptor["manifest_sha256"])])


class Mark(unittest.TestCase):
    def test_it_is_the_fingerprint_of_the_packages_own_list(self):
        with tempfile.TemporaryDirectory() as folder:
            listed = Path(folder, "manifest.json")
            with mock.patch.object(wrapper, "MANIFEST", listed):
                self.assertEqual(wrapper.made_by(), "")
                listed.write_bytes(b"{}")
                self.assertEqual(wrapper.made_by(), hashlib.sha256(b"{}").hexdigest())

    def test_the_wrapper_runs_under_the_package_from_before_this_work(self):
        # Wrappers are renewed, packages can go back. So these two texts may use only what every
        # package with wrapper_version 2 has. Changing one means: try it under the oldest package.
        report = {"name": "Twin", "frontend_format": "esm", "module_graph": {}, "has_backend": True}
        page = wrapper.main_source({"dist/index.js": b"export default 1"}, report, {})
        self.assertEqual(hashlib.sha256(page.encode()).hexdigest(), PAGE)
        self.assertEqual(hashlib.sha256(wrapper.backend_source().encode()).hexdigest(), HELPER)


PAGE = "ebab66dfa7655e8d22bf0e28b3d1fdaa88d0990ebc18bdd87579aa418a7cef8e"
HELPER = "a6a41bf907f65e9d012fd467c437b05bb4bfab1cc44630833a0a9b6f1233f720"  # test_decky_uninstall.py tries it under an older package.

if __name__ == "__main__":
    unittest.main()
