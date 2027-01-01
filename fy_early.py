"""Starts the programs of plugins with the headset, brings back those that had to end, and says how that stands.

Which ones: Decky plugins, as in Decky, and plugins made for Framey that ask for it with `start_with_framey` in their
plugin.json. Not one whose work in the background the person has turned off. Those made for Framey 1.0 always run, and
fy_old_backends keeps them.

Gently: once Steam and Framey are up and well, one after another, the one used last first, and only into memory that is
free. One that found no room, or had to end for another, starts as soon as there is some. One that fails is tried again a
few times with longer and longer pauses, and nobody waits for it. Not in a start without plugins.

Each start is noted before it begins. One that was under way when Framey ended without a word starts last the next time
and alone, and after two such times only when somebody uses it. While all is well one task sleeps until a program ends.

Front door: `want` when plugins were loaded or changed, `used` when one has answered its page, `forget` for one that is
removed, `why` and `works` for the plugin's card, `shutdown`, and METHODS with the person's choice."""

import asyncio
import json
import time

FILE = "early.json"  # {"recent": the plugins used last, newest first, "tried": {plugin: starts without a good end}}
SETTLED = 10  # Seconds after a change, so that whoever needs the room first has it.
LOOK, LOOKS = 10, 30  # Seconds between looks whether all is well, and how many.
BETWEEN = 1  # Seconds between two starts.
HOLDS = 10  # Seconds after which a start has gone well.
AGAIN = (10, 60, 300)  # Seconds until one that failed is tried again.
LASTS = 600  # Whoever ran this long before it ended by itself begins with the first pause again.
LATE = 60  # Seconds until it looks again when Steam's page was not there or not well for so long.
TRIES = 2  # So many starts may take Framey down with them. Once can have been a power cut.
SAVE = 300  # Seconds until a new order is written down, so that using plugins in turn does not write each time.
MOST = 256  # Names in the file
NOT_ITS_FAULT = ("memory", "busy", "busy_workers", "stopped", "forgotten", "shutdown", "no_backend")

FAILED = "Its helper did not start by itself, so it starts when you first use it."
WAITS = "Its helper waits for room"  # fy-home-plugins.js knows it by these words.
ONE_HAS = "{name} uses the room."
TWO_HAVE = "{one} and {two} use the room."
SOME_HAVE = "{name} and {n} more use the room."
ONLY_ONE = "Only one plugin may run at once, so its helper starts when you first use it."


