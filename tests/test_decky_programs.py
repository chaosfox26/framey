"""Programs that a Decky package brings, or that have to be fetched for it.

Every program here is made up, and nothing is downloaded: the test hands the bytes over itself.
"""

import asyncio
import errno
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures" / "j")]
import fy_net
import fy_store
from decky_runtime import catalog, importer, package, programs, renewal
import test_decky_update_in_place as in_place
from decky_runtime.compat import decky_backend, program_ends
from test_decky_flags import Packages
from test_fy_decky_archive_architecture import elf
from test_fy_decky_import_flow import FRAMEY, ImportCase, original_package

ARM, INTEL = elf(183) + b" made up for ARM", elf(62) + b" made up for a PC"
OLDER = elf(62) + b" made up for a PC, too"  # As long as no other file here.
SCRIPT = b"#!/usr/bin/env python3\nprint('hello')\n"
SETTINGS = "settings/made-up"
TOOL, ZIP = "https://tools.example.com/tool", "https://tools.example.com/tool.zip"


NEAR = "https://example.co/tool"  # Short, so that three programs fit into one question.


def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed(data, name="tool-arm64/tool"):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, data)
    return raw.getvalue()


ARCHIVE = packed(ARM)
GOOD = {
    "schema": 1,
    "programs": {
        sha(ARM): {
            "name": "tool 1.0",
            "does": "It does nothing.",
            "size": len(ARM),
            "url": ZIP,
            "bytes": len(ARCHIVE),
            "archive": sha(ARCHIVE),
            "member": "tool-arm64/tool",
        }
    },
    "replace": [{"files": {sha(INTEL): len(INTEL)}, "with": sha(ARM), "settings": SETTINGS}],
    "leave": [{"files": {sha(OLDER): len(OLDER)}, "words": "It is slower here."}],
    "never": [],
}


def names(*rows):
    """A package.json that names files to fetch."""
    rows = [dict(zip(("name", "url", "sha256hash"), row)) for row in rows]
    return json.dumps({"version": "1.0.0", "type": "module", "remote_binary": rows})


class Listed(Packages):
    """With a made-up list, and with fetching allowed unless a test says otherwise."""

    fetching = True

    def setUp(self):
        super().setUp()
        self.known = self.base / "programs.json"
        self.known.write_text(json.dumps(GOOD))
        for name, value in (("LIST", self.known), ("FETCHING", self.fetching)):
            swapped = mock.patch.object(programs, name, value)
            swapped.start()
            self.addCleanup(swapped.stop)

    def look(self, files, **more):
        data, digest = self.package([], files, **more)
        return catalog.inspect_archive(data, digest)["programs"]

    def mode(self, folder, name):
        return stat.S_IMODE((folder / "vendor/decky" / name).stat().st_mode)


