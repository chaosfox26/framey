"""Before an older version takes the place, today's settings have a folder of their own: on every way there, and on none
are they lost, or what the older version wrote.

The older version here does what many do: it does not know the newer settings, and writes fresh ones when it starts. Runs
the real Store, file swap, settings and start-up repair. Only the network is made up.
"""

import asyncio
import json
import random
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import jharness as H
import test_fy_version_settings as S
import test_fy_versions as V
from test_fy_versions import BROKEN, COMMITS, PICKY, STARTS

FORGETS = """
async def startup(ctx):
    if ctx.settings.get("kind", 1) > %d:
        ctx.settings.reset()
        ctx.settings.set("a", "factory")
async def call(method, arg):
    return 1
"""
FRESH = FORGETS % 1
# As plugins for Framey 1.0 did it: there was no ctx, so the file is written when the backend is loaded.
FOR_1_0 = """
import json, pathlib
file = pathlib.Path(__file__).parents[3] / ".config/framey/plugins/lamp/settings.json"
if file.exists() and json.loads(file.read_text()).get("kind", 1) > 1:
    file.write_text(json.dumps({"a": "factory"}))
async def call(method, arg):
    return 1
"""
# Clears its settings, and then does not start.
SPOILS = """
async def startup(ctx):
    ctx.settings.reset()
    raise RuntimeError("made-up fault")
async def call(method, arg):
    return 1
"""
# Saves something at its very end.
LAST_WORDS = """
kept = None
async def startup(ctx):
    global kept
    kept = ctx.settings
async def unload(reason):
    kept.set("last", "words")
async def call(method, arg):
    return 1
"""
TODAY = {"a": "two-months-of-work", "kind": 2}
# What lay with the version before since the update. It is somebody's too, so it gets a folder when it does not come back.
THEN = {"lamp.settings-1.0.0": {"a": "then"}}
FULL = OSError(28, "made-up: full")


class Case(S.Case):
    async def fresh(self):
        """Nothing is left of what ran before in the same test."""
        if self.live.exists():
            await self.loader.core("uninstall", {"id": "lamp", "purge": True})
        self.assertEqual([x.name for x in self.config.parent.glob("lamp*")], [])

    async def in_use(self, older=FRESH, newer=STARTS, data=2, before=None):
        """1.1.0 came as an update and was in use for two months. 1.0.0 lies beside it, and on the list."""
        more = {"data_version": data} if data else {}
        await self.updated(older, newer, before=before or {"a": "then"}, **more)
        self.older = [self.older_row("1.0.0")]
        self.save(**TODAY)

    def beside(self):
        """What lies in the folders beside the plugin's settings."""
        found = {x: self.config.parent / x / "settings.json" for x in self.folders()}
        return {name: json.loads(p.read_text()) for name, p in found.items() if p.is_file()}

    def everywhere(self):
        there = (self.config / "settings.json").exists()  # The oldest may never have had any.
        return [*([self.saved()] if there else []), *self.beside().values()]

    def package(self, version, backend, **more):
        meta = {"id": "lamp", "name": "Desk Lamp", "version": version, **more}
        files = {"plugin.json": json.dumps(meta), "main.js": "1", "backend.py": backend}
        return H.mkzip(files)

    async def from_file(self, data):
        downloads = Path(self.fy.HOME) / "Downloads"
        downloads.mkdir(exist_ok=True)
        (downloads / "lamp.zip").write_bytes(data)
        arg = {"place": "downloads", "path": "lamp.zip"}
        seen = await self.loader.core("file_look", arg)
        return await self.loader.core(
            "file_install", {**arg, "identity": seen["identity"], "confirm": True}
        )

    async def from_the_local_store(self):
        folder = self.loader.root / "store/lamp"
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(self.old, folder)
        return await self.loader.core("add", "lamp")

    async def removed_first(self):
        await self.loader.core("uninstall", {"id": "lamp", "purge": False})
        return await self.take("1.0.0", source="stable")

    def ways(self, older=FRESH):
        return {
            "Go back": self.back,
            "Versions": lambda: self.take("1.0.0"),
            "a file": lambda: self.from_file(self.package("1.0.0", older)),
            "a link to a file": lambda: self.fy.install_zip(self.package("1.0.0", older)),
            "the local store": self.from_the_local_store,
            "Plugin tools": lambda: self.loader.core("rollback", "lamp"),
            "removed, then an older one": self.removed_first,
        }


