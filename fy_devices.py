"""Remembers which device at home a person lets one plugin use, and checks at each request that it is
still that device, in that network. Owns ~/.config/framey/home-devices.json.

    look(scheme, host, port)      what is there? For the question to the person. Asks it nothing.
    agree(pid, key, name, found)  the person said yes to what `look` found
    also_here, trust, forget      yes to a second network or a new certificate; taken back
    gate(pid, key)                goes along with one request, see Gate
    listed(pid), state(pid, key)  for the window, and for the plugin

The headset itself is closed whatever the file says, and so is whatever cannot be told. This
is a gate for requests that go through Framey, not a wall: a plugin's own Python does not pass here.
"""

import dataclasses
import functools
import hashlib
import ipaddress
import json
import os
import re
import socket
import ssl
import stat
import threading
import time
from pathlib import Path

import fy_net
from fy_home_net import HARDWARE, Home, NoWay, Unknown, of_a_home
from fy_store import keep_bad, write_json_atomic

VERSION = 1
EACH = 3  # Devices for one plugin.
NETWORKS = 4  # Networks for one device.
FILE_MAX = 262144
PATIENCE = 3.0  # Seconds for a name, and for each address.
TRIES = 3  # Addresses of one name.
PID = KEY = re.compile(r"[a-z0-9_-]{1,32}")
LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
# A last part made of digits would be read as an address written in an unusual way.
NAME = re.compile(r"(?=.{1,253}\Z)(?:%s\.)*(?!(?:\d+|0[xX][0-9a-fA-F]*)\Z)%s" % (LABEL, LABEL))
SAID = {
    "home_not_allowed": "This plugin may not use that device",
    "home_closed": "That address is not open to plugins",
    "home_router": "This is or could be the router, which needs a question of its own",
    "home_away": "The device belongs to another network than the one the headset is in",
    "home_changed": "Another device answers there now",
    "home_certificate": "The device shows another certificate than before",
    "home_unreachable": "The device was not found",
    "home_unknown": "Framey could not make sure which device this is",
    "home_too_many": "This plugin already has %d devices" % EACH,
    "home_not_saved": "This could not be saved",
    "redirect_blocked": "The device pointed to another place",
}
STATES = {
    "home_changed": "changed",
    "home_closed": "changed",
    "home_unknown": "unknown",
    "home_certificate": "certificate",
    "home_unreachable": "missing",
}


class Refused(Exception):
    def __init__(self, code):
        super().__init__(SAID[code])
        self.code, self.message = code, SAID[code]


def in_doubt_no(function):
    """Whatever goes wrong in a check means no, never yes."""

    @functools.wraps(function)
    def run(self, *args, **kw):
        try:
            return function(self, *args, **kw)
        except Refused:
            raise
        except Unknown:
            raise Refused("home_unknown") from None
        except Exception as e:
            self.log("home devices:", function.__name__, "failed:", type(e).__name__)
            raise Refused("home_unknown") from None

    return run


@dataclasses.dataclass(frozen=True, repr=False)
class Found:
    """What `look` saw. Only this can be agreed to. Not printable, because it names the home."""

    scheme: str
    host: str  # As typed or found: a name, or an address.
    port: int
    address: str
    network: str
    hardware: str | None  # None behind another router: it cannot be recognised for certain.
    certificate: str | None  # The fingerprint of one that the device made itself.
    router: bool | None  # None: the router is silent, so this could be another address of it.
    behind: str | None  # The hardware number of the router in between, for one without its own.

    @property
    def sure(self):
        return self.hardware is not None and self.router is not None

    @property
    def strict(self):
        """Does it need the stricter question? What stands behind a router can be the router as well."""
        return self.router is not False or not self.sure

    @property
    def spot(self):
        return {"address": self.address, "behind": self.behind}


