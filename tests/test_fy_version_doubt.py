"""Another version of a plugin when Framey cannot see everything at once: a plugin that runs with administrator rights as
a whole, two versions with the same number, and a program that is just starting. Today's settings are never lost.

Runs the real Store, file swap, settings, supervisor and Framey's half of the rights. Made up are the network, and the part
with administrator rights: a door that answers, and a helper that hands settings over with Framey's own code for that.
"""

import asyncio
import json
import random
import shutil
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_admin_settings
import jharness as H
import test_fy_version_older as O
import test_fy_versions as V
from test_fy_version_older import FRESH, SPOILS, THEN, TODAY
from test_fy_versions import COMMITS, STARTS


class Part:
    """Keeps the settings of a plugin that runs with administrator rights as a whole, as modules/administrator does."""

    def __init__(self, case, wants):
        self.case, self.wants, self.asked = case, wants, []
        self.top = Path(tempfile.mkdtemp(prefix="fyp-"))
        case.addCleanup(shutil.rmtree, self.top, True)
        self.kept = self.top / "kept/lamp/now.json"
        self.folders = {x: str(self.top / "its" / x) for x in ("config", "data")}
        self.config = Path(self.folders["config"])
        self.line = self.server = None

    async def start(self):
        admin, host = self.case.fy.use("fy_admin"), self.case.fy.host
        self.kept.parent.mkdir(parents=True)
        self.server = await asyncio.start_unix_server(self.answer, str(self.top / "door"))
        self.case.addCleanup(self.server.close)

        def wants(_, pid):
            return self.wants.get(self.case.here(), "") if pid == "lamp" else ""

        for name, value in {
            "DOOR": str(self.top / "door"),
            "HELPERS": str(self.top) + "/",
            "KEPT": str(self.top / "kept") + "/",
            "asks": wants,
            "package": lambda *_: self.case.here(),
            "before_start": lambda *_: (),  # The helper itself is not run here.
        }.items():
            patch = mock.patch.object(admin, name, value)
            patch.start()
            self.case.addCleanup(patch.stop)
        return host

    def take(self, now, before=None):
        """The switch is on, so its settings lie here and Framey has none."""
        import fy_admin_wish

        fy_admin_wish.turn(self.case.fy.host, "lamp", True)
        (self.top / "lamp").unlink(missing_ok=True)
        shutil.rmtree(self.top / "its", ignore_errors=True)
        Path(self.folders["data"]).mkdir(parents=True)
        shutil.copytree(self.case.config, self.config)
        shutil.rmtree(self.case.config)
        self.now, self.before = now, before
        self.kept.write_text(json.dumps({"right": "backend"}))
        self.line = socket.socket(socket.AF_UNIX)
        self.line.bind(str(self.top / "lamp"))
        self.line.listen()
        threading.Thread(target=self.helper, args=(self.line,), daemon=True).start()
        self.case.addCleanup(self.line.close)

    def helper(self, line):
        while True:
            try:
                peer, _ = line.accept()
            except OSError:
                return
            with peer, peer.makefile("rwb", buffering=0) as raw:
                fy_admin_settings.greet(fy_admin_settings.Line(raw), self.folders)

    async def answer(self, reader, writer):
        do = json.loads(await reader.readline())["do"]
        self.asked.append(do)
        out = {"ok": True, "version": 9}
        if do == "list":
            about = {"now": {"package": self.now}, "before": {"package": self.before}}
            out["plugins"] = {"lamp": {**about, "there": True}} if self.kept.exists() else {}
        elif do == "restore":
            self.now, self.before = self.before, self.now
        elif do == "remove":
            self.kept.unlink(missing_ok=True)
            (self.top / "lamp").unlink(missing_ok=True)
        elif do == "forget":
            shutil.rmtree(self.top / "its", ignore_errors=True)
        writer.write(json.dumps(out).encode() + b"\n")
        writer.close()


