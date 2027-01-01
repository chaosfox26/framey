"""Plans and runs one update after another for several plugins, wherever each of them came from."""

import asyncio
import contextlib
import secrets

import fy_hold
import fy_plugins
from fy_update_base import (
    STAGES,
    disabled_in,
    frozen_in,
    is_link,
    is_protected,
    parse_version,
    right_reason,
    safe,
    valid_id,
)
from fy_update_words import (
    NEEDS_CHANNEL,
    UpdateError,
    explain,
)

BATCH_MAX = 32
TELL_WAIT = 2
# Reasons not to update a plugin that are nobody's failure.
SKIPPED = ("incompatible", "prerelease", "removed", "changed", "frozen", "checkout")


class Batch:
    """Update all: one plugin failing never stops the next."""

    def __init__(self, ctx, releases, installer, record):
        self.ctx, self.host = ctx, ctx.host
        self.releases, self.installer, self.record = releases, installer, record

    def skip_reason(self, m, dest, s, from_store=False):
        pid = m["id"]
        if not dest or not (from_store or self.host.source(m)[0]):
            return "no source"
        if is_protected(m):
            return "protected: updates from its own card"
        reason = right_reason(m)
        if reason:
            return reason
        if is_link(self.host.plugin_dir(pid)):
            return "linked folder"
        if (dest / ".git").exists():
            return "git checkout: update it with git"
        if pid in disabled_in(s):
            return "disabled"
        if pid in frozen_in(s):
            return "frozen"
        if self.ctx.pending(m, dest):
            return "pending update"
        return ""

    @safe
    async def plan(self, ids=None):
        host = self.host
        s = host.settings()
        ms = {m["id"]: m for m in host.manifests()}
        own = fy_plugins.own_names(host, ms.values())
        if ids is None:
            order = sorted(ms)
        elif isinstance(ids, list) and len(ids) <= BATCH_MAX and all(valid_id(x) for x in ids):
            order = list(dict.fromkeys(ids))
        else:
            raise UpdateError(
                "bad_batch", "Choose at most %d installed plugins at a time." % BATCH_MAX
            )
        rows, budget = [], BATCH_MAX
        for pid in order:
            m = ms.get(pid)
            if not m:
                rows.append(
                    {
                        "id": pid,
                        "name": pid,
                        "from": "",
                        "to": "",
                        "eligible": False,
                        "reason": "not installed",
                    }
                )
                continue
            row = {
                "id": pid,
                "name": own.get(pid) or m.get("name", pid),
                "from": m.get("version", ""),
                "to": "",
                "eligible": False,
                "reason": "",
            }
            rows.append(row)
            row["reason"] = self.skip_reason(m, host.real(pid), s)
            if row["reason"]:
                continue
            if budget <= 0:
                row["reason"] = "not checked: limit of %d reached" % BATCH_MAX
                continue
            budget -= 1
            try:
                await self.plan_row(m, row)
            except Exception as e:
                row["reason"] = explain(e)[0]
        return {"items": rows}

    async def plan_row(self, m, row):
        host = self.host
        pid = m["id"]
        g, _ = host.source(m)
        sha = await asyncio.to_thread(host.latest, *g)
        if sha == self.ctx.sha(pid):
            row["to"], row["reason"] = row["from"], "current"
            return
        meta = await self.releases.manifest_at(g, sha)
        row["to"] = meta.get("version") or sha[:7] if meta else sha[:7]
        bad = host.gate(meta) if meta else ""
        new = parse_version(meta.get("version", "")) if meta else None
        cur = parse_version(m.get("version", ""))
        if meta and "id" in meta and meta["id"] != pid:
            row["reason"] = "the newest code is for a different plugin"
        elif meta and self.ctx.plugin_state(m, meta.get("version", ""), sha) == "current":
            row["reason"] = "current"
        elif bad:
            row["reason"] = "incompatible: " + bad
        elif new and new.prerelease and self.ctx.plugin_channel() != "prerelease":
            row["reason"] = NEEDS_CHANNEL
        elif meta and new and cur and new < cur:
            row["reason"] = "the newest code is an older version than yours"
        elif meta and (new is None) != (cur is None):
            row["reason"] = (
                "the newest code numbers its versions differently: choose one under Versions"
            )
        else:
            row["eligible"] = True

    @safe
    async def apply(self, ids, keep=False):
        """keep: the window that asked may be closed before the end, so the next one can ask how it ended."""
        host = self.host
        if not (
            isinstance(ids, list) and 0 < len(ids) <= BATCH_MAX and all(valid_id(x) for x in ids)
        ):
            raise UpdateError(
                "bad_batch", "Choose 1 to %d installed plugins to update." % BATCH_MAX
            )
        s = host.settings()
        ms = {m["id"]: m for m in host.manifests()}
        own = fy_plugins.own_names(host, ms.values())
        results, order, sources = [], list(dict.fromkeys(ids)), self._sources()
        for place, pid in enumerate(order, 1):
            m = ms.get(pid)
            row = {
                "id": pid,
                "name": own.get(pid) or m.get("name", pid) if m else pid,
                "state": "failed",
                "from": m.get("version", "") if m else "",
                "to": "",
            }
            results.append(row)
            if not m:
                row.update(state="skipped", reason="not installed")
                continue
            await self._tell(pid, row["name"], place, len(order))
            try:
                receipt = sources.came_from(pid) if sources else None
                reason = self.skip_reason(m, host.real(pid), s, bool(receipt))
                if reason:
                    row.update(state="skipped", reason=reason)
                elif receipt:
                    row.update(await sources.newest(pid, receipt))
                else:
                    row.update(await self.update_one(m))
            except UpdateError as e:
                if e.code in SKIPPED:
                    row.update(state="skipped", reason=e.message)
                else:
                    self.failed(row, e.message, e.detail)
            except Exception as e:
                self.failed(row, *explain(e))
        await self.record.push(host.settings())
        number = secrets.token_hex(4)
        if keep:
            self.record.keep_batch(number, results)
        return {
            "batch": number,
            "results": results,
            "ok": sum(r["state"] == "ok" for r in results),
            "failed": sum(r["state"] == "failed" for r in results),
        }

    def _sources(self):
        """Without this part, plugins from GitHub are updated all the same."""
        try:
            from fy_update_sources import Sources
        except Exception as e:
            self.host.log("plugins of the Stores cannot be updated:", e)
            return None
        return Sources(self.host, self.record)

    async def _tell(self, pid, name, at, of):
        """The window says which one it is at. Nothing waits for a window that does not listen."""
        news = {"id": pid, "name": name, "at": at, "of": of}
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self.host.notify_page("_core", "batch", news), TELL_WAIT)

    def failed(self, row, said, detail):
        row.update(state="failed", error=said)
        if detail:
            row["detail"] = detail
            self.host.log("update problem:", row["id"], detail)

    async def update_one(self, m):
        host = self.host
        pid = m["id"]
        _, dest, g = self.ctx.plugin(pid)
        job = self.ctx.job(pid, STAGES)
        sha = await self.ctx.run(job, "check", host.latest, *g)
        if sha == self.ctx.sha(pid):
            return {"state": "current", "to": m.get("version", "")}
        with fy_hold.updating(pid):
            r = await self.installer.replace(
                job, pid, m, dest, g, sha, kind="commit", confirm=False
            )
        if r.get("error"):
            raise UpdateError(r.get("code", "failed"), r["error"])
        if "confirm" in r:
            return {
                "state": "skipped",
                "reason": "the newest code is an older version than yours",
            }
        return {"state": "ok", "to": r["version"]}
