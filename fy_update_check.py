"""Finds out which versions of a plugin or of Framey exist, and which may be chosen."""

import asyncio
import base64
import urllib.error

from fy_update_base import (
    LOADER,
    SHA,
    TAG,
    as_update_error,
    changing,
    clean_text,
    frozen_in,
    is_link,
    is_pre,
    is_protected,
    loads,
    parse_version,
    safe,
)
from fy_update_words import (
    BAD_TAG,
    BROKEN_PART,
    CONFIRM,
    CONFIRM_UNKNOWN,
    FORWARD_ONLY,
    FROZEN,
    LINKED,
    NEEDS_CHANNEL,
    PROTECTED_UPDATE,
    TEST_VERSION,
    UpdateError,
    is_rate_limit,
)

NOTES_MAX, PAGE, CACHE_MAX, TTL = 8000, 10, 16, 300


def parse_release(j):
    if not isinstance(j, dict) or j.get("draft"):
        return None
    tag = j.get("tag_name")
    if not (isinstance(tag, str) and TAG.fullmatch(tag)):
        return None
    url, commit = j.get("html_url"), j.get("target_commitish")
    assets = {}
    for a in (j.get("assets") if isinstance(j.get("assets"), list) else [])[:100]:
        if (
            isinstance(a, dict)
            and isinstance(a.get("name"), str)
            and isinstance(a.get("browser_download_url"), str)
        ):
            assets[a["name"]] = (
                a["browser_download_url"],
                a["digest"] if isinstance(a.get("digest"), str) else "",
            )
    return {
        "tag": tag,
        "version": tag[1:] if tag[:1] == "v" else tag,
        "prerelease": bool(j.get("prerelease")) or is_pre(tag),
        "published": clean_text(j.get("published_at"), 40),
        "body": clean_text(j.get("body"), NOTES_MAX),
        "url": url
        if isinstance(url, str) and url.startswith("https://github.com/") and len(url) <= 300
        else "",
        "commit": commit if isinstance(commit, str) and SHA.fullmatch(commit) else "",
        "assets": assets,
    }


def release_by_tag(host, g, tag):
    """One published release, or None when GitHub has no release for this tag."""
    try:
        return parse_release(host.api_json("%s/%s/releases/tags/%s" % (g[0], g[1], tag)))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def is_prerelease(host, g, tag):
    """True when the tag says so, or when GitHub marks a plain-looking tag as a prerelease."""
    if is_pre(tag):
        return True
    release = release_by_tag(host, g, tag)
    return bool(release and release["prerelease"])


def manifest_of(host, g, sha):
    """The plugin.json of that commit, or None when it is not usable."""
    j = host.api_json("%s/%s/contents/plugin.json?ref=%s" % (g[0], g[1], sha))
    meta = loads(base64.b64decode(j["content"]).decode("utf-8"))
    return meta if isinstance(meta, dict) and isinstance(meta.get("version", ""), str) else None


