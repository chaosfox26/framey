"""A plugin asks the person for a file or a folder, and Framey's window lets them look for it.

    files_choose    the plugin asks, and waits here until the person has picked something or left
    choose_look     the window: what is in this folder, and which places are one press away
    choose_take     the person pressed. This press is the permission
    choose_leave    they left without picking anything, or the question could not be shown

Only Framey's own window can ask the last three: see SCOPED in fy_access. What may be picked is decided by
fy_reach.py, and fy_picked.py remembers it. A Decky plugin gets whole paths, as on Decky, and nothing is remembered,
because its own Python opens them by itself.

A plugin that runs inside Steam may ask while its page is not in Framey's window, or while there is no window. Then the
window comes up in front with the question, and is gone again afterwards:
- after a press in one of Steam's windows, also over a game;
- without a press only while Steam itself is in front, and only once, until the person has pressed or picked something.
"""

import asyncio
import dataclasses
import os
import re
from pathlib import Path

import fy_picked
import fy_reach

PATIENCE = 590.0  # Seconds for one question. The page waits ten minutes: LONG in inject.js.
QUIET = 1.0  # Seconds after a no in which the same plugin gets another no, so that the person can leave.
BRING = 8.0  # Seconds for the window to come up. A plugin inside Steam hears then that it could not be shown,
APPEAR = 4.0  # and as many more for the page of the question.
LOOK = 1.0  # So often a question that waits looks whether its window is still there.
LINGER = 0.3  # The window waits this long for a second question of the same plugin before it goes.
TYPES = 64
DECK = "deck"  # The Steam Deck's person. Many Decky plugins have the path of that home written into them.
SAID = {
    "not_shown": "Ask while your page is on the screen, in Framey's own window",
    "missing": "The part of Framey that chooses files is missing",
    "bad_request": "That question is not one Framey knows",
    "busy": "Another plugin is asking for a file just now",
    "late": "This question is out of date. Ask again",
    "replaced": "The plugin asked something else meanwhile",
}


def error(code):
    return {"error": SAID.get(code) or fy_picked.SAID[code], "code": code}


@dataclasses.dataclass
class Question:
    pid: str
    decky: bool
    folder: bool
    several: bool
    change: bool
    ends: tuple
    start: str
    answer: asyncio.Future
    free: bool = False  # It came over something else, and nobody had pressed.
    seen: bool = False  # Its page has asked for the first folder.
    window: object = None


def _text(value, most):
    return " ".join(value.split())[:most] if isinstance(value, str) and value.isprintable() else ""


def _ends(types):
    """File types as endings: "png" and ".PNG" are ".png"."""
    types = types if isinstance(types, (list, tuple)) else ()
    found = (x.strip().lstrip(".").casefold() for x in types if isinstance(x, str))
    return tuple("." + x for x in dict.fromkeys(found) if 0 < len(x) <= 40 and "/" not in x)[:TYPES]


def _questions(host):
    if getattr(host, "file_questions", None) is None:
        host.file_questions, host.file_noes = {}, {}
        host.file_unasked = set()  # Who came up without a press, and nobody has pressed since.
        host.file_window = False  # Is the window there only for a question?
        host.file_coming = None  # The window on its way. A second press waits for the same one.
    return host.file_questions


async def _still_no(host, pid):
    """A plugin that asks again at each no would cover the tabs and Close for ever. So the person has a moment, and
    whoever asks without a pause makes that moment longer. Somebody who presses its button again takes longer than that."""
    if host.mono() - host.file_noes.get(pid, -QUIET) >= QUIET:
        return False
    await asyncio.sleep(QUIET / 5)  # Or it would ask thousands of times.
    host.file_noes[pid] = host.mono()
    return True


# ---------- over Steam ----------


def _there(host):
    return bool(host.PANEL and host.ui_sender())


async def _may_come(host, pid, pressed):
    """May this question come over whatever is in front?"""
    rooms = host.MODS.get("fy_rooms")
    if not rooms or pid not in rooms.hearing(host) or not host.enabled(pid):
        return False
    if pressed:
        host.file_unasked.discard(pid)
        return True
    if pid in host.file_unasked:
        return False
    return (await host.use("fy_panel").get(host).target()).get("ok") is True


