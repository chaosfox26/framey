"""Decides which programs of a Decky package may run on this headset, and brings the ones it lacks.

look() reads a package and says what may stay, what has to be fetched, and why it is refused.
fetch() brings what is missing and checks it, place() puts it into the plugin's folder.
programs.json is the list a person made by reading: which program stands in for a PC one, and which
PC ones a plugin does without. It goes by fingerprint, so a plugin's update keeps working as long as
its program is the same.
"""

import asyncio
import hashlib
import json
import os
import re
import shutil
import zipfile
import zlib
from pathlib import Path
from urllib.parse import urlsplit

import fy_net
from fy_catalog import CatalogError, finish

from . import headers, package, scripts

# The one switch for downloading programs. False refuses every plugin that needs one, and says so.
FETCHING = True

LIST = Path(__file__).with_name("programs.json")
LIST_MAX = 65536
# The question has to show every program whole: how many, and how long their names and hosts may be.
NAMED_MAX, NAME_MAX, HOST_MAX = 3, 40, 60
# Letters of the whole sentence in frontend/store.js. More has no room in the smallest window. No plugin of the
# 121 in the Decky Store names more than one program (December 2026).
SAID_MAX = 136
LEFT_MAX = 64
# The compat folder reads the last four: "env" keeps the program small, "quiet" keeps what it prints
# out of the plugin's log, because that can be a login, "fails" has words for its exit codes, and
# "started_by" names the plugin's own scripts that become this program.
OF_PLUGIN = ("settings", "started_by")
RECORDED = ("path", "name", "url", "sha256", "was", *OF_PLUGIN, "env", "quiet", "fails")
HERE = ("ELF", "aarch64")
PC = (("ELF", "x86_64"), ("ELF", "x86"), ("PE", "unknown"))
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]{0,99}\Z")
_PROGRAM = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_+-]*(?:\.(?:py|sh|so))?\Z")  # Never .exe or .zip.
_HOST = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+\Z")

FOR_PC = "Uses a program made for PC processors. There is no version for this headset yet"
FOR_OTHERS = "Uses a program that this headset's processor cannot run"
BAD_LIST = "Its list of programs to fetch is damaged"
OTHER_FILE = "A program in it is not the one it names"
NOT_PROGRAMS = "Fetches files that are not programs for this headset"
TOO_MUCH = "Names more programs to fetch, or longer names, than Framey can show you at once"
TURNED_OFF = "Needs %s from %s. Framey does not fetch programs for plugins now"
ALSO_PC = "It also brings programs for PC processors. They stay off here."
WITH_RIGHTS = (
    "It can read and change your files, as you can. While the plugin's switch for administrator rights is on, it has them "
    "too. It goes when you remove the plugin."
)
MAY = "It can read and change your files, as you can. It never gets administrator rights, and it goes when you remove the plugin."


def _reviewed():
    """The list, as programs by fingerprint and PC files by fingerprint. A damaged list knows none."""
    try:
        with LIST.open("rb") as stream:
            raw = stream.read(LIST_MAX + 1)
        value = json.loads(raw) if len(raw) <= LIST_MAX else {}
        if value.get("schema") != 1:
            return {}, {}
        rows = [(kind, row) for kind in ("replace", "leave", "never") for row in value[kind]]
        files = {sha: (size, kind, row) for kind, row in rows for sha, size in row["files"].items()}
        return dict(value["programs"]), files
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}, {}


def _named(value):
    """What package.json names for fetching: {"bin/tool": (address, fingerprint)}."""
    if not value:
        return {}
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValueError
    found = {}
    for row in value:
        name, url, sha = row.get("name"), row.get("url"), row.get("sha256hash")
        if not all(isinstance(text, str) for text in (name, url, sha)):
            raise ValueError
        sha, parts = sha.lower(), urlsplit(url)
        if (
            not _FILE.match(name)
            or not _SHA.match(sha)
            or len(url) > 2000
            or parts.scheme != "https"
            or not _HOST.match(parts.netloc)
            or "bin/" + name in found
        ):
            raise ValueError
        found["bin/" + name] = url, sha
    return found


def _need(path, sha, known, url="", was=""):
    """One program that has to come from elsewhere. known: its entry in the list, or None."""
    known = known or {"name": path.rpartition("/")[2], "does": "", "url": url}
    need = {"path": path, "sha256": sha, "was": was, "size": None, "bytes": None, **known}
    return {**need, "host": urlsplit(need["url"]).netloc}


def _words(need, may=MAY):
    most = "size not known, up to %s" % package.size_of(package.ARCHIVE_MAX)
    size = " (%s)" % (package.size_of(need["bytes"]) if need["bytes"] else most)
    said = ["Brings a program: %s." % need["name"], need["does"]]
    if need["was"]:
        said.append(
            "The plugin comes with the PC version, so Framey fetches the one for this headset "
            "from its maker, %s%s, and checks it." % (need["host"], size)
        )
    else:
        said.append("Framey fetches it from %s%s and checks it." % (need["host"], size))
    return " ".join(filter(None, (*said, may)))


def _said(needs):
    """How long "Framey also fetches NAME from HOST (up to 100 MB), …" becomes at most."""
    return 20 + sum(len("%s from %s (up to 100 MB), " % (x["name"], x["host"])) for x in needs)


