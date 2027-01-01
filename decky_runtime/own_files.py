"""Framey itself gives a Decky plugin's page the plugin's own files: pictures, fonts, sounds, films, data.

Front door: `address`, which the page of a plugin asks for before it opens, and `shutdown`. The work is done by the server
in compat/decky_streams.py. It runs here and not in the plugin's helper, so no helper starts only to show a picture, and an
address stays right for as long as the plugin is on, whatever its helper does. Only that plugin's own two folders can be
reached, and only with the secret in the address. Addresses on the internet go by the rules of Framey's own downloads.
"""

import json
import weakref

from . import wrapper
from .compat import decky_streams

NAME_BYTES = 1 << 20
_SERVED = weakref.WeakKeyDictionary()  # host -> {plugin: its server}


def _fetch(url, take, headers):
    import fy_net

    fy_net.stream(url, take, headers=headers)


def _data(host, pid):
    """The folder that the plugin's helper knows as its data folder."""
    return host.use("fy_store").dirs(pid, home=host.HOME).data


def _name(package):
    with (package / "plugin.json").open("rb") as file:
        name = json.loads(file.read(NAME_BYTES))["name"]
    if not isinstance(name, str):
        raise ValueError("a plugin without a name")
    return name


def address(host, pid):
    """{"address": where this plugin's files are}, or None when it may not run or has no such files. For Framey's loop."""
    served = _SERVED.setdefault(host, {})
    for other in [other for other in served if not host.enabled(other)]:
        served.pop(other).close()
    package = host.plugin_dir(pid) / "vendor" / "decky"
    if not host.enabled(pid) or not (package / "plugin.json").is_file():
        return None
    name = _name(package)
    if pid in served and served[pid].name != name:  # Its new version is called something else.
        served.pop(pid).close()
    if pid not in served:
        served[pid] = decky_streams.Streams(
            name, package, _data(host, pid), fetch=_fetch, allowed=lambda: host.enabled(pid)
        )
    return {"address": served[pid].address()}


def in_text(text, name, pictures):
    """A plugin's text with its small pictures, which are in the wrapper, at the places where it names them. So they are
    also there for a style or for `fetch`. In Framey's window decky-assets.js does the same."""
    for path, picture in (pictures or {}).items():
        text = text.replace(wrapper.DECKY + name + "/" + path.removeprefix("dist/"), picture)
    return text


def shutdown(host):
    for server in _SERVED.pop(host, {}).values():
        server.close()
