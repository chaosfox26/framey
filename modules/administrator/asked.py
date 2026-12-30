"""What may be asked at the door: one line of JSON, and nothing in it names a file, an address or a command.

Front door: read() gives a checked request, or raises Refused with a code that Framey has words for.
A request never changes its meaning later. New ones may be added.
"""

import json
import re

LINE_MAX = 512
PLUGIN = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
# What each request needs besides its own name.
KNOWN = {
    "version": (),
    "list": (),
    "fetch": ("id",),
    "use": ("id",),
    "undo": ("id",),
    "keep": ("id",),
    "restore": ("id",),
    "remove": ("id",),
    "rest": ("id",),
    "wake": ("id",),
    "forget": ("id",),
    "log": ("id",),
    "leave": (),
    "look": (),
}


class Refused(Exception):
    def __init__(self, code, **more):
        super().__init__(code)
        self.code, self.more = code, more

    def answer(self):
        return {"error": self.code, **self.more}


def read(line):
    """{"do": …} with exactly the parts that it needs."""
    if len(line) > LINE_MAX:
        raise Refused("bad_request")
    try:
        asked = json.loads(line)
    except (ValueError, RecursionError):
        raise Refused("bad_request") from None
    needs = (
        KNOWN.get(asked.get("do")) if type(asked) is dict and type(asked.get("do")) is str else None
    )
    if needs is None or set(asked) != {"do", *needs}:
        raise Refused("bad_request")
    if "id" in needs and not (type(asked["id"]) is str and PLUGIN.fullmatch(asked["id"])):
        raise Refused("bad_request")
    return asked
