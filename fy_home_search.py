"""Asks the home network once which devices are there. Only because a person pressed, for 3 seconds.

Many lamps, players and small servers announce themselves by name. SteamOS has a program that
listens for that. It needs no rights, and nothing of it stays running.
"""

import asyncio
import contextlib
import os
import re
import signal
import subprocess
import time

from fy_home_net import Unknown, of_a_home

PROGRAM = "/usr/bin/avahi-browse"
PATIENCE = 3.0
LOOKING = 1.0  # Seconds to look at what was heard.
MOST_BYTES = 262144
MOST = 40  # Devices.
HOST = re.compile(r"[A-Za-z0-9-]{1,63}\.local")
ESCAPE = re.compile(rb"\\(\d{3}|.)")


def _plain(name):
    """The program writes unusual letters as \\DDD, a byte of UTF-8 each."""
    raw = ESCAPE.sub(
        lambda m: bytes([int(m[1]) & 255]) if len(m[1]) == 3 else m[1], name.encode("utf-8")
    )
    words = "".join(c if c.isprintable() else " " for c in raw.decode("utf-8", "replace"))
    return " ".join(words.split())[:40]


async def _listen(service):
    """What the program wrote, or None if it does not work here.

    It writes into a pipe of ours, not one of asyncio's: with those, the wait for a program that was
    ended lasts until its pipe is read to the end, and a very long answer never is."""
    loop = asyncio.get_running_loop()
    heard, all_heard = bytearray(), loop.create_future()
    try:
        ours, its = os.pipe()
    except OSError:
        return None
    os.set_blocking(ours, False)

    def read():
        with contextlib.suppress(BlockingIOError):
            part = os.read(ours, 65536)
            heard.extend(part)
            if not part or len(heard) >= MOST_BYTES:
                loop.remove_reader(ours)
                if not all_heard.done():  # The time may have run out in this very moment.
                    all_heard.set_result(None)

    async def failed():
        await all_heard
        return len(heard) < MOST_BYTES and await process.wait() != 0

    process = None
    try:
        try:
            process = await asyncio.create_subprocess_exec(
                PROGRAM,
                "-trp",
                "--no-db-lookup",
                service or "-a",
                stdin=subprocess.DEVNULL,
                stdout=its,
                stderr=subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
                start_new_session=True,
            )
        except OSError:
            return None
        finally:
            os.close(its)
        loop.add_reader(ours, read)
        with contextlib.suppress(asyncio.TimeoutError):
            if await asyncio.wait_for(failed(), PATIENCE):
                return None
        return bytes(heard[:MOST_BYTES])
    finally:
        loop.remove_reader(ours)
        os.close(ours)
        if process:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)  # And whatever it has started.
            await process.wait()


def _may_be_chosen(address, home):
    """Not the headset, and not the router: its address can be typed, which asks a question of its own."""
    try:
        if not of_a_home(address) or home.own(address):
            return False
        return address not in home.routers(home.place(address).card)
    except Unknown:
        return False


def _choice(heard, home):
    """The devices in what was heard. Each address is looked at once, and only for a moment: anybody
    in the network can announce thousands."""
    until, seen, found = time.monotonic() + LOOKING, set(), []
    for line in heard.decode("utf-8", "replace").splitlines():
        if len(found) == MOST or time.monotonic() > until:
            break
        parts = line.split(";", 9)
        if len(parts) != 10 or parts[0] != "=" or parts[2] != "IPv4" or not parts[8].isdecimal():
            continue
        name, host, address = parts[3], parts[6], parts[7]
        if address not in seen and _may_be_chosen(address, home):
            host = host if HOST.fullmatch(host) else address
            found.append({"name": _plain(name) or host, "host": host, "address": address})
        seen.add(address)
    return sorted(found, key=lambda x: x["name"].casefold())


async def search(home, service=None):
    """[{name, host, address}], or None if it is not possible to search here."""
    heard = await _listen(service)
    return None if heard is None else await asyncio.to_thread(_choice, heard, home)
