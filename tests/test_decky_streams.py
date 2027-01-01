"""decky_streams.py: a plugin's own large files and files from the internet, for its page."""

import asyncio
import errno
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote, urlsplit

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import test_decky_backend_limits as limits
from decky_runtime import wrapper
from decky_runtime.compat import decky_streams

# A helper with eight pages that read a film and stop. Says how many KB of VmData they took.
MEMORY = """
import asyncio, socket, sys, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from decky_runtime.compat import decky_streams
threading.stack_size(1 << 20)
def held():
    lines = open("/proc/self/status").read().splitlines()
    return next(int(line.split()[1]) for line in lines if line.startswith("VmData"))
async def main():
    root = Path(sys.argv[2])
    streams = decky_streams.Streams("made", root / "package", root / "data")
    before, address = held(), streams.address()
    port = int(address.split(":")[2].split("/")[0])
    pages = []
    for _ in range(8):
        reader, writer = await asyncio.open_connection("127.0.0.1", port, limit=1024)
        path = "/" + address.split("/", 3)[3] + "/plugins/made/assets/film.webm"
        writer.write(b"GET %s HTTP/1.1\\r\\nHost: 127.0.0.1:%d\\r\\n\\r\\n" % (path.encode(), port))
        pages.append((await reader.read(1), reader, writer))
    assert len(streams._answering) == 8
    print(held() - before)
asyncio.run(main())
"""
FILM = bytes(range(256)) * 8192  # 2 MiB
NAME = "Made Up!"


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="framey-decky-streams-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.package, self.data = self.root / "package", self.root / "data"
        for path, content in {
            "package/dist/assets/film.webm": FILM,
            "package/dist/index.js": b"code",
            "package/assets/beside.png": b"beside",
            "package/plugin.json": b"{}",
            "package/dist/assets/empty.svg": b"",
            "data/assets/7.jpg": b"cover",
            "secret.txt": b"other",
        }.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(content)
        self.asked, self.told = [], []
        self.loop = asyncio.new_event_loop()  # As in a helper: its loop takes the connections.
        runs = threading.Thread(target=self.loop.run_forever)
        runs.start()
        self.streams = decky_streams.Streams(
            NAME, self.package, self.data, self.told.append, self.web
        )
        for step in (
            self.loop.close,
            runs.join,
            lambda: self.loop.call_soon_threadsafe(self.loop.stop),
            lambda: self.in_loop(self.streams.close),
        ):
            self.addCleanup(step)

    def in_loop(self, work):
        async def run():
            return work()

        return asyncio.run_coroutine_threadsafe(run(), self.loop).result(5)

    def address(self):
        return self.in_loop(self.streams.address)

    def until(self, true, words):
        end = time.monotonic() + 5
        while not self.in_loop(true):
            self.assertLess(time.monotonic(), end, words)
            time.sleep(0.01)

    def reader(self, path="assets/film.webm"):
        """A page that has begun to read and then stops."""
        address = urlsplit(self.address())
        page = socket.create_connection(("127.0.0.1", address.port), 5)
        self.addCleanup(page.close)
        asks = "GET %s/plugins/%s/%s HTTP/1.1\r\nHost: %s\r\n\r\n"
        page.sendall((asks % (address.path, quote(NAME), path, address.netloc)).encode())
        page.recv(100)
        return page

    def web(self, url, take, headers):
        self.asked.append((url, headers))
        take(200, {"content-type": "audio/ogg"}, iter((b"one", b"two")))

    def ask(self, path, method="GET", host=None, secret=None, **headers):
        address = urlsplit(self.address())
        connection = http.client.HTTPConnection("127.0.0.1", address.port, timeout=5)
        self.addCleanup(connection.close)
        if host:
            headers["Host"] = host
        connection.request(method, (secret or address.path) + path, headers=headers)
        reply = connection.getresponse()
        return reply, reply.read()

    def own(self, path, **options):
        return self.ask("/plugins/" + quote(NAME) + "/" + path, **options)


