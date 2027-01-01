"""The scripts Framey loads into Steam's pages: the panel, the bar button and each plugin."""

import json
import os
import re
import urllib.parse

# The window's scripts in the order they load. Later ones use earlier ones. framey.py's MANIFEST has them too.
PANEL_JS = (
    "inject.js",
    "fy-registry.js",
    "fy-old-plugins.js",
    "fy-shell.js",
    "fy-launcher.js",
    "fy-optional.js",
    "fy-api.js",
    "fy-move.js",
    "fy-notes.js",
    "fy-steam-asks.js",
    "fy-steam-news.js",
    "fy-headset.js",
    "fy-ui.js",
    "fy-pictures.js",
    "fy-pages.js",
    "fy-strings-en.js",
    "fy-words-home.js",
    "fy-report.js",
    "fy-page-kit.js",
    "fy-window-kit.js",
    "fy-page-results.js",
    "fy-versions.js",
    "fy-upstream.js",
    "fy-plugin-actions.js",
    "fy-plugins-window.js",
    "fy-modules.js",
    "fy-store-data.js",
    "fy-store-job.js",
    "fy-store-view.js",
    "fy-store-panel.js",
    "fy-store-window.js",
    "fy-catalog.js",
    "fy-decky-store.js",
    "fy-fit.js",
    "fy-home-kit.js",
    "fy-home-plugins.js",
    "fy-home-store.js",
    "fy-home-file.js",
    "fy-home-remote.js",
    "fy-home-rights.js",
    "fy-home-back.js",
    "fy-home-background.js",
    "fy-news.js",
    "fy-home-settings.js",
    "fy-home-devices.js",
    "fy-guest.js",
    "fy-home-own.js",
    "fy-home-dev.js",
    "fy-home.js",
    "fy-settings-updates.js",
    "fy-settings-decky.js",
    "fy-settings-panel.js",
    "fy-settings-window.js",
    "fy-settings.js",
    "fy-picker.js",
)


class Main(str):
    pass


def replay(host, name):
    t = getattr(host, "targets", None)
    return [(host.Main(e), p) for e, p in t.replay(name)] if t else []


def js(host, name):
    try:
        return (host.ROOT / name).read_text()
    except (OSError, ValueError) as e:
        host.log(name, "unreadable:", e)
        return ""


def trusted_input(host):
    mode = (host.conf_file("loader.json") or {}).get("trusted_input")
    return mode if mode in ("off", "auto", "require") else "auto"


ICON_DEFAULT = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="28" fill="#0e0e1c" stroke="#5585ff" stroke-width="4"/></svg>'


def prelude(host):
    url = "data:image/svg+xml," + urllib.parse.quote(js(host, "icon.svg") or ICON_DEFAULT)
    rt = {
        "version": host.VERSION,
        "api": host.API_GENERATION,
        "platform": host.PLATFORM,
        "lang": host.pref("lang", ""),
        "trusted_input": trusted_input(host),
        "report_repository": host.LOADER,
        "panel_navigation": "launcher" if host.ui_name() == "panel" else "legacy",
        "panel_layout": "compact"
        if getattr(getattr(host, "panel_controller", None), "mode", None) == "compact"
        else "window",
    }
    runtime = host.use("fy_decky_runtime")
    state = runtime.status(host) if runtime else {"enabled": False, "installed": False}
    rt["decky_runtime"] = state
    if state.get("enabled") is True:
        rt["decky_compat"] = {"profile": 1, "import": True}
    return "window.FY_ICON_URL=%s;window.FY_RUNTIME=%s;\n" % (json.dumps(url), json.dumps(rt))


def panel_js(host, parts, names=()):
    """names: the files of parts[2:]. One that is empty or fails tells the window its name."""
    lost = ["__FY._k(__fyt).lost(%s)" % json.dumps(n) for n in names] or [""] * len(parts)
    return "(function(__fyt){%s\n%s\nreturn __FY&&__FY._k(__fyt);})(%s)" % (
        "\n".join(parts[:2]),
        "\n".join(
            "try{%s\n}catch(e){console.error('[Framey] Panel module initialization failed');%s}"
            % (p if p.strip() else "throw 0", say)
            for p, say in zip(parts[2:], lost)
        ),
        json.dumps(host.CORE_TOK),
    )


# The controls that are fetched when a page first uses one, each from its own fy-ui-NAME.js.
FAMILIES = (
    "base",
    "layer",
    "choose",
    "text",
    "show",
    "ask",
    "order",
    "color",
    "menu",
    "sections",
    "rows",
    "look",
    "screen",
    "slide",
)
# Other files that a page asks for by name, in the order in which they are read. No name may stand in both.
PARTS = {
    "stick": ("fy-stick.js",),  # at the first arrow key, or the first of Steam's button events
    "search": ("fy-search.js",),  # for the pages with a search field, before somebody types
    "files": ("fy-choose.js",),  # for a plugin that asks for a file or folder
    # for api.run, and the line on a plugin's page that says what goes on: fy_progress.py
    "work": ("inside_steam/runs.js", "fy-work.js"),
    # for api.download and api.stream, and the question of fy_download.py
    "download": ("inside_steam/runs.js", "fy-work.js", "inside_steam/pieces.js", "fy-download.js"),
}

