import asyncio
import copy
import errno
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_catalog
from decky_runtime import catalog as decky
from decky_runtime import runtime as provider
from types import SimpleNamespace

SPEC = importlib.util.spec_from_file_location("framey_decky_import_flow", ROOT / "framey.py")
FRAMEY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FRAMEY)
RUNTIME_FILES = (
    "decky_runtime/catalog.py",
    "decky_runtime/importer.py",
    "decky_runtime/code.py",
    "decky_runtime/http.py",
    "decky_runtime/runtime.py",
    "decky_runtime/compat/decky-host.js",
)


def original_package(version="1.0.0", flags=None, extra=None):
    files = {
        "plugin.json": json.dumps(
            {"name": "Original fixture", "flags": flags or [], "api_version": 2}
        ),
        "package.json": json.dumps({"version": version, "type": "module"}),
        "dist/index.js": 'export default () => ({content: "Original panel"});',
        "main.py": 'raise AssertionError("Import inspection must not execute the backend")\n',
        "LICENSE": "Fixture license\n",
    }
    files.update(extra or {})
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in files.items():
            archive.writestr("original/" + name, value)
    return output.getvalue()


class ImportHost:
    def __init__(self, root):
        self.ROOT, self.HOME = root / "loader", root / "home"
        self.PLUGINS = self.ROOT / "plugins"
        self.CONF = self.HOME / ".config/framey/settings.json"
        self.PLUGINS.mkdir(parents=True)
        self.CONF.parent.mkdir(parents=True)
        self.VERSION, self.PLATFORM, self.API_GENERATION = "1.0.2", "linux-aarch64", 1
        self.clock = 1_790_000_000
        self.state = {"prefs": {"dev": {"enabled": True}}}
        self.waiting, self.reloads, self.swaps = set(), [], []
        self.health, self.on_reload, self.on_swap = "", None, None
        self.MODS, self.use = {}, lambda name: None  # No other part of Framey is there.

    def now(self):
        return self.clock

    def settings(self):
        return copy.deepcopy(self.state)

    def pending(self, pid):
        return pid in self.waiting

    def stage_swap(self, pid, fill, **options):
        result = FRAMEY.stage_swap(pid, fill, **options)
        self.swaps.append(pid)
        if self.on_swap:
            self.on_swap(pid)
        return result

    def manifest(self, folder):
        return FRAMEY.manifest(folder)

    async def reload(self, pid):
        self.reloads.append(pid)
        if self.on_reload:
            self.on_reload(pid)

    async def backend_check(self, pid):
        return self.health