class Rights(O.Case):
    async def with_rights(self, data=None, older=""):
        await self.in_use(data=data)
        self.part = Part(self, {"1.1.0": "backend", "1.0.0": older})
        await self.part.start()
        self.part.take("1.1.0", "1.0.0")

    async def test_going_back_gives_todays_settings_a_folder_first(self):
        for data in (2, None):
            for older in ("", "backend"):
                for way in ("Go back", "Plugin tools"):
                    with self.subTest(data_version=data, older_wants=older, way=way):
                        mock.patch.stopall()
                        await self.fresh()
                        await self.with_rights(data, older)
                        reply = await self.ways()[way]()
                        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)
                        then = {} if reply.get("settings") else THEN
                        self.assertEqual(self.beside(), {**then, "lamp.settings-1.1.0": TODAY})
                        self.assertEqual(self.part.kept.exists(), bool(older))

    async def test_forward_again_brings_them_back(self):
        """The older one wants no right, so it is a plugin like any other from there on."""
        await self.with_rights(2)
        await self.back()
        self.save(a="written-in-the-older-one")
        self.assertEqual((await self.back()).get("version"), "1.1.0")
        self.assertEqual(self.saved(), TODAY)
        self.assertEqual(self.beside(), {"lamp.settings-1.0.0": {"a": "written-in-the-older-one"}})

    async def test_an_older_one_that_keeps_the_right_can_go_forward_again(self):
        """Its settings stay with the part all the time. Those from before lie in their folder, and the page names it."""
        await self.with_rights(2, "backend")
        await self.back()
        (self.part.config / "settings.json").write_text(json.dumps({"a": "factory"}))
        self.assertEqual((await self.back()).get("version"), "1.1.0")
        factory = {"lamp.settings-1.0.0-2": {"a": "factory"}}
        self.assertEqual(self.beside(), {**THEN, **factory, "lamp.settings-1.1.0": TODAY})

    async def test_one_that_does_not_start_leaves_todays_where_they_count(self):
        for older in ("", "backend"):
            with self.subTest(older_wants=older):
                mock.patch.stopall()
                await self.fresh()
                await self.with_rights(None, older)
                (self.old / "backend.py").write_text(SPOILS)
                self.assertIn("error", await self.back())
                self.assertEqual(self.here(), "1.1.0")
                now = self.part.config if self.part.kept.exists() else self.config
                self.assertEqual(json.loads((now / "settings.json").read_text()), TODAY)

    async def test_without_a_way_to_them_nothing_changes_and_it_says_why(self):
        for way in ("Go back", "Plugin tools", "a link to a file"):
            with self.subTest(way=way):
                mock.patch.stopall()
                await self.fresh()
                await self.with_rights()
                (self.part.top / "lamp").unlink()
                reply = await self.ways()[way]()
                self.assertEqual(
                    reply.get("error"),
                    "Its settings cannot be brought along now. Restart the headset and try again."
                    " Nothing was changed.",
                )
                self.assertEqual((self.here(), self.here(self.old)), ("1.1.0", "1.0.0"))
                self.assertEqual(
                    json.loads((self.part.config / "settings.json").read_text()), TODAY
                )
                self.assertEqual((self.folders(), self.frozen()), ([], {}))
                self.assertIn("lamp", self.fy.host.supervisor.status(), "its program runs")


