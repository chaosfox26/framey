"""What a plugin may ask of the two ways for large downloads, and who may use plain http: fy_large, on real connections."""

import asyncio
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import fy_backend_requests
import fy_net
import fy_pieces
import fy_sdk
import fy_store
import test_fy_pieces as pieces
from test_fy_download import MB

TOO_LONG = "x" * 9000


class Both(pieces.Case):
    """Each request once as an answer to read and once as a file."""

    async def both(self, url, pid="film", **more):
        """The two outcomes: `ok`, or the code of the refusal."""
        found = []
        for what in ({"do": "open"}, {"do": "download", "to": "x"}):
            try:
                said = await self.ask(pid, url=url, **what, **more)
                if "turn" in said:
                    await self.follow(said, pid)
                found.append("ok")
            except fy_net.NetError as e:
                found.append(e.code)
        return found


class Headers(Both):
    async def test_a_long_sign_in_key(self):
        key = "Bearer " + "k" * 6000
        self.assertEqual(
            await self.both("https://good.test/echo", headers={"Authorization": key}), ["ok", "ok"]
        )
        self.assertEqual(self.server.asked[-1][2]["authorization"], key)
        for headers in ({"A": TOO_LONG}, {"A": "x" * 5000, "B": "x" * 5000}, {"A": "a\nb"}):
            self.assertEqual(
                await self.both("https://good.test/echo", headers=headers), ["bad_request"] * 2
            )
        with self.assertRaises(fy_net.NetError):  # The older way stays as it was.
            await self.ask(url="https://good.test/echo", headers={"Authorization": key})

    async def test_framey_says_its_name_when_the_plugin_says_none(self):
        await self.both("https://good.test/echo")
        self.assertEqual(
            [it[2].get("user-agent") for it in self.server.asked], ["Framey/1.1.0"] * 2
        )
        await self.both("https://good.test/echo", headers={"user-agent": "Film Night 2"})
        self.assertEqual(
            [it[2].get("user-agent") for it in self.server.asked[2:]], ["Film Night 2"] * 2
        )
        await self.ask(url="https://good.test/echo")
        self.assertNotIn("user-agent", self.server.asked[-1][2], "the older way stays as it was")


class PlainHttp(Both):
    async def test_only_a_decky_plugin_may_and_only_to_public_addresses(self):
        self.host.decky.add("music")
        plain = "http://good.test/echo"
        self.assertEqual(await self.both(plain), ["scheme"] * 2)
        self.assertEqual(
            await self.both(plain, decky=True, decky_compat={}),
            ["scheme"] * 2,
            "the page does not decide",
        )
        self.assertEqual(await self.both(plain, "music"), ["ok", "ok"])
        self.server.asked.clear()
        for closed in (
            "home.test/echo",
            "127.0.0.1:8080/json/version",  # /json itself gets Framey's own list: test_window_list.py
            "127.0.0.1:8080/devtools/page/made-up",
            "192.168.1.5/",
            "[::1]/",
            "good.test/to/302/http:~~home.test~echo",
        ):
            self.assertEqual(
                await self.both("http://" + closed, "music"), ["blocked_address"] * 2, closed
            )
        self.assertEqual({it[1][:4] for it in self.server.asked}, {"/to/"})
        with self.assertRaises(fy_net.NetError) as caught:
            await self.ask("music", url=plain)
        self.assertEqual(caught.exception.code, "scheme", "the older way stays as it was")

    async def test_nobody_is_led_from_https_to_http(self):
        self.host.decky.add("music")
        down = "https://good.test/to/302/http:~~good.test~echo"
        self.assertEqual(await self.both(down, "music"), ["redirect_blocked"] * 2)
        up_and_down = "http://good.test/to/302/https:~~good.test~to~302~http:~~good.test~echo"
        self.assertNotIn("ok", await self.both(up_and_down, "music"))
        self.assertEqual(
            await self.both("http://good.test/to/302/https:~~other.test~echo", "music"),
            ["ok", "ok"],
        )


