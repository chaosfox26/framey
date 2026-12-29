"""For makers: shows Valve's own menus, and React's parts in the console, in Steam's page.

Only in developer mode. fy-inside.js goes to the page when it is asked for, never before, and the page itself knows what
is on: Framey keeps nothing, so both are off again when Steam's page loads again.
"""

import json

SWITCHES = ("valve", "react")
NOT_THERE = "Steam's page is not connected now. Try again in a moment."
APART = "This does not work while isolation is on in loader.json."


async def ask(host, want):
    if not host.dev_on():
        return {"error": "Developer mode is off", "code": "dev_off"}
    if host.isolation():
        return {"error": APART}
    page, source = host.LIVE.get("main"), host.js("fy-inside.js").strip().rstrip(";")
    if not page or not source:
        return {"error": NOT_THERE}
    try:
        reply = await page.evaluate("(%s)(%s)" % (source, json.dumps(want)))
        now = reply["result"]["value"]
        found = {name: now[name] is True for name in SWITCHES}
    except Exception as e:
        host.log("inside Steam:", e)
        return {"error": NOT_THERE}
    return {**found, "error": str(now["missing"])[:200]} if now.get("missing") else found


async def look(host, arg=None):
    return await ask(host, {})


async def change(host, arg):
    arg = arg if isinstance(arg, dict) else {}
    return await ask(host, {name: arg[name] for name in SWITCHES if type(arg.get(name)) is bool})


METHODS = {"inside_look": look, "inside_set": change}