class ImportCase(unittest.IsolatedAsyncioTestCase):
    """A Decky Store with one made-up plugin, imported by the real file swap."""

    archive_max = 100_000_000

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="fy-decky-import-flow-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.host = ImportHost(self.root)
        self.patches = mock.patch.multiple(
            FRAMEY,
            ROOT=self.host.ROOT,
            HOME=self.host.HOME,
            CONF=self.host.CONF,
            PLUGINS=self.host.PLUGINS,
            pending=self.host.pending,
        )
        self.patches.start()
        self.addCleanup(self.patches.stop)
        self.payloads = {name: original_package(name) for name in ("2.0.0", "1.0.0")}
        self.hashes = {
            name: hashlib.sha256(data).hexdigest() for name, data in self.payloads.items()
        }
        self.feed = [
            {
                "id": 31,
                "name": "Original fixture",
                "versions": [
                    {"name": name, "hash": self.hashes[name]} for name in ("2.0.0", "1.0.0")
                ],
            }
        ]
        self.archives = {
            decky.CDN + self.hashes[name] + ".zip": data for name, data in self.payloads.items()
        }
        self.downloads, self.before_download = [], None

        async def metadata(url, limit):
            self.assertIn(url, {value["url"] for value in decky.SOURCES.values()})
            return json.dumps(self.feed).encode()

        async def archive(url, limit):
            self.assertEqual(limit, self.archive_max)
            self.downloads.append(url)
            if self.before_download:
                self.before_download()
            return self.archives[url]

        # These are provider transaction tests, not manager verification tests.
        # The core manager's verified-package/state boundary has its own suite.
        self.runtime_enabled = True
        self.lease = SimpleNamespace(entry=provider)
        manager = SimpleNamespace(
            acquire=lambda host: (
                self.lease
                if self.runtime_enabled
                else (_ for _ in ()).throw(RuntimeError("disabled"))
            ),
            current=lambda host, lease: self.runtime_enabled and lease is self.lease,
            status=lambda host: {"enabled": self.runtime_enabled},
        )
        self.manager_patch = mock.patch.dict(sys.modules, {"fy_decky_runtime": manager})
        self.manager_patch.start()
        self.addCleanup(self.manager_patch.stop)
        self.addAsyncCleanup(provider.shutdown, self.host)
        self.catalog = fy_catalog.Catalog(self.host, metadata, archive)
        fy_catalog._instances[self.host] = self.catalog

    async def selection(self, version="1.0.0", source="decky_stable"):
        reply = await self.catalog.details({"source": source, "id": "decky-31"})
        entry = reply["entry"]
        selected = next(value for value in entry["versions"] if value["name"] == version)
        return {
            "source": source,
            "id": "decky-31",
            "identity": entry["identity"],
            "version_identity": selected["identity"],
            "profile": 1,
            "confirm": True,
        }

    async def invoke(self, request):
        self.assertIn(
            "catalog_import",
            fy_catalog.METHODS,
            "The loader must expose a separate confirmed experimental import",
        )
        return await fy_catalog.METHODS["catalog_import"](self.host, request)

    def destination(self):
        return self.host.PLUGINS / "decky-31"