class There(Case):
    async def test_on_every_way_to_an_older_version_todays_have_their_folder(self):
        for data in (2, None):
            for way in self.ways():
                with self.subTest(way=way, data_version=data):
                    await self.fresh()
                    await self.in_use(data=data)
                    reply = await self.ways()[way]()
                    self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)
                    self.assertEqual(await self.fy.host.backend_check("lamp"), "")
                    came = {"a": "then"} if way == "Go back" and data else {"a": "factory"}
                    self.assertEqual(self.saved(), came)
                    then = {} if came == {"a": "then"} else THEN
                    self.assertEqual(self.beside(), {**then, "lamp.settings-1.1.0": TODAY})

    async def test_a_plugin_made_for_1_0_that_writes_its_own_file(self):
        for way in ("Go back", "Versions", "a file"):
            with self.subTest(way=way):
                await self.fresh()
                await self.in_use(FOR_1_0, data=None)
                self.assertTrue(self.fy.host.for_1_0(self.fy.host.manifest(self.live)))
                reply = await self.ways(FOR_1_0)[way]()
                self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)
                self.assertEqual(self.saved(), {"a": "factory"})
                self.assertEqual(self.beside(), {**THEN, "lamp.settings-1.1.0": TODAY})

    async def test_what_the_newer_one_saves_at_its_very_end_is_among_them(self):
        for way in self.ways():
            with self.subTest(way=way):
                await self.fresh()
                await self.in_use(newer=LAST_WORDS)
                self.assertEqual((await self.ways()[way]()).get("ok"), "lamp")
                todays, then = {**TODAY, "last": "words"}, {} if way == "Go back" else THEN
                self.assertEqual(self.beside(), {**then, "lamp.settings-1.1.0": todays})

    async def test_an_older_one_that_does_not_start_leaves_no_folder_behind(self):
        for way in ("Go back", "Versions", "a file"):
            with self.subTest(way=way):
                await self.fresh()
                await self.in_use(data=None)
                (self.old / "backend.py").write_text(SPOILS)
                self.pack("1.0.0", SPOILS)
                self.assertIn("error", await self.ways(SPOILS)[way]())
                self.assertEqual((self.here(), self.saved()), ("1.1.0", TODAY))
                self.assertEqual((self.folders(), self.frozen()), ([], {}))

    async def test_a_service_with_administrator_rights_leaves_its_plugins_settings_to_framey(self):
        """Battery Limit is such a one. Only a plugin that runs with them as a whole has its settings elsewhere."""
        await self.in_use(data=None)
        with mock.patch.object(self.fy.use("fy_admin"), "has", lambda *_: "service"):
            self.assertEqual((await self.back()).get("ok"), "lamp")
        self.assertEqual(self.beside(), {**THEN, "lamp.settings-1.1.0": TODAY})

    async def test_a_newer_one_gives_nothing_a_folder(self):
        await self.in_use(data=None)
        self.pack("1.2.0", STARTS)
        self.offer("1.2.0")
        await self.update()
        self.assertEqual((self.here(), self.saved(), self.folders()), ("1.2.0", TODAY, []))


