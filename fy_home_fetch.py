"""Takes a plugin's request to the one device at home that the person let it use.

A plugin writes home://lamp/path, where `lamp` is the device's key in its plugin.json. fy_net makes
the request as it makes all others and asks a Way instead of its rule for the internet. The Way asks
the gate in fy_devices at each step. An address at home that is written out stays closed as ever.
"""

import re
import ssl
import time

import fy_devices
import fy_net
from fy_home_ask import declared
from fy_home_net import Unknown

URL = re.compile(r"home://([a-z0-9_-]{1,32})(/[^\s\\]*|\?[^\s\\]*)?", re.I | re.A)
PATIENCE = 3.0  # Seconds for one address. A device at home answers at once or not at all.


def way(host, pid, url):
    """The Way for this request, or NetError when there is no agreement for it."""
    found = URL.fullmatch(url) if len(url) <= fy_net.URL_MAX else None
    key = found[1] if found else ""
    if not found or key != key.lower():
        raise fy_net.NetError("bad_url", "That link is not valid")
    asked = declared(host.manifest(host.PLUGINS / pid)).get(key)
    try:
        devices = fy_devices.of(host)
        if not asked or asked["scheme"] != devices.scheme(pid, key):
            raise fy_devices.Refused("home_not_allowed")
        path = found[2] or "/"
        return Way(devices.gate(pid, key), path if path.startswith("/") else "/" + path)
    except fy_devices.Refused as e:
        raise fy_net.NetError(e.code, e.message) from None


class Way:
    def __init__(self, gate, path):
        self.gate, self.path, self.place = gate, path, None

    def _ask(self, step, *args):
        try:
            return step(*args)
        except fy_devices.Refused as e:
            raise fy_net.NetError(e.code, e.message) from None

    def begin(self, _):
        self.place = self._ask(self.gate.start)
        return "%s://%s:%d%s" % (*self.place, self.path)

    def target(self, url):
        target = fy_net._target(url, True)
        if target[:3] != self.place:
            self.place = self._ask(self.gate.redirect, *target[:3])
        return target

    def connect(self, scheme, host, port, deadline, socks):
        found = fy_net._lookup(host, port, lambda name, _: self.gate.lookup(name), deadline, bool)
        for ip in self._ask(self.gate.addresses, found):
            try:
                sock = self.gate.dial(ip, port, min(PATIENCE, fy_net._left(deadline)))
            except (OSError, Unknown):  # Unknown: the network went away in this moment.
                continue
            socks.append(sock)
            try:
                self._ask(self.gate.connected, sock)
                sock.settimeout(max(0.001, deadline - time.monotonic()))
                return sock if scheme == "http" else self._secure(sock, host, socks)
            except BaseException:
                sock.close()
                raise
        self._ask(self.gate.refuse, "home_unreachable")

    def _secure(self, sock, host, socks):
        context = self.gate.context()
        sock = context.wrap_socket(sock, server_hostname=host, do_handshake_on_connect=False)
        socks.append(sock)
        try:
            sock.do_handshake()
            self._ask(self.gate.secured, sock)
            return sock
        except ssl.SSLCertVerificationError:
            sock.close()
            self._ask(self.gate.refuse, "home_certificate")
        except OSError:
            sock.close()
            raise fy_net.NetError("network", "The secure connection failed") from None
        except BaseException:
            sock.close()
            raise
