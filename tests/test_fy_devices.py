"""One plugin, one device at home, and nothing else. Every made-up device counts what it was asked."""

import hashlib
import json
import os
import pathlib
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures"))

import fy_devices
from fy_home_net import NoWay, Unknown
from made_up_home import LAMP, ME, ROUTER, TV, Device, HomeNet


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = pathlib.Path(folder.name, "home-devices.json")
        self.net, self.lines = HomeNet(), []
        self.devices = self.framey()

    def framey(self):
        """Framey has started again."""
        n = self.net
        return fy_devices.Devices(self.file, home=n, lookup=n.lookup, secure=n.secure, log=self.log)

    def log(self, *words):
        self.lines.append(" ".join(map(str, words)))

    def agree(self, host=LAMP, port=80, scheme="http", pid="switch", key="lamp", **more):
        found = self.devices.look(scheme, host, port)
        self.devices.agree(pid, key, "Living room lamp", found, **more)

    def agree_again(self, found):
        """The person chose anew in the window."""
        self.devices.choose("switch", "lamp", "Living room lamp", found)

    def ask(self, pid="switch", key="lamp"):
        """What the part that makes requests does with a gate, in the same order."""
        gate = self.devices.gate(pid, key)
        scheme, host, port = gate.start()
        for _ in range(5):
            sock = self.net.dial(gate.addresses(self.net.lookup(host))[0], port)
            gate.connected(sock)
            if scheme == "https":
                gate.secured(self.net.secure(sock, host, gate.context()))
            device = self.net.devices[sock.getpeername()[0]]
            device.asked += 1
            if not device.leads_to:
                return "answer"
            scheme, host, port = gate.redirect(*device.leads_to)
        return "in circles"

    def refused(self, code, call=None, *args):
        """Refused with this code, and no device was asked anything."""
        before = self.net.asked()
        with self.assertRaises(fy_devices.Refused) as caught:
            (call or self.ask)(*args)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(self.net.asked(), before, "nothing may be sent")
        for private in (LAMP, TV, ROUTER, ME, "02:00:", "home-1", "Living room"):
            self.assertNotIn(private, str(caught.exception))
        return caught.exception


