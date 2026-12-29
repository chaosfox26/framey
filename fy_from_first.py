"""The released Framey 1.0.1, for people who want back what they had before the new Framey.

The Framey App they come with deletes the copy it replaced, so its four files travel in every download,
in the folder first. They have a name nothing can start, because 1.0.1 runs its whole service as soon as
it is loaded. This part only knows them by their fingerprints and writes them out. framey.py goes back.
"""

import hashlib
import os

VERSION = "1.0.1"
COMMIT = "bf80954c906f15862f7074f9813e12361438d651"
FILES = {
    "framey.py": "a0669564f27f20bb62aa618cd32c56639baa535da4b3e5d470a7a2bd1cf32fa6",
    "inject.js": "2436a406f215318bb4f0060fd4675179dbbe1753d652b866e594fc0883edf66b",
    "bar.js": "2aaea97d2092991609f64536fe94f9c1c1200ada64555a27ab61c14b26571664",
    "icon.svg": "b23544e2f730b483b3c20acee070ed49177a041219af2a8b66d1b16419dee98a",
}


def _is(path, name):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest() == FILES[name]
    except OSError:
        return False


def whole(root):
    """True if this Framey still has every file of 1.0.1, exactly as it was released."""
    return all(_is(root / "first" / (name + ".txt"), name) for name in FILES)


def lay_out(root, folder):
    """Write 1.0.1 into an empty FOLDER. OSError if it did not arrive whole, as on a full disk."""
    for name in FILES:
        (folder / name).write_bytes((root / "first" / (name + ".txt")).read_bytes())
    (folder / ".version").write_text(COMMIT)
    if not all(_is(folder / name, name) for name in FILES):
        raise OSError("the files of %s did not arrive complete" % VERSION)


def lay_beside(host, folder, held):
    """The same in a new FOLDER beside Framey, marked as Framey's own from its first moment.
    What an earlier try left there goes first, if the Framey App is kept out (HELD)."""
    host.clear([folder] if held and os.path.lexists(folder) else ())
    folder.mkdir(mode=0o700)
    host.mark_stage(folder)
    lay_out(host.ROOT, folder)
