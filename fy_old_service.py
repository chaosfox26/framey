"""Asks systemd for what the released Framey App's service file does not give.

That file allows 40 and 60 MB, and the new Framey counts on more. It also says nothing about OOMPolicy, so
systemd ends all of Framey, with every plugin, as soon as Linux ends one program of one plugin for its memory.
Only the new App writes a new file. Framey leaves it alone: FrameCommander writes the same one, compares it later,
and refuses to update or remove Framey when a letter differs.

Nothing is written to the disk: all that is asked for is gone after a reboot.
"""

import asyncio
import os
import pathlib
import time

RELEASED = ["MemoryHigh=40M", "MemoryMax=60M"]
LIMITS = ("MemoryHigh=128M", "MemoryMax=150M")  # As in the service file of the new App.
GOES_ON = "[Service]\nOOMPolicy=continue\n"  # The same. `set-property` knows only the limits.
OURS = "00-framey-goes-on.conf"  # systemd takes the last name in the alphabet, so a person's own file wins.
PATIENCE = 10
# Seconds since the headset was switched on. Before that, systemd is busy starting Steam.
SETTLED = 120
HURRY = asyncio.Event()


def lines(word):
    """Every line that begins with `word` in what the person's systemd folder has for Framey."""
    folder = pathlib.Path.home() / ".config/systemd/user"
    files = (folder / "framey.service", *sorted((folder / "framey.service.d").glob("*.conf")))
    found = [
        line for f in files if f.is_file() for line in f.read_text("utf-8", "replace").splitlines()
    ]
    return ["".join(line.split()) for line in found if line.lstrip().startswith(word)]


def released():
    """True if the limits are the released App's. A person's own are theirs to choose."""
    try:
        return lines("Memory") == RELEASED
    except OSError:
        return False


def at_once():
    """Do not wait for the headset's start: somebody counts what ends within the first minute."""
    HURRY.set()


async def systemctl(*words):
    """What systemd said, and why it was not done or an empty text."""
    process, pipe = None, asyncio.subprocess.PIPE
    try:
        process = await asyncio.create_subprocess_exec(
            "systemctl",
            "--user",
            *words,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=pipe,
            stderr=pipe,
        )
        said, wrong = await asyncio.wait_for(process.communicate(), PATIENCE)
    except asyncio.TimeoutError:
        process.kill()
        return "", "systemd did not answer"
    except OSError as e:
        return "", str(e)
    if process.returncode:
        return "", wrong.decode("utf-8", "replace").strip()[
            :200
        ] or "exit code %d" % process.returncode
    return said.decode("utf-8", "replace").strip(), ""


async def raise_limits(host):
    _, why = await systemctl("set-property", "--runtime", "framey.service", *LIMITS)
    if why:
        host.log("the memory limits of the older service file stay:", why)


async def go_on(host):
    """The first start since the headset was switched on asks. After that it counts until the next reboot."""
    runtime = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid())
    ours = runtime / "systemd/user/framey.service.d" / OURS
    try:
        if lines("OOMPolicy"):
            why = await step_back(ours)
        else:
            policy, _ = await systemctl("show", "framey.service", "-p", "OOMPolicy", "--value")
            if policy == "continue":
                return
            await settled()
            why = await write_and_reload(runtime, ours)
    except OSError as e:
        why = str(e)
    if why:
        host.log("systemd was not told to go on when Linux ends one program of a plugin:", why)


async def settled():
    left = SETTLED - time.monotonic()  # Counts from the headset's start.
    try:
        await asyncio.wait_for(HURRY.wait(), max(0, left))
    except asyncio.TimeoutError:
        pass


async def step_back(ours):
    """A person has chosen for themselves since the last start."""
    if not ours.exists():
        return ""
    ours.unlink()
    _, why = await systemctl("daemon-reload")
    if why:
        ours.write_text(GOES_ON)  # It still counts, so the next start tries again.
    return why


async def write_and_reload(runtime, ours):
    if not runtime.is_dir():
        return "there is no folder for it"
    ours.parent.mkdir(parents=True, exist_ok=True)
    ours.write_text(GOES_ON)
    _, why = await systemctl("daemon-reload")
    return why


async def ask(host):
    await raise_limits(host)
    await go_on(host)


def more_memory(host):
    if released():
        host.spawn(ask(host))
