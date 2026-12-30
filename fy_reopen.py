"""Opens Framey's window again after a restart that somebody asked for in it, such as an update.

The wish waits in Steam's page with the button, which lives on while Framey is away. The next bar.js
finds it there and asks for the window once. A wish that is two minutes old opens nothing any more.
"""

import asyncio

PATIENCE = 30  # Seconds for the rest of Framey to start. After that it is tried all the same.


async def wish(host):
    try:
        # Not long: a page that hangs may be the very reason for the restart.
        await asyncio.wait_for(host.send("bar", "sessionStorage.fyReopen=Date.now()"), 2)
    except Exception as e:
        host.log("the window will not open again by itself:", str(e) or type(e).__name__)


async def before_restart(host):
    """Only a window that is still open. Somebody who closed it may be in a game by now."""
    if host.PANEL:
        await wish(host)


async def again(host, press, anchor_x):
    """The button is there before the rest, so this waits for that. Whoever was faster keeps the window open."""
    end = host.mono() + PATIENCE
    while not host.STARTED and host.mono() < end:
        await asyncio.sleep(0.25)
    return None if host.PANEL else await press(host, anchor_x)
