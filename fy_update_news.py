"""What the window shows about updates without looking for any: the names behind the dot.

Front door: update_news for Framey's window, and from_store(host, manifests) for the daily check.
"""

from fy_receipts import FRAMEYS, read_decky_receipt, read_receipt


def _from_decky(host, manifests):
    """{plugin: the one of Decky's lists that it came from}: its name, or for somebody's own one what the Store is asked."""
    receipts = {m["id"]: read_decky_receipt(host.PLUGINS / m["id"]) for m in manifests}
    named = {
        pid: receipt["list"] for pid, receipt in receipts.items() if receipt and receipt["list"]
    }
    return {pid: where if "url" in where else where["source"] for pid, where in named.items()}


def _from_store(host, manifests):
    """{plugin: the list of Framey's Store that it came from}"""
    receipts = {m["id"]: read_receipt(host.PLUGINS / m["id"]) for m in manifests}
    return {pid: receipt["list"] for pid, receipt in receipts.items() if receipt}


def _of_decky(host, pid, row):
    """The record for a plugin of one of Decky's lists."""
    newer = row["update_available"] and row["versions"][0]["inspectable"]
    latest = row["hash"][:7]
    number = row["versions"][0]["name"] if row["versions"] else ""
    return host.upd().record.refusal(pid, latest, number) or {
        "latest": latest,
        "state": "update" if newer else "current",
    }


async def _offered(host, catalog, where, ids, refresh):
    """What one list has. One that cannot be read says nothing, and the others are still asked."""
    try:
        rows = await catalog.offered(host, where, ids, refresh)
    except Exception as error:
        host.log("a list was not checked for updates:", where["source"], error)
        return {}
    if where["source"] == "decky_custom":
        return {pid: _of_decky(host, pid, row) for pid, row in rows.items()}
    return {
        pid: {
            "latest": str(row["source"].get("commit", ""))[:7],
            "state": "update" if row["update_available"] and row["eligible"] else "current",
        }
        for pid, row in rows.items()
    }


async def from_store(host, manifests):
    """What the Stores have for the plugins that came from them, as records for the daily check."""
    decky, found, fetched = _from_decky(host, manifests), {}, set()
    mine, asked = {}, []
    own = {pid: decky.pop(pid) for pid, where in list(decky.items()) if isinstance(where, dict)}
    for pid, where in {**_from_store(host, manifests), **own}.items():
        mine.setdefault((where["source"], where.get("url")), (where, []))[1].append(pid)
    # Without a plugin from a Store its part is not even loaded.
    catalog = host.use("fy_catalog") if decky or mine else None
    # One after another, Framey's own first: fy_net allows two downloads at once and refuses a third, and a person may
    # open the Store meanwhile. Nobody waits for this look, so a silent address may take its time.
    for where, ids in sorted(mine.values(), key=lambda one: "url" in one[0]):
        file = where if "url" in where else FRAMEYS  # The ordinary list and the test list are one.
        found.update(await _offered(host, catalog, where, ids, file not in asked))
        asked.append(file)
    for pid, source in (decky if catalog else {}).items():
        arg = {"id": pid, "source": source, "refresh": source not in fetched}
        fetched.add(source)
        # Without Decky support there is no entry, and nothing is said about its plugins.
        row = (await catalog.METHODS["catalog_details"](host, arg)).get("entry")
        if row:
            found[pid] = _of_decky(host, pid, row)
    return found


async def _news(host, arg):
    record = host.upd().record
    heard = arg.get("heard") if isinstance(arg, dict) else None
    late = record.late_batch(heard)
    plugins, loader = record.waiting()
    manifests = host.manifests()
    store = _from_store(host, manifests)
    return {
        "n": len(plugins) + int(loader),
        "loader": loader,
        "plugins": plugins,
        "store": list(store),
        # The ones that another list than Framey's own updates, for the page that shows their update.
        "lists": {pid: where for pid, where in store.items() if where != FRAMEYS},
        "decky": _from_decky(host, manifests),
        **({"batch": late} if late else {}),
    }


METHODS = {"update_news": _news}
