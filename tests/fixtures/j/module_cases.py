"""Shared by tests that start or update a whole Framey, some with one file missing or broken.

Each case runs in a process of its own. "Helps the person" means: the button in Steam's bar
answers a press, the plugins are listed and their programs run. Where one of these does not work,
the repair card must be there instead. A line in the log is not enough, because the person never
sees it.
"""

import asyncio
import json
import os
import pathlib
import re
import signal
import traceback
import unittest

import guard
import jharness as H
from shares import share

STEAM = "https://steamloopback.host/routes/?vrOverlayKey=valve.steam.gamepadui."
NEW = "b" * 40  # the commit of a made-up version 9.0.0
PROGRAM = "def call(method, arg):\n    return 'hello'\n"
# What a press may lead to: the button is busy or speaks, or Framey opens inside Steam.
ANSWER = re.compile(r"FYBar\.(busy|say|set)\(|Framey\._panel\(true\)")
PATIENCE = 20
# Seconds. Framey looks through its own parts once, right after its window has loaded.
CARD_WITHIN = 5


def files(suffix=""):
    """What the loader ships, except the loader itself and its licence."""
    names = [f.relative_to(H.REPO).as_posix() for f in H.repo_files()]
    return [n for n in names if n.endswith(suffix) and n not in ("framey.py", "LICENSE")]


def give_steam(fy):
    """Stand in for Steam's two pages. Framey finds and connects to them by itself."""
    pages = {name: H.Page() for name in ("main", "bar")}
    for page in pages.values():
        page.fy = fy

    async def tabs():
        return [{"url": STEAM + n, "webSocketDebuggerUrl": "ws://made-up/" + n} for n in pages]

    async def connect(cls, url):
        return pages[url.rsplit("/", 1)[1]]

    fy.tabs = tabs
    fy.WS.open = classmethod(connect)
    return pages


async def press(pages):
    """Press Framey's button. Return whether anything the person can see came of it."""
    before = {name: len(page.exprs()) for name, page in pages.items()}
    pages["bar"].bind(id=0, plugin="_core", method="toggle", arg={"anchor_x": 0.5}, t=None)

    def answered():
        return any(
            ANSWER.search(script)
            for name, page in pages.items()
            for script in page.exprs()[before[name] :]
        )

    return await H.settle(answered, 3)


async def try_everything(loader, pages):
    """Use Framey as a person does. Return what does not work, each with the reason."""
    fy, wrong = loader.fy, []
    if not await H.settle(lambda: {"main", "bar"} <= set(fy.LIVE), PATIENCE):
        return ["Framey did not connect to Steam's pages"]
    if not await press(pages):
        wrong.append("a press of the button is not answered")
    try:
        listed = await loader.core("list")
        if [plugin["id"] for plugin in listed] != ["a"]:
            wrong.append("the plugin is not listed: %s" % listed)
    except Exception as e:
        wrong.append("the plugins cannot be listed: %s" % e)
    try:
        if await asyncio.wait_for(fy.backend("a", "greet", None), PATIENCE) != "hello":
            wrong.append("the plugin's program gives a wrong answer")
    except Exception as e:
        wrong.append("the plugin's program does not run: %s" % (e or type(e).__name__))
    return wrong


def in_a_new_process(work):
    """Run work() in a copy of this process, so modules loaded by one case never reach another."""
    receive, send = os.pipe()
    child = os.fork()
    if not child:
        try:
            answer = work()
        except BaseException:
            answer = traceback.format_exc()
        os.write(send, json.dumps(answer)[:60000].encode())
        os._exit(0)
    os.close(send)
    with open(receive, "rb") as answer:
        text = answer.read()
    os.waitpid(child, 0)
    return json.loads(text) if text else "the process died"


def offer_update(loader, archive):
    release = {"tag_name": "v9.0.0", "draft": False, "prerelease": False, "body": "", "assets": []}
    loader.net.json("chaosfox26/framey/releases/latest", release)
    loader.net.commit("chaosfox26", "framey", "v9.0.0", NEW)
    loader.net.archive("chaosfox26", "framey", NEW, archive)


async def live_through(name, text):
    """Damage one file, then start, use and stop Framey. Return what went wrong, or None."""

    def damage(loader):
        path = loader.root / name
        path.unlink() if text is None else path.write_text(text)

    loader = H.Loader(prepare=damage)
    loader.plugin("a", backend=PROGRAM)
    fy = loader.fy
    card = asyncio.Event()

    async def show_rescue(host, names):
        card.set()
        await asyncio.Event().wait()

    essential = pathlib.PurePath(name).stem in fy.ESSENTIAL and name.endswith(".py")
    if essential:
        fy.use("fy_rescue").run = show_rescue
    else:
        pages = give_steam(fy)
    running = asyncio.create_task(fy.main())
    try:
        if essential:
            await asyncio.wait_for(card.wait(), PATIENCE)
            wrong = []
        else:
            wrong = await try_everything(loader, pages)
        if wrong and not await H.settle(lambda: fy.CARD, CARD_WITHIN):
            return "no repair card, although " + "; ".join(wrong)
        if running.done():
            return "Framey ended by itself: %r" % running.exception()
        os.kill(os.getpid(), signal.SIGTERM)
        await asyncio.wait_for(running, PATIENCE)
        return guard.take() or None
    finally:
        running.cancel()
        await loader.close()


def problem_with(name, text):
    """What goes wrong when this file holds `text`, or is missing (None)? None: nothing."""
    return in_a_new_process(lambda: asyncio.run(live_through(name, text)))


# Every file is missing once. A Python file is also there once and does not load. The window's
# scripts are loaded damaged in tests/js/module-failures.test.js.
DAMAGE = [(name, None) for name in files()] + [(name, "def broken(:\n") for name in files(".py")]


class DamageCase(unittest.TestCase):
    def one(self, name, text):
        self.assertIsNone(problem_with(name, text))

    def share_of(self, file):
        for name, text in share(file, DAMAGE):
            with self.subTest(file=name, kind="broken" if text else "missing"):
                self.one(name, text)
