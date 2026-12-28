"""The scripts Framey loads into Steam's pages: the panel, the bar button and each plugin."""

import json
import os
import re
import urllib.parse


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


def stamp(host, name):
    try:
        info = (host.ROOT / name).stat()
        return info.st_mtime_ns, info.st_size
    except OSError:
        return None


def wanted_parts(host):
    """The window's files in the order they load."""
    names = [f for f in host.PANEL_JS if not (host.safe() and f == "fy-pages.js")]
    return names + ["fy-dev.js"] * (host.conf_file("developer") is not None)


def absent_parts(host):
    """The files left out because they are missing or damaged. One is tried again once it changes."""
    return [f for f in wanted_parts(host) if host.SKIPPED.get(f, "new") == stamp(host, f)]


def parse_check(host, name):
    """A script that only parses one file of the window: it makes a function and never runs it."""
    return "(function(){" + js(host, name) + "\n})"


def leave_out(host, names):
    host.SKIPPED.update((name, stamp(host, name)) for name in names)


def plugin_args(host, m, keep=False):
    if not host.runtime_allows(m):
        raise ValueError("Decky compatibility is unavailable; enable it in Settings")
    tok = next((t for t, p in host.TOKS.items() if keep and p == m["id"]), None) or host.new_tok(
        m["id"]
    )
    return m, tok, (host.PLUGINS / m["id"] / "main.js").read_text()


async def load_plugin(host, m, tok, src, pid=None, redraw=True):
    f = host.ui_sender()
    if f and getattr(f, "plugin", None):
        await f.plugin(m, tok, src, pid, redraw)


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
    first = parts.pop(host.PANEL_JS[0])
    out = [(panel_js(host, [prefix, first, *parts.values()], list(parts)), "#core")]
    for k in [k for k, v in host.FAILS.items() if v["what"] != "backend"]:
        del host.FAILS[k]
    for m in [] if host.safe() or host.unreadable() else host.manifests():
        try:
            f = host.PLUGINS / m["id"] / "main.js"
            if host.may_load(m) and f.exists():
                out.append((plugin_args(host, m), m["id"]))
        except Exception as e:
            host.log("main.js", m["id"], "failed:", e)
    return out + (replay(host, "main") if name == "main" else []) + [("Framey.restore()", None)]


def bar_code(host):
    return [
        (host.prelude() + js(host, "bar.js"), None),
        (js(host, "fy-badge.js"), None),
        ("window.FYBar&&FYBar.set(%s)" % json.dumps(host.PANEL), None),
        ("window.FYBar&&FYBar.badge(%d)" % host.badge_n(), None),
    ] + replay(host, "bar")


async def page_reload(host, pid, redraw=True):
    send, m = host.ui_sender(), host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if send and m and host.may_load(m) and (host.PLUGINS / pid / "main.js").exists():
        await host.call_core(send, host.DISPOSE, [pid])
        await load_plugin(host, *plugin_args(host, m, True), pid=pid, redraw=redraw)
