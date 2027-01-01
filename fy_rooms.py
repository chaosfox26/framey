"""Plugins inside Steam's page. The front door of Framey's part for them (the folder inside_steam: a "room" for each, see
its rooms.py), for both kinds of plugins: those made for Framey, whose plugin.json names a file for it ("steam": "steam.js"), and Decky plugins
that need Steam. While `READY` in its ready.py is False, no room opens and nobody waits for an answer.

Nothing of it is loaded before a plugin needs it. When a question about a plugin cannot be answered, it stays off.
"""

import asyncio
import importlib
import weakref
from pathlib import Path, PurePosixPath

import fy_plugins

DECKY, FRAMEY = "decky", "framey"
DAMAGED = "A part of Framey that Decky plugins need is damaged. Repair Framey to get it back."
# What a damaged file of ours ends in.
BROKEN = (ImportError, SyntaxError, AttributeError, NameError)
GIVE_UP = 60  # Seconds
_ROOMS = weakref.WeakKeyDictionary()
_JOBS = weakref.WeakKeyDictionary()
_CLOSING = weakref.WeakSet()
_WORK = {}  # The mark of a plugin's code -> is its work inside Steam?


# ---------- the parts, and the kinds ----------


def _decky(host):
    service = host.use("fy_decky_runtime")
    entry = getattr(service.handle_of(host) if service else None, "entry", None)
    # One from before knows nothing of this.
    return entry if hasattr(entry, "kind_of_room") else None


def _inside(name):
    """One of the modules that do the work."""
    return importlib.import_module("inside_steam." + name)


def ready():
    """May plugins work inside Steam at all? Not when that part is damaged. The rest of Framey goes on."""
    try:
        return _inside("ready").READY
    except Exception:
        return False


def part(host, meta):
    """The file of a plugin made for Framey that works inside Steam, or ""."""
    name = meta.get("steam")
    if not isinstance(name, str) or not name.endswith(".js") or len(name) > 100 or "\\" in name:
        return ""
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        return ""
    return name if (host.plugin_dir(meta["id"]) / name).is_file() else ""


def _kind_of(host, meta):
    return DECKY if host.decky_managed(meta) else FRAMEY if part(host, meta) else ""


def _kind(host, name):
    """What is particular to this kind of plugin, or None: decky_plugins.py is there only with Decky support."""
    if name == FRAMEY:
        return _inside("framey_plugins")
    entry = _decky(host)
    return entry.kind_of_room() if entry else None


def _known(host, only=None):
    """The installed plugins of these kinds: {id: (manifest, kind)}"""
    known = {}
    for meta in host.manifests():
        name = _kind_of(host, meta)
        if name and only in (None, name) and _kind(host, name):
            known[meta["id"]] = meta, name
    return known


def rooms(host):
    if host not in _ROOMS:

        def news(pid):
            # Framey's window asks again for the panel, if it shows this plugin.
            host.tell_page(pid, "decky_room")
            host.events_ready()  # Some of its helper's events may have come before its room was open.
            headset = host.MODS.get("fy_headset")
            if headset:
                headset.invalidate(host, pid)

        _ROOMS[host] = _inside("rooms").Rooms(host, news=news, kinds=lambda name: _kind(host, name))
    return _ROOMS[host]


async def _look(host, pid, name, kind, folder=None):
    """The plugin as the rooms know it, if it works inside Steam or while nobody looks. Otherwise None. If it asks for
    nothing of Steam, it need not wait any more."""
    folder = folder or host.plugin_dir(pid)
    found = await asyncio.to_thread(_inside("home").look, folder, _kind(host, kind))
    answers = rooms(host).answers
    if not folder.is_dir():  # It was removed meanwhile.
        return None
    if not found.uses:
        answers.needs_no_question(pid, found)
    if found.uses or found.stays:
        plugin = _inside("rooms").Plugin
        return plugin(pid, name, found.uses, found.helper, None, found.code, kind)
    return None


# ---------- the question ----------