class AgreementTests(Case):
    def test_an_agreed_device_answers_also_after_framey_started_again(self):
        self.agree()
        self.assertEqual(self.ask(), "answer")
        self.devices = self.framey()
        self.assertEqual(self.ask(), "answer")
        self.assertEqual(self.net.asked(), {LAMP: 2})

    def test_the_first_look_asks_the_device_nothing(self):
        self.agree()
        self.assertEqual(self.net.asked(), {})
        self.assertTrue(all(c.closed for c in self.net.connections))

    def test_without_an_agreement_nothing_is_reached(self):
        self.refused("home_not_allowed")

    def test_another_plugin_or_another_name_has_no_part_in_it(self):
        self.agree()
        self.refused("home_not_allowed", self.ask, "film-night")
        self.refused("home_not_allowed", self.ask, "switch", "server")

    def test_taken_back(self):
        self.agree()
        gate = self.devices.gate("switch", "lamp")
        self.devices.forget("switch", "lamp")
        self.refused("home_not_allowed")
        self.refused("home_not_allowed", gate.start)
        self.refused("home_not_allowed", gate.connected, self.net.dial(LAMP, 80))
        self.devices = self.framey()
        self.refused("home_not_allowed")

    def test_taken_back_while_a_request_notices_a_new_address(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        self.net.devices["192.168.1.77"] = self.net.devices.pop(LAMP)
        gate = self.devices.gate("switch", "lamp")
        gate.addresses(["192.168.1.77"])
        recognise = self.devices._recognise

        def meanwhile(*args):
            self.devices.forget("switch", "lamp")
            return recognise(*args)

        with mock.patch.object(self.devices, "_recognise", meanwhile):
            gate.connected(self.net.dial("192.168.1.77", 80))
        self.assertEqual(self.devices.listed("switch"), [])
        self.assertNotIn("lamp", self.file.read_text())

    def test_a_plugin_whose_folder_was_deleted_by_hand(self):
        self.agree()
        self.agree(pid="film-night")
        self.devices.only_for(lambda pid: pid == "film-night")
        self.refused("home_not_allowed")
        self.assertEqual(self.ask("film-night"), "answer")
        self.assertNotIn("switch", self.file.read_text())

    def test_a_plugin_installed_again_starts_with_nothing(self):
        self.agree()
        self.agree(TV, key="tv")
        self.agree(TV, pid="film-night", key="tv")
        self.devices.forget("switch")
        self.refused("home_not_allowed")
        self.refused("home_not_allowed", self.ask, "switch", "tv")
        self.assertEqual(self.ask("film-night", "tv"), "answer")

    def test_three_devices_for_one_plugin(self):
        for key in ("one", "two", "three"):
            self.agree(key=key)
        self.refused("home_too_many", self.agree)
        self.agree(TV, key="two")
        self.assertEqual(self.ask("switch", "two"), "answer")
        self.assertEqual(self.net.asked(), {TV: 1})

    def test_what_the_person_sees_and_what_the_plugin_learns(self):
        self.agree()
        (row,) = self.devices.listed("switch")
        self.assertEqual(
            (row["key"], row["name"], row["address"], row["port"]),
            ("lamp", "Living room lamp", LAMP, 80),
        )
        self.assertEqual(self.devices.state("switch", "lamp"), "ready")
        self.assertEqual(self.devices.state("switch", "tv"), "not_allowed")

    def test_only_a_look_of_framey_s_own_can_be_agreed_to(self):
        for made_up in ({"address": LAMP}, None, LAMP):
            with self.assertRaises(TypeError):
                self.devices.agree("switch", "lamp", "Lamp", made_up)


class ClosedTests(Case):
    def test_the_headset_itself_is_never_offered(self):
        for host in (ME, "127.0.0.1", "127.8.8.8", "0.0.0.0", "192.168.1.255", "255.255.255.255"):
            self.refused("home_closed", self.devices.look, "http", host, 8080)

    def test_unusual_ways_to_write_an_address(self):
        for host in (
            "127.1",
            "2130706433",
            "0x7f.0.0.1",
            "0177.0.0.1",
            "192.168.1.040",
            "1.2.3.4.5",
            "[::1]",
            "::1",
        ):
            self.net.names[host] = ["127.0.0.1"]
            self.refused("home_closed", self.devices.look, "http", host, 80)

    def test_a_name_that_leads_to_the_headset_or_out_of_the_home(self):
        for ips in (
            ["127.0.0.1"],
            [ME],
            ["8.8.8.8"],
            ["169.254.169.254"],
            ["100.64.0.1"],
            [LAMP, ME],
            [LAMP, "8.8.8.8"],
        ):
            self.net.names["lamp.local"] = ips
            self.refused("home_closed", self.devices.look, "http", "lamp.local", 80)

    def test_an_address_that_became_the_headset_s_own(self):
        self.agree()
        self.net.mine.add(LAMP)
        self.refused("home_closed")

    def test_an_agreement_written_into_the_file_by_hand(self):
        self.agree()
        kept = json.loads(self.file.read_text())
        for ip in ("127.0.0.1", ME, ROUTER):
            mended = json.loads(json.dumps(kept))
            device = mended["plugins"]["switch"]["lamp"]
            device.update(
                port=8080, hardware=self.net.devices.get(ip, self.net.devices[ME]).hardware
            )
            device["networks"]["home-1"]["address"] = ip
            self.file.write_text(json.dumps(mended))
            self.devices = self.framey()
            self.refused("home_closed" if ip != "127.0.0.1" else "home_not_allowed")

    def test_the_router_only_through_its_own_question(self):
        found = self.devices.look("http", ROUTER, 80)
        self.assertTrue(found.router)
        self.refused("home_router", self.devices.agree, "switch", "box", "Router", found)
        self.devices.agree("switch", "box", "Router", found, strict=True)
        self.assertEqual(self.ask("switch", "box"), "answer")

    def test_the_router_s_second_address(self):
        self.net.devices["192.168.1.2"] = Device("02:00:00:00:00:01")
        self.assertTrue(self.devices.look("http", "192.168.1.2", 80).router)

    def test_the_router_s_second_address_while_its_number_is_not_known(self):
        self.net.devices["192.168.1.2"] = Device("02:00:00:00:00:01")
        self.net.heard.clear()
        self.assertTrue(self.devices.look("http", "192.168.1.2", 80).router, "it was asked")

    def test_a_silent_router_makes_the_question_stricter_and_does_not_end_it(self):
        self.net.devices["192.168.1.2"] = Device("02:00:00:00:00:01")
        self.net.heard.clear()
        self.net.silent.add(ROUTER)
        for ip in ("192.168.1.2", LAMP):
            found = self.devices.look("http", ip, 80)
            self.assertEqual((found.router, found.sure, found.strict), (None, False, True))
        self.refused("home_router", self.devices.agree, "switch", "lamp", "Lamp", found)

    def test_the_internet_box_is_off_and_the_lamp_goes_on_working(self):
        self.agree()
        self.net.heard.clear()
        self.net.silent.add(ROUTER)
        self.assertEqual(self.ask(), "answer")
        self.assertEqual(self.net.greeted, [ROUTER])
        self.assertEqual(self.devices.state("switch", "lamp"), "ready")
        self.net.devices[LAMP] = self.net.devices.pop(TV)
        self.refused("home_changed")

    def test_the_router_that_was_silent_answers_and_is_the_device(self):
        """The person made their lamp's box the router later, for example."""
        self.agree()
        self.net.heard.clear()
        self.net.devices[ROUTER].hardware = self.net.devices[LAMP].hardware
        self.refused("home_closed")

    def test_the_router_s_address_in_another_part_of_the_home(self):
        self.net.devices["192.168.178.1"] = Device("02:00:00:00:00:01")
        self.net.far.add("192.168.178.1")
        found = self.devices.look("http", "192.168.178.1", 80)
        self.refused("home_router", self.devices.agree, "switch", "box", "Box", found)

    def test_an_agreed_address_that_became_the_router(self):
        self.agree()
        self.net.gates = {LAMP}
        self.refused("home_closed")

    def test_ports_and_kinds(self):
        for scheme, port in (
            ("ftp", 80),
            ("http", 0),
            ("http", 65536),
            ("http", True),
            ("http", "80"),
            ("file", 80),
        ):
            self.refused("home_closed", self.devices.look, scheme, LAMP, port)


class SameDeviceTests(Case):
    def test_a_new_address_is_followed_by_name(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        self.net.devices["192.168.1.77"] = self.net.devices.pop(LAMP)
        self.net.names["lamp.local"] = ["192.168.1.77"]
        self.assertEqual(self.ask(), "answer")
        self.assertEqual(self.devices.listed("switch")[0]["address"], "192.168.1.77")

    def test_a_new_address_without_a_name_is_not_guessed(self):
        """Some Wi-Fi repeaters show one hardware number for all devices behind them."""
        self.agree()
        self.net.devices["192.168.1.77"] = Device(self.net.devices.pop(LAMP).hardware)
        self.net.heard.add("192.168.1.77")
        gate = self.devices.gate("switch", "lamp")
        self.assertEqual(gate.start()[1], LAMP)
        with self.assertRaises(OSError):
            self.ask()
        self.assertEqual(self.net.asked(), {})

    def test_behind_a_repeater_a_remembered_certificate_tells_them_apart(self):
        self.net.devices[LAMP].certificate = b"made by the lamp"
        self.agree(scheme="https", port=443)
        lamp = self.net.devices.pop(LAMP)
        radio = self.net.devices["192.168.1.61"] = Device(lamp.hardware, b"made by the radio")
        self.net.heard.add("192.168.1.61")
        self.refused("home_certificate")
        self.assertEqual(self.devices.listed("switch")[0]["address"], LAMP, "not remembered")
        del self.net.devices["192.168.1.61"]
        self.net.devices["192.168.1.77"] = lamp
        self.net.heard.add("192.168.1.77")
        self.assertEqual(self.ask(), "answer")
        self.assertEqual(self.devices.listed("switch")[0]["address"], "192.168.1.77")
        self.assertEqual(radio.asked, 0)

    def test_another_device_at_the_address(self):
        self.agree()
        self.net.devices[LAMP] = Device("02:00:00:00:00:99")
        self.refused("home_changed")
        self.assertEqual(self.devices.state("switch", "lamp"), "changed")

    def test_a_name_that_points_to_another_device(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        for ips, code in (
            ([TV], "home_changed"),
            (["8.8.8.8"], "home_changed"),
            ([ME], "home_closed"),
            ([ROUTER], "home_closed"),
            ([LAMP, "8.8.8.8"], "home_changed"),
            ([], "home_unreachable"),
        ):
            self.net.names["lamp.local"] = ips
            self.refused(code)

    def test_a_connection_that_ends_somewhere_else_than_was_checked(self):
        self.agree()
        self.net.really[LAMP] = TV
        self.refused("home_changed")

    def test_a_device_that_cannot_be_recognised(self):
        self.agree()
        with mock.patch.object(self.net, "number", return_value=None):
            self.refused("home_unknown")

    def far_server(self):
        self.net.devices["192.168.5.9"] = Device("02:00:00:00:00:55")
        self.net.far.add("192.168.5.9")
        return self.devices.look("http", "192.168.5.9", 80)

    def test_a_device_behind_a_second_router(self):
        found = self.far_server()
        self.assertFalse(found.sure)
        self.refused("home_router", self.devices.agree, "switch", "lamp", "Server", found)
        self.devices.agree("switch", "lamp", "Server", found, strict=True)
        self.assertEqual(self.ask(), "answer")
        self.net.far.clear()
        self.refused("home_changed")

    def test_another_house_with_the_same_numbers_and_the_same_saved_cable(self):
        self.devices.agree("switch", "lamp", "Server", self.far_server(), strict=True)
        self.net.devices[ROUTER].hardware = "02:00:00:00:00:99"
        self.refused("home_changed")
        self.net.heard.clear()
        self.refused("home_unknown")

    def test_a_connection_through_another_card_such_as_a_vpn(self):
        self.agree()
        self.net.card_used = "vpn0"
        self.refused("home_unknown")
        self.refused("home_unknown", self.devices.look, "http", LAMP, 80)

    def test_near_but_without_a_hardware_number_is_not_offered(self):
        with mock.patch.object(self.net, "number", return_value=None):
            self.refused("home_unknown", self.devices.look, "http", LAMP, 80)

    def test_nobody_there(self):
        self.net.silent.add(LAMP)
        self.refused("home_unreachable", self.devices.look, "http", LAMP, 80)


class EachStepTests(Case):
    """Each step refuses by itself, also when what it looks for happens after the step before."""

    def begun(self, **more):
        self.agree(**more)
        gate = self.devices.gate("switch", "lamp")
        gate.addresses([gate.start()[1]])
        return gate

    def test_the_address_becomes_the_headset_s_own_in_between(self):
        gate, sock = self.begun(), self.net.dial(LAMP, 80)
        self.net.mine.add(LAMP)
        self.refused("home_closed", gate.connected, sock)

    def test_both_ends_of_the_connection_are_the_headset(self):
        gate, sock = self.begun(), self.net.dial(LAMP, 80)
        self.net.me = LAMP
        self.refused("home_closed", gate.connected, sock)

    def test_an_address_that_was_not_checked_before(self):
        self.net.devices["192.168.1.77"] = Device(self.net.devices[LAMP].hardware)
        self.refused("home_changed", self.begun().connected, self.net.dial("192.168.1.77", 80))

    def test_the_device_becomes_the_router_in_between(self):
        gate, sock = self.begun(), self.net.dial(LAMP, 80)
        self.net.devices[ROUTER].hardware = self.net.devices[LAMP].hardware
        self.refused("home_closed", gate.connected, sock)

    def test_addresses_of_the_headset(self):
        self.refused("home_closed", self.begun().addresses, [ME])

    def test_the_network_changes_in_between(self):
        gate = self.begun()
        self.net.id = "hotel"
        self.refused("home_away", gate.addresses, [LAMP])

    def test_a_name_that_leads_into_a_second_network(self):
        """By cable and by Wi-Fi at once: at home, and still another network answers for the name."""
        gate = self.begun()
        self.net.devices["10.0.0.7"], self.net.elsewhere["10.0.0.7"] = Device("02:00:00:00:00:28"), "office"
        self.refused("home_away", gate.addresses, ["10.0.0.7"])
        self.refused("home_away", gate.addresses, [LAMP, "10.0.0.7"])

    def test_the_way_to_the_device_changes_while_connecting(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        self.net.devices["192.168.1.77"] = Device("02:00:00:00:00:28")
        gate = self.devices.gate("switch", "lamp")
        gate.start()
        gate.addresses(["192.168.1.77"])
        sock = self.net.dial("192.168.1.77", 80)
        self.net.elsewhere["192.168.1.77"] = "office"
        self.refused("home_away", gate.connected, sock)

    def test_in_another_network_no_name_is_looked_up(self):
        gate = self.begun()
        self.net.id = "hotel"
        self.refused("home_away", gate.start)

    def test_agreed_anew_while_a_request_notices_a_new_address(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        self.net.devices["192.168.1.77"] = self.net.devices.pop(LAMP)
        gate = self.devices.gate("switch", "lamp")
        gate.addresses(["192.168.1.77"])
        recognise = self.devices._recognise

        def meanwhile(*args):
            with mock.patch.object(self.devices, "_recognise", recognise):
                self.agree(TV)
            return recognise(*args)

        with mock.patch.object(self.devices, "_recognise", meanwhile):
            gate.connected(self.net.dial("192.168.1.77", 80))
        self.assertEqual(self.devices.listed("switch")[0]["address"], TV)

    def test_a_far_router(self):
        self.net.gates.add("192.168.5.1")
        self.net.devices["192.168.5.1"] = Device("02:00:00:00:00:51")
        self.net.far.add("192.168.5.1")
        self.assertTrue(self.devices.look("http", "192.168.5.1", 80).router)

    def test_a_far_device_is_known_by_its_address_only(self):
        for ip in ("192.168.5.9", "192.168.5.10"):
            self.net.devices[ip] = Device("02:00:00:00:00:" + ip[-2:].replace(".", "0"))
            self.net.far.add(ip)
        self.net.names["far.local"] = ["192.168.5.9"]
        self.devices.agree(
            "switch", "lamp", "Far", self.devices.look("http", "far.local", 80), strict=True
        )
        self.net.names["far.local"] = ["192.168.5.10"]
        self.refused("home_changed")

    def test_a_lamp_that_became_the_router_needs_the_stricter_question(self):
        self.agree()
        self.net.gates.add(LAMP)
        self.refused("home_router", self.agree_again, self.devices.look("http", LAMP, 80))


class OneForAllTests(Case):
    def test_two_at_once_get_the_same_devices(self):
        """An install asks from a thread of its own while the window asks as well."""
        host = types.SimpleNamespace(
            CONF=self.devices.file, PLUGINS=self.devices.file.parent, log=lambda *_: None
        )
        load, together, got = fy_devices.Devices._load, threading.Barrier(2), []

        def slow(devices):
            time.sleep(0.1)
            load(devices)

        def ask():
            together.wait(5)
            got.append(fy_devices.of(host))

        with mock.patch.object(fy_devices.Devices, "_load", slow):
            threads = [threading.Thread(target=ask) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(5)
        self.assertIs(got[0], got[1])
        self.assertIs(got[0], host.home_devices)


class NetworkTests(Case):
    def test_in_another_network_nothing_is_even_tried(self):
        self.agree()
        self.net.id, tries = "hotel", len(self.net.connections)
        self.refused("home_away")
        self.assertEqual(len(self.net.connections), tries)
        self.assertEqual(self.devices.state("switch", "lamp"), "away")
        self.net.id = "home-1"
        self.assertEqual(self.ask(), "answer")

    def test_a_place_that_nothing_leads_to(self):
        self.agree()
        with mock.patch.object(self.net, "place", side_effect=NoWay("no way")):
            self.refused("home_away")

    def test_a_network_without_a_name_is_another_one(self):
        self.agree()
        self.net.id = None
        self.refused("home_away")
        self.refused("home_unknown", self.devices.look, "http", LAMP, 80)

    def test_the_same_device_in_a_second_network_after_a_yes(self):
        self.agree()
        self.net.id = "home-2"
        self.net.devices["10.0.0.7"] = self.net.devices.pop(LAMP)
        self.agree_again(self.devices.look("http", "10.0.0.7", 80))
        self.assertEqual(self.ask(), "answer")
        self.net.id = "home-1"
        self.net.devices[LAMP] = self.net.devices.pop("10.0.0.7")
        self.assertEqual(self.ask(), "answer", "the address at home is still known")


class RedirectTests(Case):
    def test_to_itself(self):
        self.net.names["lamp.local"] = [LAMP]
        self.agree("lamp.local")
        lamp = self.net.devices[LAMP]
        for host in ("lamp.local", "LAMP.local.", LAMP):
            lamp.leads_to = ("http", host, 80)
            self.assertEqual(self.ask(), "in circles")

    def test_to_anywhere_else(self):
        self.agree()
        for place in (
            ("http", LAMP, 8080),
            ("https", LAMP, 80),
            ("http", TV, 80),
            ("http", ROUTER, 80),
            ("http", ME, 80),
            ("http", "127.0.0.1", 8080),
            ("https", "example.com", 443),
        ):
            gate = self.devices.gate("switch", "lamp")
            self.refused("redirect_blocked", gate.redirect, *place)


class CertificateTests(Case):
    def setUp(self):
        super().setUp()
        self.lamp = self.net.devices[LAMP]
        self.lamp.certificate = b"made by the lamp"

    def test_one_the_device_made_itself_is_remembered(self):
        found = self.devices.look("https", LAMP, 443)
        self.assertEqual(found.certificate, hashlib.sha256(b"made by the lamp").hexdigest())
        self.agree(scheme="https", port=443)
        self.assertEqual(self.ask(), "answer")

    def test_a_new_one_stops_everything_until_it_is_trusted(self):
        self.agree(scheme="https", port=443)
        self.lamp.certificate = b"another one"
        self.refused("home_certificate")
        self.agree_again(self.devices.look("https", LAMP, 443))
        self.assertEqual(self.ask(), "answer")

    def test_one_that_others_vouch_for_is_checked_as_usual(self):
        self.lamp.known = True
        self.agree(scheme="https", port=443)
        self.assertTrue(self.devices.gate("switch", "lamp").context().check_hostname)
        self.lamp.known = False
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.ask()
        self.assertEqual(self.net.asked(), {})


class Lan(socket.socket):
    """A real connection that looks as if it led to the lamp."""

    def getpeername(self):
        return LAMP, 443

    def getsockname(self):
        return ME, 50000


@unittest.skipUnless(shutil.which("openssl"), "openssl makes the certificates")
class RealConnectionTests(Case):
    def serve(self, name="lamp"):
        """A real server with a certificate it made itself. Returns its port and what it was sent."""
        folder = self.file.parent
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "2",
                "-subj",
                "/CN=" + name,
            ]
            + ["-keyout", folder / "key", "-out", folder / "crt"],
            check=True,
            capture_output=True,
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(folder / "crt", folder / "key")
        server, sent = socket.create_server(("127.0.0.1", 0)), []

        def run():
            while True:
                try:
                    raw = server.accept()[0]
                except OSError:
                    return
                try:
                    with context.wrap_socket(raw, server_side=True) as s:
                        sent.append(s.recv(100))
                        s.sendall(b"light")
                except OSError:
                    pass

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.close)
        self.addCleanup(server.shutdown, socket.SHUT_RDWR)
        return server.getsockname()[1], sent

    def dial(self, port):
        def dial(ip, _, patience=None):
            s = Lan()
            s.settimeout(5)
            s.connect(("127.0.0.1", port))
            return s

        return dial

    def real(self, port):
        self.net.dial = self.dial(port)
        self.net.heard.add(LAMP)
        self.devices = fy_devices.Devices(
            self.file, home=self.net, lookup=self.net.lookup, log=self.log
        )

    def request(self, port):
        gate = self.devices.gate("switch", "lamp")
        _, host, _ = gate.start()
        sock = self.dial(port)(gate.addresses([host])[0], 443)
        try:
            gate.connected(sock)
            sock = gate.context().wrap_socket(sock, server_hostname=host)
            gate.secured(sock)
            sock.sendall(b"on")
            return sock.recv(100)
        finally:
            sock.close()

    def test_a_real_certificate_of_its_own(self):
        port, sent = self.serve()
        self.real(port)
        self.agree(scheme="https", port=443)
        self.assertEqual(self.request(port), b"light")
        self.assertEqual([x for x in sent if x], [b"on"], "the first look sends nothing")

    def test_another_real_certificate_stops_it(self):
        self.real(self.serve()[0])
        self.agree(scheme="https", port=443)
        port, sent = self.serve("another")
        with self.assertRaises(fy_devices.Refused) as caught:
            self.request(port)
        self.assertEqual(caught.exception.code, "home_certificate")
        self.assertEqual([x for x in sent if x], [])


class SlowDeviceTests(Case):
    def test_a_device_that_never_finishes_its_encryption(self):
        ours, theirs = socket.socketpair()
        ours = Lan(fileno=ours.detach())
        ours.settimeout(0.5)
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        over = threading.Event()
        self.addCleanup(over.set)

        def drip():
            theirs.sendall(bytes([22, 3, 3, 64, 0]))
            while not over.wait(0.05):
                try:
                    theirs.sendall(b"\2")
                except OSError:
                    return

        threading.Thread(target=drip, daemon=True).start()
        self.net.heard.add(LAMP)
        self.net.dial = lambda *_: ours
        self.devices = fy_devices.Devices(
            self.file, home=self.net, lookup=self.net.lookup, log=self.log
        )
        with mock.patch.object(fy_devices, "PATIENCE", 0.5):
            began = time.monotonic()
            self.refused("home_unreachable", self.devices.look, "https", LAMP, 443)
        self.assertLess(time.monotonic() - began, 4)

    def test_a_name_with_many_silent_addresses(self):
        self.net.names["many.local"] = ["192.168.1.%d" % n for n in range(100, 120)]
        tried, dial = [], self.net.dial
        self.net.dial = lambda *a: tried.append(a) or dial(*a)
        self.refused("home_unreachable", self.devices.look, "http", "many.local", 80)
        self.assertLessEqual(len(tried), 3)


class NameTests(unittest.TestCase):
    def test_only_the_kind_of_address_that_can_be_recognised_is_looked_up(self):
        """A lamp often has an IPv6 address too. It must not make its name useless."""
        rows = [(2, 1, 6, "", (LAMP, 0)), (2, 1, 6, "", (LAMP, 0))]
        with mock.patch.object(fy_devices.socket, "getaddrinfo", return_value=rows) as asked:
            self.assertEqual(fy_devices._lookup("lamp.local"), [LAMP])
        self.assertIn(socket.AF_INET, asked.call_args.args)


class InDoubtTests(Case):
    def test_what_the_system_does_not_say_means_no(self):
        self.agree()
        for name in ("own", "routers", "place", "card"):
            with mock.patch.object(self.net, name, side_effect=Unknown(name)):
                self.refused("home_unknown")
                self.refused("home_unknown", self.devices.look, "http", LAMP, 80)
            with mock.patch.object(self.net, name, side_effect=RuntimeError("a fault")):
                self.refused("home_unknown")

    def test_a_damaged_file_is_kept_aside_and_means_no(self):
        self.agree()
        whole = self.file.read_text()
        for damage in (
            "",
            "{",
            "[]",
            '{"version":1}',
            whole.replace('"port":80', '"port":"80"'),
            whole.replace("02:00", "zz:00"),
        ):
            self.file.write_text(damage)
            self.devices = self.framey()
            self.refused("home_not_allowed")
        self.agree(TV, key="tv")
        self.assertEqual(self.ask("switch", "tv"), "answer")

    def test_a_file_of_a_newer_framey_is_left_alone(self):
        self.agree()
        newer = self.file.read_text().replace('"version":1', '"version":2')
        self.file.write_text(newer)
        self.devices = self.framey()
        self.refused("home_unknown")
        self.refused("home_unknown", self.agree)
        self.refused("home_unknown", self.devices.forget, "switch")
        self.assertEqual(self.file.read_text(), newer)

    def test_something_that_is_no_file_keeps_nobody_waiting(self):
        for make in (os.mkfifo, os.mkdir, lambda path: os.symlink("/dev/zero", path)):
            make(self.file)
            thread = threading.Thread(
                target=lambda: setattr(self, "devices", self.framey()), daemon=True
            )
            thread.start()
            thread.join(5)
            self.assertFalse(thread.is_alive(), "Framey waits for ever")
            self.refused("home_unknown")
            self.file.rmdir() if self.file.is_dir() else self.file.unlink()

    def test_a_yes_that_could_not_be_saved_is_no_yes(self):
        found = self.devices.look("http", LAMP, 80)
        with mock.patch.object(fy_devices, "write_json_atomic", side_effect=OSError("full")):
            self.refused("home_not_saved", self.devices.agree, "switch", "lamp", "Lamp", found)
        self.refused("home_not_allowed")

    def test_a_no_that_could_not_be_saved_still_holds_now_and_is_said(self):
        self.agree()
        with mock.patch.object(fy_devices, "write_json_atomic", side_effect=OSError("full")):
            self.refused("home_not_saved", self.devices.forget, "switch", "lamp")
            self.refused("home_not_saved", self.devices.forget, "switch", "lamp")
        self.refused("home_not_allowed")
        self.devices.forget("switch", "lamp")
        self.devices = self.framey()
        self.refused("home_not_allowed")

    def test_the_file_is_for_the_person_only_and_the_log_names_nothing_private(self):
        self.agree()
        self.assertEqual(self.file.stat().st_mode & 0o077, 0)
        self.ask()
        self.assertNotIn("192.168", repr(self.devices.look("http", LAMP, 80)))
        self.net.id = "hotel"
        self.refused("home_away")
        for private in (LAMP, "192.168", "02:00:", "home-1", "hotel", "Living room"):
            self.assertNotIn(private, "\n".join(self.lines))


if __name__ == "__main__":
    unittest.main()
