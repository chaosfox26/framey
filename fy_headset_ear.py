"""Hears from the system itself when the headset goes to sleep and wakes up, comes on or off the charger, and has a
network. Not from Steam's pages, which change with Steam's updates.

It asks for nothing again and again: the system's services say it, over their bus (fy_system_bus.py). While nobody wants
to know, there is no connection and no task.

Before the headset sleeps, plugins get a moment. For that the system hands out a lock, to every program and without a
password, as SteamVR has one too. Framey lets go of it as soon as they are done, and after HOLD seconds in any case.

When somebody sleeps is their own business. It is never logged and never kept.

Front door: Ear(news, log), then want, facts, look and close. `await news(name, value)` gets
    "sleep", None    "wake", seconds it slept or None    "power", {"plugged", "charge"}    "network", True or False
"""

import asyncio
import os
import time

import fy_system_bus

LOGIN, LOGIN_AT = "org.freedesktop.login1", "/org/freedesktop/login1"
MANAGER = LOGIN + ".Manager"
POWER, POWER_AT = "org.freedesktop.UPower", "/org/freedesktop/UPower"
BATTERY, BATTERY_AT = POWER + ".Device", POWER_AT + "/devices/DisplayDevice"
NETWORK, NETWORK_AT = "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager"
ON_THE_INTERNET = 70  # NetworkManager's number for it. 60 is a network that leads nowhere.
SERVICES = {"sleep": LOGIN, "wake": LOGIN, "power": POWER, "network": NETWORK}
BESIDE = {
    POWER: "power",
    NETWORK: "network",
}  # Trouble with one of these is its own, and never that of sleep.
WHY = ("Framey", "Plugins save or mute before the headset sleeps")
HOLD = 1.0
PAUSES = (1, 5, 30, 300)  # Seconds until what went wrong is tried again. The last one goes on.
UNKNOWN = {"sleep": False, "plugged": None, "charge": None, "online": None}
FACTS = {"power": ("plugged", "charge"), "network": ("online",)}


def clocks():
    """Seconds since the start of the headset: with the time it slept, and without."""
    return time.clock_gettime(time.CLOCK_BOOTTIME), time.monotonic()


