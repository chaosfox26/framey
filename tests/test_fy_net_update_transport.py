import pathlib
import socket
import sys
import types
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import fy_fetch


class PinnedUpdateTransportSocketLifetime(unittest.TestCase):
    def setUp(self):
        self.host = types.SimpleNamespace(PINS={}, GITHUB=(), FETCH_S=2)

    def fetch(self, response, **kwargs):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        server.sendall(response)
        server.shutdown(socket.SHUT_WR)
        addresses = ["93.184.216.34"]

        def connected(*given):
            given[-1].append(client)  # As the real one does, so that a time limit can cut it.
            return client

        connect = mock.Mock(side_effect=connected)
        network = types.SimpleNamespace(_resolve=mock.Mock(return_value=addresses), _connect=connect)
        self.host.use = lambda name: network
        with mock.patch.object(urllib.request, "getproxies", return_value={}):
            result = fy_fetch.fetch(self.host, "https://metadata.example/releases/latest", **kwargs)
        self.assertEqual(connect.call_args.args[:4], ("https", "metadata.example", 443, addresses))
        self.assertEqual(client.fileno(), -1)
        return result

    def test_content_length_completion_does_not_reuse_the_closed_raw_socket(self):
        self.assertEqual(self.fetch(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}"), b"{}")

    def test_empty_content_length_response_completes(self):
        self.assertEqual(self.fetch(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"), b"")

    def test_content_length_completion_preserves_progress_and_the_size_limit(self):
        payload = b"x" * 65537
        response = b"HTTP/1.1 200 OK\r\nContent-Length: 65537\r\nConnection: close\r\n\r\n" + payload
        progress = []
        self.assertEqual(self.fetch(response, limit=len(payload), progress=lambda n, total: progress.append((n, total))), payload)
        self.assertEqual(progress[-1], (len(payload), len(payload)))
        self.assertGreaterEqual(len(progress), 2)
        with self.assertRaisesRegex(ValueError, "download too large"):
            self.fetch(response, limit=len(payload) - 1)

    def test_declared_content_length_that_closes_early_is_refused(self):
        response = b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\nConnection: close\r\n\r\nabc"
        with self.assertRaisesRegex(ValueError, "download incomplete"):
            self.fetch(response)

    def test_expired_total_deadline_is_still_refused(self):
        values = iter((0, 3))
        clock = mock.patch.object(fy_fetch, "time", types.SimpleNamespace(monotonic=lambda: next(values)))
        clock.start()
        self.addCleanup(clock.stop)
        response = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}"
        with self.assertRaisesRegex(TimeoutError, "download too slow"):
            self.fetch(response)

    def test_close_delimited_response_completes(self):
        self.assertEqual(self.fetch(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nhello"), b"hello")

    def test_a_response_without_a_length_that_is_cut_at_the_time_limit_is_not_called_complete(self):
        """The cut looks like the server's own end, and a half file would have passed for a whole one."""
        limits = iter((5, 0.2, 5))  # For the whole download, for the cut, and for connecting.
        host = type("Host", (), {"PINS": {}, "GITHUB": (), "FETCH_S": property(lambda _: next(limits))})
        self.host, real = host(), socket.socket.shutdown
        still_open = lambda end, how: None if how == socket.SHUT_WR else real(end, how)
        with (
            mock.patch.object(socket.socket, "shutdown", still_open),
            self.assertRaisesRegex(TimeoutError, "download too slow"),
        ):
            self.fetch(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nhel")

    def test_chunked_response_completes(self):
        response = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n5\r\nhello\r\n0\r\n\r\n"
        self.assertEqual(self.fetch(response), b"hello")
