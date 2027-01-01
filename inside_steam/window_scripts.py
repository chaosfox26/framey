"""May this plugin run its own code in Steam's windows? And if so, runs it, over the line that Framey holds anyway.

Such code can reach everything in Steam, the login too, and Framey cannot undo it. So it needs a yes of its own, asked for
when a plugin first needs it, and taken back at any time. What the code answers goes to that plugin and into no log.

  ask(pid, wants)  a plugin's call: {"success", "result"}, always at once when it may not, and then with a "code"
  state(pid)       "" (never needed), "asked", "yes", "no" or "hold"
  decide(pid, yes) the person's answer. Raises OSError when it could not be kept. A no is told to the plugin's room, so that
                   it can call the ways back (own-windows.js)
  page_lost(breaks) Steam's page went away: whoever ran code just before is put on hold until the person says yes again
"""

import asyncio
import contextlib
import json
import time

LONGEST = 256 * 1024
LIMIT = 30  # Seconds. After that Framey waits no more; code that loops is ended by the watcher.
SLOW = 1  # Seconds. Code that has not come back by then is a reason to look at once whether Steam still answers.
SOON = 30  # Seconds between a plugin's code and a break of Steam's page that make it a suspect.
WAITS = "Framey is asking whether this plugin may run its own code in Steam's windows"
NOT_ALLOWED = "You have not allowed this plugin to run its own code in Steam's windows"


TAKEN_BACK = json.dumps(
    {"event": "framey windows", "payload": "no"}
)  # Only Framey's own events have a space in the name.


def _no(why, code=None):
    return {"success": False, "result": why, **({"code": code} if code else {})}


class WindowScripts:
    def __init__(self, answers, start, news=lambda pid: None, look=lambda: None):
        """`start(call)`: calls this in Steam's page and gives a future of its value. `news(pid)`: its state is another.
        `look()`: the watcher asks now whether Steam answers."""
        self._answers, self._start, self._news, self._look = answers, start, news, look
        self._busy, self._ran, self.lost = set(), {}, None
        self._starting = {}  # Whose code itself has not come back yet, also when nobody waits for it any more; the oldest first

    def state(self, pid):
        return self._answers.scripts(pid)

    def suspect(self):
        """Steam's page is stuck, and the browser cannot say in what, because the code of its other windows is out of
        sight. If a plugin's code there has not come back, it is that one."""
        return next(iter(self._starting), None)

    def decide(self, pid, yes):
        self._answers.set_scripts(pid, "yes" if yes else "no")
        self._news(pid)
        if not yes:
            self._telling = asyncio.ensure_future(self._tell(pid, TAKEN_BACK))

    async def _tell(self, pid, text):
        with contextlib.suppress(OSError, ValueError, AttributeError):  # Steam's page may be gone.
            await (await self._start("hear(%s, %s)" % (json.dumps(pid), json.dumps(text))))

    async def ask(self, pid, wants):
        state = self.state(pid)
        if state in ("", "asked"):
            if not state:
                self._answers.set_scripts(pid, "asked")
                self._news(pid)
            return _no(WAITS, "asked")
        if state != "yes" or not self._answers.may_change_pages(pid):
            return _no(NOT_ALLOWED, "not_allowed")
        title, wait, code = (wants.get(it) for it in ("tab", "wait", "code"))
        if not isinstance(title, str) or not isinstance(code, str) or len(title) > 200:
            return _no("A title and code are needed")
        if len(code) > LONGEST:
            return _no("The code may have 256 KB")
        if pid in self._busy or pid in self._starting:
            return _no("Other code of this plugin is still running")
        self._busy.add(pid)
        self._ran[pid] = time.time()
        # Like a change to Steam's pages: what it did can outlive the plugin, and the card says how to clear that.
        self._answers.may_leave(pid)
        try:
            what = ", ".join(json.dumps(it) for it in (pid, title, code, wait is True))
            said = await self._run(pid, "scripts.run(%s)" % what)
            if "waits" in said:
                said = await asyncio.wait_for(
                    await self._start("scripts.answer(%d)" % said["waits"]), LIMIT
                )
            return said
        except asyncio.TimeoutError:
            return _no("It took longer than 30 seconds")
        except (OSError, ValueError, AttributeError):
            return _no("Steam did not answer")
        finally:
            self._busy.discard(pid)

    async def _run(self, pid, call):
        """It stays a suspect until the browser has really answered, or the line to it is closed."""
        asked = self._starting[pid] = await self._start(call)
        asked.add_done_callback(lambda it: self._starting.pop(pid, None))
        done, _ = await asyncio.wait([asked], timeout=min(SLOW, LIMIT))
        if not done:
            self._look()
            done, _ = await asyncio.wait([asked], timeout=LIMIT)
            if not done:
                raise asyncio.TimeoutError
        return asked.result()

    def page_lost(self, breaks):
        """`breaks(since)`: how often Steam's page broke since then, or None if nobody can tell. An ordinary restart of
        Steam is no break."""
        lost, self.lost = self.lost, None
        ran, self._ran = self._ran, {}
        for pid, at in ran.items():
            if lost and lost - at <= SOON and self.state(pid) == "yes" and breaks(at) != 0:
                self._answers.set_scripts(pid, "hold")
                self._news(pid)
