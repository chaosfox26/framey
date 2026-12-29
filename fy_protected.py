"""Updates for plugins that own a root-installed part, such as Fan Control.

The loader downloads and verifies a signed release, swaps the user files and asks
the root-owned helper to install the rest. The privileged commands, trusted paths and
the publisher's identity are named at the top; the code reads them as host.NAME, so that
a test can replace them.

Finishing or undoing a half-done update (settle, run_helper) needs nothing but Python,
so it still works when the other update modules are broken. Only update() loads them.
"""

import asyncio
import io
import json
import os
import pathlib
import re
import subprocess
import tarfile
import tempfile
import urllib.parse

HELPER_S = 180
SUDO = ["sudo", "-n"]
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}
ETC = "/etc/"
KEYGEN = "/usr/bin/ssh-keygen"
PRINCIPAL = "framey-release"
HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
NOSETUP = (
    "Protected updater not set up: run Install / Update in the Framey App once "
    "(it asks for your password a single time)"
)
WRONG_FILE = "The download is not the file GitHub published, so nothing was installed. Try again."
BAD_SIGNATURE = "This package is not signed by Framey's publisher, so nothing was installed."
NO_KEY = (
    "Framey cannot check who made this update yet. Run Install / Update in the Framey App once."
)
UNREADABLE_TAG = (
    "The newest release has a version name Framey cannot read, so nothing was installed."
)
NO_PACKAGE = (
    "The newest release has no signed package, so nothing was installed. Tell the plugin's author."
)
REJECTED = (
    "The package does not match its release, so nothing was installed. Tell the plugin's author."
)
BROKEN = "Part of Framey is missing or damaged, so nothing was changed. Update Framey in Settings to repair it."
UNDONE = "The new version was not usable, so the previous version was restored."


def refused(code, message, detail=""):
    return {"error": message, "code": code, **({"detail": detail} if detail else {})}


def untar(host, data, top):
    def fill(stage):
        try:
            tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
        except tarfile.TarError:
            raise ValueError("not a tar.gz")
        n = total = 0
        with tf:
            for m in tf:
                n += 1
                parts = m.name.split("/")
                if (
                    n > host.ENTRIES
                    or m.name.startswith("/")
                    or "\\" in m.name
                    or len(parts) > host.DEPTH
                    or parts[0] != top
                    or any(x in ("", ".", "..") for x in parts)
                    or not (m.isreg() or m.isdir())
                    or m.issparse()
                    or m.size > host.ENTRY_MAX
                    or (m.isreg() and len(parts) < 2)
                ):
                    raise ValueError("package has unsafe or oversized entries")
                if m.isdir():
                    continue
                src = tf.extractfile(m)
                if src is None:
                    raise ValueError("package has unsafe or oversized entries")
                f = stage.joinpath(*parts[1:])
                f.parent.mkdir(parents=True, exist_ok=True)
                size = 0
                with src, f.open("wb") as out:
                    while chunk := src.read(65536):
                        size += len(chunk)
                        total += len(chunk)
                        if size > host.ENTRY_MAX or total > host.TOTAL_MAX:
                            raise ValueError("package too large unpacked")
                        out.write(chunk)
                if m.mode & 0o100:
                    f.chmod(0o755)

    return fill


def sane(host, h):
    return h.startswith(host.ETC) and os.path.normpath(h) == h and host.trusted(h)


def run_helper(host, p, arg):
    h = p["helper"]
    if not sane(host, h):
        return host.NOSETUP
    try:
        process = subprocess.Popen(
            host.SUDO + [h, arg],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=host.ENV,
        )
    except OSError:
        return host.NOSETUP
    stopped = False
    with process:
        try:
            out, _ = process.communicate(timeout=HELPER_S)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
                stopped = True
            except PermissionError:
                # It runs as root and cannot be stopped. Wait for it, so no second one starts beside it.
                pass
            out, _ = process.communicate()
    if stopped:
        return "The protected updater took longer than 3 minutes"
    out = out.decode("utf-8", "replace").strip()
    if process.returncode == 0:
        return ""
    if any(x in out for x in ("password is required", "not allowed", "may not run sudo")):
        return host.NOSETUP
    return "The protected updater failed (exit %d): %s" % (process.returncode, out[-200:])


def verify(host, data, sig, signers):
    ns = re.search(r'namespaces="([^",]+)', host.read(signers, 4096))
    if not ns or not sig or len(sig) > 8192:
        return "no usable signature or signing key"
    with tempfile.TemporaryDirectory() as t:
        f = pathlib.Path(t) / "sig"
        f.write_bytes(sig)
        try:
            r = subprocess.run(
                [
                    host.KEYGEN,
                    "-Y",
                    "verify",
                    "-f",
                    signers,
                    "-I",
                    host.PRINCIPAL,
                    "-n",
                    ns[1],
                    "-s",
                    str(f),
                ],
                input=data,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                env=host.ENV,
            )
        except (OSError, subprocess.TimeoutExpired):
            return "the signature check could not run"
    return "" if r.returncode == 0 else "not signed by the Framey publisher"


