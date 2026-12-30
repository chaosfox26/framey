"""Passes on what Framey and a helper with administrator rights say to each other.

Framey starts it in place of the plugin's own program, so for Framey such a helper is like any other: it ends
when Framey ends this. SteamOS starts the helper when this knocks, and ends it when this hangs up. A helper that
has no settings yet asks for those that Framey has: see fy_admin_settings.py.
"""

import os
import socket
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fy_admin_settings  # noqa: E402

DOORS = "/run/framey-admin/"


def carry(source, target):
    while data := os.read(source, 65536):
        while data:
            data = data[os.write(target, data) :]


class Line(fy_admin_settings.Line):
    """Its first words take our error output along, so that what the plugin prints lands in its log, as ever."""

    def __init__(self, raw, line):
        super().__init__(raw)
        self.first = line

    def write(self, data):
        if self.first:
            data = data[socket.send_fds(self.first, [data], [2]) :]
            self.first = None
        super().write(data)


def main(plugin, config, data):
    line = socket.socket(socket.AF_UNIX)
    try:
        line.connect(DOORS + plugin)
    except OSError as error:
        print("The part for administrator rights does not answer:", error.strerror, file=sys.stderr)
        return 1
    try:
        with line.makefile("rwb", buffering=0) as raw:
            left = fy_admin_settings.answer(Line(raw, line), {"config": config, "data": data})
            if left:
                print("Links among its settings that stay behind:", left, file=sys.stderr)
    except (OSError, ValueError) as error:
        print("Its settings could not be handed over:", error, file=sys.stderr)
        return 1

    def asks():
        try:
            carry(0, line.fileno())
        except OSError:
            pass
        # Framey has nothing more to say. The helper may still finish, and then hangs up itself.
        line.shutdown(socket.SHUT_WR)

    threading.Thread(target=asks, daemon=True).start()
    try:
        carry(line.fileno(), 1)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    os._exit(main(*sys.argv[1:4]))  # What follows is for the program that this stands in for.
