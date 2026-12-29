"""A made-up home network: what fy_home_net tells, names, and devices that count what they were asked."""

import http.server
import socket
import ssl
import threading

from fy_home_net import Place

ME, ROUTER, LAMP, TV = "192.168.1.20", "192.168.1.1", "192.168.1.40", "192.168.1.41"


class Device:
    def __init__(self, hardware, certificate=None, known=False, leads_to=None):
        self.hardware, self.certificate, self.known = hardware, certificate, known
        self.leads_to, self.asked = leads_to, 0


class Connection:
    def __init__(self, net, ip):
        self.net, self.ip, self.closed = net, ip, False

    def getpeername(self):
        return self.net.really.get(self.ip, self.ip), 80

    def getsockname(self):
        return self.net.me, 50000

    def getpeercert(self, binary_form=False):
        return self.net.devices[self.ip].certificate

    def close(self):
        self.closed = True


class Lan(socket.socket):
    """A connection to a server in this test that looks as if it led to a device at home."""

    ends = (ME, LAMP)

    def getsockname(self):
        return self.ends[0], 50000

    def getpeername(self):
        return self.ends[1], 80


class Lamp(http.server.BaseHTTPRequestHandler):
    """The one lamp in the made-up home that really answers. POST /toggle turns it on or off."""

    def log_message(self, *_):
        pass

    def do_POST(self):
        known = self.path == "/toggle"
        self.server.on ^= known
        self.send_response(204 if known else 404)  # Done, and nothing to say: as many devices answer.
        if not known:
            self.send_header("Content-Length", "0")
        self.end_headers()


def lamp():
    """A running lamp: its `on` says whether it shines, its `dial` leads to it as HomeNet.dial does."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lamp)
    server.daemon_threads, server.on = True, False
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()

    def dial(ip, port, patience=None):
        if ip != LAMP or not server.on_the_net:
            raise OSError("nobody there")
        sock = Lan()
        sock.settimeout(patience or 5)
        sock.connect(server.server_address)
        return sock

    server.dial, server.on_the_net = dial, True
    return server


class HomeNet:
    """A made-up home: what fy_home_net tells, names, and devices that can be connected to.
    As with the real one, a device's hardware number is known only once the headset has been in contact with it."""

    def __init__(self):
        self.me, self.mine = ME, {ME, "127.0.0.1", "192.168.1.255"}
        self.gates, self.id, self.far, self.card_used = {ROUTER}, "home-1", set(), "wlan0"
        self.names, self.really, self.silent, self.connections = {}, {}, set(), []
        self.heard = {ROUTER}
        self.elsewhere = {}  # {address: network}, when a second card leads into another one
        self.devices = {
            ME: Device("02:00:00:00:00:14"),
            ROUTER: Device("02:00:00:00:00:01"),
            LAMP: Device("02:00:00:00:00:28"),
            TV: Device("02:00:00:00:00:29"),
        }

    def own(self, ip):
        return ip in self.mine

    def beginning(self):
        return "192.168.1."

    def number(self, ip):
        ip = self.really.get(ip, ip)
        return self.devices[ip].hardware if ip in self.devices and ip in self.heard else None

    def routers(self, card):
        return {ip: self.number(ip) for ip in self.gates}

    def place(self, ip):
        near = ip not in self.far
        router = None if near else self.number(ROUTER)
        return Place("wlan0", self.elsewhere.get(ip, self.id), near, self.number(ip) if near else None, router)

    def greet(self, card):
        self.greeted = [ip for ip in self.gates if self.number(ip) is None]
        self.heard |= {ip for ip in self.greeted if ip not in self.silent}

    def addresses(self, hardware, card):
        return [ip for ip in self.devices if self.number(ip) == hardware]

    def lookup(self, host):
        return self.names.get(host, [host] if host[0].isdigit() else [])

    def dial(self, ip, port, patience=None):
        if ip not in self.devices or ip in self.silent:
            raise OSError("nobody there")
        self.heard.add(self.really.get(ip, ip))
        self.connections.append(Connection(self, ip))
        return self.connections[-1]

    def card(self, sock):
        return self.card_used

    def secure(self, sock, host, context):
        """As a TLS handshake: a certificate that nobody vouches for fails, if it is to be checked."""
        if context.verify_mode and not self.devices[sock.ip].known:
            raise ssl.SSLCertVerificationError("self-signed")
        return sock

    def asked(self):
        return {ip: device.asked for ip, device in self.devices.items() if device.asked}