def _mark(host, pid, kind):
    return _inside("shown").mark(host.plugin_dir(pid), _kind(host, kind))


def waits(host, meta):
    """Must this plugin stay off because nobody has said yes to the code that lies there now? The loader asks this before
    it loads anything of it. Unknown means yes for a Decky plugin: see its answers.py and shown.py. One made for Framey can
    go on without its room, and no room opens without a yes."""
    try:
        kind = _kind_of(host, meta)
        if not kind or not ready() or not _kind(host, kind):
            return False
        return rooms(host).answers.waits(meta["id"], _mark(host, meta["id"], kind))
    except Exception:
        return host.decky_managed(meta)


async def judged(host, meta):
    """What the card of an installed Decky plugin has to say because the Store says it: "later", it is not ready for Framey yet,
    or "tried", nobody has had it in the headset. "" for anything else. The Store's own table decides; a package that is not in
    it waits while no room opens and its work is inside Steam. Its code is read once."""
    try:
        if not host.decky_managed(meta) or not (kind := _kind(host, DECKY)):
            return ""
        origin = host.use("fy_receipts").read_decky_receipt(host.plugin_dir(meta["id"]))
        known = (
            origin and origin["source"] == "decky_stable" and kind.judged(origin["hash"], ready())
        )
        if known:
            return known if known in ("later", "tried") else ""
        if ready():
            return ""
        mark = _mark(host, meta["id"], DECKY)
        if mark not in _WORK:
            found = await asyncio.to_thread(_inside("home").look, host.plugin_dir(meta["id"]), kind)
            _WORK[mark] = bool(found.uses)
        return "later" if _WORK[mark] else ""
    except Exception:
        return ""  # Its card then says what it says about any other.


def why_waiting(host, pid):
    """The same in words, for the list of plugins."""
    try:
        said_yes = rooms(host).answers.said_yes(pid)
        return _inside("words").WAITING["more" if said_yes else "new"]
    except Exception:
        return "Framey has a question about it first."


def _damaged(host, problem):
    host.log("plugins inside Steam: a part is damaged:", type(problem).__name__)


async def question(host, meta, answer=None):
    """What a person must be asked before this plugin is turned on, or None. `answer` is their yes. {"error": words}
    when a damaged Framey cannot ask about a Decky plugin. One made for Framey goes on without its room, as in waits()."""
    kind = _kind_of(host, meta)
    if not kind or not ready():
        return None
    try:
        if not _kind(host, kind):
            return None
        plugin = await _look(host, meta["id"], fy_plugins.trusted_name(host, meta), kind)
        return rooms(host).ask(plugin, answer) if plugin else None
    except BROKEN as problem:
        _damaged(host, problem)
        return {"error": DAMAGED} if kind == DECKY else None


def changes(host, pid):
    """For the card of a plugin: which of Steam's pages it changes now, and which it wanted and Steam does not have."""
    return _ROOMS[host].changes(pid) if host in _ROOMS else None


def scripts(host, pid):
    """For the card of a plugin: may it run its own code in Steam's windows? {"state", "text"}, or None if it never asked."""
    try:
        state = rooms(host).scripts.state(pid) if ready() else ""
        return {"state": state, "text": _inside("words").SCRIPTS[state]} if state else None
    except Exception:
        return None  # That part is damaged. The list of plugins is shown all the same.


async def scripts_answer(host, pid, name, answer=None):
    """The person pressed there. No `answer`: {"ask": the question}. False: they said no, or take their yes back.
    Otherwise their yes to that question, and {"again": True}, because the plugin has to start anew."""
    if not ready() or not rooms(host).scripts.state(pid):
        return {"error": "This plugin has not asked for that"}
    ask = _inside("words").script_question(name)
    if answer is not False and answer != ask["answer"]:
        return {"ask": ask}
    try:
        rooms(host).scripts.decide(pid, answer is not False)
    except OSError:
        return {"error": "Your answer could not be saved"}
    return {"ok": True, "again": answer is not False}


