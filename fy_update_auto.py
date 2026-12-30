"""Decides when an automatic check is due and runs it. It never installs anything."""

import asyncio

from fy_update_base import (
    disabled_in,
    frozen_in,
    prefs_of,
)
from fy_update_record import normalise
from fy_update_words import (
    is_rate_limit,
)

DAY, FLOOR, CYCLE_MAX = 86400, 21600, 20


class AutoCheck:
    """One timer, and at most one check running at a time."""

    SPACING = 2.0

    def __init__(self, ctx, releases, loader, record):
        self.ctx, self.host = ctx, ctx.host
        self.releases, self.loader, self.record = releases, loader, record
        self.cycled = None
        self.timer = None
        self.task = None
        self.running = False

    def status(self):
        s = self.host.settings()
        u = normalise(s.get("updates"))
        return {
            "enabled": prefs_of(s).get("autocheck") is True,
            "last": u["last"],
            "next_ok": u["next_ok"],
            "fails": u["fails"],
        }

    def due(self, now, floor=DAY, state=None):
        s = state if isinstance(state, dict) else self.host.settings()
        if prefs_of(s).get("autocheck") is not True:
            return False
        u = normalise(s.get("updates"))
        last = u["last"] if u["last"] <= now else 0
        wait = u["next_ok"] if u["next_ok"] <= now + FLOOR else 0
        return now >= wait and now - last >= floor

    def arm(self, delay=None):
        if self.timer is not None or self.ctx.pref("autocheck") is not True:
            return
        self.timer = self.host.loop().call_later(delay or 90 + self.host.rand() * 300, self.fire)

    def disarm(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    def fire(self):
        self.timer = None
        self.task = self.host.loop().create_task(self.cycle(FLOOR))
        self.arm(DAY)

    async def on_panel_open(self):
        """The very first look is left to the timer, so whoever does not want it can turn it off before."""
        u = normalise(self.host.settings().get("updates"))
        if u["last"] or u["fails"]:
            await self.cycle(DAY)

    async def cycle(self, floor):
        host = self.host
        if self.running or not self.due(host.now(), floor):
            return
        self.running = True
        try:
            await self.check_all(host.now())
        except Exception as e:
            host.log("automatic check failed:", e)
        finally:
            self.running = False
            spare = host.use("fy_give_back")
            if spare:
                spare.give_back()  # What the downloads took.

    async def check_all(self, now):
        host = self.host
        s = host.settings()
        off, frozen = disabled_in(s), frozen_in(s)
        prior = normalise(s.get("updates"))
        ms = [m for m in host.manifests() if m["id"] not in off and m["id"] not in frozen]
        ms.sort(key=lambda m: (m["id"] in prior["plugins"], m["id"]))
        errors, good, limited, recs = [], 0, False, {}
        cand = await self.loader.candidate()
        loader = None
        if cand.get("error"):
            errors.append(cand["error"])
            limited = cand.get("code") == "rate_limit"
        else:
            good += 1
            loader = self.ctx.loader_state(cand)
        first = True
        for m in ms[:CYCLE_MAX]:
            if limited:
                break
            if not first and self.SPACING:
                await asyncio.sleep(self.SPACING)
            first = False
            try:
                r = await asyncio.to_thread(self.releases.probe, m)
            except Exception as e:
                errors.append(e)
                limited = is_rate_limit(e)
                continue
            good += 1
            if r["state"] in ("update", "current"):
                recs[m["id"]] = self.record.judged(m, r, prior["plugins"].get(m["id"]))
        news = host.use("fy_update_news")
        if news:
            try:
                recs.update(await news.from_store(host, ms))
            except Exception as e:
                host.log("the Store was not checked for updates:", e)
        fails = prior["fails"]

        def mutate(u):
            ids = {m["id"] for m in host.manifests()}
            u["plugins"] = {k: v for k, v in u["plugins"].items() if k in ids}
            u["plugins"].update(recs)
            if loader:
                u["loader"].update(tag=cand["tag"], state=loader)
            if errors and not good:
                u["fails"] = fails + 1
                u["next_ok"] = now + (FLOOR if limited else min(FLOOR, 900 * 2 ** min(fails, 10)))
            elif limited:
                u["last"], u["fails"], u["next_ok"] = now, fails + 1, now + FLOOR
            else:
                u["last"], u["fails"], u["next_ok"] = now, 0, 0

        s = self.record.store(mutate)
        await self.record.notify(s)
        await self.record.push(s)
        if self.cycled:
            try:
                self.cycled()
            except Exception as e:
                host.log("maintenance hook failed:", e)