class WhatIsLetIn(Listed):
    def test_a_program_for_this_headset_comes_in_and_may_run(self):
        """Also one that its package does not mark: Decky lets every file run, so makers forget it."""
        folder = self.bring_in(*self.package([], {"bin/tool": ARM, "bin/notes": "text"}))
        self.assertEqual((folder / "vendor/decky/bin/tool").read_bytes(), ARM)
        self.assertEqual(self.mode(folder, "bin/tool"), 0o755)
        self.assertEqual(self.mode(folder, "bin/notes") & 0o111, 0)

    def test_a_program_for_pcs_is_refused_with_its_reason(self):
        for other in (elf(62), elf(3, 32), b"MZ" + bytes(200)):
            said = self.refused(*self.package([], {"bin/tool": other}))
            self.assertEqual(said, programs.FOR_PC)
        for other in (elf(40, 32), b"\x7fELF broken", b"\xca\xfe\xba\xbe" + bytes(60)):
            said = self.refused(*self.package([], {"bin/tool": other}))
            self.assertEqual(said, programs.FOR_OTHERS)

    def test_a_maker_who_adds_a_program_for_this_headset_needs_nothing_from_us(self):
        data, digest = self.package(
            [], {"bin/arm/tool": ARM, "bin/pc/tool": elf(62)}, runnable=("bin/pc/tool",)
        )
        folder = self.bring_in(data, digest)
        self.assertEqual(self.mode(folder, "bin/arm/tool"), 0o755)
        self.assertEqual(self.mode(folder, "bin/pc/tool") & 0o111, 0)
        seen = catalog.inspect_archive(data, digest)["programs"]
        self.assertEqual((seen["left"], seen["words"]), (["bin/pc/tool"], [programs.ALSO_PC]))

    def test_a_part_that_is_not_needed_stays_and_never_may_run(self):
        folder = self.bring_in(*self.package([], {"lib/fast.so": OLDER}, runnable=("lib/fast.so",)))
        self.assertEqual((folder / "vendor/decky/lib/fast.so").read_bytes(), OLDER)
        self.assertEqual(self.mode(folder, "lib/fast.so") & 0o111, 0)
        self.assertEqual(self.look({"lib/fast.so": OLDER})["words"], ["It is slower here."])

    def test_one_changed_byte_is_another_program(self):
        for known in (OLDER, INTEL):
            changed = known[:-1] + b"X"
            said = self.refused(*self.package([], {"bin/tool": changed}))
            self.assertEqual(said, programs.FOR_PC)

    def test_one_that_can_never_work_says_so(self):
        never = {**GOOD, "never": [{"files": GOOD["leave"][0]["files"], "words": "Cannot work"}]}
        self.known.write_text(json.dumps({**never, "leave": []}))
        self.assertEqual(self.refused(*self.package([], {"a.so": OLDER})), "Cannot work")

    def test_a_named_file_that_is_there_is_checked_and_not_fetched(self):
        named = names(("tool", TOOL, sha(SCRIPT)))
        folder = self.bring_in(*self.package([], {"package.json": named, "bin/tool": SCRIPT}))
        self.assertEqual(self.mode(folder, "bin/tool"), 0o755)
        folder.rename(self.base / "seen")
        said = self.refused(*self.package([], {"package.json": named, "bin/tool": SCRIPT + b"\n"}))
        self.assertEqual(said, programs.OTHER_FILE)

    def test_a_named_file_for_pcs_is_refused_though_it_is_the_right_one(self):
        named = names(("tool", TOOL, sha(elf(62))))
        said = self.refused(*self.package([], {"package.json": named, "bin/tool": elf(62)}))
        self.assertEqual(said, programs.FOR_PC)

    def test_a_damaged_list_of_files_is_refused(self):
        digest = sha(SCRIPT)
        for row in (
            ("tool", "http://tools.example.com/tool", digest),
            ("tool", "file://" + "/tool", digest),
            ("tool", "https://" + "name:word" + "@" + "tools.example.com/tool", digest),
            ("tool", "https://tools.example.com:8080/tool", digest),
            ("tool", "https://localhost/tool", digest),
            ("tool", TOOL, digest[:-1]),
            ("tool", TOOL, None),
            ("../tool", TOOL, digest),
            ("a/tool", TOOL, digest),
            ("..", TOOL, digest),
            ("tool\n", TOOL, digest),
        ):
            with self.subTest(row=row):
                said = self.refused(*self.package([], {"package.json": names(row)}))
                self.assertEqual(said, programs.BAD_LIST)
        twice = names(*[("tool", TOOL, digest)] * 2)
        self.assertEqual(
            self.refused(*self.package([], {"package.json": twice})), programs.BAD_LIST
        )

    def test_what_the_question_cannot_show_whole_is_refused_and_not_called_damaged(self):
        digest, far = sha(SCRIPT), "https://" + "a" * 49 + ".example.com/tool"
        for rows in (
            [("tool%d" % n, TOOL, digest) for n in range(programs.NAMED_MAX + 1)],
            [("t" * 41, TOOL, digest)],
            [("tool", far, digest)],
            [("a-longer-name-%d" % n, TOOL, digest) for n in range(3)],
        ):
            with self.subTest(rows=len(rows)):
                said = self.refused(*self.package([], {"package.json": names(*rows)}))
                self.assertEqual(said, programs.TOO_MUCH)
        # These are the ones that the browser test shows whole in the smallest window.
        usual = [(name, "https://github.com/tool", digest) for name in ("ffmpeg", "yt-dlp", "deno")]
        short = [("t%d" % n, "https://h%d.example.co/tool" % n, digest) for n in (1, 2, 3)]
        long = ("a" * 40, "https://" + "h" * 41 + ".example.com/tool", digest)
        for rows in (usual, short, [long]):
            data, print_ = self.package([], {"package.json": names(*rows)})
            self.assertTrue(importer.inspect_package(data, print_)["eligible"], rows)
        flatpak = names(("org.example.Platform.VulkanLayer.made_up_24.08.flatpak", TOOL, digest))
        said = self.refused(*self.package([], {"package.json": flatpak}))
        self.assertEqual(said, programs.NOT_PROGRAMS)

    def test_a_folder_and_a_program_of_one_name_do_not_go_together(self):
        named = names(("tool", TOOL, sha(SCRIPT)))
        for other in ("bin/tool/notes", "bin"):
            said = self.refused(*self.package([], {"package.json": named, other: "text"}))
            self.assertEqual(said, programs.BAD_LIST)

    def test_files_that_are_no_programs_for_this_headset_are_not_even_fetched(self):
        for name in ("game.exe", "part.dll", "all.tar.gz", "all.zip"):
            named = names((name, TOOL, sha(SCRIPT)))
            said = self.refused(*self.package([], {"package.json": named}))
            self.assertEqual(said, programs.NOT_PROGRAMS)

    def test_without_a_readable_list_nothing_for_pcs_comes_in(self):
        for text in ("", "{", "[]", '{"schema":2}', '{"schema":1}', " " * (programs.LIST_MAX + 1)):
            self.known.write_text(text)
            for one in (OLDER, INTEL):
                said = self.refused(*self.package([], {"bin/tool": one}))
                self.assertEqual(said, programs.FOR_PC)
        self.known.unlink()
        self.assertEqual(self.refused(*self.package([], {"bin/tool": INTEL})), programs.FOR_PC)

    def test_a_person_reads_what_comes_from_where_and_what_it_may_do(self):
        [said] = self.look({"bin/tool": INTEL})["words"]
        for part in (
            "tool 1.0",
            "It does nothing.",
            "its maker, tools.example.com (1 MB)",
            "never",
        ):
            self.assertIn(part, said)
        [said] = self.look({"package.json": names(("helper", TOOL, sha(SCRIPT)))})["words"]
        self.assertIn(
            "helper. Framey fetches it from tools.example.com (size not known, up to 100 MB) and",
            said,
        )


