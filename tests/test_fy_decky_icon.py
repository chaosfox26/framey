"""A Decky plugin's own icon: a still picture that its open page drew once, kept until the plugin goes."""

import base64
import os
import pathlib
import sys
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from picture_fixture import jpeg, png

START = "data:image/png;base64,"
ONE, TWO = "a" * 64, "b" * 64


def sent(data):
    return START + base64.b64encode(data).decode()


class DeckyIconTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.fy.MODS["fy_decky_runtime"] = types.SimpleNamespace(
            allowed=lambda host, meta: True,
            waits=lambda host, meta: False,
            forget_yes=lambda host, pid: None,
            look_again=self.look_again,
            leave=self.look_again,
            follow=self.look_again,
            in_steam=lambda host: [],
            status=lambda host: {"enabled": True},
            invalidate=lambda host, pid=None: None,
            goes_on=lambda host, pid: False,
            icon=self.read,
        )
        self.described, self.asked = b"", []  # What the plugin's text says about its icon, and who asked.
        self.kept = self.loader.home / ".local/state/framey/.decky-icons"
        self.decky("lamp")
        self.picture = png(152, 152)

    async def look_again(self, host, pid=None):
        """Nothing waits for an answer here, and nothing runs inside Steam."""

    async def read(self, host, package):
        self.asked.append(package.relative_to(host.PLUGINS).as_posix())
        return self.described

    def decky(self, pid, package=ONE, **manifest):
        return self.loader.plugin(pid, {"decky_compat": {"profile": 1, "sha256": package}, **manifest})

    async def ask(self, plugin="lamp", token=None, **arg):
        """As the plugin's page asks: with its own key, whatever else it says."""
        request = {"method": "decky_icon", "t": token or self.fy.new_tok(plugin), "arg": arg}
        allowed, bound = self.fy.authorize(request)
        return await self.loader.core("decky_icon", bound) if allowed else None

    async def row(self, pid="lamp"):
        return next(row for row in await self.loader.core("list") if row["id"] == pid)

    def files(self):
        return sorted(path.name for path in self.kept.iterdir()) if self.kept.is_dir() else []

    async def test_a_drawn_icon_is_kept_once_and_then_shown_in_the_list(self):
        self.assertEqual(await self.ask(), {"wanted": True})
        self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), {"none": "none"})
        self.assertNotIn("icon", await self.row())  # Its text was read, and does not say how it looks.

        self.assertEqual(await self.ask(picture=sent(self.picture)), {"wanted": False})
        self.assertEqual((await self.row())["icon"], "decky-icon.png")
        shown = await self.loader.core("picture", {"plugin": "lamp"})
        self.assertEqual(shown, {"url": sent(self.picture)})

        self.assertEqual(await self.ask(), {"wanted": False})
        other = png(152, 152, colour=(1, 2, 3))
        self.assertEqual(await self.ask(picture=sent(other)), {"wanted": False})
        self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), shown)

    async def test_the_icon_is_there_before_the_plugin_was_ever_opened(self):
        self.described = b"<svg>lamp</svg>"
        self.assertEqual((await self.row())["icon"], "decky-icon.png")
        shown = {"url": "data:image/svg+xml;base64," + base64.b64encode(self.described).decode()}
        for _ in range(2):
            self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), shown)
        self.assertEqual(self.asked, ["lamp/vendor/decky"])  # Read once, and then kept.
        self.assertEqual((await self.row())["icon"], "decky-icon.png")
        # The picture that its page draws counts from then on.
        self.assertEqual(await self.ask(), {"wanted": True})
        await self.ask(picture=sent(self.picture))
        self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), {"url": sent(self.picture)})
        self.assertEqual(self.files(), ["lamp.%s.png" % ONE])

    async def test_a_picture_that_the_page_sends_meanwhile_is_not_written_over(self):
        async def slow(host, package):
            await self.ask(picture=sent(self.picture))  # The page opens while the text is still being read.
            return b""

        self.fy.MODS["fy_decky_runtime"].icon = slow
        self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), {"url": sent(self.picture)})
        self.assertEqual(self.files(), ["lamp.%s.png" % ONE])

    async def test_a_new_version_is_read_anew(self):
        self.described = b"<svg>one</svg>"
        await self.loader.core("picture", {"plugin": "lamp"})
        self.decky("lamp", TWO, version="2.0.0")
        self.described = b"<svg>two</svg>"
        shown = await self.loader.core("picture", {"plugin": "lamp"})
        self.assertEqual(base64.b64decode(shown["url"].partition(",")[2]), self.described)
        self.assertEqual(self.files(), ["lamp.%s.svg" % TWO])

    async def test_while_decky_support_is_off_nothing_is_noted(self):
        self.described = None
        self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), {"none": "none"})
        self.assertEqual(self.files(), [])
        self.assertEqual((await self.row())["icon"], "decky-icon.png")

    async def test_nothing_changes_in_the_folder_whose_change_would_end_the_open_page(self):
        token = self.fy.new_tok("lamp")
        before = self.fy.caller_identity("lamp")
        await self.ask(token=token, picture=sent(self.picture))
        self.assertIsNotNone(before)
        self.assertEqual(self.fy.caller_identity("lamp"), before)

    async def test_only_a_small_png_of_exactly_that_size_is_taken(self):
        for wrong in (
            sent(png(151, 152)),
            sent(png(152, 153)),
            sent(jpeg(152, 152)),
            sent(png(152, 152, extra=bytes(70_000))),
            sent(b"<svg><script>1</script></svg>"),
            sent(self.picture).replace("png", "svg+xml"),
            "https://example.org/icon.png",
            START + "%%%",
            START,
            "",
            None,
            7,
        ):
            answer = await self.ask(picture=wrong)
            self.assertEqual(answer.get("code"), "bad_picture", str(wrong)[:60])
        self.assertEqual(self.files(), [])
        self.assertEqual(await self.ask(), {"wanted": True})

    async def test_a_page_only_reaches_its_own_plugin(self):
        self.decky("other", TWO)
        await self.ask("other", pid="lamp", id="lamp", picture=sent(self.picture))
        self.assertEqual(self.files(), ["other.%s.png" % TWO])
        core = {"method": "decky_icon", "t": self.fy.CORE_TOK, "arg": {"pid": "lamp"}}
        self.assertFalse(self.fy.authorize(core)[0])

    async def test_a_plugin_that_is_not_from_decky_has_none(self):
        self.loader.plugin("own")
        self.decky("odd", "../../odd")
        for pid in ("own", "odd"):
            answer = await self.ask(pid, picture=sent(self.picture))
            self.assertEqual(answer.get("code"), "not_allowed", pid)
        self.assertEqual(self.files(), [])

    async def test_another_package_gets_a_new_one_and_the_old_one_goes(self):
        await self.ask(picture=sent(self.picture))
        self.decky("lamp", TWO, version="2.0.0")
        self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), {"none": "none"})
        self.assertNotIn("icon", await self.row())
        self.assertEqual(await self.ask(), {"wanted": True})
        await self.ask(picture=sent(self.picture))
        self.assertEqual(self.files(), ["lamp.%s.png" % TWO])

    async def test_it_goes_with_the_plugin_and_leaves_the_others(self):
        self.decky("lamp-two")
        await self.ask(picture=sent(self.picture))
        await self.ask("lamp-two", picture=sent(self.picture))
        self.assertEqual(await self.loader.core("uninstall", "lamp"), {"ok": True})
        self.assertEqual(self.files(), ["lamp-two.%s.png" % ONE])

    async def test_only_drawn_icons_go_when_the_folder_is_a_link_to_other_things(self):
        shared = self.loader.home / "pictures"
        shared.mkdir()
        others = ["lamp.txt", "lamp.jpg", "lamp.png", "lamp.%s.png" % ("A" * 64), "lamp.%s.txt" % ONE, "lamp.%s.png.old" % ONE]
        for name in others:
            (shared / name).write_text("made up")
        self.kept.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(shared, self.kept)
        await self.ask(picture=sent(self.picture))
        self.assertEqual(self.files(), sorted([*others, "lamp.%s.png" % ONE]))
        self.assertEqual(await self.loader.core("uninstall", "lamp"), {"ok": True})
        self.assertEqual(self.files(), sorted(others))

    async def test_a_link_in_its_place_is_not_followed(self):
        private = self.loader.home / "private.png"
        private.write_bytes(self.picture)
        self.kept.mkdir(parents=True)
        os.symlink(private, self.kept / ("lamp.%s.png" % ONE))
        self.assertEqual(await self.loader.core("picture", {"plugin": "lamp"}), {"none": "none"})
        self.assertNotIn("icon", await self.row())
        await self.ask(picture=sent(png(152, 152, colour=(9, 9, 9))))
        self.assertEqual(private.read_bytes(), self.picture)
        self.assertEqual((await self.row())["icon"], "decky-icon.png")

    async def test_without_the_part_for_pictures_everything_else_works(self):
        self.fy.MODS["fy_pictures"] = None
        self.assertEqual((await self.row())["id"], "lamp")
        self.assertIn("error", await self.ask())
        self.assertEqual(await self.loader.core("uninstall", "lamp"), {"ok": True})


if __name__ == "__main__":
    unittest.main()