class Early:
    def __init__(self, host):
        self.host, self.bell, self.task = host, asyncio.Event(), None
        self.recent, self.tried = self._read()
        self.suspects = set(self.tried)  # Framey ended while these were starting.
        self.failed = {}  # plugin: (failures in a row, when it may be tried again)
        self.began = {}  # plugin: when it last started by itself
        self.room = {}  # plugin: who uses the room it waits for
        self.timer = None
        self.patient = True  # for those made for 1.0, which come first, but only once

    def ring(self):
        self.bell.set()
        if (self.task is None or self.task.done()) and self.wanted():
            self.task = self.host.spawn(self._run())

    def wanted(self):
        """Those that should run now, in the order in which they start."""
        host, place = self.host, {pid: n for n, pid in enumerate(self.recent)}
        if not host.supervisor:
            return []
        found = [
            m["id"]
            for m in host.manifests()
            if asks(host, m)
            and not by_hand(host, m["id"])
            and host.may_load(m)
            and host.supervisor.state(m["id"])
        ]
        return sorted(found, key=lambda pid: (pid in self.suspects, place.get(pid, MOST), pid))

    async def _run(self):
        while self.wanted():
            self.host.supervisor.ended = self.bell.set
            self.bell.clear()
            await asyncio.sleep(SETTLED)
            wait = await self._start_all() if await self._well() else LATE
            try:
                await asyncio.wait_for(self.bell.wait(), wait)
            except asyncio.TimeoutError:
                pass

    async def _well(self):
        """Is everything up: Framey, Steam's page, and the plugins made for 1.0?"""
        host, well = self.host, False
        for _ in range(LOOKS):
            way_out, old = host.use("fy_way_out"), host.supervisor.old
            trouble = host.safe() or host.UNREPAIRED or host.CARD or host.DOUBT
            well = way_out and not trouble and way_out.calm(host)
            if well and not (self.patient and old and old.coming()):
                break
            await asyncio.sleep(LOOK)
        self.patient = False
        return well

    async def _start_all(self):
        """Seconds until one of them may be tried again, or None: not before something ends."""
        self.room.clear()
        supervisor, waits = self.host.supervisor, []
        for pid in self.wanted():
            left = self._left(pid)
            if left == 0 and await self._start(pid):
                await asyncio.sleep(HOLDS if pid in self.suspects else BETWEEN)
                self.suspects.discard(pid)
                continue
            if left == 0:
                left = supervisor.room_soon(pid) if pid in self.room else self._left(pid)
            if left is not None:
                waits.append(left)
        return min(waits, default=None)

    def _left(self, pid):
        """Seconds until it may start. None: it runs, or was given up."""
        state = self.host.supervisor.state(pid)
        if state not in ("stopped", "crashed", "failed"):
            return None
        if state != "stopped" and pid in self.began:  # It ended by itself.
            self._fail(pid, "it ended by itself", time.monotonic() - self.began[pid] > LASTS)
        times, when = self.failed.get(pid, (0, 0))
        if times > len(AGAIN) or self.tried.get(pid, 0) >= TRIES:
            return None
        return max(0, when - time.monotonic())

    async def _start(self, pid):
        supervisor, before = self.host.supervisor, self.tried.get(pid, 0)
        self.tried[pid], self.began[pid] = before + 1, time.monotonic()
        self._save()
        runs = False
        try:
            supervisor.afresh(pid)
            runs = await supervisor.early(pid)
        except Exception as problem:
            # One that alone needs more memory than there is for a plugin has failed; it does not wait for room.
            own = supervisor.state(pid) == "failed"
            if own or getattr(problem, "code", None) not in NOT_ITS_FAULT:
                self._fail(pid, str(problem) or type(problem).__name__)
                return False
        finally:  # Also when Framey ends in the ordinary way meanwhile.
            if not runs:
                self._ended_well(pid)
        if not runs:
            self.began.pop(pid, None)  # It may have been removed meanwhile.
            users = None if supervisor.only_called() else supervisor.holders(pid)
            self.room[pid] = users or []
            return False
        self.began[pid] = time.monotonic()
        self.host.loop().call_later(HOLDS, self._ended_well, pid)
        return True

    def _ended_well(self, pid):
        if self.tried.pop(pid, None):
            self._save()

    def _fail(self, pid, why, after_long=False):
        self.began.pop(pid, None)
        times = 1 if after_long else self.failed.get(pid, (0, 0))[0] + 1
        given_up = times > len(AGAIN)
        self.failed[pid] = times, time.monotonic() + (0 if given_up else AGAIN[times - 1])
        if given_up:
            self.host.supervisor.afresh(pid)  # so that its first use is not refused
            self.host.log(
                "[%s] does not start by itself any more until it is used: %s" % (pid, why)
            )

    def use(self, pid):
        self.failed.pop(pid, None)
        self._ended_well(pid)
        if self.recent[:1] != [pid]:
            self.recent = [pid, *(it for it in self.recent if it != pid)][:MOST]
            self.timer = self.timer or self.host.loop().call_later(SAVE, self._save)

    def again(self, pid):
        """The person has turned it on, or changed it."""
        self.failed.pop(pid, None)
        self.suspects.discard(pid)
        self._ended_well(pid)

    def forget(self, pid):
        """It is removed. Whether it was noted at all is in memory, so nothing is written for the others."""
        known = pid in self.recent or pid in self.tried
        for notes in (self.tried, self.failed, self.began, self.room):
            notes.pop(pid, None)
        self.suspects.discard(pid)
        self.recent = [it for it in self.recent if it != pid]
        if known:
            self._save()

    def end(self):
        if self.timer or self.tried:
            self.tried = {pid: n for pid, n in self.tried.items() if pid not in self.began}
            self._save()

    def _read(self):
        try:
            kept = json.loads((self.host.CONF.parent / FILE).read_bytes()[:65536])
            recent = [it for it in kept["recent"] if type(it) is str][:MOST]
            tried = {pid: n for pid, n in kept["tried"].items() if type(n) is int and n > 0}
            return recent, tried
        except (OSError, ValueError, RecursionError, KeyError, TypeError, AttributeError):
            return [], {}

    def _save(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        try:
            there = {m["id"] for m in self.host.manifests()}
            self.recent = [pid for pid in self.recent if pid in there]
            kept = {"recent": self.recent, "tried": self.tried}
            self.host.use("fy_store").write_json_atomic(self.host.CONF.parent / FILE, kept)
        except Exception as problem:
            self.host.log(FILE, "could not be saved:", type(problem).__name__)


def _of(host):
    if getattr(host, "early_starts", None) is None:
        host.early_starts = Early(host)
    return host.early_starts


def asks(host, meta):
    """Is this a plugin that should work from the start?"""
    if host.for_1_0(meta):
        return False
    if host.decky_managed(meta):
        ready = getattr(host.use("fy_decky_runtime"), "starts_early", None)
        code = host.plugin_dir(meta["id"]) / "vendor" / "decky" / "main.py"
        return bool(ready and ready(host)) and code.is_file()
    backend = meta.get("backend")
    return isinstance(backend, dict) and backend.get("start_with_framey") is True


def wakes(host, meta):
    """Does it ask to be started when the headset wakes up? fy_headset does that."""
    backend = meta.get("backend")
    asked = isinstance(backend, dict) and backend.get("start_on_wake") is True
    return asked and not host.for_1_0(meta)


def by_hand(host, pid):
    return pid in host.settings().get("modules", {}).get("by_hand", ())


def want(host, pid=None):
    """All plugins were loaded, or this one, because a person turned it on or off or changed it."""
    if host.safe():
        return
    early = _of(host)
    if pid:
        early.again(pid)
    early.ring()


def forget(host, pid):
    _of(host).forget(pid)


def used(host, pid):
    if host.supervisor and host.supervisor.goes_on(pid):  # Of the others nobody needs the order.
        _of(host).use(pid)


def why(host, meta):
    """In words, if its program should run and does not. Else an empty text."""
    early, pid, supervisor = _of(host), meta["id"], host.supervisor
    if not supervisor or not asks(host, meta) or by_hand(host, pid):
        return ""
    if supervisor.state(pid) not in ("stopped", "crashed", "failed"):
        return ""
    if early.tried.get(pid, 0) >= TRIES or early.failed.get(pid, (0,))[0] > len(AGAIN):
        return FAILED
    if pid not in early.room:
        return ""
    return ONLY_ONE if supervisor.only_called() else _waits(early.room[pid])


def _waits(users):
    # A longer sentence would not fit on the plugin's screen beside what else can stand there.
    users = [n if len(n) <= 24 else n[:23].rstrip() + "…" for n in dict.fromkeys(users)]
    said, more = WAITS + ". It starts by itself.", len(users) - 1
    if not users:
        return said
    if not more:
        return said + " " + ONE_HAS.format(name=users[0])
    if more == 1 and len(users[0] + users[1]) <= 24:
        return said + " " + TWO_HAVE.format(one=users[0], two=users[1])
    return said + " " + SOME_HAVE.format(name=users[0], n=more)


def works(host, meta):
    """For the plugin's page: may it work in the background, and the MB it takes, if that is known. None: it never asked."""
    starts = asks(host, meta)
    if not (starts or wakes(host, meta)):
        return None
    mb = host.supervisor.takes(meta["id"]) if host.supervisor else None
    said = {"on": not by_hand(host, meta["id"]), **({"mb": mb} if mb else {})}
    return said if starts else {**said, "wakes": True}  # It starts at waking only.


async def mod_background(host, arg):
    """{"id", "on"}: the person lets this plugin work in the background, or only while it is used."""
    state = host.use("fy_state")
    if not state:
        return {"error": "Your settings cannot be saved right now.", "code": "not_saved"}
    reply = await state.background(host, arg)
    if "error" in reply:
        return reply
    pid = arg["id"]
    meta = next((m for m in host.manifests() if m["id"] == pid), None)
    if meta and host.supervisor and host.supervisor.state(pid):
        host.load_backend(meta)  # Its program goes on, by the new rule.
        host.supervisor.settle(pid)
    want(host, pid)
    return {"ok": True}


def shutdown(host):
    early = getattr(host, "early_starts", None)
    if early:
        early.end()


METHODS = {"mod_background": mod_background}
