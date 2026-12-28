"""Downloads the extra program a plugin declares, after checking it is the declared one."""

import importlib
import inspect
import urllib.parse

from fy_update_base import (
    TAG,
    check_digest,
    is_link,
    loads,
    read_text,
    safe,
)
from fy_update_check import release_by_tag
from fy_update_words import (
    BROKEN_PART,
    LINKED,
    TOO_LARGE,
    UpdateError,
)

HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
STAGES = ("check", "download", "verify", "unpack")
SIZE_MAX = 20_000_000
INTEGRITY = "integrity check, not a signature"


class Companions:
    """Companion downloads. They never run as root."""

    def __init__(self, ctx):
        self.ctx, self.host = ctx, ctx.host

    def pkg(self):
        if hasattr(self.host, "pkg"):
            return self.host.pkg
        try:
            return importlib.import_module("fy_pkg")
        except ImportError:
            return None

    @safe
    async def fetch(self, pid, name):
        host = self.host
        if is_link(host.plugin_dir(pid)):
            raise UpdateError("bad_link", LINKED)
        m, _, g = self.ctx.plugin(pid)
        pkg = self.pkg()
        if pkg is None:
            raise UpdateError("unavailable", BROKEN_PART)
        spec = (
            next((c for c in pkg.companions(m) if c.get("name") == name), None)
            if isinstance(name, str)
            else None
        )
        if not spec:
            raise UpdateError(
                "unknown_companion",
                "This plugin offers no extra program with that name for this headset.",
            )
        job = self.ctx.job(pid, STAGES)
        asset = await self.ctx.run(job, "check", self.find_asset, g, m, spec)
        data = await self.ctx.run(job, "download", self.download, asset[0], job)
        state = await self.ctx.run(job, "verify", self.verify_asset, data, asset[1], spec)
        out = host.HOME / ".local" / "share" / "framey" / pid / "bin"
        res = await self.ctx.run(job, "unpack", pkg.install_companion, data, spec, out)
        folder = out / ("%s-%s" % (spec["name"], spec.get("version", "")))
        ex = (res or {}).get("exec") or []
        path = folder / ex[0] if ex else folder
        return {
            "ok": name,
            "path": str(path),
            "digest": state if state == "verified" else "no digest published",
            "note": INTEGRITY,
        }

    def find_asset(self, g, m, spec):
        host = self.host
        tags = []
        ident = read_text(host.plugin_dir(m["id"]) / ".identity.json", 4096)
        try:
            t = loads(ident).get("tag") if ident else None
        except ValueError:
            t = None
        for x in (t, "v" + m.get("version", ""), m.get("version", "")):
            if isinstance(x, str) and TAG.fullmatch(x) and x not in tags:
                tags.append(x)
        for tag in tags:
            r = release_by_tag(host, g, tag)
            hit = r["assets"].get(spec["asset"]) if r else None
            if hit:
                parts = urllib.parse.urlsplit(hit[0])
                if (
                    parts.scheme == "https"
                    and parts.hostname == "github.com"
                    and parts.path.startswith("/%s/%s/releases/download/" % (g[0], g[1]))
                ):
                    return hit
                raise UpdateError(
                    "bad_asset",
                    "This extra program is not kept in the plugin's own GitHub project, so it was not downloaded.",
                )
        raise UpdateError(
            "no_asset",
            "This release is missing the extra program %s. Tell the plugin's author."
            % spec["asset"],
        )

    def download(self, url, job):
        fn = self.host.fetch
        try:
            takes = "progress" in inspect.signature(fn).parameters
        except (TypeError, ValueError):
            takes = False
        data = (
            fn(url, {"User-Agent": "Framey"}, HOSTS, SIZE_MAX, progress=job.progress)
            if takes
            else fn(url, {"User-Agent": "Framey"}, HOSTS, SIZE_MAX)
        )
        if len(data) > SIZE_MAX:
            raise UpdateError("too_large", TOO_LARGE)
        return data

    def verify_asset(self, data, digest, spec):
        state = check_digest(data, digest)
        if state == "mismatch":
            raise UpdateError(
                "digest_mismatch",
                "The download is not the file GitHub published, so it was not installed. Try again.",
            )
        want = str(digest).partition(":")[2].lower()
        if (
            state == "verified"
            and isinstance(spec.get("sha256"), str)
            and spec["sha256"].lower() != want
        ):
            raise UpdateError(
                "digest_mismatch",
                "The file on GitHub is not the one this plugin asks for, so it was not installed. Tell its author.",
            )
        return state
