"""Framey's own way with such a plugin, run by the person on the pretend headset: the Store's import, the
supervisor that starts the helper, an update that goes wrong, and the removal. See scenarios.py."""

import importlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
FRAMEY = HERE.parents[2]
sys.path[:0] = [str(FRAMEY), str(FRAMEY / "tests"), str(FRAMEY / "tests/fixtures/a"), str(HERE)]
import fy_admin
import fy_catalog
import fy_backends
import fy_install
import fy_supervisor
import fy_store
import harness
import made_up
from decky_runtime import install as decky_install
from decky_runtime import runtime as provider
from decky_runtime.compat import decky_flags
from test_fy_decky_import_flow import FRAMEY as FRAMEY_ITSELF
from test_fy_decky_import_flow import ImportCase

STORE = Path("/var/made-up-store")


class Way(ImportCase):
    def setUp(self):
        super().setUp()
        runtime = self.root / "run"
        runtime.mkdir(mode=0o700)
        changed = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(runtime)})
        changed.start()
        self.addCleanup(changed.stop)
        fake = harness.FakeHost(FRAMEY)
        fake.HOME, fake.backend_before = (
            self.host.HOME,
            lambda pid: fy_backends.backend_before(self.host, pid),
        )
        self.supervisor = fy_supervisor.Supervisor(fake)
        self.addAsyncCleanup(self.supervisor.shutdown)
        self.host.supervisor = self.supervisor
        self.host.use = importlib.import_module
        for name in ("_link", "entries", "rmtree", "own_work", "manifest", "restore"):
            setattr(self.host, name, getattr(FRAMEY_ITSELF, name))
        self.host.log, self.host.ok_id = print, lambda pid: True
        self.host.decky_managed = lambda meta: "decky_compat" in meta
        self.host.on_reload, self.host.ROOT = self.load, FRAMEY
        self.see()

    def see(self):
        """What the store offers now, and the list of rights that Framey brings along."""
        rows = json.loads((STORE / "rows").read_text())
        self.host.clock += 86400  # The list from before is old.
        self.feed[0]["versions"] = rows
        for row in rows:
            url = made_up.CDN + row["hash"] + ".zip"
            self.archives[url] = (STORE / made_up.sha(url.encode())).read_bytes()
        self.archives[made_up.TOOL] = made_up.PROGRAM
        listed = self.root / "reviewed.json"
        listed.write_bytes((STORE / made_up.sha(made_up.LIST.encode())).read_bytes())
        swapped = mock.patch.object(decky_flags, "LIST", listed)
        swapped.start()
        self.addCleanup(swapped.stop)

    def load(self, pid):
        self.supervisor.forget(pid)
        folder = self.host.PLUGINS / pid
        if folder.exists():
            self.supervisor.register(pid, folder, json.loads((folder / "plugin.json").read_text()))

    async def bring(self, version, **more):
        request = {
            **await self.selection(version),
            "programs": [made_up.sha(made_up.PROGRAM)],
            **more,
        }
        return await self.invoke(request)

    async def call(self, method, *args):
        return (await self.supervisor.call(made_up.ID, method, {"args": args, "legacy": False}))[
            "value"
        ]

    async def offer(self, version, right="network"):
        """The box, which owns the store, offers it."""
        (STORE / "asked").write_text(json.dumps([version, right]))
        (STORE / "asked").rename(STORE / "next")
        while (STORE / "next").exists():
            await harness.asyncio.sleep(0.05)
        self.see()

    async def update(self, version, right="network"):
        await self.offer(version, right)
        return await self.bring(version, update=True, **({"administrator": right} if right else {}))

    async def there(self):
        return (await fy_admin.ask("list"))["plugins"]

    async def seen(self):
        about = await self.call("about", "/")
        return about["version"], about["kept"]

    async def remove(self):
        with mock.patch.object(FRAMEY_ITSELF, "supervisor", self.supervisor, create=True):
            said = await fy_install.uninstall(FRAMEY_ITSELF, {"id": made_up.ID, "purge": True})
        self.assertEqual((said, self.destination().exists()), ({"ok": True}, False))
        self.assertEqual(await self.there(), {})

    async def test_from_the_warning_to_running_updated_and_removed(self):
        await self.offer("1.0.0")
        said = await self.bring("1.0.0")
        self.assertEqual(said.get("code"), "administrator_first", said)
        self.assertEqual(await self.there(), {}, "nothing happens before the yes")
        said = await self.bring("1.0.0", administrator="network")
        self.assertEqual(said.get("ok"), made_up.ID, said)
        self.assertEqual(await self.call("join", "made-up"), "joined made-up")
        await self.call("keep", "a value")
        about = await self.call("about", os.environ["HOME"])
        self.assertEqual(
            (about["version"], about["right"], about["person"]),
            ("1.0.0", "0000000000001000", False),
        )
        self.assertNotEqual(about["account"], os.getuid())
        said = await self.update("2.0.0")
        self.assertEqual(said.get("ok"), made_up.ID, said)
        self.assertEqual(await self.seen(), ("2.0.0", "a value"))
        await self.remove()

    async def test_after_an_update_that_fails_the_version_and_its_settings_are_back(self):
        await self.offer("1.0.0")
        await self.bring("1.0.0", administrator="network")
        await self.call("keep", "a value")

        async def spoils(pid):
            self.host.backend_check = type(self.host).backend_check.__get__(self.host)
            await self.call("keep", "spoiled by the new version")
            return "made up"

        self.host.backend_check = spoils
        said = await self.update("2.0.0")
        self.assertIn("error", said)
        self.assertEqual(await self.seen(), ("1.0.0", "a value"))
        await self.remove()

    async def test_the_settings_come_along_when_a_version_gains_or_loses_the_right(self):
        await self.offer("1.0.0", "")
        self.assertEqual((await self.bring("1.0.0")).get("ok"), made_up.ID)
        ours = fy_store.dirs(made_up.ID, home=self.host.HOME).config / "kept"
        ours.parent.mkdir(parents=True, exist_ok=True)
        ours.write_text("from before the right")
        self.assertEqual((await self.update("2.0.0")).get("ok"), made_up.ID)
        self.assertEqual(await self.seen(), ("2.0.0", "from before the right"))
        await self.call("keep", "with the right")
        self.assertEqual((await self.update("3.0.0", "")).get("ok"), made_up.ID)
        self.assertEqual(ours.read_text(), "with the right")
        self.assertEqual(await self.there(), {}, "the part keeps nothing of it")

    async def test_a_plugin_made_for_framey_goes_the_same_way(self):
        def archive(owner, repo, commit):
            address = "https://github.com/%s/%s/archive/%s.zip" % (owner, repo, commit)
            return (STORE / made_up.sha(address.encode())).read_bytes()

        async def listed(url, limit):
            return (STORE / made_up.sha(made_up.CATALOG.encode())).read_bytes()

        self.host.VERSION, self.host.archive = "1.1", archive
        self.enterContext(mock.patch.object(FRAMEY_ITSELF, "VERSION", "1.1"))

        async def get(version, right="network", **more):
            await self.offer(version, right)
            store = fy_catalog.Catalog(self.host, listed)
            row = (await store.list({"refresh": True}))["rows"][0]
            asked = {"id": row["id"], "identity": row["identity"], "confirm": True, **more}
            return await store.install(asked), row

        async def call(method, arg=None):
            return await self.supervisor.call(made_up.OWN, method, arg)

        said, row = await get("1.0.0")
        self.assertEqual((said.get("code"), row["installed_right"]), ("administrator_first", ""))
        self.assertEqual(await self.there(), {})
        said, _ = await get("1.0.0", administrator="network")
        self.assertEqual(said.get("ok"), made_up.OWN, said)
        self.assertEqual(await call("join", "made-up"), {"joined": True})
        about = await call("keep", "a value")
        self.assertNotEqual(about["account"], os.getuid())
        said, row = await get("2.0.0", administrator="network")
        self.assertEqual((said.get("ok"), row["installed_right"]), (made_up.OWN, "network"), said)
        about = await call("about")
        self.assertEqual((about["version"], about["kept"]), ("2.0.0", "a value"))
        said, _ = await get("3.0.0", "")
        self.assertEqual(said.get("ok"), made_up.OWN, said)
        about = await call("about")
        self.assertEqual((about["version"], about["kept"]), ("3.0.0", "a value"))
        self.assertEqual((about["account"], await self.there()), (os.getuid(), {}))


if __name__ == "__main__":
    assert provider and decky_install
    unittest.main()