GAMES = "Made-up files for PC games."
PARTS = [
    ("part-%d.exe" % n, "https://games.example.com/%d" % n, sha(b"MZ part %d" % n))
    for n in range(14)
]


def for_games(*rows, words=GAMES):
    return {
        **GOOD,
        "for_games": [{"plugin": "Made up", "files": [row[2] for row in rows], "words": words}],
    }


class ForGames(Listed):
    """Files that a plugin puts into a PC game's folder. The headset itself never starts them."""

    def test_many_known_files_for_pc_games_come_in_together(self):
        self.known.write_text(json.dumps(for_games(*PARTS)))
        seen = self.look({"package.json": names(*PARTS)})
        self.assertEqual(
            (seen["why"], seen["words"]),
            (
                "",
                [
                    GAMES,
                    "Framey fetches 14 files for PC games from games.example.com and checks them.",
                ],
            ),
        )
        self.assertEqual(
            [(x["name"], x["host"], x["games"]) for x in seen["needs"][:1]],
            [("part-0.exe", "games.example.com", True)],
        )
        self.assertEqual(len(seen["needs"]), 14)

    def test_one_that_nobody_looked_at_keeps_them_all_out(self):
        self.known.write_text(json.dumps(for_games(*PARTS[1:])))
        self.assertEqual(self.look({"package.json": names(*PARTS)})["why"], programs.NOT_PROGRAMS)

    def test_from_two_places_they_cannot_be_said_in_one_line(self):
        rows = [*PARTS[1:], ("other.exe", "https://elsewhere.example.com/a", PARTS[0][2])]
        self.known.write_text(json.dumps(for_games(*rows)))
        self.assertEqual(self.look({"package.json": names(*rows)})["why"], programs.TOO_MUCH)


class WhileFetchingIsOff(Listed):
    fetching = False

    def test_what_would_be_fetched_is_refused_with_its_reason(self):
        for files in ({"bin/tool": INTEL}, {"package.json": names(("tool", TOOL, sha(ARM)))}):
            said = self.refused(*self.package([], files))
            self.assertEqual(said, programs.TURNED_OFF % ("tool 1.0", "tools.example.com"))

    async def test_nothing_is_asked_for_even_when_something_calls_fetch(self):
        need = {"name": "tool", "host": "tools.example.com", "url": TOOL, "path": "bin/tool"}
        get = mock.AsyncMock(side_effect=AssertionError("asked the network"))
        with self.assertRaises(programs.CatalogError):
            await programs.fetch(get, [need], self.base, package.Budget())
        get.assert_not_called()


