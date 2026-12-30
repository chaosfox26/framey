"""The switches for developer mode and for starting without plugins, and the files behind them."""

import asyncio
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H


class SwitchCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.fy = self.loader.fy
        self.addAsyncCleanup(self.loader.close)
        self.conf = self.fy.CONF.parent
        self.conf.mkdir(parents=True, exist_ok=True)

    def files(self):
        return sorted(p.name for p in self.conf.iterdir() if p.name.startswith(("dev", "safe")))


class SwitchTests(SwitchCase):
    async def test_developer_mode_goes_on_and_off(self):
        self.assertEqual(await self.loader.core("dev_mode", True), {"ok": True, "on": True})
        self.assertTrue(self.fy.dev_on())
        self.assertEqual(await self.loader.core("dev_mode", False), {"ok": True, "on": False})
        self.assertFalse(self.fy.dev_on())
        self.assertEqual(self.files(), [])

    async def test_what_somebody_wrote_in_the_file_is_kept(self):
        words = '{"targets": {}}  \n'
        (self.conf / "developer").write_text(words)
        await self.loader.core("dev_mode", False)
        self.assertFalse(self.fy.dev_on())
        self.assertEqual((self.conf / "developer.off").read_text(), words)
        await self.loader.core("dev_mode", True)
        self.assertEqual((self.conf / "developer").read_text(), words)
        self.assertEqual(self.files(), ["developer"])

    async def test_turning_it_on_twice_does_not_empty_the_file(self):
        (self.conf / "developer").write_text('{"mine": 1}')
        await self.loader.core("dev_mode", True)
        self.assertEqual((self.conf / "developer").read_text(), '{"mine": 1}')

    async def test_two_written_files_are_both_left_alone(self):
        (self.conf / "developer").write_text('{"new": 1}')
        (self.conf / "developer.off").write_text('{"old": 1}')
        reply = await self.loader.core("dev_mode", False)
        self.assertEqual(reply["code"], "two_files")
        self.assertIn("developer.off", reply["error"])
        self.assertEqual((self.conf / "developer").read_text(), '{"new": 1}')
        self.assertEqual((self.conf / "developer.off").read_text(), '{"old": 1}')

    async def test_an_empty_file_gives_way_to_a_kept_one(self):
        (self.conf / "developer").write_text("")
        (self.conf / "developer.off").write_text('{"old": 1}')
        await self.loader.core("dev_mode", False)
        self.assertEqual((self.conf / "developer.off").read_text(), '{"old": 1}')
        self.assertEqual(self.files(), ["developer.off"])

    async def test_off_takes_a_plugins_look_out_of_the_pages_that_were_named_there(self):
        (self.conf / "developer").write_text('{"targets": {"friends": "made-up-page"}}')
        self.loader.plugin("lamp")
        page, task = await H.attach(self.loader, "friends")
        self.addCleanup(task.cancel)
        targets = self.fy.use("fy_targets").get(self.fy)
        await targets.add_css("lamp", "friends", "look", "body{color:red}")
        await targets.add_css("lamp", "main", "look", "body{color:blue}")
        before = len(page.exprs())
        await self.loader.core("dev_mode", False)
        self.assertIn("lamp", " ".join(page.exprs()[before:]))
        self.assertEqual([k[1] for k in targets.items], ["main"])

    async def test_start_without_plugins_asks_for_a_restart(self):
        reply = await self.loader.core("start_plain", True)
        self.assertEqual(reply, {"ok": True, "on": True, "restart": True})
        self.assertTrue(self.fy.safe())
        self.assertFalse((await self.loader.core("state_get"))["safe"] is False)
        self.assertTrue((await self.loader.core("start_plain", False))["busy"], "until it has restarted")
        self.fy.RESTART_AT = None
        reply = await self.loader.core("start_plain", False)
        self.assertEqual(reply, {"ok": True, "on": False, "restart": True})
        self.assertFalse(self.fy.safe())

    async def test_the_button_says_what_happened_once_framey_is_back(self):
        bar, task = await H.attach(self.loader, "bar")
        self.addCleanup(task.cancel)
        for on, words in ((True, "No plugin runs now."), (False, "Your plugins run again.")):
            before = len(bar.exprs())
            self.fy.RESTART_AT = None
            await self.loader.core("start_plain", on)
            told = [x for x in bar.exprs()[before:] if words in x and "sessionStorage" in x]
            self.assertEqual(len(told), 1, "left in Steam's page, which outlives the restart")
        self.assertIn("sessionStorage.fyAfter", self.fy.bar_code()[0][0], "and the next bar.js says it")

    async def test_a_lost_bar_does_not_stop_the_switch(self):
        with mock.patch.object(self.fy, "send", side_effect=ConnectionError("gone")):
            reply = await self.loader.core("start_plain", True)
        self.assertEqual(reply, {"ok": True, "on": True, "restart": True})

    async def test_a_page_that_hangs_does_not_hold_the_switch_up(self):
        async def never(*args):
            await asyncio.Event().wait()

        with mock.patch.object(self.fy, "send", never):
            reply = await asyncio.wait_for(self.loader.core("start_plain", True), 10)
        self.assertTrue(reply["restart"])

    async def test_no_restart_when_nothing_changes(self):
        self.assertEqual(await self.loader.core("start_plain", False), {"ok": True, "on": False})

    async def test_only_yes_or_no(self):
        for wrong in (None, 1, "true", {"on": True}, []):
            for method in ("dev_mode", "start_plain"):
                self.assertEqual((await self.loader.core(method, wrong))["code"], "bad_value")
        self.assertEqual(self.files(), [])

    async def test_a_folder_that_cannot_be_written_is_told_in_plain_words(self):
        self.conf.chmod(0o500)
        self.addCleanup(self.conf.chmod, 0o700)
        reply = await self.loader.core("dev_mode", True)
        self.assertEqual(reply["code"], "not_saved")
        self.assertNotIn("Errno", reply["error"])

    async def test_neither_a_plugin_nor_a_page_can_switch(self):
        self.loader.plugin("lamp")
        token = self.fy.new_tok("lamp")
        for asks in ({"t": token}, {"t": token, "plugin": "lamp"}, {}, {"t": "guess"}):
            for method in ("dev_mode", "start_plain"):
                self.assertFalse(self.fy.authorize({"method": method, "arg": True, **asks})[0])

    async def test_the_settings_page_still_cannot_do_it_by_the_side_door(self):
        for key in ("safe", "dev.enabled"):
            reply = await self.loader.core("prefs_set", {key: True})
            self.assertEqual(reply["code"], "not_allowed")


class ForOtherModulesTests(SwitchCase):
    """fy_way_out.py starts Framey without plugins by itself, after Steam's page broke repeatedly."""

    async def test_another_module_can_switch_and_learns_whether_it_changed(self):
        switch = self.fy.use("fy_switches").switch
        self.assertEqual(switch(self.fy, "safe", True), (True, {"ok": True, "on": True}))
        self.assertEqual(switch(self.fy, "safe", True), (False, {"ok": True, "on": True}))
        self.assertEqual(self.files(), ["safe"])

    async def test_a_failure_is_an_answer_and_not_an_error(self):
        switch = self.fy.use("fy_switches").switch
        with mock.patch.object(pathlib.Path, "touch", side_effect=OSError(28, "full")):
            changed, reply = switch(self.fy, "safe", True)
        self.assertFalse(changed)
        self.assertEqual(reply["code"], "not_saved")

    async def test_it_is_not_a_request_that_anybody_can_send(self):
        self.assertNotIn("switch", self.fy.use("fy_switches").METHODS)


if __name__ == "__main__":
    unittest.main()