class Releases:
    """Release lists and notes from GitHub, kept in memory for five minutes."""

    def __init__(self, ctx):
        self.ctx, self.host = ctx, ctx.host
        self.cache = {}

    async def page(self, g, page):
        key = (g[0], g[1], page)
        now = self.host.mono()
        hit = self.cache.get(key)
        if hit and now - hit[0] < TTL:
            return hit[1], hit[2]
        raw = await asyncio.to_thread(
            self.host.api_json, "%s/%s/releases?per_page=%d&page=%d" % (g[0], g[1], PAGE, page)
        )
        if not isinstance(raw, list):
            raise ValueError("unexpected reply from GitHub")
        rows = [r for r in map(parse_release, raw[:PAGE]) if r]
        more = len(raw) >= PAGE
        while len(self.cache) >= CACHE_MAX:
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = (now, rows, more)
        return rows, more

    def source_of(self, pid):
        if pid == "_loader":
            return None, LOADER, self.host.VERSION
        m, _, g = self.ctx.plugin(pid)
        return m, g, m.get("version", "")

    @safe
    async def versions(self, pid, page=1):
        host = self.host
        m, g, curver = self.source_of(pid)
        page = (
            page if isinstance(page, int) and not isinstance(page, bool) and 1 <= page <= 100 else 1
        )
        prot = is_protected(m)
        frozen = pid in frozen_in(host.settings())
        linked = pid != "_loader" and is_link(host.plugin_dir(pid))
        installed = self.ctx.loader_sha() if pid == "_loader" else self.ctx.sha(pid)
        cur = parse_version(curver)
        own = pid == "_loader"
        stable = (self.ctx.loader_channel() if own else self.ctx.channel()) != "prerelease"
        try:
            rows, more = await self.page(g, page)
            missing = page == 1 and not rows
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            missing = True
        if missing:
            sha = await asyncio.to_thread(host.latest, g[0], g[1], g[2] if len(g) > 2 else "HEAD")
            reason = (
                PROTECTED_UPDATE
                if prot
                else "Installed"
                if sha == installed
                else FROZEN
                if frozen
                else LINKED
                if linked
                else ""
            )
            row = {
                "tag": sha,
                "version": sha[:7],
                "commit": sha,
                "prerelease": False,
                "published": "",
                "label": "",
                "current": sha == installed,
                "compat": {"badge": "unknown", "msg": ""},
                "downgrade": False,
                "eligible": not reason and pid != "_loader",
                "reason": reason,
            }
            return {
                "versions": [row],
                "more": False,
                "note": "No releases are published: showing the latest commit only; version history is unavailable",
            }
        out = []
        for r in rows:
            v = parse_version(r["tag"])
            down = bool(v and cur and v < cur)
            now_ = bool(v and cur and v == cur)
            reason = ""
            if prot:
                reason = FORWARD_ONLY if down else PROTECTED_UPDATE
            elif v is None:
                reason = "Unrecognised version tag"
            elif now_:
                reason = "Installed: use Repair to reinstall it"
            elif frozen:
                reason = FROZEN
            elif linked:
                reason = LINKED
            elif r["prerelease"] and stable:
                reason = (
                    TEST_VERSION if own else "Prerelease: switch the channel to Prerelease first"
                )
            compat = {"badge": "unknown", "msg": "Checked before install"}
            if now_ and m is not None:
                bad = host.gate(m)
                compat = {"badge": "unknown" if bad else "ok", "msg": bad}
            out.append(
                {
                    "tag": r["tag"],
                    "version": r["version"],
                    "commit": r["commit"],
                    "prerelease": r["prerelease"],
                    "published": r["published"],
                    "label": self.ctx.label(r["prerelease"]),
                    "current": now_,
                    "compat": compat,
                    "downgrade": down,
                    "eligible": not reason,
                    "reason": reason,
                }
            )
        return {"versions": out, "more": more}

    @safe
    async def notes(self, pid, tag):
        if not (isinstance(tag, str) and TAG.fullmatch(tag)):
            raise UpdateError("bad_tag", BAD_TAG)
        _, g, _ = self.source_of(pid)
        for (o, r, _), (_, rows, _) in list(self.cache.items()):
            if (o, r) == (g[0], g[1]):
                for x in rows:
                    if x["tag"] == tag:
                        return {"notes": x["body"], "url": x["url"]}
        r = await asyncio.to_thread(release_by_tag, self.host, g, tag)
        return {"notes": r["body"] if r else "", "url": r["url"] if r else ""}

    async def manifest_at(self, g, sha):
        try:
            return await asyncio.to_thread(manifest_of, self.host, g, sha)
        except Exception:
            return None

    def resolve(self, g, tag):
        """The exact commit behind a chosen version, if this channel may install it."""
        if SHA.fullmatch(tag):
            return tag
        if self.ctx.channel() != "prerelease" and is_prerelease(self.host, g, tag):
            raise UpdateError("prerelease", NEEDS_CHANNEL)
        return self.host.latest(g[0], g[1], tag)

    def probe(self, m):
        host = self.host
        g, _ = host.source(m)
        if not g:
            return {"state": "none", "latest": ""}
        if is_protected(m):
            tag = host.release(g[0], g[1])["tag"]
            new, cur = parse_version(tag), parse_version(m.get("version", ""))
            if not new:
                raise ValueError("unrecognised release tag " + tag)
            return {"state": "update" if cur is None or new > cur else "current", "latest": tag}
        return self._compared(m, g)

    def newest(self, m, g):
        """Whether a plugin's project has newer code than the copy here.

        Older code is no update, but Versions still offers it.
        """
        found = self._compared(m, g)
        return {"state": found["state"], "latest": found["latest"]}

    def _compared(self, m, g):
        """The same, with the version number the project gives, or an empty one when it cannot be read."""
        sha, version = self.host.latest(*g), ""
        if sha != self.ctx.sha(m["id"]):
            try:
                version = (manifest_of(self.host, g, sha) or {}).get("version", "")
            except Exception as e:
                if is_rate_limit(e):
                    raise
        state = self.ctx.plugin_state(m, version, sha)
        return {
            "state": "update" if state == "update" else "current",
            "latest": sha[:7],
            "version": version,
        }


