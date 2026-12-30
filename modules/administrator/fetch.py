"""Fetches a plugin that needs administrator rights, in an account of its own without any right.

It gets one line, {"id": "decky-99"} or {"newer_than": "1.1"} for the part itself, and says on its output how far it is, then what it brings, and then the
files themselves, one after the other. Which package may have which right is in Framey's own lists on main: the
Store's list for plugins made for Framey, and for Decky's a list of packages, of which only the newest in their
store counts. The door checks each fingerprint again.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fy_net
import fy_pkg
import place
from asked import Refused
from decky_runtime import catalog, feed, package, programs
from decky_runtime.compat import decky_flags
from fy_catalog import CatalogError
from fy_catalog_format import CATALOG_MAX, parse_catalog
from fy_receipts import COMMIT

MAIN = "https://api.github.com/repos/chaosfox26/framey/commits/main"
FRAMEY = "https://raw.githubusercontent.com/chaosfox26/framey/%s/framey.py"
PACKAGE = "https://github.com/chaosfox26/framey/archive/%s.zip"
STORE = "https://raw.githubusercontent.com/chaosfox26/framey/main/catalog/index.json"
LIST = "https://raw.githubusercontent.com/chaosfox26/framey/main/decky_runtime/compat/reviewed.json"
HEADERS = {"User-Agent": "Framey"}
CODES = {
    "storage_full": "full",
    "program_missing": "offline",
    "bad_program": "fingerprint",
    "digest_mismatch": "fingerprint",
}


class Host:
    """What fy_fetch.py asks of Framey."""

    FETCH_S, GITHUB, PINS = 45, (), {}

    def use(self, name):
        return fy_net if name == "fy_net" else None


async def internet(url, file, progress=None):
    """Bring url into the new file."""
    only = {"Accept": "application/vnd.github.sha"} if url == MAIN else {}
    await package.download(Host(), url, file, {**HEADERS, **only}, progress)


download = internet


def say(value):
    print(json.dumps(value), flush=True)


def far(done, total=None):
    say({"done": done, "total": total})


async def small(url, folder, most):
    """A short list from the internet, as bytes."""
    file = folder / "list"
    await download(url, file)
    if file.stat().st_size > most:
        raise Refused("failed")
    data = file.read_bytes()
    file.unlink()
    return data


async def chosen(plugin, folder):
    """The newest package of the plugin, and the right that Framey's list gives exactly this package."""
    store = feed.SOURCES["decky_stable"]["url"]
    rows = feed.parse_decky(await small(store, folder, feed.FEED_MAX))["plugins"]
    row = next((x for x in rows if x["id"] == plugin and x["versions"]), None)
    if row is None:
        raise Refused("withdrawn")
    decky_flags.LIST = folder / "reviewed.json"
    decky_flags.LIST.write_bytes(await small(LIST, folder, decky_flags.LIST_MAX))
    version = row["versions"][0]
    right = decky_flags.rights().get(version["hash"])
    if not right:
        raise Refused("not_yet")
    return version, right


async def made_for_framey(plugin, folder):
    """The version that Framey's own Store names now."""
    rows = parse_catalog(await small(STORE, folder, CATALOG_MAX))["plugins"]
    row = next((x for x in rows if x["id"] == plugin and x["kind"] == "plugin"), None)
    if row is None:
        raise Refused("withdrawn")
    if not row.get("administrator"):
        raise Refused("not_yet")
    source, archive = row["source"], folder / "package.zip"
    url = "%s/archive/%s.zip" % (source["repository"], source["commit"])
    await download(url, archive, far)
    if archive.stat().st_size > fy_pkg.ARCHIVE_MAX:
        raise Refused("failed")
    wanted = row.get("artifact")
    if wanted and wanted["sha256"] != print_of(archive):
        raise Refused("fingerprint")
    named = {"right": row["administrator"], "package": source["commit"], "path": source["path"]}
    return described({"version": row["version"], **named}, [("package.zip", archive)])


async def renewal(than, folder):
    """The files of this part from the newest Framey on main, as the Framey App would take it."""
    commit = (await small(MAIN, folder, 100)).decode("ascii", "replace").strip()
    if not COMMIT.fullmatch(commit):
        raise Refused("failed")
    (folder / "framey.py").write_bytes(await small(FRAMEY % commit, folder, 1 << 20))
    number = place.version(folder)
    if not place.newer(number, than):
        raise Refused("newest")
    archive, framey = folder / "package.zip", folder / "framey"
    await download(PACKAGE % commit, archive, far)
    if archive.stat().st_size > fy_pkg.ARCHIVE_MAX:
        raise Refused("failed")
    fy_pkg.safe_extract_zip(archive.read_bytes(), framey)
    if place.version(framey) != number:
        raise Refused("failed")
    # The new package knows best what its part consists of.
    words = [sys.executable, "-I", "-B", str(framey / "modules/administrator/place.py"), "--list"]
    listed = subprocess.run(words, check=True, capture_output=True, timeout=30).stdout
    files = [(name, Path(file)) for name, file in json.loads(listed).items()]
    return described({"version": number, "package": commit}, files)


async def bring(plugin, folder):
    """What the door keeps, and the files in their order."""
    if not plugin.startswith("decky-"):
        return await made_for_framey(plugin, folder)
    version, right = await chosen(plugin, folder)
    archive = folder / "package.zip"
    await download(version["artifact"], archive, far)
    seen = catalog.inspect_archive(archive, version["hash"])
    if seen["programs"]["why"]:
        raise Refused("not_yet")
    room = package.Budget()
    room.add(seen["unpacked_bytes"])
    needs = seen["programs"]["needs"]
    brought = await programs.fetch(download, needs, folder, room, far)
    files = [("package.zip", archive), ("reviewed.json", decky_flags.LIST), *brought.items()]
    named = {"version": version["name"], "right": right, "package": version["hash"]}
    return described(named, files)


def described(about, files):
    rows = [
        {"name": name, "sha256": print_of(file), "size": file.stat().st_size}
        for name, file in files
    ]
    return {**about, "files": rows}, [file for _, file in files]


def print_of(file):
    with file.open("rb") as stream:
        return programs.hashlib.file_digest(stream, "sha256").hexdigest()


def answer(asked, cache):
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        try:
            if "newer_than" in asked:
                work = renewal(asked["newer_than"], Path(folder))
            else:
                work = bring(asked["id"], Path(folder))
            about, files = asyncio.run(work)
        except Refused as error:
            return say(error.answer())
        except fy_net.NetError:
            return say({"error": "offline"})
        except CatalogError as error:
            print("framey-admin-fetch:", error.code, error, file=sys.stderr)
            return say({"error": CODES.get(error.code, "failed")})
        except (fy_pkg.PkgError, OSError, ValueError, subprocess.SubprocessError) as error:
            print("framey-admin-fetch:", type(error).__name__, error, file=sys.stderr)
            return say({"error": "failed"})
        say(about)
        for file in files:
            with file.open("rb") as stream:
                shutil.copyfileobj(stream, sys.stdout.buffer)
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    cache = Path(os.environ["CACHE_DIRECTORY"])
    for left in cache.iterdir():  # From a run that was ended.
        shutil.rmtree(left, ignore_errors=True)
    os.environ["HOME"] = str(cache)
    try:
        answer(json.loads(sys.stdin.readline()), cache)
    except BrokenPipeError:
        os._exit(0)  # Whoever asked has hung up.
