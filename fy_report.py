import asyncio
import re
import subprocess
import sys
import urllib.parse

from fy_redact import strict as clean

REPOSITORY = "https://github.com/chaosfox26/framey"
TITLE_MAX = 160
BODY_MAX = 10000
DIAGNOSTICS_MAX = 1200
URL_MAX = 7500
DIAGNOSTIC_CODES = frozenset(
    (
        "core.callback_failed",
        "core.cleanup_failed",
        "core.extension_failed",
        "core.storage_failed",
        "core.binding_failed",
        "core.transport_failed",
        "core.timer_failed",
        "core.event_failed",
        "core.visibility_failed",
        "core.panel_failed",
        "api.resource_failed",
        "api.locale_failed",
        "api.notification_failed",
        "api.compat_failed",
        "page.callback_failed",
        "page.render_failed",
        "page.cleanup_failed",
        "page.navigation_failed",
        "page.focus_failed",
        "ui.callback_failed",
        "ui.control_failed",
        "ui.pointer_capture_failed",
        "ui.pointer_release_failed",
        "picker.cleanup_failed",
        "picker.request_failed",
        "picker.focus_failed",
    )
)
SOURCES = {
    "decky_stable": "Decky Store",
    "decky_testing": "Decky Store Testing",
    "decky_file": "A Decky plugin from a file",
    "decky": "Decky Store",
    "Decky Store": "Decky Store",
    "Decky Store Testing": "Decky Store Testing",
    "native": "Framey Store",
    "framey": "Framey Store",
    "Framey Store": "Framey Store",
    "stable": "Framey Store (Stable)",
    "testing": "Framey Store (Testing)",
    "custom": "Custom Framey catalog (address omitted)",
    "local": "Local Framey plugin",
    "Local Framey plugin": "Local Framey plugin",
}
VERSION = re.compile(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:[-+][A-Za-z0-9.-]+)?\Z")
TITLE = re.compile(r"Framey: [^\n]{1,100} problem")
LEFT_OUT = re.compile(r"\[[a-z ]+ (?:removed|left out)\]")
NOT_OPENED = {
    "opening": "A browser request is still pending. Use the existing draft or copy this report.",
    "no_browser": "This page could not be opened on the headset. Copy the report and open Framey's issue page yourself.",
    "browser_unavailable": "The browser could not be opened. Copy the report and open Framey's issue page yourself.",
}
PATIENCE = 3  # Seconds. A program that has not ended by then has opened the page, or will.
_running = set()  # Those programs: some end only with the browser. They hold up nobody.
_launching = False


def repository(host):
    value = getattr(host, "LOADER", "")
    return REPOSITORY if isinstance(value, str) and value.rstrip("/") == REPOSITORY else ""


def version(value):
    return (
        value
        if isinstance(value, str) and len(value) <= 64 and VERSION.fullmatch(value)
        else "Unknown"
    )


def diagnostic_excerpt(records):
    counts = {}
    for record in records[:32] if isinstance(records, list) else []:
        if not isinstance(record, dict):
            continue
        code, count = record.get("code"), record.get("count")
        if isinstance(code, str) and code in DIAGNOSTIC_CODES and type(count) is int and count > 0:
            counts[code] = min(9999, counts.get(code, 0) + count)
    if not counts:
        return ""
    lines = ["Session-wide callback counters; these are not attributed to this plugin."]
    lines.extend("%s: %d" % (code, counts[code]) for code in sorted(counts))
    return "\n".join(lines)[:DIAGNOSTICS_MAX]


def draft(host, arg):
    arg = arg if isinstance(arg, dict) else {}
    plugin = arg.get("plugin")
    plugin = plugin if isinstance(plugin, dict) else {}
    name = clean(plugin.get("name"), 100, words=False) or ("Unknown plugin" if plugin else "Framey")
    plugin_version = clean(plugin.get("version"), 80) or "Unknown"
    source = plugin.get("source")
    source = SOURCES.get(source, "Unknown") if isinstance(source, str) else "Unknown"
    platform = getattr(host, "PLATFORM", "")
    platform = (
        platform
        if platform in ("linux-aarch64", "linux-x86_64", "linux-armv7l", "linux-x86")
        else "Unknown"
    )
    api = getattr(host, "API_GENERATION", None)
    api = str(api) if type(api) is int and 0 <= api <= 9999 else "Unknown"
    error = clean(arg.get("error"), 300) or "Describe the problem below."
    code = clean(arg.get("code"), 80)
    body = "\n".join(
        (
            "## Context",
            "Plugin: " + name,
            "Plugin version: " + plugin_version,
            "Source: " + source,
            "Framey version: " + version(getattr(host, "VERSION", "")),
            "Framey API: " + api,
            "Platform: " + platform,
            "Framey Python runtime: %d.%d.%d" % sys.version_info[:3],
            "",
            "## Problem",
            error + ("\n(" + code + ")" if code else ""),
            "",
            "## Steps to reproduce",
            "1. ",
            "2. ",
            "",
            "## Expected behavior",
            "Describe what you expected.",
            "",
            "## Actual behavior",
            "Describe what happened.",
        )
    )
    if source.startswith("Decky"):
        body += "\n\nDecky store browsing/static inspection only; the original package was not installed or executed by Framey."
    for _ in range(4):  # cleaned again before it is sent, so show what that leaves
        shown, body = body, clean(body, BODY_MAX, multiline=True)
        if shown == body:
            break
    repo = repository(host)
    return {
        "repository": repo,
        "title": clean("Framey: " + name + " problem", TITLE_MAX, words=False),
        "body": body,
        "diagnostics": diagnostic_excerpt(arg.get("diagnostics")),
        "notice": "Review and remove private details before sharing. No full logs are collected. Submit on GitHub only when you are ready."
        + (" Some text was left out because it may be private." if LEFT_OUT.search(body) else ""),
        "warning": ""
        if repo
        else "Framey's issue repository is unavailable. You can still copy your report.",
    }


