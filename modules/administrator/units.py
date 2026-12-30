"""How SteamOS starts each part of this module, and each plugin's helper: the text of the unit files.

A helper starts when Framey connects to its door and ends when Framey hangs up, so nothing runs while nobody
asks. It is the plugin's whole backend, and an administrator like any other, as in Decky Loader. A plugin that
brings a service of its own has none here, see service.py. Only what fetches is fenced in.

Front door: helper(), fetcher(), door(), write() for a small file, and Units, which writes, starts and takes them away.
"""

import os
import subprocess
from pathlib import Path

HOME = Path("/var/lib/framey-admin")
ROOM = (
    "room"  # In that folder: where everything lies that can be large. See make_room() in place.py.
)
# /var has 224 MB for all of SteamOS. This is where SteamOS keeps large folders of /var/lib itself, on the large disk.
LARGE = Path("/home/.steamos/offload/var/lib")
PYTHON = "/usr/bin/python3 -I -B %s/part/" % HOME
DOOR = "framey-admin"
DOOR_AT = "/run/framey-admin.sock"

# For what fetches: it reads what comes from the internet.
FENCE = """NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
DevicePolicy=closed
ProtectClock=yes
ProtectControlGroups=yes
ProtectHostname=yes
ProtectKernelLogs=yes
ProtectKernelModules=yes
ProtectKernelTunables=yes
ProtectProc=invisible
LockPersonality=yes
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
InaccessiblePaths=-/run/dbus -/run/systemd/private -/run/framey-admin.sock -/run/framey-admin
InaccessiblePaths=-/etc/frame-fan -/var/lib/frame-fan -/run/frame-fan.lock
"""
NONE = "CapabilityBoundingSet=\nRestrictAddressFamilies=AF_UNIX AF_INET AF_INET6\n"
FETCH = DOOR + "-fetch"
FETCH_DOOR = "/run/framey-admin-fetch.sock"


def name(plugin):
    return "framey-admin-p-" + plugin


def helper(plugin, account):
    """{file name: text} for one plugin. `account`: the person's, which the plugin asks for by name.

    The memory is more than any plugin of Decky's store should need. It only keeps a broken one from taking all.
    When the helper ends, SteamOS ends every program that it started.
    """
    socket = """[Unit]
Description=Door to the helper of the Framey plugin {plugin}
[Socket]
ListenStream=/run/framey-admin/{plugin}
SocketUser={account}
SocketMode=0600
Accept=yes
MaxConnections=2
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
"""
    service = """[Unit]
Description=Helper of the Framey plugin {plugin}
CollectMode=inactive-or-failed
[Service]
ExecStart={python}launch.py {plugin}
StandardInput=socket
StandardOutput=socket
StandardError=journal
User=root
Environment=HOME=/root USER=root FRAMEY_ACCOUNT={account}
Environment=STATE_DIRECTORY={room}/kept/{plugin} CACHE_DIRECTORY={room}/cache/{plugin}
MemoryMax=1G
TimeoutStopSec=10
"""
    words = {"plugin": plugin, "account": account, "python": PYTHON, "room": HOME / ROOM}
    return {
        name(plugin) + ".socket": socket.format(**words),
        name(plugin) + "@.service": service.format(**words),
    }


def fetcher():
    """{file name: text} for the part that fetches: an account without any right. Only the door may ask it.

    PrivateTmp gives it a /var/tmp of its own, which SteamOS keeps on the large disk and empties at the end.
    """
    return {
        FETCH + ".socket": """[Unit]
Description=Door to what fetches Framey's plugins with administrator rights
[Socket]
ListenStream=%s
SocketMode=0600
Accept=yes
MaxConnections=1
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
"""
        % FETCH_DOOR,
        FETCH + "@.service": """[Unit]
Description=Fetches a Framey plugin with administrator rights
CollectMode=inactive-or-failed
[Service]
ExecStart=%sfetch.py
StandardInput=socket
StandardOutput=socket
StandardError=journal
DynamicUser=yes
Environment=TMPDIR=/var/tmp HOME=/var/tmp
Nice=10
MemoryMax=150M
TasksMax=32
"""
        % PYTHON
        + FENCE
        + NONE,
    }


def door(account):
    """{file name: text} for the door where plugins are fetched and removed."""
    return {
        DOOR + ".socket": """[Unit]
Description=Door to Framey's part for administrator rights
[Socket]
ListenStream=/run/framey-admin.sock
SocketUser=%s
SocketMode=0600
Accept=yes
MaxConnections=4
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
"""
        % account,
        DOOR + "@.service": """[Unit]
Description=Framey's part for administrator rights
CollectMode=inactive-or-failed
[Service]
ExecStart=%sdoor.py
StandardInput=socket
StandardOutput=socket
StandardError=journal
PrivateNetwork=yes
ProtectHome=read-only
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/etc/systemd/system /var/lib /var/cache /run -/var/log -%s
MemoryMax=100M
"""
        % (PYTHON, LARGE),
    }


def write(path, text):
    """Whether it changed. A power cut leaves the old text or the new one, never half of it."""
    if path.is_file() and path.read_text() == text:
        return False
    part = path.with_name(path.name + ".new")
    with open(part, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)
    return True


class Units:
    def __init__(self, folder="/etc/systemd/system"):
        self.folder = Path(folder)

    def ask(self, *words):
        subprocess.run(
            ["systemctl", *words], check=True, stdin=subprocess.DEVNULL, stdout=2, timeout=60
        )

    def about(self, unit, *names):
        """{name: value} of what SteamOS says about a unit."""
        words = ["systemctl", "show", unit, "-p", ",".join(names)]
        done = subprocess.run(words, check=True, capture_output=True, text=True, timeout=60)
        said = dict(x.split("=", 1) for x in done.stdout.splitlines() if "=" in x)
        return {name: said.get(name, "") for name in names}

    def put(self, files):
        """Write the units of one door or more, new or changed, and open them. What runs there goes on."""
        wants = self.folder / "sockets.target.wants"
        wants.mkdir(exist_ok=True)
        doors = {}
        for file, text in files.items():
            changed = write(self.folder / file, text)
            if file.endswith(".socket"):
                doors[file] = "restart" if changed else "start"
                if not (wants / file).is_symlink():
                    (wants / file).symlink_to(self.folder / file)
        self.ask("daemon-reload")
        for socket, how in doors.items():
            self.ask(how, socket)

    def end(self, unit):
        """End what came in through a door. The door stays open."""
        self.ask("stop", unit + "@*.service")

    def rest(self, unit):
        """Close a door and end what came in through it."""
        self.ask("stop", unit + ".socket", unit + "@*.service")

    def drop(self, unit):
        """Close a door for good. What runs behind it is ended by rest()."""
        if (self.folder / (unit + ".socket")).exists():
            self.ask("stop", unit + ".socket")
        self.erase(unit)
        self.ask("daemon-reload")

    def erase(self, unit):
        for file in ("sockets.target.wants/%s.socket", "%s.socket", "%s@.service"):
            for end in ("", ".new"):  # A power cut may have left one that was not finished.
                (self.folder / (file % unit + end)).unlink(missing_ok=True)
