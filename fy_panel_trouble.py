"""Decides when Framey stops trying its own window and opens inside Steam, and says why.

One owner for the count of failed tries. It starts nothing and never waits: fy_panel
reports what happened, with the time, and asks what to do next.
"""

import fy_platform

ERROR = "Framey's separate panel is unavailable. Use the Steam panel or retry."
FAILURES_BEFORE_INSIDE = 2  # One failure may be Steam still starting; a second one is not.
STEADY = 10.0  # Seconds a window must last before it counts as working again.
RETRY_AFTER = 60.0  # Seconds inside Steam before a click tries the separate panel again.
RETRY_MAX = 3600.0  # Each failed retry doubles that, up to this, since a retry can take 12 seconds.


def running(host):
    """Which run of Steam and of SteamVR this is. None for one that cannot be seen now."""
    live = getattr(host, "LIVE", None) or {}
    page = live.get("bar") or live.get("main")
    return getattr(page, "target_id", None), fy_platform.steamvr_started()


def at_button(reason):
    """The reason in one short line for Framey's button, ending in the one thing to do."""
    words = reason.removesuffix(ERROR).strip()
    return words if "again" in words else words.split(". ")[0].rstrip(".") + ". Press again."


def inside_notice(reason):
    return {
        "title": "Framey opened inside Steam",
        "body": (
            reason.removesuffix(ERROR) + "Framey's own window cannot open right now. "
            "Your plugins and settings still work here. Framey tries its own window again later, "
            "when you press its button."
        ),
    }


class Trouble:
    def __init__(self, host):
        self._host = host
        self.inside = False  # The panel is in Steam's main page because its window cannot open.
        self.reason = ERROR
        self.starting = False  # Steam may still be loading: say what failed, but do not count it.
        self._opened_at = None
        self._retry_at = 0.0
        self._forget()

    def _forget(self):
        self._failures = 0
        self._lasting = False
        self._wait = RETRY_AFTER
        self._told = None
        self._seen = (None, None)  # What `running` said at the last failure.

    def look_again(self):
        """At a press or a failure: those from before Steam or SteamVR started again are old."""
        if not self._failures:
            return
        now = running(self._host)
        if any(new is not None and new != old for new, old in zip(now, self._seen)):
            self._forget()
            self._retry_at = 0.0

    def record(self, code):
        """Note what is wrong with Steam or SteamVR, if this code says so."""
        problem = fy_platform.WINDOW_PROBLEMS.get(code)
        if problem is not None and not self.starting:
            fy_platform.get(self._host).failed(problem.check, problem.state, code)

    def failed(self, code, now):
        """Count one failed try and return the words for it."""
        if code not in fy_platform.WINDOW_PROBLEMS:
            code = "unexpected"
        problem = fy_platform.WINDOW_PROBLEMS[code]
        if self._opened_at is not None and now - self._opened_at >= STEADY:
            self._forget()
        self._opened_at = None
        self.look_again()
        self.record(code)
        if not self.starting:
            self._failures += 1
            self._seen = running(self._host)
            self._lasting = problem.lasting
            if self.give_up():
                self._retry_at = now + self._wait
                self._wait = min(self._wait * 2, RETRY_MAX)
        return problem.words + " " + ERROR

    def opened(self, now):
        """The separate panel is in place. Earlier failures count until it has lasted a while."""
        self.inside = False
        self._opened_at = now
        fy_platform.get(self._host).worked("own_window", "own_page")

    def give_up(self):
        return self._lasting or self._failures >= FAILURES_BEFORE_INSIDE

    def went_inside(self, reason):
        """Return the notice to show, or None when the person has already been told."""
        self.inside, self.reason = True, reason
        if self._told == reason:
            return None
        self._told = reason
        return inside_notice(reason)

    def try_window(self, now):
        return not self.inside or now >= self._retry_at
