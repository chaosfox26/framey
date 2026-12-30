"""Finishes at startup what a power cut left half done, outside the plugins folder itself.

The Framey App renames framey to framey.next, and Framey's own updater renames it to framey.bak. Both
then move the new copy in and the plugins back. A cut in between leaves the plugins in the old copy.
Each folder comes home in one rename, so it is never half there, and nothing is copied over or mixed.
A Reset that was cut off is finished or undone in the same way.
framey.py holds the App's lock around all of this and passes on whether it could be checked.
"""

import os
import re
import shutil

FOLDERS = ("plugins", "store")
COMMIT = re.compile(r"[0-9a-f]{40}")
CUT_RESET = re.compile(r"\.(reset|drop)-([a-z0-9_-]{1,32})")
CANNOT_TELL = (
    "Two older copies of your plugins were found, and Framey cannot tell which one is newer. "
    "Nothing was deleted. To bring your plugins back, install Framey again with the Framey App."
)
KEPT = (
    "Framey and its previous version both had some of the same plugins or store files. Framey uses "
    "its own, and got back everything that only the previous version had. Nothing was deleted: the "
    "older copies are in the folder %s, next to framey."
)
UNTOLD = ".framey-untold"  # In a folder that was set aside, until the person has been told of it.
TELL = []


def _folder(path):
    return path.is_dir() and not path.is_symlink()


def ours(aside):
    """Only an installed Framey carries a full commit id in .version. A checkout is a person's own."""
    try:
        return (
            _folder(aside)
            and aside.stat().st_uid == os.getuid()
            and (aside / "framey.py").is_file()
            and not os.path.lexists(aside / ".git")
            and bool(COMMIT.fullmatch((aside / ".version").read_text().strip()))
        )
    except (OSError, ValueError):
        return False


def waiting(aside):
    return [k for k in FOLDERS if _folder(aside / k) and any((aside / k).iterdir())]


def free(target):
    """True when nothing is there yet. An empty folder counts as nothing."""
    return not os.path.lexists(target) or _folder(target) and not any(target.iterdir())


def set_aside_at(aside):
    """Renaming a folder renews its change time, so this is when it was set aside."""
    return aside.stat().st_ctime_ns


def newest_first(asides):
    """The copies in order, or None when nobody can tell which one is newer."""
    if len(asides) < 2:
        return asides
    try:
        when = {set_aside_at(aside): aside for aside in asides}
    except OSError:
        return None
    return [when[t] for t in sorted(when, reverse=True)] if len(when) == len(asides) else None


