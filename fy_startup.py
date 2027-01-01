"""Names the files Framey has lost, starts the optional parts one by one, and ends them."""

import asyncio
import contextlib
import time
from functools import partial

NEW = 600  # Seconds since .version was written.
SETTLED = 60  # Seconds after the start until anything about updates is loaded.

# Seconds after the start until files that plugins began to load and left are looked for.
TIDY = 300

PARTS = "Parts of Framey are missing or damaged: "


def look_for_updates(host):
    if host.pref("autocheck") is True and host.upd():
        host.upd().arm_autocheck()


def start_optional(host):
    if host.pref("autocheck") is True:
        # Starting stays quick: the parts that look for updates are loaded when this time is over.
        host.loop().call_later(SETTLED, partial(look_for_updates, host))
    if host.dev_on() and host.use("fy_dev"):
        host.MODS["fy_dev"].get(host).resume()
    if host.dev_on() and host.use("fy_inside"):
        host.spawn(host.MODS["fy_inside"].end(host, left_over=True))


async def clear_downloads(host):
    """Up to several GB can lie hidden when a plugin never goes on with a file. Only once, and beside everything else.
    The part for downloads is loaded only if there is such a file."""

    def there(folder):
        return any(folder.glob("*/.fy-part-*"))

    folder = host.dirs("any").data.parent
    part = host.use("fy_download") if await asyncio.to_thread(there, folder) else None
    if part:
        busy = {it.place.part.name for it in part.of(host).jobs.values() if not it.over}
        await asyncio.to_thread(part.clear_all, folder, busy)


def reads_whole(host, name):
    """Would this file of Framey load? It is read, not run, and may differ from the released one."""
    part = name.removesuffix(".py")
    try:
        source = (host.ROOT / name).read_bytes()
        found = compile(source, name, "exec", dont_inherit=True).co_names
    except (OSError, SyntaxError, ValueError):
        return False
    needed = {*host.REQUIRED.get(part, ()), *(n for n, owner in host.LENT.items() if owner == part)}
    return bool(source) and needed <= set(found)


def is_whole(host, name):
    """The same, without reading a part that Framey has already loaded or could not load."""
    part = name.removesuffix(".py")
    return host.MODS[part] is not None if part in host.MODS else reads_whole(host, name)


def lost_files(host):
    paths = {name: host.ROOT / name for name in host.MANIFEST}
    return [name for name, p in paths.items() if not (p.is_file() and p.stat().st_size)]


def words(lost):
    return PARTS + ", ".join(lost[:8]) + "." if lost else None


def name_lost_files(host):
    """Most parts load at first use, so say now which are gone. The card then offers a repair."""
    lost = lost_files(host)
    if lost:
        host.log("missing or empty files:", ", ".join(lost))
        host.UNREPAIRED = host.UNREPAIRED or words(lost)


async def name_damaged(host, names):
    """Put these files on the card, with those found before. Another reason that is there stays."""
    names = [name for name in names if ("damaged", name) not in host.NOTED]
    if not names:
        return
    host.log("damaged files:", ", ".join(names))
    host.NOTED.update(("damaged", name) for name in names)
    lost = lost_files(host)
    text = words([n for n in host.MANIFEST if n in lost or ("damaged", n) in host.NOTED])
    if (host.UNREPAIRED or PARTS).startswith(PARTS):
        host.UNREPAIRED = text
    if (host.CARD or PARTS).startswith(PARTS) and host.CARD != text:
        await host.show_card(text)


async def name_damaged_parts(host):
    """Name the parts that are there but cannot load, and the card's own file. Reading them all takes
    a while, so this comes once Framey's window has loaded, and only once."""
    if "parts read" in host.NOTED:
        return
    host.NOTED.add("parts read")
    bad = []
    for name in host.MANIFEST:
        if name.startswith("fy_") and name.endswith(".py"):
            await asyncio.sleep(0)  # One takes up to 40 ms, and a press must not wait for them all.
            if not is_whole(host, name):
                bad.append(name)
    card = host.use("fy_rescue")
    if card and not card.readable(host):
        bad.append(card.CARD)
    if bad:
        await name_damaged(host, bad)
    give_back(host)