class LoaderVersions:
    """Framey's own releases. Installing one stays in framey.py, so it works without this module."""

    def __init__(self, ctx, record):
        self.ctx, self.host, self.record = ctx, ctx.host, record

    async def candidate(self, channel=None):
        host = self.host
        ch = self.ctx.loader_channel(channel)
        try:
            if ch == "stable":
                r = parse_release(
                    await asyncio.to_thread(host.api_json, "%s/%s/releases/latest" % LOADER)
                )
            else:
                raw = await asyncio.to_thread(
                    host.api_json, "%s/%s/releases?per_page=%d" % (LOADER + (PAGE,))
                )
                found = [x for x in map(parse_release, raw if isinstance(raw, list) else []) if x]
                known = [x for x in found if parse_version(x["tag"])]
                r = max(
                    known, key=lambda x: parse_version(x["tag"]), default=next(iter(found), None)
                )
            if not r:
                raise ValueError("unexpected reply from GitHub")
            sha = await asyncio.to_thread(host.latest, LOADER[0], LOADER[1], r["tag"])
        except Exception as e:
            err = as_update_error(e)
            code = "rate_limit" if is_rate_limit(e) else err.code
            return {"error": err.message, "code": code, "detail": err.detail, "channel": ch}
        return {
            "tag": r["tag"],
            "commit": sha,
            "prerelease": r["prerelease"],
            "published": r["published"],
            "label": "Test version"
            if r["prerelease"] and self.ctx.tests_framey()
            else self.ctx.label(r["prerelease"]),
            "channel": ch,
            "notes": r["body"][:600],
        }

    def allowed(self, cand, confirm=False):
        if not isinstance(cand, dict) or not cand.get("tag"):
            return {"error": "Choose a Framey version from the list first.", "code": "no_candidate"}
        if cand.get("prerelease") and self.ctx.loader_channel() != "prerelease":
            return {"error": TEST_VERSION, "code": "prerelease"}
        new, cur = parse_version(cand["tag"]), parse_version(self.host.VERSION)
        if (new is None or (cur and new < cur)) and not confirm:
            return {"confirm": (CONFIRM if new else CONFIRM_UNKNOWN) % cand["tag"]}
        return None

    async def pick(self, confirm=False):
        """What an ordinary update installs: its tag and commit. Without a commit: why not."""
        cand = await self.candidate()
        if cand.get("error"):
            return {"error": cand["error"]}
        picked = {"tag": cand["tag"], "commit": cand["commit"]}
        return self.allowed(cand, confirm) or picked

    @safe
    async def install(self, tag, confirm):
        host = self.host
        if not (isinstance(tag, str) and TAG.fullmatch(tag)) or SHA.fullmatch(tag):
            raise UpdateError("bad_tag", BAD_TAG)
        fn = getattr(host, "install_loader", None)
        if not fn:
            raise UpdateError("unavailable", BROKEN_PART)
        sha = await asyncio.to_thread(host.latest, LOADER[0], LOADER[1], tag)
        pre = await asyncio.to_thread(is_prerelease, host, LOADER, tag)
        cand = {"tag": tag, "commit": sha, "prerelease": pre}
        verdict = self.allowed(cand, confirm)
        if verdict:
            return verdict
        async with changing(host):
            return await fn(tag, sha)

    @safe
    async def check(self):
        cand = await self.candidate()
        if cand.get("error"):
            return {"loader": {"state": "error", "msg": cand["error"]}}
        stored = self.ctx.loader_state(cand)
        state = "current" if stored == "current" else "update"
        commit = self.ctx.loader_sha()[:7]
        tag = cand["tag"] if state == "current" else ""
        installed = {
            "version": self.host.VERSION,
            "commit": commit,
            "tag": tag,
        }
        loader = {
            "state": state,
            "latest": cand["tag"],
            "installed": tag or commit,
            "candidate": {
                k: cand[k] for k in ("tag", "commit", "prerelease", "published", "label", "channel")
            },
            "downgrade": stored == "downgrade",
            "channel_fallback": self.ctx.pref("channel") == "prerelease"
            and self.ctx.loader_channel() != "prerelease",
        }
        if state == "update":
            loader["notes"] = cand["notes"]
        try:
            s = self.record.store(lambda u: u["loader"].update(tag=cand["tag"], state=stored))
            await self.record.notify(s)
            await self.record.push(s)
        except Exception as e:
            self.host.log("loader check bookkeeping failed:", e)
        return {"loader": loader, "candidate": loader["candidate"], "installed": installed}
