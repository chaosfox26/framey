"""Every version of a plugin: which there are, and putting one in place. The same for each place a plugin comes from.

Front door, all for Framey's own window. versions_list says what one can choose; with {"page": True} the window gets the
page for it, which comes only then. versions_take installs a chosen one: newer, older, or the same again, put back clean.
versions_back goes to the other version that lies on this headset, without a connection.

Nothing is installed here. Each origin asks the part that installs its updates too, so every version passes the same
checks. A person who chooses an older one stays there: see fy_hold.
"""

import fy_hold
import fy_pkg
import fy_version_back as back
from fy_receipts import CatalogError, build_of, list_of, read_decky_receipt, read_receipt
from fy_update_base import changing
from fy_update_words import UpdateError

PAGE = "fy-home-versions.js"
KEPT = "kept"  # The key of the copy on this headset, when no list names that version.
FAILED = "That did not work. The plugin was left as it was."
UNKNOWN = "Choose one of your plugins, or one from the Store."
GONE = "This version is not offered any more. Look at the list again."
FROM_FILE = "It came from a file, so only the versions on this headset are known. A newer file brings a newer version."
HERE_ONLY = "Framey knows of this version only that it is on this headset."
NO_LIST = "Its list has no such plugin any more, so only the versions on this headset are shown."
OLDER_ONES = "There are older ones that Framey does not show."
DECKY_OFF = "Turn on Decky support under Settings to see its other versions."


class _Lists:
    """Framey's own list, and somebody's own one."""

    def __init__(self, host, pid, where):
        import fy_catalog_versions

        self.part, self.host, self.pid, self.where = fy_catalog_versions, host, pid, where

    async def rows(self, page):
        found = await self.part.listed(self.host, self.pid, self.where)
        return {**found, "note": found["note"] or (OLDER_ONES if found["cut"] else "")}

    async def take(self, row):
        key, identity = row["key"], row["identity"]
        return await self.part.take(self.host, self.pid, self.where, key, identity)


class _Decky:
    """Any of Decky's lists. Decky support reads the list and checks the package."""

    def __init__(self, host, pid, where):
        import fy_catalog

        self.methods, self.host, self.pid, self.where = fy_catalog.METHODS, host, pid, where

    async def _ask(self, method, **more):
        reply = await self.methods[method](self.host, {**self.where, "id": self.pid, **more})
        if reply.get("error"):
            error = CatalogError(reply.get("code", ""), reply["error"])
            error.more = {k: reply[k] for k in ("programs",) if k in reply}
            raise error
        return reply

    async def rows(self, page):
        reply = await self._ask("catalog_details")
        entry = reply["entry"]
        here = read_decky_receipt(self.host.PLUGINS / self.pid)
        why = ""
        if entry["installed"] and not entry["catalog_managed"]:
            why = "The plugin you have came from another place. Remove it first."
        elif reply["stale"]:
            why = "This is a saved list. Connect to the internet, then open this page again."
        rows = [
            {
                "key": x["hash"],
                "identity": x["identity"],
                "version": x["name"],
                "day": x["created"][:10],
                "notes": "",
                "test": bool((v := fy_pkg.parse_version(x["name"])) and v.prerelease),
                "fits": x["inspectable"] and not why,
                "why": why or ("" if x["inspectable"] else "The store has no package for it."),
            }
            for x in entry["versions"]
        ]
        rows = fy_hold.with_newest(rows)
        # The store may name one package twice. Then the newer row is the one that is here.
        note = OLDER_ONES if entry["versions_truncated"] else ""
        found = {"rows": rows, "note": note, "name": entry["name"], "entry": entry}
        return {**found, "here": here["hash"] if here else ""}

    async def take(self, row):
        found = await self.rows(1)
        now = next((x for x in found["rows"] if x["identity"] == row["identity"]), None)
        if not now:
            raise CatalogError("stale_catalog", GONE)
        if not now["fits"]:
            raise CatalogError("not_eligible", now["why"])
        # The yes to its programs from before counts, as long as this version needs no other one.
        agreed = (read_decky_receipt(self.host.PLUGINS / self.pid) or {}).get("programs")
        entry, programs = found["entry"], row.get("programs") or agreed or None
        reply = await self._ask(
            "catalog_import",
            identity=entry["identity"],
            version_identity=now["identity"],
            profile=1,
            confirm=True,
            **({"update": True} if entry["installed"] else {}),
            **({"programs": programs} if isinstance(programs, list) else {}),
        )
        return {**reply, "newest": now["newest"]}


