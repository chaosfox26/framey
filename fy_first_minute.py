"""Puts Framey 1.0.1 back if a new Framey that came with the released App never lasts a minute.

That App says "Installed." after a few seconds and deletes the copy it replaced, so nothing else would
help the person. Going back without need would be worse, so all of this must be true:

- The service file is the released App's, and no new Framey ever ran for a minute on this headset.
- Three starts ended without having been asked to. The count is in memory, so a reboot clears it, and
  a normal stop and another version clear it too. framey.py asks only once it can be stopped and has nothing to repair.
- No working copy of a newer Framey is kept, and 1.0.1 is whole. framey.py checks both.

A second page of the same kind is for fy_rescue.py, when the version from before is back because a file was damaged.

Front door: went_back at the start, ended at a stop, before_page and leave_page for that second page, and
remove_went_back for the next new Framey.
"""

import asyncio
import hashlib
import json
import os
import pathlib

MINUTE, TRIES = 60, 3
PAGE = "framey-went-back"
WORDS = (
    "The new Framey stopped three times in its first minute, so Framey 1.0.1 is back.",
    "Your plugins and settings are still here. Plugins made for the new Framey do not work in 1.0.1, and the page of the new Fan Control does not either. The fan keeps the profile it has.",
    "To try the new Framey again, press Install in the Framey App. If this page comes back, please tell us at github.com/chaosfox26/framey/issues.",
)
BEFORE = "framey-before"
BEFORE_WORDS = (
    "A file of Framey's window was damaged, so the version from before is back. Your plugins and settings are still here.",
    "To get the newer Framey again, open Settings and check for updates. If this page then comes back, that version has a fault: please wait for the next one.",
)
# The page is known by this later, whatever words another version of Framey puts on it.
SEAL = "written-by-framey"


def sealed(about, script):
    """A fingerprint of the page as Framey wrote it, so one that a person changed is told apart."""
    text = json.dumps({k: about[k] for k in about if k != SEAL}, sort_keys=True) + script
    return hashlib.sha256(text.encode()).hexdigest()


NAME, SHORT = "Framey went back", "Read me"


def page_files(host, page, words, **more):
    """A plugin as the guide of Framey 1.0 describes it, since an older Framey is what shows it. In the chosen language."""
    try:
        known = host.spoken_all([NAME, SHORT, *words])
    except Exception:  # This Framey did not run for a minute, so any part of it may be broken.
        known = {}
    name, short, *words = (known.get(text, text) for text in (NAME, SHORT, *words))
    about = {"id": page, "name": name, "version": "1.0.0", "short": short, **more}
    script = """Framey.register({
  render(box) {
    for (const words of %s) box.append(Framey.el("margin:0 0 16px;font-size:20px;line-height:1.5", words));
  },
});
"""
    script %= json.dumps(words, indent=2)
    about[SEAL] = sealed(about, script)
    return {"plugin.json": json.dumps(about, indent=2) + "\n", "main.js": script}


def before_page(host, kept):
    """kept: the commit of the version from before, which is the one that shows this page."""
    return page_files(host, BEFORE, BEFORE_WORDS, kept=kept)


def leave_page(host, page=PAGE, files=None):
    files, folder = files or page_files(host, page, WORDS), host.PLUGINS / page
    folder.mkdir(exist_ok=True)
    for name, text in files.items():
        (folder / name).write_text(text)


def remove_went_back(host):
    for page in (PAGE, BEFORE):
        remove_page(host, page)


def remove_page(host, page):
    """Only if it is as Framey wrote it: the folder may hold something of a person by now. And not by the Framey that
    it speaks of: it is there to be read."""
    folder, files = host.PLUGINS / page, ["main.js", "plugin.json"]
    if folder.is_symlink() or sorted(p.name for p in host.entries(folder)) != files:
        return
    script, about = ((folder / name).read_text("utf-8", "replace") for name in files)
    about = host.parse(about)
    if about.get(SEAL) == sealed(about, script) and about.get("kept") != host.loader_sha():
        for name in files:
            (folder / name).unlink()
        folder.rmdir()


def mark(host):
    return host.CONF.parent / "ran-a-minute"


def count():
    folder = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    return pathlib.Path(folder, "framey-starts")


def ended(host):
    """Asked to stop, so this start was no failure, and neither is one before it."""
    try:
        count().unlink(missing_ok=True)
    except OSError as e:
        host.log("the count of failed starts stays:", e)


async def prove(host):
    await asyncio.sleep(MINUTE)
    ended(host)  # Before the mark, which a full disk may refuse.
    mark(host).parent.mkdir(parents=True, exist_ok=True)
    mark(host).touch()


def failed_starts(host):
    """How many starts of this very version ended. A mended one may be installed between two of them."""
    number, _, version = host.read(count(), 64).partition(" ")
    return int(number) if number.isdigit() and version == host.loader_sha() else 0


async def went_back(host):
    """Count this start. True if 1.0.1 is in place now, and this process should end."""
    try:
        old = host.use("fy_old_service")
        if mark(host).exists():
            return False
        if old:
            old.at_once()
        host.spawn(prove(host))  # Also with the new App's service file: the old App may come back.
        if not (old and old.released()):
            return False
        starts = failed_starts(host)
        if starts < TRIES:
            count().write_text("%d %s" % (starts + 1, host.loader_sha()))
            return False
        if not host.first():
            return False
        reply = await host.loader_roll("first")
        if not reply.get("ok"):
            host.log("1.0.1 could not be put back:", reply.get("error"))
            return False
    except Exception as e:
        host.log("the first minute could not be watched:", str(e) or type(e).__name__)
        return False
    host.log("the new Framey stopped", TRIES, "times within a minute, so 1.0.1 is back")
    try:
        ended(host)
        leave_page(host)
    except OSError as e:
        host.log("the page about it could not be left:", e)
    return True