class OurOwnList(unittest.TestCase):
    def test_what_helps_when_a_pc_game_no_longer_starts_is_said_before_the_install(self):
        """Both plugins are started by a game's launch options. Left there, Steam's check of the files does not help."""
        known = json.loads(programs.LIST.read_text())
        rows = [row for row in (*known["leave"], *known["for_games"]) if "PC game" in row["words"]]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIn("empty its launch options and let Steam check its files", row["words"])

    def test_every_entry_is_complete(self):
        value = json.loads(programs.LIST.read_text())
        self.assertLess(programs.LIST.stat().st_size, programs.LIST_MAX)
        for digest, row in value["programs"].items():
            self.assertRegex(digest, programs._SHA)
            self.assertRegex(row["url"], r"\Ahttps://[a-z.]+/[A-Za-z0-9./_-]+\Z")
            self.assertLess(row["size"], package.UNPACKED_MAX)
            self.assertEqual("archive" in row, "member" in row)
        listed = [row for kind in ("replace", "leave", "never") for row in value[kind]]
        files = [digest for row in listed for digest in row["files"]]
        self.assertEqual(len(files), len(set(files)))
        for row in value["replace"]:
            self.assertIn(row["with"], value["programs"])
            self.assertTrue(row["settings"].startswith("settings/") and ".." not in row["settings"])
        self.assertTrue(all(row["words"] for kind in ("leave", "never") for row in value[kind]))
        self.assertEqual(programs._reviewed()[1].keys(), set(files))


class Shop(ImportCase, Listed):
    """The whole way: the store's button, the download, the check, the swap, the start."""

    asyncSetUp, look_again = in_place.Update.asyncSetUp, in_place.Update.look_again

    def setUp(self):
        ImportCase.setUp(self)
        self.base = self.root
        Listed.setUp(self)
        self.answers = {ZIP: ARCHIVE, TOOL: SCRIPT}
        real, self.asked = self.catalog.archive_fetcher, []

        async def get(url, limit):
            if url not in self.answers:
                return await real(url, limit)
            self.asked.append(url)
            answer = self.answers[url]
            if isinstance(answer, BaseException):
                raise answer
            return answer

        self.catalog.archive_fetcher = get
        self.offer("1.0.0", {"bin/tool": INTEL})
        self.offer("2.0.0", {"bin/tool": INTEL, "README": "newer"})
        self.tool = self.destination() / "vendor/decky/bin/tool"

    def offer(self, version, extra):
        """The store's package of this version holds these files too."""
        if "package.json" in extra:
            about = {**json.loads(extra["package.json"]), "version": version}
            extra = {**extra, "package.json": json.dumps(about)}
        data = original_package(version, extra=extra)
        self.hashes[version] = digest = sha(data)
        row = next(row for row in self.feed[0]["versions"] if row["name"] == version)
        row["hash"] = digest
        self.archives[catalog.CDN + digest + ".zip"] = data

    async def bring(self, version="1.0.0", **more):
        """As the page does it: ask, show what the service names, and send the yes for exactly that."""
        request = {**await self.selection(version), **more}
        reply = await self.invoke(request)
        if "programs" in more or reply.get("code") != "programs_first":
            return reply
        shown = [need["sha256"] for need in reply["programs"]["needs"]]
        return await self.invoke({**request, "programs": shown})

    def leftovers(self):
        """Whatever lies about in Framey's folders beside the plugin itself."""
        found = [*self.host.PLUGINS.iterdir(), *self.host.HOME.rglob("*program*")]
        return [path for path in found if path != self.destination()]

    async def nothing_came(self, code):
        reply = await self.bring()
        self.assertEqual(reply.get("code"), code, reply)
        self.assertFalse(self.destination().exists())
        self.assertEqual(self.leftovers(), [])
        return reply["error"]