class SameNumber(O.Case):
    """The maker made a new release and forgot the number in plugin.json."""

    def release(self, version, backend):
        files = {"plugin.json": json.dumps({"id": "lamp", "name": "Desk Lamp", "version": "1.0.0"})}
        files.update({"main.js": "// " + version, "backend.py": backend})
        self.loader.net.archive("example", "lamp", COMMITS[version], H.mkzip(files, top="lamp"))

    async def from_github(self):
        await V.GitHubTests.asyncSetUp(self)
        self.release("1.1.0", STARTS)
        self.release("0.9.0", FRESH)
        self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
        self.save(**TODAY)

    async def test_an_older_release_from_github(self):
        await self.from_github()
        self.assertEqual((await self.take("0.9.0")).get("ok"), "lamp")
        self.assertEqual((self.saved(), list(self.beside().values())), ({"a": "factory"}, [TODAY]))
        await self.take("1.1.0")
        self.assertIn(TODAY, self.everywhere())

    async def test_an_older_release_with_the_versions_page_from_before(self):
        await self.from_github()
        arg = {"id": "lamp", "tag": "v0.9.0", "confirm": True}
        self.assertEqual((await self.loader.core("ver_install", arg)).get("ok"), "lamp")
        self.assertEqual((self.saved(), list(self.beside().values())), ({"a": "factory"}, [TODAY]))

    async def test_an_update_from_github_is_newer_and_leaves_no_folder(self):
        for press in (("update", "lamp"), ("batch_apply", {"ids": ["lamp"]})):
            with self.subTest(press=press[0]):
                await self.from_github()
                self.release("1.2.0", STARTS)
                self.loader.net.commit("example", "lamp", "HEAD", COMMITS["1.2.0"])
                self.assertIn("ok", await self.loader.core(*press))
                self.assertEqual((self.live / "main.js").read_text(), "// 1.2.0")
                self.assertEqual((self.saved(), self.folders()), (TODAY, []))
                await self.loader.core("uninstall", {"id": "lamp", "purge": True})

    async def both_of_a_list(self):
        self.pack("1.0.0", FRESH)
        self.offer("1.0.0")
        await self.update()
        self.offer("1.0.0")
        self.listed["source"] = {**self.listed["source"], "commit": COMMITS["1.1.0"]}
        files = {
            "lamp/plugin.json": json.dumps({"id": "lamp", "name": "Desk Lamp", "version": "1.0.0"}),
            "lamp/main.js": "// again",
            "lamp/backend.py": STARTS,
        }
        data = H.mkzip(files, top="made-up")
        self.loader.net.archive("example", "framey-plugins", COMMITS["1.1.0"], data)
        await self.update()
        self.save(**TODAY)

    async def test_an_update_that_nobody_chose_is_newer_and_leaves_no_folder(self):
        await self.both_of_a_list()
        self.assertEqual((self.saved(), self.folders()), (TODAY, []))

    async def test_there_and_back_again(self):
        await self.both_of_a_list()
        self.assertEqual((await self.back()).get("ok"), "lamp")
        self.assertEqual(
            (self.saved(), self.beside()), ({"a": "factory"}, {"lamp.settings-1.0.0": TODAY})
        )
        self.assertIn("lamp", self.frozen(), "no update brings the other one back")
        self.assertEqual((await self.back()).get("ok"), "lamp")
        self.assertEqual(self.frozen(), {}, "it takes updates again")
        self.assertIn(TODAY, self.everywhere())
        for _ in range(6):
            await self.back()
        self.assertLess(
            len(self.folders()), 4, "the same settings get one folder, not one each time"
        )

    async def test_a_file_with_the_same_number(self):
        for way in ("a file", "a link to a file", "removed"):
            with self.subTest(way=way):
                await self.fresh()
                await self.in_use(newer=STARTS, data=None)
                if way == "removed":
                    await self.loader.core("uninstall", {"id": "lamp", "purge": False})
                data = self.package("1.1.0", FRESH)
                go = self.fy.install_zip if way == "a link to a file" else self.from_file
                self.assertEqual((await go(data)).get("ok"), "lamp")
                self.assertEqual(await self.fy.host.backend_check("lamp"), "")
                self.assertEqual(
                    (self.saved(), list(self.beside().values())),
                    ({"a": "factory"}, [{"a": "then"}, TODAY]),
                )

    async def test_the_very_same_one_again_leaves_no_folder(self):
        await self.in_use(data=None)
        self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
        self.assertEqual((self.saved(), self.folders()), (TODAY, []))


