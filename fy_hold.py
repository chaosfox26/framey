"""A plugin that stays on its version, because the person froze it or went back to it on purpose.

Front door: frozen says whether updates leave it alone, hold and let_go change that, put_back undoes either, and
choosing is around a change that the person asked for by choosing that very version: there the freeze does not count.
updating is around one to the newest version where the plugin came from, and updates says whether that is so now.
with_newest says which version of a list takes updates.
fy_state owns what is saved.
"""

import contextlib
import contextvars

import fy_state

# What the person chose right now. A task that does not come from that press never sees it.
_choice = contextvars.ContextVar("framey_choice", default=None)
_update = contextvars.ContextVar("framey_update", default=None)


class Choice:
    def __init__(self, pid):
        self.pid = pid
        self.rights = (
            True  # Whether its administrator right comes along. See fy_catalog_install.fetch_along.
        )


@contextlib.contextmanager
def choosing(pid):
    token = _choice.set(Choice(pid))
    try:
        yield
    finally:
        _choice.reset(token)


def chosen(pid):
    """The choice that is being carried out for this plugin, or None."""
    now = _choice.get()
    return now if now and now.pid == pid else None


@contextlib.contextmanager
def updating(pid):
    token = _update.set(pid)
    try:
        yield
    finally:
        _update.reset(token)


def updates(pid):
    """Whether the version that comes is surely the newest one, whatever its number says. Whoever forgets to say so
    gets a folder of settings too many, and loses none."""
    return _update.get() == pid and not chosen(pid)


def _frozen(settings):
    modules = settings.get("modules") if isinstance(settings, dict) else None
    found = modules.get("frozen") if isinstance(modules, dict) else None
    return found if isinstance(found, dict) else {}


def held(host, pid):
    """What is saved about it: {"at", "version"}, or None."""
    return _frozen(host.settings() if hasattr(host, "settings") else {}).get(pid)


def frozen(host, pid):
    return not chosen(pid) and held(host, pid) is not None


def with_newest(rows):
    """Mark the newest version that fits here. Whoever chooses that one gets updates; an older one stays."""
    first = next((x for x in rows if x["fits"] or x.get("current")), rows[0] if rows else None)
    return [{**x, "newest": x is first} for x in rows]


def put_back(host, pid, entry):
    """Save what held() gave before."""
    state = fy_state.load(host.CONF)
    if state["modules"]["frozen"].get(pid) == entry:
        return
    fy_state.set_frozen(state, pid, False)
    if entry is not None:
        fy_state.set_frozen(state, pid, True, entry.get("version", ""), entry.get("at"))
    fy_state.save(host.CONF, state)


def hold(host, pid, version):
    put_back(host, pid, {"at": int(host.now()), "version": version})


def let_go(host, pid):
    put_back(host, pid, None)
