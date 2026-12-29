"""fy_net.stream: an answer of any size in pieces, under the same rules as every other download."""

import gc
import sys
import threading
import unittest
import weakref
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_net
import test_fy_net as net


class Streams(net.Base):
    def stream(self, path, host="good.test", take=None, claim=net.PUBLIC, **options):
        seen = []

        def keep(status, headers, pieces):
            seen.append((status, headers, [bytes(piece) for piece in pieces]))

        options.setdefault("resolver", self.resolver)
        options.setdefault("opener", net.local_opener(self.port, claim))
        fy_net.stream("https://" + host + path, take or keep, **options)
        return seen[0] if seen else None

    def refused(self, *arguments, **options):
        with self.assertRaises(fy_net.NetError) as caught:
            self.stream(*arguments, **options)
        return caught.exception.code

    def test_a_large_answer_comes_in_pieces_and_whole(self):
        status, headers, pieces = self.stream("/big")
        self.assertEqual((status, headers["content-length"]), (200, str(len(net.BIG))))
        self.assertEqual(b"".join(pieces), net.BIG)
        self.assertGreater(len(net.BIG), fy_net.INLINE_MAX)
        self.assertLessEqual(max(map(len, pieces)), 65536)

    def test_a_cookie_is_not_handed_over(self):
        _, headers, _ = self.stream("/ok")
        self.assertNotIn("set-cookie", headers)

    def test_the_wanted_part_is_asked_for(self):
        self.stream("/ok", headers={"Range": "bytes=5-"})
        self.assertEqual(self.server.log[0][2]["range"], "bytes=5-")

    def test_addresses_at_home_and_on_this_computer_are_refused(self):
        for host in ("loop.test", "priv.test", "mixed.test", "ll.test", "127.0.0.1", "[::1]"):
            self.assertEqual(self.refused("/ok", host=host), "blocked_address", host)
        self.assertEqual(self.refused("/ok", claim="10.0.0.1"), "blocked_address")
        self.assertEqual(self.server.log, [])

    def test_only_https(self):
        with self.assertRaises(fy_net.NetError) as caught:
            fy_net.stream("http://good.test/ok", self.fail)
        self.assertEqual(caught.exception.code, "scheme")

    def test_a_redirect_is_followed_under_the_same_rules(self):
        self.assertEqual(self.stream("/to/302/https:~~other.test~ok")[0], 200)
        self.assertEqual(self.refused("/to/302/https:~~priv.test~ok"), "blocked_address")
        self.assertEqual(self.refused("/to/302/http:~~good.test~ok"), "redirect_blocked")
        self.assertEqual(self.refused("/self"), "redirect_blocked")

    def test_a_server_that_falls_silent_ends_it(self):
        with mock.patch.object(fy_net, "STREAM_SILENT", 0.1):
            self.assertEqual(self.refused("/drip"), "timeout")

    def test_the_answer_itself_may_take_longer_than_getting_there(self):
        count = []

        def take(_status, _headers, pieces):
            for piece in pieces:
                count.append(piece)
                if len(count) == 5:
                    return

        self.stream("/drip", timeout=1, take=take)
        self.assertEqual(len(count), 5)

    def test_connections_of_a_moment_share_one_set_of_certificates(self):
        first = fy_net._certificates()
        self.assertIs(fy_net._certificates(), first)
        gone = weakref.ref(first)
        del first
        gc.collect()
        self.assertIsNone(gone(), "kept only while a connection has it")

    def test_after_a_rest_no_thread_waits_and_the_next_download_works(self):
        for _ in range(2):
            self.assertEqual(self.stream("/ok")[0], 200)
            waiting = [one for one in threading.enumerate() if one.name.startswith("fy-dns")]
            self.assertTrue(waiting)
            fy_net.rest()
            for one in waiting:
                one.join(5)
                self.assertFalse(one.is_alive())


if __name__ == "__main__":
    unittest.main()