class OneFolderEach(O.Off):
    test_its_settings_from_then_come_when_it_is_turned_on_and_needs_them = None
    test_back_and_forward_while_it_is_off_changes_no_settings_of_either = None
    test_one_that_starts_with_todays_keeps_them = None

    async def test_trying_an_older_one_again_and_again_fills_no_drive(self):
        await self.in_use(data=None)
        self.pack("1.0.0", SPOILS)
        await self.loader.core("uninstall", {"id": "lamp", "purge": False})
        for _ in range(3):
            self.assertIn("error", await self.take("1.0.0", source="stable"))
        self.assertEqual(self.beside(), {**THEN, "lamp.settings-1.1.0": TODAY})

    async def test_what_was_changed_before_its_first_start_was_noted_is_kept_too(self):
        """Framey was cut off right after that start, so months later it still looks as if it had never started."""
        await self.picky()
        self.save(mode="months-later")
        await self.turn("enable")
        self.assertEqual(await self.fy.host.backend_check("lamp"), "")
        self.assertEqual(self.saved(), {"mode": "old"})
        for words in (self.today, {"mode": "months-later"}):
            self.assertIn(words, self.beside().values())


class JustStarting(O.Case):
    """Its program is held at its very start. It goes on the moment the other version lies in the plugin's place, or when
    Framey ends it. So no test here depends on who is faster."""

    def held_until_the_files_changed(self):
        loop, there, starts = asyncio.get_running_loop(), asyncio.Event(), []
        processes = self.fy.host.supervisor.processes
        supervisor = self.fy.host.supervisor
        launch, rename, forget = processes.launch, Path.rename, supervisor.forget

        async def held(*a, **k):
            if not there.is_set():
                starts.append(asyncio.current_task())
                await there.wait()
            return await launch(*a, **k)

        async def goes_on():
            there.set()
            await asyncio.wait(starts)  # It has started, or was not allowed to.

        def renamed(path, target):
            out = rename(path, target)
            if Path(target) == self.live and starts and not there.is_set():
                asyncio.run_coroutine_threadsafe(goes_on(), loop).result(60)
            return out

        def ended(*a):
            forget(*a)
            there.set()

        self.enterContext(mock.patch.object(processes, "launch", held))
        self.enterContext(mock.patch.object(supervisor, "forget", ended))
        self.enterContext(mock.patch.object(Path, "rename", renamed))
        return starts

    async def starting(self, press):
        await self.fy.host.supervisor.stop("lamp", "idle")
        await self.loader.core("reload_one", "lamp")
        starts = self.held_until_the_files_changed()
        call = asyncio.create_task(self.fy.host.backend_check("lamp"))
        while not starts:
            await asyncio.sleep(0)
        reply = await press()
        await asyncio.gather(call, return_exceptions=True)
        self.assertEqual(reply.get("ok"), "lamp", reply)
        self.assertEqual(await self.fy.host.backend_check("lamp"), "")
        self.assertEqual(self.saved(), {"a": "factory"})
        self.assertIn(TODAY, self.beside().values())

    async def test_versions(self):
        await self.in_use(data=None)
        await self.starting(self.ways()["Versions"])

    async def test_a_file(self):
        await self.in_use(data=None)
        await self.starting(self.ways()["a file"])

    async def test_a_link_to_a_file(self):
        await self.in_use(data=None)
        await self.starting(self.ways()["a link to a file"])

    async def test_go_back(self):
        await self.in_use(data=None)
        await self.starting(self.back)

    async def test_github(self):
        await V.GitHubTests.asyncSetUp(self)
        for version, backend in (("1.1.0", STARTS), ("0.9.0", FRESH)):
            O.GitHub.release(self, version, backend)
        self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
        self.save(**TODAY)
        await self.starting(lambda: self.take("0.9.0"))

    async def test_a_way_that_forgot_to_end_the_program_changes_nothing(self):
        """make_way is the place that every way passes, so it is also the one that says no."""
        await self.in_use(data=None)
        package = self.fy.vet(self.package("1.0.0", FRESH))
        with self.assertRaisesRegex(Exception, "just starting or stopping"):
            self.fy.stage_swap("lamp", self.fy.unpack(*package[:3]))
        self.assertEqual((self.here(), self.saved(), self.folders()), ("1.1.0", TODAY, []))

    async def test_a_program_from_before_a_restart_has_ended_too(self):
        """One made for Framey 1.0 is let go without waiting. It may still save something while it says goodbye."""
        await self.in_use(newer=O.FOR_1_0, data=None)
        self.assertEqual(await self.fy.host.backend_check("lamp"), "")
        supervisor = self.fy.host.supervisor
        self.assertTrue(supervisor.let_go("lamp", "reload"))
        self.assertTrue(supervisor.lingers("lamp"))
        await self.fy.use("fy_version_settings").end(self.fy.host, "lamp")
        self.assertIsNone(supervisor.lingers("lamp"))