class Fetched(Shop):
    async def test_the_pc_program_gives_way_to_the_one_for_this_headset(self):
        self.assertEqual((await self.bring()).get("ok"), "decky-31")
        self.assertEqual(self.tool.read_bytes(), ARM)
        self.assertEqual(stat.S_IMODE(self.tool.stat().st_mode), 0o755)
        record = json.loads((self.destination() / "decky-provenance.json").read_text())
        self.assertEqual(record["original_files"]["bin/tool"], sha(ARM))
        self.assertEqual(
            record["programs"],
            [
                {
                    "path": "bin/tool",
                    "name": "tool 1.0",
                    "url": ZIP,
                    "sha256": sha(ARM),
                    "was": sha(INTEL),
                    "settings": SETTINGS,
                }
            ],
        )
        self.assertEqual(self.leftovers(), [])

    async def test_the_yes_to_its_programs_is_kept_for_the_next_version(self):
        def kept():
            return json.loads((self.destination() / ".catalog.json").read_text()).get("programs")

        self.assertEqual((await self.bring()).get("ok"), "decky-31")
        self.assertEqual(kept(), [sha(ARM)])
        reply = await self.bring("2.0.0", update=True, programs=[*kept(), "a" * 64])
        self.assertTrue(reply.get("updated"), reply)
        self.assertEqual(kept(), [sha(ARM)], "only what was fetched, not whatever the yes named")

    async def test_a_named_script_is_fetched_and_runs(self):
        self.offer("1.0.0", {"package.json": names(("tool", TOOL, sha(SCRIPT)))})
        self.assertEqual((await self.bring()).get("ok"), "decky-31")
        ran = subprocess.run([self.tool], capture_output=True, text=True, check=True)
        self.assertEqual(ran.stdout, "hello\n")

    async def test_files_for_pc_games_are_fetched_by_their_fingerprint_and_never_may_run(self):
        self.known.write_text(json.dumps(for_games(*PARTS)))
        self.offer("1.0.0", {"package.json": names(*PARTS)})
        self.answers.update({url: b"MZ part %d" % n for n, (_, url, _) in enumerate(PARTS)})
        self.assertTrue((await self.bring()).get("ok"))
        for n, (name, _, _) in enumerate(PARTS):
            file = self.destination() / "vendor/decky/bin" / name
            self.assertEqual(file.read_bytes(), b"MZ part %d" % n)
            self.assertEqual(stat.S_IMODE(file.stat().st_mode) & 0o111, 0)
        self.answers[PARTS[3][1]] = b"MZ something else"
        shutil.rmtree(self.destination())
        self.assertEqual((await self.bring()).get("code"), "bad_program")
        self.assertEqual(self.leftovers(), [])

    async def test_a_person_has_to_see_it_first(self):
        reply = await self.bring(programs=None)
        self.assertEqual(reply.get("code"), "programs_first", reply)
        self.assertIn("Brings a program: tool 1.0.", reply["programs"]["words"][0])
        self.assertEqual((self.asked, self.leftovers()), ([], []))

    async def test_a_yes_counts_only_for_the_programs_that_were_shown(self):
        rows = [("tool%d" % n, NEAR + str(n), sha(SCRIPT + b"%d" % n)) for n in range(3)]
        self.answers.update({NEAR + str(n): SCRIPT + b"%d" % n for n in range(3)})
        self.offer("1.0.0", {"package.json": names(*rows)})
        prints = [row[2] for row in rows]
        for shown in (None, True, "".join(prints), {}, [], prints[:2], [*prints[:2], None], ["a"]):
            with self.subTest(shown=shown):
                reply = await self.bring(programs=shown)
                self.assertEqual(reply.get("code"), "programs_first", reply)
                self.assertEqual([x["sha256"] for x in reply["programs"]["needs"]], prints)
                for n, words in enumerate(reply["programs"]["words"]):
                    self.assertIn("tool%d" % n, words)
                    self.assertIn("(size not known, up to 100 MB)", words)
                    self.assertTrue(words.endswith(programs.MAY))
        self.assertEqual((self.asked, self.leftovers()), ([], []))
        self.assertEqual((await self.bring(programs=prints)).get("ok"), "decky-31")
        self.assertEqual(len(self.asked), 3)

    async def test_programs_count_towards_the_size_of_their_plugin(self):
        big = [SCRIPT + b"#%d" % n + b"#" * 100_000 for n in range(2)]
        rows = [("tool%d" % n, TOOL + str(n), sha(data)) for n, data in enumerate(big)]
        self.answers.update({row[1]: data for row, data in zip(rows, big)})
        self.offer("1.0.0", {"package.json": names(*rows)})
        with mock.patch.object(package, "UNPACKED_MAX", 150_000):
            await self.nothing_came("bad_archive")
        self.assertEqual((await self.bring()).get("ok"), "decky-31")

    async def test_a_download_that_is_not_the_one_we_looked_at_leaves_nothing(self):
        other = packed(ARM[:-1] + b"X")
        for answer in (
            ARCHIVE[:-1] + b"X",
            ARCHIVE + b"X",
            ARCHIVE[:-1],
            other + bytes(max(0, len(ARCHIVE) - len(other))),
            b"",
        ):
            self.answers[ZIP] = answer
            self.assertIn("not the tool 1.0", await self.nothing_came("bad_program"))

    async def test_the_archive_has_to_hold_the_program_we_looked_at(self):
        for inside in (
            packed(ARM[:-1] + b"X"),
            packed(ARM + b"X"),
            packed(ARM, "other"),
            b"no zip",
        ):
            listed = json.loads(json.dumps(GOOD))
            row = listed["programs"][sha(ARM)]
            row["bytes"], row["archive"] = len(inside), sha(inside)
            self.known.write_text(json.dumps(listed))
            self.answers[ZIP] = inside
            await self.nothing_came("bad_program")

    async def test_the_right_fingerprint_of_something_else_is_not_enough(self):
        for other in (b"just text", elf(62), b"#!/tmp/own\n", b"PK\x03\x04"):
            self.offer("1.0.0", {"package.json": names(("tool", TOOL, sha(other)))})
            self.answers[TOOL] = other
            self.look_again()
            await self.nothing_came("bad_program")

    async def test_no_answer_and_a_full_disk_leave_nothing_and_say_so(self):
        self.answers[ZIP] = fy_net.NetError("network", "made-up inner words")
        said = await self.nothing_came("program_missing")
        self.assertIn("tools.example.com", said)
        self.assertNotIn("inner", said)
        self.answers[ZIP] = ARCHIVE
        full = OSError(errno.ENOSPC, "No space left on device")
        with mock.patch.object(programs, "_write", side_effect=full):
            await self.nothing_came("storage_full")

    async def test_a_stop_during_the_download_leaves_nothing(self):
        started, never = asyncio.Event(), asyncio.Event()
        real = self.catalog.archive_fetcher

        async def slow(url, limit):
            if url != ZIP:
                return await real(url, limit)
            started.set()
            await never.wait()

        self.catalog.archive_fetcher = slow
        task = asyncio.ensure_future(self.bring())
        await asyncio.wait_for(started.wait(), 10)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await self.until(lambda: not self.leftovers())
        self.assertFalse(self.destination().exists())

    async def until(self, true):
        for _ in range(200):
            if true():
                return
            await asyncio.sleep(0.02)
        self.fail("it did not happen")

    async def test_update_going_back_and_renewal_take_the_program_along(self):
        await self.bring()
        self.assertEqual((await self.bring("2.0.0", update=True)).get("ok"), "decky-31")
        self.assertEqual(self.tool.read_bytes(), ARM)
        self.assertEqual((self.old / "vendor/decky/bin/tool").read_bytes(), ARM)
        manifest = self.destination() / "plugin.json"
        value = json.loads(manifest.read_text())
        value["decky_compat"]["made_by"] = "0" * 64
        manifest.write_text(json.dumps(value))
        before = json.loads((self.destination() / "decky-provenance.json").read_text())
        with mock.patch.object(renewal.wrapper, "made_by", return_value="1" * 64):
            self.assertEqual(renewal.renew(self.destination()), "renewed")
        after = json.loads((self.destination() / "decky-provenance.json").read_text())
        self.assertEqual(after["programs"], before["programs"])
        self.assertEqual(after["original_files"], before["original_files"])
        self.tool.write_bytes(INTEL)
        value["decky_compat"]["made_by"] = "2" * 64
        manifest.write_text(json.dumps(value))
        with mock.patch.object(renewal.wrapper, "made_by", return_value="1" * 64):
            self.assertEqual(renewal.renew(self.destination()), "changed")

    async def test_an_update_whose_program_does_not_come_changes_nothing(self):
        await self.bring()
        self.answers[ZIP] = ARCHIVE[:-1]
        reply = await self.bring("2.0.0", update=True)
        self.assertEqual(reply.get("code"), "bad_program", reply)
        self.assertEqual(self.tool.read_bytes(), ARM)
        self.assertFalse((self.destination() / "vendor/decky/README").exists())

    async def test_a_damaged_record_does_not_stop_the_plugin_and_lets_nothing_into_the_log(self):
        named = names(("tool", TOOL, sha(SCRIPT)))
        self.offer("1.0.0", {"package.json": named, "main.py": "class Plugin:\n    pass\n"})
        await self.bring()
        path = self.destination() / "decky-provenance.json"
        good = json.loads(path.read_text())
        for bad in (
            None,
            5,
            ["x"],
            [{"env": None}],
            [{"env": {"A": 1}}],
            {"a": 1},
            [{"fails": {}}],
        ):
            path.write_text(json.dumps({**good, "programs": bad}))
            places = [self.root / name for name in ("set", "data", "logs")]
            backend, output = decky_backend.DeckyBackend(self.tool.parents[1], *places), os.fstat(1)
            with self.subTest(bad=bad), self.assertLogs("framey.decky", "ERROR") as heard:
                await backend.start()
                self.assertEqual(os.fstat(1).st_rdev, os.stat(os.devnull).st_rdev)
                await backend.stop()
                self.assertEqual(os.fstat(1), output)
                self.assertIn("damaged", heard.output[0])

    async def test_a_power_cut_at_any_moment_leaves_all_of_it_or_nothing(self):
        whole, folders = self.root / "whole", (self.host.ROOT, self.host.HOME)
        for folder in folders:
            shutil.copytree(folder, whole / folder.name)
        for allowed in range(200):
            for folder in folders:
                shutil.rmtree(folder)
                shutil.copytree(whole / folder.name, folder)
            self.look_again()
            request = {**await self.selection("1.0.0"), "programs": [sha(ARM)]}
            power = in_place.Cut(allowed, FRAMEY)
            self.host.on_reload = lambda pid: None
            with power:
                await self.invoke(request)
            if not power.out:
                break
            FRAMEY.recover_plugins()
            with self.subTest(cut_after=allowed, last=power.done[-1:]):
                if (self.destination() / "plugin.json").exists():
                    self.assertEqual(self.tool.read_bytes(), ARM)
                    self.assertEqual(stat.S_IMODE(self.tool.stat().st_mode), 0o755)
                self.assertEqual([p for p in self.leftovers() if p.name[0] != "."], [])
        self.assertFalse(power.out, "every place for a cut was tried")
        self.assertGreater(allowed, 5)


