"""News of what goes on for a while, a download or a function of a plugin: for whoever waits for it, and for the person.

Front door: News, one for each thing that has news, and `shown(host)`, the one place that tells Framey's window what goes
on just now. The window hears it at most once every SHOW seconds, and nothing while nothing changes. fy-work.js shows it.
"""

import asyncio

SHOW = 1.0  # Seconds between two pieces of news for the window. What is over sooner is never shown.
NOW = "function(all){this.work.now(all)}"


class News:
    """Each piece has a number, `turn`. Who has the last one waits for the next."""

    def __init__(self):
        self.turn, self.waiting = 0, set()

    def tell(self):
        self.turn += 1
        for one in self.waiting:
            one.done() or one.set_result(None)
        self.waiting.clear()

    async def next(self, seconds):
        """Returns with the next piece, or after so many seconds."""
        one = asyncio.get_running_loop().create_future()
        self.waiting.add(one)
        try:
            await asyncio.wait({one}, timeout=seconds)
        finally:
            self.waiting.discard(one)


class Shown:
    """What the person sees of all that goes on. Whoever has something adds a function that gives its lines."""

    def __init__(self, host):
        self.host, self.sources = host, []
        self.window, self.said = None, None  # The window that knows the present state, and that.
        self.later = None  # The next news for it.

    def screen(self):
        """Framey's window, or None. Drawn anew it is another one: the same connection, and nothing of before."""
        window = self.host.ui_sender()
        core = getattr(window, "core", None)
        return (window, core) if core else None

    def look(self):
        """Has a window been opened that knows nothing yet?"""
        if self.screen() != self.window:
            self.changed()

    def changed(self):
        """The window hears it a moment later, together with whatever changes until then."""
        if self.later is None and self.host.ui_sender() is not None:
            loop = asyncio.get_running_loop()
            self.later = loop.call_later(SHOW, lambda: self.host.spawn(self._show()))

    async def _show(self):
        self.later, screen = None, self.screen()
        lines = [line for source in self.sources for line in source()]
        if screen is None:
            self.window = None
            return
        if screen != self.window and not lines:
            return  # It never heard of any, so there is nothing to take away.
        if screen == self.window and lines == self.said:
            return
        try:
            if screen != self.window:
                await self.host.send_family("work")
            self.window, self.said = screen, lines
            await self.host.call_core(screen[0], NOW, [lines])
        except Exception:  # The window has gone. The next one hears it anew.
            self.window = None


def shown(host):
    if getattr(host, "shown", None) is None:
        host.shown = Shown(host)
    return host.shown
