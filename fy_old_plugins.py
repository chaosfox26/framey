"""Plugins made for Framey 1.0: says which ones they are, and what 1.0 gave their page and their backend."""

import asyncio
import json

# A plugin.json with any of these was written with a later guide. `source` is not here on purpose: a maker of a 1.0
# plugin may add just that line, so that Framey can look for updates.
LATER = frozenset(
    "api framey platform backend timeout data_version i18n companions privileged decky_compat".split()
)
# Names that Framey's own pages took later. Inside, such a page is called "#store", so a plugin can be "store" as well.
# `core` is not here: what Framey drew itself carries that name, and would go when the plugin is turned off.
NAMES = frozenset("modules settings store discover developer dev decky-store".split())
PART = (
    384 << 10
)  # A longer answer comes in parts of this size, so that Framey never holds all of it.
# On this processor the C library (2.43) lets its store grow only by 2 MB at once, and the rest lies free at its end.
# Every backend split off inherits that and may fill it without its size growing, which is all that Linux limits.
SMALL_STEPS = "glibc.malloc.hugetlb=0"
FAREWELL = 5.0  # Seconds the tasks of a backend may go on after its plugin is turned off. 1.0 never ended them.
LINE_MAX = (8 << 20) + 4096  # One line to a backend, which holds such a message.
MESSAGE_MAX = (
    8 << 20
)  # The largest message 1.0 took from a page. A letter in it can take more than one byte.
ADMIT = "function(i,t,m){return this.admit(i,t,m)}"
TAKE_PART = "function(g,i,t){return this.part(g,i,t)}"
GONE = "The part of Framey that runs plugins made for Framey 1.0 is missing"


def made_for_1_0(meta):
    """`meta` is plugin.json as its maker wrote it."""
    return LATER.isdisjoint(meta)


def may_keep(name, meta):
    """Whether a plugin may have this name, which no plugin for the later guide can have."""
    return name in NAMES and made_for_1_0(meta)


def limits():
    """What a backend may use, by the names of fy_backend_rules and a few more that only these backends have."""
    return {
        "old": True,
        "timeout": None,
        "idle": 3600,
        "keepalive": True,
        "concurrency": 32,
        "waiting": 32,  # As many may come while it still starts.
        "memory_mb": 64,  # The most it may be promised of what is free. In 1.0 there was no such limit.
        "startup_timeout": 60,
        "arg_max": MESSAGE_MAX,
        "line_max": LINE_MAX,
        "farewell": FAREWELL,
        "claim_mb": 1,  # Kept free for each to grow. New ones keep 6, and six of these would leave no room for one.
        "start_mb": 4,  # What it holds before its plugin does anything. The rest is shared by all of them.
        "counts_mb": 16,  # Its part where real use cannot be read and declared sizes are added up.
    }


def script(pid, source):
    """main.js as 1.0 ran it: a script of the page, where functions become global and `Framey` is window.Framey."""
    return "if(!(window.Framey&&Framey._run))throw new Error(%s);Framey._run(%s);{%s\n}" % (
        json.dumps(GONE),
        json.dumps(pid),
        source,
    )


def message_max(host, payload):
    """How long this message from the page may be. The page puts the plugin's key first, so nothing else is read."""
    pid = host.TOKS.get(payload[6:38]) if payload.startswith('{"t":"') else None
    return MESSAGE_MAX if pid and host.for_1_0(host.manifest(host.PLUGINS / pid)) else 0


def load_pages_again(host):
    """1.0 loaded all of its page again for every change. These plugins look for that to end their old copy."""

    async def soon():
        await asyncio.sleep(0.3)  # The page first gets the answer to the press that led here.
        host.PAGES_DUE = None
        await host.refresh()

    if getattr(host, "PAGES_DUE", None) is None:
        host.PAGES_DUE = host.spawn(soon())
