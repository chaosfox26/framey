#!/usr/bin/env python3
"""Offline, opt-in importer for Framey's experimental Decky compatibility profile."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
INCOMPLETE = """This copy of Framey does not contain Decky support, which this tool needs.
The ZIP that GitHub makes of the source leaves it out. Get a whole copy with "git clone",
as in docs/developer-quickstart.md, and run the tool there. Nothing was changed."""


def _implementation():
    from decky_runtime import importer

    return importer


if __name__ == "__main__":
    # The ZIP has some of its programs, for the part for administrator rights, but not its scripts.
    if not (ROOT / "decky_runtime/client.js").is_file():
        sys.exit(INCOMPLETE)
    # Use normal module discovery from this source distribution; no process-wide
    # path insertion or optional runtime download is performed by the CLI shim.
    raise SystemExit(
        subprocess.call([sys.executable, "-m", "decky_runtime.importer", *sys.argv[1:]], cwd=ROOT)
    )

_impl = _implementation()
ImportError = _impl.ImportError
inspect_package = _impl.inspect_package
import_plugin = _impl.import_plugin
_contents = _impl._contents
main = _impl.main