class WhileItRuns(Shop):
    async def test_a_program_keeps_to_its_memory_and_what_it_prints_is_in_no_log(self):
        """rclone prints the login of somebody's cloud when it has made one."""
        says = b'#!/usr/bin/env python3\nimport os\nprint("made-up login", flush=True)\n'
        says += b'open(os.environ["DECKY_PLUGIN_RUNTIME_DIR"] + "/ran", "w").write(os.environ["LIMIT"])\n'
        says += b"raise SystemExit(3)\n"
        listed = {**GOOD["programs"][sha(ARM)], "env": {"LIMIT": "small"}, "quiet": True}
        listed["fails"] = {"3": "A folder was not found"}
        for key in ("archive", "member"):
            listed.pop(key)
        listed.update(url=TOOL, size=len(says), bytes=len(says))
        self.known.write_text(json.dumps({**GOOD, "programs": {sha(says): listed}}))
        self.answers[TOOL] = says
        helper = (
            "import asyncio, decky\nclass Plugin:\n    async def run(self):\n"
            "        p = await asyncio.create_subprocess_exec(decky.DECKY_PLUGIN_DIR + '/bin/tool')\n"
            "        return await p.wait()\n"
        )
        self.offer("1.0.0", {"package.json": names(("tool", TOOL, sha(says))), "main.py": helper})
        self.assertEqual((await self.bring()).get("ok"), "decky-31")
        places = [self.root / name for name in ("set", "data", "logs")]
        backend = decky_backend.DeckyBackend(self.tool.parents[1], *places)
        printed, before = self.root / "printed", os.dup(1)
        with printed.open("wb") as stream:
            os.dup2(stream.fileno(), 1)
        try:
            await backend.start()
            with self.assertLogs("framey.decky", "ERROR") as heard:
                self.assertEqual(await backend.call("run", []), 3)
            await backend.stop()
            os.write(1, b"heard again")
        finally:
            os.dup2(before, 1)
            os.close(before)
        self.assertEqual((places[1] / "ran").read_text(), "small")
        self.assertEqual(printed.read_bytes(), b"heard again")
        self.assertNotIn("LIMIT", os.environ)
        self.assertRegex(
            heard.output[0], r"tool 1.0 did not finish. A folder was not found .code 3"
        )
        self.assertNotIn("made-up login", "".join(heard.output))
        for path in places[2].rglob("*"):
            self.assertNotIn(b"made-up login", path.read_bytes() if path.is_file() else b"")

    async def test_a_program_that_fails_is_explained_before_its_plugin_learns_of_it(self):
        """Started by asyncio, by subprocess, and through the plugin's own script, as Cloud Save does."""
        program = {"path": "bin/tool", "name": "tool 1.0", "fails": {"3": "A folder was not found"}}
        root, said = self.base / "vendor", []
        (root / "bin").mkdir(parents=True)
        for name, text in (("tool", 'exit "$1"'), ("launch", 'exec "${0%/*}/tool" "$1"')):
            (root / "bin" / name).write_text("#!/bin/sh\n" + text + "\n")
            (root / "bin" / name).chmod(0o755)
        log = types.SimpleNamespace(error=lambda words, *rest: said.append(words % rest))
        usual = subprocess.Popen
        end = program_ends.watch(root, [{**program, "started_by": ["bin/launch"]}], log)
        try:
            for name in ("tool", "launch"):
                started = await asyncio.create_subprocess_exec(root / "bin" / name, "3")
                self.assertEqual((await started.wait(), len(said)), (3, 1))
                self.assertEqual(subprocess.run([str(root / "bin" / name), "3"]).returncode, 3)
                right = "tool 1.0 did not finish. A folder was not found (code 3)."
                self.assertEqual(said, [right, right])
                said.clear()
            for code, words in (("9", program_ends.UNKNOWN), ("137", program_ends.STOPPED)):
                subprocess.run([root / "bin/tool", code])
                self.assertIn(words, said.pop())
            for quiet in (
                [root / "bin/tool", "0"],
                [root / "bin/tool", "130"],
                ["/bin/sh", "-c", "exit 3"],
            ):
                subprocess.run(quiet)
            subprocess.run("exit 3", shell=True)
            with self.assertRaises(FileNotFoundError):
                subprocess.run([root / "bin/none"])
            self.assertEqual(said, [])
        finally:
            end()
        self.assertIs(subprocess.Popen, usual)

    def test_our_own_list_explains_what_rclone_does_when_it_fails(self):
        value = json.loads((HERE.parent / "decky_runtime/programs.json").read_text())
        [rclone] = [row for row in value["programs"].values() if row["name"].startswith("rclone")]
        self.assertTrue(rclone["quiet"])
        self.assertTrue(rclone["env"]["GOMEMLIMIT"])
        for code in range(1, 8):
            self.assertNotIn(program_ends.UNKNOWN, program_ends.why(rclone["fails"], code))
        [row] = [row for row in value["replace"] if "Cloud Save" in row["plugin"]]
        self.assertEqual(row["started_by"], ["bin/rcloneLauncher"])