class Places(Both):
    async def test_a_closed_page_gives_its_places_back_although_the_server_sends_a_little(self):
        self.change("SILENT", 0.2, fy_pieces)
        self.change("LOOK", 0.05, fy_pieces)
        for _ in range(fy_pieces.EACH):
            await self.open("drip")
        await asyncio.wait_for(self.calm(), 5)
        self.assertTrue((await self.open("echo"))["done"])

    async def test_a_page_that_goes_on_asking_keeps_it(self):
        self.change("SILENT", 0.3, fy_pieces)
        self.change("LOOK", 0.05, fy_pieces)
        said = await self.open("drip")
        for _ in range(20):
            await asyncio.sleep(0.05)
            await self.ask(do="next", job=said["job"])
        await self.ask(do="stop", job=said["job"])
        await self.calm()

    async def test_whoever_waits_long_for_a_slow_server_is_not_a_closed_page(self):
        self.change("LOOK", 0.02, fy_pieces)
        answer = asyncio.ensure_future(self.open("late"))
        await asyncio.sleep(0.05)
        self.change("SILENT", 0.1, fy_pieces)
        self.assertEqual((await answer)["status"], 200)

    async def test_a_plugin_that_is_turned_off_ends_its_answers(self):
        self.change("LOOK", 0.05, fy_pieces)
        await self.open("drip")
        self.host.off.add("film")
        await asyncio.wait_for(self.calm(), 5)
        self.assertEqual(self.pieces.open, {})

    async def test_a_page_can_end_a_request_that_the_server_has_not_answered(self):
        job = "0123456789abcdef"
        wanted = asyncio.ensure_future(self.open("late", job=job))
        while not self.server.asked:
            await asyncio.sleep(0.01)
        await self.refused(self.ask("music", do="stop", job=job), "gone")
        await self.ask(do="stop", job=job)
        await self.refused(wanted, "cancelled")
        await self.calm()
        self.assertNotEqual((await self.open("file/%d" % MB, job="../x"))["job"], "../x")


class Forms(Both):
    async def test_a_large_form_is_led_to_its_result(self):
        import base64

        size = 300_000
        job = (await self.open("form", method="POST", length=size, timeout=5))["job"]
        for at in range(0, size, 100_000):
            await self.ask(do="give", job=job, b64=base64.b64encode(b"x" * 100_000).decode())
        said = await self.ask(do="head", job=job)
        self.assertTrue(base64.b64decode(said["b64"]).startswith(b"GET 0 "))
        self.assertNotIn("content-length", self.server.asked[-1][2])

    async def test_the_words_of_the_status_come_along(self):
        self.assertEqual((await self.open("status/404"))["reason"], "Not Found")


class Python(Both):
    """The real Requests of the service between the real fy_sdk.download and the real downloads."""

    def setUp(self):
        super().setUp()
        self.host.hostcalls = {"fetch": lambda pid, arg: fy_net.hostcall(self.host, pid, arg)}
        self.worker = types.SimpleNamespace(pid="film", proc=1, host_tasks=set(), lim={})
        self.waiting, self.number = {}, 0
        self.requests = fy_backend_requests.Requests(
            self.host,
            lambda _w, m: self.waiting.pop(m["id"]).set_result(m),
            asyncio.ensure_future,
            lambda _: True,
        )

    async def call(self, op, arg):
        self.number += 1
        answer = self.waiting[self.number] = asyncio.get_running_loop().create_future()
        self.requests.take(self.worker, {"host": op, "id": self.number, "arg": arg})
        said = await answer
        await asyncio.sleep(0.002)  # The way through the pipe.
        if not said["ok"]:
            raise fy_sdk.FrameyApiError(said["error"]["code"], said["error"]["message"])
        return said["result"]

    async def test_six_downloads_leave_room_for_everything_else(self):
        rpc = types.SimpleNamespace(host=self.call, emit=lambda *_: True)
        places = fy_store.dirs("film", self.folder / "home", self.folder / "run")
        run = fy_sdk.build("film", {"version": "1"}, places, None, rpc).download
        running = [
            asyncio.ensure_future(
                run("https://good.test/file/%d?held=yes&n=%d" % (MB, n), "f%d" % n)
            )
            for n in range(6)
        ]
        while len(self.server.asked) < 6:
            await asyncio.sleep(0.01)
        for _ in range(10):
            self.assertEqual(
                (await self.call("fetch", {"url": "https://good.test/echo"}))["status"], 200
            )
        with self.assertRaises(fy_sdk.FrameyApiError) as caught:
            await run("https://good.test/file/5", "seventh")
        self.assertEqual(caught.exception.code, "busy")
        self.server.let_go.set()
        await asyncio.gather(*running)
        self.assertEqual(len(self.lies()), 6)

    async def test_a_backend_cannot_ask_for_news_without_an_end(self):
        said = await self.call(
            "fetch",
            {"do": "download", "url": "https://good.test/file/%d?slow=30" % (2 * MB), "to": "a"},
        )
        watch = {"do": "watch", "job": said["job"], "turn": 10**9}
        asked = [asyncio.ensure_future(self.call("fetch", {**watch, "turn": 0})) for _ in range(60)]
        found = await asyncio.gather(*asked, return_exceptions=True)
        self.assertTrue(any(getattr(it, "code", "") == "busy" for it in found))
        await self.call("fetch", {"do": "end", "job": said["job"]})


if __name__ == "__main__":
    unittest.main()
