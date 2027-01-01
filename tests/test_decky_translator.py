"""PC programs of a Decky plugin that Steam's own translator runs.

The translator here is a made-up script that says what it was given, and the PC programs are made up too: only their
first bytes are real.
"""

import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures" / "j")]
from decky_runtime import importer, programs, renewal
from decky_runtime.compat import decky_backend
from test_decky_programs import ARM, GOOD, INTEL, Listed, Shop, sha
from test_fy_decky_archive_architecture import elf

NAME = "Example"  # As test_decky_flags calls its plugin.
FEX = ".local/share/Steam/steamapps/common/FEX-Emu/usr/bin/FEX"
SAYS = """#!/bin/sh
echo "$@"
echo "$FEX_ROOTFS|$FEX_APP_DATA_LOCATION|$GODEBUG|${LD_PRELOAD-none}"
exit "${ENDS:-0}"
"""


def translating(plugin, path="bin/tool"):
    return {**GOOD, "replace": [], "translate": [{"plugin": plugin, "program": path}]}


class Translator(Listed):
    """With a made-up translator where Steam puts it, and the libraries where SteamOS has them."""

    plugin = NAME

    def setUp(self):
        super().setUp()
        self.known.write_text(json.dumps(translating(self.plugin)))
        self.person, self.libraries = self.base / "person", self.base / "libraries"
        self.fex = self.person / FEX
        self.fex.parent.mkdir(parents=True)
        self.fex.write_text(SAYS)
        self.fex.chmod(0o755)
        (self.libraries / "usr/lib").mkdir(parents=True)
        (self.libraries / "usr/lib/ld-linux-x86-64.so.2").touch()
        real = programs.TRANSLATE.read_text()
        self.assertEqual(real.count("libraries=/usr/share/guestos/fex-mesa"), 1)
        script = self.base / "translate.sh"
        script.write_text(real.replace("/usr/share/guestos/fex-mesa", str(self.libraries)))
        (self.base / "short").mkdir()
        here = {"HOME": str(self.person), "XDG_RUNTIME_DIR": str(self.base / "short")}
        for change in (
            mock.patch.object(programs, "TRANSLATE", script),
            mock.patch.object(decky_backend, "TRANSLATE", script),
            mock.patch.dict(os.environ, here),
        ):
            change.start()
            self.addCleanup(change.stop)