def look(natives, about, sizes, digest, right=""):
    """What becomes of a package's programs.

    natives: {path: what headers.made_for said}. about: its package.json. sizes: {path: bytes} of all
    its files. digest(path) is a file's fingerprint, and is asked only where it matters.

    "why" is the reason to refuse the package, or "". "needs" goes to fetch() and place(). "left"
    are PC programs that stay as they came and are never made runnable. "words" are for the person.
    """
    # Most plugins bring no program, and then the list is not even read.
    programs, listed = _reviewed() if natives or about.get("remote_binary") else ({}, {})
    needs, left, words = [], [], []

    def refused(why):
        return {"why": why, "needs": [], "left": [], "words": []}

    try:
        named = _named(about.get("remote_binary"))
    except ValueError:
        return refused(BAD_LIST)
    if named and ("bin" in sizes or any(name.startswith(p + "/") for name in sizes for p in named)):
        return refused(BAD_LIST)  # A file where a folder has to be, or the other way round.
    for path, (url, sha) in named.items():
        if path in sizes:
            if digest(path) != sha:
                return refused(OTHER_FILE)
        elif sha not in programs and not _PROGRAM.match(path[4:]):
            return refused(NOT_PROGRAMS)
        else:
            needs.append(_need(path, sha, programs.get(sha), url))
    lengths = {length for length, _, _ in listed.values()}
    mixed = HERE in natives.values()
    for path, kind_of in natives.items():
        if kind_of == HERE:
            continue
        sha = digest(path) if sizes[path] in lengths else ""
        _, kind, row = listed.get(sha, (0, "", {}))
        if kind == "never":
            return refused(row["words"])
        if kind == "replace" and row["with"] in programs:
            need = _need(path, row["with"], programs[row["with"]], was=sha)
            needs.append({**need, **{key: row[key] for key in OF_PLUGIN if key in row}})
        elif (kind == "leave" or mixed) and len(left) < LEFT_MAX:
            left.append(path)
            said = row["words"] if kind == "leave" else ALSO_PC
            words += [said] if said not in words else []
        else:
            return refused(FOR_PC if kind_of in PC else FOR_OTHERS)
    long = any(len(need["name"]) > NAME_MAX or len(need["host"]) > HOST_MAX for need in needs)
    if long or len(needs) > NAMED_MAX or _said(needs) > SAID_MAX:
        return refused(TOO_MUCH)
    if needs and not FETCHING:
        return refused(TURNED_OFF % (needs[0]["name"], needs[0]["host"]))
    return {
        "why": "",
        "needs": needs,
        "left": left,
        "words": [*(_words(need, WITH_RIGHTS if right else MAY) for need in needs), *words],
    }


def runs_here(start):
    """Whether a file with these first bytes is a program that this headset can start."""
    return headers.made_for(start) == HERE or scripts.for_an_interpreter(start)


def _write(source, output, limit):
    """Copy source into the new file; returns its fingerprint and its first bytes."""
    digest, start, count = hashlib.sha256(), b"", 0
    with package.Saved(output) as target:
        while piece := source.read(package.PIECE):
            count += len(piece)
            if count > limit:
                raise ValueError("larger than it should be")
            start = start or piece[: scripts.START]
            digest.update(piece)
            target.write(piece)
    return digest.hexdigest(), start


def _checked(need, packed):
    """The program out of what was downloaded. ValueError if anything is not as it should be."""
    if need["bytes"] not in (None, packed.stat().st_size):
        raise ValueError("another size")
    program = packed.with_name(packed.name + "-unpacked")
    with packed.open("rb") as file:
        if "archive" not in need:
            found = _write(file, program, package.ARCHIVE_MAX)
        else:
            if hashlib.file_digest(file, "sha256").hexdigest() != need["archive"]:
                raise ValueError("another archive")
            package.need_room(packed.parent, need["size"], "unpack")
            with zipfile.ZipFile(file) as archive, archive.open(need["member"]) as source:
                found = _write(source, program, need["size"])
    if found[0] != need["sha256"] or not runs_here(found[1]):
        raise ValueError("another program")
    packed.unlink()
    return program


async def fetch(get, needs, folder, room, progress=None):
    """Bring the programs into a work folder that is deleted afterwards; returns {path: its file}.

    get(url, file, progress) downloads into a new file. room: the package.Budget of this plugin, for
    its programs count as its own files do. Nothing that fails a check is used.
    """
    brought = {}
    for number, need in enumerate(needs):
        if not FETCHING:
            raise CatalogError("programs_off", TURNED_OFF % (need["name"], need["host"]))
        packed = Path(folder) / ("program-%d" % number)
        try:
            await get(need["url"], packed, progress)
            program = await finish(asyncio.to_thread(_checked, need, packed))
            room.add(program.stat().st_size)
            brought[need["path"]] = program
        except fy_net.NetError as error:
            raise CatalogError(
                "program_missing",
                "%s could not be fetched from %s. Nothing was changed. Try again later"
                % (need["name"], need["host"]),
            ) from error
        except CatalogError:
            raise
        except (ValueError, KeyError, RuntimeError, zipfile.BadZipFile, zlib.error) as error:
            raise CatalogError(
                "bad_program",
                "What came from %s is not the %s that Framey expects. Nothing was changed"
                % (need["host"], need["name"]),
            ) from error
    return brought


def place(root, needs, brought):
    """Put the fetched programs into a plugin's new folder; returns what to write into its record."""
    placed = []
    for need in needs:
        target = root.joinpath(*need["path"].split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(brought[need["path"]], target)
        target.chmod(0o755)
        placed.append({key: need[key] for key in RECORDED if key in need})
    return placed


def link_settings(folder, placed, config):
    """Lead from where such a program looks for the plugin's settings to where Framey keeps them.

    folder: the plugin's own. placed: what place() returned. config: the plugin's settings folder.
    """
    for program in placed:
        if program.get("settings"):
            link = folder.joinpath(*program["settings"].split("/"))
            link.parent.mkdir(exist_ok=True)
            if not os.path.lexists(link):
                os.symlink(config, link)
