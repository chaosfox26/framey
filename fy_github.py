"""Questions to GitHub about any repository. framey.py asks about its own newest release by itself."""

import json
import re
import socket
import urllib.error
import urllib.parse


def api(host, path):
    return host.fetch(
        "https://api.github.com/repos/" + path,
        {"Accept": "application/vnd.github+json", "User-Agent": "Framey"},
    )


def api_json(host, path):
    return json.loads(host.api(path))


def latest(host, owner, repo, ref):
    t = (
        host.fetch(
            "https://api.github.com/repos/%s/%s/commits/%s"
            % (owner, repo, urllib.parse.quote(ref, safe="/")),
            {"Accept": "application/vnd.github.sha", "User-Agent": "Framey"},
        )
        .decode("ascii", "replace")
        .strip()
    )
    if not host.SHA.fullmatch(t):
        raise ValueError("unexpected reply from GitHub")
    return t


def release(host, owner, repo):
    try:
        j = json.loads(host.api("%s/%s/releases/latest" % (owner, repo)))
        tag = j["tag_name"]
        if not (isinstance(tag, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,64}", tag)):
            raise ValueError
        ok = [
            a
            for a in j.get("assets", [])
            if isinstance(a.get("name"), str) and isinstance(a.get("browser_download_url"), str)
        ]
        assets = {a["name"]: a["browser_download_url"] for a in ok}
        digests = {a["name"]: a["digest"] for a in ok if isinstance(a.get("digest"), str)}
        body = j.get("body") if isinstance(j.get("body"), str) else ""
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("unexpected reply from GitHub")
    return {"tag": tag, "assets": assets, "digests": digests, "notes": body[:600]}


def why(e):
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 429 or (e.code == 403 and e.headers.get("X-RateLimit-Remaining") == "0"):
            return "GitHub rate limit reached, try again later"
        return (
            "not found on GitHub (no release yet, private, or renamed)"
            if e.code == 404
            else "GitHub answered HTTP %d" % e.code
        )
    if isinstance(e, urllib.error.URLError):
        return "network error: %s" % e.reason
    if isinstance(e, (TimeoutError, socket.timeout)):
        return "timed out: " + (str(e) or "no answer from GitHub")
    return str(e) or type(e).__name__
