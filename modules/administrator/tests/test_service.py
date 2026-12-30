"""A plugin's own service: what is put where, and that exactly this goes again. No systemd, and a made-up disk."""

import io
import pwd
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2])]
import service
import units
from asked import Refused

ENTRY = {
    "service": "root/clock.service",
    "words": {"@CONFIG@": "~/.config/clock.json"},
    "does": {"en": "It sets the clock."},
}
UNIT = "ExecStart=/usr/bin/python3 /var/lib/clock/clock.py --config @CONFIG@\n"
ACCOUNT = pwd.getpwuid(os.getuid())


class Systemd(units.Units):
    """Real unit files in a made-up folder. It notes what it is asked, and answers what the test wants."""

    said = {
        "ActiveState": "active",
        "NRestarts": "0",
        "Result": "success",
        "RuntimeDirectory": "clock",
    }

    def ask(self, *words):
        self.asked = [*getattr(self, "asked", []), " ".join(words)]

    def about(self, unit, *names):
        return self.said


class Service(unittest.TestCase):
    def setUp(self):
        self.disk = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.disk / "system").mkdir()
        (self.disk / "home/room").mkdir(parents=True)
        self.systemd = Systemd(self.disk / "system")
        self.services = service.Services(self.disk / "home", self.systemd, self.disk)
        self.enterContext(mock.patch.object(service, "SETTLES", 0))
        self.folder, self.unit = self.disk / "var/lib/clock", self.disk / "system/clock.service"

    def put(self, files, plugin="clock", **more):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("top/main.js", "")
            for name, text in files.items():
                archive.writestr("top/" + name, text)
        package = self.disk / "package.zip"
        package.write_bytes(packed.getvalue())
        about = {"service": {**ENTRY, **more}, "path": ""}
        self.services.put(plugin, about, package, ACCOUNT.pw_name)

    def laid(self):
        return sorted(x.name for x in self.folder.iterdir()) if self.folder.exists() else []

    def test_it_is_put_as_written_and_only_the_named_words_are_filled_in(self):
        self.put({"root/clock.service": UNIT, "root/clock.py": "1", "root/words.txt": "a"})
        home = ACCOUNT.pw_dir + "/.config/clock.json"
        self.assertEqual(self.unit.read_text(), UNIT.replace("@CONFIG@", home))
        self.assertEqual(self.laid(), ["clock.py", "words.txt"])
        self.assertEqual(self.systemd.asked[-2:], ["enable clock.service", "restart clock.service"])

    def test_an_update_takes_away_what_the_new_version_lacks_and_drop_all_of_it(self):
        self.put({"root/clock.service": UNIT, "root/clock.py": "1", "root/old.py": "1"})
        (self.folder / "written-by-itself").touch()
        self.put({"root/clock.service": UNIT, "root/clock.py": "2"})
        self.assertEqual(self.laid(), ["clock.py", "written-by-itself"])
        self.services.drop("clock")
        self.assertEqual((self.laid(), self.unit.exists()), (["written-by-itself"], False))
        self.services.forget("clock")
        self.assertEqual((self.laid(), self.services.known()), ([], []))

    def test_a_plugin_that_is_off_is_updated_without_a_start(self):
        self.put({"root/clock.service": UNIT, "root/clock.py": "1"})
        self.services.rest("clock")
        self.assertTrue(self.services.resting("clock"))
        self.systemd.asked.clear()
        self.put({"root/clock.service": UNIT, "root/clock.py": "2"})
        self.assertEqual(self.systemd.asked, ["daemon-reload"])
        self.services.wake("clock")
        self.assertEqual(self.systemd.asked[-1], "restart clock.service")

    def test_one_that_does_not_stay_up_is_refused(self):
        self.systemd.said = {"ActiveState": "activating", "NRestarts": "1", "Result": "exit-code"}
        with self.assertRaises(Refused) as said:
            self.put({"root/clock.service": UNIT, "root/clock.py": "1"})
        self.assertEqual(said.exception.code, "not_started")

    def test_two_plugins_cannot_have_the_same_service_and_nobody_takes_one_of_steamos(self):
        self.put({"root/clock.service": UNIT})
        with self.assertRaises(Refused):
            self.put({"root/clock.service": UNIT}, plugin="other")
        with self.assertRaises(Refused):
            self.put({"root/dbus.service": UNIT}, plugin="other", service="root/dbus.service")

    def test_a_folder_that_belongs_to_somebody_else_is_never_taken(self):
        """SteamOS has folders in /var/lib without a service of that name. forget() would delete them."""
        self.folder.mkdir(parents=True)
        (self.folder / "kept").touch()
        with self.assertRaises(Refused):
            self.put({"root/clock.service": UNIT})
        self.services.forget("clock")
        self.assertEqual((self.laid(), self.services.known()), (["kept"], []))
        self.unit.touch()  # Its maker's own installer was here: the folder is that service's.
        self.put({"root/clock.service": UNIT})
        self.services.drop("clock")
        self.put({"root/clock.service": UNIT})  # Now the note says that it is ours.


if __name__ == "__main__":
    unittest.main()
