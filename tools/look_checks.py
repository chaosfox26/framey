"""What can be said about a plugin's package without running anything of it. It only reads.

`look(folder, entry, proven)` gives the result of each check but "opened", which tools/look_open.py makes. A result is
{"end": "fine" | "note" | "fault" | "not_run", "names": [...], "why": "..."}. "note" is no mistake: it is something a
person should know. None of it says that a plugin is safe.
"""

import ast
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import framey_plugin  # noqa: E402
import fy_pkg  # noqa: E402
from decky_runtime.headers import made_for  # noqa: E402
from fy_catalog_notes import NAMES_MOST  # noqa: E402
from fy_old_plugins import made_for_1_0  # noqa: E402

LARGE = 1_000_000
OURS = "aarch64"  # The processor of the Steam Frame.
CODE = {".py", ".js", ".mjs", ".cjs", ".html", ".htm", ".css", ".sh", ".json", ".wasm"}
PACKED = {".zip", ".gz", ".tgz", ".xz", ".bz2", ".7z", ".whl", ".jar", ".zst"}
ADDRESS = re.compile(r"\b(?:https?|wss?)://([A-Za-z0-9.-]+)")
NOT_ASKED = {"www.w3.org"}  # Its addresses are names of formats. Nobody opens them.
WAYS = {
    ".js": r"\bfetch\s*\(|\bXMLHttpRequest\b|\bWebSocket\b|\bEventSource\b|\bsendBeacon\b",
    ".py": r"\burllib\.request\b|\bhttp\.client\b|\brequests\.\w+\s*\(|\baiohttp\b|\bhttpx\b|\bsocket\.\w+|\bfetch\s*\(",
    ".sh": r"\bcurl\b|\bwget\b|\bgit clone\b",
}
STARTS = r"\bsubprocess\b|\bos\.(?:system|popen|exec\w+|spawn\w+|posix_spawn\w*)\b|\bpty\.spawn\b|\bcreate_subprocess_\w+"
GONE = frozenset(  # Taken out of Python in 3.12 and 3.13, so a plugin that needs one does not start.
    "aifc asynchat asyncore audioop cgi cgitb chunk crypt distutils imghdr imp mailcap msilib nis nntplib ossaudiodev "
    "pipes sndhdr smtpd spwd sunau telnetlib uu xdrlib".split()
)