def link(host, arg):
    arg = arg if isinstance(arg, dict) else {}
    title = arg.get("title")
    made = isinstance(title, str) and TITLE.fullmatch(title) is not None
    title = clean(title, TITLE_MAX, words=not made) or "Framey problem"
    body = clean(arg.get("body"), BODY_MAX, multiline=True)
    diagnostics = clean(arg.get("diagnostics"), DIAGNOSTICS_MAX, multiline=True)
    if diagnostics:
        body += "\n\n## Optional diagnostics\n" + diagnostics
    repo = repository(host)
    url = (
        repo + "/issues/new?" + urllib.parse.urlencode({"title": title, "body": body})
        if repo
        else ""
    )
    if not repo:
        code = "repository_missing"
        warning = "Framey's issue repository is unavailable. Copy the report to share later."
    elif len(url.encode("ascii")) > URL_MAX:
        code = "too_long"
        warning = "The report is too long for a browser link. Copy it and paste it into a new Framey issue."
    else:
        code = warning = ""
    return {
        "repository": repo,
        "title": title,
        "body": body,
        "url": None if code else url,
        "code": code,
        "warning": warning,
    }


async def how_it_went(host, step, arg):
    """A report about how a plugin did, and not about a problem of Framey: fy_test_report makes it."""
    try:
        return await getattr(host.use("fy_test_report"), step)(host, arg)
    except Exception as error:
        host.log("the report about a plugin was not made:", type(error).__name__)
        return {"error": "This report cannot be made right now.", "code": "unavailable"}


async def report_draft(host, arg=None):
    if isinstance(arg, dict) and "tried" in arg:
        return await how_it_went(host, "draft", arg)
    try:
        return draft(host, arg)
    except Exception:
        return {
            "error": "The report preview could not be prepared. No report was sent.",
            "code": "preview_unavailable",
        }


async def report_link(host, arg=None):
    try:
        return link(host, arg)
    except Exception:
        return {
            "error": "The report could not be prepared. No report was sent.",
            "code": "preview_unavailable",
        }


def link_opener(host):
    try:
        return host.use("fy_platform").LINK_OPENER
    except Exception:
        return "/usr/bin/xdg-open"  # Reports matter most when a part of Framey is missing.


async def in_steam(host, url):
    try:
        return await host.use("fy_links").in_steam(host, url)
    except Exception:
        return False


def browser_there(host):
    try:
        return host.use("fy_platform").has_browser()
    except Exception:
        return True  # Nobody knows, so it is tried.


async def browse(host, url):
    """Open url on the headset. "steam" or "browser" says where, else it is the code of what went wrong."""
    global _launching
    if _launching:
        return "opening"
    _launching = True
    try:
        if await in_steam(host, url):
            return "steam"
        if not browser_there(host):
            return "no_browser"
        process = await asyncio.create_subprocess_exec(
            link_opener(host),
            url,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ends = asyncio.create_task(process.wait())
        _running.add(ends)
        ends.add_done_callback(_running.discard)
        done, _ = await asyncio.wait((ends,), timeout=PATIENCE)
        return "browser_unavailable" if done and ends.result() != 0 else "browser"
    except Exception:
        return "browser_unavailable"
    finally:
        _launching = False


async def report_open(host, arg=None):
    if isinstance(arg, dict) and "tried" in arg:
        return await how_it_went(host, "send", arg)
    result = await report_link(host, arg)
    if not result.get("url"):
        return dict(
            result,
            error=result.get("warning") or result.get("error") or "Copy the report to share later.",
        )
    code = await browse(host, result["url"])
    if code in NOT_OPENED:
        return dict(result, error=NOT_OPENED[code], code=code)
    return dict(
        result,
        requested=True,
        in_steam=code == "steam",
        notice="Browser request sent. Framey cannot confirm the page opened. Review and submit on GitHub; Framey has not created an issue.",
    )


METHODS = {"report_draft": report_draft, "report_link": report_link, "report_open": report_open}