class Ear:
    def __init__(self, news, log, address, clock=clocks, pauses=PAUSES, hold=HOLD):
        self.news, self.log, self.address, self.clock = news, log, address, clock
        self.pauses, self.hold, self.limit = pauses, hold, fy_system_bus.LIMIT
        self.wanted, self.facts = frozenset(), dict(UNKNOWN)
        self.task = self.telling = self.lock = None
        self.asleep, self.turned, self.since = False, False, None
        self.changed, self.jobs, self.turns = asyncio.Event(), set(), {}
        self.bus, self.owners, self.said, self.well = None, {}, None, False

    def want(self, kinds):
        """Any of "sleep", "wake", "power" and "network". None of them: it ends."""
        if frozenset(kinds) == self.wanted:
            return
        self.wanted = frozenset(kinds)
        self.changed.set()
        if self.wanted and self.task is None:
            self.task = asyncio.ensure_future(self._run())

    async def close(self):
        self.want(())
        for task in (self.task, self.telling, *self.jobs):
            if task and not task.done():
                task.cancel()
                await asyncio.wait({task})

    async def look(self):
        """What is so right now, asked once. What the system does not say is None, and for "sleep" False."""
        facts, bus = dict(UNKNOWN), self._bus(lambda *_: None, lambda _: None)
        try:
            await bus.open(self.address)
            for kind in ("sleep", "power", "network"):
                try:
                    if await bus.owner(SERVICES[kind]):
                        facts.update(await self._now(bus, kind))
                except Exception:
                    continue  # The others may still know.
        except Exception:
            pass
        finally:
            bus.close()
        return facts

    # ---------- the connection ----------

    def _bus(self, heard, lost):
        bus = fy_system_bus.Bus(heard, lost)
        bus.limit = self.limit
        return bus

    async def _run(self):
        failed = 0
        try:
            while self.wanted:
                self.changed.clear()
                self.well = False
                try:
                    await self._listen()
                    failed = 0
                except Exception as why:  # What another program answers can be wrong in any way.
                    if self.well:
                        failed = 0  # Only an interruption. It is not logged, because it may come with waking.
                    else:
                        self._say("Framey cannot hear when the headset sleeps:", type(why).__name__)
                    await self._pause(self.changed, failed)
                    failed += 1
        finally:
            self.task, self.asleep, self.since, self.said = None, False, None, None

    async def _pause(self, early, failed):
        """Until it is time for the next try, or until `early` is set."""
        try:
            await asyncio.wait_for(early.wait(), self.pauses[min(failed, len(self.pauses) - 1)])
        except asyncio.TimeoutError:
            pass

    async def _listen(self):
        """Returns when something else is wanted. Raises when the bus or the service for sleep goes away."""
        ended = asyncio.get_running_loop().create_future()
        again = {name: asyncio.Event() for name, kind in BESIDE.items() if kind in self.wanted}

        def lost(why):
            if not ended.done():
                ended.set_exception(ConnectionError(str(why)))

        def heard(sender, path, member, values):
            if (sender, member) == (fy_system_bus.BUS, "NameOwnerChanged"):
                if values and values[0] in again:
                    again[values[0]].set()
                else:
                    lost("a service began or ended")
            else:
                self._take(self.owners.get(sender), path, member, values)

        bus, changed = self._bus(heard, lost), asyncio.ensure_future(self.changed.wait())
        beside = []
        try:
            await bus.open(self.address)
            if self.wanted & {"sleep", "wake"}:
                await self._follow(bus, "sleep")
                self.bus = bus
                if "sleep" in self.wanted:
                    self._job(self._hold_up())
            beside += [asyncio.ensure_future(self._beside(bus, *one)) for one in again.items()]
            self.well = True
            self._say("Framey listens to the system for its plugins")
            await asyncio.wait({ended, changed}, return_when=asyncio.FIRST_COMPLETED)
            if ended.done():
                ended.result()
        finally:
            for waiting in (changed, ended, *beside):
                waiting.cancel()
            bus.close()
            self._let_go()
            self.bus, self.owners, self.facts = None, {}, dict(UNKNOWN)

    async def _beside(self, bus, name, again):
        """Follows the charger or the network for as long as this connection lasts. `again`: that service began or ended."""
        kind, failed = BESIDE[name], 0
        while not bus.gone:
            again.clear()
            self.owners = {owner: one for owner, one in self.owners.items() if one != name}
            self.facts.update((fact, None) for fact in FACTS[kind])
            try:
                await self._follow(bus, kind)
                failed = 0
                await again.wait()
            except Exception:
                # state() says that it is not known. A line in the log may come with waking.
                await self._pause(again, failed)
                failed += 1

    async def _follow(self, bus, kind):
        name = SERVICES[kind]
        await bus.listen(sender=fy_system_bus.BUS, member="NameOwnerChanged", arg0=name)
        owner = await bus.owner(name)
        if owner is None:
            return  # It may still come, and then this begins anew.
        self.owners[owner] = name
        if name == LOGIN:
            await bus.listen(sender=name, interface=MANAGER, member="PrepareForSleep")
        elif name == NETWORK:
            await bus.listen(sender=name, interface=name, member="StateChanged")
        else:
            for path in (POWER_AT, BATTERY_AT):
                await bus.listen(sender=name, path=path, member="PropertiesChanged")
        # What it hears while it asks is younger than the answer, and counts.
        if name == LOGIN:
            self.turned = False
            asleep = await self._asleep(bus)
            self.facts["sleep"] = type(asleep) is bool
            if not self.turned:
                self._sleeps(asleep)
        else:
            now = await self._now(bus, kind)
            self.facts.update((fact, now[fact]) for fact in now if self.facts[fact] is None)

    async def _now(self, bus, kind):
        if SERVICES[kind] == LOGIN:
            return {"sleep": type(await self._asleep(bus)) is bool}
        if kind == "network":
            state = await bus.get(NETWORK, NETWORK_AT, NETWORK, "State")
            return {"online": state == ON_THE_INTERNET}
        on_battery = await bus.get(POWER, POWER_AT, POWER, "OnBattery")
        charge = await bus.get(POWER, BATTERY_AT, BATTERY, "Percentage")
        return _power({"OnBattery": on_battery, "Percentage": charge})

    @staticmethod
    async def _asleep(bus):
        return await bus.get(LOGIN, LOGIN_AT, MANAGER, "PreparingForSleep")

    def _say(self, *words):
        if words != self.said:
            self.said = words
            self.log(*words)

    # ---------- what it hears ----------

    def _take(self, name, path, member, values):
        first = values[0] if values else None
        if name == LOGIN and member == "PrepareForSleep":
            self.turned = True
            self._sleeps(first)
        elif name == NETWORK and (path, member) == (NETWORK_AT, "StateChanged"):
            if type(first) is int:
                self._fact("network", {"online": first == ON_THE_INTERNET})
        elif name == POWER and member == "PropertiesChanged" and len(values) == 3:
            self._fact("power", self._steady(_power(values[1])))

    def _steady(self, news):
        """One per cent less on the charger, or more without it, is the gauge that wobbles, and no news."""
        plugged, before = news.get("plugged", self.facts["plugged"]), self.facts["charge"]
        known = None not in (plugged, before, news.get("charge"))
        if known and news["charge"] - before == (-1 if plugged else 1):
            del news["charge"]
        return news

    def _fact(self, kind, news):
        if any(self.facts[key] != value for key, value in news.items()):
            self.facts.update(news)
            both = {key: self.facts[key] for key in FACTS["power"]}
            self._job(self._tell_fact(kind, both if kind == "power" else self.facts["online"]))

    async def _tell_fact(self, kind, value):
        async with self.turns.setdefault(kind, asyncio.Lock()):
            await self._tell(kind, value)

    def _sleeps(self, on):
        if type(on) is not bool or on == self.asleep:
            return
        self.asleep, now, slept = on, self.clock(), None
        if on:
            self.since = now
        elif self.since:
            whole, awake = (after - before for after, before in zip(now, self.since))
            slept = max(0, round(whole - awake))
        self.telling = self._job(self._tell_sleep(on, slept, self.telling))

    async def _tell_sleep(self, on, slept, before):
        lock, self.lock = self.lock, None
        try:
            # Before sleep, everything is in this time: also the end of what still tells of the last waking.
            async with asyncio.timeout(self.hold if on else None):
                if before and not before.done():
                    if on:
                        before.cancel()
                    await asyncio.wait({before})
                if on:
                    await self._tell("sleep", None)
        except asyncio.TimeoutError:
            pass
        finally:
            if lock is not None:
                os.close(lock)
        if not on:
            if "sleep" in self.wanted:
                # Beside it: waking is told at once, however slow that service is.
                self._job(self._hold_up())
            await self._tell("wake", slept)

    async def _tell(self, name, value):
        try:
            await self.news(name, value)
        except Exception as error:
            if name not in ("sleep", "wake"):  # The log would say when somebody slept.
                self.log("news of the headset did not reach the plugins:", type(error).__name__)

    def _job(self, work):
        job = asyncio.ensure_future(work)
        self.jobs.add(job)
        job.add_done_callback(self.jobs.discard)
        return job

    # ---------- the lock ----------

    async def _hold_up(self):
        """Without it plugins still hear of it, but may be cut off in the middle."""
        bus = self.bus
        if bus is None or self.lock is not None or self.asleep:
            return
        try:
            lock = await bus.call_for_file(
                LOGIN, LOGIN_AT, MANAGER, "Inhibit", "sleep", *WHY, "delay"
            )
        except Exception:
            return
        if self.bus is not bus or self.lock is not None or self.asleep:
            return os.close(lock)
        self.lock = lock

    def _let_go(self):
        lock, self.lock = self.lock, None
        if lock is not None:
            os.close(lock)


def _power(said):
    """Of what the system says about power, what plugins are told."""
    news = {}
    if type(said) is not dict:
        return news
    if type(said.get("OnBattery")) is bool:
        news["plugged"] = not said["OnBattery"]
    charge = said.get("Percentage")
    if type(charge) is float and 0 <= charge <= 100:
        news["charge"] = int(charge)
    return news