def flush(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def move(source, target):
    """One rename, which the system refuses if target has gained any content. Then check and flush."""
    was, names = source.stat(), sorted(os.listdir(source))
    os.rename(source, target)
    now = target.stat()
    if (now.st_dev, now.st_ino) != (was.st_dev, was.st_ino) or sorted(os.listdir(target)) != names:
        raise OSError(target.name + " did not arrive complete")
    for folder in (target, target.parent, source.parent):
        flush(folder)


def trade_places(one, other):
    """Two folders swap names in one step, so neither name is ever missing. False if that failed.

    OTHER first gets a note with the number of folder ONE, which stays the same under a new name. So
    after a power cut the next start knows the replaced Framey from a copy that a person made.
    """
    import ctypes

    here, exchange = -100, 2  # AT_FDCWD and RENAME_EXCHANGE
    try:
        swap = ctypes.CDLL(None).renameat2
    except (OSError, AttributeError):
        return False
    with (other / ".framey-traded").open("wb") as note:
        note.write(b"%d" % one.stat().st_ino)
        note.flush()
        os.fsync(note.fileno())
    return swap(here, os.fsencode(one), here, os.fsencode(other), exchange) == 0


def bring_back(root, aside, bak, locked, log):
    """Fetch the plugins from the App's copy or Framey's own backup.

    False means only the backup can matter, and framey.py's own simple repair may look at it.
    Raises OSError, with a reason for the person, if plugins are still in the App's copy.
    """
    try:
        return _bring_back(root, aside, bak, locked, log)
    except Exception as e:
        log("bringing plugins back failed:", e)
        if any((aside / name).exists() for name in FOLDERS):
            raise OSError(
                "your plugins are still in %s, because moving them failed: %s"
                % (aside.name, getattr(e, "strerror", None) or e)
            ) from e
        return False


def _bring_back(root, aside, bak, locked, log):
    held = [x for x in (aside, bak) if _folder(x) and waiting(x)]
    if aside in held and not ours(aside):
        log("plugins left in", aside.name, "because Framey cannot tell that the folder is its own")
        held.remove(aside)
    if not held:
        return False
    if not locked:
        raise OSError("Framey could not check whether the Framey App is installing")
    copies = newest_first(held)
    if copies is None:
        log("plugins left in", aside.name, "and", bak.name, "because neither is clearly newer")
        if free(root / "plugins"):
            TELL[:] = [CANNOT_TELL]
        return True
    for copy in copies:
        for name in waiting(copy):
            if free(root / name):
                move(copy / name, root / name)
                log("brought", name, "back from", copy.name)
            else:
                log(name, "left in", copy.name, "because this Framey already has its own")
    # An empty one too: whatever stays in the backup keeps Framey from ever replacing it.
    for name in FOLDERS:
        if _folder(bak) and _folder(bak / name) and not os.path.lexists(root / name):
            move(bak / name, root / name)
    return True


def both_hold(root, bak):
    return [name for name in FOLDERS if name in waiting(root) and name in waiting(bak)]


def bring_missing(source, target, log):
    """What only the older copy has comes home, as when the Framey App installs. Nothing is replaced.

    Hidden folders are Framey's own half-finished work, so they stay.
    """
    for entry in sorted(source.iterdir()):
        home = target / entry.name
        if not entry.name.startswith(".") and not os.path.lexists(home):
            os.rename(entry, home)
            log("brought", entry.name, "back from", source.parent.name)
    flush(target)
    flush(source)


def part_ways(root, bak, is_ours, make_room, log):
    """When Framey and its backup both hold plugins, no button may choose, so the backup steps aside.

    First Framey gets what only the backup has: the Framey App does not look in the new place. The
    older copies are kept, and the person is told where.
    """
    try:
        if not both_hold(root, bak) or not is_ours(bak):
            return
        for name in both_hold(root, bak):
            bring_missing(bak / name, root / name, log)
        if both_hold(root, bak):
            (bak / UNTOLD).touch()  # Before the rename: a power cut must not lose the message.
            make_room()
    except Exception as e:
        log(bak.name, "was left where it is:", e)


async def tell(host):
    """Say in the open window what the startup repair did or could not decide, until somebody has read it."""
    if not host.attached("main"):
        return
    root = host.ROOT.resolve()
    mark = next(root.parent.glob(root.name + ".before-framey*/" + UNTOLD), None)
    if not mark and not TELL:
        return
    body = KEPT % mark.parent.name if mark else TELL[0]
    notice = {"title": "Your plugins need attention", "body": body, "duration": 0}
    read = (lambda: mark.unlink(missing_ok=True)) if mark else TELL.clear
    await host.say_note("unfinished|" + (mark.parent.name if mark else ""), notice, read)


def finish_resets(folder, log):
    """A Reset sets settings aside as .reset-NAME and deletes them as .drop-NAME.

    New settings show that the plugin had started without the old ones, so the Reset is finished.
    Without them it had not got that far, and the old ones go back.
    """
    try:
        left = sorted(folder.iterdir())
    except OSError:
        return
    for path in left:
        match = CUT_RESET.fullmatch(path.name)
        if not match or not _folder(path):
            continue
        home = path.with_name(match[2])
        try:
            if match[1] == "reset" and free(home):
                move(path, home)
            else:
                shutil.rmtree(path)
        except OSError as e:
            log("settings left in", path.name, "after a Reset was cut off:", e)