WORDS = "fy-strings-en.js"
SAYS = "fy-said.js"

# Runs with the window's private object as `this`. The file gets that and no key.
FAMILY = "function(){const core=this,__fyt='',__FY={_k:()=>core};\n%s\n}"


async def send_part(host, *files):
    """Bring one more file into the window that is open, when it is wanted. More than one: read as one, in this order."""
    source = "\n".join(js(host, name) for name in files)
    if source.strip():
        await host.call_core(host.ui_sender(), FAMILY % source, [], part=" ".join(files))


async def send_family(host, name):
    if name in FAMILIES:
        await send_part(host, f"fy-ui-{name}.js")
    elif name in PARTS:
        await send_part(host, *PARTS[name])


def other_language(host):
    """The language that was chosen instead of English, or an empty text."""
    lang = host.pref("lang", "")
    return "" if lang == "en" else lang


def add_language(host, parts):
    """The words of the chosen language, right after the English ones and the file that reads its sentences.
    Whoever stays with English pays nothing."""
    lang = other_language(host)
    part = host.use("fy_language") if lang else None
    try:
        words = part.script(host, lang) if part else None
    except Exception as e:  # The window opens in English rather than not at all.
        host.log("the chosen language is not used:", str(e) or type(e).__name__)
        words = None
    if not words or SAYS not in parts:
        return parts
    items = list(parts.items())
    at = list(parts).index(SAYS) + 1
    return dict([*items[:at], words, *items[at:]])


def spoken(host, text):
    """What Framey says outside its window, in the chosen language."""
    return spoken_all(host, [text]).get(text, text)


def spoken_all(host, texts):
    """{text: chosen} for those of these texts that somebody has translated. English loads nothing."""
    part = host.use("fy_language") if other_language(host) else None
    try:
        return part.said(host, texts) if part else {}
    except Exception as e:  # English is better than silence.
        host.log("this stays English:", str(e) or type(e).__name__)
        return {}


# What bar.js and fy-badge.js say by themselves.
BAR_SAYS = (
    "Steam's bar has changed. Framey's button is here for now.",
    "Opening Framey",
    "Framey, 1 update",
    "Framey, {n} updates",
)


def bar_words(host):
    return "window.FY_SAID=%s;window.FYBar&&FYBar.badge&&FYBar.badge(%d);" % (
        json.dumps(spoken_all(host, BAR_SAYS)),
        host.badge_n(),
    )


def stamp(host, name):

    try:
        info = (host.ROOT / name).stat()
        return info.st_mtime_ns, info.st_size
    except OSError:
        return None


def wanted_parts(host):
    """The window's files in the order they load. A file that is not named here cannot be found when it is damaged."""
    names = [f for f in host.PANEL_JS if not (host.safe() and f == "fy-pages.js")]
    if other_language(host):
        names.insert(names.index(WORDS) + 1, SAYS)
    if host.conf_file("developer") is None:
        return names
    return names + ["fy-try-build.js", "fy-dev-window.js", "fy-dev.js"]


def absent_parts(host):
    """The files left out because they are missing or damaged. One is tried again once it changes."""
    return [f for f in wanted_parts(host) if host.SKIPPED.get(f, "new") == stamp(host, f)]


def parse_check(host, text):
    """A script that only parses this text: it makes a function and never runs it."""
    return "(function(){" + text + "\n})"


def leave_out(host, names):
    host.SKIPPED.update((name, stamp(host, name)) for name in names)


def plugin_args(host, m, keep=False):
    if not host.runtime_allows(m):
        raise ValueError("Decky compatibility is unavailable; enable it in Settings")
    tok = next((t for t, p in host.TOKS.items() if keep and p == m["id"]), None) or host.new_tok(
        m["id"]
    )
    main = host.plugin_dir(m["id"]) / "main.js"
    if host.for_1_0(m) and not main.exists():
        return m, tok, ""  # Other plugins made for 1.0 may call its backend from the page.
    try:
        return m, tok, main.read_text()
    except (OSError, UnicodeError) as error:
        # It has a key, so without this it would look like a page that ran.
        host.mark(m["id"], "load", "main.js cannot be read: %s" % error)
        raise


def plugins_start(host, pids, every=False):
    part = host.use("fy_way_out")
    if part:
        part.starting(host, pids, every)
    return not host.safe()  # Plugins may just have been turned off.


async def load_plugin(host, m, tok, src, pid=None, redraw=True):
    f = host.ui_sender()
    if f and getattr(f, "plugin", None):
        plugins_start(host, [m["id"]])
        await f.plugin(m, tok, src, pid, redraw)


