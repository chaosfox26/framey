"""What the window shows about updates without looking for any: the one question, and the names behind the dot.

Front door: update_ask and update_news for Framey's window, and from_store(host, manifests) for the daily check.
"""

from fy_receipts import read_decky_receipt, read_receipt
from fy_update_base import prefs_of
from fy_update_record import normalise

CHOICES = ("autocheck", "notify_loader", "notify_plugins")


def _from_decky(host, manifests):
    """{plugin: the list of Decky's store that it came from}"""
    receipts = {m["id"]: read_decky_receipt(host.PLUGINS / m["id"]) for m in manifests}
    return {pid: receipt["source"] for pid, receipt in receipts.items() if receipt}


async def from_store(host, manifests):
    """What the Stores have for the plugins that came from them, as records for the daily check."""
    decky, found, fetched = _from_decky(host, manifests), {}, set()
    mine = [m["id"] for m in manifests if read_receipt(host.PLUGINS / m["id"])]
    # Without a plugin from a Store its part is not even loaded.
    catalog = host.use("fy_catalog") if decky or mine else None
    for pid, source in (decky if catalog else {}).items():
        arg = {"id": pid, "source": source, "refresh": source not in fetched}
        fetched.add(source)
        # Without Decky support there is no entry, and nothing is said about its plugins.
        row = (await catalog.METHODS["catalog_details"](host, arg)).get("entry")
        if row:
            newer = row["update_available"] and row["versions"][0]["inspectable"]
            state = "update" if newer else "current"
            found[pid] = {"latest": row["hash"][:7], "state": state}
    for place, pid in enumerate(mine if catalog else ()):
        # The first one fetches the list, so what is said about the others is as new.
        reply = await catalog.METHODS["catalog_details"](host, {"id": pid, "refresh": place == 0})
        row = reply.get("entry")
        if row:
            newer = row["update_available"] and row["eligible"]
            commit = str(row["source"].get("commit", ""))[:7]
            found[pid] = {"latest": commit, "state": "update" if newer else "current"}
    return found


async def _ask(host, arg):
    """Whether to ask now if Framey may look for updates. It says yes until {answered: true} came, once ever.

    Showing the question is not enough: an install loads the window again right after its answer.
    """
    if isinstance(arg, dict) and arg.get("answered") is True:
        try:
            host.upd().record.store(lambda u: u.update(asked=True))
        except Exception as error:
            host.log("that the question about updates was answered is not saved:", error)
        return {"ask": False}
    settings = host.settings()
    chosen = any(prefs_of(settings).get(k) is True for k in CHOICES)
    return {"ask": not chosen and not normalise(settings.get("updates"))["asked"]}


async def _news(host, _arg):
    record = host.upd().record
    plugins, loader = record.waiting()
    manifests = host.manifests()
    store = [m["id"] for m in manifests if read_receipt(host.PLUGINS / m["id"])]
    return {
        "n": len(plugins) + int(loader),
        "loader": loader,
        "plugins": plugins,
        "store": store,
        "decky": _from_decky(host, manifests),
    }


METHODS = {"update_ask": _ask, "update_news": _news}
