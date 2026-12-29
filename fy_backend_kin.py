"""Whose program is this? Read from Linux's own record of who started what, not from anything the program carries.

Front door: `of` describes one process, `descended` finds which processes came from known ones.
"""

import collections

# `near` is its parent, its group and its session. `ended`: Linux only keeps its number until its parent asks for it.
Kin = collections.namedtuple("Kin", "near began name ended")
UNKNOWN = Kin((), None, "", True)


def of(number, proc="/proc"):
    try:
        with open("%s/%d/stat" % (proc, number), errors="replace") as f:
            name, _, rest = f.read().partition("(")[2].rpartition(")")
        parts = rest.split()
        near, began = tuple(map(int, parts[1:4])), int(parts[19])
        return Kin(near, began, "".join(c for c in name if c.isprintable()), parts[0] in "ZX")
    except (OSError, ValueError, IndexError):
        return UNKNOWN


def descended(owners, kin):
    """{number: owner} of what the processes in `owners` started. `kin` holds a Kin for each process to look at."""
    whose, more = dict(owners), True
    while more:  # A program can start others, and leave the session it began in.
        more = {
            number: next(whose[one] for one in there.near if one in whose)
            for number, there in kin.items()
            if number not in whose and any(one in whose for one in there.near)
        }
        whose.update(more)
    return {number: owner for number, owner in whose.items() if number not in owners}
