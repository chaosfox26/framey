"""The two switches a person may turn in the window: developer mode, and starting without plugins.

Each is a file in ~/.config/framey, which people may also make by hand. What somebody wrote in
such a file is never lost: turned off, the file is only put aside as NAME.off.
"""

NOT_SAVED = "This could not be saved. The folder ~/.config/framey may be full or not yours."
TWO = "Both {0} and {0}.off in ~/.config/framey have something in them. Keep one of the two."


class TwoFiles(Exception):
    pass


def _written(path):
    return path.is_file() and path.stat().st_size > 0


def _turn(host, name, on):
    """Make it so, and say whether that changed anything."""
    file = host.CONF.parent / name
    aside = file.with_name(name + ".off")
    if file.is_file() == on:
        return False
    if on:
        file.parent.mkdir(parents=True, exist_ok=True)
        if aside.is_file():
            aside.rename(file)
        else:
            file.touch(exist_ok=False)
    elif not _written(file):
        file.unlink()
    elif _written(aside):
        raise TwoFiles(name)
    else:
        file.replace(aside)
    return True


def switch(host, name, on):
    """Turn "developer" or "safe" on or off: whether that changed anything, and the reply for the window.

    For Framey's own modules too. It never raises, and it does not restart Framey: "safe" counts
    from the next start, so whoever calls this sees to that."""
    if type(on) is not bool:
        return False, {"error": "Say on or off", "code": "bad_value"}
    try:
        return _turn(host, name, on), {"ok": True, "on": on}
    except TwoFiles:
        return False, {"error": TWO.format(name), "code": "two_files"}
    except OSError as e:
        host.log(name, "could not be switched:", e)
        return False, {"error": NOT_SAVED, "code": "not_saved"}


async def dev_mode(host, on):
    changed, reply = switch(host, "developer", on)
    if changed:
        if on and host.use("fy_dev"):
            host.MODS["fy_dev"].get(host).resume()
        if getattr(host, "targets", None):
            await host.targets.let_go()  # While Framey still holds on to those pages.
        await host.resync()
    return reply


async def start_plain(host, on):
    """Plugins are loaded, or not, when Framey starts. So a change starts Framey again."""
    changed, reply = switch(host, "safe", on)
    if not changed:
        return reply
    reopen = host.use("fy_reopen")
    if (
        reopen
    ):  # Also from the card over a window that did not open: whoever pressed there wants Framey.
        await reopen.wish(host, reopen.own_page(host))
    return {**reply, "restart": True}


METHODS = {"dev_mode": dev_mode, "start_plain": start_plain}