class OwnFiles(Case):
    def test_a_file_larger_than_a_page_may_carry_comes_whole(self):
        reply, body = self.own("assets/film.webm")
        self.assertEqual((reply.status, body == FILM), (200, True))
        self.assertEqual(reply.headers["content-type"], "video/webm")
        self.assertEqual(reply.headers["access-control-allow-origin"], "*")  # Fonts need it.

    def test_the_places_are_deckys(self):
        for path, content in (
            ("assets/beside.png", b"beside"),
            ("dist/assets/empty.svg", b""),
            ("dist/index.js", b"code"),
            ("data/assets/7.jpg", b"cover"),
        ):
            self.assertEqual(self.own(path)[1], content, path)

    def test_a_part_of_it(self):
        for wanted, content in (
            ("bytes=5-9", FILM[5:10]),
            ("bytes=2097150-", FILM[-2:]),
            ("bytes=-3", FILM[-3:]),
            ("bytes=2097150-9999999", FILM[-2:]),
        ):
            reply, body = self.own("assets/film.webm", Range=wanted)
            self.assertEqual((reply.status, body), (206, content), wanted)
        self.assertEqual(reply.headers["content-range"], "bytes 2097150-2097151/2097152")
        self.assertEqual(self.own("assets/film.webm", Range="bytes=2097152-")[0].status, 416)
        self.assertEqual(self.own("assets/film.webm", Range="lines=1-2")[0].status, 200)

    def test_a_part_with_a_senseless_number_is_the_whole(self):
        reply, body = self.own("assets/film.webm", Range="bytes=" + "9" * 5000 + "-")
        self.assertEqual((reply.status, len(body)), (200, len(FILM)))

    def test_only_the_length_is_told_when_only_that_is_asked(self):
        reply, body = self.own("assets/film.webm", method="HEAD")
        self.assertEqual((reply.headers["content-length"], body), (str(len(FILM)), b""))

    def test_nothing_outside_the_plugins_two_folders(self):
        os.symlink(self.root / "secret.txt", self.data / "link.txt")
        os.symlink(self.root, self.package / "dist/assets/up")
        os.mkfifo(self.data / "pipe.txt")
        for path in (
            "data/link.txt",
            "data/pipe.txt",
            "data/assets",
            "assets/up/secret.txt",
            "data/../secret.txt",
            "data/%2e%2e/secret.txt",
            "data/..%2fsecret.txt",
            "data//../../secret.txt",
            "data/assets%2f7.jpg",
            "data/a%00b",
            "plugin.json",
            "package/plugin.json",
            "data/",
            "data",
            "",
        ):
            self.assertEqual(self.own(path)[0].status, 404, path)

    def test_another_plugins_name_is_not_answered(self):
        self.assertEqual(self.ask("/plugins/Other/assets/film.webm")[0].status, 404)

    def test_the_secret_and_the_right_host_are_needed(self):
        path = "/plugins/" + quote(NAME) + "/data/assets/7.jpg"
        for secret in ("/" + "0" * 64, "/x", "/%ff", "/"):
            self.assertEqual(self.ask(path, secret=secret)[0].status, 404)
        self.assertEqual(self.ask(path, host="elsewhere.test")[0].status, 400)
        self.assertEqual(self.ask(path, method="POST")[0].status, 405)

    def test_only_this_computer_can_reach_it(self):
        self.address()
        self.assertEqual(self.streams._listener.getsockname()[0], "127.0.0.1")


class FromTheInternet(Case):
    def test_an_address_goes_through_whole_and_comes_in_pieces(self):
        url = "https://made.up/a b?x=1&y=ü#z"
        reply, body = self.ask("/web?url=" + quote(url, safe=""), Range="bytes=2-", Cookie="no")
        self.assertEqual((reply.status, body), (200, b"onetwo"))
        self.assertEqual(self.asked, [(url, {"range": "bytes=2-"})])  # And never the cookie.

    def test_a_refused_address_is_an_error_for_the_page_only(self):
        def refuse(*_arguments, **_options):
            raise ValueError("That address is not allowed")

        self.streams._fetch = refuse
        self.assertEqual(self.ask("/web?url=x")[0].status, 502)
        self.assertEqual(self.own("data/assets/7.jpg")[1], b"cover")

    def test_an_answer_that_breaks_off_is_no_whole_file(self):
        def breaks(_url, take, headers):
            def pieces():
                yield b"half"
                raise ConnectionError("made up")

            take(200, {}, pieces())  # No length, so only the end says that this is all.

        self.streams._fetch = breaks
        with self.assertRaises(OSError):
            self.ask("/web?url=x")

    def test_a_download_ends_when_the_page_has_gone(self):
        ended = threading.Event()

        def endless(_url, take, headers):
            def pieces():
                while True:
                    yield b"x" * 65536

            try:
                take(200, {}, pieces())
            finally:
                ended.set()

        self.streams._fetch = endless
        address = urlsplit(self.address())
        with socket.create_connection(("127.0.0.1", address.port)) as page:
            page.sendall(b"GET %s/web?url=x HTTP/1.1\r\nHost: %s\r\n\r\n"
                         % (address.path.encode(), address.netloc.encode()))
            page.recv(1000)
            self.assertFalse(ended.is_set())
        self.assertTrue(ended.wait(5))


