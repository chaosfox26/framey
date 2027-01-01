"""decky_door.py: the way from a Decky plugin's page to the programs of its own plugin. Everything here is made up."""

import asyncio
import json
import os
import signal
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import fy_proto  # noqa: F401  decky_door.py finds Framey's own files beside it, as in a helper
from decky_runtime import wrapper
from decky_runtime.compat import decky_door

# A program that a plugin starts. It says how it was asked, keeps one line open, and leaves its first parent.
PROGRAM = """
import os, socket, sys
if sys.argv[1] == "leaves" and os.fork():
    os._exit(0)
listener = socket.create_server((sys.argv[2], 0), family=socket.AF_INET6 if ":" in sys.argv[2] else socket.AF_INET)
print(listener.getsockname()[1], os.getpid(), flush=True)
while True:
    one, _ = listener.accept()
    head = one.recv(65536)
    while head.startswith(b"POST") and not head.endswith(b"body"):
        head += one.recv(65536)
    if head.startswith(b"GET /old"):
        one.sendall(b"HTTP/1.1 301 Moved\\r\\nLocation: %s\\r\\n\\r\\n" % sys.argv[3].encode())
    elif b"pgrade: websocket" in head:
        one.sendall(b"HTTP/1.1 101 Switching Protocols\\r\\nUpgrade: websocket\\r\\n\\r\\n")
        while piece := one.recv(65536):
            one.sendall(piece.upper())
    else:
        one.sendall(b"HTTP/1.1 201 Made\\r\\nAccess-Control-Allow-Origin: https://made.up\\r\\nX-Own: yes\\r\\n\\r\\n" + head)
    one.close()
"""


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.told = []
        self.door = decky_door.Door(self.told.append)
        self.address = await self.door.address()
        self.port = int(self.address.split(":")[2].split("/")[0])

        async def quiet():
            self.door.close()
            await asyncio.sleep(0.05)

        self.addAsyncCleanup(quiet)

    async def program(self, way="stays", host="127.0.0.1", moved=""):
        started = await asyncio.create_subprocess_exec(
            sys.executable, "-I", "-c", PROGRAM, way, host, moved, stdout=asyncio.subprocess.PIPE
        )

        port, number = map(int, (await started.stdout.readline()).split())

        async def end():
            os.kill(number, signal.SIGKILL)
            await started.wait()

        self.addAsyncCleanup(end)
        return port

    async def say(self, text):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.addCleanup(writer.close)
        writer.write(text.encode())
        return reader, writer

    async def ask(self, port, path="/", method="GET", more="", body="", secret=None):
        place = "/%s/%s%s" % (secret or self.address.rpartition("/")[2], port, path)
        reader, _ = await self.say(
            "%s %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n%s\r\n%s"
            % (method, place, self.port, more, body)
        )
        head, _, rest = (await asyncio.wait_for(reader.read(), 10)).decode().partition("\r\n\r\n")
        return int(head.split()[1]), head, rest