def still_allowed(host, pid):
    """For the page of an update of a Decky plugin: what the person said yes to for the version that is there, or None."""
    if not ready():
        return None
    try:
        uses, helper = rooms(host).answers.allowed(pid, _mark(host, pid, DECKY))
        return _inside("words").still_allowed(uses, helper) if uses else None
    except BROKEN:
        # The page is shown all the same. The update itself says that a part is damaged.
        return None


def forget_yes(host, pid):
    """Something else comes in this plugin's place, or it is removed: a yes was for the plugin that was there, not for
    its name. Raises OSError when that cannot be kept."""
    try:
        if ready():
            rooms(host).answers.forget(pid)
    except BROKEN as problem:
        _damaged(host, problem)  # That must not keep people from installing.


async def before_install(host, pid, folder, update=False):
    """Before a new Decky plugin's files are put in place. A yes to an older one does not count, so from here on it
    waits, unless its code asks for nothing of Steam. For an `update` of the same plugin the yes stays while the new
    version asks for no more. Raises OSError when that cannot be kept, and CatalogError when a part of Framey is damaged;
    then do not install."""
    if not ready():
        return
    try:
        if update:
            # Read anew: the kept mark can miss a change by hand.
            now = await asyncio.to_thread(_kind(host, DECKY).read, host.plugin_dir(pid))
            await carry_over(host, pid, now.mark, folder)
        else:
            forget_yes(host, pid)
            await _look(host, pid, "", DECKY, folder)
    except BROKEN as problem:
        from fy_receipts import CatalogError

        _damaged(host, problem)
        raise CatalogError("damaged", DAMAGED) from problem


async def carry_over(host, pid, mark, folder):
    """This Decky plugin's code with that mark gives way to what lies in `folder`."""
    found = await asyncio.to_thread(_inside("home").look, folder, _kind(host, DECKY))
    rooms(host).answers.carry_over(pid, mark, found)


async def look_again(host, pid=None, only=None):
    """Before this plugin, or all of them, are loaded: their files may be new. Those that need nothing of Steam go on by
    themselves. So does a new version of one made for Framey that asks for no more than the yes was for: nobody but the
    person, their Store and its maker's own editor changes it. The others wait for an answer."""
    if not ready():
        return
    _inside("shown").again()
    home, answers = _inside("home"), rooms(host).answers
    for it, (meta, kind) in _known(host, only).items():
        if pid in (None, it) and waits(host, meta):
            try:
                if kind == DECKY:
                    await _look(host, it, "", kind)
                elif answers.said_yes(it):
                    found = await asyncio.to_thread(
                        home.look, host.plugin_dir(it), _kind(host, kind)
                    )
                    answers.still_covers(it, found)
            except (OSError, ValueError) as problem:
                host.log("plugin", it, "could not be read:", type(problem).__name__)


# ---------- in step with what is turned on ----------


async def follow(host, pid=None, only=None):
    """This plugin, or all of them, or all of `only` this kind, were loaded anew, or taken away. Rooms take their time, so
    nobody waits for them."""
    if host in _CLOSING or not ready():
        return
    try:
        _follow(host, pid, only)
    except Exception as problem:
        host.log("plugins inside Steam did not start:", type(problem).__name__)


def _follow(host, pid, only):
    answers = rooms(host).answers

    async def look(meta, kind):
        it = meta["id"]
        if answers.needs_no_room(it, _mark(host, it, kind)):
            return None
        return await _look(host, it, meta["name"], kind)

    steps = _inside("in_step")
    _job(host, steps.follow(host, rooms(host), lambda: _known(host, only), look, pid, only))


async def leave(host, pid=None, only=None):
    """Before this plugin's helper ends, or everybody's, or that of `only` this kind: what runs inside Steam goes first,
    and may still save something."""
    if host not in _ROOMS:
        return
    try:
        await _inside("in_step").leave(_ROOMS[host], pid, only)
    except Exception as problem:
        host.log("plugins inside Steam did not leave:", type(problem).__name__)
    asyncio.get_running_loop().call_later(GIVE_UP, _not_for_ever, host, pid)


