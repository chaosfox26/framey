"""A Decky plugin changes to another version in place: does the yes still count?

Only for a version that asks for no more than the person was asked about, and never as a way around the question. Made-up
packages through the real import, the real update and the real service."""

import contextlib
import hashlib
import io
import json
import shutil
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

import test_decky_before_the_yes as before
import test_decky_question as asking
import fy_rooms  # noqa: E402
from decky_runtime import install, renewal, runtime, update, wrapper
from decky_runtime.steam import decky_plugins
from inside_steam import answers, home
from fy_catalog import CatalogError

SAME = asking.GAMES + "; other()"
MORE = asking.GAMES + "; addPatch('/library', f); SteamClient.User.GetX()"
CODE = "vendor/decky/dist/index.js"


def packed(version, code, more):
    files = {
        "plugin.json": json.dumps({"name": "Clock", "flags": [], "api_version": 2}),
        "package.json": json.dumps({"version": version, "type": "module"}),
        "dist/index.js": code,
        "LICENSE": "Made up\n",
        **more,
    }
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, text in files.items():
            z.writestr("clock/" + name, text)
    return data.getvalue()


class Case(before.Waiting):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.fy.PLATFORM = "linux-aarch64"
        self.folder = self.fy.PLUGINS / "clock"

    async def put(self, version, code, how=update.install_update, receipt=None, **more):
        data = packed(version, code, more)
        entry = {
            "id": "clock",
            "name": "Clock",
            "source": "https://plugins.example",
            "format": "decky",
            "version": version,
            "hash": hashlib.sha256(data).hexdigest(),
            **(receipt or {}),
        }
        job = SimpleNamespace(stage=lambda name: None, commit=lambda: None)
        return await how(self.fy.host, data, entry, lambda: None, job)

    async def begin(self, code=asking.GAMES, yes=True):
        await self.put("1.0.0", code, install.install_import)
        self.assertFalse(self.loads(), "the first import waits")
        if yes:
            self.assertEqual(await self.yes(), {"ok": True})
            self.assertTrue(self.loads())

    def there(self):
        """Which version lies there, and may it run?"""
        receipt = json.loads((self.folder / ".catalog.json").read_text())
        return receipt["version"], self.loads()


class TheYesStays(Case):
    async def test_for_the_same_code_again(self):
        await self.begin()
        await self.put("1.0.0", asking.GAMES)
        self.assertEqual(self.there(), ("1.0.0", True))

    async def test_for_new_code_that_asks_for_no_more(self):
        await self.begin()
        await self.put("2.0.0", SAME)
        self.assertEqual(self.there(), ("2.0.0", True))
        await self.next_start()
        self.assertTrue(self.loads())

    async def test_for_the_older_version_that_comes_back(self):
        await self.begin()
        for version, code, runs in (("2.0.0", SAME, True), ("3.0.0", MORE, False)):
            await self.put(version, code)
            self.assertEqual(self.there(), (version, runs))
        self.fy.host.restore(self.folder)
        await self.fy.reload("clock")
        self.assertEqual(self.there(), ("2.0.0", True))

    async def test_when_the_new_version_does_not_start(self):
        for code in (SAME, MORE):
            with self.subTest(code):
                if not self.folder.exists():
                    await self.begin()
                failing = mock.patch.object(update, "why_not", return_value="It did not start")
                with failing, self.assertRaises(CatalogError) as caught:
                    await self.put("2.0.0", code)
                self.assertEqual(caught.exception.code, "load_failed")
                self.assertEqual(self.there(), ("1.0.0", True))
                await self.next_start()
                self.assertTrue(self.loads())