def give_back(host):
    """Something large has ended, such as reading all of Framey's files."""
    part = host.use("fy_give_back")
    if part:
        part.give_back()


def flush_install(host):
    """The released Framey App restarts Framey without a flush, so a power cut could empty new files.

    Beside the start, and only soon after an install: a game waits for the same disk.
    """
    try:
        age = time.time() - (host.ROOT / ".version").stat().st_mtime
    except OSError:
        return
    if age < NEW:  # Below zero when the clock was wrong: better one flush too many.
        host.spawn(host.sync_disk())


async def start_decky(host):
    """Load Decky support, unless no Decky plugin is there: then it rests until somebody opens Decky's list."""
    runtime = host.use("fy_decky_runtime")
    if runtime:
        try:
            if any(map(host.decky_managed, host.manifests())):
                await asyncio.wait_for(runtime.resume(host), 30)
        except Exception as e:
            host.log("startup decky runtime failed:", str(e) or type(e).__name__)


async def wake_decky(host, metas):
    """Decky plugins that came only after the start, such as with a folder that could not be read then."""
    if not (host.STARTED and any(map(host.decky_managed, metas))):
        return
    runtime = host.use("fy_decky_runtime")
    if runtime and runtime.status(host).get("resting"):
        await start_decky(host)


async def start_parts(host):
    rooms = host.use("fy_rooms")
    if rooms:
        try:
            await rooms.startup(host)
        except Exception as e:
            host.log("startup rooms failed:", str(e) or type(e).__name__)
    for step in (
        "remove_went_back",
        "more_memory",
        "flush_install",
        "name_lost_files",
        "read_setup",
        "load_backends",
        "start_optional",
    ):
        try:
            getattr(host, step)()
        except Exception as e:
            host.log("startup", step, "failed:", e)
    admin = host.use("fy_admin")
    if admin:
        host.spawn(admin.settle_at_start(host))
    if early := host.use("fy_early"):
        early.want(host)
    if rooms:  # Those made for Framey. Decky's follow when Decky is ready.
        try:
            await rooms.follow(host, only=rooms.FRAMEY)
        except Exception as e:
            host.log("startup rooms failed:", str(e) or type(e).__name__)
    # Decky may take long. It loads the programs of its own plugins when it is ready.
    await start_decky(host)
    controller = host.use("fy_panel")
    if controller:
        try:
            await controller.get(host).start()
        except Exception:
            host.log("separate panel startup unavailable; using Steam panel")
    rights = host.use("fy_admin_window")
    if rights:
        host.spawn(rights.go_on(host))
    asyncio.get_running_loop().call_later(TIDY, lambda: host.spawn(clear_downloads(host)))
    host.STARTED = True


async def clear_pages(host):
    """Take Framey out of Steam's pages, without waiting for one that does not answer."""
    wipes = [
        asyncio.wait_for(send("Runtime.evaluate", expression=host.WIPES[name]), 2)
        for name, send in list(host.LIVE.items())
        if name in host.WIPES
    ]
    await asyncio.gather(*wipes, return_exceptions=True)


async def down(host):
    minute = host.MODS.get("fy_first_minute")
    if minute:
        minute.ended(host)
    await clear_pages(host)
    targets = getattr(host, "targets", None)
    controller = getattr(host, "panel_controller", None)
    parts = {
        name: host.MODS.get(name)
        for name in (
            "fy_browser",
            "fy_steam",
            "fy_steam_news",
            "fy_rooms",
            "fy_decky_runtime",
            "fy_headset",
        )
    }
    media, dev = host.MODS.get("fy_media"), host.MODS.get("fy_dev")
    inside = host.MODS.get("fy_inside")
    if inspector := host.MODS.get("fy_inspector"):
        inspector.end(host)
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
    if inside:
        steps.append(inside.end(host))
    if early := host.MODS.get("fy_early"):
        early.shutdown(host)
    try:
        await asyncio.wait_for(asyncio.gather(*steps, return_exceptions=True), 6)
    finally:
        if guest := host.MODS.get("fy_guest"):
            with contextlib.suppress(Exception):  # Never in the way of ending.
                guest.ended(host)  # After its program, which could still write something.
