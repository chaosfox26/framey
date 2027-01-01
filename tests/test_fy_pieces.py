"""Answers of any size for a plugin's page, piece by piece, over real connections: fy_pieces."""

import asyncio
import base64
import hashlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import fy_net
import fy_pieces
import test_fy_download as files
from test_fy_download import KB, MB, net


class Case(files.Case):
    def setUp(self):
        super().setUp()
        self.pieces = self.host.pieces = fy_pieces.Pieces(self.host)

    async def open(self, path, pid="film", host="good.test", **more):
        return await self.ask(pid, do="open", url="https://%s/%s" % (host, path), **more)

    async def rest(self, said, pid="film"):
        got = [base64.b64decode(said["b64"])]
        while not said["done"]:
            said = await self.ask(pid, do="next", job=said["job"])
            got.append(base64.b64decode(said["b64"]))
        return got

    async def calm(self):
        """Every place is free again."""
        for _ in range(200):
            if not self.pieces.turns._has:
                return
            await asyncio.sleep(0.01)
        self.fail("a place was never given back")


class Answers(Case):
    async def test_a_small_answer_is_there_with_the_first_question(self):
        said = await self.open("echo")
        self.assertEqual(said["status"], 200)
        self.assertTrue(base64.b64decode(said["b64"]).startswith(b"GET 0 "))
        self.assertEqual(
            b"".join((await self.rest(said))[1:]), b""
        )  # Its end may be known a moment later.
        self.assertEqual(said["headers"]["x-own"], "yes")
        self.assertNotIn("set-cookie", said["headers"])
        self.assertEqual(self.pieces.open, {})
        await self.calm()

    async def test_an_answer_that_has_ended_needs_no_second_question(self):
        answer = fy_pieces.Answer("film", None)
        answer.head, answer._has = {"status": 200}, bytearray(b"hi")
        answer.run(lambda it: None)
        self.assertEqual(await answer.answered(), {"status": 200, "b64": "aGk=", "done": True})

    async def test_the_end_may_come_after_everything_is_there(self):
        said = await self.open("tail")
        self.assertEqual((base64.b64decode(said["b64"]), said["done"]), (b"all of it", False))
        last = asyncio.ensure_future(self.ask(do="next", job=said["job"]))
        await asyncio.sleep(0.05)
        self.assertFalse(
            last.done()
        )  # It waits for news, so that nobody has to ask again and again.
        self.server.let_go.set()
        last = await last
        self.assertEqual((last["b64"], last["done"]), ("", True))
        self.assertEqual(self.pieces.open, {})
        await self.calm()

    async def test_a_large_one_comes_whole_in_small_pieces(self):
        got = await self.rest(await self.open("file/%d" % (5 * MB)))
        self.assertEqual(b"".join(got), net.content(5 * MB))
        self.assertLessEqual(max(map(len, got)), fy_pieces.PIECE)
        await self.calm()

    async def test_the_server_waits_while_nobody_asks(self):
        said = await self.open("file/%d" % (40 * MB))
        await asyncio.sleep(0.3)
        answer = self.pieces.open[said["job"]]
        self.assertLess(len(answer._has), fy_pieces.PIECE + 64 * KB + 1)
        await self.ask(do="stop", job=said["job"])
        await self.calm()
        await self.refused(self.ask(do="next", job=said["job"]), "gone")

    async def test_whoever_forgets_it_gives_the_place_back(self):
        self.change("SILENT", 0.1, fy_pieces)
        said = await self.open("file/%d" % (40 * MB))
        await self.calm()
        await self.refused(self.rest(said), "gone")
        await self.open("file/10")
        await asyncio.sleep(0.3)
        self.assertEqual(self.pieces.open, {})

    async def test_a_break_in_the_middle_is_an_error_and_no_short_answer(self):
        said = await self.open("file/%d?break=%d" % (MB, 300 * KB))
        await self.refused(self.rest(said), "network")

    async def test_every_method_and_no_other(self):
        for method in ("GET", "POST", "PUT", "patch", "DELETE"):
            got = b"".join(await self.rest(await self.open("echo", method=method, body="hello")))
            self.assertTrue(got.startswith(("%s 5 " % method.upper()).encode()), got)
        head = await self.open("file/%d" % MB, method="HEAD")
        self.assertEqual(head["headers"]["content-length"], str(MB))
        self.assertEqual(b"".join(await self.rest(head)), b"")
        await self.refused(self.open("echo", method="TRACE"), "bad_request")

    async def test_a_large_body_goes_out_in_pieces(self):
        body = net.content(MB)
        job = (
            await self.open(
                "echo", method="POST", length=len(body), headers={"Content-Type": "image/png"}
            )
        )["job"]
        for at in range(0, len(body), 128 * KB):
            piece = base64.b64encode(body[at : at + 128 * KB]).decode()
            await self.ask(do="give", job=job, b64=piece)
        got = b"".join(await self.rest(await self.ask(do="head", job=job))).decode()
        self.assertEqual(got, "POST %d %s image/png" % (MB, hashlib.sha256(body).hexdigest()))

    async def test_a_body_that_is_longer_than_it_said_or_stops(self):
        job = (await self.open("echo", method="POST", length=4))["job"]
        await self.refused(
            self.ask(do="give", job=job, b64=base64.b64encode(b"12345").decode()), "bad_request"
        )
        self.change("SILENT", 0.1, fy_pieces)
        job = (await self.open("echo", method="POST", length=4))["job"]
        await self.refused(self.ask(do="head", job=job), "gone")
        for length in (-1, "4", True):
            await self.refused(self.open("echo", method="POST", length=length), "bad_request")
        await self.calm()

    async def test_a_large_body_is_not_sent_to_a_second_address(self):
        for where in ("good", "other"):
            job = (await self.open("to/307/https:~~%s.test~echo" % where, method="POST", length=4))[
                "job"
            ]
            await self.ask(do="give", job=job, b64=base64.b64encode(b"1234").decode())
            await self.refused(self.ask(do="head", job=job), "redirect_blocked")


