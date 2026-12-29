"""Gives a reviewed plugin's helper the folders of a Steam Deck.

Some plugins have the Deck's home folder written into them. As a module, this file says which
packages get a view with that folder. Started as a program, it makes the view for itself alone,
without administrator rights, and then becomes the helper: same process, same surroundings.
Nothing changes for anybody else, and the view ends with the helper.
"""

import os
import sys

HOMES = "/home"
DECK = os.path.join(HOMES, "deck")
DECK_HOME = "deck-home"
# By the package's fingerprint. Each entry needs somebody who has read the plugin for what it
# deletes, sends and shares. The list prevents mistakes; it does not stop a dishonest package.
VIEWS = {
    # EmuDecky 1.0.2-1. Runs EmuDeck's own commands and, at its start, brings EmuDeck's folder up
    # to date with git, which drops changes made there by hand, as on a Deck.
    "ff19cac1cab713e7f56bd5b850d5986cef4f2f9933303432e9c66de19868a3ce": DECK_HOME,
}
BIND, REC, SLAVE = 0x1000, 0x4000, 0x80000  # From Linux's sys/mount.h.


def view(sha256):
    """The view this package gets: "deck-home" or ""."""
    return VIEWS.get(sha256, "") if type(sha256) is str else ""


def words(sha256):
    """What goes before the command of this package's helper. Asked at every start, never saved."""
    if view(sha256) != DECK_HOME or not sys.platform.startswith("linux"):
        return ()
    return (sys.executable, "-I", "-S", "-B", os.path.abspath(__file__))


def mount(source, target, kind, flags, data=None):
    import ctypes  # Only the program needs it, not Framey's service.

    libc = ctypes.CDLL(None, use_errno=True)
    names = [None if name is None else os.fsencode(name) for name in (source, target, kind)]
    if libc.mount(*names, ctypes.c_ulong(flags), None if data is None else data.encode()):
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number), target)


def show(home):
    """Add the Deck's folder to /home, as a link to `home`, for this process and what it starts."""
    here, user, group = os.getcwd(), os.getuid(), os.getgid()
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNS)
    for name, text in (
        ("setgroups", "deny"),
        ("uid_map", "%d %d 1" % (user, user)),
        ("gid_map", "%d %d 1" % (group, group)),
    ):
        with open("/proc/self/" + name, "w") as setting:
            setting.write(text)
    mount(None, "/", None, REC | SLAVE)  # An SD card put in later still appears here.
    held = {
        entry.name: os.open(entry.path, os.O_PATH | os.O_NOFOLLOW)
        for entry in os.scandir(HOMES)
        if entry.is_dir(follow_symlinks=False)
    }
    mount("framey", HOMES, "tmpfs", 0, "mode=755,size=64k")
    for name, folder in held.items():
        place = os.path.join(HOMES, name)
        os.mkdir(place)
        mount("/proc/self/fd/%d" % folder, place, None, BIND | REC)
        os.close(folder)
    os.symlink(home, DECK)
    os.chdir(here)  # The old one lies under the new, empty folder of homes.


def works(home):
    """Whether the whole view can be made, tried in a child that ends at once.

    A program that has its own user space cannot go back, so it must not find out by itself.
    """
    try:
        child = os.fork()
    except OSError:
        return False
    if child == 0:
        try:
            show(home)
            os._exit(0 if os.path.samefile(home, DECK) else 1)
        except BaseException:
            os._exit(1)
    return os.waitpid(child, 0)[1] == 0


def main(command):
    home = os.environ.get("HOME", "")
    if not os.path.lexists(DECK):
        if works(home):
            try:
                show(home)
            except OSError as error:  # Never go on with half a view.
                sys.exit("The Steam Deck's home folder could not be shown: %s" % error)
        else:
            text = (
                "The Steam Deck's home folder could not be shown to this plugin. It starts without."
            )
            print(text, file=sys.stderr, flush=True)
    os.execv(command[0], command)


if __name__ == "__main__":
    main(sys.argv[1:])
