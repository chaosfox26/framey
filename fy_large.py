"""What the two ways for large downloads share: how a plugin's request is read, and which addresses it may use.

`request` is the front door, for fy_pieces (an answer to read) and fy_download (a file). The rules are fy_net's own, with
two that only these ways have: a longer sign-in key, and plain http to public addresses for a plugin made for Decky.
The older fetch of plugins made for 1.0 stays as it was.
"""

import re

import fy_net

HEADERS = 8192  # Letters in all headers together. The older fetch takes 1,024 in each.
VERSION = re.compile(r"[0-9A-Za-z.+-]{1,40}")


class _AlsoPlain(fy_net._Internet):
    """https, and http until the first https: nobody is led back from a protected address to an open one.

    Whether an address is public is asked at the connection, as for every other request.
    """

    def __init__(self):
        super().__init__(True, None, None)

    def target(self, url):
        found = fy_net._target(url, self.allow_http)
        self.allow_http = self.allow_http and found[0] == "http"
        return found


def way(host, pid, url):
    """How to reach this address, for one request. A wrong address is refused here, before anything begins.

    The kind of the plugin decides, as the service knows it. Nothing that a page says counts here.
    """
    found = fy_net.way(host, pid, url)
    if found is None:
        open_to_all = fy_net._dev(host)
        decky = host.decky_managed(host.manifest(host.plugin_dir(pid)) or {})
        plain = decky and not open_to_all
        found = _AlsoPlain() if plain else fy_net._Internet(open_to_all, None, None)
        found.target(url)
    return found


def _headers(host, headers):
    found = fy_net._headers(headers, HEADERS)
    if sum(len(name) + len(value) for name, value in found.items()) > HEADERS:
        raise fy_net.NetError("bad_request", "The headers are too long: 8 KB together at most")
    if not any(name.lower() == "user-agent" for name in found):
        # Some servers, GitHub's among them, refuse a request without a name.
        version = str(getattr(host, "VERSION", ""))
        found["User-Agent"] = "Framey/" + (version if VERSION.fullmatch(version) else "unknown")
    return found


def request(host, a):
    """(method, headers, body) of what a plugin sent, or NetError."""
    method = fy_net._method(a.get("method", "GET"))
    return method, _headers(host, a.get("headers")), fy_net._body(fy_net._sent(a))
