"""Plans and runs one update after another for several plugins."""

import asyncio

from fy_update_base import (
    STAGES,
    disabled_in,
    frozen_in,
    is_link,
    is_protected,
    parse_version,
    safe,
    valid_id,
)
from fy_update_words import (
    UpdateError,
    explain,
)

BATCH_MAX = 32
# Reasons not to update a plugin that are nobody's failure.
SKIPPED = ("incompatible", "prerelease", "removed", "changed", "frozen", "checkout")


class Batch:
    """Update all: one plugin failing never stops the next."""

    def __init__(self, ctx, releases, installer, record):
        self.ctx, self.host = ctx, ctx.host
        self.releases, self.installer, self.record = releases, installer, record

    def skip_reason(self, m, dest, s):
        pid = m["id"]
        g, _ = self.host.source(m)
        if not g or not dest:
            return "no source"
        if is_protected(m):
            return "protected: updates from its own card"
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
                "name": m.get("name", pid),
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
        elif new and new.prerelease and self.ctx.channel() != "prerelease":
            row["reason"] = "Prerelease versions need the Prerelease channel (Settings)"
        elif meta and new and cur and new < cur:
            row["reason"] = "the newest code is an older version than yours"
        elif meta and (new is None) != (cur is None):
            row["reason"] = (
                "the newest code numbers its versions differently: choose one under Versions"
            )
        else:
            row["eligible"] = True

    @safe
    async def apply(self, ids):
        host = self.host
        if not (
            isinstance(ids, list) and 0 < len(ids) <= BATCH_MAX and all(valid_id(x) for x in ids)
        ):
            raise UpdateError(
                "bad_batch", "Choose 1 to %d installed plugins to update." % BATCH_MAX
            )
        s = host.settings()
        ms = {m["id"]: m for m in host.manifests()}
        results = []
        for pid in dict.fromkeys(ids):
            m = ms.get(pid)
            row = {
                "id": pid,
                "name": m.get("name", pid) if m else pid,
                "state": "failed",
                "from": m.get("version", "") if m else "",
                "to": "",
            }
            results.append(row)
            if not m:
                row.update(state="skipped", reason="not installed")
                continue
            try:
                reason = self.skip_reason(m, host.real(pid), s)
                if reason:
                    row.update(state="skipped", reason=reason)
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
        return {
            "results": results,
            "ok": sum(r["state"] == "ok" for r in results),
            "failed": sum(r["state"] == "failed" for r in results),
        }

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
        r = await self.installer.replace(job, pid, m, dest, g, sha, kind="commit", confirm=False)
        if r.get("error"):
            raise UpdateError(r.get("code", "failed"), r["error"])
        if "confirm" in r:
            return {
                "state": "skipped",
                "reason": "the newest code is an older version than yours",
            }
        return {"state": "ok", "to": r["version"]}
