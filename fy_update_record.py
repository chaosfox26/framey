"""Remembers what the last update checks found, and tells the badge and the notices."""

from fy_update_base import clean_text, disabled_in, frozen_in, prefs_of, valid_id


def number(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else 0


def normalise(u):
    u = u if isinstance(u, dict) else {}
    seen = u.get("seen") if isinstance(u.get("seen"), dict) else {}
    loader = u.get("loader") if isinstance(u.get("loader"), dict) else {}
    plugins = u.get("plugins") if isinstance(u.get("plugins"), dict) else {}
    sp = seen.get("plugins") if isinstance(seen.get("plugins"), dict) else {}
    return {
        "last": number(u.get("last")),
        "next_ok": number(u.get("next_ok")),
        "fails": int(number(u.get("fails"))),
        "loader": {
            "tag": loader.get("tag") if isinstance(loader.get("tag"), str) else "",
            "state": loader.get("state") if isinstance(loader.get("state"), str) else "",
        },
        "plugins": {k: v for k, v in plugins.items() if valid_id(k) and isinstance(v, dict)},
        "seen": {
            "loader": seen.get("loader") if isinstance(seen.get("loader"), str) else "",
            "plugins": {k: v for k, v in sp.items() if valid_id(k) and isinstance(v, str)},
        },
    }


class Record:
    """The only writer of the saved "updates" settings."""

    def __init__(self, ctx):
        self.ctx, self.host = ctx, ctx.host
        self.after = None

    def store(self, mutate):
        host = self.host
        s = host.settings()
        u = normalise(s.get("updates"))
        mutate(u)
        s["updates"] = u
        host.save(s)
        return s

    def mark(self, pid, latest, state="current"):
        try:
            self.store(lambda u: u["plugins"].__setitem__(pid, {"latest": latest, "state": state}))
        except Exception as e:
            self.host.log("could not store update state:", e)

    def badge(self, state=None):
        host = self.host
        s = state if isinstance(state, dict) else host.settings()
        u = normalise(s.get("updates"))
        off, frozen = disabled_in(s), frozen_in(s)
        ids = {m["id"] for m in host.manifests()}
        n = sum(
            1
            for pid, r in u["plugins"].items()
            if pid in ids and pid not in off and pid not in frozen and r.get("state") == "update"
        )
        loader = u["loader"]["state"] == "update"
        return {"n": n + int(loader), "loader": loader}

    async def checked(self, checked):
        recs = {
            k: {"latest": v.get("latest", ""), "state": v["state"]}
            for k, v in (checked or {}).items()
            if valid_id(k)
            and isinstance(v, dict)
            and v.get("state") in ("update", "current")
            and isinstance(v.get("latest", ""), str)
        }
        try:
            s = self.store(lambda u: u["plugins"].update(recs))
        except Exception as e:
            self.host.log("could not store update state:", e)
            return
        await self.notify(s)
        await self.push(s)

    async def pushed(self, pending):
        r = await pending
        await self.push(self.host.settings())
        return r

    async def push(self, s):
        if self.after:
            try:
                await self.after(self.badge(s))
            except Exception as e:
                self.host.log("badge push failed:", e)

    async def notify(self, s):
        host = self.host
        prefs, u = prefs_of(s), normalise(s.get("updates"))
        if not host.attached("main"):
            return
        off, frozen = disabled_in(s), frozen_in(s)
        ms = {m["id"]: m for m in host.manifests()}
        sent = {}
        tag = u["loader"]["tag"]
        if (
            prefs.get("notify_loader") is True
            and u["loader"]["state"] == "update"
            and tag
            and tag != u["seen"]["loader"]
        ):
            try:
                await host.notify_page(
                    "_core",
                    "notice",
                    {
                        "title": "Framey update available",
                        "body": clean_text(
                            "Framey %s is ready. Open Settings to review and update." % tag, 400
                        ),
                        "actions": [{"id": "open:settings", "label": "Open Settings"}],
                    },
                )
                sent["loader"] = tag
            except Exception as e:
                host.log("notice failed:", e)
        if prefs.get("notify_plugins") is True:
            fresh = [
                (pid, r["latest"])
                for pid, r in sorted(u["plugins"].items())
                if pid in ms
                and pid not in off
                and pid not in frozen
                and r.get("state") == "update"
                and isinstance(r.get("latest"), str)
                and r["latest"]
                and u["seen"]["plugins"].get(pid) != r["latest"]
            ]
            if fresh:
                names = ", ".join(ms[p].get("name", p) for p, _ in fresh[:5]) + (
                    " and more" if len(fresh) > 5 else ""
                )
                try:
                    await host.notify_page(
                        "_core",
                        "notice",
                        {
                            "title": clean_text("Plugin updates available (%d)" % len(fresh), 80),
                            "body": clean_text("Updates are ready for: " + names, 400),
                            "actions": [{"id": "open:modules", "label": "Open Plugins"}],
                        },
                    )
                    sent["plugins"] = dict(fresh)
                except Exception as e:
                    host.log("notice failed:", e)
        if sent:

            def mark(x):
                if "loader" in sent:
                    x["seen"]["loader"] = sent["loader"]
                x["seen"]["plugins"].update(sent.get("plugins", {}))
                x["seen"]["plugins"] = {k: v for k, v in x["seen"]["plugins"].items() if k in ms}

            self.store(mark)