class DoorTests(Case):
    async def test_a_page_reaches_the_program_of_its_plugin(self):
        port = await self.program()
        number, head, asked = await self.ask(
            port,
            "/a%20b/c?d=/e//&f",
            "POST",
            "Origin: https://page.made.up\r\nCookie: a=b\r\nContent-Type: text/plain\r\nContent-Length: 4\r\n",
            "body",
        )
        self.assertEqual(number, 201)
        self.assertTrue(
            asked.startswith(f"POST /a%20b/c?d=/e//&f HTTP/1.1\r\nHost: localhost:{port}\r\n")
        )
        self.assertTrue(asked.endswith("\r\n\r\nbody"))
        self.assertIn("\r\nOrigin: https://steamloopback.host\r\n", asked)
        for kept_back in ("page.made.up", "Cookie", "cookie", self.address.rpartition("/")[2]):
            self.assertNotIn(kept_back, asked)
        self.assertIn("X-Own: yes", head)
        self.assertEqual(head.count("Access-Control-Allow-Origin: *"), 1)
        self.assertNotIn("made.up", head)

    async def test_its_top_place_has_no_more_and_no_fewer_strokes(self):
        port = await self.program()
        self.assertTrue((await self.ask(port))[2].startswith("GET / HTTP/1.1"))
        self.assertTrue((await self.ask(port, "/a/"))[2].startswith("GET /a/ HTTP/1.1"))
        self.assertTrue((await self.ask(port, "/a///"))[2].startswith("GET /a/// HTTP/1.1"))

    async def test_an_open_line_carries_both_ways_until_one_side_ends_it(self):
        port = await self.program()
        reader, writer = await self.say(
            "GET /%s/%d/ws HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n"
            % (self.address.rpartition("/")[2], port, self.port)
        )
        self.assertIn(b" 101 ", await reader.readuntil(b"\r\n\r\n"))
        for word in (b"one", b"two"):
            writer.write(word)
            self.assertEqual(await reader.readexactly(3), word.upper())
        self.assertEqual(self.told[-1], 1)
        writer.close()
        for _ in range(100):
            if not self.told[-1]:
                break
            await asyncio.sleep(0.02)
        self.assertEqual(self.told[-1], 0)

    async def test_every_way_to_listen_is_found(self):
        for host in ("::1", "0.0.0.0"):
            with self.subTest(host):
                self.assertEqual((await self.ask(await self.program("stays", host)))[0], 201)

    async def test_a_program_that_left_its_parent_is_still_its_own(self):
        """Framey starts each helper as the head of a session of its own."""
        port = await self.program("leaves")
        with mock.patch.object(decky_door.os, "getpid", return_value=os.getsid(0)):
            self.assertEqual((await self.ask(port))[0], 201)

    async def test_nothing_else_on_this_headset_is_reached(self):
        """Steam, Framey and other plugins are not started by this helper."""
        port = await self.program()
        with mock.patch.object(decky_door, "family", return_value={os.getpid()}):
            number, head, _ = await self.ask(port)
        self.assertEqual(number, 403)
        self.assertIn("Framey-Door: closed", head)

    async def test_a_port_that_somebody_else_has_when_the_line_stands_gets_nothing(self):
        port = await self.program()
        looks = iter([True, False])
        with mock.patch.object(decky_door, "whose", side_effect=lambda _: next(looks)):
            self.assertEqual((await self.ask(port))[0], 403)

    async def test_the_long_look_is_made_once_for_each_program(self):
        port = await self.program()
        with mock.patch.object(decky_door, "family", side_effect=decky_door.family) as looked:
            for _ in range(3):
                self.assertEqual((await self.ask(port))[0], 201)
        self.assertEqual(looked.call_count, 1)

    async def test_steams_own_door_stays_closed_whoever_started_steam(self):
        with mock.patch.object(decky_door, "whose", return_value=True):
            self.assertEqual((await self.ask(8080))[0], 403)

    async def test_two_pages_at_once_get_the_same_door(self):
        port, door = await self.program(), decky_door.Door()
        self.addCleanup(door.close)
        first, second = await asyncio.gather(door.address(), door.address())
        self.assertEqual(first, second)
        self.address, self.port = first, int(first.split(":")[2].split("/")[0])
        self.assertEqual((await self.ask(port))[0], 201)

    async def test_a_page_that_is_sent_on_stays_behind_the_door(self):
        secret = self.address.rpartition("/")[2]
        for said, there in (
            ("/new/?a=b", "/%s/PORT/new/?a=b"),
            ("http://localhost:5000/new", "/%s/5000/new"),
            ("http://127.0.0.1/", "/%s/80/"),
            ("new", "new"),
            ("//made.up/new", "//made.up/new"),
            ("https://made.up/new", "https://made.up/new"),
        ):
            with self.subTest(said):
                port = await self.program("stays", "127.0.0.1", said)
                head = (await self.ask(port, "/old"))[1]
                there = there.replace("PORT", str(port))
                self.assertIn("\r\nLocation: " + (there % secret if "%s" in there else there), head)

    async def test_the_door_waits_for_a_program_that_is_still_starting_but_not_forever(self):
        port = await self.program()
        answers = iter([None, None, True, True])
        with mock.patch.object(decky_door, "whose", side_effect=lambda _: next(answers)):
            self.assertEqual((await self.ask(port))[0], 201)
        self.door._began -= decky_door.STARTING
        began = time.monotonic()
        with mock.patch.object(decky_door, "whose", return_value=None):
            self.assertEqual((await self.ask(port))[0], 502)
        self.assertLess(time.monotonic() - began, 1)

    async def test_a_browsers_question_before_the_question_is_answered(self):
        number, head, _ = await self.ask(
            1,
            method="OPTIONS",
            more="Access-Control-Request-Method: PUT\r\nAccess-Control-Request-Headers: x-a, content-type\r\n",
        )
        self.assertEqual(number, 204)
        self.assertIn("Access-Control-Allow-Headers: x-a, content-type\r\n", head + "\r\n")

    async def test_only_with_the_secret_and_a_whole_question(self):
        port = await self.program()
        self.assertEqual((await self.ask(port, secret="0" * 64))[0], 404)
        for wrong in ("0", "x", "999999", ""):
            self.assertEqual((await self.ask(wrong))[0], 400, wrong)
        reader, _ = await self.say(
            "GET %s/%d/ HTTP/1.1\r\nHost: made.up\r\n\r\n" % (self.address, port)
        )
        self.assertIn(b" 400 ", await reader.read())

    async def test_at_most_so_many_at_once(self):
        with mock.patch.object(decky_door, "TOGETHER", 0):
            self.assertEqual((await self.ask(1))[0], 503)

    async def test_a_closed_door_ends_what_was_open(self):
        port = await self.program()
        reader, _ = await self.say(
            "GET /%s/%d/ws HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\n\r\n"
            % (self.address.rpartition("/")[2], port, self.port)
        )
        await reader.readuntil(b"\r\n\r\n")
        self.door.close()
        self.assertEqual(await asyncio.wait_for(reader.read(), 5), b"")
        with self.assertRaises(OSError):
            await asyncio.open_connection("127.0.0.1", self.port)


