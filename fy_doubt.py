"""Notices that somebody presses Framey's icon again and again, and offers to start without plugins.

Then Framey itself is whole, but a plugin may be in the way of its window. Damage is another matter:
host.CARD names it, and it is always shown first. This part owns host.DOUBT. What fy_steam_error has
to say about Steam's page comes through here too, in about_steam, and goes before the offer.
"""

import collections

TEXT = (
    "A plugin may be in the way. Start without plugins to find out."
    " Nothing is deleted, and Framey's first page brings them back."
)
TIMES, WITHIN = 5, 10  # So many presses in so many seconds are no ordinary opening and closing.
KEEP = 600  # Seconds the offer stays, if nobody answers it.


class Presses:
    def __init__(self):
        self.times = collections.deque(maxlen=TIMES)
        self.end = None
        self.steam = False  # The card speaks of an error of Steam's.


def _presses(host):
    host.PRESSES = getattr(host, "PRESSES", None) or Presses()
    return host.PRESSES


def could_help(host):
    """Does any plugin run that could be the cause, and can Framey start without them?"""
    if host.safe() or not host.use("fy_switches"):
        return False
    return any(host.enabled(m["id"]) for m in host.manifests())


def pressed(host):
    """Counts each press when it is made. An opening that waits for a stuck page holds nothing up."""
    presses = _presses(host)
    presses.times.append(host.mono())
    if len(presses.times) == TIMES and presses.times[-1] - presses.times[0] < WITHIN:
        presses.times.clear()
        if could_help(host):
            host.spawn(_offer(host, presses))


async def about_steam(host, text):
    """Say this on the card until it is called again. None: Steam's page is well."""
    presses = _presses(host)
    if not text and not presses.steam:
        return  # An offer that somebody asked for by pressing stays.
    if presses.end:
        presses.end.cancel()
    presses.steam, host.DOUBT = bool(text), text
    await host.draw_card(later_lasts=True)


async def put_away(host, done):
    """Somebody pressed Done or Later on the card."""
    if not _presses(host).steam:
        await _withdraw(host)
    elif part := host.use("fy_steam_error"):
        await part.put_away(host, done)


async def _offer(host, presses):
    if part := host.use("fy_steam_error"):
        await part.asked_for(host)
    if presses.steam:  # That card can start without plugins too, and says more.
        await host.bring_card_back()
        return
    host.DOUBT = TEXT
    if presses.end:
        presses.end.cancel()
    presses.end = host.loop().call_later(KEEP, lambda: host.spawn(_withdraw(host)))
    await host.bring_card_back()


async def _withdraw(host):
    host.DOUBT = None
    await host.draw_card()
