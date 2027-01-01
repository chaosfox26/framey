"""Which window shows the panel, and everything Framey sends to it."""

import asyncio
import json
import re
import urllib.parse
import weakref

# The card may have been drawn by a Framey that has been repaired and started again since.
NO_CARD = "(c=>c&&c.remove())(document.getElementById('framey-rescue'));delete window.FYRescueLater"
# The same, but "Later" goes on for the same words until the page loads again.
CLOSE = NO_CARD.split(";")[0]
EVENTS_AT_ONCE = 30  # Ten times a second
EVENT = "function(p,n,y,d){return this.event(p,n,y,d)}"
WINDOW = "Framey's window could not follow:"


def events_ready(host):
    if host.FLUSH is None:
        host.FLUSH = host.loop().call_later(0.1, host.flush)


_NOTED = weakref.WeakKeyDictionary()


def _works(host, what, error=None):
    """Notes in the log that this fails, and only once until it has worked again."""
    noted = _NOTED.setdefault(host, set())
    if error is None:
        noted.discard(what)
    elif what not in noted:
        noted.add(what)
        host.log(what, type(error).__name__)


def inside_steam(host, hearing=False):
    """The plugins that run inside Steam and nowhere else, or all whose rooms there are open (`hearing`). Empty when that
    part is missing or broken: Framey's window opens all the same."""
    rooms = host.MODS.get("fy_rooms")
    what = "Nobody says what %s inside Steam:" % ("listens" if hearing else "runs")
    try:
        said = list(rooms.hearing(host) if hearing else rooms.only_there(host)) if rooms else []
    except Exception as error:
        _works(host, what, error)
        return []
    _works(host, what)
    return said


def flush(host):
    host.FLUSH = None
    if not host.supervisor:
        return
    events = host.supervisor.events
    # Plugins inside Steam hear their own events there, also while Framey's window is closed. For one that is only there,
    # and whose room is not open yet, they wait: the window has nobody who listens for them. One made for Framey may
    # have a page in the window too, and that one hears them as well. Without a window they do not wait for one: a new
    # window hears nothing from before it, of any plugin (clear_events in fy_session.py, and docs/plugins.md says so).
    inside, both = inside_steam(host), []
    hearing = inside_steam(host, hearing=True)
    for e in events.take(EVENTS_AT_ONCE, hearing):
        if e["plugin"] not in inside:
            both.append(e)
        what = "events do not reach %s inside Steam:" % e["plugin"]
        try:
            host.MODS["fy_rooms"].tell(host, e["plugin"], e["name"], e["payload"])
            _works(host, what)
        except Exception as error:
            _works(host, what, error)
    window = ui_sender(host)
    evs = both + events.take(EVENTS_AT_ONCE, but=inside) if window else []
    if evs:
        host.spawn(emit_all(host, evs, event_context(host, evs)))
    if events.pending(hearing) or window and events.pending(but=inside):
        events_ready(host)


def tell_page(host, pid, name):
    """Framey's own word to one plugin's page, if the window is open."""
    sender = ui_sender(host)
    if sender:
        host.spawn(call_core(sender, host.EVENT, [pid, name, None, 0]))


def switched(host, pid):
    """Somebody has turned this plugin on or off, or removed it. Whoever does that comes past here, see reload in
    fy_backends: a person in Framey's window, the card in Steam, its search. So nobody else needs to tell the window."""
    if not ui_sender(host):
        return
    waiting = host.SWITCHED = getattr(host, "SWITCHED", None) or set()
    if not waiting:
        host.loop().call_later(0.1, lambda: host.spawn(_window_follows(host)))
    waiting.add(pid)


async def _window_follows(host):
    """An open window shows what is so now, and keeps what a person does there. If it was loaded anew meanwhile, as after a
    press of its own, it knows."""
    those, host.SWITCHED = getattr(host, "SWITCHED", None) or (), None
    rooms = host.MODS.get("fy_rooms")
    before = list(rooms.hearing(host)) if rooms else []
    wrong = None
    try:
        for pid in those:
            try:
                await _page_follows(host, pid)
            except Exception as e:  # The list and the other plugins follow all the same.
                wrong = e
        if those:
            await host.notify_page("_core", "switched", {})
        if rooms:  # It runs inside Steam only once its room is open, and that takes a while.
            await rooms.settled(host)
            if list(rooms.hearing(host)) != before:
                await host.notify_page("_core", "switched", {})
        _works(host, WINDOW, wrong)
    except Exception as e:  # The window may just have been closed.
        _works(host, WINDOW, e)


