"""The Log page's side of the service: the end of each log, in whole parts, without private things. All values are made up."""

import json
import os
import pathlib
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures" / "j")]

import unittest

import fy_logs
import jharness as H

STAMP = "2026-12-30T13:02:11Z"
TROUBLE = """Traceback (most recent call last):
  File "HOME/framey/plugins/clock/backend.py", line 3, in call
    return 1 / 0
ZeroDivisionError: division by zero

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "backend.py", line 9, in call
    raise OSError("no lamp")
OSError: no lamp
"""


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.loader.plugin("clock", {"name": "Night Clock", "version": "1.2.0"})
        self.logs = self.fy.dirs("clock").logs
        self.logs.mkdir(parents=True)

    def write(self, name, text):
        (self.logs / name).write_text(text)

    async def read(self, pid="clock"):
        return await self.loader.core("log_read", {"id": pid})

    async def parts(self):
        return {part["kind"]: part for part in (await self.read())["parts"]}

    def lines(self, part):
        return [line for entry in part["entries"] for line in entry["lines"]]


class ListTests(Case):
    async def test_framey_comes_first_and_each_plugin_says_when_it_last_wrote(self):
        self.loader.plugin("lamp", {"name": "Desk Lamp"})
        self.write("plugin.log", "one\n")
        os.utime(self.logs / "plugin.log", (1000, 1000))
        logs = (await self.loader.core("log_list"))["logs"]
        self.assertEqual([(x["id"], x["name"]) for x in logs][0], ("", "Framey"))
        rest = {x["id"]: x for x in logs[1:]}
        self.assertEqual((rest["clock"]["at"], rest["lamp"]["at"]), (1000, None))

    async def test_the_one_with_a_mistake_stands_above_the_others(self):
        self.loader.plugin("a-lamp", {"name": "A Lamp"})
        self.loader.plugin("zebra", {"name": "Zebra"})
        await self.loader.core("fail", {"id": "zebra", "what": "render", "msg": "made up"})
        logs = (await self.loader.core("log_list"))["logs"]
        self.assertEqual([x["id"] for x in logs][:2], ["", "zebra"])
        self.assertTrue(logs[1]["failed"])

    async def test_the_page_comes_only_when_it_is_asked_for(self):
        sent = []

        async def send_part(file):
            sent.append(file)

        self.fy.send_part = send_part
        await self.loader.core("log_list")
        self.assertEqual(sent, [])
        await self.loader.core("log_list", {"page": True})
        self.assertEqual(sent, ["fy-home-logs.js"])
        self.assertNotIn("fy-home-logs.js", self.fy.wanted_parts())

    async def test_no_plugin_may_read_logs(self):
        self.assertFalse({"log_list", "log_read"} & set(self.fy.use("fy_access").SCOPED))