async def settle(host, pid, arg):
    try:
        m = host.manifest(host.PLUGINS / pid)
        p = host.priv(m)
        if not p:
            raise ValueError("the updated plugin.json is not valid")
    except Exception as e:
        try:
            host.restore(host.real(pid))
        except OSError:
            pass
        await host.reload(pid)
        host.log("protected update undone:", e)
        return refused("undone", UNDONE, "the updated plugin.json is not valid")
    err = await asyncio.to_thread(run_helper, host, p, arg)
    if not err and host.marker(p) != m.get("version"):
        err = "Partial update: the protected part reports %s, expected %s" % (
            host.marker(p) or "nothing",
            m.get("version"),
        )
    if err:
        return {"error": err if err.startswith("Partial") else "Partial update: " + err}
    await host.reload(pid, "update")
    await host.mark_current(pid, m.get("version", ""))
    return {"ok": pid, "version": m.get("version", "")}


async def update(host, pid, m, p, g, dest):
    try:
        import fy_update_base as base
        import fy_update_keep as keep
        import fy_update_words as words
    except Exception as e:
        host.log("protected update unavailable:", e)
        return refused("unavailable", BROKEN, "an update module could not be loaded")
    if pid in base.frozen_in(host.settings()):
        return refused("frozen", words.FROZEN)
    ctx = base.Context(host)
    try:
        ctx.require_no_checkout(pid, dest)
    except words.UpdateError as e:
        return refused(e.code, e.message)
    record = ctx.record(pid)
    signers = os.path.join(os.path.dirname(p["installed"]), "allowed_signers")
    if not sane(host, p["helper"]):
        return {"error": host.NOSETUP}
    if not host.trusted(signers):
        return refused("no_key", NO_KEY, "allowed_signers is missing or not owned by root")
    cur = base.parse_version(m.get("version", ""))
    name = g[1] + ".tar.gz"
    try:
        rel = await asyncio.to_thread(host.release, g[0], g[1])
        new = base.parse_version(rel["tag"])
        if not new or new.prerelease:
            return refused("bad_tag", UNREADABLE_TAG, rel["tag"])
        if cur and new <= cur:
            return {"current": True}
        urls = [rel["assets"].get(x) for x in (name, name + ".sig")]
        pre = "/%s/%s/releases/download/" % (g[0], g[1])
        if not all(
            u
            and urllib.parse.urlsplit(u).scheme == "https"
            and urllib.parse.urlsplit(u).hostname == "github.com"
            and urllib.parse.urlsplit(u).path.startswith(pre)
            for u in urls
        ):
            return refused("no_package", NO_PACKAGE, "no %s with a .sig" % name)
        data, sig = [
            await host.download(host.fetch, u, {"User-Agent": "Framey"}, host.HOSTS) for u in urls
        ]
        sha = await asyncio.to_thread(host.latest, g[0], g[1], rel["tag"])
    except Exception as e:
        said, detail = words.explain(e)
        return refused("download", said, detail)
    if len(data) > 5_000_000:
        return refused("too_large", words.TOO_LARGE, "package over 5 MB")
    digest = rel.get("digests", {}).get(name) or ""
    if digest.startswith("sha256:") and base.check_digest(data, digest) != "verified":
        return refused("digest_mismatch", WRONG_FILE, "sha256 differs from GitHub's")
    bad = await asyncio.to_thread(verify, host, data, sig, signers)
    if bad:
        return refused("signature", BAD_SIGNATURE, bad)
    src = host.read(host.PLUGINS / pid / ".source")

    def fill(stage):
        # Marked as Framey's from the start, so a cut-off unpack can be cleared away later.
        stage.mkdir()
        (stage / ".version").write_text(rel["tag"])
        untar(host, data, g[1])(stage)
        meta = json.loads((stage / "plugin.json").read_text())
        if not host.valid(meta) or meta.get("id") != pid:
            raise words.UpdateError("wrong_plugin", REJECTED, detail="a different plugin")
        version = base.parse_version(meta.get("version"))
        if version != new:
            raise words.UpdateError(
                "wrong_version", REJECTED, detail="version differs from the release"
            )
        if not host.priv(meta):
            raise words.UpdateError("not_protected", REJECTED, detail="no privileged entry")
        bad = host.gate(meta)
        if bad:
            raise words.UpdateError("incompatible", bad)
        base.write_records(
            stage,
            src,
            rel["tag"],
            {"kind": "release", "source": "%s/%s" % g[:2], "tag": rel["tag"], "commit": sha},
        )
        kept.release()

    kept = keep.KeptCopy(host, dest)

    async def swap():
        try:
            kept.set_aside()
            await asyncio.to_thread(host.stage_swap, pid, fill, dest, True)
        finally:
            kept.settle()

    try:
        async with base.changing(host):
            ctx.still(m, dest, record)
            if host.pending(pid):
                raise words.UpdateError("pending", words.PENDING)
            host.guard(host.PLUGINS / pid)
            await base.finish_transaction(swap())
            return await settle(host, pid, "update")
    except Exception as e:
        err = base.as_update_error(e)
        return refused(err.code, err.message, err.detail)