class WhatIsTranslated(Translator):
    def test_a_listed_pc_program_comes_in_and_the_person_is_told(self):
        seen = self.look({"bin/tool": INTEL})
        self.assertEqual((seen["why"], seen["needs"]), ("", []))
        self.assertEqual(seen["translated"], ["bin/tool"])
        self.assertEqual(seen["words"], [programs.TRANSLATED + "."])
        report = importer.inspect_package(*self.package([], {"bin/tool": INTEL}))
        self.assertTrue(report["eligible"], report["reasons"])
        self.assertEqual(report["note"], programs.TRANSLATED + ".")

    def test_an_update_with_another_program_of_that_name_does_too(self):
        self.assertEqual(self.look({"bin/tool": INTEL + b" 2.0"})["translated"], ["bin/tool"])

    def test_no_other_one_does(self):
        for files in (
            {"bin/other": INTEL},
            {"bin/tool": INTEL, "bin/part.so": elf(62)},
            {"bin/tool": elf(3, 32)},
            {"bin/tool": b"MZ" + bytes(200)},
        ):
            said = self.refused(*self.package([], files))
            self.assertEqual(said, programs.FOR_PC)
        self.known.write_text(json.dumps(translating("Another plugin")))
        self.assertEqual(self.refused(*self.package([], {"bin/tool": INTEL})), programs.FOR_PC)

    def test_a_program_for_this_headset_is_better_than_a_translated_one(self):
        seen = self.look({"bin/tool": INTEL, "bin/arm/tool": ARM})
        self.assertEqual((seen["translated"], seen["left"]), ([], ["bin/tool"]))

    def test_another_program_for_this_headset_does_not_turn_it_off(self):
        seen = self.look({"bin/tool": INTEL, "bin/helper": ARM})
        self.assertEqual((seen["why"], seen["translated"], seen["left"]), ("", ["bin/tool"], []))

    def test_one_with_administrator_rights_is_not_translated(self):
        """Nobody has tried that, and that part has another home, without Steam."""
        said = self.refused(*self.package(["root"], {"bin/tool": INTEL}))
        self.assertEqual(said, programs.FOR_PC)

    def test_without_the_translator_the_card_says_what_is_missing(self):
        for missing in (self.fex, self.libraries):
            missing.rename(missing.with_name("away"))
            said = self.refused(*self.package([], {"bin/tool": INTEL}))
            self.assertEqual(said, programs.NO_TRANSLATOR)
            missing.with_name("away").rename(missing)
        self.fex.chmod(0o644)
        self.assertEqual(
            self.refused(*self.package([], {"bin/tool": INTEL})), programs.NO_TRANSLATOR
        )

    def test_a_file_that_has_the_place_of_the_program_keeps_it(self):
        files = {"bin/tool": INTEL, "bin/tool" + programs.BESIDE: "text"}
        self.assertEqual(self.refused(*self.package([], files)), programs.FOR_PC)

    def test_a_list_from_before_knows_none(self):
        self.known.write_text(json.dumps({**GOOD, "replace": []}))
        self.assertEqual(self.refused(*self.package([], {"bin/tool": INTEL})), programs.FOR_PC)


class WhatIsPutThere(Translator):
    def bring(self):
        folder = self.bring_in(*self.package([], {"bin/tool": INTEL}))
        return folder, folder / "vendor/decky/bin/tool"

    def test_the_program_stays_as_it_came_beside_its_starter(self):
        folder, tool = self.bring()
        self.assertEqual(tool.with_name("tool" + programs.BESIDE).read_bytes(), INTEL)
        self.assertEqual(self.mode(folder, "bin/tool"), 0o755)
        record = json.loads((folder / "decky-provenance.json").read_text())
        [row] = record["programs"]
        self.assertEqual((row["path"], row["was"]), ("bin/tool", sha(INTEL)))
        self.assertTrue(row["translated"])
        self.assertEqual(record["original_files"]["bin/tool"], sha(tool.read_bytes()))
        self.assertEqual(record["original_files"]["bin/tool" + programs.BESIDE], sha(INTEL))
        manifest = json.loads((folder / "plugin.json").read_text())["decky_compat"]
        self.assertTrue(manifest["programs"], "its memory counts with its plugin")
        self.assertEqual(manifest["note"], programs.TRANSLATED + ".")
        self.assertNotIn(str(self.base), (folder / "decky-provenance.json").read_text())

    def test_a_renewal_keeps_it_and_its_note(self):
        folder, tool = self.bring()
        manifest = folder / "plugin.json"
        value = json.loads(manifest.read_text())
        value["decky_compat"]["made_by"] = "0" * 64
        manifest.write_text(json.dumps(value))
        with mock.patch.object(renewal.wrapper, "made_by", return_value="1" * 64):
            self.assertEqual(renewal.renew(folder), "renewed")
        value = json.loads(manifest.read_text())["decky_compat"]
        self.assertEqual((value["note"], value["programs"]), (programs.TRANSLATED + ".", True))
        self.assertTrue(tool.with_name("tool" + programs.BESIDE).exists())