async def _page_follows(host, pid):
    """A plugin that was turned off has no key any more, so a page of it that stayed could do nothing."""
    meta = host.manifest(host.PLUGINS / pid)
    if host.for_1_0(meta):
        host.use("fy_old_plugins").load_pages_again(host)
    elif meta and host.may_load(meta):
        await host.page_reload(pid)
    else:
        open_now = await host.open_plugin()
        await call_core(ui_sender(host), host.DISPOSE, [pid])
        if open_now == pid:  # To the list: the window by itself would show the next plugin's page.
            await host.send(ui_name(host), "window.Framey&&Framey.open('#home')")


def attached(host, target):
    return target in host.LIVE


async def send(host, target, expression):
    f = host.LIVE.get(target)
    if f:
        await f("Runtime.evaluate", expression=expression)


async def send_main(host, target, expression):
    f = host.LIVE.get(target)
    if f:
        await (
            f.main(expression)
            if hasattr(f, "main")
            else f("Runtime.evaluate", expression=expression)
        )


async def show_card(host, text):
    """Say on the repair card what is damaged. None takes that away; host.DOUBT is fy_doubt.py's."""
    host.CARD = text
    if not await draw_card(host) and text:
        body = text + " Use the Framey App to repair Framey."
        notice = {"title": "Framey needs a repair", "body": body, "duration": 0}
        await host.notify_page("_core", "notice", notice)


async def room_for_card(host):
    """Over the small menu, a card's title and its main button stand outside the window. So the menu becomes the window."""
    try:
        panel = host.use("fy_panel")
        controller = panel.get(host) if panel and host.PANEL else None
        if controller and controller.mode == "compact":
            prepared = await controller.launch("#home")
            if prepared.get("pending") and not prepared.get("error"):
                await controller.apply_pending()
    except (
        Exception
    ) as e:  # The part for the window may be the damaged one. The card is there all the same.
        host.log("room for the card:", str(e) or type(e).__name__)


async def draw_card(host, later_lasts=False, **said):
    """Steam's main page always has the card. Framey's own window has it too while it is open.
    later_lasts: if there is nothing to say now, somebody who said "Later" is still not asked again.
    False without a card, also because its own file is lost."""
    script = none = CLOSE if later_lasts else NO_CARD
    try:
        card = host.use("fy_rescue") if host.CARD or host.DOUBT else None
        script = card.draw(host, **said) if card else none
    except Exception as e:  # The card's own file may be the lost one. The window still opens.
        host.log("repair card:", str(e) or type(e).__name__)
    for name in {"main", ui_name(host)}:
        try:
            await send(host, name, script)
        except Exception as e:
            host.log("repair card:", str(e) or type(e).__name__)
    if script is not none:
        host.spawn(
            room_for_card(host)
        )  # By itself: this may be called while the window is being made.
    return script is not none


async def call_core(f, fn, args, part=None):
    """part: the file of Framey's that this brings into the window, or files with a space between. When they fail,
    fy_session names them: the browser does not say in which one the mistake is."""
    if f and getattr(f, "core", None):
        await f(
            "Runtime.callFunctionOn",
            **({"_pid": "#" + part} if part else {}),
            objectId=f.core,
            functionDeclaration=fn,
            arguments=[{"value": a} for a in args],
            returnByValue=True,
        )


def panel_overlay_url(host, url):
    if not isinstance(url, str) or len(url) > 4096:
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
        return (
            parsed.scheme == "about"
            and parsed.path == "blank"
            and not parsed.netloc
            and host.overlay_key(url, "framey.panel")
        )
    except ValueError:
        return False


def ui_name(host):
    return host.UI_SURFACE


def ui_sender(host):
    sender = host.LIVE.get(ui_name(host))
    return (
        sender
        if sender and getattr(sender, "ui", True) and getattr(sender, "accepting", True)
        else None
    )


async def capture_panel_state(host):
    sender = ui_sender(host)
    if sender and getattr(sender, "core", None) and callable(getattr(sender, "query", None)):
        try:
            result = await asyncio.wait_for(sender.query("function(){return {tab:this.tab()}}"), 2)
        except Exception:
            result = None
        tab = result.get("tab") if isinstance(result, dict) else None
        if isinstance(tab, str) and re.fullmatch(r"[#A-Za-z0-9_.:-]{1,100}", tab):
            return {"open": host.PANEL, "tab": tab}
    return {"open": host.PANEL, "tab": None}


