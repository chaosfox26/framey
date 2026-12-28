"""Errors say what happened and what to do; the technical part is kept separately."""

import errno
import http.client
import sys
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from updates_fixture import InstallBase, http_error

import fy_pkg
import fy_update_words as words

JARGON = ("Errno", "Error", "errno", "HTTP", "None", "/srv", "urlopen", "Traceback", "CRC")


class ExplainTests(unittest.TestCase):
    def cases(self):
        return {
            "rate limit": (http_error(429), "an hour"),
            "rate limit as 403": (http_error(403, "0"), "an hour"),
            "refused": (http_error(403), "refused"),
            "missing": (http_error(404), "private"),
            "GitHub down": (http_error(503), "later"),
            "no connection": (urllib.error.URLError(OSError(errno.ENETUNREACH, "Network is unreachable")), "internet"),
            "too slow": (TimeoutError("timed out"), "connection"),
            "connection dropped": (ConnectionResetError(errno.ECONNRESET, "Connection reset by peer"), "connection dropped"),
            "cut short": (http.client.IncompleteRead(b"half"), "connection dropped"),
            "full disk": (OSError(errno.ENOSPC, "No space left on device", "/srv/example/framey/plugins/x"), "Free some space"),
            "read only": (OSError(errno.EROFS, "Read-only file system"), "not allowed"),
            "damaged": (zipfile.BadZipFile("Bad CRC-32 for file 'main.js'"), "again"),
            "unsafe package": (fy_pkg.PkgError("archive has an unsafe path", "unsafe_path"), "refused"),
            "unexpected": (KeyError("x"), "report"),
        }

    def test_every_message_says_what_to_do_without_jargon(self):
        for name, (error, wanted) in self.cases().items():
            with self.subTest(name):
                said, detail = words.explain(error)
                self.assertIn(wanted, said)
                self.assertFalse([w for w in JARGON if w in said], said)
                self.assertTrue(said[0].isupper() and said.endswith("."), said)
                self.assertTrue(detail)
                self.assertLessEqual(len(said), 300)

    def test_the_detail_keeps_the_cause_but_never_a_folder_path(self):
        detail = words.explain(OSError(errno.ENOSPC, "No space left on device", "/srv/example/framey/x"))[1]
        self.assertIn("ENOSPC", detail)
        self.assertNotIn("/srv", detail)
        detail = words.explain(ValueError("cannot open /srv/example/framey/plugins/x now"))[1]
        self.assertNotIn("example", detail)
        self.assertIn("ValueError", detail)

    def test_package_verdicts_are_explained_and_coded_ones_kept(self):
        self.assertIn("larger than", words.package_problem("zip over 5 MB").message)
        self.assertIn("not a Framey plugin", words.package_problem("no plugin.json").message)
        self.assertEqual(words.package_problem("not a zip").detail, "not a zip")
        port = words.package_problem("This is a Decky plugin.", "unsupported_format")
        self.assertEqual((port.code, port.message), ("unsupported_format", "This is a Decky plugin."))

    def test_a_ready_made_message_passes_through(self):
        self.assertEqual(words.explain(words.UpdateError("frozen", "It is frozen."))[0], "It is frozen.")


class ReplyTests(InstallBase):
    async def test_a_full_disk_is_explained_and_says_nothing_was_changed(self):
        full = OSError(errno.ENOSPC, "No space left on device", str(self.host.PLUGINS / ".stage-demo/main.js"))
        with mock.patch.object(self.host, "unpack", lambda *_: mock.Mock(side_effect=full)):
            r = await self.up.update("demo")
        self.assertIn("storage is full", r["error"])
        self.assertIn("still have the version you had", r["error"])
        self.assertIn("ENOSPC", r["detail"])
        self.assertNotIn(self.tmp, r["detail"])
        self.assertEqual((r["stage"], self.host.events[-1]["error"]), ("unpack", r["error"]))
        self.assertTrue(any("ENOSPC" in str(x) for x in self.host.logs))

    async def test_a_version_that_does_not_start_is_explained(self):
        async def broken(pid):
            return "ImportError: no module named x"

        self.host.backend_check = broken
        r = await self.up.update("demo")
        self.assertEqual(r["error"], "The new version could not start, so the previous version was restored.")
        self.assertIn("ImportError", r["detail"])
        self.assertEqual(self.plugin_version(), "1.2.0")

    async def test_a_failed_check_of_framey_itself_carries_a_code(self):
        self.host.api["chaosfox26/framey/releases/latest"] = http_error(429)
        self.assertEqual((await self.up.loader_candidate())["code"], "rate_limit")


if __name__ == "__main__":
    unittest.main()
