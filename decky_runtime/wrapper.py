"""Writes Framey's own files around an imported Decky plugin, whose files stay as they came.

They are main.js, backend.py when the plugin has a helper, decky-provenance.json, which says
what the import found, and plugin.json, which Framey reads.
"""

import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

DECKY = "http://127.0.0.1:1337/plugins/"  # Where plugins look for their own files.
MANIFEST = Path(__file__).with_name("manifest.json")


def made_by():
    """The fingerprint of the Decky package this file belongs to, or "" outside a package."""
    try:
        return hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    except OSError:
        return ""


def start_of(files, path, size):
    """The first bytes of a package's file. files may be a plain {path: bytes} too."""
    return files.start(path, size) if hasattr(files, "start") else files[path][:size]


def build_png_asset_map(files, package_name=None):
    """Map a bounded PNG subset from verified original package entries, without decoding images."""
    limits = {
        "images": 64,
        "image_bytes": 262144,
        "total_bytes": 524288,
        "max_dimension": 4096,
        "max_pixels": 4000000,
    }
    assets = {}
    profile = {
        "profile": 1,
        "media_type": "image/png",
        "verification": "png_signature_ihdr",
        "limits": limits,
        "included": [],
        "omitted": [],
        "total_bytes": 0,
    }
    depths = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
    binding_supported = package_name is None or (
        isinstance(package_name, str)
        and 0 < len(package_name) <= 100
        and package_name not in (".", "..")
        and not any(character in package_name for character in "\\/%?#")
        and not any(ord(character) < 32 or ord(character) == 127 for character in package_name)
    )
    for path in sorted(files):
        in_assets = path.startswith(("assets/", "dist/assets/"))
        if not in_assets and not path.lower().endswith(".png"):
            continue
        # One byte more than allowed is enough to refuse a larger one, so a film is never read whole.
        value, parts = start_of(files, path, limits["image_bytes"] + 1), path.split("/")
        reason = ""
        if (
            any(part in ("", ".", "..") for part in parts)
            or any(character in path for character in "\\%?#:")
            or not all(character.isprintable() for character in path)
        ):
            reason = "invalid_path"
        elif not in_assets:
            reason = "unsupported_path"
        elif not path.lower().endswith(".png"):
            reason = "unsupported_format"
        elif not isinstance(value, bytes):
            reason = "invalid_png_header"
        elif len(value) > limits["image_bytes"]:
            reason = "image_bytes_limit"
        elif (
            len(value) < 33
            or value[:8] != b"\x89PNG\r\n\x1a\n"
            or value[8:16] != b"\x00\x00\x00\rIHDR"
            or value[29:33] != struct.pack(">I", zlib.crc32(value[12:29]))
        ):
            reason = "invalid_png_header"
        else:
            width, height, depth, color, compression, filtering, interlace = struct.unpack(
                ">IIBBBBB", value[16:29]
            )
            if (
                depth not in depths.get(color, ())
                or compression != 0
                or filtering != 0
                or interlace not in (0, 1)
            ):
                reason = "invalid_png_header"
            elif (
                not 1 <= width <= limits["max_dimension"]
                or not 1 <= height <= limits["max_dimension"]
                or width * height > limits["max_pixels"]
            ):
                reason = "dimensions_limit"
            elif not binding_supported:
                reason = "unsupported_package_name"
            elif len(assets) >= limits["images"]:
                reason = "image_count_limit"
            elif profile["total_bytes"] + len(value) > limits["total_bytes"]:
                reason = "total_bytes_limit"
            else:
                assets[path] = "data:image/png;base64," + base64.b64encode(value).decode("ascii")
                profile["total_bytes"] += len(value)
                profile["included"].append(
                    {"path": path, "bytes": len(value), "width": width, "height": height}
                )
        if reason:
            profile["omitted"].append({"path": path, "reason": reason})
    return assets, profile


def with_its_place(source, name):
    """In Decky a plugin may ask where its script lies, to find a sound beside it. Here its text has no such place, so it
    gets the address that Decky would say. What is served there is replaced later, as everywhere else in the text."""
    place = json.dumps(DECKY + name + "/dist/index.js")
    return re.sub(r"(?<![\w$.])import\.meta\.url(?![\w$])", lambda _: place, source)


def needs_streams(source, report, profile):
    """Whether the page needs an address for files that are not in the wrapper itself. own_files.py serves them.

    The page asks for it before it opens, so this is only for plugins that name such a file.
    """
    if "getExternalResourceURL" in source:
        return True
    for file in profile["included"]:
        path = file["path"].removeprefix("dist/")
        source = source.replace(DECKY + report["name"] + "/" + path, "")
    return DECKY in source


def needs_door(source, report):
    """Whether the page asks a program on this headset. compat/decky_door.py passes that on.

    1337 is Decky itself, and 8080 Steam's own door for developers, which no page gets.
    """
    here = r"""(?://|= ?["'`])(?:localhost|127\.0\.0\.1)(?=[:/"'`?#]|$)(?!:(?:1337|8080)\b)"""
    return report["has_backend"] and re.search(here, source) is not None


def _source(files, report):
    source = files["dist/index.js"].decode("utf-8")
    # With several files each of them has its own place, and is served from there.
    several = (report["module_graph"] or {}).get("required") is True
    return source if several else with_its_place(source, report["name"])