def forget_page_failures(host, pids):
    """Their pages are loaded anew. What went wrong in a plugin's program is not the page's to forget."""
    for pid in pids:
        if host.FAILS.get(pid, {}).get("what", "backend") != "backend":
            del host.FAILS[pid]


def main_code(host, name=None):
    name = name or host.ui_name()
    if name != host.ui_name():
        return [
            (
                host.Main("window.__framey_targets=window.__framey_targets||Object.create(null)"),
                None,
            )
        ] + replay(host, "main")
    host.CORE_TOK = os.urandom(16).hex()
    host.invalidate_callers()
    host.TOKS.clear()
    prefix = host.prelude()
    if name == "panel":
        prefix += "document.documentElement.style.background='transparent';document.body.style.margin='0';document.body.style.background='transparent';\n"
    if host.UI_RESTORE is not None:
        state, host.UI_RESTORE = host.UI_RESTORE, None
        if state.get("layout") in ("compact", "window"):
            prefix += "window.FY_RUNTIME.panel_layout=%s;\n" % json.dumps(state["layout"])
        if type(state.get("open")) is bool:
            prefix += "sessionStorage.fyOpen=%s;\n" % json.dumps("1" if state["open"] else "")
        tab = state.get("tab")
        if isinstance(tab, str) and re.fullmatch(r"[#A-Za-z0-9_.:-]{1,100}", tab):
            prefix += "sessionStorage.fyTab=%s;\n" % json.dumps(tab)
    absent = absent_parts(host)
    parts = {f: "" if f in absent else js(host, f) for f in wanted_parts(host)}
    leave_out(host, [f for f in parts if not parts[f].strip()])
    parts = add_language(host, parts)
    first = parts.pop(host.PANEL_JS[0])
    out = [(panel_js(host, [prefix, first, *parts.values()], list(parts)), "#core")]
    forget_page_failures(host, list(host.FAILS))
    for m in [] if host.safe() or host.unreadable() else host.manifests():
        try:
            if host.may_load(m) and (
                host.for_1_0(m) or (host.PLUGINS / m["id"] / "main.js").exists()
            ):
                out.append((plugin_args(host, m), m["id"]))
        except Exception as e:
            host.log("main.js", m["id"], "failed:", e)
    plugins_start(host, [pid for _, pid in out[1:]], every=True)
    return out + (replay(host, "main") if name == "main" else []) + [("Framey.restore()", None)]


def bar_code(host):
    part = host.use("fy_way_out")
    kept = os.path.lexists(host.CONF.parent / "messages.json") and host.use("fy_message_box")
    if kept:
        try:
            kept.put_back(host)
        except Exception as error:  # Framey's button comes in any case.
            host.log("messages could not be put back:", type(error).__name__)
    return [
        (host.prelude() + bar_words(host) + js(host, "bar.js"), "#bar.js"),
        (js(host, "fy-badge.js"), "#fy-badge.js"),
        ("window.FYBar&&FYBar.set(%s)" % json.dumps(host.PANEL), None),
        ("window.FYBar&&FYBar.badge(%d)" % host.badge_n(), None),
        *((script, None) for script in (part.on_icon(host) if part else ())),
    ] + replay(host, "bar")


def page_state(host, pid):
    """What the plugin list says about a page: "coming" while it is on its way into the window, "loaded" once it has
    run there or failed, and "never" for a plugin that was copied in by hand and not started yet."""
    send = host.ui_sender()
    again = getattr(host, "PAGES_DUE", None) and host.for_1_0(host.manifest(host.PLUGINS / pid))
    if again or pid in getattr(host, "PAGES_COMING", ()) or send and send.coming(pid):
        return "coming"
    return "loaded" if pid in host.TOKS.values() else "never"


async def pages_reload(host, pids):
    """After an update. All of them count as on their way from the start, and none stays so when nothing was sent."""
    pids = [pid for pid in pids if host.ok_id(pid)]
    host.PAGES_COMING = {*getattr(host, "PAGES_COMING", ()), *pids}
    forget_page_failures(host, pids)
    try:
        for pid in pids:
            try:
                await host.page_reload(pid, False)
            except (OSError, ValueError) as error:  # Its card says why. The others go on.
                host.log("main.js", pid, "failed:", error)
            host.PAGES_COMING.discard(pid)
            if page_state(host, pid) != "coming":
                news = {"id": pid, "fail": host.FAILS.get(pid)}
                await host.notify_page("_core", "page", news)
    finally:
        host.PAGES_COMING.difference_update(pids)


async def page_reload(host, pid, redraw=True):
    send, m = host.ui_sender(), host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if send and host.for_1_0(m):
        host.use("fy_old_plugins").load_pages_again(host)
    elif send and m and host.may_load(m) and (host.PLUGINS / pid / "main.js").exists():
        await host.call_core(send, host.DISPOSE, [pid])
        await load_plugin(host, *plugin_args(host, m, True), pid=pid, redraw=redraw)