class TheSettings(Shop):
    """A program may look for the plugin's settings where a Steam Deck has them."""

    async def test_the_link_leads_to_this_plugins_own_settings_and_copies_none(self):
        (self.config / "login.conf").write_text("made-up login")
        await self.bring()
        link = self.destination() / SETTINGS
        self.assertTrue(link.is_symlink())
        self.assertEqual(Path(os.readlink(link)), self.config)
        self.assertEqual(self.config, fy_store.dirs("decky-31", home=self.host.HOME).config)
        self.assertEqual((link / "login.conf").read_text(), "made-up login")
        found = [path for path in self.host.PLUGINS.rglob("login.conf") if path.is_file()]
        self.assertEqual(found, [])  # rglob does not go through links, so none was copied.
        await self.bring("2.0.0", update=True)
        self.assertTrue(link.is_symlink())
        self.assertTrue((self.old / SETTINGS).is_symlink())
        FRAMEY.rmtree(self.destination())
        self.assertEqual((self.config / "login.conf").read_text(), "made-up login")

    async def test_no_record_holds_anything_of_the_settings(self):
        (self.config / "login.conf").write_text("made-up login")
        await self.bring()
        for path in self.destination().glob("*.json"):
            self.assertNotIn("made-up login", path.read_text())
            self.assertNotIn(str(self.host.HOME), path.read_text())


if __name__ == "__main__":
    unittest.main()