def descriptor(main):
    """What main_source() wrote into a plugin's main.js about the plugin. ValueError if it is not such a file."""
    _, found, rest = main.partition("frameyApi.compat.mount(container, ")
    if not found:
        raise ValueError("not one of Framey's")
    value = json.JSONDecoder().raw_decode(rest)[0]
    if not isinstance(value, dict) or value.get("v") != 1:
        raise ValueError("not one of Framey's")
    return value


def main_source(files, report, assets, streams=False, door=False):
    source = _source(files, report)
    descriptor = {
        "v": 1,
        "name": report["name"],
        "apiVersion": 2,
        "source": source,
        "format": report["frontend_format"],
        "moduleGraph": report["module_graph"],
        "assets": assets,
    }
    if report["has_backend"]:
        descriptor["rpcResultVersion"] = 1
    if streams:
        descriptor["streams"] = True
    if door:
        descriptor["door"] = True
    encoded = json.dumps(descriptor, ensure_ascii=True)
    return """// Framey optional runtime wrapper ABI 1, generation 2.
let mounted;
let renderEpoch = 0;
const frameyApi = Framey.register({
    async render(container) {
        const epoch = ++renderEpoch;
        mounted?.dispose();
        mounted = undefined;
        const handle = await frameyApi.compat.mount(container, __DESCRIPTOR__);
        if (epoch !== renderEpoch) handle?.dispose();
        else mounted = handle;
    },
    leave: close
});
function close() {  // The page is taken away next, so the plugin has to hear of it now.
    ++renderEpoch;
    mounted?.dispose();
    mounted = undefined;
}
frameyApi.cleanup(close);
""".replace("__DESCRIPTOR__", encoded)


def backend_source():
    return """# Framey optional runtime wrapper ABI 1, generation 2.
from pathlib import Path
import framey_api as fy

_framey_bridge = fy.compat.backend(
    original_root=Path(__file__).parent / "vendor" / "decky",
    profile=1, rpc_result_version=1,
)

async def startup(ctx):
    await _framey_bridge.start()

async def call(method, arg):
    return await _framey_bridge.call(method, arg)

async def unload(reason):
    await _framey_bridge.stop()

async def uninstall(ctx):
    remove = getattr(_framey_bridge, "uninstall", None)  # An older Framey has none.
    if remove:
        await remove()
"""


def texts(report, files, pid, copied):
    """Framey's files for this plugin, by name. plugin.json is last: it says that all are there."""
    assets, asset_profile = build_png_asset_map(files, report["name"])
    provenance = {
        **report,
        "asset_profile": asset_profile,
        **copied,
        "implementation": "Framey independently authored compatibility profile 1",
        "react_dependency": False,
        "decky_loader_installed": False,
    }
    mark = made_by()
    provenance["runtime"] = {"abi": 1, "wrapper_version": 2, "profile": 1}
    if report["has_backend"]:
        provenance["framey_features"] = {"rpc_envelope": "framey-rpc-value-v1"}
    manifest = {
        "id": pid,
        "name": report["name"],
        "short": report["name"][:24],
        "version": report["version"],
        "api": 1,
        "platform": ["linux-aarch64", "linux-x86_64"],
        "decky_compat": {
            "profile": 1,
            "sha256": report["sha256"],
            "experimental": True,
            "runtime_abi": 1,
            "wrapper_version": 2,
            **({"note": report["note"]} if report["note"] else {}),
            # Framey counts what these take, see fy_backend_memory.py.
            **({"programs": True} if copied.get("programs") else {}),
            # It has this right only while its switch is on, see fy_admin.py.
            **({"administrator": report["administrator"]} if report["administrator"] else {}),
            **({"made_by": mark} if mark else {}),
        },
        "backend": {
            # The most it may ever grow by. fy_backend_memory.py shares out what is really free.
            "memory_mb": 64,
            # As administrator it runs from a copy, which its first start unpacks.
            "startup_timeout": 30 if report["administrator"] else 10,
            "timeout": 60,
            "concurrency": 8,
            "keepalive": report["has_backend"],
        },
    }
    source = _source(files, report)
    streams = needs_streams(source, report, asset_profile)
    found = {"main.js": main_source(files, report, assets, streams, needs_door(source, report))}
    if report["has_backend"]:
        found["backend.py"] = backend_source()
    # So that a later Framey can tell whether somebody has changed one of these by hand.
    provenance["framey_files"] = {
        name: hashlib.sha256(text.encode()).hexdigest() for name, text in found.items()
    }
    for name, value in (("decky-provenance.json", provenance), ("plugin.json", manifest)):
        found[name] = json.dumps(value, indent=2, ensure_ascii=True) + "\n"
    return found


def write(folder, report, files, pid, copied):
    """Write them into a new folder that nothing uses yet.

    `report` is the importer's answer, `files` the package's files by path, and `copied` what was
    put on the disk: {"original_files": {path: SHA-256}, "left_out": number}. "programs" is there too
    when some of these files did not come with the package but from elsewhere.
    """
    for name, text in texts(report, files, pid, copied).items():
        (folder / name).write_text(text, encoding="utf-8")