@dataclasses.dataclass(repr=False)
class Device:
    """One agreement, as it is in the file."""

    name: str
    scheme: str
    host: str | None  # Its name in the network, or None if it was found by its address.
    port: int
    networks: dict  # {network: {"address", "behind"}}, the newest last. It has one address in each.
    hardware: str | None
    certificate: str | None
    strict: bool  # The person was asked the stricter question.

    def whole(self):
        return (
            isinstance(self.name, str)
            and place_ok(self.scheme, "0.0.0.0" if self.host is None else self.host, self.port)
            and isinstance(self.networks, dict)
            and 1 <= len(self.networks) <= NETWORKS
            and all(self._spot_ok(*x) for x in self.networks.items())
            and (self.hardware is None or bool(HARDWARE.fullmatch(self.hardware)))
            and (self.certificate is None or bool(re.fullmatch("[0-9a-f]{64}", self.certificate)))
            and isinstance(self.strict, bool)
        )

    def _spot_ok(self, network, spot):
        behind = spot["behind"]
        numbered = behind is None if self.hardware else isinstance(behind, str)
        return (
            bool(network)
            and set(spot) == {"address", "behind"}
            and of_a_home(spot["address"])
            and numbered
            and (behind is None or bool(HARDWARE.fullmatch(behind)))
        )

    def at(self, network, spot):
        """The same device with one more network, or with another address in one it had."""
        networks = {n: s for n, s in self.networks.items() if n != network}
        kept = list(networks.items())[1 - NETWORKS :]
        return dataclasses.replace(self, networks={**dict(kept), network: spot})

    def is_it(self, found):
        """Is what was found this same device, in the same place on it?"""
        return (
            (found.scheme, found.port, found.hardware) == (self.scheme, self.port, self.hardware)
            and (found.sure or self.networks.get(found.network) == found.spot)
            and found.strict <= self.strict
        )


def plain(host):
    return host.lower().removesuffix(".")


def is_address(host):
    try:
        return bool(ipaddress.IPv4Address(host))
    except ValueError:
        return False


def place_ok(scheme, host, port):
    return (
        scheme in ("http", "https")
        and type(port) is int
        and 0 < port < 65536
        and isinstance(host, str)
        and (is_address(host) or bool(NAME.fullmatch(plain(host))))
    )


def fingerprint(sock):
    return hashlib.sha256(sock.getpeercert(True)).hexdigest()