class ItsLife(Case):
    def test_nothing_listens_before_it_is_asked(self):
        self.assertIsNone(self.streams._listener)
        address = self.address()
        self.assertEqual(self.address(), address)

    def test_closing_ends_the_listener_and_what_is_running(self):
        address = urlsplit(self.address())
        page = self.reader()
        self.in_loop(self.streams.close)
        while page.recv(1 << 20):
            pass
        self.until(lambda: not self.streams._live, "nothing runs any more")
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", address.port), 1)

    def test_without_file_handles_it_tries_again_after_a_moment(self):
        address, tries = urlsplit(self.address()), []
        real = self.streams._listener

        def accept():
            tries.append(True)
            raise OSError(errno.EMFILE, "made up")

        full = mock.Mock(wraps=real, accept=accept, fileno=real.fileno)
        self.in_loop(lambda: setattr(self.streams, "_listener", full))
        page = socket.create_connection(("127.0.0.1", address.port), 5)
        self.addCleanup(page.close)
        time.sleep(0.5)
        self.assertTrue(tries)
        self.assertLess(len(tries), 5, "it must not ask without a pause")
        self.in_loop(lambda: setattr(self.streams, "_listener", real))
        self.assertEqual(self.own("data/assets/7.jpg")[1], b"cover")

    def test_more_than_fit_wait_for_their_turn(self):
        address = urlsplit(self.address())
        with mock.patch.object(decky_streams, "HEAD_WAIT", 1):
            silent = [socket.create_connection(("127.0.0.1", address.port)) for _ in range(20)]
            for page in silent:
                self.addCleanup(page.close)
            time.sleep(0.2)
            self.assertLessEqual(len(self.streams._live), decky_streams.TOGETHER)
            for page in silent:
                page.close()
            self.assertEqual(self.own("data/assets/7.jpg")[1], b"cover")


class WhatFrameyHears(Case):
    def threads(self):
        return {thread.name for thread in threading.enumerate()}

    def test_running_answers_are_work_and_a_silent_connection_is_not(self):
        silent = socket.create_connection(("127.0.0.1", urlsplit(self.address()).port))
        self.addCleanup(silent.close)
        pages = [self.reader(), self.reader()]
        self.until(lambda: self.told == [1, 2], "two are reading")
        for page in pages:
            page.close()
        self.until(lambda: self.told[-1] == 0, "nobody reads any more")

    def test_no_thread_waits_when_nobody_reads(self):
        before = self.threads()
        self.own("data/assets/7.jpg")
        self.until(lambda: not self.streams._live, "it has ended")
        for _ in range(100):  # The last one says so just before it ends.
            if self.threads() == before:
                break
            time.sleep(0.01)
        self.assertEqual(self.threads(), before)

    def test_an_answer_from_the_internet_leaves_no_thread_either(self):
        rested = []
        net = mock.Mock(rest=lambda: rested.append(True))
        fetch = decky_streams._Internet()
        with mock.patch.object(decky_streams, "core_part", return_value=net):
            net.stream.side_effect = [None, OSError]
            fetch("one", None, {})
            with self.assertRaises(OSError):
                fetch("two", None, {})
        self.assertEqual(rested, [True, True])

    def test_a_download_that_cannot_begin_leaves_nothing_counted(self):
        net, fetch = mock.Mock(), decky_streams._Internet()
        with mock.patch.object(decky_streams, "core_part", side_effect=[OSError("made up"), net]):
            with self.assertRaises(OSError):
                fetch("one", None, {})
            fetch("two", None, {})
        net.rest.assert_called_once()

    def test_eight_readers_take_little_of_the_plugins_memory(self):
        told = subprocess.run(
            [sys.executable, "-B", "-c", MEMORY, str(limits.ROOT), str(self.root)],
            capture_output=True, text=True, timeout=60, check=True,
        )
        self.assertLess(int(told.stdout), 8 * 1024, "KB for eight readers")


