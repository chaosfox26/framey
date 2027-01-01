"""Puts a chosen version in place, and brings the old one back when that fails."""

import asyncio
import contextlib
import inspect
import shutil
import tempfile

import fy_hold
from fy_update_base import (
    SHA,
    STAGES,
    TAG,
    as_update_error,
    changing,
    finish_transaction,
    is_link,
    is_pre,
    is_protected,
    loads,
    parse_version,
    read_text,
    right_reason,
    safe,
    write_records,
)
from fy_update_keep import KeptCopy, settings_along, settings_reset, standing_still
from fy_update_words import (
    BAD_TAG,
    BECOMES_PROTECTED,
    CONFIRM,
    CONFIRM_UNKNOWN,
    FORWARD_ONLY,
    LINKED,
    NEEDS_CHANNEL,
    NOT_COMPARABLE,
    NOT_RESET,
    NOT_RESTORED,
    NO_IDENTITY,
    OLDER,
    PENDING,
    PROTECTED_REPAIR,
    PROTECTED_UPDATE,
    RESTORED,
    UNCHANGED,
    UpdateError,
    package_problem,
)


class Installer:
    """Updates, version installs and repairs of ordinary plugins."""

    def __init__(self, ctx, releases, record):
        self.ctx, self.host = ctx, ctx.host
        self.releases, self.record = releases, record

    @safe
    async def update(self, pid):
        m, dest, g = self.ctx.plugin(pid)
        if self.ctx.pending(m, dest):
            raise UpdateError("pending", PENDING)
        self.ctx.require_unfrozen(m)
        job = self.ctx.job(pid, STAGES)
        sha = await self.ctx.run(job, "check", self.host.latest, *g)
        if sha == self.ctx.sha(pid):
            return {"current": True}
        have = m.get("version", "")
        with fy_hold.updating(pid):
            r = await self.record.pushed(
                self.replace(
                    job, pid, m, dest, g, sha, kind="commit", confirm=parse_version(have) is None
                )
            )
        if "confirm" in r:
            if parse_version(r["version"]) is None:
                raise UpdateError("not_comparable", NOT_COMPARABLE % have)
            raise UpdateError("downgrade", OLDER % (r["version"], have))
        return r

    @safe
    async def install_version(self, pid, tag, confirm=False):
        m, dest, g = self.ctx.plugin(pid)
        tag = tag if isinstance(tag, str) else ""
        if not (TAG.fullmatch(tag) or SHA.fullmatch(tag)):
            raise UpdateError("bad_tag", BAD_TAG)
        want = parse_version(tag)
        if is_protected(m):
            cur = parse_version(m.get("version", ""))
            raise UpdateError(
                "protected", FORWARD_ONLY if want and cur and want < cur else PROTECTED_UPDATE
            )
        self.ctx.require_unfrozen(m)
        if not SHA.fullmatch(tag) and want is None:
            raise UpdateError("bad_tag", BAD_TAG)
        if is_pre(tag) and self.ctx.plugin_channel() != "prerelease":
            raise UpdateError("prerelease", NEEDS_CHANNEL)
        job = self.ctx.job(pid, STAGES)
        sha = await self.ctx.run(job, "check", self.releases.resolve, g, tag)
        if sha == self.ctx.sha(pid):
            return {"current": True}
        have = parse_version(m.get("version", ""))
        return await self.record.pushed(
            self.replace(
                job,
                pid,
                m,
                dest,
                g,
                sha,
                kind="commit" if SHA.fullmatch(tag) else "release",
                tag="" if SHA.fullmatch(tag) else tag,
                confirm=confirm,
                lower=bool(want and have and want < have),
            )
        )

    @safe
    async def repair(self, pid, reset=False, confirm=False):
        m, dest, g = self.ctx.plugin(pid)
        if is_protected(m):
            raise UpdateError(
                "protected",
                PROTECTED_REPAIR,
            )
        ident = self.identity(pid)
        if reset and not confirm:
            return {
                "confirm": "Reset also deletes this plugin's saved settings and cannot be undone. Everything else is kept."
            }
        job = self.ctx.job(pid, STAGES)
        await self.ctx.run(job, "check", self.nothing)
        return await self.record.pushed(
            self.replace(
                job,
                pid,
                m,
                dest,
                g,
                ident["commit"],
                kind=ident["kind"],
                tag=ident["tag"],
                confirm=True,
                reset=reset,
                repairing=True,
            )
        )

    @staticmethod
    def nothing():
        return None

    def identity(self, pid):
        d = self.host.plugin_dir(pid)
        raw = read_text(d / ".identity.json", 4096)
        if raw:
            try:
                j = loads(raw)
            except ValueError:
                j = None
            if isinstance(j, dict):
                if (
                    j.get("kind") in ("commit", "release")
                    and isinstance(j.get("commit"), str)
                    and SHA.fullmatch(j["commit"])
                ):
                    return {
                        "kind": j["kind"],
                        "commit": j["commit"],
                        "tag": j["tag"]
                        if isinstance(j.get("tag"), str) and TAG.fullmatch(j["tag"])
                        else "",
                    }
                raise UpdateError("no_identity", NO_IDENTITY)
        v = self.ctx.sha(pid)
        if v:
            return {"kind": "commit", "commit": v, "tag": ""}
        raise UpdateError("no_identity", NO_IDENTITY)

    def archive(self, g, sha, job, file):
        """The package, in FILE when the host can write it there instead of holding it in memory."""
        fn = self.host.archive
        try:
            known = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            known = ()
        offered = {"progress": job.progress, "to": file}
        return fn(g[0], g[1], sha, **{k: v for k, v in offered.items() if k in known})

    def vet(self, data, pid):
        v = self.host.vet(data)
        if isinstance(v, dict):
            raise package_problem(v.get("error") or "not valid", v.get("code"))
        z, infos, base, vid, meta = v
        if vid != pid:
            raise UpdateError(
                "wrong_plugin",
                "This download is the plugin %s, not %s, so it was not installed." % (vid, pid),
            )
        if is_protected(meta):
            raise UpdateError("protected", BECOMES_PROTECTED)
        reason = right_reason(meta, self.host.manifest(self.host.plugin_dir(pid)))
        if reason:
            raise UpdateError("administrator", reason)
        bad = self.host.gate(meta)
        if bad:
            raise UpdateError("incompatible", bad)
        return z, infos, base, meta

    async def replace(
        self,
        job,
        pid,
        m,
        dest,
        g,
        sha,
        *,
        kind,
        tag="",
        confirm=False,
        reset=False,
        lower=False,
        repairing=False,
    ):
        """Download and check first. Only the swap itself keeps other changes waiting."""
        host = self.host
        if is_link(host.plugin_dir(pid)):
            raise UpdateError("bad_link", LINKED)
        self.ctx.require_no_checkout(pid, dest)
        record = self.ctx.record(pid)
        # A file without a name: whatever happens, even a power cut, nothing is left behind.
        with tempfile.TemporaryFile(dir=host.PLUGINS) as file:
            data = await self.ctx.run(job, "download", self.archive, g, sha, job, file)
            found = await self.ctx.run(job, "verify", self.vet, data, pid)
            down = self.downgrade(found[3], m, lower, repairing)
            if down and not confirm:
                return down
            ident = {"kind": kind, "source": "%s/%s" % (g[0], g[1]), "commit": sha}
            if tag:
                ident["tag"] = tag
            async with changing(host):
                self.ctx.still(m, dest, record, frozen_ok=repairing)
                swap = self.swap(job, m, dest, found, ident, bool(down), reset, repairing)
                return await finish_transaction(swap)

    def downgrade(self, meta, m, lower, repairing):
        """The question to ask first when this is not simply a newer version, or None."""
        new, cur = parse_version(meta.get("version", "")), parse_version(m.get("version", ""))
        if (
            new
            and new.prerelease
            and self.ctx.plugin_channel() != "prerelease"
            and not (repairing and new == cur)
        ):
            raise UpdateError("prerelease", NEEDS_CHANNEL, "verify")
        older = lower or bool(new and cur and new < cur)
        if not older and (new is None) == (cur is None):
            return None
        ask = CONFIRM if older else CONFIRM_UNKNOWN
        return {
            "confirm": ask % (meta.get("version") or "this version"),
            "downgrade": True,
            "version": meta.get("version", ""),
        }

    async def swap(self, job, m, dest, found, ident, down, reset, repairing):
        host, pid, sha = self.host, m["id"], ident["commit"]
        z, infos, base, meta = found
        same = parse_version(meta.get("version", "")) == parse_version(m.get("version", ""))
        d = host.plugin_dir(pid)
        src = read_text(d / ".source")
        where = ["unpack"]
        kept = KeptCopy(host, dest)

        def fill(stage):
            job.emit_sync("unpack", "running")
            host.unpack(z, infos, base)(stage)
            write_records(stage, src, sha, ident)
            if not (repairing and same):
                kept.release()
            job.emit_sync("unpack", "ok")
            where[0] = "swap"
            job.emit_sync("swap", "running")

        try:
            try:
                kept.set_aside()
                async with standing_still(host, pid):
                    await asyncio.to_thread(host.stage_swap, pid, fill, dest, True)
            except Exception as e:
                err = as_update_error(e, where[0])
                stayed = (host.manifest(d) or {}).get("version") == m.get("version")
                if stayed and "othing was changed" not in err.message:  # Some say so themselves.
                    err.message += UNCHANGED
                await job.emit(where[0], "fail", err.message)
                raise err
            await job.emit("swap", "ok")
            try:
                # Whoever wants to begin without settings gets none from before either.
                async with contextlib.nullcontext() if reset else settings_along(host, pid):
                    await self.ctx.run(job, "reload", self.reload, pid, reset)
                if reset:
                    settings_reset(host, pid)
            except UpdateError as err:
                back = False
                try:
                    host.restore(dest)
                    await host.reload(pid)
                    back = True
                except Exception as e:
                    host.log("restore after failed reload:", e)
                if err.code == "start_failed":
                    err.message = RESTORED if back else NOT_RESTORED
                raise
        finally:
            kept.settle()
        self.record.mark(pid, sha[:7])
        version = (host.manifest(d) or {}).get("version", "")
        return {"ok": pid, "version": version, **({"kept_previous": True} if down else {})}

    async def reload(self, pid, reset):
        c = self.host.HOME / ".config" / "framey" / "plugins" / pid
        if reset and c.is_symlink():
            raise UpdateError(
                "bad_link", "This plugin's settings folder is a link, so Framey did not delete it."
            )
        await self.host.reload(pid)
        # It must start without its old settings, because they may be what broke it. They are
        # deleted only once it has started. A start after a power cut finishes or undoes this, see
        # fy_unfinished_install.
        aside, gone = c.with_name(".reset-" + pid), c.with_name(".drop-" + pid)
        waiting = reset and c.exists()
        if waiting:
            shutil.rmtree(aside, ignore_errors=True)
            try:
                c.rename(aside)
            except OSError as e:
                raise UpdateError("reset_failed", NOT_RESET, detail=e) from None
        check = getattr(self.host, "backend_check", None)
        bad = await check(pid) if check else ""
        if waiting and not bad:
            try:
                shutil.rmtree(gone, ignore_errors=True)
                aside.rename(gone)
                shutil.rmtree(gone, ignore_errors=True)
                if gone.exists():
                    gone.rename(aside)
            except OSError as e:
                self.host.log("the old settings could not be deleted:", e)
        if waiting and aside.exists():
            shutil.rmtree(c, ignore_errors=True)
            aside.rename(c)
            if not bad:
                raise UpdateError("reset_failed", NOT_RESET)
        if bad:
            raise UpdateError("start_failed", NOT_RESTORED, detail=bad)