def unchecked():
    """For a certificate the device made itself. Its fingerprint is compared instead."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def _lookup(host):
    try:
        found = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []
    return list(dict.fromkeys(row[4][0] for row in found))


def _secure(sock, host, context):
    return context.wrap_socket(sock, server_hostname=host)


ONE = threading.Lock()


def of(host):
    """The one Devices of this Framey, also when an install asks from its own thread at the same moment."""
    with ONE:
        if getattr(host, "home_devices", None) is None:
            devices = Devices(host.CONF.parent / "home-devices.json", log=host.log)
            if host.PLUGINS.is_dir():
                devices.only_for(lambda pid: os.path.lexists(host.PLUGINS / pid))
            host.home_devices = devices
        return host.home_devices


class Devices:
    """`look` waits for the network, so call it beside Framey's own work, never in it."""

    def __init__(self, file, home=None, lookup=_lookup, secure=_secure, log=print):
        self.file, self.home, self.log = Path(file), home or Home(), log
        self._lookup, self._secure = lookup, secure
        self._lock = threading.RLock()
        self._plugins, self._last, self._damaged = {}, {}, None
        self._shut = False  # Is the file one that this Framey cannot read, and so must not replace?
        self._behind = False  # Does it still hold something that was taken back?
        self._load()

    # The file.

    def _load(self):
        try:
            fd = os.open(self.file, os.O_RDONLY | os.O_NONBLOCK)  # A pipe would wait for ever.
            with os.fdopen(fd, "rb") as f:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise OSError("not a file")
                raw = f.read(FILE_MAX + 1)
        except FileNotFoundError:
            return
        except OSError as e:
            self.log("home devices: the file cannot be read:", type(e).__name__)
            self._shut = True
            return
        try:
            saved = json.loads(raw.decode("utf-8")) if len(raw) <= FILE_MAX else None
            if type(saved["version"]) is int and saved["version"] > VERSION:
                self._shut = True
                return
            for pid, devices in saved["plugins"].items():
                for key, fields in devices.items():
                    self._take(raw, pid, key, fields)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            self._damaged = raw
        if self._damaged is not None:
            self.log(
                "home devices: the file is damaged; what cannot be read has to be allowed again"
            )

    def _take(self, raw, pid, key, fields):
        try:
            device = Device(**fields)
            if not (PID.fullmatch(pid) and KEY.fullmatch(key) and device.whole()):
                raise ValueError
        except (TypeError, ValueError, KeyError, AttributeError):
            self._damaged = raw
            return
        self._plugins.setdefault(pid, {})[key] = device

    def _save(self):
        if self._shut:
            raise Refused("home_unknown")
        if self._damaged is not None:
            try:
                keep_bad(self.file, self._damaged)
            except OSError:  # A copy from an earlier time stays the one that is kept.
                pass
        plugins = {
            pid: {key: dataclasses.asdict(d) for key, d in devices.items()}
            for pid, devices in self._plugins.items()
            if devices
        }
        try:
            write_json_atomic(self.file, {"version": VERSION, "plugins": plugins}, FILE_MAX)
        except (OSError, ValueError) as e:
            self.log("home devices: could not be saved:", type(e).__name__)
            raise Refused("home_not_saved") from None
        self._damaged, self._behind = None, False

    # What is there?

    def _is_router(self, ip, hardware, card):
        """A router often has more than one address, but one hardware number. None: it is silent, so nobody can tell."""
        self.home.greet(card)
        routers = self.home.routers(card)
        if ip in routers or (hardware and hardware in routers.values()):
            return True
        return None if hardware and None in routers.values() else False

    def _recognise(self, sock, expected):
        """(address, place) of the other end of a connection. Before anything is sent."""
        ip = sock.getpeername()[0]
        if self.home.own(ip) or sock.getsockname()[0] == ip:
            raise Refused("home_closed")
        if ip not in expected:
            raise Refused("home_changed")
        place = self.home.place(ip)
        if self.home.card(sock) != place.card:
            raise Unknown("the connection takes another way")
        if place.network is None or (place.hardware if place.near else place.router) is None:
            raise Unknown("nothing to know it by")
        return ip, place

    @in_doubt_no
    def look(self, scheme, host, port, left=lambda: PATIENCE):
        """`left` says how many seconds somebody still waits for this. Without any, it goes no further."""
        if not place_ok(scheme, host, port):
            raise Refused("home_closed")
        host = plain(host)
        ips = [host] if is_address(host) else self._named(host, left)
        if not ips:
            raise Refused("home_unreachable")
        if not all(of_a_home(ip) and not self.home.own(ip) for ip in ips):
            raise Refused("home_closed")
        for ip in ips[:TRIES]:
            try:
                return self._look_at(scheme, host, port, ip, left)
            except OSError:
                continue
        raise Refused("home_unreachable")

    def _named(self, host, left):
        until = time.monotonic() + min(PATIENCE, left())
        try:
            return fy_net._lookup(host, None, lambda name, _: self._lookup(name), until, bool)
        except fy_net.NetError:
            return []

    def _look_at(self, scheme, host, port, ip, left):
        certificate = None
        try:
            place, _ = self._meet(scheme, host, port, ip, ssl.create_default_context(), left)
        except ssl.SSLCertVerificationError:
            place, certificate = self._meet(scheme, host, port, ip, unchecked(), left)
        router = self._is_router(ip, place.hardware, place.card)
        known = place.network, place.hardware, certificate, router, place.router
        return Found(scheme, host, port, ip, *known)

    def _meet(self, scheme, host, port, ip, context, left):
        patience = min(PATIENCE, left())
        if patience <= 0:
            raise Refused("home_unreachable")
        sock = self.home.dial(ip, port, patience)
        try:
            _, place = self._recognise(sock, (ip,))
            if scheme == "http":
                return place, None
            sock = self._secure(sock, host, context)
            return place, None if context.verify_mode else fingerprint(sock)
        finally:
            sock.close()

    # What the person said.

    def agree(self, pid, key, name, found, strict=False):
        """`strict`: the person was asked the stricter question and said yes."""
        if not isinstance(found, Found):
            raise TypeError("only what look() found can be agreed to")
        if not (PID.fullmatch(pid) and KEY.fullmatch(key)):
            raise TypeError("not the name of a plugin or device")
        if found.strict and strict is not True:
            raise Refused("home_router")
        device = Device(
            name=" ".join(name.split())[:60],
            scheme=found.scheme,
            host=None if is_address(found.host) else found.host,
            port=found.port,
            networks={found.network: found.spot},
            hardware=found.hardware,
            certificate=found.certificate,
            strict=found.strict,
        )
        with self._lock:
            mine = self._plugins.get(pid, {})
            if key not in mine and len(mine) >= EACH:
                raise Refused("home_too_many")
            self._put(pid, key, device)

    def _put(self, pid, key, device):
        """A yes that could not be saved is no yes."""
        before = self._plugins.get(pid, {})
        self._plugins[pid] = {**before, key: device}
        try:
            self._save()
        except Refused:
            self._plugins[pid] = before
            raise
        self._last.pop((pid, key), None)

    def choose(self, pid, key, name, found, strict=False):
        """The person chose a device for this key. If it is the one they had, its other networks stay."""
        with self._lock:
            device = self._plugins.get(pid, {}).get(key)
            if device is None or not device.is_it(found):
                return self.agree(pid, key, name, found, strict)
            device = dataclasses.replace(device, certificate=found.certificate)
            self._put(pid, key, device.at(found.network, found.spot))

    def forget(self, pid, key=None):
        """Without a key: all of this plugin. It holds at once, also if it cannot be saved: then this
        says so every time, until it could be. Otherwise it would come back with the next start."""
        with self._lock:
            mine = self._plugins.pop(pid, {})
            left = {k: d for k, d in mine.items() if key is not None and k != key}
            if left:
                self._plugins[pid] = left
            self._behind = self._behind or self._shut or len(left) != len(mine)
            if self._behind:
                self._save()

    def only_for(self, installed):
        """A plugin that is gone, also one deleted by hand, leaves nothing to the next of that name."""
        for pid in [pid for pid in self._plugins if not installed(pid)]:
            try:
                self.forget(pid)
            except Refused:
                pass  # It holds for now, and the next save takes it out of the file.

    # For the window, the plugin and requests.

    def _device(self, pid, key):
        with self._lock:
            if self._shut:
                raise Refused("home_unknown")
            device = self._plugins.get(pid, {}).get(key)
        if device is None:
            raise Refused("home_not_allowed")
        return device

    def scheme(self, pid, key):
        return self._device(pid, key).scheme

    def here(self, device):
        """(network, spot) of this device where the headset is now, or home_away."""
        for network, spot in device.networks.items():
            try:
                if self.home.place(spot["address"]).network == network:
                    return network, spot
            except NoWay:
                continue
        raise Refused("home_away")

    def listed(self, pid):
        """For the window only: it holds addresses, which a plugin does not learn."""
        with self._lock:
            return [
                {
                    "key": key,
                    "name": d.name,
                    "address": list(d.networks.values())[-1]["address"],
                    "port": d.port,
                    "scheme": d.scheme,
                }
                for key, d in self._plugins.get(pid, {}).items()
            ]

    def state(self, pid, key):
        """ready, away, changed, certificate, missing, unknown or not_allowed. Tries nothing."""
        try:
            self.here(self._device(pid, key))
        except Refused as e:
            return {"home_not_allowed": "not_allowed", "home_away": "away"}.get(e.code, "unknown")
        return STATES.get(self._last.get((pid, key), ""), "ready")

    def gate(self, pid, key):
        self._device(pid, key)
        return Gate(self, pid, key)