async def open_plugin(host):
    """The plugin whose page is open in Framey's window now, or an empty text. Asked only when one has to rest."""
    sender = ui_sender(host) if host.PANEL else None
    if not (sender and getattr(sender, "core", None) and callable(getattr(sender, "query", None))):
        return ""
    pid = await sender.query("function(){return this.shell?this.shell.owner():''}")
    return pid if host.ok_id(pid) else ""


async def launcher_width(host):
    sender = ui_sender(host)
    if sender and getattr(sender, "core", None) and callable(getattr(sender, "query", None)):
        try:
            width = await sender.query(
                "function(){return this.launcherWidth?this.launcherWidth():382}"
            )
            if type(width) is int and 382 <= width <= 662:
                return width
        except Exception:
            pass
    return 462


def only_framey(host):
    """Should the icon open the whole window? The small menu would hold only Framey, or a card that has no room there."""
    if host.CARD or host.DOUBT:
        return True
    hidden = host.settings().get("modules", {}).get("hidden", ())
    return host.safe() or not any(
        host.enabled(meta["id"]) and not host.waits(meta) and meta["id"] not in hidden
        for meta in host.manifests()
    )


def start_surface_watches(host):
    for name in ("main", "panel"):
        if name == "panel" and ui_name(host) != "panel":
            continue
        if name in host.SURFACES and not host.SURFACES[name].done():
            continue
        key = "framey.panel" if name == "panel" else "valve.steam.gamepadui.main"
        probe = (
            "typeof window.Framey" if name == ui_name(host) else "typeof window.__framey_targets"
        )
        marker = (
            host.panel_overlay_url
            if name == "panel"
            else lambda url, key=key: host.overlay_key(url, key)
        )
        host.SURFACES[name] = host.spawn(
            host.watch(name, marker, lambda name=name: host.main_code(name), probe)
        )


async def switch_panel_surface(host, name, state):
    if name not in ("main", "panel", "none"):
        raise ValueError("Invalid Framey surface")
    old = ui_sender(host)
    host.invalidate_callers()
    if old:
        old.accepting = False
        try:
            if getattr(old, "core", None) and callable(getattr(old, "query", None)):
                await asyncio.wait_for(old.query("function(){this.dispose(null);return true}"), 2)
        except Exception:
            host.log("old panel cleanup did not reply")
        try:
            if callable(getattr(old, "evaluate", None)):
                await asyncio.wait_for(old.evaluate(host.WIPE), 2)
        except Exception:
            host.log("old panel window is reconnecting")
    host.UI_SURFACE = name
    host.UI_RESTORE = dict(state) if isinstance(state, dict) else {}
    if old and callable(getattr(old, "close", None)):
        old.close()
    previous = list(host.SURFACES.values())
    host.SURFACES.clear()
    for task in previous:
        task.cancel()
    if previous:
        await asyncio.gather(*previous, return_exceptions=True)
    host.start_surface_watches()
    if name == "none":
        return {"ok": True}
    end = host.mono() + 12
    while host.mono() < end:
        sender = ui_sender(host)
        if sender and getattr(sender, "ui", False) and getattr(sender, "ready", False):
            return {"ok": True}
        await asyncio.sleep(0.05)
    raise TimeoutError("Framey interface is reconnecting")


async def panel_session_lost(host, name):
    if not host.stopping and ui_name(host) == name and name not in host.LIVE:
        await panel(host, False)


async def ui_panel_visibility(host, on):
    sender = ui_sender(host)
    if sender:
        await sender(
            "Runtime.evaluate", expression="window.Framey&&Framey._panel(%s)" % json.dumps(on)
        )
    reopen = host.use("fy_reopen") if on else None
    if reopen:
        await reopen.shown(host)


def panel_route_allowed(host, route):
    if not isinstance(route, str):
        return False
    if route in (
        "#home",
        "#plugins",
        "#modules",
        "#discover",
        "#decky-store",
        "#settings",
    ) or route in (
        "#settings:preferences",
        "#settings:updates",
        "#settings:decky",
        "#settings:maintenance",
        "#settings:worker",
        "#settings:support",
    ):
        return True
    if route == "#developer":
        return host.dev_on()
    match = re.fullmatch(r"([a-z0-9_-]{1,32})(?::[A-Za-z0-9_.-]{1,40})?", route)
    if not match:
        return False
    pid = match[1]
    return pid not in host.settings()["disabled"] and any(
        item["id"] == pid and not host.waits(item) for item in host.manifests()
    )


async def ui_panel_route(host, route):
    sender = ui_sender(host)
    if sender is None:
        return False
    if route is None:
        await call_core(sender, "function(){this.closePanel()}", [])
        return True
    if route != "#launcher" and not panel_route_allowed(host, route):
        return False
    await sender(
        "Runtime.evaluate", expression="window.Framey&&Framey.open(%s)" % json.dumps(route)
    )
    return True