class Rules(Case):
    async def test_addresses_at_home_stay_closed(self):
        for path, host in (
            ("echo", "home.test"),
            ("echo", "127.0.0.1"),
            ("to/302/https:~~home.test~echo", "good.test"),
        ):
            await self.refused(self.open(path, host=host), "blocked_address")
        await self.refused(self.ask(do="open", url="http://good.test/echo"), "scheme")
        await self.refused(self.ask(do="open", url="home://lamp/x"), "home_not_allowed")
        await self.calm()

    async def test_another_plugin_cannot_read_it(self):
        said = await self.open("file/%d" % MB)
        for do in ("next", "stop", "give", "head"):
            await self.refused(self.ask("music", do=do, job=said["job"], b64=""), "gone")
        self.assertEqual(sum(map(len, await self.rest(said))), MB)

    async def test_one_plugin_cannot_take_all_places(self):
        opened = [await self.open("file/%d" % (9 * MB)) for _ in range(fy_pieces.EACH)]
        fifth = asyncio.ensure_future(self.open("echo"))
        await asyncio.sleep(0.05)
        self.assertFalse(fifth.done())
        await self.rest(await self.open("echo", "music"), "music")
        await self.ask(do="stop", job=opened[0]["job"])
        await self.rest(await fifth)
        for said in opened[1:]:
            await self.ask(do="stop", job=said["job"])
        await self.calm()

    async def test_a_missing_part_is_said(self):
        self.host.use = lambda name: None
        await self.refused(self.open("echo"), "unavailable")
        self.assertEqual(
            (await fy_net.fetch(self.host, {"pid": "film", "do": "next", "job": "1"}))["code"],
            "unavailable",
        )


if __name__ == "__main__":
    unittest.main()
