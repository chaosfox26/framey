"""Says in plain English what went wrong with an update, and keeps the technical detail apart."""

import errno
import json
import re
import sys
import urllib.error
import zlib

CONFIRM = "Going back to %s keeps your settings and data, but this older version may not be able to read data saved by the newer one. Your current version is kept until you choose Keep this version."
CONFIRM_UNKNOWN = "Framey cannot compare %s with the version you have. Your settings and data are kept, but this version may not be able to read them. Your current version is kept until you choose Keep this version."
OLDER = "The newest version published is %s, which is older than your %s. Nothing was changed. To go back on purpose, choose it under Versions."
NOT_COMPARABLE = "The newest version published has no version number Framey can read, so it cannot be compared with your %s. Nothing was changed. Choose a version under Versions, or tell the plugin's author."
FORWARD_ONLY = "This plugin has a protected part that only moves forward. After an update you can use Restore previous version."
PROTECTED_UPDATE = "This plugin has a protected part, so it updates from its own Update button."
BECOMES_PROTECTED = "The new version wants a part that is installed as administrator. Framey only accepts that from a signed release, so nothing was changed. Use its author's own installer for this version."
PROTECTED_REPAIR = "This plugin has a protected part and cannot be repaired here. Run Install / Update in the Framey App."
LINKED = "This plugin is a link to a folder of your own, so Framey does not change it. Update that folder yourself."
CHECKOUT = "This plugin's folder is a git checkout, so Framey never replaces it and nothing was changed. Update it with git, or move the folder away and install the plugin again."
LINKED_CHECKOUT = "This plugin is a link to a git checkout of yours, so Framey never replaces it and nothing was changed. Update it with git. For the released version, remove the plugin here first (your folder stays), then install it again."
BAD_LINK = "This plugin is a link Framey cannot use. It must point to a folder inside your home folder, and not inside Framey's own folder."
NEEDS_CHANNEL = (
    "This is a test version. To install it, turn on Plugin test versions in Settings > Updates."
)
TEST_VERSION = (
    "This is a test version of Framey. To install it, turn on Test versions in Settings > Updates."
)
RIGHT_UNKNOWN = "A part of Framey is damaged, so it cannot tell whether this plugin needs administrator rights. Update or repair Framey first."
FROZEN = "This plugin is frozen. Unfreeze it first."
UNKNOWN_PLUGIN = "That plugin is not installed."
BAD_TAG = "Framey cannot read that version name. Choose a version from the list."
NO_SOURCE = "This plugin does not say where its updates come from."
NO_IDENTITY = "Framey does not know exactly which version this is, so it cannot repair it. Use Update to get a fresh copy."
PENDING = "An earlier update of this plugin is not finished. Finish it or restore the previous version first."
RESTORED = "The new version could not start, so the previous version was restored."
NOT_RESTORED = "The new version could not start, and the previous version could not be put back. Restart Framey, then choose Restore previous version."
NOT_RESET = "The plugin's settings could not be removed, so the reset did not finish."
UNCHANGED = " You still have the version you had."

RATE_LIMIT = "GitHub is limiting requests from this network (its rate limit). Try again in an hour."
NOT_FOUND = "GitHub could not find this. The project may be private, renamed or removed, or have no release yet."
SERVER = "GitHub is having problems. Try again later."
REFUSED = "GitHub refused the request. Try again later."
OFFLINE = "Framey could not reach GitHub. Check the headset's internet connection, then try again."
SLOW = "GitHub took too long to answer. Check the headset's internet connection, then try again."
FULL = "The headset's storage is full. Free some space, then try again."
DENIED = "Framey is not allowed to change its plugin folder. Restart the headset, then try again."
DAMAGED = "The download arrived damaged. Try again."
UNSAFE = "Framey refused the package because it is damaged or unsafe. Tell the plugin's author."
TOO_LARGE = "This download is larger than Framey allows, so nothing was installed. Tell the plugin's author."
REMOVED = "This plugin was removed while its new version was downloading, so nothing was installed."
CHANGED = "This plugin was changed while its new version was downloading, so nothing was installed. Try again."
RESTARTING = "Framey is restarting, so nothing was installed. Try again in a few seconds."
PANEL_CHANGING = "Framey's window is changing, so nothing was installed. Try again in a moment."
DROPPED = "The connection dropped during the download. Try again."
UNREADABLE = "GitHub sent an answer Framey could not read. Try again later."
NOT_A_PLUGIN = "This download is not a Framey plugin, so nothing was installed. Check where the plugin's updates come from."
UNTRUSTED = "The download led to an address Framey does not trust, so it was stopped."
BROKEN_PART = "Part of Framey is missing or damaged. Update Framey in Settings to repair it."
UNEXPECTED = "Something unexpected went wrong. Try again, and send a report if it keeps happening."

