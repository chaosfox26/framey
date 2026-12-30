"""Finds out whose code holds Steam's page, and says so only when it is certain.

One look proves nothing: a page that was only slow is halted in whatever runs next, often some innocent plugin's
timer. So a function counts as stuck only when it does not come back. The page is told to finish the newest running
function and to halt again right after. A function that comes back is not the one. One that does not, twice, while
the page still obeys a halt in between, is.

What the browser cannot tell apart: a plugin's function that it calls again and again for another plugin
(`Array.from(list, theirs)`). So as soon as two plugins are in question, nobody is named.
"""

import asyncio
import dataclasses

CERTAIN = 2  # So often it must not come back. Once can be a pause of the whole browser.


@dataclasses.dataclass(frozen=True)
class Found:
    """`what`: "answers"; "silent": it obeys no halt; "steam": only Steam's code, or nothing is proven;
    "plugin": a plugin's code is stuck, and `plugin` says whose, or is None when that is not certain.
    After "steam" the page may be halted, after "plugin" it is: the caller lets it go on."""

    what: str
    plugin: str | None = None


async def look(line, asked, times):
    """`asked`: the open question. Its answer ends the look."""
    clock = asyncio.get_running_loop()
    end = clock.time() + times.look
    who, held, late = (
        None,
        0,
        0,
    )  # Whose function did not come back, how deep it lies, and how often
    while clock.time() < end:
        halted = await line.halt(times.halt)
        if asked.done():
            if halted is not None:
                await line.go_on()
            return Found("answers")
        if halted is None:
            return Found("silent")
        owners = line.owners()  # Of the running functions, the newest first. None: Steam's
        plugins = set(owners) - {None}
        if not plugins:
            break
        if late >= CERTAIN and owners[0] == who:
            return Found("plugin", who if plugins == {who} else None)
        newest, deep = owners[0], len(owners)
        after = await line.finish_newest(asked, times.step)
        if after is not None:
            if not held <= len(after) < deep:  # The one that was held came back too.
                who, held, late = None, 0, 0
        elif asked.done():
            return Found("answers")
        elif newest is None:  # Steam works for a plugin. That may take long, and is not to be cut.
            break
        elif newest == who and deep >= held:
            late += 1
        else:
            who, held, late = newest, deep, 1
    return Found("steam")
