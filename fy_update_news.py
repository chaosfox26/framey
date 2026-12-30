"""What the window shows about updates without looking for any: the names behind the dot.

Front door: update_news for Framey's window, and from_store(host, manifests) for the daily check.
"""

from fy_receipts import read_decky_receipt, read_receipt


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
            latest = row["hash"][:7]
            number = row["versions"][0]["name"] if row["versions"] else ""
            found[pid] = host.upd().record.refusal(pid, latest, number) or {
                "latest": latest,
                "state": "update" if newer else "current",
            }
    for place, pid in enumerate(mine if catalog else ()):
        # The first one fetches the list, so what is said about the others is as new.
        reply = await catalog.METHODS["catalog_details"](host, {"id": pid, "refresh": place == 0})
        row = reply.get("entry")
        if row:
            newer = row["update_available"] and row["eligible"]
            commit = str(row["source"].get("commit", ""))[:7]
            found[pid] = {"latest": commit, "state": "update" if newer else "current"}
    return found


async def _news(host, arg):
    record = host.upd().record
    heard = arg.get("heard") if isinstance(arg, dict) else None
    late = record.late_batch(heard)
    plugins, loader = record.waiting()
    manifests = host.manifests()
    store = [m["id"] for m in manifests if read_receipt(host.PLUGINS / m["id"])]
    return {
        "n": len(plugins) + int(loader),
        "loader": loader,
        "plugins": plugins,
        "store": store,
        "decky": _from_decky(host, manifests),
        **({"batch": late} if late else {}),
    }


METHODS = {"update_news": _news}
