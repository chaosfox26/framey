"""The few tests that cannot run in the test room (tests/offline.py), each with the reason.

    python3 tools/check.py outside

Nothing holds these tests back, so each must be harmless by itself. They run one at a time,
because some measure seconds. A normal check does not run them. tests/test_check_tools.py
repeats their names, so that none is added unnoticed.
"""

import dataclasses
import os
import pathlib
import re
import shutil
import sys
import typing

from check_runner import Job, is_headset

ROOT = pathlib.Path(__file__).resolve().parents[1]
FAN = ROOT / "modules/fan"
ADMINISTRATOR = ROOT / "modules/administrator"
STEAM = pathlib.Path.home() / ".local/share/Steam/steamui/library.js"
UNITTEST = (sys.executable, "-B", "-m", "unittest", "discover", "-v", "-s", "tests")
ASKS_NO_PASSWORD = """
sudo -n true || { echo "sudo asks for a password here, so this test would prove nothing"; exit 1; }
exec "$@"
"""


@dataclasses.dataclass(frozen=True)
class Outside:
    name: str
    reason: str
    needs: str
    possible: typing.Callable
    command: tuple
    limit: int


TESTS = (
    Outside(
        "outside/fan/test_every_failure",
        "It starts a real systemd in a sealed box of its own (modules/fan/tests/box.py). "
        "Only the desktop session can start that, and the room hides the session.",
        "a Steam Frame, and Fan Control in modules/fan",
        lambda: is_headset() and (FAN / "tests/box.py").is_file(),
        (
            "env",
            "-C",
            str(FAN),
            "-u",
            "LD_PRELOAD",
            "FAN_BOX=1",
            *UNITTEST,
            "-p",
            "test_every_failure.py",
        ),
        1800,
    ),
    Outside(
        "outside/administrator/test_sealed_headset",
        "It starts a real systemd in a sealed box of its own (modules/administrator/tests/box.py), "
        "as Fan Control's test does.",
        "a Steam Frame, and the administrator's part in modules/administrator",
        lambda: is_headset() and (ADMINISTRATOR / "tests/box.py").is_file(),
        (
            "env",
            "-C",
            str(ADMINISTRATOR),
            "-u",
            "LD_PRELOAD",
            "ADMIN_BOX=1",
            *UNITTEST,
            "-p",
            "test_sealed_headset.py",
        ),
        1800,
    ),
    Outside(
        "outside/test_fy_supervisor_sudo",
        "It shows that a plugin gets nothing from sudo. In the room sudo always says no, "
        "and on a headset it asks for a password, so there it passes whatever Framey does.",
        "GitHub, where sudo asks for no password",
        lambda: bool(os.environ.get("GITHUB_ACTIONS") and shutil.which("sudo")),
        (
            *("sh", "-c", ASKS_NO_PASSWORD, "sh", *UNITTEST),
            *("-p", "test_fy_supervisor_sudo.py"),
        ),
        180,
    ),
    Outside(
        "outside/test_decky_steam_page",
        "It finds Steam's drawing library in the files of the Steam that is installed. It only "
        "reads them and shows them to a test browser, but the test guard keeps them closed.",
        "an installed Steam",
        STEAM.is_file,
        (*UNITTEST, "-p", "test_decky_steam_page.py", "-k", "LayoutOnSteamsOwnFiles"),
        180,
    ),
)


def names(match):
    return [test.name for test in TESTS if re.search(match, test.name)]


def jobs():
    """What can run on this computer. The rest is named, so that nobody takes it for passed."""
    for test in TESTS:
        if not test.possible():
            print("NOT RUN %s: it needs %s" % (test.name, test.needs))
    return [Job(t.name, t.command, t.limit, room=False) for t in TESTS if t.possible()]