class ManyDoubts(O.ManyOrders):
    """The same many orders. But two of the three versions have one number, the plugin gets administrator rights in between,
    and its program is often just starting: then it reads whatever lies in its place the moment the files change."""

    test_nothing_is_lost_in_any_order = None  # That one is in the other file.
    NUMBERS = {"1.0.0": "1.0.0", "1.1.0": "1.0.0", "1.2.0": "1.2.0"}
    STEPS = [*O.ManyOrders.STEPS, "right", "right", "right"]

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.chance, self.starting = random.Random(0), False
        self.part = Part(self, {"1.2.0": "backend", "1.1.0": "backend"})
        await self.part.start()
        settings, rename = self.fy.use("fy_version_settings"), Path.rename
        end = settings.end

        async def ended(*a):
            self.starting = False
            return await end(*a)

        def renamed(path, target):
            out = rename(path, target)
            if self.starting and Path(target) == self.live:
                self.started()
            return out

        for patch in (
            mock.patch.object(settings, "end", ended),
            mock.patch.object(Path, "rename", renamed),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def pack(self, version, backend=None, **more):
        meta = {"id": "lamp", "name": "Desk Lamp", "version": self.NUMBERS[version], **more}
        files = {"lamp/plugin.json": json.dumps(meta), "lamp/main.js": "// " + version}
        data = H.mkzip(files, top="made-up")
        self.loader.net.archive("example", "framey-plugins", COMMITS[version], data)

    def older_row(self, version, **more):
        return {**super().older_row(version, **more), "version": self.NUMBERS[version]}

    def offer(self, version, **more):
        super().offer(version, **more)
        self.listed["version"], self.offered = self.NUMBERS[version], version

    def here(self, folder=None):
        file = (folder or self.live) / "main.js"
        return file.read_text()[3:] if file.is_file() else None

    async def take(self, version, **more):
        rows = (await self.versions(**more))["versions"]
        return await self.press(next(x for x in rows if x["key"] == COMMITS[version]), **more)

    def place(self):
        return self.part.config if self.part.kept.exists() else self.config

    def save(self, **values):
        self.place().mkdir(parents=True, exist_ok=True)
        (self.place() / "settings.json").write_text(json.dumps(values))

    def saved(self):
        return json.loads((self.place() / "settings.json").read_text())

    def everywhere(self):
        """Not those that Framey has while the part has the plugin: nobody would find them."""
        there = (self.place() / "settings.json").exists()
        return [*([self.saved()] if there else []), *self.beside().values()]

    def started(self):
        self.starting = False
        if not self.live.exists() or "lamp" in self.fy.settings()["disabled"]:
            return
        file = self.place() / "settings.json"
        here = self.part.now if self.part.kept.exists() else self.here()
        if file.exists() and self.saved().get("kind", 1) > self.KINDS[here]:
            self.save(a="factory")
        self.fy.host.set_module_state("lamp", {"ver": self.NUMBERS[self.here()]})

    async def go(self, step):
        self.starting = self.chance.random() < 0.5
        if step == "newer" and self.offered != "1.2.0":
            self.offer({"1.0.0": "1.1.0", "1.1.0": "1.2.0"}[self.offered])
        if step == "right":
            if self.here() != "1.0.0" and not self.part.kept.exists():
                self.part.take(self.here(), self.chance.choice([None, self.here(self.old)]))
        else:
            await super().go("update" if step == "newer" else step)

    async def test_nothing_is_lost_in_any_order_when_framey_cannot_see_everything(self):
        await self.many_orders(range(60))


if __name__ == "__main__":
    unittest.main()