def noted(function):
    """The window says later why the last request was refused."""

    @functools.wraps(function)
    def run(self, *args):
        try:
            return function(self, *args)
        except Refused as e:
            self.devices._last[self.pid, self.key] = e.code
            raise

    return run


class Gate:
    """Goes along with one request of one plugin. Each step must be asked, in this order:

    start()               where to begin: (scheme, host, port)
    lookup(host)          what a name leads to. Waits for the network. IPv4 only, see fy_home_net
    addresses(ips)        may these be used? Refused if one of them may not
    dial(ip, ...)         a connection to one of them, tied to the right network card
    connected(sock)       BEFORE a byte is sent, also before a TLS handshake
    context(), secured()  for https: how to begin it, and what to compare after it
    redirect(...)         where the device points to; then again from lookup()
    """

    def __init__(self, devices, pid, key):
        self.devices, self.pid, self.key = devices, pid, key
        self.log, self._ips, self._now = devices.log, (), None

    def lookup(self, host):
        return [host] if is_address(host) else self.devices._lookup(host)

    def dial(self, ip, port, patience):
        return self.devices.home.dial(ip, port, patience)

    @noted
    def refuse(self, code):
        """For what is found out in between: nobody answers, or nobody vouches for the certificate."""
        raise Refused(code)

    @property
    def device(self):
        """Asked anew at each step, so taking it back ends what is under way."""
        return self.devices._device(self.pid, self.key)

    @noted
    @in_doubt_no
    def start(self):
        device, home = self.device, self.devices.home
        _, spot = self.devices.here(device)
        host = device.host or spot["address"]
        if device.certificate and not device.host:
            # Only a certificate tells for certain that the device moved. Behind some Wi-Fi repeaters
            # every device shows the same hardware number.
            now = home.addresses(device.hardware, home.place(host).card) if device.hardware else []
            host = host if host in now or not now else now[0]
        return device.scheme, host, device.port

    @noted
    @in_doubt_no
    def addresses(self, ips):
        device, home = self.device, self.devices.home
        self._ips = ()
        if not ips:
            raise Refused("home_unreachable")
        if any(home.own(ip) for ip in ips):
            raise Refused("home_closed")
        if not all(of_a_home(ip) for ip in ips):
            raise Refused("home_changed")
        network, _ = self.devices.here(device)
        places = [home.place(ip) for ip in ips]
        if any(place.network != network for place in places):
            raise Refused("home_away")
        if not device.strict and any(ip in home.routers(p.card) for ip, p in zip(ips, places)):
            raise Refused("home_closed")
        self._ips = tuple(dict.fromkeys(ips))
        return list(self._ips)

    @noted
    @in_doubt_no
    def connected(self, sock):
        device = self.device
        ip, place = self.devices._recognise(sock, self._ips)
        network, spot = self.devices.here(device)
        if place.network != network:
            raise Refused("home_away")
        now = {"address": ip, "behind": place.router}
        if place.hardware != device.hardware or (not place.near and now != spot):
            raise Refused("home_changed")
        # With a silent router this goes on: it is the device that was no router when the person said yes.
        if not device.strict and self.devices._is_router(ip, place.hardware, place.card):
            raise Refused("home_closed")
        self._now = network, now
        if device.scheme == "http":
            self._reached(device)

    def _reached(self, device):
        """It is the device. If it has a new address, that is remembered, but only if it can be saved."""
        devices, (network, now) = self.devices, self._now
        with devices._lock:
            if devices._plugins.get(self.pid, {}).get(self.key) is not device:
                return  # Taken back, or agreed anew, in this moment.
            devices._last.pop((self.pid, self.key), None)
            try:
                if device.networks[network] != now:
                    devices._put(self.pid, self.key, device.at(network, now))
            except Refused:
                pass

    def context(self):
        return unchecked() if self.device.certificate else ssl.create_default_context()

    @noted
    @in_doubt_no
    def secured(self, sock):
        device = self.device
        if device.certificate and fingerprint(sock) != device.certificate:
            raise Refused("home_certificate")
        self._reached(device)

    @in_doubt_no
    def redirect(self, scheme, host, port):
        """Only to another page of the same place."""
        device = self.device
        if (scheme, port) != (device.scheme, device.port) or not isinstance(host, str):
            raise Refused("redirect_blocked")
        if plain(host) not in (device.host, self.devices.here(device)[1]["address"]):
            raise Refused("redirect_blocked")
        return scheme, plain(host), port