async def _bring(host, question):
    """The window is up, or it stays as it was. The strip of tiles has no room for the page."""
    panel = host.use("fy_panel").get(host)
    strip = panel.status()["mode"] == "compact"
    if not host.PANEL or strip:
        host.file_window = True
        if question.free:
            host.file_unasked.add(question.pid)
        if not host.PANEL:
            await panel.toggle_launcher(whole=True)
        else:
            await panel.launch("#home")
            if panel.status()["pending"]:
                await panel.apply_pending()
    return _there(host) and panel.status()["visible"]


async def _brought(host, question):
    """The same within a few seconds. A window that comes later goes away again."""
    if host.file_coming is None or host.file_coming.done():
        host.file_coming = asyncio.ensure_future(_bring(host, question))
    coming = host.file_coming
    await asyncio.wait({coming}, timeout=BRING)
    if coming.done():
        return not coming.exception() and coming.result()

    def late(it):
        host.file_window = it.exception() is None
        host.spawn(_put_away(host))

    coming.add_done_callback(late)
    return False


async def _put_away(host):
    """The person is back where they were."""
    await asyncio.sleep(LINGER)
    if host.file_window and not host.file_questions:
        host.file_window = False
        if host.PANEL:
            await host.ui_panel_route(None)
            await host.panel(False)


async def _answered(host, question, aside):
    """What the person did, or why nobody can do anything any more."""
    since = host.mono()
    while not question.answer.done():
        await asyncio.wait({question.answer}, timeout=LOOK)
        waited = host.mono() - since
        if question.answer.done():
            break
        if not _there(host) or host.ui_sender() is not question.window:
            return error("not_shown")
        if not host.enabled(question.pid):
            return error("not_shown")
        if aside and not question.seen and waited > APPEAR:
            return error("not_shown")
        if waited > PATIENCE:
            return {"picked": None}
    return question.answer.result()


def drawn_anew(host):
    """The window starts from the beginning, and the pages with the questions are gone from it."""
    for question in _questions(host).values():
        if question.window is not None:
            _answer(question, error("not_shown"))


# ---------- the question ----------


def _another_waits(host, pid):
    """Does another plugin's question stand in the window, or is one on its way? One whose window is gone holds nobody up."""
    return any(
        one.pid != pid and not one.answer.done() and one.window in (None, host.ui_sender())
        for one in _questions(host).values()
    )


async def choose(host, arg):
    a = arg if isinstance(arg, dict) else {}
    pid = a["pid"]
    meta = host.manifest(host.plugin_dir(pid))
    waiting = _questions(host)
    inside = a.get("inside") is True
    if not meta or not (inside or _there(host)):
        return error("not_shown")
    if await _still_no(host, pid):
        return {"picked": None}
    pressed = a.get("pressed") is True
    aside = inside and await _may_come(host, pid, pressed)
    if not aside and not _there(host):
        return error("not_shown")
    if _another_waits(host, pid):
        return error("busy")
    folder, decky = a.get("folder") is True, host.decky_managed(meta)
    question = Question(
        pid=pid,
        decky=decky,
        folder=folder,
        several=a.get("several") is True and not folder and not decky,
        change=a.get("write") is True and not decky,
        ends=() if folder else _ends(a.get("types")),
        start=a["start"] if isinstance(a.get("start"), str) else "",
        answer=asyncio.get_running_loop().create_future(),
        free=aside and not pressed,
    )
    ticket = os.urandom(16).hex()
    for one in [one for one in waiting.values() if one.pid == pid]:
        _answer(one, error("replaced"))
    waiting[ticket] = question
    pattern = a.get("pattern")
    try:
        if aside and not await _brought(host, question):
            return error("not_shown")
        if question.answer.done():  # The person pressed again meanwhile.
            return question.answer.result()
        question.window = host.ui_sender()
        await host.notify_page(
            "_core",
            "files",
            {
                "ticket": ticket,
                "id": pid,
                "plugin": _text(meta.get("name"), 60) or pid,
                "title": _text(a.get("title"), 60),
                "folder": folder,
                "several": question.several,
                "write": question.change,
                "decky": decky,
                "types": [end[1:] for end in question.ends],
                "only": a.get("only") is True,  # No switch for files of every kind.
                "hidden": a.get("hidden") is True,
                "again": a.get("again")
                is True,  # What was picked just now did not suit the plugin.
                "aside": aside,  # Its page need not be on the screen.
                "pattern": pattern if _is_pattern(pattern) else None,
            },
        )
        return await _answered(host, question, aside)
    finally:
        waiting.pop(ticket, None)
        if host.file_window:
            host.spawn(_put_away(host))