class _GitHub:
    """The releases of the plugin's own project."""

    def __init__(self, host, pid):
        self.updates, self.pid = host.upd(), pid

    @staticmethod
    def _good(reply):
        if reply.get("error"):
            raise CatalogError(reply.get("code", ""), reply["error"])
        return reply

    async def rows(self, page):
        found, rows = self._good(await self.updates.versions(self.pid, page)), []
        for x in found["versions"]:
            # The list was read just now, so this comes from memory and asks nobody.
            notes = await self.updates.notes(self.pid, x["tag"]) if "note" not in found else {}
            rows.append(
                {
                    "key": x["tag"],
                    "identity": x["tag"],
                    "version": x["version"],
                    "day": x["published"][:10],
                    "notes": " ".join(notes.get("notes", "").split())[:600],
                    "test": x["prerelease"],
                    "fits": x["eligible"] or x["current"],
                    "why": "" if x["current"] else x["reason"],
                    "current": x["current"],
                }
            )
        note = (
            "Its maker publishes no versions, so only the newest code is here."
            if found.get("note")
            else ""
        )
        rows = [{**x, "newest": x["newest"] and page == 1} for x in fy_hold.with_newest(rows)]
        return {"rows": rows, "note": note, "more": found["more"]}

    async def take(self, row):
        """The same one again is a repair, which fetches exactly the commit that is here."""
        found = await self.rows(row.get("page") or 1)
        now = next((x for x in found["rows"] if x["key"] == row["key"]), None)
        if not now:
            raise CatalogError("stale_catalog", GONE)
        if now["current"]:
            reply = self._good(await self.updates.repair(self.pid))
        else:
            reply = self._good(await self.updates.install_version(self.pid, now["key"], True))
        if reply.get("current"):
            reply = {"ok": self.pid, "version": now["version"]}
        return {**reply, "newest": now["newest"]}


def _asked(host, arg):
    """The plugin, and the list that a page of the Store names for one that is not here."""
    arg = arg if isinstance(arg, dict) else {}
    pid, source = arg.get("id"), arg.get("source")
    if not host.ok_id(pid) or (source is not None and not isinstance(source, str)):
        raise CatalogError("bad_arg", UNKNOWN)
    installed = host.manifest(host.PLUGINS / pid)
    if not installed and not source:
        raise CatalogError("bad_arg", UNKNOWN)
    where = {k: arg[k] for k in ("source", "url") if k in arg} if source else {}
    return arg, pid, installed, where


def _origin(host, pid, installed, where):
    """Who knows its versions, or None and what to say then. An installed one is asked for where it came from."""
    folder = host.PLUGINS / pid
    if installed:
        if decky := read_decky_receipt(folder):
            return (_Decky(host, pid, decky["list"]), "") if decky["list"] else (None, FROM_FILE)
        if receipt := read_receipt(folder):
            return _Lists(host, pid, receipt["list"]), ""
        if host.upd() and host.source(installed)[0]:
            return _GitHub(host, pid), ""
        if not where:
            return None, FROM_FILE
    if where["source"].startswith("decky_"):
        return _Decky(host, pid, where), ""
    return _Lists(host, pid, where if where["source"] == "testing" else list_of(where)), ""


def _shown(row, **more):
    return {**{k: v for k, v in row.items() if k not in ("current", "withdrawn")}, **more}


def _own_row(version, **more):
    row = {
        "key": KEPT,
        "identity": KEPT,
        "version": version,
        "day": "",
        "notes": "",
        "newest": False,
    }
    return {
        **row,
        "test": False,
        "here": False,
        "kept": False,
        "fits": False,
        "why": HERE_ONLY,
        **more,
    }


def _place(rows, version, otherwise):
    """Where a version stands among the others, newest first; `otherwise` when some cannot be compared."""
    mine, theirs = fy_pkg.parse_version(version), [fy_pkg.parse_version(x["version"]) for x in rows]
    if not mine or not all(theirs):
        return otherwise
    return next((n for n, other in enumerate(theirs) if other <= mine), len(rows))