class Forward(Case):
    async def forward(self, way):
        if way == "Go back":
            self.assertEqual((await self.back())["version"], "1.1.0")
        else:
            await self.let_it_update()
            await self.update()
        self.assertEqual(self.here(), "1.1.0")

    async def test_whose_settings_win_and_where_the_others_lie(self):
        """With another data_version today's come back. Otherwise the plugin keeps what it has. The others stay in a folder."""
        for data in (2, None):
            for there in ("Go back", "Versions", "a file"):
                for way in ("Go back", "Update"):
                    with self.subTest(data_version=data, there=there, forward=way):
                        await self.fresh()
                        await self.in_use(data=data)
                        await self.ways()[there]()
                        self.save(a="written-in-the-older-one")
                        if there == "a file" and way == "Update":
                            continue  # It came from a file, so no list updates it.
                        await self.forward(way)
                        written, folders = {"a": "written-in-the-older-one"}, self.beside()
                        if data:
                            self.assertEqual(self.saved(), TODAY)
                            then = [] if there == "Go back" else [THEN["lamp.settings-1.0.0"]]
                            self.assertEqual(list(folders.values()), [*then, written])
                            named = "~/.config/framey/plugins/lamp.settings-1.0.0" if then else ""
                            self.assertEqual(await self.aside(), named, "the others may come back")
                        else:
                            self.assertEqual(self.saved(), written)
                            self.assertEqual(folders.pop("lamp.settings-1.1.0"), TODAY)
                            self.assertEqual(folders.pop("lamp.settings-1.0.0"), {"a": "then"})
                            # Going back is no update, so what it found has a folder on the way forward as well.
                            again = [] if way == "Update" else [written]
                            self.assertEqual(list(folders.values()), again)
                            self.assertIn("/lamp.settings-1.", await self.aside())

    async def test_nothing_was_written_there_so_only_those_from_then_have_a_folder(self):
        for data in (2, None):
            for there in ("Go back", "Versions"):
                for way in ("Go back", "Update"):
                    with self.subTest(data_version=data, there=there, forward=way):
                        await self.fresh()
                        await self.in_use(STARTS, data=data)
                        await self.ways()[there]()
                        await self.forward(way)
                        self.assertEqual((self.saved(), self.beside()), (TODAY, THEN))

    async def test_work_in_the_older_one_is_kept_again_although_nobody_changed_it_since(self):
        """Found by many orders of steps: its folder had gone when it came back, and the kept copy goes with the next update."""
        await self.in_use()
        await self.back()
        self.save(a="work-in-the-older-one")
        for _ in range(3):
            await self.back()
        self.pack("1.2.0", STARTS, data_version=2)
        self.offer("1.2.0")
        await self.update()
        self.assertEqual((self.here(), self.saved()), ("1.2.0", TODAY))
        self.assertIn({"a": "work-in-the-older-one"}, self.beside().values())

    async def test_two_folders_and_the_page_says_that_there_is_another(self):
        await self.in_use(data=None)
        for word in ("one", "two"):
            await self.back()
            self.save(a=word, kind=1)
            await self.back()
        self.assertEqual(await self.aside(), "~/.config/framey/plugins/lamp.settings-1.1.0-2 (+2)")
        one, two = {"a": "one", "kind": 1}, {"a": "two", "kind": 1}
        self.assertEqual(self.saved(), two)
        self.assertEqual(list(self.beside().values()), [{"a": "then"}, two, TODAY, one])

    async def test_a_fault_after_the_exchange_puts_all_of_them_back(self):
        """What Framey knew about the data cannot be saved. Then the update goes on without them, and nothing is mixed."""
        await self.in_use()
        await self.back()
        (self.config / "own.txt").write_text("of the older one")
        await self.let_it_update()
        part = self.fy.use("fy_version_settings")
        with mock.patch.object(part, "_state", side_effect=FULL):
            await self.update()
        self.assertEqual((self.here(), self.saved()), ("1.1.0", {"a": "then"}))
        self.assertEqual((self.config / "own.txt").read_text(), "of the older one")
        self.assertIn(TODAY, self.beside().values())


