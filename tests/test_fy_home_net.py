"""What Framey can tell about the home network, from made-up copies of the system's files."""

import errno
import pathlib
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import fy_home_net

ROUTES = """Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT
wlan0\t00000000\t0101A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0
wlan0\t0001A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF\t0\t0\t0
wlan0\t0005A8C0\t0201A8C0\t0003\t0\t0\t600\t00FFFFFF\t0\t0\t0
usb0\t0002A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0
usb0\t0003A8C0\t00000000\t0000\t0\t0\t100\t00FFFFFF\t0\t0\t0
"""
NEIGHBOURS = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.1      0x1         0x2         02:00:00:00:00:01     *        wlan0
192.168.1.40     0x1         0x2         02:00:00:00:00:28     *        wlan0
192.168.1.41     0x1         0x0         02:00:00:00:00:29     *        wlan0
192.168.1.42     0x1         0x2         00:00:00:00:00:00     *        wlan0
"""


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.net, self.networks = pathlib.Path(folder.name, "net"), pathlib.Path(folder.name, "nm")
        self.net.mkdir()
        self.networks.mkdir()
        self.net.joinpath("route").write_text(ROUTES)
        self.net.joinpath("arp").write_text(NEIGHBOURS)
        self.networks.joinpath("7").write_text("[device]\nmanaged=true\nconnection-uuid=home-1\n")
        self.home = fy_home_net.Home(self.net, self.networks)
        numbers = mock.patch.object(
            fy_home_net.socket, "if_nametoindex", {"wlan0": 7, "usb0": 8}.__getitem__
        )
        numbers.start()
        self.addCleanup(numbers.stop)


class OwnAddressTests(Case):
    def test_every_way_to_say_this_headset(self):
        for ip in ("127.0.0.1", "127.9.9.9", "0.0.0.0", "255.255.255.255"):
            self.assertTrue(self.home.own(ip), ip)

    def test_an_address_of_somebody_else(self):
        self.assertFalse(self.home.own("192.0.2.1"))

    def test_an_address_the_headset_gets_later_counts_at_once(self):
        mine = set()

        class Socket:
            def __init__(self, *_):
                pass

            def bind(self, place):
                if place[0] not in mine:
                    raise OSError(errno.EADDRNOTAVAIL, "not mine")

            def close(self):
                pass

        with mock.patch.object(fy_home_net.socket, "socket", Socket):
            self.assertFalse(self.home.own("192.168.1.40"))
            mine.add("192.168.1.40")
            self.assertTrue(self.home.own("192.168.1.40"))

    def test_when_it_cannot_tell_it_says_so(self):
        for error in (errno.EMFILE, errno.EACCES, errno.EPERM):
            with mock.patch.object(fy_home_net.socket, "socket", side_effect=OSError(error, "no")):
                with self.assertRaises(fy_home_net.Unknown):
                    self.home.own("192.168.1.40")


class HomeAddressTests(Case):
    def test_only_addresses_that_homes_use(self):
        for ip in ("192.168.1.40", "10.0.0.7", "172.16.3.4", "172.31.255.1"):
            self.assertTrue(fy_home_net.of_a_home(ip), ip)
        for ip in (
            "8.8.8.8",
            "127.0.0.1",
            "0.0.0.0",
            "169.254.169.254",
            "100.64.0.1",
            "172.32.0.1",
            "224.0.0.251",
            "239.255.255.250",
            "255.255.255.255",
            "::1",
            "fe80::1",
            "::ffff:192.168.1.40",
            "192.168.1.40%wlan0",
            "192.168.1",
            "0300.0250.1.40",
            "3232235816",
            "lamp.local",
            "",
            None,
        ):
            self.assertFalse(fy_home_net.of_a_home(ip), ip)


class PlaceTests(Case):
    def test_a_device_in_the_same_network(self):
        self.assertEqual(
            self.home.place("192.168.1.40"),
            fy_home_net.Place("wlan0", "home-1", True, "02:00:00:00:00:28", None),
        )

    def test_a_device_that_has_not_been_heard_from(self):
        for ip in ("192.168.1.41", "192.168.1.42", "192.168.1.99"):
            place = self.home.place(ip)
            self.assertEqual((place.near, place.hardware), (True, None), ip)

    def test_a_device_behind_another_router(self):
        for ip, router in (("192.168.5.9", None), ("10.0.0.7", "02:00:00:00:00:01")):
            place = self.home.place(ip)
            self.assertEqual((place.near, place.hardware, place.router), (False, None, router), ip)

    def test_the_most_exact_way_is_taken(self):
        self.assertEqual(self.home.place("192.168.2.9").card, "usb0")
        self.assertEqual(self.home.place("192.168.3.9").card, "wlan0", "the exact way is down")
        self.net.joinpath("route").write_text(ROUTES.splitlines()[0] + "\n")
        with self.assertRaises(fy_home_net.NoWay):
            self.home.place("192.168.1.40")

    def test_the_same_address_behind_another_card_is_somebody_else(self):
        lamp = "02:00:00:00:00:28     *        "
        self.net.joinpath("arp").write_text(NEIGHBOURS.replace(lamp + "wlan0", lamp + "vpn0"))
        self.assertIsNone(self.home.place("192.168.1.40").hardware)
        self.assertEqual(self.home.addresses("02:00:00:00:00:28", "wlan0"), [])

    def test_every_router_of_a_card_also_one_without_a_number(self):
        self.assertEqual(
            self.home.routers("wlan0"), {"192.168.1.1": "02:00:00:00:00:01", "192.168.1.2": None}
        )
        self.assertEqual(self.home.routers("usb0"), {})

    def greet(self, answers):
        """What is sent to whom when a router has no number yet."""
        self.net.joinpath("arp").write_text(NEIGHBOURS.replace("192.168.1.1  ", "192.168.1.9  "))
        sent = []

        class Socket:
            def __init__(self, *_):
                self.card = None

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def setblocking(self, _):
                pass

            def setsockopt(self, _, option, value):
                self.card = value

            def sendto(this, data, place):
                sent.append((this.card, data, place[0]))
                if answers and place[0] == "192.168.1.1":
                    self.net.joinpath("arp").write_text(NEIGHBOURS)

        with (
            mock.patch.object(fy_home_net.socket, "socket", Socket),
            mock.patch.object(fy_home_net, "GREETING", 0.05),
        ):
            self.home.greet("wlan0")
            self.home.greet("wlan0")
        return sent

    def test_a_router_without_a_number_is_asked_with_an_empty_packet(self):
        sent = self.greet(True)
        self.assertEqual(self.home.routers("wlan0")["192.168.1.1"], "02:00:00:00:00:01")
        self.assertIn((b"wlan0", b"", "192.168.1.1"), sent)
        self.assertEqual({card for card, *_ in sent}, {b"wlan0"})

    def test_a_silent_router_is_asked_once_in_a_while_not_at_each_request(self):
        sent = self.greet(False)
        self.assertEqual(len(sent), len(self.home.routers("wlan0")))
        self.assertIsNone(self.home.routers("wlan0")["192.168.1.1"])

    def test_nobody_is_asked_when_the_router_is_known(self):
        self.net.joinpath("route").write_text(ROUTES.replace("0201A8C0", "0101A8C0"))
        with mock.patch.object(fy_home_net.socket, "socket", side_effect=AssertionError):
            self.home.greet("wlan0")

    def test_how_addresses_here_begin(self):
        self.assertEqual(self.home.beginning(), "192.168.1.")
        wide = ROUTES.replace("0001A8C0\t00000000", "0000A8C0\t00000000").replace(
            "600\t00FFFFFF", "600\t0000FFFF", 1
        )
        self.net.joinpath("route").write_text(wide)
        self.assertEqual(self.home.beginning(), "192.168.")
        self.net.joinpath("route").write_text(ROUTES.splitlines()[0] + "\n")
        self.assertEqual(self.home.beginning(), "")

    def test_where_a_device_is_now(self):
        self.assertEqual(self.home.addresses("02:00:00:00:00:28", "wlan0"), ["192.168.1.40"])
        self.assertEqual(self.home.addresses("02:00:00:00:00:29", "wlan0"), [])

    def test_no_network_when_the_system_names_none(self):
        self.assertIsNone(self.home.place("192.168.2.9").network, "no file for this one")
        self.networks.joinpath("7").write_text("[device]\nmanaged=true\n")
        self.assertIsNone(self.home.place("192.168.1.40").network)


class DialTests(Case):
    def test_a_connection_is_tied_to_the_card_that_the_answers_are_about(self):
        """Through another card the same address can be somebody else: a VPN with a rule of its own."""
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        with mock.patch.object(self.home, "place", return_value=mock.Mock(card="lo")):
            sock = self.home.dial("127.0.0.1", server.getsockname()[1], 5)
        self.addCleanup(sock.close)
        self.assertEqual(self.home.card(sock), "lo")
        self.assertEqual(self.home.card(server), "")

    def test_a_card_that_is_gone(self):
        with mock.patch.object(self.home, "place", return_value=mock.Mock(card="gone0")):
            with self.assertRaises(OSError):
                self.home.dial("127.0.0.1", 80, 5)


class DamageTests(Case):
    def test_a_file_that_cannot_be_read_is_never_an_empty_answer(self):
        for name, ask in (
            ("route", lambda: self.home.place("192.168.1.40")),
            ("route", lambda: self.home.routers("wlan0")),
            ("arp", lambda: self.home.place("192.168.1.40")),
            ("arp", lambda: self.home.addresses("02:00:00:00:00:28", "wlan0")),
        ):
            kept = self.net.joinpath(name).read_text()
            for damage in (
                "",
                "something else\n",
                kept.replace("192.168.1.40 ", "xx ").replace("0101A8C0", "zz"),
            ):
                self.net.joinpath(name).write_text(damage)
                with self.assertRaises(fy_home_net.Unknown, msg=(name, damage[:20])):
                    ask()
            self.net.joinpath(name).unlink()
            with self.assertRaises(fy_home_net.Unknown):
                ask()
            self.net.joinpath(name).write_text(kept)


if __name__ == "__main__":
    unittest.main()