def _packed(copy, commit, into):
    """git writes the commit to this file. It takes only the stored files from the copy: the copy's own settings can name
    programs that git would start, and somebody else may have made them."""
    asked = ["git", "-C", str(copy), "rev-parse", "--path-format=absolute", "--git-path", "objects"]
    stored = subprocess.run(asked, capture_output=True, text=True, check=True).stdout.strip()
    clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    clean.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    with tempfile.TemporaryDirectory(prefix="framey-look-git-") as own:
        git = ["git", "-C", own]
        subprocess.run([*git, "init", "-q", "--bare"], env=clean, capture_output=True, check=True)
        clean["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = stored
        pack = [*git, "archive", "--format=tar", commit]
        subprocess.run(pack, env=clean, stdout=into, stderr=subprocess.PIPE, text=True, check=True)


def unpack(copy, commit, path, into):
    """The files of one commit, as the Store gets them from GitHub, out of a git copy. Returns the plugin's folder."""
    tree = commit + (":" + path if path else "")
    # With a path, .gitattributes at the top would not count. So all of it is packed, and the folder taken from there.
    with tempfile.TemporaryFile() as packed:
        try:
            _packed(copy, commit, packed)  # Nothing is taken out before git says that it is whole.
            packed.seek(0)
            with tarfile.open(fileobj=packed, mode="r:") as tar:
                tar.extractall(into, filter="data")
        except (subprocess.CalledProcessError, tarfile.TarError) as error:
            said = str(getattr(error, "stderr", "") or error).strip()
            raise ValueError("%s is not in %s: %s" % (tree, copy, said)) from None
    folder = pathlib.Path(into, path)
    if not (folder / "plugin.json").is_file():
        raise ValueError("There is no plugin.json in " + tree)
    return folder


def _files(folder):
    """Every file by its path, those that run first. A link is refused, as the Store refuses it."""
    found = {}
    for file in sorted(pathlib.Path(folder).rglob("*")):
        name = file.relative_to(folder).as_posix()
        if file.is_symlink():
            raise ValueError(name + " is a link")
        if file.is_file() and ".git" not in file.parts:
            found[name] = file.read_bytes()
    first = ("main.js", "backend.py")
    return dict(sorted(found.items(), key=lambda x: (x[0] not in first, "/" in x[0], x[0])))


def content(files):
    """One fingerprint of all files. The same files give the same one, wherever they came from."""
    lines = ["%s  %s\n" % (hashlib.sha256(files[name]).hexdigest(), name) for name in sorted(files)]
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def _result(names, end="note"):
    """Nothing found is fine. Otherwise as many as fit, and how many more there are."""
    names = list(dict.fromkeys(" ".join(name.split())[:200] for name in names))
    if len(names) > NAMES_MOST:
        names = [*names[: NAMES_MOST - 1], "+ %d" % (len(names) - NAMES_MOST + 1)]
    return {"end": end, "names": names} if names else {"end": "fine", "names": []}


def _files_check(entry, meta, proven):
    wrong = [
        "%s: %s, on the list: %s" % (key, meta.get(key), entry[key])
        for key in ("id", "version")
        if entry.get(key) != meta.get(key)
    ]
    if wrong:
        return _result(wrong, "fault")
    return {"end": "fine", "names": []} if proven else {"end": "not_run", "why": "proof"}


def _package_check(folder):
    try:
        warnings = framey_plugin.validate(folder)["warnings"]
        # What it leaves open is on the list, or under "old". That is for its maker, and no news for anybody else.
        return _result([warning for warning in warnings if not warning.endswith("is not declared")])
    except (framey_plugin.ToolError, OSError, ValueError) as error:
        return _result([str(error)], "fault")


def _asks_check(entry, meta):
    backend = meta.get("backend") if isinstance(meta.get("backend"), dict) else {}
    asked = {
        "administrator": entry.get("administrator") or fy_pkg.right(meta),
        "privileged": meta.get("privileged"),
        "steam": meta.get("steam"),
        "home": meta.get("home"),
        "companions": meta.get("companions"),
        "keepalive": any(
            backend.get(key) for key in ("keepalive", "start_with_framey", "start_on_wake")
        ),
    }
    return _result([key for key, value in asked.items() if value])


def _texts(files):
    """The code as text, with the kind of each. plugin.json only describes, and is not code."""
    for name, data in files.items():
        kind = pathlib.PurePath(name).suffix.lower()
        if kind in CODE and name != "plugin.json" and b"\0" not in data[:4096]:
            yield name, {".mjs": ".js", ".cjs": ".js", ".html": ".js", ".htm": ".js"}.get(kind, kind), data.decode("utf-8", "replace")  # fmt: skip


def _internet_check(files, meta):
    """Addresses that stand in its code, and other ways out. Whether it really uses them, only a person can read."""
    found = []
    for companion in fy_pkg.companions(meta):
        url = companion.get("url") if isinstance(companion, dict) else ""
        found.append("companions: " + str(url or companion)[:150])
    for name, kind, text in _texts(files):
        hosts = [host.lower().strip(".") for host in ADDRESS.findall(text)]
        ways = [re.sub(r"\s*\($", "", way) for way in re.findall(WAYS.get(kind, r"(?!)"), text)]
        said = [host for host in dict.fromkeys(hosts) if "." in host and host not in NOT_ASKED]
        found += ["%s (%s)" % (what, name) for what in dict.fromkeys(said or ways)]
    return _result(found)


def _programs_check(files):
    compiled = {name: made for name, data in files.items() if (made := made_for(data))}
    found = [
        "%s (%s)" % (name, cpu if form == "ELF" else form) for name, (form, cpu) in compiled.items()
    ]
    if compiled and not any(made == ("ELF", OURS) for made in compiled.values()):
        return _result(found, "fault")
    found += [name for name in files if pathlib.PurePath(name).suffix.lower() in PACKED]
    found += [
        name for name, data in files.items() if data.startswith(b"#!") or name.endswith(".sh")
    ]
    for name, kind, text in _texts(files):
        if kind == ".py":
            found += ["%s (%s)" % (way, name) for way in dict.fromkeys(re.findall(STARTS, text))]
    return _result(found)


def _imports(text):
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            yield from (alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level:
            yield (node.module or "").partition(".")[0]


def _old_check(files, meta):
    found = ["Framey 1.0"] if made_for_1_0(meta) else []
    for name, kind, text in _texts(files):
        if kind != ".py":
            continue
        try:
            found += [
                "%s (%s)" % (module, name)
                for module in dict.fromkeys(_imports(text))
                if module in GONE
            ]
        except (SyntaxError, ValueError, RecursionError):
            found.append("Python %d.%d cannot read %s" % (*sys.version_info[:2], name))
    return _result(found)


def _large_check(files):
    return _result(
        [
            "%s (%.1f MB)" % (name, len(data) / 1e6)
            for name, data in files.items()
            if len(data) > LARGE
        ]
    )


def look(folder, entry, proven):
    """The checks, and the fingerprint of the files. proven: the files are those of the commit that `entry` names."""
    files = _files(folder)
    meta = json.loads(files["plugin.json"].decode("utf-8-sig"))
    checks = {
        "files": _files_check(entry, meta, proven),
        "package": _package_check(folder),
        "asks": _asks_check(entry, meta),
        "internet": _internet_check(files, meta),
        "programs": _programs_check(files),
        "old": _old_check(files, meta),
        "large": _large_check(files),
    }
    return checks, content(files)