class AnUpdateIsNoWayAroundTheQuestion(Case):
    async def waits(self, *uses):
        self.assertEqual(self.there(), ("2.0.0", False))
        await self.next_start()
        self.assertFalse(self.loads(), "nor after a restart")
        answer = (await self.fy.core("enable", "clock"))["ask"]["answer"]
        for part in uses:
            self.assertIn(part, answer)
        self.assertEqual(await self.fy.core("enable", {"id": "clock", "yes": answer}), {"ok": True})
        self.assertTrue(self.loads())

    async def test_one_that_asks_for_more(self):
        await self.begin()
        await self.put("2.0.0", MORE)
        await self.waits(home.GAMES, home.PAGES, home.ACCOUNT)

    async def test_one_that_brings_a_program_for_the_first_time(self):
        await self.begin()
        await self.put("2.0.0", asking.GAMES, **{"main.py": "class Plugin:\n    pass\n"})
        await self.waits(home.GAMES)

    async def test_over_one_that_still_waits(self):
        await self.begin(yes=False)
        await self.put("2.0.0", SAME)
        await self.waits(home.GAMES)

    async def test_over_one_that_needed_nothing_of_steam(self):
        await self.put("1.0.0", before.HARMLESS, install.install_import)
        self.assertTrue(self.loads())
        await self.put("2.0.0", asking.GAMES)
        await self.waits(home.GAMES)

    async def test_over_files_that_somebody_changed(self):
        """Also when only a file changed that nobody looks at again before the next loading."""
        for name in ("dist/index.js", "dist/part.js", "py_modules/part.py"):
            with self.subTest(name):
                if self.folder.exists():
                    self.assertTrue((await self.fy.core("uninstall", "clock"))["ok"])
                await self.begin()
                changed = self.folder / "vendor/decky" / name
                changed.parent.mkdir(exist_ok=True)
                changed.write_text(asking.GAMES + "; changed()")
                await self.put("2.0.0", SAME)
                await self.waits(home.GAMES)

    async def test_after_a_no_question_version_in_between(self):
        await self.begin(yes=False)
        await self.put("1.5.0", before.HARMLESS)
        self.assertEqual(self.there(), ("1.5.0", True))
        await self.put("2.0.0", SAME)
        await self.waits(home.GAMES)

    async def test_what_nobody_can_read_counts_as_more(self):
        """Even over a yes to "other parts of Steam", which is what an unreadable part is asked about as."""
        whole = asking.GAMES + "; const all = SteamClient; use(all)"
        await self.begin(whole)
        self.assertIn(home.OTHER, self.answers().read_text())
        real = update.prepare

        async def linked(host, folder, *rest):
            package = await real(host, folder, *rest)
            (package / "vendor/decky/dist/part.js").symlink_to("/nowhere")
            return package

        with (
            mock.patch.object(update, "prepare", linked),
            mock.patch.object(update, "place", lambda a, b: shutil.copytree(a, b, symlinks=True)),
        ):
            await self.put("2.0.0", whole)
        self.assertEqual(self.there(), ("2.0.0", False))

    async def test_another_store_or_a_wrong_checksum_changes_nothing(self):
        await self.begin()
        for more, code in (
            ({"source": "https://other.example"}, "another_plugin"),
            ({"name": "Another clock"}, "another_plugin"),
            ({"hash": "0" * 64}, None),
        ):
            with self.subTest(more), self.assertRaises(CatalogError) as caught:
                await self.put("2.0.0", SAME, receipt=more)
            self.assertIn(code, (None, caught.exception.code))
            self.assertEqual(self.there(), ("1.0.0", True))

    async def test_a_changed_page_that_comes_back_with_the_older_version(self):
        await self.begin()
        (self.folder / "main.js").write_text("changed()")
        await self.put("2.0.0", SAME)
        self.fy.host.restore(self.folder)
        await self.fy.reload("clock")
        self.assertEqual(self.there(), ("1.0.0", False))


class WhatStaysAllowed(Case):
    """One sentence on the page of an update, from the yes that is there."""

    async def test_it_names_what_was_said_yes_to(self):
        await self.begin(MORE)
        said = runtime.still_allowed(self.fy.host, "clock")[0]
        for part in ("still change Steam's pages", home.GAMES, home.ACCOUNT, "waits for your yes"):
            self.assertIn(part, said)

    async def test_it_is_not_there_without_a_yes_that_counts(self):
        await self.begin(yes=False)
        self.assertIsNone(runtime.still_allowed(self.fy.host, "clock"), "waits")
        await self.yes()
        (self.folder / CODE).write_text(SAME)
        self.assertIsNone(runtime.still_allowed(self.fy.host, "clock"), "changed by hand")
        await self.fy.core("uninstall", "clock")
        await self.put("1.0.0", before.HARMLESS, install.install_import)
        self.assertIsNone(runtime.still_allowed(self.fy.host, "clock"), "needs nothing")
        with mock.patch.object(asking.ready, "READY", False):
            self.assertIsNone(runtime.still_allowed(self.fy.host, "clock"))