BY_CODE = {
    "timeout": SLOW,
    "network": OFFLINE,
    "blocked_address": UNTRUSTED,
    "redirect_blocked": UNTRUSTED,
    "too_large": TOO_LARGE,
    "bad_archive": DAMAGED,
    "digest": DAMAGED,
    "size": DAMAGED,
}
# framey.py and its downloader raise plain ValueErrors; these words tell them apart.
BY_TEXT = (
    ("too large", TOO_LARGE),
    ("closed early", DROPPED),
    ("unsafe", UNSAFE),
    ("reply from GitHub", UNREADABLE),
    ("redirected", UNTRUSTED),
    ("unavailable", BROKEN_PART),
)
PATH = re.compile(r"(?:/[^\s/:'\"]+){2,}/?")


class UpdateError(Exception):
    """A problem with a message ready to show. The cause, if any, goes in detail."""

    def __init__(self, code, message, stage=None, detail=""):
        super().__init__(message)
        self.code, self.message, self.stage = code, str(message)[:300], stage
        self.detail = technical(detail) if detail else ""


def technical(cause):
    """The cause for a report: no folder paths, because they can name a person."""
    if isinstance(cause, urllib.error.HTTPError):
        return "HTTP %d" % cause.code
    if isinstance(cause, urllib.error.URLError):
        reason = cause.reason
        cause = reason if isinstance(reason, BaseException) else "URLError: %s" % reason
    if isinstance(cause, OSError) and cause.errno:
        name = errno.errorcode.get(cause.errno, str(cause.errno))
        cause = "%s %s: %s" % (type(cause).__name__, name, cause.strerror)
    elif isinstance(cause, BaseException):
        cause = "%s: %s" % (type(cause).__name__, cause)
    return PATH.sub("(path)", str(cause))[:300]


def is_rate_limit(e):
    return isinstance(e, urllib.error.HTTPError) and (
        e.code == 429
        or e.code == 403
        and e.headers is not None
        and e.headers.get("X-RateLimit-Remaining") == "0"
    )


def _is(e, module, name):
    """Is `e` such an error? Asked without loading the module: where it is not loaded, nothing can raise its errors."""
    return isinstance(e, getattr(sys.modules.get(module), name, ()))


def _said(e):
    if is_rate_limit(e):
        return RATE_LIMIT
    if isinstance(e, urllib.error.HTTPError):
        return NOT_FOUND if e.code == 404 else SERVER if e.code >= 500 else REFUSED
    if isinstance(e, ConnectionError) or _is(e, "http.client", "IncompleteRead"):
        return DROPPED
    if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
        return SLOW
    if isinstance(e, urllib.error.URLError):
        return OFFLINE
    if isinstance(e, (zlib.error, EOFError)) or _is(e, "zipfile", "BadZipFile"):
        return DAMAGED
    if isinstance(e, OSError):
        if e.errno in (errno.ENOSPC, errno.EDQUOT):
            return FULL
        if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            return DENIED
    code = getattr(e, "code", None)
    if code in BY_CODE:
        return BY_CODE[code]
    if type(e).__name__ == "PkgError":
        return str(e)[:1].upper() + str(e)[1:] + "." if code == "platform" else UNSAFE
    if isinstance(e, json.JSONDecodeError):
        return UNREADABLE
    return next((said for part, said in BY_TEXT if part in str(e)), UNEXPECTED)


def package_problem(said, code=""):
    """framey.py's short verdict on a package, as an error to show. Coded ones are already plain."""
    if code:
        return UpdateError(code, said)
    shown = UNSAFE
    if "zip over" in said or "too large" in said:
        shown = TOO_LARGE
    elif said in ("no plugin.json", "bad plugin id"):
        shown = NOT_A_PLUGIN
    return UpdateError("bad_package", shown, detail=said)


def explain(e):
    """(what to show, technical detail) for any error."""
    if isinstance(e, UpdateError):
        return e.message, e.detail
    return _said(e), technical(e)