class HowItRuns(Translator):
    def backend(self, helper):
        folder = self.bring_in(*self.package([], {"bin/tool": INTEL, "main.py": helper}))
        places = [self.base / name for name in ("set", "data", "logs")]
        return folder, decky_backend.DeckyBackend(folder / "vendor/decky", *places)

    helper = (
        "import asyncio, decky, os, subprocess\nclass Plugin:\n    async def run(self, *args):\n"
        "        tool = decky.DECKY_PLUGIN_DIR + '/bin/tool'\n"
        "        p = await asyncio.create_subprocess_exec(tool, *args, stdout=subprocess.PIPE)\n"
        "        return (await p.communicate())[0].decode().splitlines(), p.returncode, p.pid\n"
        "    async def shell(self):\n"
        "        return os.popen(\"'%s/bin/tool' 'a b'\" % decky.DECKY_PLUGIN_DIR).read().splitlines()\n"
    )

    async def test_the_translator_gets_the_program_and_its_words_however_it_is_started(self):
        folder, backend = self.backend(self.helper)
        beside = str(folder / "vendor/decky/bin/tool") + programs.BESIDE
        await backend.start()
        try:
            lines, code, _ = await backend.call("run", ["-p", "8000", "", "two words"])
            self.assertEqual((lines[0], code), (beside + " -p 8000  two words", 0))
            root, own, go, preload = lines[1].split("|")
            self.assertEqual((root, preload), (str(self.libraries), "none"))
            self.assertEqual(go, "asyncpreemptoff=1")
            self.assertEqual(Path(own).parent, self.base / "short")
            self.assertEqual(stat.S_IMODE(os.stat(own).st_mode), 0o700)
            self.assertEqual((await backend.call("shell", []))[0], beside + " a b")
        finally:
            await backend.stop()
        self.assertNotIn("FRAMEY_TRANSLATE", os.environ)

    async def test_what_the_plugin_asks_of_go_stays(self):
        _, backend = self.backend(self.helper)
        with mock.patch.dict(os.environ, {"GODEBUG": "http2client=0"}):
            await backend.start()
            lines = (await backend.call("run", []))[0]
            await backend.stop()
        self.assertEqual(lines[1].split("|")[2], "http2client=0,asyncpreemptoff=1")

    async def test_a_translator_that_is_gone_is_named_in_the_plugins_log(self):
        _, backend = self.backend(self.helper)
        self.fex.unlink()
        await backend.start()
        with self.assertLogs("framey.decky", "ERROR") as heard:
            self.assertEqual((await backend.call("run", []))[1], 126)
        await backend.stop()
        self.assertIn("tool did not finish. " + programs.NO_TRANSLATOR, heard.output[0])

    async def test_what_it_prints_still_reaches_the_log_of_its_plugin(self):
        """Only programs whose output can be a login are kept quiet."""
        _, backend = self.backend(self.helper)
        before = os.fstat(1)
        await backend.start()
        self.assertEqual(os.fstat(1), before)
        await backend.stop()


class OurOwnList(unittest.TestCase):
    def test_every_entry_is_complete_and_named_once(self):
        rows = json.loads(programs.LIST.read_text())["translate"]
        self.assertEqual(len({(row["plugin"], row["program"]) for row in rows}), len(rows))
        for row in rows:
            self.assertEqual(set(row), {"plugin", "program"})
            self.assertTrue(row["program"].startswith("bin/"))

    def test_the_store_says_the_same_before_the_install(self):
        known = (HERE.parent / "decky_runtime/frontend/known.js").read_text()
        for row in json.loads(programs.LIST.read_text())["translate"]:
            line = next(x for x in known.splitlines() if " %s |" % row["plugin"] in x)
            self.assertIn(programs.TRANSLATED, line.split(" | "))

    def test_the_script_is_sound_and_says_no_where_there_is_no_translator(self):
        subprocess.run(["/bin/sh", "-n", programs.TRANSLATE], check=True)
        done = subprocess.run(
            ["/bin/sh", programs.TRANSLATE],
            env={"HOME": "/nowhere", "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
        )
        self.assertEqual(done.returncode, 126)
        self.assertIn("translator", done.stderr)


del Listed, Shop  # They have their own tests elsewhere.

if __name__ == "__main__":
    unittest.main()