class Ended(BaseException):
    """Framey was killed here."""


class TodaysFilesAroundAnOlderPlugin(Case):
    """Framey itself writes main.js and backend.py anew at its start. The plugin is the same, so its yes stays."""

    async def renewed(self, start=None):
        with mock.patch.object(wrapper, "made_by", lambda: "b" * 64):
            real = wrapper.main_source
            with mock.patch.object(wrapper, "main_source", lambda *a: real(*a) + "// today"):
                await (start or self.next_start)()
        self.assertTrue((self.folder / "main.js").read_text().endswith("// today"))

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.enterContext(mock.patch.object(wrapper, "made_by", lambda: "a" * 64))
        self.enterContext(
            mock.patch.object(renewal.fy_decky_runtime, "status", lambda host: {"generation": 1})
        )

    async def test_the_yes_stays(self):
        await self.begin()
        await self.renewed()
        self.assertTrue(self.loads())

    async def test_one_that_waits_still_waits(self):
        await self.begin(yes=False)
        await self.renewed()
        self.assertFalse(self.loads())

    async def test_one_that_somebody_changed_still_waits(self):
        await self.begin()
        (self.folder / "main.js").write_text("changed()")
        await self.renewed()
        self.assertFalse(self.loads())

    async def test_an_answer_that_cannot_be_saved_does_not_stop_the_start(self):
        await self.begin()
        said = []
        self.fy.host.log = lambda *words: said.append(" ".join(map(str, words)))
        with mock.patch.object(answers.Answers, "_save", lambda answers: False):
            await self.renewed()
        self.assertTrue(any("clock" in line and "answer" in line for line in said), said)

    async def test_each_yes_is_kept_before_the_next_plugin_is_written(self):
        """Framey may end at any moment: then only the plugin in hand is asked about again."""
        await self.begin()
        real, seen = renewal.renew, []

        def renew(path):
            if path.name == "later":
                seen.append(self.kept_for_todays_files())
                raise Ended
            return real(path)

        (self.fy.PLUGINS / "later").mkdir()

        async def ends():
            fy_rooms._ROOMS.pop(self.fy.host, None)
            with mock.patch.object(renewal, "renew", renew), contextlib.suppress(Ended):
                await runtime._renew(self.fy.host)

        await self.renewed(ends)
        self.assertEqual(seen, [True])

    def kept_for_todays_files(self):
        code = decky_plugins.read(self.folder).mark
        kept = answers.Answers(fy_rooms.rooms(self.fy.host).answers.path)  # As it lies on the disk
        return not kept.waits("clock", code)


class WhenItIsAsked(Case):
    async def test_while_the_old_files_are_there_and_nothing_was_stopped(self):
        await self.begin()
        seen, real = [], runtime.before_install

        async def looks(host, pid, folder, update=False):
            seen.append((self.there(), update, ended.called))
            await real(host, pid, folder, update=update)

        with (
            mock.patch.object(update, "_end", wraps=update._end) as ended,
            mock.patch.object(runtime, "before_install", looks),
        ):
            await self.put("2.0.0", SAME)
        self.assertEqual(seen, [(("1.0.0", True), True, False)])

    async def test_an_answer_that_cannot_be_kept_changes_nothing(self):
        await self.begin()
        self.fy.host.log = lambda *words: None
        kept = fy_rooms.rooms(self.fy.host).answers
        with (
            mock.patch.object(kept, "_save", lambda: False),
            mock.patch.object(update, "_end", wraps=update._end) as ended,
            self.assertRaises((CatalogError, OSError)),
        ):
            await self.put("2.0.0", SAME)
        ended.assert_not_called()
        self.assertEqual(self.there(), ("1.0.0", True))


if __name__ == "__main__":
    unittest.main()
