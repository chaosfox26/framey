"""Gives a room the code of its plugin: an address on this computer, for as long as the room needs it.

The plugin's own file and what the import found out about it stand in the main.js that Framey wrote (wrapper.py)."""

import asyncio
import json

from .. import code, wrapper

HELPER = 10  # Seconds. As long as Framey gives a helper to start.


async def _large_files(host, pid):
    """Where this plugin's helper serves its large files, or "". Then the plugin says itself what is missing."""
    try:
        asked = host.backend(pid, "framey_streams", {"streams": True})
        return (await asyncio.wait_for(asked, HELPER)).get("address") or ""
    except Exception:
        return ""


async def opening(host, pid):
    """What room-host.js needs to open this plugin's room. Raises ValueError or OSError."""
    try:
        return await _opening(host, pid)
    except (code.CodeError, code.fy_code_http.ModuleError) as problem:
        raise ValueError(problem.code) from None


async def _opening(host, pid):
    main = host.plugin_dir(pid) / "main.js"
    about = wrapper.descriptor(await asyncio.to_thread(main.read_text, encoding="utf-8"))
    text, several = about.pop("source"), about.pop("moduleGraph", None)
    if several is True or isinstance(several, dict) and several.get("required") is True:
        text = None
    elif about["format"] not in ("esm", "modern"):
        # An older kind of file, which is no module: its last value is the plugin.
        text = "export default (0, eval)(%s);\n" % json.dumps(text)
    if text and about.get("streams"):
        address = await _large_files(host, pid)
        text = text.replace(wrapper.DECKY, address + "/plugins/") if address else text
    return {
        "url": await code.for_room(host, pid, text),
        "format": "esm",
        **{
            name: about[name]
            for name in ("name", "apiVersion", "rpcResultVersion", "streams", "assets")
            if about.get(name)
        },
    }


def end(host, pid, all_read=False):
    code.end_room(host, pid, all_read)
