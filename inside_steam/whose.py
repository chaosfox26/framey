"""Finds out whose code holds Steam's page, and says so only when it is certain.

One look proves nothing: a page that was only slow is halted in whatever runs next, often some innocent plugin's
timer. So a function counts as stuck only when it does not come back. The page is told to finish the newest running
function and to halt again right after. A function that comes back is not the one. One that does not, twice, while
the page still obeys a halt in between, is.

There is a freeze in which every function comes back: a promise or an observer that sets itself off, so that the page never
gets to its next task. Then nothing is stuck, but plugins begin all that runs. So the page is halted SAMPLES times, and who
began what ran is counted. Work that Steam began, with a plugin's small part in it, is Steam's. Nobody is named: between two
halts another plugin's short function may have run, and be the one that keeps it going.

What the browser cannot tell apart: a plugin's function that it calls again and again for another plugin
(`Array.from(list, theirs)`). So as soon as two plugins are in question, nobody is named.
"""

import asyncio
import collections
import dataclasses

CERTAIN = 2  # So often it must not come back. Once can be a pause of the whole browser.
ROUNDS = 200  # Functions that came back in one look. More tell nothing new.
SAMPLES, APART = 21, 0.1  # Halts, and the seconds between them
MOST = 0.6  # Of the halts in which it is known who began. The rest can be Steam's answers to what the plugin does.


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
    # Whose function did not come back, how deep it lies, and how often
    who, held, late = None, 0, 0
    for _ in range(ROUNDS):
        halted = await line.halt(times.halt)
        if asked.done():
            if halted is not None:
                await line.go_on()
            return Found("answers")
        if halted is None:
            return Found("silent")
        owners = line.owners()  # Of the running functions, the newest first. None: Steam's
        plugins = set(owners) - {None}
        if not plugins and line.began() is None:
            return Found("steam")
        if late >= CERTAIN and owners[0] == who:
            return Found("plugin", who if plugins == {who} else None)
        if not plugins:
            return await _who_begins(line, asked, times)
        newest, deep = owners[0], len(owners)
        if deep > 1:
            after = await line.finish_newest(asked, times.step)
        elif await line.comes_to_end(asked, times.step):
            return await _who_begins(line, asked, times)
        else:
            after = None
        if after is not None:
            if not held <= len(after) < deep:  # The one that was held came back too.
                who, held, late = None, 0, 0
        elif asked.done():
            return Found("answers")
        elif newest is None:  # Steam works for a plugin. That may take long, and is not to be cut.
            return Found("steam")
        elif newest == who and deep >= held:
            late += 1
        else:
            who, held, late = newest, deep, 1
        if clock.time() >= end:
            return Found("steam")
    return await _who_begins(line, asked, times)


async def _who_begins(line, asked, times):
    """The page has not come to its next task, and no function of a plugin is stuck. Who keeps it busy?"""
    began = collections.Counter()
    for number in range(SAMPLES):
        # The first is what the look has halted already.
        if number and (found := await _further(line, asked, times)):
            return found
        began[line.began()] += 1
    del began[""]  # Framey's own code around a plugin's, or around Steam's: that says nothing.
    steams, theirs = began.pop(None, 0), began.total()
    if theirs < CERTAIN or theirs < MOST * (theirs + steams):
        return Found("steam")
    # The caller cuts what runs now. If that is a function of Steam's, its work would be lost half way.
    for _ in range(SAMPLES):
        if line.began():
            return Found("plugin", None)
        if found := await _further(line, asked, times):
            return found
    return Found("steam")


async def _further(line, asked, times):
    """Let the page go on for a moment and halt it again. None, or what ends the look."""
    await line.go_on()
    await asyncio.wait([asked], timeout=APART)
    halted = None if asked.done() else await line.halt(times.halt)
    if asked.done():
        if halted is not None:
            await line.go_on()
        return Found("answers")
    return Found("silent") if halted is None else None