class CutOff(Case):
    async def start_again(self):
        """What a start of Framey does with what lies there."""
        for pid in list(self.fy.host.supervisor.status()):
            await self.fy.host.supervisor.stop(pid, "reload")
        self.fy.recover()
        await self.fy.host.reload("lamp")
        await self.fy.host.backend_check("lamp")

    async def every_cut(self, way, data):
        real, step, finished = Path.rename, 0, False
        while not finished:
            step += 1
            count = 0

            def rename(path, target, stop=step):
                nonlocal count
                count += 1
                if count == stop:
                    raise S.Cut
                return real(path, target)

            await self.fresh()
            await self.in_use(data=data)
            press = await self.presses(way)
            with mock.patch.object(Path, "rename", rename):
                try:
                    await press()
                    finished = count < step
                except S.Cut:
                    pass
            await self.start_again()
            with self.subTest(way=way, data_version=data, cut=step, finished=finished):
                self.assertIn(self.here(), ("1.0.0", "1.1.0"))
                self.assertIn(TODAY, self.everywhere())
                if self.here() == "1.0.0":
                    if self.frozen():
                        await self.let_it_update()
                    await self.update()
                self.assertEqual(self.here(), "1.1.0")
                self.assertIn(TODAY, self.everywhere())
        self.assertGreater(step, 3)

    async def presses(self, way):
        """The press itself, past the door that turns every fault into a sentence."""
        if way == "Go back":
            back = self.fy.use("fy_versions").METHODS["versions_back"]
            return lambda: back(self.fy.host, {"id": "lamp"})
        row = await self.row("1.0.0")
        arg = {"id": "lamp", "key": row["key"], "identity": row["identity"]}
        take = self.fy.use("fy_versions").METHODS["versions_take"]
        return lambda: take(self.fy.host, arg)

    async def test_at_every_rename_of_going_back(self):
        for data in (2, None):
            await self.every_cut("Go back", data)

    async def test_at_every_rename_of_fetching_an_older_one(self):
        await self.every_cut("Versions", 2)


class NoRoom(Case):
    def full_from(self, nth):
        real, count = shutil.copytree, 0

        def copy(source, target, *a, **k):
            nonlocal count
            if str(source).startswith(str(self.config.parent)) or str(target).startswith(
                str(self.config.parent)
            ):
                count += 1
                if count >= nth:
                    raise OSError(28, "made-up: full")
            return real(source, target, *a, **k)

        return mock.patch.object(shutil, "copytree", copy)

    async def as_before(self, reply):
        self.assertEqual((self.here(), self.here(self.old)), ("1.1.0", "1.0.0"), reply)
        self.assertEqual((self.saved(), self.folders()), (TODAY, []))
        self.assertEqual(self.frozen(), {})
        self.assertIn("lamp", self.fy.host.supervisor.status(), "its program runs")
        self.assertFalse((self.config.parent / ".drop-lamp").exists(), "half a copy takes room")

    async def test_a_full_drive_stops_it_before_anything_changes_or_loses_nothing(self):
        for data in (2, None):
            for way in ("Go back", "Versions", "a link to a file", "Plugin tools"):
                for nth in (1, 2, 3, 4):
                    with self.subTest(way=way, data_version=data, full_from_copy=nth):
                        await self.fresh()
                        await self.in_use(data=data)
                        press = self.ways()[way]
                        with self.full_from(nth):
                            reply = await press()
                        if nth < 3:
                            self.assertRegex(reply["error"], "storage is full")
                        if "error" in reply:
                            self.assertNotIn("Restart Framey", reply["error"])
                            await self.as_before(reply)
                        else:
                            self.assertIn(TODAY, self.beside().values())

    async def test_large_settings_get_their_folder_too(self):
        for way in ("Go back", "Versions"):
            with self.subTest(way=way):
                await self.fresh()
                await self.in_use()
                (self.config / "big").write_bytes(b"x" * 5_000_000)
                reply = await self.ways()[way]()
                self.assertEqual(reply.get("ok"), "lamp", reply)
                self.assertEqual(self.beside()["lamp.settings-1.1.0"], TODAY)
                folder = self.config.parent / "lamp.settings-1.1.0"
                self.assertEqual((folder / "big").stat().st_size, 5_000_000)

    async def test_those_that_nobody_would_copy_stop_it_with_a_sentence(self):
        part = self.fy.use("fy_version_settings")
        for data in (2, None):
            for way in ("Go back", "Versions", "a file", "a link to a file", "Plugin tools"):
                with self.subTest(way=way, data_version=data):
                    await self.fresh()
                    await self.in_use(data=data)
                    with mock.patch.object(part, "FAR_BYTES", 10):
                        reply = await self.ways()[way]()
                    self.assertIn("They are too large", reply["error"])
                    await self.as_before(reply)

    async def test_the_drive_fills_up_only_afterwards(self):
        """The older one needs its settings from then, and there is no room to lay them out. Nothing had moved yet."""
        await self.in_use()
        part = self.fy.use("fy_version_settings")
        with mock.patch.object(part, "_replace", side_effect=FULL):
            reply = await self.back()
        self.assertIn("error", reply)
        self.assertNotIn("Restart Framey", reply["error"])
        await self.as_before(reply)