def _mark(host, pid, installed, rows, first):
    """Say which row is installed and which lies here from before, and add those that no list names."""
    folder, other = host.PLUGINS / pid, back.kept(host, pid) if installed else None
    builds = [
        build_of(folder),
        build_of(folder.with_name(".old-" + pid)) if other else "",
    ]
    versions = [
        installed.get("version", "") if installed else None,
        other["version"] if other else None,
    ]

    def place(n, named):
        """The row of the installed copy (0) or of the kept one (1). GitHub names versions, the lists name builds."""
        by_build = [x for x in rows if builds[n] and x["key"] == builds[n]]
        return by_build or [x for x in rows if named and x["version"] == versions[n]]

    named = not builds[0] or bool(rows and rows[0]["key"] == rows[0]["identity"])
    here = place(0, named)[:1] if installed else []
    there = [x for x in place(1, named)[:1] if x not in here] if other else []
    out = [
        # The kept one can always be used. What the list says about a withdrawn one stands there all the same.
        _shown(
            x, here=False, kept=True, fits=True, why=x.get("withdrawn", ""), worked=other["worked"]
        )
        if x in there
        else _shown(x, here=x in here, kept=False)
        for x in rows
    ]
    if installed and first and not here:
        out.insert(_place(out, versions[0], 0), _own_row(versions[0], here=True))
    if other and first and not there:
        beside = next((n for n, x in enumerate(out) if x["here"]), 0) + bool(other["older"])
        row = _own_row(other["version"], kept=True, fits=True, why="", worked=other["worked"])
        out.insert(_place(out, other["version"], beside), row)
    return out


async def _list(host, arg):
    if isinstance(arg, dict) and arg.get("page") is True:
        await host.send_part(PAGE)
        return {"ok": True}
    arg, pid, installed, where = _asked(host, arg)
    page = arg.get("more") if type(arg.get("more")) is int and 1 <= arg["more"] <= 100 else 1
    origin, note = _origin(host, pid, installed, where)
    found = {"rows": [], "note": note}
    try:
        with fy_hold.choosing(pid):
            found = await origin.rows(page) if origin else found
    except CatalogError as error:
        if not installed:
            raise
        found["note"] = {"not_found": NO_LIST, "runtime_unavailable": DECKY_OFF}.get(
            error.code, error.message
        )
    held = fy_hold.held(host, pid) if installed else None
    return {
        "id": pid,
        "name": installed["name"] if installed else found.get("name") or pid,
        "version": installed.get("version", "") if installed else "",
        "stays": held is not None,
        "note": found["note"],
        "more": page + 1 if found.get("more") else 0,
        "versions": _mark(host, pid, installed, found["rows"], page == 1),
    }


async def _take(host, arg):
    arg, pid, installed, where = _asked(host, arg)
    key, identity = arg.get("key"), arg.get("identity")
    if not all(isinstance(x, str) and x and x.isascii() for x in (key, identity)):
        raise CatalogError("bad_arg", GONE)
    if arg.get("kept") is True or key == KEPT:
        return await _back(host, {"id": pid})
    origin, _ = _origin(host, pid, installed, where)
    if not origin:
        raise CatalogError("bad_arg", GONE)
    with fy_hold.choosing(pid):
        reply = await origin.take(arg)
    if reply.get("ok") != pid:
        raise CatalogError("failed", FAILED)
    version = (host.manifest(host.PLUGINS / pid) or {}).get("version", "")
    _stay(host, pid, installed, version, reply.pop("newest"))
    return {**reply, "version": version}


def _stay(host, pid, installed, version, newest):
    """The newest one takes updates again. An older one stays. The same one again changes nothing about that."""
    try:
        if newest:
            if not installed or installed.get("version") != version:
                fy_hold.let_go(host, pid)
        elif not installed or installed.get("version") != version:
            fy_hold.hold(host, pid, version)
    except Exception as error:  # The version is in place. Its page shows whether it stays.
        host.log("plugin", pid, "whether it stays at this version was not saved:", error)


async def _back(host, arg):
    pid = _asked(host, {"id": arg.get("id")} if isinstance(arg, dict) else arg)[1]
    async with changing(host):
        return await back.go_back(host, pid)


def _method(run):
    async def answer(host, arg):
        try:
            return await run(host, arg)
        except (CatalogError, UpdateError, back.BackError) as error:
            return {**getattr(error, "more", {}), "error": error.message, "code": error.code}
        except Exception as error:
            host.log("versions of a plugin:", type(error).__name__, error)
            return {"error": FAILED, "code": "versions_failed"}

    return answer


METHODS = {
    "versions_list": _method(_list),
    "versions_take": _method(_take),
    "versions_back": _method(_back),
}
