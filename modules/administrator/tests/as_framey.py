"""Framey's own way with such a plugin, run by the person on the pretend headset: the Store's import, the
supervisor that starts the helper, an update that goes wrong, and the removal. See scenarios.py."""

import importlib
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
FRAMEY = HERE.parents[2]
sys.path[:0] = [str(FRAMEY), str(FRAMEY / "tests"), str(FRAMEY / "tests/fixtures/a"), str(HERE)]
import fy_admin
import fy_admin_window
import fy_catalog
import fy_decky_runtime
import fy_backends
import fy_install
import fy_supervisor
import fy_store
import harness
import made_up
from decky_runtime import install as decky_install
from decky_runtime import runtime as provider
from optional_backend_fixture import install_runtime, package_files, unlock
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
        fake = self.fake = harness.FakeHost(FRAMEY)
        fake.HOME, fake.backend_before = (
            self.host.HOME,
            lambda pid: fy_backends.backend_before(self.host, pid),
        )
        self.supervisor = fy_supervisor.Supervisor(fake)
        self.addAsyncCleanup(self.supervisor.shutdown)
        self.host.supervisor = self.supervisor
        self.host.use = importlib.import_module
        self.host.SYSTEM = Path("/")  # The box, whose SteamOS is made up.
        for name in ("_link", "entries", "rmtree", "own_work", "manifest", "restore"):
            setattr(self.host, name, getattr(FRAMEY_ITSELF, name))
        told = self.host.settings
        self.host.settings = lambda: {"disabled": [], **told()}  # As fy_config always says it.
        self.host.log, self.host.ok_id = print, lambda pid: True
        self.host.decky_managed = lambda meta: "decky_compat" in meta
        self.host.on_reload, self.host.ROOT = self.load, FRAMEY
        self.see()
        self.home = self.person()
        fake.backend_runtime = self.decky

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.addCleanup(self.forget_support)
        self.addAsyncCleanup(self.stop_support)

    @staticmethod
    def person():
        home = harness.FakeHost(FRAMEY)
        home.HOME = Path(os.environ["HOME"])
        home.CONF = home.HOME / ".config/framey/settings.json"
        return home

    def forget_support(self):
        folder = self.home.HOME / ".local/share/framey/runtimes"
        if folder.exists():
            unlock(folder)
            shutil.rmtree(folder)

    async def stop_support(self):
        await fy_decky_runtime.shutdown(self.home)

    async def support(self):
        """Framey's real Decky support. A helper without its right runs with it."""
        await self.stop_support()
        self.forget_support()
        self.home = self.person()  # The service remembers what it found for each Framey.
        install_runtime(self.home.HOME, package_files())
        state = await fy_decky_runtime.resume(self.home)
        self.assertTrue(state["enabled"], state)

    def decky(self, pid):
        if self.host.decky_managed(self.host.manifest(self.host.PLUGINS / pid)):
            return fy_decky_runtime.worker_descriptor(self.home)
        return None

    def see(self):
        """What the store offers now."""
        rows = json.loads((STORE / "rows").read_text())
        self.host.clock += 86400  # The list from before is old.
        self.feed[0]["versions"] = rows
        for row in rows:
            url = made_up.CDN + row["hash"] + ".zip"
            self.archives[url] = (STORE / made_up.sha(url.encode())).read_bytes()
        self.archives[made_up.TOOL] = made_up.PROGRAM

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

    async def offer(self, version, right="backend"):
        """The box, which owns the store, offers it."""
        (STORE / "asked").write_text(json.dumps([version, right]))
        (STORE / "asked").rename(STORE / "next")
        while (STORE / "next").exists():
            await harness.asyncio.sleep(0.05)
        self.see()
        await self.support()

    async def update(self, version, right="backend"):
        await self.offer(version, right)
        return await self.bring(version, update=True)

    async def switch(self, on, pid=made_up.ID):
        """The person's press on the card."""
        said = await fy_admin_window.METHODS["admin_on" if on else "admin_off"](self.host, pid)
        self.assertEqual(said, {"ok": pid})
        card = fy_admin_window.card(self.host, pid)
        self.assertEqual((card["on"], card["has"], card["waits"], card["wrong"]), (on, on, "", ""))
        return card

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

    async def test_from_the_install_to_the_switch_updated_and_removed(self):
        await self.offer("1.0.0")
        said = await self.bring("1.0.0")
        self.assertEqual(said.get("ok"), made_up.ID, said)
        self.assertEqual(await self.there(), {}, "installing gives no rights")
        self.assertIn("not joined", await self.call("join", "made-up"))
        self.assertEqual((await self.call("about", "/"))["account"], os.getuid())
        await self.switch(True)
        self.assertEqual(await self.call("join", "made-up"), "joined made-up")
        await self.call("keep", "a value")
        about = await self.call("about", os.environ["HOME"])
        self.assertEqual(
            (about["version"], about["account"], about["etc"], about["person"]),
            ("1.0.0", 0, True, True),
        )
        await self.its_events_and_its_log()
        await self.a_crash()
        said = await self.update("2.0.0")
        self.assertEqual(said.get("ok"), made_up.ID, said)
        self.assertEqual(await self.seen(), ("2.0.0", "a value"))
        self.assertEqual(await self.call("join", "made-up"), "joined made-up", "an update keeps it")
        helper = (await self.call("about", "/"))["pid"]
        await self.switch(False)
        self.assertFalse(Path("/proc/%d" % helper).exists(), "it stops at once")
        self.assertEqual(await self.there(), {})
        self.assertEqual(await self.seen(), ("2.0.0", "a value"), "its settings came along")
        self.assertIn("not joined", await self.call("join", "made-up"))
        self.assertEqual((await self.update("3.0.0")).get("ok"), made_up.ID)
        self.assertEqual(await self.there(), {}, "an update keeps it off, too")
        await self.switch(True)
        helper = (await self.call("about", "/"))["pid"]
        await self.supervisor.stop(made_up.ID)  # As the plugin's own switch does it.
        await self.gone(helper)
        self.load(made_up.ID)
        helper = (await self.call("about", "/"))["pid"]
        await self.remove()
        self.assertFalse(Path("/proc/%d" % helper).exists(), "Remove stops it too")
        self.assertEqual((STORE / "tidied").read_text(), "0", "and lets it tidy up with its rights")

    async def gone(self, helper):
        for _ in range(100):
            if not Path("/proc/%d" % helper).exists():
                return
            await harness.asyncio.sleep(0.05)
        self.fail("it still runs")

    async def its_events_and_its_log(self):
        self.supervisor.events.take(100)
        await self.call("shout", "made-up words")
        log = fy_store.dirs(made_up.ID, home=self.host.HOME).logs / "worker.err"
        for _ in range(100):
            events = self.supervisor.events.take(100)
            if events:
                break
            await harness.asyncio.sleep(0.05)
        self.assertIn('["made-up words", 7]', json.dumps(events))
        self.assertIn("made-up words", log.read_text(), "its log is where it was")

    async def a_crash(self):
        with self.assertRaises(fy_supervisor.BackendError):
            await self.call("crash")
        self.fake.clock += 3600  # Framey waits a moment before it starts it anew.
        about = await self.call("about", "/")
        self.assertEqual((about["account"], about["kept"]), (0, "a value"))

    async def test_after_an_update_that_fails_the_version_and_its_settings_are_back(self):
        await self.offer("1.0.0")
        await self.bring("1.0.0")
        await self.switch(True)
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
        await self.switch(True)
        self.assertEqual(await self.seen(), ("2.0.0", "from before the right"))
        await self.call("keep", "with the right")
        self.assertEqual((await self.update("3.0.0", "")).get("ok"), made_up.ID)
        self.assertEqual(ours.read_text(), "with the right")
        self.assertEqual(await self.there(), {}, "the part keeps nothing of it")

    def from_our_store(self):
        def archive(owner, repo, commit):
            address = "https://github.com/%s/%s/archive/%s.zip" % (owner, repo, commit)
            return (STORE / made_up.sha(address.encode())).read_bytes()

        async def listed(url, limit):
            return (STORE / made_up.sha(made_up.CATALOG.encode())).read_bytes()

        self.host.VERSION, self.host.archive = "1.1", archive
        self.enterContext(mock.patch.object(FRAMEY_ITSELF, "VERSION", "1.1"))

        async def install(pid):
            store = fy_catalog.Catalog(self.host, listed)
            rows = (await store.list({"refresh": True}))["rows"]
            row = next(x for x in rows if x["id"] == pid)
            asked = {"id": pid, "identity": row["identity"], "confirm": True}
            return await store.install(asked)

        return install

    async def test_a_plugin_made_for_framey_goes_the_same_way(self):
        install = self.from_our_store()

        async def get(version, right="backend"):
            await self.offer(version, right)
            return await install(made_up.OWN)

        async def call(method, arg=None):
            return await self.supervisor.call(made_up.OWN, method, arg)

        said = await get("1.0.0")
        self.assertEqual(said.get("ok"), made_up.OWN, said)
        self.assertEqual(
            (await self.there(), await call("join", "made-up")), ({}, {"joined": False})
        )
        await self.switch(True, made_up.OWN)
        self.assertEqual(await call("join", "made-up"), {"joined": True})
        about = await call("keep", "a value")
        self.assertNotEqual(about["account"], os.getuid())
        self.assertEqual((await get("2.0.0")).get("ok"), made_up.OWN)
        self.assertEqual(await call("join", "made-up"), {"joined": True})
        about = await call("about")
        self.assertEqual((about["version"], about["kept"]), ("2.0.0", "a value"))
        said = await get("3.0.0", "")
        self.assertEqual(said.get("ok"), made_up.OWN, said)
        about = await call("about")
        self.assertEqual((about["version"], about["kept"]), ("3.0.0", "a value"))
        self.assertEqual((about["account"], await self.there()), (os.getuid(), {}))


