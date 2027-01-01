"""The older versions of a plugin on Framey's own list or on somebody's own one.

They stand in a small file beside the list, versions/ID.json, because older Framey versions refuse a whole list with a
field that they do not know. It is fetched only when somebody opens the page of versions, or chooses one. Each version is
checked exactly as an entry of the list is, with its own commit, limits, fingerprint and rights.

Front door: listed gives the rows for the page, take installs the chosen one.
"""

import hmac
import os
import re
from pathlib import Path

import fy_catalog
import fy_hold
import fy_pkg
from fy_catalog_format import (
    CatalogError,
    clean_text,
    decode_json,
    fingerprint,
    parse_entry,
    visible,
)
from fy_catalog_install import install_package

FILE_MAX = 65536
MOST = 40  # Versions of one plugin that are read.
NOTES_MAX = 300
DAY = re.compile(r"\d{4}-\d\d-\d\d")
# What a version says itself. All else, such as the name and the project, is the plugin's own.
OWN_KEYS = ("version", "updated", "platform", "api", "framey", "artifact", "administrator")
MORE = ("notes", "withdrawn")
CHANGED = "This version is not on the list any more, or was changed. Look at the list again."
UNREADABLE = "The list of older versions cannot be read, so only the newest one is shown."
SILENT = "Older ones could not be fetched. Check the Wi-Fi, then open this page again."


def address(source, pid):
    """The file beside the list."""
    return source["url"].rpartition("/")[0] + "/versions/" + pid + ".json"


def _version(raw, entry):
    """One row of the file as a checked entry of its own, with what only this file says."""
    if not isinstance(raw, dict):
        raise CatalogError("bad_catalog", "A version is not an object")
    must_know = raw.get("must_know", [])
    whole = {
        **{k: v for k, v in entry.items() if k not in (*OWN_KEYS, "supported", "source")},
        **{k: raw[k] for k in OWN_KEYS if k in raw},
        "source": {**entry["source"], "commit": raw.get("commit")},
        "must_know": [x for x in must_know if x not in MORE] if type(must_know) is list else 0,
    }
    notes, gone = raw.get("notes", ""), raw.get("withdrawn", "")
    if gone is True:
        gone = "Its maker withdrew it."
    return {
        "entry": parse_entry(whole),
        "notes": clean_text(notes, NOTES_MAX, "notes"),
        "withdrawn": clean_text(gone, NOTES_MAX, "withdrawn"),
    }


def read_versions(data, entry, log):
    """The rows of the file, each checked, and whether there are more than Framey reads. A row that is wrong is left out alone."""
    raw = decode_json(data, FILE_MAX)
    source = entry["source"]
    about = {"id": entry["id"], "repository": source["repository"], "path": source["path"]}
    if (
        not isinstance(raw, dict)
        or raw.get("schema") != 1
        or {"path": "", **raw, **about} != {"path": "", **raw}
        or not isinstance(raw.get("versions"), list)
    ):
        raise CatalogError("bad_catalog", UNREADABLE)
    found = []
    for row in raw["versions"][:MOST]:
        try:
            found.append(_version(row, entry))
        except CatalogError as error:
            log("a version of", entry["id"], "was left out:", error.message)
    return found, len(raw["versions"]) > MOST


async def _beside(host, source, entry):
    """What read_versions gives, and what to say when it could not be had. No file means that there are no older ones."""
    log, note = host.log, ""
    try:
        data = await fy_catalog.service(host).fetch(address(source, entry["id"]), FILE_MAX)
        return *read_versions(data, entry, log), note
    except CatalogError as error:
        if error.code != "not_there":
            log("the older versions of", entry["id"], "are not read:", error.message)
            note = UNREADABLE if error.code == "bad_catalog" else SILENT
    except Exception as error:
        log("the older versions of", entry["id"], "are not here:", error)
        note = SILENT
    return [], False, note


async def _entries(host, where, pid):
    """The plugin on its list, all its versions with the newest first, what is known of them, and why nothing can be
    installed. Two rows for one commit are one version, and the first counts."""
    service = fy_catalog.service(host)
    catalog, status = await service.catalog(where)
    source = status["source"]
    shown = [x for x in catalog["plugins"] if x["id"] == pid and x["kind"] == "plugin"]
    entry = next((x for x in shown if visible(x, source)), None)
    if entry is None:
        raise CatalogError("not_found", service.not_listed(pid, status))
    beside, more, note = await _beside(host, source, entry)
    newest, rows = {"entry": entry, "notes": "", "withdrawn": ""}, {}
    for row in beside:
        commit = row["entry"]["source"]["commit"]
        if commit == entry["source"]["commit"]:
            newest["notes"] = row["notes"]  # Of the newest one the file only says what is new.
        elif visible(row["entry"], source):
            rows.setdefault(commit, row)
    return source, [newest, *rows.values()], {"note": note, "cut": more}, status["hold"]


def _row(service, source, row, hold):
    """What the page shows of one version. "why" says why it cannot be chosen."""
    entry = row["entry"]
    shown = service.row(entry, source)
    day = DAY.match(entry["updated"])
    why = row["withdrawn"] or shown["reason"] or (hold or {}).get("message", "")
    return {
        "key": entry["source"]["commit"],
        "identity": fingerprint(source, {**entry, "withdrawn": row["withdrawn"]}),
        "version": entry["version"],
        "day": day.group() if day else "",
        "notes": row["notes"],
        "test": bool(fy_pkg.parse_version(entry["version"]).prerelease),
        "fits": not why,
        "why": why,
        "withdrawn": row["withdrawn"],
    }


async def listed(host, pid, where):
    """{"rows", "note", "cut"} for the page; "cut" when there are more. Call it while the version is being chosen: see fy_hold.choosing."""
    service = fy_catalog.service(host)
    source, found, about, hold = await _entries(host, where, pid)
    rows = fy_hold.with_newest([_row(service, source, x, hold) for x in found])
    return {"rows": rows, **about, "name": found[0]["entry"]["name"]}


async def take(host, pid, where, key, identity):
    """Install the version that the person saw. It is looked up anew: it may have been withdrawn meanwhile."""
    service = fy_catalog.service(host)
    with service.jobs.track(pid, "install") as job:
        job.listen()
        update = os.path.lexists(Path(host.PLUGINS) / pid)
        source, found, _, hold = await job.wait(_entries(host, where, pid))
        rows = fy_hold.with_newest([_row(service, source, x, hold) for x in found])
        chosen, shown = next(
            (both for both in zip(found, rows, strict=True) if both[1]["key"] == key), (None, None)
        )
        if not shown or not hmac.compare_digest(shown["identity"], identity):
            raise CatalogError("stale_catalog", CHANGED)
        if not shown["fits"]:
            raise CatalogError("not_eligible", shown["why"])
        row = service.row(chosen["entry"], source)
        result = await install_package(host, row, job, update)
    return {**result, "job": job.number, "newest": shown["newest"]}
