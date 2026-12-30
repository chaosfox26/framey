import asyncio
import importlib

from fy_update_base import STAGES, Context, finish_transaction, is_pre, parse_version
from fy_update_check import LoaderVersions, Releases
from fy_update_record import Record
from fy_update_words import BROKEN_PART

__all__ = ("STAGES", "Updates", "is_pre", "parse_version")
_finish_transaction = finish_transaction


class Missing:
    def __init__(self, module):
        self.module = module

    def __getattr__(self, _):
        async def unavailable(*_args):
            return {
                "error": BROKEN_PART,
                "code": "unavailable",
                "detail": self.module + " unavailable",
            }

        return unavailable


def shared(host):
    if host.updates is None:
        host.updates = Updates(host)
        host.updates.after = host.push_badge
        host.updates.cycled = lambda: host.maint_spawn(True)
    return host.updates


class Updates:
    LATER = {
        "installer": ("fy_update_apply", "Installer", "releases record"),
        "batch": ("fy_update_batch", "Batch", "releases installer record"),
        "companions": ("fy_update_companion", "Companions", ""),
        "auto": ("fy_update_auto", "AutoCheck", "releases loader record"),
    }

    def __init__(self, host):
        self.host = host
        self.ctx = Context(host)
        self.record = Record(self.ctx)
        self.releases = Releases(self.ctx)
        self.loader = LoaderVersions(self.ctx, self.record)
        self._cycled = None
        table = {
            "ver_list": lambda a: self.versions(a.get("id"), a.get("page", 1)),
            "ver_install": lambda a: self.install_version(
                a.get("id"), a.get("tag"), a.get("confirm") is True
            ),
            "repair": lambda a: self.repair(
                a.get("id"), a.get("reset") is True, a.get("confirm") is True
            ),
            "notes": lambda a: self.notes(a.get("id"), a.get("tag")),
            "batch_plan": lambda a: self.batch_plan(a.get("ids")),
            "batch_apply": lambda a: self.batch_apply(a.get("ids"), a.get("keep") is True),
            "loader_check": lambda a: self.loader_check(),
            "badge": lambda a: self.badge(),
            "autocheck_status": lambda a: self.autocheck_status(),
            "companion_fetch": lambda a: self.companion_fetch(a.get("id"), a.get("name")),
        }
        self.METHODS = {k: self._entry(f) for k, f in table.items()}

    def __getattr__(self, name):
        if name not in self.LATER:
            raise AttributeError(name)
        module, kind, needs = self.LATER[name]
        part = self._part(module, kind, *(getattr(self, need) for need in needs.split()))
        if name == "auto":
            part.cycled = self._cycled
        setattr(self, name, part)
        return part

    def _part(self, module, name, *needs):
        try:
            return getattr(importlib.import_module(module), name)(self.ctx, *needs)
        except Exception as e:
            self.host.log(module, "unavailable:", e)
            return Missing(module)

    def _entry(self, run):
        async def call(host, arg):
            r = run(arg if isinstance(arg, dict) else {})
            return await r if asyncio.iscoroutine(r) else r

        return call

    @property
    def after(self):
        return self.record.after

    @after.setter
    def after(self, push):
        self.record.after = push

    @property
    def cycled(self):
        return self._cycled

    @cycled.setter
    def cycled(self, run):
        self._cycled = run
        if "auto" in self.__dict__:
            self.auto.cycled = run

    def _job(self, pid, names):
        return self.ctx.job(pid, names)

    async def versions(self, pid, page=1):
        return await self.releases.versions(pid, page)

    async def notes(self, pid, tag):
        return await self.releases.notes(pid, tag)

    async def update(self, pid):
        return await self.installer.update(pid)

    async def install_version(self, pid, tag, confirm=False):
        if pid == "_loader":
            return await self.loader.install(tag, confirm)
        return await self.installer.install_version(pid, tag, confirm)

    async def repair(self, pid, reset=False, confirm=False):
        return await self.installer.repair(pid, reset, confirm)

    async def batch_plan(self, ids=None):
        return await self.batch.plan(ids)

    async def batch_apply(self, ids, keep=False):
        return await self.batch.apply(ids, keep)

    async def companion_fetch(self, pid, name):
        return await self.companions.fetch(pid, name)

    async def loader_candidate(self, channel=None):
        return await self.loader.candidate(channel)

    def loader_allowed(self, candidate, confirm=False):
        return self.loader.allowed(candidate, confirm)

    async def loader_pick(self, confirm=False):
        return await self.loader.pick(confirm)

    async def loader_check(self):
        return await self.loader.check()

    def badge(self, state=None):
        return self.record.badge(state)

    async def record_checked(self, checked):
        await self.record.checked(checked)

    def autocheck_status(self):
        return self.auto.status()

    def arm_autocheck(self):
        if not isinstance(self.auto, Missing):
            self.auto.arm()

    def disarm(self):
        if "auto" in self.__dict__ and not isinstance(self.auto, Missing):
            self.auto.disarm()

    async def on_panel_open(self):
        await self.record.notify(self.host.settings())
        await self.auto.on_panel_open()