class Battery(Way):
    """The real one of its maker. The tests of its parent are not run again."""

    async def test_the_real_battery_limit_from_the_store_to_its_switch_and_away(self):
        install, pid = self.from_our_store(), made_up.BATTERY
        await self.offer(pid)
        flag = Path("/sys/class/power_supply/pm8550b-charger/charging_pause")

        async def soon(paused):
            for _ in range(100):
                if (flag.read_text().strip() == "1") == paused:
                    return
                await harness.asyncio.sleep(0.05)
            self.fail("the charging is %s paused" % ("not" if paused else "still"))

        self.assertEqual((await install(pid)).get("ok"), pid)
        card = fy_admin_window.card(self.host, pid)
        self.assertEqual((card["on"], card["has"], card["own"]), (False, False, False))
        self.assertIn("pauses charging", card["does"]["en"])
        self.assertEqual(await self.there(), {}, "installing gives no rights")
        await self.switch(True, pid)
        await soon(True)
        state = await self.supervisor.call(pid, "state", None)
        self.assertNotIn("Limiter not running", json.dumps(state), "its own page is content")
        self.assertEqual(await fy_admin_window.followed(self.host, pid, False), "")
        self.assertEqual(flag.read_text().strip(), "0", "the plugin was turned off")
        self.assertEqual(await fy_admin_window.followed(self.host, pid, True), "")
        await soon(True)
        await self.switch(False, pid)
        self.assertEqual(flag.read_text().strip(), "0", "at once")
        await self.switch(True, pid)
        await soon(True)
        with mock.patch.object(FRAMEY_ITSELF, "supervisor", self.supervisor, create=True):
            said = await fy_install.uninstall(FRAMEY_ITSELF, {"id": pid, "purge": True})
        self.assertEqual((said, flag.read_text().strip()), ({"ok": True}, "0"))
        self.assertEqual(await self.there(), {})


