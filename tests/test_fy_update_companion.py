import hashlib
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_update_companion
from updates_fixture import (
    Base,
    rel_json,
)


class CompanionTests(Base):
    def setUp(self):
        super().setUp()
        h = self.host
        self.data = b"archive-bytes"
        self.digest = "sha256:" + hashlib.sha256(self.data).hexdigest()
        self.spec = {"name": "tool", "version": "1.2.0", "platform": "linux-aarch64", "asset": "tool.tar.gz", "sha256": hashlib.sha256(self.data).hexdigest(), "size": len(self.data), "exec": ["tool"]}
        h.add("demo", "1.2.0", companions=[self.spec])
        self.url = "https://github.com/o/r/releases/download/v1.2.0/tool.tar.gz"
        h.assets = {self.url: self.data}
        h.api["o/r/releases/tags/v1.2.0"] = rel_json("v1.2.0", assets=[{"name": "tool.tar.gz", "browser_download_url": self.url, "digest": self.digest}])
        self.installed = []

        def companions(m):
            return [self.spec] if m["id"] == "demo" else []

        def install(data, spec, dest):
            self.installed.append((data, spec, dest))
            return {"files": ["tool"], "exec": ["tool"]}

        h.pkg = types.SimpleNamespace(companions=companions, install_companion=install)

    async def test_verified_download_and_install(self):
        r = await self.up.companion_fetch("demo", "tool")
        self.assertEqual(r["ok"], "tool")
        self.assertEqual(r["digest"], "verified")
        self.assertIn("not a signature", r["note"])
        dest = self.host.HOME / ".local/share/framey/demo/bin"
        self.assertEqual(Path(r["path"]), dest / "tool-1.2.0" / "tool")
        self.assertEqual(self.installed[0][2], dest)
        self.assertEqual(self.installed[0][0], self.data)
        self.assertEqual(self.host.fetched[2], fy_update_companion.HOSTS)
        self.assertEqual(self.host.fetched[3], fy_update_companion.SIZE_MAX)
        self.assertEqual(self.host.stages(), [(s, st) for s in fy_update_companion.STAGES for st in ("running", "ok")])
        self.assertEqual({e["total"] for e in self.host.events}, {4})

    async def test_measured_bytes_on_download(self):
        await self.up.companion_fetch("demo", "tool")
        dl = [e for e in self.host.events if e["stage"] == "download" and e["state"] == "ok"][0]
        self.assertEqual(dl["measured"], {"done": len(self.data), "total": len(self.data)})

    async def test_digest_mismatch_stops_before_extraction(self):
        self.host.assets[self.url] = b"tampered"
        r = await self.up.companion_fetch("demo", "tool")
        self.assertEqual((r["code"], r["stage"]), ("digest_mismatch", "verify"))
        self.assertEqual(self.installed, [])
        self.assertNotIn(("unpack", "running"), self.host.stages())

    async def test_absent_digest_is_reported(self):
        self.host.api["o/r/releases/tags/v1.2.0"] = rel_json("v1.2.0", assets=[{"name": "tool.tar.gz", "browser_download_url": self.url}])
        r = await self.up.companion_fetch("demo", "tool")
        self.assertEqual(r["digest"], "no digest published")
        self.assertEqual(len(self.installed), 1)

    async def test_published_digest_must_agree_with_manifest(self):
        other = b"other"
        self.host.api["o/r/releases/tags/v1.2.0"] = rel_json("v1.2.0", assets=[{"name": "tool.tar.gz", "browser_download_url": self.url, "digest": "sha256:" + hashlib.sha256(self.data).hexdigest()}])
        self.spec["sha256"] = hashlib.sha256(other).hexdigest()
        r = await self.up.companion_fetch("demo", "tool")
        self.assertEqual(r["code"], "digest_mismatch")
        self.assertEqual(self.installed, [])

    async def test_asset_outside_own_repository_refused(self):
        for bad in ("https://github.com/evil/r/releases/download/v1.2.0/tool.tar.gz", "http://github.com/o/r/releases/download/v1.2.0/tool.tar.gz", "https://evil.example/o/r/releases/download/v1.2.0/tool.tar.gz", "https://github.com/o/r/archive/x.zip"):
            self.host.api["o/r/releases/tags/v1.2.0"] = rel_json("v1.2.0", assets=[{"name": "tool.tar.gz", "browser_download_url": bad}])
            r = await self.up.companion_fetch("demo", "tool")
            self.assertEqual(r["code"], "bad_asset", bad)
        self.assertEqual(self.installed, [])

    async def test_missing_release_or_asset(self):
        del self.host.api["o/r/releases/tags/v1.2.0"]
        self.assertEqual((await self.up.companion_fetch("demo", "tool"))["code"], "no_asset")
        self.host.api["o/r/releases/tags/v1.2.0"] = rel_json("v1.2.0", assets=[])
        self.assertEqual((await self.up.companion_fetch("demo", "tool"))["code"], "no_asset")

    async def test_tag_prefix_fallback(self):
        self.host.api["o/r/releases/tags/1.2.0"] = self.host.api.pop("o/r/releases/tags/v1.2.0")
        self.assertEqual((await self.up.companion_fetch("demo", "tool"))["ok"], "tool")

    async def test_unknown_companion_and_module(self):
        self.assertEqual((await self.up.companion_fetch("demo", "nope"))["code"], "unknown_companion")
        self.assertEqual((await self.up.companion_fetch("demo", None))["code"], "unknown_companion")
        self.assertEqual((await self.up.companion_fetch("ghost", "tool"))["code"], "unknown_plugin")

    async def test_oversized_download_refused(self):
        self.host.assets[self.url] = b"x" * (fy_update_companion.SIZE_MAX + 1)
        r = await self.up.companion_fetch("demo", "tool")
        self.assertEqual(r["code"], "too_large")
        self.assertEqual(self.installed, [])

    async def test_install_error_reported_at_unpack(self):
        def install(data, spec, dest):
            raise ValueError("archive has unsafe entries")

        self.host.pkg.install_companion = install
        r = await self.up.companion_fetch("demo", "tool")
        self.assertEqual((r["stage"], r["detail"]), ("unpack", "ValueError: archive has unsafe entries"))
        self.assertIn("refused the package", r["error"])

    async def test_package_unavailable(self):
        self.host.pkg = None
        self.assertEqual((await self.up.companion_fetch("demo", "tool"))["code"], "unavailable")

    async def test_dir_path_when_no_exec(self):
        self.host.pkg.install_companion = lambda d, s, p: {"files": ["data.bin"], "exec": []}
        r = await self.up.companion_fetch("demo", "tool")
        self.assertEqual(Path(r["path"]), self.host.HOME / ".local/share/framey/demo/bin/tool-1.2.0")

    async def test_via_methods_table(self):
        r = await self.up.METHODS["companion_fetch"](self.host, {"id": "demo", "name": "tool"})
        self.assertEqual(r["ok"], "tool")


if __name__ == "__main__":
    unittest.main()