class Off(Case):
    async def turn(self, method):
        await self.loader.core(
            method, {"id": "lamp"} if method == "disable" else {"id": "lamp", "yes": True}
        )

    async def picky(self):
        """1.0.0 does not start with today's settings, and says so only when it starts."""
        self.today = {"mode": "new"}
        await self.updated(PICKY % (["old"],), PICKY % (["old", "new"],), before={"mode": "old"})
        self.save(**self.today)
        await self.turn("disable")
        self.assertEqual((await self.back()).get("version"), "1.0.0")
        self.assertEqual((self.here(), self.saved()), ("1.0.0", self.today))

    async def test_its_settings_from_then_come_when_it_is_turned_on_and_needs_them(self):
        await self.picky()
        await self.turn("enable")
        self.assertEqual(await self.fy.host.backend_check("lamp"), "")
        self.assertEqual(self.saved(), {"mode": "old"})
        self.assertEqual(self.beside(), {"lamp.settings-1.1.0": self.today})
        self.assertEqual((await self.back())["version"], "1.1.0")
        # What the older one ran with was in use too.
        self.assertEqual(
            (self.saved(), self.beside()), (self.today, {"lamp.settings-1.0.0": {"mode": "old"}})
        )

    async def test_back_and_forward_while_it_is_off_changes_no_settings_of_either(self):
        await self.picky()
        self.assertEqual((await self.back())["version"], "1.1.0")
        self.assertEqual((self.saved(), self.folders()), (self.today, []))
        await self.back()
        await self.turn("enable")
        self.assertEqual((self.here(), self.saved()), ("1.0.0", {"mode": "old"}))

    async def test_one_that_starts_with_todays_keeps_them(self):
        await self.in_use(STARTS, data=None)
        await self.turn("disable")
        await self.back()
        await self.turn("enable")
        self.assertEqual((self.here(), self.saved()), ("1.0.0", TODAY))
        self.assertFalse((self.live / ".framey-settings").exists())


class GitHub(Case):
    """The same plugin from its own project."""

    asyncSetUp = V.GitHubTests.asyncSetUp

    def release(self, version, backend, **more):
        data = self.package(version, backend, **more)
        self.loader.net.archive("example", "lamp", COMMITS[version], data)

    async def test_an_older_release_leaves_todays_in_their_folder(self):
        for data in (2, None):
            with self.subTest(data_version=data):
                more = {"data_version": data} if data else {}
                self.release("1.1.0", STARTS, **more)
                self.release("0.9.0", FRESH)
                self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
                self.save(**TODAY)
                self.assertEqual((await self.take("0.9.0")).get("ok"), "lamp")
                self.assertEqual(self.saved(), {"a": "factory"})
                self.assertEqual(self.beside(), {"lamp.settings-1.1.0": TODAY})
                self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
                self.assertIn(TODAY, self.everywhere())
                self.assertEqual(self.saved(), TODAY if data else {"a": "factory"})
                shutil.rmtree(self.config.parent)

    async def test_one_that_does_not_start_leaves_the_settings_as_they_were(self):
        self.release("0.9.0", SPOILS)
        self.save(**TODAY)
        self.assertEqual((await self.take("0.9.0")).get("code"), "start_failed")
        self.assertEqual((self.here(), self.saved(), self.folders()), ("1.0.0", TODAY, []))

    async def test_an_update_that_does_not_start_goes_although_the_settings_cannot_go_back(self):
        self.release("1.1.0", STARTS, data_version=2)
        self.save(a="then")
        await self.take("1.1.0")
        self.save(**TODAY)
        await self.back()
        self.save(a="written-in-the-older-one")
        self.release("1.1.0", BROKEN, data_version=2)
        part = self.fy.use("fy_version_settings")
        with mock.patch.object(part, "put_back", side_effect=FULL):
            reply = await self.take("1.1.0")
        self.assertEqual(reply.get("code"), "start_failed", reply)
        self.assertEqual(self.here(), "1.0.0")
        for words in (TODAY, {"a": "written-in-the-older-one"}):
            self.assertIn(words, self.everywhere())