def _is_pattern(x):
    return (
        isinstance(x, list)
        and len(x) == 2
        and all(isinstance(part, str) for part in x)
        and len(x[0]) <= 1000
        and re.fullmatch("[a-z]{0,8}", x[1]) is not None
    )


def _answer(question, value):
    if not question.answer.done():
        question.answer.set_result(value)


def asked(function):
    """For the window: finds the question, and gives every refusal as a code that the window has words for."""

    async def run(host, arg):
        a = arg if isinstance(arg, dict) else {}
        question = (
            _questions(host).get(a.get("ticket")) if isinstance(a.get("ticket"), str) else None
        )
        if question is None or question.answer.done() or not host.enabled(question.pid):
            return error("late")
        try:
            return await function(host, question, a)
        except fy_reach.Unreachable as e:
            return {"error": "That folder cannot be shown", "code": e.code}
        except fy_picked.FileError as e:
            return {"error": e.message, "code": e.code}

    return run


# ---------- looking ----------


is_drive = os.path.ismount  # A drive that was pulled out can leave its empty folder behind.


def _drives(reach):
    """What is plugged in: a memory card, a USB drive."""
    mine = os.path.join(reach.drives, os.path.basename(reach.home))
    found = []
    for folder in (mine, reach.drives):
        try:
            with os.scandir(folder) as entries:
                found += [e.path for e in entries if not e.is_symlink() and is_drive(e.path)]
        except OSError:
            continue
    return mine, sorted(x for x in found if x != mine and os.access(x, os.R_OK | os.X_OK))


def _games(reach):
    """Where Steam keeps its games, or None. The way there leads through hidden folders."""
    for steam in fy_reach.STEAMS:
        games = os.path.realpath(os.path.join(reach.home, steam, "steamapps/common"))
        if os.path.isdir(games) and not reach.closed(games):
            return games
    return None


def places(host, reach):
    """[{id, at, name}]. The name is for a single drive, which has one of its own."""
    found = [{"id": "home", "at": reach.home}]
    files = host.use("fy_file_install")
    downloads = files.places(host).get("downloads") if files else Path(reach.home, "Downloads")
    if downloads and downloads.is_dir():
        found.append({"id": "downloads", "at": os.path.realpath(downloads)})
    games = _games(reach)
    if games:
        found.append({"id": "games", "at": games})
    mine, drives = _drives(reach)
    if len(drives) == 1:
        found.append({"id": "drive", "at": drives[0], "name": os.path.basename(drives[0])})
    elif drives:
        found.append({"id": "drives", "at": mine if os.path.isdir(mine) else reach.drives})
    last = fy_picked.of(host).last
    if (
        last
        and last not in [x["at"] for x in found]
        and not reach.closed(last)
        and os.path.isdir(last)
    ):
        found.append({"id": "last", "at": os.path.realpath(last)})
    return found


def _reach(host, question):
    """A Decky plugin begins in its own folders and takes files from there, as on Decky. One made for Framey has its own
    as the roots data and config."""
    dirs = host.dirs(question.pid) if question.decky else None
    return fy_reach.of(host, (dirs.data, dirs.config) if dirs else ())


def _wanted(host, question, reach):
    """(folder, the one that was asked for and is not there or ""). A plugin made for Framey names one of its own picks."""
    start, deck = question.start, str(Path(host.HOME).with_name(DECK))
    if start and not question.decky:
        try:
            start = fy_picked.of(host).pick(question.pid, start).folder
        except fy_picked.FileError:
            start = ""
    elif start == "~" or start.startswith("~/"):
        start = reach.home + start[1:]
    elif fy_reach.under(start, deck) and not os.path.lexists(deck):
        start = reach.home + start[len(deck) :]
    if start and "\0" not in start and os.path.isabs(start):
        real = os.path.realpath(start)
        near = reach.nearest(os.path.dirname(real) if os.path.isfile(real) else real)
        gone = near != real and not os.path.isfile(real)
        return near, os.path.basename(real) if gone else ""
    known = {x["id"]: x["at"] for x in places(host, reach)}
    return reach.nearest(known.get("last") or known.get("downloads") or reach.home), ""


