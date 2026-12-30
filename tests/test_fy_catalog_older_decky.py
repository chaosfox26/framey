"""A Decky package installed before this Framey must keep working with it.

The package is downloaded and updated apart from Framey, so an older one meets a newer Framey.
It brings its own classes and takes only names from fy_catalog. This loads the real package of
an earlier commit from the project's own history; without that history the test is skipped.
"""

import importlib.util
import io
import subprocess
import sys
import tarfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
import test_fy_decky_import_flow as decky

COMMIT = "142bd52"  # Published on GitHub on 25 November 2026, so that every copy of the project has it.
NAME = "older_decky_runtime"


def older_package(folder):
    # Named as a tree of its own, because .gitattributes leaves the folder out of a whole archive.
    git = ["git", "-C", str(ROOT), "archive", "--prefix=decky_runtime/", COMMIT + ":decky_runtime"]
    try:
        packed = subprocess.run(git, capture_output=True, timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        raise unittest.SkipTest("commit %s is not in this copy of the project" % COMMIT)
    with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
        archive.extractall(folder, filter="data")
    package = folder / "decky_runtime"
    spec = importlib.util.spec_from_file_location(
        NAME, package / "__init__.py", submodule_search_locations=[str(package)]
    )
    sys.modules[NAME] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sys.modules[NAME])
    return importlib.import_module(NAME + ".runtime")


class OlderPackage(decky.ImportCase):
    archive_max = 5_000_000  # What it asked for then.

    def setUp(self):
        super().setUp()
        self.addCleanup(self.forget)
        self.provider = older_package(self.root)
        self.addAsyncCleanup(self.provider.shutdown, self.host)
        self.lease.entry = self.provider

    def forget(self):
        for name in [name for name in sys.modules if name.split(".")[0] == NAME]:
            del sys.modules[name]

    async def test_its_list_details_and_import_still_work(self):
        page = await self.catalog.list({"source": "decky_stable"})
        self.assertEqual([row["id"] for row in page.get("rows", [])], ["decky-31"], page)
        self.assertEqual((await self.invoke(await self.selection())).get("ok"), "decky-31")
        self.assertTrue((self.destination() / "plugin.json").is_file())

    async def test_it_cannot_be_cancelled_and_the_import_finishes(self):
        answers, selected = [], await self.selection()

        def ask():
            job = self.catalog.jobs
            try:
                answers.append(job.cancel(job.last["job"]))
            except fy_catalog.CatalogError as error:
                answers.append(error.code)

        self.before_download = ask
        self.assertEqual((await self.invoke(selected)).get("ok"), "decky-31")
        self.assertEqual(answers, ["cannot_cancel"])


if __name__ == "__main__":
    unittest.main()
