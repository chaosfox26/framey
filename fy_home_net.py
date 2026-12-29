"""What the system knows about the home network: which addresses are the headset's own, where the
routers are, and by which hardware number and saved connection a device can be known again.

The only file that reads the system's own files about this. It keeps nothing, so an address that
the headset gets a moment later counts at once. Only `dial` and `greet` reach out. What it cannot tell raises
Unknown, because an empty answer would look like "not the headset" or "not a router".
IPv4 only: the hardware numbers of IPv6 devices are in no file.
"""

import dataclasses
import errno
import ipaddress
import re
import socket
import struct
import time
from pathlib import Path

HOMES = tuple(map(ipaddress.IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
HARDWARE = re.compile(r"(?!00:00:00:00:00:00)(?:[0-9a-f]{2}:){5}[0-9a-f]{2}")
UP, ROUTER, ANSWERED = 0x1, 0x2, 0x2
GREETING = 0.5  # Seconds a router has to answer. One that is there takes a few thousandths.
REST = 30.0  # Seconds until a silent one is asked again, so that requests do not wait each time.


class Unknown(Exception):
    """The system did not say. Whoever asked must refuse."""


class NoWay(Unknown):
    """Nothing leads there from here."""


@dataclasses.dataclass(frozen=True)
class Place:
    """Where an address is, seen from the headset."""

    card: str  # The network card that leads there.
    network: str | None  # The saved connection.
    near: bool  # In the same network. Otherwise a router stands in between.
    hardware: str | None  # Only for a near one that has answered.
    router: str | None  # The hardware number of the router in between, if it has answered.


def of_a_home(ip):
    """An address of the kind that homes give out, in the usual way of writing it."""
    try:
        a = ipaddress.IPv4Address(ip) if isinstance(ip, str) else None
    except ValueError:
        return False
    return a is not None and any(a in home for home in HOMES)


class Home:
    def __init__(self, net="/proc/net", networks="/run/NetworkManager/devices"):
        self._net, self._networks = Path(net), Path(networks)
        self._greeted = {}  # {card: when its silent router was asked last}

    def own(self, ip):
        """Is this the headset itself? Only its own addresses can be bound, second ones included,
        and those that mean everybody. Nothing is sent."""
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind((ip, 0))
            return True
        except OSError as e:
            if e.errno == errno.EADDRNOTAVAIL:
                return False
            raise Unknown("own addresses") from None
        finally:
            if s is not None:
                s.close()

    def _rows(self, name, title, read):
        try:
            lines = (self._net / name).read_text("ascii").splitlines()
            if not lines or not lines[0].startswith(title):
                raise ValueError
            return [read(line.split()) for line in lines[1:] if line.strip()]
        except (OSError, ValueError, IndexError):
            raise Unknown(name) from None

    def _routes(self):
        """(card, network, router or None) for each way that is up, the most exact first."""

        def read(row):
            to, router, mask = (
                str(ipaddress.IPv4Address(struct.pack("=I", int(row[i], 16)))) for i in (1, 2, 7)
            )
            flags = int(row[3], 16)
            network = ipaddress.IPv4Network("%s/%s" % (to, mask))
            return row[0], network, router if flags & ROUTER else None, flags & UP, int(row[6])

        rows = [row for row in self._rows("route", "Iface", read) if row[3]]
        return [row[:3] for row in sorted(rows, key=lambda row: (-row[1].prefixlen, row[4]))]

    def _neighbours(self, card):
        """{address: hardware number} of the devices that have answered through this card."""

        def read(row):
            return str(ipaddress.IPv4Address(row[0])), int(row[2], 16), row[3].lower(), row[5]

        rows = self._rows("arp", "IP address", read)
        return {
            ip: number
            for ip, flags, number, behind in rows
            if flags & ANSWERED and HARDWARE.fullmatch(number) and behind == card
        }

    def _network(self, card):
        """The system's own id of the saved connection that this card uses, or None."""
        try:
            text = (self._networks / str(socket.if_nametoindex(card))).read_text("utf-8")
        except (OSError, ValueError):
            return None
        found = re.search(r"^connection-uuid=([\w-]{1,64})$", text, re.M)
        return found[1] if found else None

    def place(self, ip):
        to = ipaddress.IPv4Address(ip)
        for card, network, router in self._routes():
            if to in network:
                known = self._neighbours(card)
                near = router is None
                return Place(
                    card,
                    self._network(card),
                    near,
                    known.get(ip) if near else None,
                    None if near else known.get(router),
                )
        raise NoWay("no way there")

    def beginning(self):
        """How the addresses here begin, such as "192.168.1.", so that less has to be typed."""
        routes = self._routes()
        card = next((card for card, network, _ in routes if network.prefixlen == 0), None)
        for behind, network, router in routes:
            if behind == card and router is None and network.prefixlen < 32:
                known = str(network.network_address).split(".")[: network.prefixlen // 8]
                return "".join(part + "." for part in known)
        return ""

    def routers(self, card):
        """{address: hardware number, or None if it has not been heard from} behind this card."""
        known = self._neighbours(card)
        return {to: known.get(to) for behind, _, to in self._routes() if to and behind == card}

    def greet(self, card):
        """Nobody may have spoken to the router yet. One empty packet makes the system learn its number."""
        silent = [ip for ip, number in self.routers(card).items() if number is None]
        now = time.monotonic()
        if not silent or now - self._greeted.get(card, -REST) < REST:
            return
        self._greeted[card] = now
        for ip in silent:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.setblocking(False)
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, card.encode())
                    s.sendto(b"", (ip, 9))  # Port 9 is the one for what nobody has to read.
            except OSError:
                pass
        while None in self.routers(card).values():
            if time.monotonic() - now > GREETING:
                return
            time.sleep(0.01)
        self._greeted.pop(card, None)

    def addresses(self, hardware, card):
        return [ip for ip, number in self._neighbours(card).items() if number == hardware]

    def dial(self, ip, port, patience):
        """A connection through the card that `place` names. The system may choose another by itself:
        a VPN can have a rule of its own, which is in none of these files. Needs no rights."""
        card = self.place(ip).card
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(patience)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, card.encode())
            s.connect((ip, port))
            return s
        except BaseException:
            s.close()
            raise

    def card(self, sock):
        """The card a connection is tied to, or nothing."""
        name = sock.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16)
        return name.split(b"\0")[0].decode()