def event_context(host, evs):
    sender = ui_sender(host)
    registrations = getattr(host.supervisor, "_ws", {})
    owners = {}
    for event in evs:
        pid = event["plugin"]
        worker = registrations.get(pid)
        owners[pid] = (
            worker,
            getattr(worker, "epoch", None),
            tuple(t for t, owner in host.TOKS.items() if owner == pid),
        )
    return sender, getattr(sender, "core", None), host.supervisor, owners


async def emit_all(host, evs, context=None):
    sender, core, active, owners = context if context is not None else event_context(host, evs)
    for e in evs:
        if (
            ui_sender(host) is not sender
            or getattr(sender, "core", None) != core
            or host.supervisor is not active
        ):
            break
        worker = getattr(active, "_ws", {}).get(e["plugin"])
        current = (
            worker,
            getattr(worker, "epoch", None),
            tuple(t for t, owner in host.TOKS.items() if owner == e["plugin"]),
        )
        if current != owners[e["plugin"]]:
            continue
        await call_core(sender, host.EVENT, [e["plugin"], e["name"], e["payload"], e["dropped"]])


async def notify_page(host, plugin, name, payload):
    await call_core(ui_sender(host), host.EVENT, [plugin, name, payload, 0])


async def say_note(host, note, notice, read):
    """Say this in Framey's window until a person has read it there. Only then is read() called: a window may load again
    before anybody sees it, and the strip of tiles has no room for it. Whoever has something to say says it again each
    time the window opens, see panel(). `note` names it, as "what it is about|which one": newer words about the same take
    the place of older ones. The window's side is keepNote in fy-shell.js."""
    host.UNREAD = {**getattr(host, "UNREAD", {}), note: read}
    await host.notify_page("_core", "notice", {**notice, "note": note})


async def note_read(host, note):
    read = getattr(host, "UNREAD", {}).pop(note, None) if isinstance(note, str) else None
    if read:
        read()
    return {"ok": True}


async def progress(host, job, event):
    await host.notify_page("_core", "progress", event)


def badge_n(host):
    u = host.settings().get("updates") or {}
    if not (u.get("plugins") or (u.get("loader") or {}).get("state")):
        return 0
    return host.upd().badge()["n"] if host.upd() else 0


async def push_badge(host, b):
    await host.send("bar", "window.FYBar&&FYBar.badge(%d)" % b["n"])


def sync_watches(host):
    t = getattr(host, "targets", None)
    want = t.wanted() if t else []
    for n in [n for n in host.WATCH if n not in want]:
        host.WATCH.pop(n).cancel()
    for n in want:
        if n not in host.WATCH:
            host.WATCH[n] = host.spawn(
                host.watch(
                    n,
                    lambda u, n=n: bool(t.urlpart(n)) and t.urlpart(n) in u,
                    lambda n=n: t.replay(n),
                    "typeof window.__framey_targets",
                )
            )


async def panel(host, on):
    host.PANEL = on
    await host.send("bar", "window.FYBar&&FYBar.set(%s)" % json.dumps(on))
    controller = getattr(host, "panel_controller", None)
    if controller is not None:
        await controller.panel_changed(on)
    else:
        await ui_panel_visibility(host, on)
    if not on and getattr(host, "GUEST", None):
        host.spawn(host.use("fy_guest").stop(host))
    if not on:  # Nobody waits for the devices at home any more, see fy_home_ask.
        host.home_look = None
        if getattr(host, "home_searching", None):
            host.home_searching.cancel()
    unfinished = host.use("fy_unfinished_install") if on else None
    if unfinished:
        host.spawn(unfinished.tell(host))
    way_out = host.use("fy_way_out") if on else None
    if way_out:
        way_out.tell(host)
    steam_error = host.use("fy_steam_error") if on else None
    if steam_error:
        host.spawn(steam_error.say_removed(host))
    messages = host.MODS.get("fy_message_box") if on else None
    if messages:
        host.spawn(messages.tell(host))
    if on and host.pref("autocheck") is True and host.upd():
        host.spawn(host.upd().on_panel_open())


async def refresh(host):
    host.SWITCHED = None  # The new window asks for everything itself.
    send = ui_sender(host)
    if send:
        await send("Runtime.evaluate", expression=host.WIPE)
        files = host.MODS.get("fy_choose")
        if files:
            files.drawn_anew(host)
        await send.ping()