class WhoAsksTests(unittest.TestCase):
    def asks(self, text, helper=True):
        return wrapper.needs_door(text, {"has_backend": helper})

    def test_only_a_page_that_names_a_program_on_this_headset(self):
        for text in (
            'fetch("http://localhost:5000/a")',
            "new WebSocket('ws://127.0.0.1:5000')",
            "const HOST = `http://localhost:${PORT}`;",
            'const HOST = "localhost";',
            'var a="localhost",b=5',
        ):
            self.assertTrue(self.asks(text), text)
            self.assertFalse(self.asks(text, helper=False), text)
        for text in (
            'fetch("https://made.up/a")',
            'fetch("http://localhost:8080/json")',
            "'http://127.0.0.1:1337/plugins/Example/a.png'",
            "throw Error('must be \"localhost\" or empty')",
            'test = "localhost|www\\\\."',
        ):
            self.assertFalse(self.asks(text), text)

    def test_the_wrapper_and_the_room_carry_the_mark(self):
        report = {
            "name": "Example",
            "frontend_format": "esm",
            "module_graph": None,
            "has_backend": True,
        }
        for text, marked in (("ws://localhost:5", True), ("nothing", None)):
            files = {"dist/index.js": text.encode()}
            main = wrapper.main_source(files, report, {}, False, wrapper.needs_door(text, report))
            self.assertIs(wrapper.descriptor(main).get("door"), marked)
        rooms = (HERE.parent / "decky_runtime/steam/decky_plugins.py").read_text()
        self.assertIn('"door"', rooms)


class HelperTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_helper_opens_it_only_when_asked_and_ends_it_with_the_plugin(self):
        from decky_runtime import runtime

        adapter = runtime._BackendAdapter.__new__(runtime._BackendAdapter)
        adapter._door = adapter._streams = None
        adapter._told = True  # What moved while it was away. Nothing here.
        adapter._work = types.SimpleNamespace(part=lambda name: None)
        first = await adapter.call("framey_door", {"door": True})
        self.assertEqual(first, await adapter.call("framey_door", {"door": True}))
        json.dumps(first)
        adapter._end_pages()
        with self.assertRaises(OSError):
            await asyncio.open_connection(
                "127.0.0.1", int(first["address"].split(":")[2].split("/")[0])
            )


if __name__ == "__main__":
    unittest.main()
