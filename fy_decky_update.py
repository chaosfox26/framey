"""Moves an installed Decky runtime to a newer release, or back to the one before.

fy_decky_manager owns the files, the saved state and the lock; fy_decky_runtime hands it
to run(). Without this file Decky support still works; it only cannot be updated.
"""

import contextlib

import fy_decky_rules as rules
import fy_decky_runtime
import fy_pkg


class UpdateError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


async def run(state, action):
    """Returns the runtime's status. A failure is in its error, not in the saved state."""
    ticket = state.data["generation"]
    news = {}
    async with state.installing:
        try:
            state.check(ticket)
            if not state.present():
                raise UpdateError("runtime_missing", "Decky support is not installed.")
            if action == "back":
                await fy_decky_runtime.settled(_apply(state, ticket, _back))
            else:
                await _forward(state, ticket, news, install=action == "install")
        except Exception as error:
            return dict(state.snapshot(), error=state.detail(error), **news)
        return dict(state.snapshot(), **news)


async def _apply(state, ticket, change, *arg):
    """The part that must not be interrupted. Downloads happen before it, without the lock."""
    async with state.lock:
        state.check(ticket)
        await change(state, *arg)


async def _forward(state, ticket, news, *, install):
    release, record = await state.latest()
    state.check(ticket)
    latest = fy_pkg.parse_version(record["version"])
    rules.need(latest is not None, "release_version")
    installed = fy_pkg.parse_version(state.data["installed"]["version"])
    newer = installed is None or latest > installed
    news.update(latest_version=record["version"], update_available=newer)
    if newer and install:
        # The installed runtime keeps running until the new one is downloaded and verified.
        await state.obtain(release, record, ticket)
        try:
            await fy_decky_runtime.settled(_apply(state, ticket, _switch, record))
        finally:
            _tidy(state)
        news["update_available"] = False


async def _back(state):
    record = state.data["previous"]
    if record is None or not state.usable(record):
        raise UpdateError(
            "no_previous", "There is no earlier version of Decky support to go back to."
        )
    await _switch(state, record)


async def _switch(state, record):
    """Run record in place of the installed runtime. If it will not start, put the old one back."""
    before = state.data["installed"], state.data["previous"]
    wanted = state.data["enabled"]
    if wanted:
        ticket = state.data["generation"]
        # Before the fence, while plugins inside Steam can still save.
        if rooms := state.host().use("fy_rooms"):
            await rooms.leave(state.host(), only=rooms.DECKY)
        state.check(ticket)  # Perhaps it was switched off meanwhile.
        state.phase = "enabling"
        try:
            try:
                state.fence(persist_off=False)
            finally:
                await state.close_owner()
        except Exception as error:
            state.phase, state.error = "error", state.detail(error)
            raise
    state.data["installed"], state.data["previous"] = record, before[0]
    state.error = None
    if not wanted:
        state.save()
        return
    generation = state.data["generation"]
    try:
        await state.activate(record, generation)
    except Exception:
        await state.abandon()
        state.data["installed"], state.data["previous"] = before
        if state.data["generation"] != generation:
            state.save()  # Switched off meanwhile: stay off, with the version that worked.
            state.check(generation)
        await _restart(state)
        raise


async def _restart(state):
    try:
        state.fence(persist_off=False)
        state.error = None
        await state.activate(state.data["installed"], state.data["generation"])
    except Exception as error:
        await state.abandon()
        state.phase, state.error = "error", state.detail(error)


def _tidy(state):
    """Keep the installed and the previous revision; the next update retries a failed removal."""
    kept = {state.revision(r) for r in (state.data["installed"], state.data["previous"]) if r}
    with contextlib.suppress(OSError, ValueError):
        for path in (state.base / "versions").iterdir():
            if path not in kept:
                state.erase(path)
