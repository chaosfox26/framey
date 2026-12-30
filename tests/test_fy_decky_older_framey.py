"""Decky support is downloaded apart from Framey, so a new one can meet a Framey that people have had for months.

It then has to say that Framey must be updated first, before it touches a plugin, and what ran before goes on.
The older Framey comes from the project's own history; without that history the tests are skipped.
"""

import asyncio
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/fixtures/j")]

from decky_runtime.runtime import NEEDS_NEWER  # noqa: E402
from module_cases import in_a_new_process  # noqa: E402
from test_download import H, decky_package  # noqa: E402

FIRST = "142bd52d49c18cbd3723397f1b30b16de3e3ad8d"  # Published on 25 November 2026.
LATER = "32240bf"  # Published on 28 December 2026. It can update Decky support.


def taken_out(commit, folder, *parts):
    """Files of an earlier commit. Each folder is asked for by itself, because .gitattributes leaves some out."""
    for part in parts:
        git = [
            "git",
            "-C",
            str(ROOT),
            "archive",
            "--prefix=%s/" % (part or "."),
            commit + ":" + part,
        ]
        try:
            packed = subprocess.run(git, capture_output=True, timeout=60, check=True).stdout
        except (OSError, subprocess.SubprocessError):
            raise unittest.SkipTest("commit %s is not in this copy of the project" % commit)
        with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
            archive.extractall(folder, filter="data")
    return folder


def package_of(tree, output):
    """Decky support as that commit made it."""
    spec = importlib.util.spec_from_file_location(
        "older_packer", tree / "tools/pack_decky_runtime.py"
    )
    packer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(packer)
    version = json.loads((tree / "decky_runtime/runtime-version.json").read_text())["version"]
    release = packer.build_runtime(tree / "decky_runtime", output, tag="v" + version)
    data = (output / ("decky-runtime-%s.zip" % version)).read_bytes()
    return json.dumps(release).encode(), release["archive"]["url"], data


async def meet(framey, steps):
    """What this Framey says after each step: (the package that is published then, method, argument)"""
    H.REPO = framey
    loader = H.Loader()
    said = []
    try:
        rules = loader.fy.use("fy_decky_rules") or loader.fy.use("fy_decky_runtime")
        for (about, address, data), method, arg in steps:
            loader.net.routes.update({rules.METADATA_URL: about, address: data})
            state = await loader.core(method, arg)
            page = await loader.core("decky_runtime_frontend", {})
            why = (state["error"] or {}).get("message")
            said.append([state["enabled"], state["version"], why, bool(page.get("source"))])
        return said
    finally:
        await loader.close()


class NewPackageOldFramey(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()

    def test_turned_on_for_the_first_time_it_asks_for_a_newer_framey(self):
        framey = taken_out(FIRST, self.folder / "old", "")
        new = decky_package(self.folder, "0.2.0")
        steps = [(new, "decky_runtime_enable", {"enabled": True})]
        [[on, _, why, page]] = in_a_new_process(lambda: asyncio.run(meet(framey, steps)))
        self.assertEqual((on, why, page), (False, NEEDS_NEWER, False))

    def test_as_an_update_it_leaves_the_one_that_works(self):
        framey = taken_out(LATER, self.folder / "old", "", "decky_runtime", "tools")
        steps = [
            (package_of(framey, self.folder / "output"), "decky_runtime_enable", {"enabled": True}),
            (decky_package(self.folder, "0.2.0"), "decky_runtime_update", {"action": "install"}),
        ]
        said = in_a_new_process(lambda: asyncio.run(meet(framey, steps)))
        self.assertEqual(said, [[True, "0.1.0", None, True], [True, "0.1.0", NEEDS_NEWER, True]])


if __name__ == "__main__":
    unittest.main()
