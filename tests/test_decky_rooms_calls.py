"""What a plugin in Steam's page may ask of Framey, and that a key is worth exactly one open room.

The real gate (fy_access.py) with a made-up host; the line to the page is a list."""

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fy_access  # noqa: E402
from inside_steam import calls  # noqa: E402


class Calls(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.said, self.did, self.on = [], [], {"clock", "lamp"}
        self.hold = None

        async def backend(pid, method, arg):
            self.did.append((pid, method, arg))
            if self.hold:
                await self.hold.wait()
            if method == "breaks":
                raise LookupError("made up")
            return {"from": pid}

        async def core(method, arg):
            self.did.append((method, arg))
            return {"ok": method}

        host = self.host = types.SimpleNamespace(
            TOKS={},
            CORE_TOK="core-key",
            NOAUTH=fy_access.NOAUTH,
            ok_id=lambda pid: isinstance(pid, str) and pid.isalpha(),
            enabled=lambda pid: pid in self.on,
            backend=backend,
            core=core,
            use=lambda name: None,
        )
        for name in ("authorize", "backend_ok", "payload_max"):
            setattr(host, name, lambda arg, fn=getattr(fy_access, name): fn(host, arg))
        host.new_tok = lambda pid: host.TOKS.setdefault("window-" + pid, pid) and "window-" + pid
        self.calls = calls.Calls(host, lambda pid, text: self.said.append((pid, json.loads(text))))

    async def ask(self, key, **what):
        self.said.clear()
        self.calls.hear(json.dumps({"k": key, "n": 1, **what}))
        for _ in range(5):
            await asyncio.sleep(0)
        return self.said[0][1]["out"] if self.said else None

    async def test_a_plugin_reaches_its_own_helper_and_no_other(self):
        key = self.calls.open("clock")
        self.assertEqual(await self.ask(key, m="tick", a=[1]), {"from": "clock"})
        self.assertEqual(
            await self.ask(key, m="tick", plugin="lamp", pid="lamp"), {"from": "clock"}
        )
        self.assertEqual({it[0] for it in self.did}, {"clock"})
        self.assertEqual(await self.ask(key, m="breaks"), {"error": "made up"})

    async def test_of_frameys_own_calls_it_gets_five(self):
        key = self.calls.open("clock")
        for name in ("fetch", "open_url", "steam_notify", "steam_open", "files_choose"):
            self.assertEqual(await self.ask(key, core=name, a={"pid": "lamp"}), {"ok": name})
            self.assertEqual(self.did.pop(), (name, {"pid": "clock", "id": "clock"}))
        for name in (
            "steam_read",
            "enable",
            "decky_code_issue",
            "decky_runtime_frontend",
            "choose_look",
            "choose_take",
            "files_read",
            "",
            None,
            5,
        ):
            self.assertEqual(await self.ask(key, core=name, a={}), fy_access.NOAUTH, name)
        self.assertEqual(
            await self.ask(key, core="enable", t="core-key", a="lamp"), fy_access.NOAUTH
        )
        self.assertEqual(self.did, [])

    async def test_a_key_ends_with_its_room(self):
        old = self.calls.open("clock")
        new = self.calls.open("clock")
        self.assertIsNone(await self.ask(old, m="tick"))
        self.assertEqual(await self.ask(new, m="tick"), {"from": "clock"})
        self.calls.close("clock")
        self.assertIsNone(await self.ask(new, m="tick"))
        self.assertIsNone(await self.ask("window-clock", m="tick"), "the window's key is none here")
        self.assertEqual(len(self.did), 1)

    async def test_a_plugin_that_was_turned_off_gets_nothing(self):
        key = self.calls.open("clock")
        self.on.clear()
        self.assertEqual(await self.ask(key, m="tick"), fy_access.NOAUTH)
        self.assertEqual(await self.ask(key, core="fetch", a={}), fy_access.NOAUTH)

    async def test_the_window_may_get_a_new_key_meanwhile(self):
        key = self.calls.open("clock")
        self.host.TOKS["made-by-the-window"] = "clock"
        self.assertEqual(await self.ask(key, m="tick"), {"from": "clock"})
        self.host.TOKS.clear()
        self.assertEqual(await self.ask(key, m="tick"), {"from": "clock"})

    async def test_what_is_no_message_is_dropped(self):
        key = self.calls.open("clock")
        for text in (
            None,
            "",
            "[]",
            "5",
            "{",
            "[" * 90000,
            json.dumps({"k": key}),
            json.dumps({"k": key, "n": "1", "m": "tick"}),
            json.dumps({"k": key, "n": True, "m": "tick"}),
            json.dumps({"k": [key], "n": 1, "m": "tick"}),
            json.dumps({"k": key, "n": 1, "m": "tick", "a": "x" * (256 << 10)}),
        ):
            self.calls.hear(text)
        await asyncio.sleep(0)
        self.assertEqual((self.said, self.did), ([], []))

    async def test_sixty_four_at_once_and_one_more(self):
        key, self.hold = self.calls.open("clock"), asyncio.Event()
        for number in range(1, 66):
            self.calls.hear(json.dumps({"k": key, "n": number, "m": "tick"}))
        self.assertEqual(
            [(pid, it["n"], it["out"]["code"]) for pid, it in self.said], [("clock", 65, "busy")]
        )
        self.hold.set()
        for _ in range(5):
            await asyncio.sleep(0)
        self.assertEqual(sorted(it["n"] for _, it in self.said), list(range(1, 66)))
        self.assertEqual(await self.ask(key, m="tick"), {"from": "clock"})

    async def test_what_a_leaving_plugin_saves_is_saved_and_nobody_is_told(self):
        key, self.hold = self.calls.open("clock"), asyncio.Event()
        kept = []
        real = self.host.backend

        async def backend(*what):
            await real(*what)
            kept.append(what[1])

        self.host.backend = backend
        self.calls.hear(json.dumps({"k": key, "n": 1, "m": "save"}))
        await asyncio.sleep(0)
        self.calls.close("clock")
        self.hold.set()
        for _ in range(5):
            await asyncio.sleep(0)
        self.assertEqual((kept, self.said), (["save"], []))

    async def test_events_go_to_an_open_room_only(self):
        self.calls.tell("clock", "tick", 1)
        self.calls.open("clock")
        self.calls.tell("lamp", "tick", 2)
        self.calls.tell("clock", "tick", [3])
        self.assertEqual(self.said, [("clock", {"event": "tick", "payload": [3]})])


if __name__ == "__main__":
    unittest.main()
