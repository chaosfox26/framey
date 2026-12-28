"""What happens to a plugin's saved settings when an update cannot migrate them."""

import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))

import jharness as H

BACKEND = """
import framey_api as fy


def migrate(ctx):
    if ctx.to_version != "1.0.0":
        fy.settings.set("half", ctx.to_version)
        raise RuntimeError("cannot migrate")


def call(method, arg):
    fy.settings.set("value", arg)
    return fy.settings.all()
"""


class FailedMigrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.config = self.loader.fy.dirs("m").config
        self.failure = self.loader.fy.use("fy_supervisor").BackendError

    def saved(self):
        return json.loads((self.config / "settings.json").read_text())

    async def switch(self, version):
        self.loader.plugin("m", {"api": 1, "version": version}, backend=BACKEND)
        await self.loader.fy.reload("m")

    async def fail_update_to(self, version):
        await self.switch(version)
        with self.assertRaises(self.failure) as caught:
            await self.loader.fy.backend("m", "save", "never")
        self.assertEqual(caught.exception.stage, "migrate")

    async def test_settings_saved_after_a_failed_update_survive_the_next_failed_update(self):
        await self.switch("1.0.0")
        await self.loader.fy.backend("m", "save", "old")
        await self.fail_update_to("2.0.0")
        self.assertEqual(self.saved(), {"value": "old"})
        await self.switch("1.0.0")
        await self.loader.fy.backend("m", "save", "new")
        await self.fail_update_to("3.0.0")
        self.assertEqual(self.saved(), {"value": "new"})

    async def test_the_copy_is_kept_when_it_could_not_be_put_back(self):
        await self.switch("1.0.0")
        await self.loader.fy.backend("m", "save", "old")

        def broken(pid):
            raise OSError("disk full")

        self.loader.fy.restore_snapshot = broken
        await self.fail_update_to("2.0.0")
        copy = json.loads((self.config / "settings.json.premigrate").read_text())
        self.assertEqual(copy, {"value": "old"})


if __name__ == "__main__":
    unittest.main()