class BadDays(Way):
    """A plugin that hangs, and settings that are large or do not come along."""

    async def begin(self, *kept):
        await self.offer("1.0.0")
        await self.bring("1.0.0")
        await self.call("keep", "A")
        await self.switch(True)
        self.assertEqual(await self.seen(), ("1.0.0", "A"))

    async def hangs(self, alone):
        """It waits for ever inside its own code. Returns its number."""
        helper = (await self.call("about", "/"))["pid"]
        log = fy_store.dirs(made_up.ID, home=self.host.HOME).logs / "worker.err"
        before = log.read_text().count("it hangs") if log.exists() else 0
        call = harness.asyncio.create_task(self.call("hang", alone))
        self.addAsyncCleanup(harness.asyncio.gather, call, return_exceptions=True)
        for _ in range(100):
            if log.exists() and log.read_text().count("it hangs") > before:
                return helper
            await harness.asyncio.sleep(0.05)
        self.fail("it does not hang")

    async def test_one_that_hangs_ends_with_its_switch_and_starts_again(self):
        await self.begin()
        await self.call("keep", "B")
        clock = harness.asyncio.get_running_loop().time
        helper, start = await self.hangs(alone=False), clock()
        await self.supervisor.stop(made_up.ID, "disable")
        while Path("/proc/%d" % helper).exists() and clock() - start < 60:
            await harness.asyncio.sleep(0.1)
        print("MEASURED: plugin off, ended after %.1f s" % (clock() - start))
        self.assertLess(clock() - start, 25)
        self.load(made_up.ID)
        self.assertEqual(await self.seen(), ("1.0.0", "B"), "on again, it starts")
        for alone in (False, True):
            helper, start = await self.hangs(alone), clock()
            await self.switch(False)
            print("MEASURED: switch off took %.1f s" % (clock() - start))
            self.assertLess(clock() - start, 30)
            self.assertFalse(Path("/proc/%d" % helper).exists())
            self.assertEqual(await self.seen(), ("1.0.0", "B"), "and its settings came along")
            await self.switch(True)
        helper = await self.hangs(alone=True)
        await self.supervisor.stop(made_up.ID, "disable")
        self.assertEqual(await fy_admin_window.followed(self.host, made_up.ID, False), "")
        self.assertFalse(Path("/proc/%d" % helper).exists(), "the plugin's own switch")

    async def test_a_great_many_files_come_along_both_ways(self):
        await self.begin()
        await self.call("keep", "B")
        await self.call("many", 5100, 14000)  # More than 64 MB too.
        await self.call("link", "/usr/bin/python3")
        await self.switch(False)
        self.assertEqual(await self.seen(), ("1.0.0", "B"))
        data = fy_store.dirs(made_up.ID, home=self.host.HOME).data
        self.assertEqual(len(list(data.rglob("[0-9]*"))), 5100)
        self.assertEqual(len([x for x in data.rglob("link") if x.is_symlink()]), 1)
        await self.switch(True)
        self.assertEqual(await self.seen(), ("1.0.0", "B"))

    async def off_with_a_full_disk(self):
        little = mock.Mock(free=0)
        with mock.patch.object(fy_admin.fy_admin_settings.shutil, "disk_usage", return_value=little):
            said = await fy_admin_window.METHODS["admin_off"](self.host, made_up.ID)
        card = fy_admin_window.card(self.host, made_up.ID)
        self.assertEqual((said, card["on"], card["has"]), ({"ok": made_up.ID}, False, False))
        self.assertIn("stayed behind: there is not enough free space", card["wrong"])
        self.assertEqual(await self.seen(), ("1.0.0", "A"))

    async def test_settings_that_stay_behind_are_said_and_the_newest_count(self):
        await self.begin()
        await self.call("keep", "B")
        await self.off_with_a_full_disk()
        await self.switch(True)
        self.assertEqual(await self.seen(), ("1.0.0", "B"), "nothing was changed since")
        await self.off_with_a_full_disk()
        await self.call("keep", "C")
        await self.switch(True)
        self.assertEqual(await self.seen(), ("1.0.0", "C"), "the older ones do not come first")

    async def test_removed_with_its_settings_kept_they_are_where_an_install_finds_them(self):
        await self.begin()
        await self.call("keep", "B")
        with mock.patch.object(FRAMEY_ITSELF, "supervisor", self.supervisor, create=True):
            said = await fy_install.uninstall(FRAMEY_ITSELF, {"id": made_up.ID, "purge": False})
        self.assertEqual((said, await self.there()), ({"ok": True}, {}))
        await self.bring("1.0.0")
        self.assertEqual(await self.seen(), ("1.0.0", "B"))


for kind in (Battery, BadDays):
    for name in [x for x in dir(Way) if x.startswith("test_")]:
        setattr(kind, name, None)

if __name__ == "__main__":
    assert provider and decky_install
    unittest.main()
