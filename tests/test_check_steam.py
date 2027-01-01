import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_steam as tool

NAMES = "Names inside Steam's pages"
ROOMS = "Names that rooms for Decky plugins need"
STYLES = "Style names for Decky plugins"
NUMBERS = "Numbers of Steam's sounds"
SOUNDS = "".join(
    "e[e.%s=%d]=`x`;" % (name, n)
    for n, name in enumerate(json.loads(tool.LAYOUT.read_text())["sounds"])
)
SIGNS = json.loads(tool.LAYOUT.read_text())["styles"].values()
LISTS = ";".join("r({%s:()=>`made-up`,default:()=>x})" % sign for sign in SIGNS)
INDEX = '<link href="/chunk~aa.js?contenthash=x"><script type="module" src="/library.js?contenthash=y"></script>'


class CheckSteamTests(unittest.TestCase):
    """A stand-in for Steam's folder: index.html names two scripts, and one of them names a third."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.steam = self.root / ".local/share/Steam"
        self.pages = self.steam / "steamui"
        self.write(self.pages / "index.html", INDEX)
        self.write(self.pages / "library.js", 'import("./chunk~bb.js");var a="SharedJSContext"')
        self.write(self.pages / "chunk~aa.js", LISTS + SOUNDS + ';"/css/a.css"')
        self.write(self.pages / "css/a.css", ".made-up{}")
        self.write(self.pages / "chunk~bb.js", self.script())
        self.write(self.steam / ".cef-enable-remote-debugging", "")
        vr = self.root / "opt/steamvr/bin/linuxarm64"
        self.write(vr / "libopenvr_api.so", "")
        self.write(vr / "vrclient.so", "FnTable:IVROverlay_026\0FnTable:IVROverlay_027\0")
        self.write(self.root / "usr/bin/xdg-open", "")
        self.write(self.root / "usr/lib/systemd/system/sshd.service", "")
        self.write(self.root / "usr/bin/steamos-polkit-helpers/steamos-enable-sshd", "")

    def script(self):
        return (
            ";".join({*tool.PAGE_NAMES, *tool.layout_names()})
            + ';jsx("img",{className:U("x","avatar"),src:1})'
        )

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def failed(self):
        return {
            what: detail for what, found, detail in tool.check(self.root, self.root) if not found
        }

    def test_everything_in_place(self):
        self.assertEqual(self.failed(), {})

    def test_every_renamed_name_is_noticed_even_when_only_its_end_changes(self):
        for name in tool.PAGE_NAMES:
            for new in (name + "2", name + "s", "x" + name, "Other"):
                with self.subTest(name=name, new=new):
                    self.write(self.pages / "library.js", 'import("./chunk~bb.js")')
                    names = [
                        new if other == name else other
                        for other in sorted({*tool.PAGE_NAMES, *tool.layout_names()})
                    ]
                    self.write(self.pages / "chunk~bb.js", ";".join(names) + ';className:"avatar"')
                    both = {ROOMS: name} if name in tool.layout_names() else {}
                    self.assertEqual(self.failed(), {NAMES: name, **both})

    def test_the_names_the_review_found_unchecked_are_checked(self):
        for name in ("vrOverlayKey", "SteamClient", "Window.Close"):
            self.assertIn(name, tool.PAGE_NAMES)
        self.assertNotIn("Close", tool.PAGE_NAMES)

    def test_a_renamed_picture_in_the_bar_is_noticed(self):
        text = self.script().replace('"avatar"', '"portrait"') + ";this.avatar=1;avatar_url"
        self.write(self.pages / "chunk~bb.js", text)
        self.assertEqual(self.failed(), {NAMES: "avatar"})

    def test_the_table_for_rooms_is_checked_from_the_same_file(self):
        pages = ("/home", "/achievements", "/search", "showBackground", "BuildManageSubmenu")
        for name in ("createRoot", "onUncaughtError", "isValidElement", ":appid", *pages):
            self.assertIn(name, tool.layout_names())
            # A name that Framey's own way to a place in Steam needs too, alone or in a longer one, is told for both.
            every = {*tool.PAGE_NAMES, *tool.layout_names()}
            gone = {other for other in every if tool.whole(name).search(other.encode())}
            both = (
                {NAMES: ", ".join(sorted(gone & {*tool.PAGE_NAMES}))}
                if gone & {*tool.PAGE_NAMES}
                else {}
            )
            with self.subTest(name=name):
                names = every - gone
                self.write(self.pages / "library.js", 'import("./chunk~bb.js")')
                self.write(self.pages / "chunk~bb.js", ";".join(names) + ';className:"avatar"')
                self.assertEqual(self.failed(), {**both, ROOMS: name})

    def test_a_list_of_style_names_that_is_gone_or_there_twice_is_noticed(self):
        (sign, *_) = SIGNS
        twice = ";r({%s:()=>`made-up`,Other:()=>`1px`,default:()=>x})" % sign
        for text in (LISTS.replace(sign, "Renamed"), LISTS + twice):
            self.write(self.pages / "chunk~aa.js", text + SOUNDS + ';"/css/a.css"')
            self.assertEqual(self.failed(), {STYLES: sign})

    def test_a_sound_with_another_number_is_noticed(self):
        for old, new, said in (
            ("ToastMisc=6]", "ToastMisc=7]", "ToastMisc"),
            ("LaunchGame=0]", "Start=0]", "LaunchGame"),
        ):
            sounds = SOUNDS.replace(old, new)
            self.write(self.pages / "chunk~aa.js", LISTS + sounds + ';"/css/a.css"')
            self.assertEqual(self.failed(), {NUMBERS: said})

    def test_dates_do_not_matter(self):
        os.utime(self.pages / "chunk~bb.js", (1, 1))
        self.write(self.pages / "newer.js", "small")
        self.assertEqual(self.failed(), {})

    def test_a_script_steam_no_longer_loads_does_not_hide_a_rename(self):
        self.write(self.pages / "chunk~old.js", self.script())
        self.write(self.pages / "chunk~bb.js", self.script().replace("g_PopupManager", "g_Other"))
        self.assertEqual(self.failed(), {NAMES: "g_PopupManager"})

    def test_unreadable_start_is_said_once_instead_of_listing_every_name(self):
        self.write(self.pages / "index.html", "<html>a new kind of page</html>")
        failed = self.failed()
        self.assertIn("Steam's page scripts", failed)
        self.assertEqual(failed[NAMES], "not checked")

    def test_a_dropped_interface_and_missing_files(self):
        self.write(
            self.root / "opt/steamvr/bin/linuxarm64/vrclient.so", "FnTable:IVROverlay_0271\0"
        )
        (self.root / "usr/bin/xdg-open").unlink()
        self.assertEqual(set(self.failed()), {"SteamVR's window interface", "Link opener"})

    def test_remote_access_that_moved_is_noticed(self):
        (self.root / "usr/lib/systemd/system/sshd.service").rename(self.root / "ssh.service")
        (self.root / "usr/bin/steamos-polkit-helpers/steamos-enable-sshd").unlink()
        self.assertEqual(set(self.failed()), {"Remote access", "Turning remote access on"})

    def test_nothing_installed(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertFalse(any(found for _, found, _ in tool.check(empty, empty)))


if __name__ == "__main__":
    unittest.main()
