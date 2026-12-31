"""What a person can pick for a plugin, and what stays closed: keys, sign-in files, Framey itself, the system."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import guard

guard.install()

import fy_reach

CLOSED = (
    ".ssh/id_ed25519",
    ".gnupg/private-keys-v1.d/a.key",
    ".pki/nssdb/key4.db",
    ".local/share/keyrings/login.keyring",
    ".mozilla/firefox/made-up/logins.json",
    ".config/google-chrome-beta/Default/Cookies",
    ".var/app/org.mozilla.firefox/.mozilla/firefox/made-up/key4.db",
    ".steam/steam/config/loginusers.vdf",
    ".local/share/Steam/config/config.vdf",
    ".local/share/Steam/ssfn1234567890",
    ".local/share/Steam/local.vdf",
    ".steam/registry.vdf",
    ".steam/steam.token",
    ".var/app/com.valvesoftware.Steam/.steam/steam.token",
    ".var/app/com.bitwarden.desktop/config/Bitwarden/data.json",
    ".var/app/org.keepassxc.KeePassXC/config/keepassxc/keepassxc.ini",
    ".config/framey/loader.json",
    ".local/share/framey/other/notes.txt",
    ".local/state/framey/log.txt",
    ".git-credentials",
    ".netrc",
    ".bash_history",
    ".docker/config.json",
)
OPEN = (
    "Documents/list.txt",
    ".config/mangohud/MangoHud.conf",
    ".local/share/Steam/steamapps/common/Made Up Game/save.dat",
    ".local/share/Steam/userdata/1/config/shortcuts.vdf",
)


class Tree(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="fy-reach-")).resolve()
        self.addCleanup(shutil.rmtree, self.base)
        self.home, self.drives = self.base / "home/person", self.base / "drives"
        self.home.mkdir(parents=True)
        (self.drives / "person/CARD").mkdir(parents=True)
        self.framey = self.home / "framey"
        self.put("framey/plugins/other/main.js")
        self.reach = fy_reach.Reach(self.home, [self.framey], self.drives)

    def put(self, name, text="x"):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def names(self, folder, **how):
        return [x["name"] for x in self.reach.look(str(folder), **how)["entries"]]


class WhatIsClosed(Tree):
    def test_every_secret_is_closed_with_all_that_lies_in_it(self):
        for name in CLOSED:
            self.assertTrue(self.reach.closed(str(self.home / name)), name)
        for name in OPEN:
            self.assertFalse(self.reach.closed(str(self.home / name)), name)
        self.assertTrue(self.reach.closed(str(self.framey / "plugins/other/main.js")))

    def test_other_letters_do_not_open_it(self):
        self.assertTrue(self.reach.closed(str(self.home / ".SSH/id_ed25519")))
        self.assertTrue(self.reach.closed(str(self.home / ".local/share/steam/CONFIG/loginusers.vdf")))

    def test_a_secret_that_is_a_link_is_closed_where_it_really_lies(self):
        real = self.put("vault/keys/id").parent
        (self.home / ".ssh").symlink_to(real)
        reach = fy_reach.Reach(self.home, [], self.drives)
        self.assertTrue(reach.closed(str(real / "id")))
        self.assertFalse(reach.closed(str(self.home / "vault/other")))

    def test_a_secret_that_links_to_the_home_folder_does_not_close_everything(self):
        (self.home / ".aws").symlink_to(self.home)
        reach = fy_reach.Reach(self.home, [], self.drives)
        self.assertFalse(reach.closed(str(self.home / "Documents")))

    def test_parts_of_the_system_that_show_other_programs_are_closed(self):
        for path in ("/proc/1/environ", "/sys/class", "/dev/sda", "/run/user/1000/bus", "/root/x"):
            self.assertTrue(self.reach.closed(path), path)
        usual = fy_reach.Reach(self.home)
        self.assertFalse(usual.closed("/run/media/person/CARD/film.mkv"))
        self.assertTrue(usual.closed("/run/user/1000"))

    def test_closed_things_are_not_even_named(self):
        for name in CLOSED:
            self.put(name)
        seen = self.names(self.home, hidden=True)
        for name in (".ssh", ".gnupg", ".mozilla", ".netrc", ".git-credentials", "framey"):
            self.assertNotIn(name, seen)
        self.assertIn(".config", seen)
        self.assertEqual(self.names(self.home / ".config", hidden=True), [])
        with self.assertRaises(fy_reach.Unreachable) as caught:
            self.reach.look(str(self.home / ".ssh"))
        self.assertEqual(caught.exception.code, "private")

    def test_a_link_to_a_secret_is_not_named_either(self):
        self.put(".ssh/id")
        (self.home / "innocent").symlink_to(self.home / ".ssh")
        (self.home / "nowhere").symlink_to(self.home / "gone")
        self.assertEqual(self.names(self.home), [])


class WhatCanBePicked(Tree):
    def test_what_is_refused_and_why(self):
        refusal = self.reach.refusal
        self.assertIsNone(refusal(str(self.home / "Documents"), True))
        self.assertIsNone(refusal(str(self.home)))
        self.assertEqual(refusal(str(self.home), True), "home_to_change")
        for path in ("/", str(self.home.parent), str(self.drives), str(self.drives / "person")):
            self.assertEqual(refusal(path), "too_wide", path)
        self.assertIsNone(refusal(str(self.drives / "person/CARD"), True))
        self.assertEqual(refusal(str(self.home / ".ssh")), "private")

    def test_the_system_is_only_to_read(self):
        for path in ("/etc", "/usr/share", "/var/log", "/opt/thing"):
            self.assertTrue(self.reach.system(path), path)
            self.assertIsNone(self.reach.refusal(path), path)
            self.assertEqual(self.reach.refusal(path, True), "system", path)
        self.assertFalse(self.reach.system(str(self.home / "Documents")))


    def test_a_drive_below_mnt_is_a_drive_where_mnt_is_a_link(self):
        real = os.path.realpath
        moved = lambda path: "/var" + str(path) if fy_reach.under(str(path), "/mnt") else real(path)
        with mock.patch("os.path.realpath", moved):
            reach = fy_reach.Reach(self.home, [self.framey], self.drives)
        self.assertFalse(reach.system("/var/mnt/nas/films"))
        self.assertIsNone(reach.refusal("/var/mnt/nas/films", change=True))
        self.assertEqual(reach.refusal("/var/mnt"), "too_wide")
        self.assertTrue(reach.system("/var/log"))

    def test_the_number_of_a_card(self):
        folder, numbers = self.put("Card/a.txt").parent, self.base / "numbers"
        numbers.mkdir()
        (numbers / "AAAA-0001").symlink_to("/dev/null")
        facts = os.stat("/dev/null")
        with mock.patch.object(fy_reach, "NUMBERS", str(numbers)):
            self.assertEqual(fy_reach.card(str(folder)), "")
            with mock.patch("os.stat", lambda path: facts if "numbers" in str(path) else mock.Mock(st_dev=facts.st_rdev)):
                self.assertEqual(fy_reach.card(str(folder)), "AAAA-0001")


class Looking(Tree):
    def test_folders_first_then_names_without_minding_capitals(self):
        for name in ("b.txt", "A.txt", "c.PNG"):
            self.put("d/" + name)
        (self.home / "d/zoo").mkdir()
        self.assertEqual(self.names(self.home / "d"), ["zoo", "A.txt", "b.txt", "c.PNG"])
        self.assertEqual(self.names(self.home / "d", ends=(".png",)), ["zoo", "c.PNG"])
        self.assertEqual(self.names(self.home / "d", dirs_only=True), ["zoo"])
        self.assertEqual(self.names(self.home / "d", find="A."), ["A.txt"])

    def test_it_says_that_something_is_there_which_is_not_shown(self):
        self.put("d/.hidden")
        self.put("d/a.txt")
        seen = self.reach.look(str(self.home / "d"), ends=(".png",))
        self.assertEqual((seen["entries"], seen["left"]), ([], 2))
        (self.home / "empty").mkdir()
        self.assertEqual(self.reach.look(str(self.home / "empty"))["left"], 0)

    def test_the_nearest_folder_that_is_there(self):
        self.put("Documents/a.txt")
        near = self.reach.nearest
        self.assertEqual(near(str(self.home / "Documents/gone/deeper")), str(self.home / "Documents"))
        self.assertEqual(near(str(self.home / ".ssh/x")), str(self.home))

    def test_gone_not_a_folder_and_not_readable_are_three_things(self):
        file = self.put("Documents/a.txt")
        shut = self.home / "shut"
        shut.mkdir()
        shut.chmod(0)
        self.addCleanup(shut.chmod, 0o700)
        for path, code in ((self.home / "gone", "gone"), (file, "not_dir"), (shut, "unreadable")):
            with self.assertRaises(fy_reach.Unreachable) as caught:
                self.reach.look(str(path))
            self.assertEqual(caught.exception.code, code)

    def test_names_that_are_no_valid_text_are_listed(self):
        raw = os.fsencode(self.home / "d") + b"/bad\xff.txt"
        (self.home / "d").mkdir()
        os.close(os.open(raw, os.O_CREAT | os.O_WRONLY, 0o600))
        self.assertEqual([os.fsencode(x) for x in self.names(self.home / "d")], [b"bad\xff.txt"])

    def test_ten_thousand_files_and_the_ones_beyond_are_found_by_name(self):
        folder = self.home / "many"
        folder.mkdir()
        for n in range(30):
            (folder / ("file%02d" % n)).touch()
        with mock.patch.object(fy_reach, "MOST", 20):
            seen = self.reach.look(str(folder))
            self.assertEqual((len(seen["entries"]), seen["more"]), (20, True))
            self.assertEqual(self.names(folder, find="file29"), ["file29"])
        self.assertEqual(fy_reach.MOST, 10000)


class Holding(Tree):
    def test_a_link_on_the_way_leads_nowhere(self):
        self.put("real/deep/a.txt", "secret")
        (self.home / "link").symlink_to(self.home / "real")
        (self.home / "real/deep/b.txt").symlink_to("a.txt")
        for name in ("link/deep/a.txt", "real/deep/b.txt"):
            with self.assertRaises(OSError):
                fy_reach.hold(str(self.home / name))
        with os.fdopen(fy_reach.hold(str(self.home / "real/deep/a.txt"))) as f:
            self.assertEqual(f.read(), "secret")

    def test_a_folder_on_the_way_that_may_only_be_passed(self):
        file = self.put("Shut/in/a.txt")
        shut = file.parent.parent
        shut.chmod(0o311)
        self.addCleanup(shut.chmod, 0o755)
        os.close(fy_reach.hold(str(file)))

    def test_a_pipe_does_not_hold_framey_up(self):
        os.mkfifo(self.home / "pipe")
        os.close(fy_reach.hold(str(self.home / "pipe")))
        self.assertEqual(self.names(self.home), [])


if __name__ == "__main__":
    unittest.main()