class ManyOrders(Case):
    """What a person saved under a version is somewhere on the drive, whatever they press.

    Hundreds of steps, so the plugin's program is made up here: a start is what FORGETS does, in this very process. The
    other tests in this file have a real one.
    """

    async def asyncSetUp(self):
        await super().asyncSetUp()
        asyncio.get_running_loop().set_debug(False)  # Half of the time went into its notes.
        real = self.fy.reload

        async def reload(pid=None, *a, **k):
            await real(pid, *a, **k)
            self.started()

        made_up = mock.patch.object(self.fy, "reload", reload)
        for patch in (made_up, mock.patch("os.sync"), mock.patch("os.fsync")):
            patch.start()
            self.addCleanup(patch.stop)

    def started(self):
        if not self.live.exists() or "lamp" in self.fy.settings()["disabled"]:
            return
        file, here = self.config / "settings.json", self.here()
        if file.exists() and self.saved().get("kind", 1) > self.KINDS[here]:
            self.save(a="factory")
        self.fy.host.set_module_state("lamp", {"ver": here})

    def place(self):
        """Where the plugin's settings lie now."""
        return self.config

    KINDS = {"1.0.0": 1, "1.1.0": 2, "1.2.0": 3}
    STEPS = "update newer back back take take take keep tools clean again off".split()

    async def go(self, step):
        if step == "newer" and self.listed["version"] != "1.2.0":
            self.offer({"1.0.0": "1.1.0", "1.1.0": "1.2.0"}[self.listed["version"]])
        if step in ("update", "newer"):
            if self.frozen():
                await self.let_it_update()
            await self.update()
        elif step == "back":
            await self.back()
        elif step == "take":
            await self.take(self.chance.choice(list(self.KINDS)))
        elif step == "clean":
            await self.take(self.here())
        elif step == "again":
            await self.loader.core("uninstall", {"id": "lamp", "purge": False})
            await self.update()
        elif step == "off":
            for method in ("disable", "enable"):
                await self.loader.core(method, {"id": "lamp"})
                await self.back()
        else:
            await self.loader.core({"keep": "finish", "tools": "rollback"}[step], "lamp")

    async def test_nothing_is_lost_in_any_order(self):
        """An older version throws away what it does not know. The seeds are fixed, so a fault comes again."""
        await self.many_orders(range(60))

    async def many_orders(self, seeds):
        done, seen_older = 0, 0
        for seed in seeds:
            self.chance = random.Random(seed)
            await self.fresh()
            for version, kind in self.KINDS.items():
                # Every second one names no data_version, as a Decky plugin or one made for 1.0.
                more = {"data_version": kind} if seed % 2 else {}
                self.pack(version, **more)
            self.older = [self.older_row("1.0.0"), self.older_row("1.1.0")]
            for version in ("1.0.0", "1.1.0"):
                self.offer(version)
                await self.update()
            words, told = {}, []
            for n in range(9):
                here = self.here()
                if (self.place() / "settings.json").exists():
                    words.pop(self.saved().get("a"), None)  # Typed over by the person's own hand.
                word = "word-%d-%d" % (seed, n)
                self.save(a=word, kind=self.KINDS[here])
                words[word], step = here, self.chance.choice(self.STEPS)
                try:
                    await self.go(step)
                except (AssertionError, RuntimeError) as error:
                    told.append(str(error)[:60])  # It was refused, which is an answer too.
                self.started()
                told.append("%s: %s -> %s" % (step, here, self.here()))
                seen_older += self.KINDS[self.here()] < self.KINDS[here]
                done += 1
                found = {x.get("a") for x in self.everywhere()}
                self.assertEqual(set(words) - found, set(), (seed, told))
        self.assertGreater(seen_older, done // 8, "too few steps went to an older version")


if __name__ == "__main__":
    unittest.main()