class WhoNeedsIt(unittest.TestCase):
    def mark(self, source, files=(), backend=True):
        """Whether a made-up package's page is told to ask, as its main.js says it."""
        files = {"dist/index.js": source.encode(), **{path: b"x" * 9 for path in files}}
        report = {
            "name": NAME,
            "version": "1",
            "sha256": "0" * 64,
            "note": "",
            "frontend_format": "esm",
            "module_graph": {},
            "has_backend": backend,
            "administrator": "",
        }
        page = wrapper.texts(report, files, "made", {})["main.js"]
        return json.loads(page.partition("mount(container, ")[2].partition(");\n")[0]).get("streams")

    def test_only_a_page_that_names_such_a_file_asks_for_an_address(self):
        own = "'http://127.0.0.1:1337/plugins/" + NAME + "/"
        film = ("dist/assets/film.webm",)
        self.assertTrue(self.mark(own + "assets/film.webm'", film))
        self.assertTrue(self.mark(own + "data/assets'"))
        self.assertTrue(self.mark("api.getExternalResourceURL(url)"))
        self.assertIsNone(self.mark("'nothing of the kind'", film))
        # Framey itself serves them, so this holds without a helper too.
        self.assertTrue(self.mark(own + "assets/film.webm'", film, backend=False))

    def test_a_sound_beside_the_script_is_found(self):
        """Some plugins ask where their script lies and add the name of the sound."""
        source = "const place = import.meta.url.replace('index.js', ''); new Audio(place + 'alarm.mp3')"
        self.assertTrue(self.mark(source, ("dist/alarm.mp3",)))
        self.assertIsNone(self.mark("const mode = import.meta.env"))
        page = wrapper.with_its_place(source, NAME)
        self.assertIn('= "http://127.0.0.1:1337/plugins/%s/dist/index.js".replace' % NAME, page)

    def test_a_small_picture_is_already_in_the_page(self):
        picture = {"path": "dist/assets/a.png", "bytes": 60, "width": 1, "height": 1}
        with mock.patch.object(wrapper, "build_png_asset_map") as found:
            found.return_value = {"dist/assets/a.png": "data:"}, {"included": [picture], "omitted": []}
            source = "'http://127.0.0.1:1337/plugins/" + NAME + "/assets/a.png'"
            self.assertIsNone(self.mark(source, ("dist/assets/a.png",)))


class ThroughTheHelper(limits.ImportedCase):
    async def test_a_plugins_helper_serves_its_page_and_ends_it_with_itself(self):
        idle = "class Plugin:\n    async def ping(self):\n        return True\n"
        self.install("one", idle)  # A lasting _main would be work of its own.
        shutil.copy(limits.ROOT / "fy_net.py", self.root / "worker")
        reply = await self.supervisor.call("one", "framey_streams", {"streams": True})
        address = urlsplit(reply["address"])

        def get(path):
            connection = http.client.HTTPConnection("127.0.0.1", address.port, timeout=5)
            try:
                connection.request("GET", address.path + path)
                answer = connection.getresponse()
                return answer.status, answer.read()
            finally:
                connection.close()

        status, body = await asyncio.to_thread(get, "/plugins/Example/dist/index.js")
        self.assertEqual(status, 200)
        self.assertTrue(body)
        # The real rules of fy_net: this computer is not a place on the internet.
        self.assertEqual((await asyncio.to_thread(get, "/web?url=https%3A%2F%2F127.0.0.1%2F"))[0], 502)
        self.assertTrue(await self.call("one", "ping"))

        async def until(true):
            for _ in range(500):
                if true():
                    return
                await asyncio.sleep(0.01)
            self.fail("not within 5 seconds")

        worker, memory = self.supervisor._ws["one"], self.supervisor.memory.shares
        await until(lambda: not memory._works_alone(worker))  # So it is rested in its turn.
        for folder in {path.parent for path in self.root.rglob("dist/index.js")}:
            (folder / "film.webm").write_bytes(FILM * 8)
        reader, writer = await asyncio.open_connection("127.0.0.1", address.port, limit=1024)
        asks = "GET %s/plugins/Example/dist/film.webm HTTP/1.1\r\nHost: %s\r\n\r\n"
        writer.write((asks % (address.path, address.netloc)).encode())
        await until(lambda: worker.open == 1)
        self.assertFalse(self.supervisor._quiet(worker), "a film that runs is work")
        writer.close()
        await until(lambda: worker.open == 0 and not memory._works_alone(worker))
        await self.supervisor.shutdown()
        with self.assertRaises(OSError):
            await asyncio.to_thread(get, "/")


if __name__ == "__main__":
    unittest.main()
