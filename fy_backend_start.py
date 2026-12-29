"""Brings one backend up: migrate its settings when the version changed, then run startup.

Before an update touches the settings a copy is made, and `fails` in the plugin's saved state goes
up. It goes back to 0 when the update has worked. So a copy found with `fails` above 0 means the
update never finished, even if Framey itself was ended, and the next start puts the copy back first.
"""

import asyncio
import inspect
import sys

import fy_store
from fy_backend_rules import BackendError

HOOK_GRACE = 0.5


async def _aw(value):
    return await value if inspect.isawaitable(value) else value


class Start:
    """One attempt. `ask(message, timeout)` talks to the worker; `undo` puts the settings back."""

    def __init__(self, host, pid, folder, meta, limits, dirs, ask):
        self.host, self.pid, self.folder, self.dirs = host, pid, folder, dirs
        self.meta, self.limits, self.ask = meta, limits, ask
        self.copied = False  # the plugin may have changed settings that `undo` would put back
        self.before = {}

    async def run(self):
        host, meta = self.host, self.meta
        try:
            rec = host.module_state(self.pid)
        except Exception:
            rec = None
        rec = rec if isinstance(rec, dict) else {}
        fails = rec.get("fails")
        fails = fails if isinstance(fails, int) else 0
        self.before = dict(rec, fails=0) if fails else rec
        await self._finish_earlier(fails)
        ver, data_v = meta.get("version"), meta.get("data_version")
        data_v = data_v if isinstance(data_v, int) else None
        due = bool(rec.get("ver")) and (rec.get("ver") != ver or rec.get("data_v") != data_v)
        base = self._message()
        if due:
            try:
                await _aw(host.snapshot_settings(self.pid))
            except Exception as e:
                raise BackendError("stage", "could not back up settings: %s" % e, stage="migrate")
            self.copied = True
            try:
                host.set_module_state(self.pid, dict(rec, fails=fails + 1))
            except Exception as e:
                raise BackendError("stage", "could not note the update: %s" % e, stage="migrate")
            versions = {
                "from_version": rec.get("ver"),
                "to_version": ver,
                "data_from": rec.get("data_v"),
                "data_to": data_v,
            }
            await self._hook(dict(base, op="migrate", **versions), "migrate")
        result = await self._hook(dict(base, op="startup"), "startup")
        if due or (ver and not rec.get("ver")):
            try:
                host.set_module_state(
                    self.pid, dict(rec, ver=ver, data_v=data_v, ok_at=int(host.now()), fails=0)
                )
            except Exception as e:
                host.log("[%s] could not save module state: %s" % (self.pid, e))
        if due:
            self.copied = False
            await self._drop_copy()
        return result

    async def _finish_earlier(self, fails):
        """Deal with a copy that an earlier start left behind."""
        try:
            if not fy_store.has_snapshot(self.dirs.config):
                return
            if not fails:
                fy_store.set_aside_snapshot(self.dirs.config)
                return
        except OSError as e:
            raise BackendError("stage", "could not check the settings: %s" % e, stage="migrate")
        self.copied = True
        if not await self.undo():
            raise BackendError(
                "stage", "could not put back the settings from before an update", stage="migrate"
            )

    async def undo(self):
        """Put the settings back after a failed start. Call it once the worker has ended.

        The copy goes only when the settings on disk are the same again.
        """
        restore = getattr(self.host, "restore_snapshot", None)
        if not self.copied or restore is None:
            return True
        try:
            await _aw(restore(self.pid))
            if not fy_store.settings_equal_snapshot(self.dirs.config):
                raise OSError("the restored settings are not the same as the copy")
            self.host.set_module_state(self.pid, self.before)
        except Exception as e:
            self.host.log("[%s] could not restore settings: %s" % (self.pid, e))
            return False
        self.copied = False
        await self._drop_copy()
        return True

    async def _drop_copy(self):
        """Remove a used settings copy, or a later failed update would restore it over newer settings."""
        drop = getattr(self.host, "drop_snapshot", None)
        if drop is None:
            return
        try:
            await _aw(drop(self.pid))
        except Exception as e:
            self.host.log("[%s] could not remove the old settings copy: %s" % (self.pid, e))

    async def _hook(self, message, stage):
        limit = self.limits["startup_timeout"]
        try:
            rep = await self.ask(message, limit + HOOK_GRACE)
        except asyncio.TimeoutError:
            raise BackendError(
                "timeout", "%s hook timed out after %g s" % (stage, limit), stage=stage
            )
        if not rep.get("ok"):
            e = rep.get("error") if isinstance(rep.get("error"), dict) else {}
            raise BackendError(
                str(e.get("code") or "stage"),
                e.get("message") or "%s failed" % stage,
                stage=e.get("stage") or stage,
                trace=e.get("trace"),
            )
        return rep.get("result") if isinstance(rep.get("result"), dict) else {}

    def _message(self):
        host = self.host
        message = {
            "plugin": self.pid,
            "file": str(self.folder / "backend.py"),
            "dirs": {k: str(v) if v is not None else None for k, v in self.dirs._asdict().items()},
            "meta": dict(self.meta),
            "runtime": {
                "framey": host.VERSION,
                "api": host.API_GENERATION,
                "platform": host.PLATFORM,
                "python": "%d.%d.%d" % sys.version_info[:3],
            },
            "limits": {
                key: self.limits[key]
                for key in ("startup_timeout", "timeout", "concurrency", "memory_mb", "top_mb")
                if key in self.limits
            },
        }
        runtime = getattr(host, "backend_runtime", None)
        descriptor = runtime(self.pid) if callable(runtime) else None
        if descriptor is not None:
            message["runtime"]["decky_runtime"] = descriptor
        return message
