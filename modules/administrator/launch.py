"""Starts one plugin's helper from the checked package. SteamOS runs it inside the plugin's limits.

It unpacks the package afresh into the helper's own folder on disk, and then becomes Framey's ordinary worker
program. The connection to Framey is its input and output. Where files lie is said here, not by Framey.
"""

import fcntl
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PART = Path(__file__).resolve().parent
sys.path.insert(0, str(PART))
import fy_admin_settings  # noqa: E402
import fy_pkg  # noqa: E402
import fy_worker  # noqa: E402


def support(folder, reviewed):
    """Decky support as it is in this part, but with the list of rights that came with the plugin."""
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "compat").mkdir(parents=True)
    for source in (PART / "decky_runtime").iterdir():
        if source.name != "compat":
            (folder / source.name).symlink_to(source)
    for source in (PART / "decky_runtime/compat").iterdir():
        (folder / "compat" / source.name).symlink_to(
            reviewed if source.name == "reviewed.json" else source
        )


def unpack(plugin, cache, config):
    """Make the plugin's folder anew from the files that are in use."""
    kept = PART.parent / "plugins" / plugin
    about = json.loads((kept / "now.json").read_text())
    files = {name: kept / sha for sha, name in about["files"].items()}
    folder, brought = cache / "plugin", cache / "brought"
    for old in (folder, brought):
        shutil.rmtree(old, ignore_errors=True)
    if "path" in about:
        return made_for_framey(plugin, about, files["package.zip"], brought, folder)
    from decky_runtime import importer, programs
    from decky_runtime.compat import decky_flags

    brought.mkdir()
    decky_flags.LIST = files.pop("reviewed.json")
    support(cache / "decky_runtime", decky_flags.LIST)
    package, copies = files.pop("package.zip"), {}
    for number, (name, file) in enumerate(files.items()):
        copies[name] = brought / str(number)
        shutil.copyfile(file, copies[name])
    report = importer.import_plugin(package, about["package"], folder, plugin, copies)
    programs.link_settings(folder, report["programs"], config)


def made_for_framey(plugin, about, package, brought, folder):
    fy_pkg.safe_extract_zip(package.read_bytes(), brought, preserve_exec=True)
    (brought / about["path"]).rename(folder)
    meta = json.loads((folder / "plugin.json").read_text())
    told = (meta.get("id"), meta.get("version"), fy_pkg.right(meta))
    if not fy_pkg.normalize_manifest(meta)["ok"] or told != (
        plugin,
        about["version"],
        about["right"],
    ):
        raise ValueError("the package is not the plugin that the Store names")


class Helper(fy_worker.Worker):
    folder = places = None

    def init(self, message):
        meta = json.loads((self.folder / "plugin.json").read_text())
        wanted, decky = message.get("meta") or {}, meta.get("decky_compat")
        said = (wanted.get("decky_compat") or {}).get("sha256") if decky else wanted.get("version")
        if said not in (None, decky["sha256"] if decky else meta["version"]):
            raise fy_worker.failure(
                "other_version",
                "Its two parts are not the same version. Update the plugin",
                "import",
            )
        runtime = dict(message.get("runtime") or {})
        if decky:
            # Decky support comes with this part, in one checked piece. Framey's own copy is out of reach here.
            self.sdk_module.validate_decky_runtime_descriptor = lambda descriptor: None
            runtime["decky_runtime"] = {"root": str(self.folder.parent / "decky_runtime")}
        file = str(self.folder / "backend.py")
        super().init(
            {**message, "meta": meta, "file": file, "dirs": self.places, "runtime": runtime}
        )


def main(plugin):
    state, cache = (Path(os.environ[x]).resolve() for x in ("STATE_DIRECTORY", "CACHE_DIRECTORY"))
    turn = open(cache / "turn", "w")  # An earlier helper that is still ending goes first.
    fcntl.flock(turn, fcntl.LOCK_EX)
    os.set_inheritable(turn.fileno(), False)
    places = {name: str(state / name) for name in ("config", "data", "logs")}
    places["runtime"] = str(cache / "runtime")
    # Without a buffer of its own: what comes after the greeting is for the worker program.
    with open(os.dup(0), "r+b", buffering=0) as line:
        if not fy_admin_settings.greet(fy_admin_settings.Line(line), places):
            return
    for folder in places.values():
        Path(folder).mkdir(mode=0o700, exist_ok=True)
    # In a program of its own, so that the helper does not keep the memory this takes.
    words = [
        sys.executable,
        "-I",
        "-B",
        str(PART / "launch.py"),
        plugin,
        str(cache),
        places["config"],
    ]
    subprocess.run(words, check=True, stdin=subprocess.DEVNULL, stdout=2)
    Helper.folder, Helper.places = cache / "plugin", places
    os.chdir(state)
    fy_worker.main(Helper)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        unpack(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        main(sys.argv[1])
