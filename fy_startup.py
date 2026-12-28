"""Starts the optional parts one by one, so one that fails cannot stop the rest, and ends them."""

import asyncio


def start_optional(host):
    if host.pref("autocheck") is True and host.upd():
        host.upd().arm_autocheck()
    if host.dev_on() and host.use("fy_dev"):
        host.MODS["fy_dev"].get(host).resume()


def name_lost_files(host):
    """Most parts load at first use, so say now which are gone. The card then offers a repair."""
    paths = {name: host.ROOT / name for name in host.MANIFEST}
    lost = [name for name, p in paths.items() if not (p.is_file() and p.stat().st_size)]
    if lost:
        host.log("missing or empty files:", ", ".join(lost))
        words = "Files of Framey are missing: %s." % ", ".join(lost[:8])
        host.UNREPAIRED = host.UNREPAIRED or words


async def start_parts(host):
    for step in ("name_lost_files", "load_backends", "start_optional"):
        try:
            getattr(host, step)()
        except Exception as e:
            host.log("startup", step, "failed:", e)
    # Decky may take long. It loads the programs of its own plugins when it is ready.
    runtime = host.use("fy_decky_runtime")
    if runtime:
        try:
            await asyncio.wait_for(runtime.resume(host), 30)
        except Exception as e:
            host.log("startup decky runtime failed:", str(e) or type(e).__name__)
    controller = host.use("fy_panel")
    if controller:
        try:
            await controller.get(host).start()
        except Exception:
            host.log("separate panel startup unavailable; using Steam panel")


async def clear_pages(host):
    """Take Framey out of Steam's pages, without waiting for one that does not answer."""
    wipes = [
        asyncio.wait_for(send("Runtime.evaluate", expression=host.WIPES[name]), 2)
        for name, send in list(host.LIVE.items())
        if name in host.WIPES
    ]
    await asyncio.gather(*wipes, return_exceptions=True)


async def down(host):
    await clear_pages(host)
    targets = getattr(host, "targets", None)
    controller = getattr(host, "panel_controller", None)
    parts = {name: host.MODS.get(name) for name in ("fy_browser", "fy_steam", "fy_decky_runtime")}
    media, dev = host.MODS.get("fy_media"), host.MODS.get("fy_dev")
    if host.updates:
        host.updates.disarm()
    if dev:
        dev.shutdown(host)
    steps = [part.shutdown(host) for part in parts.values() if part]
    if controller:
        steps.append(controller.close())
    if targets:
        steps.append(targets.remove_all())
    if host.supervisor:
        steps.append(host.supervisor.shutdown(1.5))
    if media:
        steps.append(media.close())
    await asyncio.wait_for(asyncio.gather(*steps, return_exceptions=True), 6)