class ReadTests(Case):
    async def test_a_line_has_its_time_and_says_whether_it_is_a_mistake(self):
        self.write(
            "plugin.log",
            f"{STAMP} INFO started without error\n{STAMP} WARNING slow\n{STAMP} ERROR no lamp\n"
            "[2026-12-30 13:02:11,123][ERROR]: from a Decky plugin\nplain words\nit failed\n",
        )
        entries = (await self.parts())["log"]["entries"]
        self.assertEqual([x["tone"] for x in entries], ["", "ask", "bad", "bad", "", "bad"])
        self.assertEqual(entries[0]["at"], 1798635731)
        self.assertEqual(entries[2]["lines"], ["ERROR no lamp"])
        self.assertEqual(entries[3]["at"], int(time.mktime((2026, 12, 30, 13, 2, 11, 0, 0, -1))))
        self.assertIsNone(entries[4]["at"])

    async def test_an_error_stays_in_one_piece(self):
        home = str(self.loader.home)
        self.write("worker.err", "before\n" + TROUBLE.replace("HOME", home) + "after\n")
        entries = (await self.parts())["errors"]["entries"]
        self.assertEqual([len(x["lines"]) for x in entries], [1, 9, 1])
        self.assertEqual(entries[1]["tone"], "bad")
        self.assertEqual(
            entries[1]["lines"][1],
            '  File "~/framey/plugins/clock/backend.py", line 3, in call',
        )
        self.assertEqual(entries[1]["lines"][-1], "OSError: no lamp")

    async def test_an_error_that_was_written_as_one_line_is_unfolded(self):
        self.write("plugin.log", f"{STAMP} ERROR it broke\\n" + TROUBLE.replace("\n", "\\n") + "\n")
        (entry,) = (await self.parts())["log"]["entries"]
        self.assertEqual(entry["lines"][0], "ERROR it broke")
        self.assertEqual(entry["lines"][-1], "OSError: no lamp")

    async def test_the_file_written_last_comes_first(self):
        self.write("plugin.log", "one\n")
        self.write("worker.err", "two\n")
        os.utime(self.logs / "plugin.log", (1000, 1000))
        self.assertEqual([x["kind"] for x in (await self.read())["parts"]], ["errors", "log"])
        os.utime(self.logs / "worker.err", (500, 500))
        self.assertEqual([x["kind"] for x in (await self.read())["parts"]], ["log", "errors"])

    async def test_private_things_are_gone(self):
        home = str(self.loader.home)
        key = "sk" + "-q1w2e3r4t5y6u7i8o9p0"
        dashes = "-" * 5
        private = (
            f"open {home}/notes.txt",
            "GET http://192.0.2.44/x?token=q1w2e3",
            "GET http://sams-pc:8123/x",
            "mail sam@example.com",
            "account id 1234567",
            "sent " + key,
            dashes + "BEGIN PRIVATE KEY" + dashes,
            "q1w2",
            dashes + "END PRIVATE KEY" + dashes,
        )
        self.write("plugin.log", "\n".join(private) + "\n")
        self.write("worker.err", "\n".join(private) + "\n")
        said = json.dumps(await self.read())
        for word in (home, "192.0.2", "q1w2", "sams-pc", "sam@", "1234567"):
            self.assertNotIn(word, said, word)
        self.assertIn("~/notes.txt", said)

    async def test_only_the_end_of_a_large_log_is_read(self):
        self.write("plugin.log", "".join("line %06d\n" % n for n in range(200_000)))
        started = time.process_time()
        lines = self.lines((await self.parts())["log"])
        self.assertLess(time.process_time() - started, 1)
        self.assertEqual(lines[-1], "line 199999")
        self.assertLessEqual(len(lines), fy_logs.LINES)
        self.assertRegex(lines[0], r"\Aline \d{6}\Z")

    async def test_a_coloured_mistake_is_a_line_of_its_own_and_stands_out(self):
        plain, orange, red = ("\x1b[%sm" % code for code in ("0", "33", "1;31"))
        self.write(
            "worker.err",
            f"INFO start\n{orange}WARNING{plain} slow\n{red}ERROR no lamp{plain}\n"
            f"{red}{STAMP} ERROR at 192.0.2.44{plain}\n",
        )
        entries = (await self.parts())["errors"]["entries"]
        self.assertEqual([x["tone"] for x in entries], ["", "ask", "bad", "bad"])
        self.assertEqual(entries[1]["lines"], ["WARNING slow"])
        self.assertEqual(entries[3]["at"], 1798635731)
        self.assertNotIn("192.0.2.44", json.dumps(entries))

    async def test_lines_logged_at_once_hide_no_address_and_no_key(self):
        key = "sk" + "-" + "a1" * 12  # In pieces: made up, but it looks real.
        self.write(
            "plugin.log",
            f"{STAMP} first\\n192.0.2.44 is silent\\r\\n{key}\n"
            f"{STAMP} C:\\Users\\nina\\notes.txt was read\n",
        )
        entries = (await self.parts())["log"]["entries"]
        shown = json.dumps(entries)
        for private in ("192.0.2.44", key, "nina"):
            self.assertNotIn(private, shown)
        self.assertEqual([x["lines"][0].split()[0] for x in entries][0], "first")
        self.assertIn("notes.txt was read", shown)

    async def test_a_secret_below_its_name_stays_hidden(self):
        secret = "zebra" + "77hill"
        for text, left in (
            (f"{STAMP} password:\\n{secret}\\nlamp on\n", "lamp on"),
            (f"password:\n\n{secret}\nlamp on\n", "lamp on"),
            (f'{STAMP} {{\\n "token": {{\\n  "value": "{secret}"\\n }},\\n "lamp": 1\\n}}\n', '"lamp": 1'),
            (f'{{\n "password": [\n  "{secret}",\n  "{secret}"\n ],\n "lamp": 1\n}}\n', '"lamp": 1'),
        ):
            with self.subTest(text[:40]):
                self.write("plugin.log", text)
                shown = [
                    line for x in (await self.parts())["log"]["entries"] for line in x["lines"]
                ]
                self.assertNotIn(secret, "\n".join(shown))
                self.assertIn("<hidden>", "\n".join(shown))
                self.assertIn(left, "\n".join(shown))

    async def test_what_only_mentions_such_a_name_hides_nothing_after_it(self):
        ordinary = ["The token is fine", "password: ok, 3 tries", "cookies eaten: 4", "next line"]
        self.write("plugin.log", "\n".join(ordinary) + "\n")
        shown = [line for x in (await self.parts())["log"]["entries"] for line in x["lines"]]
        self.assertEqual(shown[2:], ordinary[2:])

    async def test_a_line_too_long_to_show_is_not_lost_without_a_word(self):
        long = '{"a":1,' + '"b":2,' * 20_000 + "}"
        for text, left in (
            (long, ["[rest left out]"]),
            (long + "\n", ["[rest left out]"]),
            ("word " + long + " the end\n", ["the end"]),
            ("ERROR " + long[:30_000] + "\nnext\n", ["ERROR [rest left out]", "next"]),
        ):
            with self.subTest(end=text[-10:]):
                self.write("plugin.log", text)
                self.assertEqual(self.lines((await self.parts())["log"]), left)

    async def test_a_folder_with_the_name_of_a_log_leaves_nothing_open(self):
        (self.logs / "plugin.log").mkdir()
        self.write("worker.err", "one\n")
        (self.logs / "worker.err.1").mkdir()
        await self.read()
        before = len(os.listdir("/proc/self/fd"))
        for _ in range(3):
            parts = await self.parts()
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)
        self.assertEqual(
            (parts["log"]["code"], self.lines(parts["errors"])), ("unreadable", ["one"])
        )

    async def test_a_log_folder_that_is_a_link_is_not_followed(self):
        other = self.loader.home / "other"
        other.mkdir()
        (other / "plugin.log").write_text("words of somebody else\n")
        self.logs.rmdir()
        self.logs.symlink_to(other)
        parts = await self.parts()
        self.assertNotIn("somebody else", json.dumps(parts))
        self.assertEqual(parts["log"]["code"], "unreadable")

    async def test_no_log_can_hold_framey_up(self):
        """The slowest lines that were found, as many as are read."""
        cleaned_in, clean = set(), fy_logs.readable

        def readable(*args):
            cleaned_in.add(threading.current_thread())
            return clean(*args)

        self.addCleanup(setattr, fy_logs, "readable", clean)
        fy_logs.readable = readable
        rows = json.dumps({"MESSAGE": "%s", "__REALTIME_TIMESTAMP": "1000000000"})
        for unit in ("http://a@", "sk-", "&a=", "/home" + "/a"):
            line = (unit * 2000)[:1980] + "!"
            for name in fy_logs.FILES.values():
                self.write(name, (line + "\n") * 60)

            async def journal(host, line=line):
                return "\n".join([rows % line] * fy_logs.LINES).encode()

            self.addCleanup(setattr, fy_logs, "_journal", fy_logs._journal)
            fy_logs._journal = journal
            for pid in ("clock", ""):
                with self.subTest(unit=unit, pid=pid):
                    started = time.process_time()
                    reply = await self.read(pid)
                    self.assertLess(time.process_time() - started, 0.3)
                    self.assertTrue(self.lines(reply["parts"][0]))
        self.assertNotIn(threading.main_thread(), cleaned_in)

    async def test_a_log_that_was_just_put_aside_is_still_there(self):
        self.write("plugin.log.1", "older\n")
        self.write("plugin.log", "newer\n")
        self.assertEqual(self.lines((await self.parts())["log"]), ["older", "newer"])

    async def test_what_is_no_ordinary_file_is_not_read_and_that_is_said(self):
        secret = self.loader.home / "secret.txt"
        secret.write_text("made-up secret")
        (self.logs / "plugin.log").symlink_to(secret)
        os.mkfifo(self.logs / "worker.err")
        parts = await self.parts()
        self.assertEqual(
            {k: x["code"] for k, x in parts.items()}, dict.fromkeys(("log", "errors"), "unreadable")
        )
        self.assertNotIn("made-up secret", json.dumps(parts))

    async def test_a_log_nobody_may_read_is_said(self):
        self.write("plugin.log", "one\n")
        (self.logs / "plugin.log").chmod(0)
        if os.access(self.logs / "plugin.log", os.R_OK):
            self.skipTest("the administrator may read everything")
        self.assertEqual((await self.parts())["log"]["code"], "unreadable")

    async def test_why_it_stopped_comes_first_because_its_files_may_not_say_it(self):
        self.write("plugin.log", f"{STAMP} INFO one\n")
        why = {"id": "clock", "what": "render", "msg": "TypeError: x is null at 192.0.2.44"}
        await self.loader.core("fail", why)
        first, second = (await self.read())["parts"]
        self.assertEqual((first["kind"], second["kind"]), ("stopped", "log"))
        self.assertEqual(first["entries"][0]["tone"], "bad")
        self.assertIn("TypeError: x is null", first["entries"][0]["lines"][0])
        self.assertNotIn("192.0.2.44", first["entries"][0]["lines"][0])

    async def test_nothing_written_and_no_such_plugin(self):
        self.assertEqual((await self.read())["parts"], [])
        self.write("plugin.log", "\n \n")
        self.assertEqual((await self.read())["parts"], [])
        for wrong in ("gone", "../clock", 5):
            self.assertEqual((await self.read(wrong))["code"], "gone", wrong)

    async def test_it_says_what_it_belongs_to(self):
        about = (await self.read())["about"]
        self.assertIn("Night Clock 1.2.0", about)
        self.assertIn("Framey " + self.fy.VERSION, about)

    async def test_the_reader_of_ones_own_plugin_follows_no_link_either(self):
        folder = self.loader.plugins / "TEST" / "my-lamp"
        folder.mkdir(parents=True)
        logs = self.fy.dirs("test-my-lamp").logs
        logs.mkdir(parents=True)
        secret = self.loader.home / "secret.txt"
        secret.write_text("made-up secret")
        (logs / "plugin.log").symlink_to(secret)
        (logs / "worker.err").write_text("x" * 9000 + "\nmy mistake\n")
        said = (await self.loader.core("own_log", "my-lamp"))["text"]
        self.assertIn("my mistake", said)
        self.assertNotIn("made-up secret", said)