class DeckyImportFlow(ImportCase):
    async def test_selected_nondefault_original_version_is_wrapped_with_bound_receipt(self):
        selected = await self.selection()
        result = await self.invoke(selected)
        self.assertEqual(result.get("ok"), "decky-31", result)
        self.assertEqual(result["version"], "1.0.0")
        self.assertEqual(result["hash"], self.hashes["1.0.0"])
        self.assertEqual(result["profile"], 1)
        self.assertFalse(result["runtime_verified"])
        self.assertFalse(result["updated"])
        self.assertTrue(result["experimental"])
        self.assertEqual(self.host.reloads, ["decky-31"])
        self.assertEqual(self.downloads, [decky.CDN + self.hashes["1.0.0"] + ".zip"])
        destination = self.destination()
        self.assertTrue((destination / "main.js").is_file())
        self.assertTrue((destination / "backend.py").is_file())
        self.assertEqual(
            (destination / "vendor/decky/main.py").read_text(),
            'raise AssertionError("Import inspection must not execute the backend")\n',
        )
        self.assertEqual((destination / "vendor/decky/LICENSE").read_text(), "Fixture license\n")
        receipt = json.loads((destination / ".catalog.json").read_text())
        for field in ("identity", "version_identity", "profile"):
            self.assertEqual(receipt[field], selected[field])
        self.assertEqual(receipt["source"], decky.SOURCES["decky_stable"])
        self.assertEqual(receipt["hash"], self.hashes["1.0.0"])
        self.assertEqual(receipt["version"], "1.0.0")
        self.assertFalse(receipt["runtime_verified"])
        self.assertIsNone(FRAMEY.source({"id": "decky-31"})[0])

    async def test_whether_it_has_to_wait_is_settled_before_its_files_are_in_place(self):
        """So a Framey that is killed at any moment leaves nothing that runs without the person's yes."""
        seen = []

        async def before(host, pid, folder):
            seen.append((pid, self.destination().exists(), (folder / "vendor/decky/dist").is_dir()))

        with mock.patch.object(provider, "before_install", before):
            self.assertEqual((await self.invoke(await self.selection())).get("ok"), "decky-31")
        self.assertEqual(seen, [("decky-31", False, True)])
        shutil.rmtree(self.destination())
        with mock.patch.object(provider, "before_install", side_effect=OSError("full")):
            self.assertNotIn("ok", await self.invoke(await self.selection()))
        self.assertFalse(self.destination().exists())

    async def test_bad_neighbours_are_counted_and_do_not_stop_browsing_or_importing(self):
        self.feed += [{"id": 50 + n, "name": "Neighbour", "versions": []} for n in range(3)]
        self.feed += [{"id": 40, "name": None, "versions": []}, {"id": 41}]
        line = "2 entries in the Decky list could not be read, so they are left out."
        reply = await self.catalog.list({"source": "decky_stable"})
        self.assertEqual((reply["total"], reply["skipped"]), (4, 2))
        self.assertEqual(reply["warning"], line)
        await provider.shutdown(self.host)
        provider._CLOSING.discard(self.host)
        reopened = await self.catalog.list({"source": "decky_stable"})
        self.assertEqual((reopened["origin"], reopened["warning"]), ("cache", line))
        self.host.clock += 86401
        self.feed = "offline"
        older = await self.catalog.list({"source": "decky_stable"})
        self.assertIn("refresh failed", older["warning"])
        self.assertIn(line, older["warning"])
        self.feed = [
            {
                "id": 31,
                "name": "Original fixture",
                "versions": [{"name": "1.0.0", "hash": self.hashes["1.0.0"]}],
            },
            {"id": 40},
        ]
        self.host.clock += 901
        self.assertIn(
            "1 entry in the Decky list could not be read, so it is left out.",
            (await self.catalog.list({"source": "decky_stable"}))["warning"],
        )
        self.assertEqual((await self.invoke(await self.selection()))["ok"], "decky-31")

    async def test_unconfirmed_or_wrong_profile_never_downloads_or_installs(self):
        selected = await self.selection()
        for change in (
            {"confirm": False},
            {"profile": 2},
            {"profile": True},
            {"identity": "bad"},
            {"version_identity": "bad"},
        ):
            result = await self.invoke(selected | change)
            self.assertIn("code", result)
            self.assertNotIn("ok", result)
        self.assertEqual(self.downloads, [])
        self.assertFalse(self.destination().exists())

    async def test_official_source_and_testing_developer_guard_are_enforced(self):
        selected = await self.selection()
        for source in ("custom", "stable", "unknown"):
            self.assertEqual(
                (await self.invoke(selected | {"source": source}))["code"], "bad_source"
            )
        self.host.state["prefs"]["dev"]["enabled"] = False
        self.assertEqual(
            (await self.invoke(selected | {"source": "decky_testing"}))["code"], "dev_off"
        )
        self.assertEqual(self.downloads, [])

    async def test_cross_source_and_stale_listing_or_version_never_fetch_package(self):
        selected = await self.selection()
        self.assertEqual(
            (await self.invoke(selected | {"source": "decky_testing"}))["code"], "stale_catalog"
        )
        self.assertEqual(
            (await self.invoke(selected | {"version_identity": "0" * 64}))["code"], "stale_catalog"
        )
        self.feed[0]["versions"].pop()
        await self.catalog.list({"source": "decky_stable", "refresh": True})
        self.assertEqual((await self.invoke(selected))["code"], "stale_catalog")
        self.assertEqual(self.downloads, [])

    async def test_stale_catalog_cannot_import_when_refresh_fails(self):
        selected = await self.selection()
        self.host.clock += 90000

        async def failed_metadata(url, limit):
            raise OSError("offline")

        provider._SERVICES[self.host].fetcher = failed_metadata
        self.assertEqual((await self.invoke(selected))["code"], "stale_catalog")
        self.assertEqual(self.downloads, [])

    async def test_digest_is_rechecked_after_successful_read_only_inspection(self):
        selected = await self.selection()
        inspected = await self.catalog.assess(selected)
        self.assertTrue(inspected["assessment"]["not_executed"])
        self.archives[decky.CDN + self.hashes["1.0.0"] + ".zip"] = self.payloads["2.0.0"]
        self.assertEqual((await self.invoke(selected))["code"], "digest_mismatch")
        self.assertEqual(len(self.downloads), 2)
        self.assertFalse(self.destination().exists())

    async def test_profile_flags_are_rejected_without_executing_original_backend(self):
        self.payloads["1.0.0"] = original_package(flags=["root"])
        self.hashes["1.0.0"] = hashlib.sha256(self.payloads["1.0.0"]).hexdigest()
        self.feed[0]["versions"][1]["hash"] = self.hashes["1.0.0"]
        self.archives[decky.CDN + self.hashes["1.0.0"] + ".zip"] = self.payloads["1.0.0"]
        result = await self.invoke(await self.selection())
        self.assertEqual(result["code"], "unsupported_profile")
        self.assertFalse(self.destination().exists())

    async def test_a_listed_package_from_the_store_may_run_its_scripts_and_nothing_else(self):
        self.payloads["1.0.0"] = original_package(
            flags=["root"], extra={"assets/on.sh": "#!/bin/sh\n", "assets/other.sh": "#!./on.sh\n"}
        )
        self.hashes["1.0.0"] = hashlib.sha256(self.payloads["1.0.0"]).hexdigest()
        self.feed[0]["versions"][1]["hash"] = self.hashes["1.0.0"]
        self.archives[decky.CDN + self.hashes["1.0.0"] + ".zip"] = self.payloads["1.0.0"]
        listed = self.root / "reviewed.json"
        listed.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "packages": {
                        self.hashes["1.0.0"]: {"note": "Runs without administrator rights."}
                    },
                }
            )
        )
        with mock.patch("decky_runtime.compat.decky_flags.LIST", listed):
            result = await self.invoke(await self.selection())
        self.assertEqual(result.get("ok"), "decky-31", result)
        assets = self.destination() / "vendor/decky/assets"
        self.assertEqual((assets / "on.sh").stat().st_mode & 0o777, 0o755)
        self.assertEqual((assets / "other.sh").stat().st_mode & 0o111, 0)

    async def test_catalog_version_must_match_original_package_version(self):
        self.feed[0]["versions"][1]["name"] = "9.0.0"
        result = await self.invoke(await self.selection("9.0.0"))
        self.assertEqual(result["code"], "identity_mismatch")
        self.assertFalse(self.destination().exists())

    async def test_existing_destination_backup_stage_and_pending_are_preserved_before_download(
        self,
    ):
        selected = await self.selection()
        for name in ("decky-31", ".old-decky-31", ".stage-decky-31"):
            path = self.host.PLUGINS / name
            path.mkdir()
            (path / "user.txt").write_text("keep me")
            result = await self.invoke(selected)
            self.assertNotIn("ok", result)
            self.assertEqual((path / "user.txt").read_text(), "keep me")
            shutil.rmtree(path)
        self.host.waiting.add("decky-31")
        self.assertEqual((await self.invoke(selected))["code"], "pending")
        self.assertEqual(self.downloads, [])

    async def test_a_crash_just_before_the_end_does_not_block_the_import_for_good(self):
        # Framey reserves the folder a moment before filling it, so a cut there leaves it empty.
        self.destination().mkdir()
        selected = await self.selection()
        row = (await self.catalog.details({"source": "decky_stable", "id": "decky-31"}))["entry"]
        self.assertFalse(row["installed"])
        self.assertEqual((await self.invoke(selected)).get("ok"), "decky-31")

    async def test_a_restart_clears_what_a_cut_import_left(self):
        copy = self.root / "after-cut"
        selected = await self.selection()

        def cut_during_swap(pid, fill, **options):
            def filled(stage):
                fill(stage)
                shutil.copytree(self.host.ROOT, copy / "loader")
                for path in self.host.ROOT.parent.glob(".*"):
                    shutil.copytree(path, copy / path.name)

            return FRAMEY.stage_swap(pid, filled, **options)

        self.host.stage_swap = cut_during_swap
        self.assertEqual((await self.invoke(selected)).get("ok"), "decky-31")
        with mock.patch.multiple(FRAMEY, ROOT=copy / "loader", PLUGINS=copy / "loader/plugins"):
            FRAMEY.recover()
        self.assertEqual([p.name for p in copy.rglob("*")], ["loader", "plugins"])

    async def test_broken_destination_symlink_is_never_replaced(self):
        self.destination().symlink_to(self.root / "not-there")
        result = await self.invoke(await self.selection())
        self.assertNotIn("ok", result)
        self.assertTrue(self.destination().is_symlink())
        self.assertEqual(self.downloads, [])

    async def test_destination_introduced_during_download_is_preserved(self):
        def occupy():
            self.destination().mkdir()
            (self.destination() / "user.txt").write_text("appeared during download")

        self.before_download = occupy
        result = await self.invoke(await self.selection())
        self.assertNotIn("ok", result)
        self.assertEqual((self.destination() / "user.txt").read_text(), "appeared during download")
        self.assertFalse(self.host.swaps)

    async def test_stage_backup_and_pending_introduced_during_download_are_preserved(self):
        selected = await self.selection()
        for name in (".stage-decky-31", ".old-decky-31"):
            path = self.host.PLUGINS / name

            def occupy():
                path.mkdir()
                (path / "user.txt").write_text("keep")

            self.before_download = occupy
            self.assertNotIn("ok", await self.invoke(selected))
            self.assertEqual((path / "user.txt").read_text(), "keep")
            shutil.rmtree(path)
        self.before_download = lambda: self.host.waiting.add("decky-31")
        self.assertEqual((await self.invoke(selected))["code"], "pending")
        self.assertFalse(self.destination().exists())

    async def test_oversize_original_is_rejected_before_staging(self):
        self.archives[decky.CDN + self.hashes["1.0.0"] + ".zip"] = b"x" * 5_000_001
        with mock.patch.object(decky.package, "ARCHIVE_MAX", 5_000_000):
            self.assertEqual((await self.invoke(await self.selection()))["code"], "bad_archive")
        self.assertFalse(self.destination().exists())

    async def test_failed_backend_removes_only_new_owned_installation(self):
        self.host.health = "private traceback text should not reach the catalog UI"
        result = await self.invoke(await self.selection())
        self.assertEqual(result["code"], "load_failed")
        self.assertNotIn("traceback", result["error"])
        self.assertFalse(self.destination().exists())
        self.assertEqual(self.host.reloads, ["decky-31", "decky-31"])

    async def test_replacement_before_cleanup_worker_runs_is_not_deleted(self):
        self.host.health = "failed"
        to_thread = asyncio.to_thread
        replaced = []
        saved = self.host.PLUGINS / "saved-import"

        async def replace_before_thread(function, *args, **kwargs):
            if self.host.reloads and self.destination().exists() and not replaced:
                self.destination().rename(saved)
                self.destination().mkdir()
                (self.destination() / "user.txt").write_text("replacement before worker")
                replaced.append(True)
            return await to_thread(function, *args, **kwargs)

        with mock.patch.object(fy_catalog.asyncio, "to_thread", replace_before_thread):
            result = await self.invoke(await self.selection())
        self.assertEqual(result.get("code"), "load_failed", result)
        self.assertEqual(replaced, [True])
        self.assertTrue((self.destination() / "user.txt").exists(), "Rollback deleted replacement")
        self.assertEqual((self.destination() / "user.txt").read_text(), "replacement before worker")
        self.assertTrue((saved / "plugin.json").is_file())

    async def test_replacement_during_atomic_capture_is_kept_for_recovery(self):
        self.host.health = "failed"
        rename = Path.rename
        replaced = []
        saved = self.host.PLUGINS / "saved-import"
        captured_paths = []

        def replace_during_capture(path, target):
            target = Path(target)
            if path == self.destination() and target.parent.name.startswith(
                ".framey-decky-rollback-"
            ):
                rename(path, saved)
                path.mkdir()
                (path / "user.txt").write_text("captured foreign files")
                captured_paths.append(target)
                result = rename(path, target)
                path.mkdir()
                (path / "newer.txt").write_text("newer destination")
                replaced.append(True)
                return result
            return rename(path, target)

        with mock.patch.object(Path, "rename", replace_during_capture):
            result = await self.invoke(await self.selection())
        self.assertEqual(result.get("code"), "load_failed", result)
        self.assertEqual(
            replaced, [True], "Rollback did not atomically capture its deletion candidate"
        )
        self.assertEqual((self.destination() / "newer.txt").read_text(), "newer destination")
        self.assertEqual((captured_paths[0] / "user.txt").read_text(), "captured foreign files")
        self.assertEqual(captured_paths[0].parent.stat().st_mode & 0o777, 0o700)
        self.assertIn(captured_paths[0].parent.name, result["error"])
        self.assertTrue((saved / "plugin.json").is_file())

    async def test_cleanup_failure_retains_owned_capture_and_preserves_new_destination(self):
        self.host.health = "failed"
        rmtree = shutil.rmtree
        retained = []

        def fail_owned_cleanup(path, *args, **kwargs):
            path = Path(path)
            if path == self.destination() or path.parent.name.startswith(".framey-decky-rollback-"):
                retained.append(path)
                if not self.destination().exists():
                    self.destination().mkdir()
                    (self.destination() / "user.txt").write_text("appeared during cleanup")
                raise OSError("controlled cleanup failure")
            return rmtree(path, *args, **kwargs)

        with mock.patch.object(shutil, "rmtree", fail_owned_cleanup):
            result = await self.invoke(await self.selection())
        self.assertEqual(result.get("code"), "load_failed", result)
        self.assertTrue(retained)
        self.assertEqual((self.destination() / "user.txt").read_text(), "appeared during cleanup")
        self.assertTrue((retained[0] / "plugin.json").is_file())
        self.assertIn(retained[0].parent.name, result["error"])

    async def test_failure_does_not_delete_an_installation_replaced_during_reload(self):
        saved = self.host.PLUGINS / "saved-import"

        def replace(pid):
            if not saved.exists():
                self.destination().rename(saved)
                self.destination().mkdir()
                (self.destination() / "user.txt").write_text("external replacement")

        self.host.on_reload = replace
        self.host.health = "failed"
        self.assertEqual((await self.invoke(await self.selection()))["code"], "load_failed")
        self.assertEqual((self.destination() / "user.txt").read_text(), "external replacement")

    async def test_replacement_during_healthy_startup_is_not_reported_as_import_success(self):
        def replace(pid):
            if len(self.host.reloads) == 1:
                self.destination().rename(self.host.PLUGINS / "saved-import")
                self.destination().mkdir()
                (self.destination() / "user.txt").write_text("external replacement")

        self.host.on_reload = replace
        result = await self.invoke(await self.selection())
        self.assertEqual(result.get("code"), "load_failed", result)
        self.assertEqual((self.destination() / "user.txt").read_text(), "external replacement")

    async def test_replacement_after_swap_is_neither_loaded_nor_removed(self):
        def replace(pid):
            self.destination().rename(self.host.PLUGINS / "saved-import")
            self.destination().mkdir()
            (self.destination() / "user.txt").write_text("replacement after swap")

        self.host.on_swap = replace
        self.host.health = "failed"
        self.assertEqual((await self.invoke(await self.selection()))["code"], "load_failed")
        self.assertTrue(
            (self.destination() / "user.txt").exists(), "External replacement was removed"
        )
        self.assertEqual((self.destination() / "user.txt").read_text(), "replacement after swap")
        self.assertEqual(self.host.reloads, [])

    async def test_disabled_runtime_capability_refuses_direct_import(self):
        selected = await self.selection()
        self.runtime_enabled = False
        result = await self.invoke(selected)
        self.assertEqual(result["code"], "runtime_unavailable")
        self.assertEqual(self.downloads, [])

    async def test_an_imported_plugin_is_listed_as_installed_until_it_is_removed(self):
        selected = await self.selection()
        await self.invoke(selected)
        row = (await self.catalog.list({"source": "decky_stable"}))["rows"][0]
        self.assertTrue(row["installed"])
        self.assertTrue(row["catalog_managed"])
        self.assertEqual(row["installed_version"], "1.0.0")
        shutil.rmtree(self.destination())
        entry = (await self.catalog.details({"source": "decky_stable", "id": "decky-31"}))["entry"]
        self.assertFalse(entry["installed"])
        self.assertEqual(entry["installed_version"], "")
        self.assertEqual(entry["identity"], selected["identity"])

    async def test_failed_import_gives_the_real_reason_and_logs_the_private_one(self):
        logged = []
        self.host.log = lambda *parts: logged.append(" ".join(map(str, parts)))
        self.host.health = "No module named made_up_helper"
        result = await self.invoke(await self.selection())
        self.assertNotIn("made_up_helper", result["error"])
        self.assertIn("log", result["error"])
        self.assertTrue(any("made_up_helper" in line for line in logged), logged)

        def replace(pid):
            self.destination().rename(self.host.PLUGINS / "saved-import")
            self.destination().mkdir()

        self.host.health = ""
        self.host.on_swap = replace
        result = await self.invoke(await self.selection())
        self.assertIn("changed", result["error"])

    async def test_import_can_be_cancelled_until_it_is_in_place(self):
        selected = await self.selection()
        clean = sorted(
            p.name for p in self.host.ROOT.parent.rglob("*") if self.host.HOME not in p.parents
        )

        def cancel():
            self.catalog.jobs.job.cancel()

        for stage in ("download", "verify", "install"):
            job_type, moved = type(self.catalog.jobs.job or fy_catalog.current_job()), []
            original = job_type.stage

            def at_stage(job, name):
                original(job, name)
                moved.append(name)
                if name == stage:
                    cancel()

            with mock.patch.object(job_type, "stage", at_stage):
                result = await self.invoke(selected)
            self.assertEqual(result.get("code"), "cancelled", (stage, result))
            self.assertEqual(moved[-1], stage)
            left = sorted(
                p.name for p in self.host.ROOT.parent.rglob("*") if self.host.HOME not in p.parents
            )
            self.assertEqual(left, clean, stage)
            self.assertEqual(self.host.reloads, [])
        late = []

        def too_late(pid):
            with self.assertRaises(fy_catalog.CatalogError) as refused:
                self.catalog.jobs.job.cancel()
            late.append(refused.exception.code)

        self.host.on_reload = too_late
        result = await self.invoke(selected)
        self.assertEqual((result.get("ok"), late), ("decky-31", ["too_late"]))
        last = self.catalog.jobs.last
        self.assertEqual((last["state"], last["action"], last["id"]), ("ok", "import", "decky-31"))

    async def test_a_full_disk_is_named_and_nothing_is_left_behind(self):
        selected = await self.selection()

        def no_space(*args, **kwargs):
            raise OSError(errno.ENOSPC, "No space left on device")

        def files():
            return sorted(
                p.name for p in self.host.ROOT.parent.rglob("*") if self.host.HOME not in p.parents
            )

        before = files()
        for target in ("tempfile.mkdtemp", "decky_runtime.importer._Files.copy", "shutil.copyfile"):
            with self.subTest(target=target):
                with mock.patch(target, no_space), mock.patch("os.link", no_space):
                    result = await self.invoke(selected)
                self.assertEqual(result.get("code"), "storage_full", result)
                self.assertIn("Nothing was changed", result["error"])
                self.assertEqual(files(), before)

    async def test_an_older_package_that_cannot_be_cancelled_says_so(self):
        selected, holding, release = await self.selection(), asyncio.Event(), asyncio.Event()

        async def older_dispatch(host, operation, arg, lease, **_):
            holding.set()
            await release.wait()
            return {"ok": arg["id"], "version": "1.0.0"}

        self.lease.entry = SimpleNamespace(catalog_dispatch=older_dispatch)
        task = asyncio.ensure_future(self.invoke(selected))
        await asyncio.wait_for(holding.wait(), 5)
        self.assertFalse(self.catalog.jobs.last["can_cancel"])
        refused = await self.catalog.cancel({"job": self.catalog.jobs.last["job"]})
        self.assertEqual(refused.get("code"), "cannot_cancel", refused)
        self.assertIn("carries on", refused["error"])
        self.assertEqual(self.catalog.jobs.last["state"], "running")
        release.set()
        self.assertEqual((await task)["ok"], "decky-31")

    async def test_legacy_install_still_refuses_decky(self):
        selected = await self.selection()
        result = await self.catalog.install(selected)
        self.assertEqual(result["code"], "decky_port_required")
        self.assertFalse(self.destination().exists())

    async def test_disable_during_download_never_stages_or_reloads(self):
        selected = await self.selection()
        self.before_download = lambda: setattr(self, "runtime_enabled", False)
        result = await self.invoke(selected)
        self.assertEqual(result["code"], "runtime_unavailable")
        self.assertFalse(self.destination().exists())
        self.assertEqual(self.host.swaps, [])
        self.assertEqual(self.host.reloads, [])

    async def test_disable_after_swap_rolls_back_new_owned_install_without_reloading(self):
        selected = await self.selection()
        self.host.on_swap = lambda _pid: setattr(self, "runtime_enabled", False)
        result = await self.invoke(selected)
        self.assertIn("code", result)
        self.assertNotIn("ok", result)
        self.assertFalse(self.destination().exists())
        self.assertEqual(self.host.reloads, [])


