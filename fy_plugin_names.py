"""Give an installed plugin a name of the person's own, or its maker's name back.

Front door: mod_name, for Framey's own window. With {"page": True} the window gets the page for it, which comes only then.
With {"id", "name"} the name is kept; an empty one means the maker's. fy_state keeps the names, and fy_plugins says which
name stands where.
"""

PAGE = "fy-home-rename.js"


async def mod_name(host, arg):
    if isinstance(arg, dict) and arg.get("page") is True:
        await host.send_part(PAGE)
        return {"ok": True}
    state = host.use("fy_state")
    if not state:
        return {"error": "Your settings cannot be saved right now.", "code": "not_saved"}
    reply = await state.rename(host, arg)
    return (
        reply
        if "error" in reply
        else {k: reply[k] for k in ("order", "hidden", "names", "trusted")}
    )


METHODS = {"mod_name": mod_name}