def _not_for_ever(host, pid):
    """Whoever ends a helper loads it anew or takes it away, and says so. If that failed, nobody does, and the plugin's
    page would go on saying that it is starting."""
    if host in _ROOMS and _inside("in_step").undecided(_ROOMS[host], pid):
        _job(host, follow(host, pid))


async def panel(host, pid, place):
    """Framey's window shows this Decky plugin's page: {"room": True, "why": words or ""}, or {"room": False}."""
    if host not in _ROOMS or not _kind(host, DECKY):
        return {"room": False}
    steps = _inside("in_step")
    return await steps.panel(host, _ROOMS[host], pid, place, lambda: _mark(host, pid, DECKY))


def only_there(host):
    """The plugins that run inside Steam and nowhere else, or will as soon as their rooms are open. Events of their
    helpers wait for that. One made for Framey has a page in Framey's window as well."""
    return _ROOMS[host].on(DECKY) if host in _ROOMS else []


def there(host):
    """All whose rooms are open, or opening."""
    return _ROOMS[host].state()["open"] if host in _ROOMS else []


def hearing(host):
    """All whose rooms are open."""
    return _ROOMS[host].hearing() if host in _ROOMS else []


async def in_page(host, page):
    """For the card about an error that Steam shows in this page: those inside Steam that may be its cause, and what speaks
    for it, {plugin: {"here", "failed", "touches"}}. See signs() in inside_steam/rooms.py. Nobody else has a sign, so
    nobody else may be named. Nothing is loaded for this while no plugin wanted a room."""
    if page != "main" or host not in _ROOMS:
        return {}
    try:
        return await _ROOMS[host].signs()
    except (
        Exception
    ) as problem:  # The card is there all the same, for plugins with scripts in that page.
        _damaged(host, problem)
        return {}


async def draw_anew(host):
    """Have Steam draw the page anew that it shows now, as if somebody had left it and come back. A plugin that was just
    turned on is in an open page only after that. False: it could not be done."""
    return await _ROOMS[host].draw_anew() if host in _ROOMS else False


async def settled(host):
    """Until everything that was turned on or off before this has its room, or has none."""
    while jobs := [job for job in _JOBS.get(host, ()) if job is not asyncio.current_task()]:
        await asyncio.wait(jobs)


def tell(host, pid, name, payload):
    if host in _ROOMS:
        _ROOMS[host].tell(pid, name, payload)


def may_have_left(host, pid):
    """For the card of a plugin that is off: how to clear Steam of what it changed there, or ""."""
    try:
        return rooms(host).may_have_left(pid) if ready() else ""
    except Exception:
        return ""


# ---------- start and end ----------


def _job(host, work):
    jobs = _JOBS.setdefault(host, set())
    job = asyncio.ensure_future(work)
    jobs.add(job)

    def done(it):
        jobs.discard(it)
        if not it.cancelled() and it.exception():
            host.log("plugins inside Steam:", type(it.exception()).__name__)

    job.add_done_callback(done)


async def startup(host):
    """Before any plugin is loaded: which of those made for Framey must wait for an answer. If a Framey before this one
    ended without a goodbye, what it left in Steam's page is taken out too; nobody waits for that."""
    if (Path(host.CONF).parent / "decky-rooms.json").is_file():
        _job(host, rooms(host).clear_left())
    await look_again(host, only=FRAMEY)


async def shutdown(host):
    _CLOSING.add(host)
    mine = _ROOMS.pop(host, None)
    if mine:
        try:
            await mine.close()
        except Exception as problem:
            host.log("plugins inside Steam: closing failed:", type(problem).__name__)
    jobs = [job for job in _JOBS.pop(host, ()) if job is not asyncio.current_task()]
    for job in jobs:
        job.cancel()
    await asyncio.gather(*jobs, return_exceptions=True)
