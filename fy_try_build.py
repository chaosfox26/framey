"""Tries one build of Framey that is still being looked at: a pull request, by its number or link.

It would run as Framey itself and nobody has accepted it yet. So it needs developer mode, the person says yes to one
exact commit, and framey.py checks and installs it like any update. The version from before is kept for Roll back.
"""

import asyncio
import re

from fy_update_base import SHA, UpdateError, as_update_error, changing
from fy_update_words import BROKEN_PART

WARNING = (
    "Nobody has read or accepted this build yet. It runs as Framey itself, so it can read and change all that you can. "
    "Go on only if you trust its maker."
)
KEPT = "The Framey you use now is kept."
STILL_KEPT = "The Framey from before build %d is still kept."
WAY_BACK = (
    " To go back, choose Roll back in Settings > Updates > Versions and notes. "
    "If Framey does not open any more, press Install / Update in the Framey App on your computer."
)
TAG = "build-%d"
QUOTES = '"\u201c\u201d\u201e\u201f\u00ab\u00bb\u2033\uff02'
NOT_A_BUILD = "Type the number of a pull request for Framey, or paste its link."


def number_of(host, text):
    """The number, from 12, #12 or a link to Framey's own project. Nothing else is a build."""
    link = r"(?:https://)?github\.com/%s/%s/pull/" % tuple(map(re.escape, host.LOADER_REPO))
    found = re.fullmatch(
        r"(?:#|%s)?([1-9][0-9]{0,6})(?:[/?#].*)?" % link, str(text).strip()[:300], re.I | re.A
    )
    if not found:
        raise UpdateError("bad_number", NOT_A_BUILD)
    return int(found[1])


def line(value, longest):
    """Somebody else wrote this, so it stays one short line, and cannot end the quotes around it."""
    text = value if isinstance(value, str) else ""
    return " ".join(
        "".join(c if c.isprintable() and c not in QUOTES else " " for c in text).split()
    )[:longest]


async def find(host, text):
    number = number_of(host, text)
    try:
        path = "%s/%s/pulls/%d" % (*host.LOADER_REPO, number)
        found = await asyncio.to_thread(host.api_json, path)
        commit, state = found["head"]["sha"], found["state"]
        if not SHA.fullmatch(commit):
            raise ValueError("unexpected reply from GitHub")
    except (KeyError, TypeError):
        raise UpdateError(
            "bad_reply", "GitHub gave an answer that Framey does not understand."
        ) from None
    if state != "open":
        raise UpdateError(
            "closed", "Number %d is closed. Only a build that is still open can be tried." % number
        )
    by = found["user"].get("login") if isinstance(found.get("user"), dict) else ""
    return {
        "number": number,
        "commit": commit,
        "title": line(found.get("title"), 90),
        "by": line(by, 40),
    }


def in_developer_mode(work):
    async def run(host, arg=None):
        if not host.dev_on():
            return {"error": "Developer mode is off", "code": "dev_off"}
        try:
            return await work(host, arg if isinstance(arg, dict) else {})
        except Exception as e:
            wrong = as_update_error(e)
            return {"error": wrong.message, "code": wrong.code}

    return run


def trying(host):
    """The number of the build that Framey is now. Its mark goes away with this copy of Framey."""
    found = re.fullmatch(r"build-([1-9][0-9]{0,6})", host.read(host.ROOT / host.TRIED, 20))
    return int(found[1]) if found else None


@in_developer_mode
async def look(host, arg):
    now = trying(host)
    kept = STILL_KEPT % now if now and host.kept_works() else KEPT
    return {**await find(host, arg.get("build")), "warning": WARNING, "kept": kept + WAY_BACK}


@in_developer_mode
async def install(host, arg):
    """Only the very commit that the person saw and said yes to."""
    build = await find(host, arg.get("build"))
    if arg.get("commit") != build["commit"]:
        raise UpdateError(
            "changed", "This build has changed since you looked. Look at it again first."
        )
    if arg.get("confirm") is not True:
        return {"confirm": WARNING}
    put_in = getattr(host, "install_loader", None)
    if not put_in:
        raise UpdateError("unavailable", BROKEN_PART)
    async with changing(host):
        return await put_in(TAG % build["number"], build["commit"], tried=True)


METHODS = {"build_look": look, "build_try": install}
