"""Remembers what the last update checks found, and tells the badge and the notices."""

import fy_plugins
from fy_receipts import read_decky_receipt, read_receipt
from fy_update_base import (
    clean_text,
    disabled_in,
    frozen_in,
    is_protected,
    parse_version,
    prefs_of,
    valid_id,
)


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
        "asked": u.get("asked") is True,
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


def message(tag, names):
    """The words for a new Framey (its version, or ""), for the named plugins, or for both."""
    framey = "Framey %s is ready." % tag
    listed = ", ".join(names[:5]) + (" and more" if len(names) > 5 else "")
    settings = {"id": "open:settings", "label": "Open Settings"}
    plugins = {"id": "open:modules", "label": "Open Plugins"}
    if not names:
        title, body = "Framey update available", framey + " Open Settings to review and update."
    elif not tag:
        title, body = (
            "Plugin updates available (%d)" % len(names),
            "Updates are ready for: " + listed,
        )
    else:
        title = "Updates available (%d)" % (len(names) + 1)
        body = framey + " Updates are also ready for: " + listed
    actions = [plugins] * bool(names) + [settings] * bool(tag)
    return {"title": clean_text(title, 80), "body": clean_text(body, 400), "actions": actions}


class Record:
    """The only writer of the saved "updates" settings."""

    def __init__(self, ctx):
        self.ctx, self.host = ctx, ctx.host
        self.after = None
        # How the last "Update 3" ended, and what was installed then, until a window says that it has heard it.
        self._batch = None

    def store(self, mutate):
        host = self.host
        s = host.settings()
        u = normalise(s.get("updates"))
        mutate(u)
        s["updates"] = u
        host.save(s)
        return s

    def judged(self, m, found, before):
        """The record of one checked plugin. A plugin put there by hand does not know its commit. When the version
        numbers do not tell either, its first check only remembers the newest one, and a later one is news."""
        r = {"latest": found["latest"], "state": found["state"]}
        told = parse_version(found.get("version")) and parse_version(m.get("version"))
        if (
            r["state"] == "update"
            and not told
            and not self.ctx.sha(m["id"])
            and not is_protected(m)
        ):
            r["base"] = (before or {}).get("base") or r["latest"]
            r["state"] = "current" if r["base"] == r["latest"] else "update"
        return r

    def replaced(self, pid):
        """Another package is in place, so what was found out about the one before does not count for it."""
        try:
            self.store(lambda u: u["plugins"].pop(pid, None))
        except Exception as e:
            self.host.log("could not store update state:", e)

    def mark(self, pid, latest, state="current"):
        try:
            self.store(lambda u: u["plugins"].__setitem__(pid, {"latest": latest, "state": state}))
        except Exception as e:
            self.host.log("could not store update state:", e)

    def _judges(self):
        """Who decides whether a Decky plugin fits. A newer one may take what this one refused."""
        try:
            decky = self.host.use("fy_decky_runtime").status(self.host).get("version")
        except Exception:
            decky = None
        return "%s %s" % (self.host.VERSION, decky or "")

    def _refusal(self, latest, version):
        # The settings file keeps no empty field, and a longer or unusual one not at all.
        words = {"by": self._judges(), "version": version}
        kept = {k: clean_text(v, 80) for k, v in words.items()}
        return {"latest": latest, "state": "refused", **{k: v for k, v in kept.items() if v}}

    def refused(self, pid, latest, version):
        """Framey looked into this package and does not take it, so it is not offered again under this version number."""
        found = self._refusal(latest, version)
        try:
            self.store(lambda u: u["plugins"].__setitem__(pid, found))
        except Exception as e:
            self.host.log("could not store update state:", e)

    def refusal(self, pid, latest, version):
        """What refused() kept, if it still holds: a store can correct the number of a package, and then it may fit."""
        found = normalise(self.host.settings().get("updates"))["plugins"].get(pid, {})
        return found if found == self._refusal(latest, version) else None

    def _news(self, s):
        """The plugins with an update that somebody would want to hear about, as {id: version}."""
        u, off, frozen = normalise(s.get("updates")), disabled_in(s), frozen_in(s)
        ids = {m["id"] for m in self.host.manifests()}
        return {
            pid: r.get("latest")
            for pid, r in sorted(u["plugins"].items())
            if pid in ids
            and pid not in off
            and pid not in frozen
            and r.get("state") == "update"
            and not self._has(pid, r.get("latest"))
        }

    def _package(self, pid):
        """The commit or fingerprint of what is installed, "" when nothing says it."""
        receipt = read_receipt(self.host.PLUGINS / pid) or {"source": {}}
        decky = read_decky_receipt(self.host.PLUGINS / pid) or {}
        return self.ctx.sha(pid) or receipt["source"].get("commit") or decky.get("hash") or ""

    def _has(self, pid, latest):
        """An update that arrived another way, such as from the Store, is no news any more."""
        have = self._package(pid)
        return bool(have) and have[:7] == latest

    def _installed(self, results):
        """{id: (version, package)} for the plugins of these results that are there."""
        versions = {m["id"]: m.get("version", "") for m in self.host.manifests()}
        ids = [x["id"] for x in results if x["id"] in versions]
        return {pid: (versions[pid], self._package(pid)) for pid in ids}

    def keep_batch(self, number, results):
        """For the next window, when the one that asked is closed before the end."""
        self._batch = {"id": number, "results": results, "then": self._installed(results)}

    def late_batch(self, heard=None):
        """What keep_batch() kept, {"id", "results"}, or None once a window has heard it.

        A plugin that was not updated then, but was since, or is gone, is no news any more."""
        kept = self._batch
        if not kept or heard == kept["id"]:
            self._batch = None
            return None
        then, now = kept["then"], self._installed(kept["results"])
        results = [
            x
            for x in kept["results"]
            if x["state"] in ("ok", "current") or then.get(x["id"]) == now.get(x["id"])
        ]
        return {"id": kept["id"], "results": results} if results else None

    def waiting(self, state=None):
        """The plugins that have an update, and whether Framey itself has one."""
        s = state if isinstance(state, dict) else self.host.settings()
        return list(self._news(s)), normalise(s.get("updates"))["loader"]["state"] == "update"

    def badge(self, state=None):
        plugins, loader = self.waiting(state)
        return {"n": len(plugins) + int(loader), "loader": loader}

    def not_again(self):
        """This version of Framey was damaged, and the one from before is back. It is not offered again by itself for a
        day, and no message comes about it. Another version still counts, and so does a look that somebody asks for."""

        def mutate(u):
            tag, loader = "v" + self.host.VERSION, u["loader"]
            if loader["state"] and parse_version(loader["tag"]) in (None, parse_version(tag)):
                loader.update(tag=loader["tag"] or tag, state="")
            u["seen"]["loader"], u["last"] = tag, self.host.now()

        self.store(mutate)

    async def forget(self):
        """Nobody looks any more, so nothing found earlier is shown. The next look starts afresh."""
        try:
            s = self.store(lambda u: u.update(plugins={}, loader={"tag": "", "state": ""}, last=0))
        except Exception as e:
            self.host.log("could not store update state:", e)
            return
        await self.push(s)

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

    def _unsaid(self, s):
        """What the person wants to hear about and has not been told: Framey's version, and {id: version}."""
        prefs, u = prefs_of(s), normalise(s.get("updates"))
        tag, plugins = "", {}
        if prefs.get("notify_loader") is True and u["loader"]["state"] == "update":
            tag = u["loader"]["tag"] if u["loader"]["tag"] != u["seen"]["loader"] else ""
        if prefs.get("notify_plugins") is True:
            plugins = {
                pid: latest
                for pid, latest in self._news(s).items()
                if isinstance(latest, str) and latest and u["seen"]["plugins"].get(pid) != latest
            }
        return tag, plugins

    async def notify(self, s):
        """One message for everything new, and never again for the same versions once it was read."""
        host = self.host
        if not host.attached("main"):
            return
        tag, plugins = self._unsaid(s)
        if not tag and not plugins:
            return
        names = {m["id"]: m.get("name", m["id"]) for m in host.manifests()}
        names.update(fy_plugins.own_names(host))

        def mark(u):
            seen = u["seen"]
            seen["loader"] = tag or seen["loader"]
            seen["plugins"] = {
                k: v for k, v in {**seen["plugins"], **plugins}.items() if k in names
            }

        which = ",".join([tag, *("%s=%s" % one for one in sorted(plugins.items()))])
        words = message(tag, [names[p] for p in plugins])
        try:
            await host.say_note("updates|" + which, words, lambda: self.store(mark))
        except Exception as e:
            host.log("notice failed:", e)
