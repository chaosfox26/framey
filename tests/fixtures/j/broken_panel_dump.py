"""Prints the window's page script once for each of its files missing or damaged.

One JSON object: {"FILE": {"missing": SCRIPT, "syntax": SCRIPT, "throws": SCRIPT}},
and the undamaged script under "". The file list is the loader's own PANEL_JS.

The scripts are sent as one, so one that cannot be parsed stops them all. Framey then finds it,
leaves it out and sends the rest again (test_fy_panel_parts.py). "syntax" is that second script.
"""

import asyncio
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import jharness as H

DAMAGE = {"syntax": "function broken( {\n", "throws": "throw new Error('broken module');\n"}


def main():
    loader = H.Loader()

    def script():
        return loader.fy.main_code()[0][0]

    scripts = {"": script()}
    for name in loader.fy.PANEL_JS:
        path = loader.root / name
        original = path.read_text()
        path.unlink()
        scripts[name] = {"missing": script()}
        for kind, text in DAMAGE.items():
            path.write_text(text)
            if kind == "syntax":
                loader.fy.leave_out([name])
            scripts[name][kind] = script()
        path.write_text(original)
    json.dump(scripts, sys.stdout)
    asyncio.run(loader.close())


main()