def _look(host, question, a):
    reach, missing = _reach(host, question), ""
    at = a.get("at")
    if at is None:
        at, missing = _wanted(host, question, reach)
    elif not isinstance(at, str) or not os.path.isabs(at) or "\0" in at:
        raise fy_reach.Unreachable("gone")
    at = os.path.realpath(at)
    find = a.get("find") if isinstance(a.get("find"), str) else ""
    every = a.get("every") is True
    seen = reach.look(
        at,
        hidden=a.get("hidden") is True,
        dirs_only=question.folder,
        ends=() if every else question.ends,
        find=find,
    )
    refusal = reach.refusal(at, question.change)
    # A file in a wide folder can be chosen. A Decky plugin gets a path, and no permission that could be too wide.
    wide = refusal in ("too_wide", "home_to_change")
    if wide and not question.folder or question.decky and refusal != "private":
        refusal = None
    if question.folder and question.change and not refusal and not os.access(at, os.W_OK):
        refusal = "not_to_change"
    return {
        **seen,
        "at": at,
        "name": os.path.basename(at) or "/",
        "up": None if at == "/" else reach.nearest(os.path.dirname(at)),
        "home": reach.home,
        "places": places(host, reach),
        "missing": missing,
        "system": reach.system(at),
        "refusal": refusal,
    }


@asked
async def look(host, question, a):
    question.seen = True
    if question.free and a.get("aside") is True:
        host.file_unasked.add(question.pid)
    return await asyncio.to_thread(_look, host, question, a)


# ---------- the answer ----------


def _taken(host, question, a):
    """The folder and the names in it as they are on the disk now: {folder: [names]}, or {folder: None}."""
    reach, at, names = _reach(host, question), a.get("at"), a.get("names")
    if not isinstance(at, str) or not os.path.isabs(at) or "\0" in at:
        raise fy_picked.refuse("bad_path")
    if question.folder:
        chosen = {os.path.realpath(at): None}
    else:
        most = fy_picked.NAMES if question.several else 1
        if not isinstance(names, list) or not 0 < len(names) <= most:
            raise fy_picked.refuse("bad_path")
        chosen = {}
        for name in names:
            if not isinstance(name, str) or name in ("", ".", "..") or "/" in name or "\0" in name:
                raise fy_picked.refuse("bad_path")
            folder, real = os.path.split(os.path.realpath(os.path.join(at, name)))
            chosen.setdefault(folder, []).append(real)
    for folder, files in chosen.items():
        for path in [folder] if files is None else [os.path.join(folder, x) for x in files]:
            _allowed(reach, question, path, files is None)
    return chosen


def _allowed(reach, question, path, folder):
    refusal = reach.refusal(path, question.change)
    if refusal and (refusal == "private" or not question.decky):
        raise fy_picked.refuse(refusal)
    if not (os.path.isdir(path) if folder else os.path.isfile(path)):
        raise fy_picked.refuse("not_there")
    if not os.access(path, os.R_OK | (os.X_OK if folder else 0)):
        raise fy_picked.refuse("denied")
    if question.change and not os.access(path, os.W_OK):
        raise fy_picked.refuse("not_to_change")


def _keep(host, question, a):
    chosen, kept = _taken(host, question, a), fy_picked.of(host)
    if question.decky:
        shown = os.path.join(a["at"], *(a["names"] if not question.folder else ()))
        kept.was_in(os.path.realpath(a["at"]))
        facts = os.stat(shown)
        return [
            {
                "path": shown,
                "realpath": os.path.realpath(shown),
                "size": facts.st_size,
                "modified": int(facts.st_mtime),
                "created": int(facts.st_ctime),
            }
        ]
    out, reach = [], fy_reach.of(host)
    for folder, files in chosen.items():
        away = not fy_reach.under(folder, reach.home) and not reach.system(folder)
        card = fy_reach.card(folder) if away else ""
        pick = kept.add(question.pid, folder, files, question.change, card)
        whole = {"root": pick.root, "path": "", "name": os.path.basename(folder) or "/"}
        out += [whole] if files is None else [{**whole, "path": x, "name": x} for x in files]
    return out


@asked
async def take(host, question, a):
    picked = await asyncio.to_thread(_keep, host, question, a)
    if question.answer.done():  # The plugin was reloaded, or asked something else, in this moment.
        return error("late")
    host.file_unasked.discard(question.pid)
    _answer(question, {"picked": picked})
    return {"ok": True}


@asked
async def leave(host, question, a):
    why = a.get("why")
    if why in ("missing", "not_shown"):
        _answer(question, error(why))
    else:
        host.file_noes[question.pid] = host.mono()
        _answer(question, {"picked": None})
    return {"ok": True}


METHODS = {
    "files_choose": choose,
    "choose_look": look,
    "choose_take": take,
    "choose_leave": leave,
}