class FrameyTests(Case):
    """SteamOS keeps Framey's own log. A script stands in for its program."""

    def journal(self, does):
        system = self.loader.base / "steamos"
        program = system / fy_logs.JOURNAL.lstrip("/")
        program.parent.mkdir(parents=True, exist_ok=True)
        program.write_text("#!/bin/sh\n" + does + "\n")
        program.chmod(0o755)
        self.fy.SYSTEM = system

    def rows(self, *messages):
        path = self.loader.base / "rows"
        rows = [
            json.dumps({"MESSAGE": message, "__REALTIME_TIMESTAMP": str(1000_000_000 + n)})
            for n, message in enumerate(messages)
        ]
        path.write_text("\n".join(rows) + "\nnot json\n[]\n")
        self.journal("cat %s; echo $@ > %s.asked" % (path, path))
        return path

    async def test_it_is_read_with_its_times(self):
        path = self.rows(
            "Started Framey",
            "clock unavailable: made up",
            list(b"by\xc3\xbcte"),
            None,
            "at 192.0.2.44",
        )
        reply = await self.read("")
        (part,) = reply["parts"]
        self.assertEqual(
            self.lines(part)[:3], ["Started Framey", "clock unavailable: made up", "by\u00fcte"]
        )
        self.assertEqual([x["tone"] for x in part["entries"]][:2], ["", "bad"])
        self.assertEqual(part["entries"][0]["at"], 1000)
        self.assertNotIn("192.0.2.44", json.dumps(reply))
        self.assertFalse(reply["short"])
        asked = pathlib.Path(str(path) + ".asked").read_text()
        self.assertIn("--user -u framey.service", asked)
        self.assertIn("-n %d" % fy_logs.LINES, asked)

    async def test_a_key_is_hidden_although_each_of_its_lines_is_a_message_of_its_own(self):
        dashes, body = "-" * 5, "q1w2e3r4" * 8
        begin, close = (dashes + word + " PRIVATE KEY" + dashes for word in ("BEGIN", "END"))
        self.rows(body, "short", begin, body, "q1w2", close, "after")
        (part,) = (await self.read(""))["parts"]
        self.assertNotIn("q1w2", json.dumps(part))
        self.assertEqual([self.lines(part)[n] for n in (0, -1)], ["short", "after"])
        # A key that never ends does not hide all that comes later.
        self.rows(begin, *["line %d" % n for n in range(300)])
        (part,) = (await self.read(""))["parts"]
        self.assertEqual(self.lines(part)[-1], "line 299")

    async def test_without_steamos_the_lines_in_memory_are_shown_and_that_is_said(self):
        self.fy.TAIL.append("made-up line")
        for does in (None, "exit 1", "echo nothing", "exec sleep 30"):
            with self.subTest(does=does):
                fy_logs.ASKING = 0.3
                self.fy.SYSTEM = None
                if does:
                    self.journal(does)
                reply = await self.read("")
                self.assertTrue(reply["short"])
                self.assertEqual(self.lines(reply["parts"][0]), ["made-up line"])


if __name__ == "__main__":
    unittest.main()