class NewOnlyTransaction(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="fy-decky-new-transaction-")
        self.addCleanup(self.temporary.cleanup)
        self.plugins = Path(self.temporary.name)
        patcher = mock.patch.multiple(FRAMEY, PLUGINS=self.plugins, pending=lambda pid: False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_new_only_transaction_preserves_paths_occupied_before_fill(self):
        for name in ("demo", ".stage-demo", ".old-demo"):
            with self.subTest(path=name):
                path = self.plugins / name
                path.mkdir()
                (path / "user.txt").write_text("keep")
                called = []
                with self.assertRaises(OSError):
                    FRAMEY.stage_swap("demo", lambda stage: called.append(stage), new_only=True)
                self.assertEqual(called, [])
                self.assertEqual((path / "user.txt").read_text(), "keep")
                shutil.rmtree(path)

    def test_new_only_transaction_preserves_destination_introduced_during_fill(self):
        destination = self.plugins / "demo"

        def fill(stage):
            stage.mkdir(exist_ok=True)
            (stage / "main.js").write_text("new")
            destination.mkdir()
            (destination / "user.txt").write_text("keep")

        with self.assertRaises(OSError):
            FRAMEY.stage_swap("demo", fill, new_only=True)
        self.assertEqual((destination / "user.txt").read_text(), "keep")
        self.assertFalse((self.plugins / ".stage-demo").exists())

    def test_new_only_transaction_rechecks_pending_state_after_fill(self):
        waiting = set()

        def fill(stage):
            stage.mkdir(exist_ok=True)
            (stage / "main.js").write_text("new")
            waiting.add("demo")

        with mock.patch.object(FRAMEY, "pending", lambda pid: pid in waiting):
            with self.assertRaises(OSError):
                FRAMEY.stage_swap("demo", fill, new_only=True)
        self.assertFalse((self.plugins / "demo").exists())


class ImportLoaderCapability(unittest.TestCase):
    def test_loader_keeps_optional_payload_out_of_the_mandatory_manifest(self):
        for name in RUNTIME_FILES:
            self.assertNotIn(name, FRAMEY.MANIFEST)
        self.assertEqual(FRAMEY.OWNER.get("catalog_import"), "fy_catalog")
        self.assertNotIn(
            "catalog_import", FRAMEY.LOCKED
        )  # The Store takes the lock itself, only while files change.
        self.assertIn("catalog_import", FRAMEY.RELOAD)
        self.assertIn("fy_decky_runtime.py", FRAMEY.MANIFEST)


if __name__ == "__main__":
    unittest.main()
