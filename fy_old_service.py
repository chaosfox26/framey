"""Asks systemd for more memory where the released Framey App still wrote the service file.

That file allows 40 and 60 MB. The new Framey counts on more, and only the new App writes a new file.
The question changes nothing on the disk and is gone after a reboot, so every start asks it again.
"""

import asyncio
import pathlib

RELEASED = ["MemoryHigh=40M", "MemoryMax=60M"]
LIMITS = ("MemoryHigh=128M", "MemoryMax=150M")  # As in the service file of the new App.
PATIENCE = 10


def limits(folder):
    """Every line about memory that the person's systemd folder has for Framey."""
    files = (folder / "framey.service", *sorted((folder / "framey.service.d").glob("*.conf")))
    lines = [
        line for f in files if f.is_file() for line in f.read_text("utf-8", "replace").splitlines()
    ]
    return ["".join(line.split()) for line in lines if line.lstrip().startswith("Memory")]


def released():
    """True if the limits are the released App's. A person's own are theirs to choose."""
    try:
        return limits(pathlib.Path.home() / ".config/systemd/user") == RELEASED
    except OSError:
        return False


async def ask(host):
    words = ("systemctl", "--user", "set-property", "--runtime", "framey.service", *LIMITS)
    process, unused = None, asyncio.subprocess.DEVNULL
    try:
        process = await asyncio.create_subprocess_exec(
            *words, stdin=unused, stdout=unused, stderr=asyncio.subprocess.PIPE
        )
        _, said = await asyncio.wait_for(process.communicate(), PATIENCE)
        why = said.decode("utf-8", "replace").strip()[:200] if process.returncode else ""
    except asyncio.TimeoutError:
        process.kill()
        why = "systemd did not answer"
    except OSError as e:
        why = str(e)
    if why:
        host.log("the memory limits of the older service file stay:", why)


def more_memory(host):
    if released():
        host.spawn(ask(host))
