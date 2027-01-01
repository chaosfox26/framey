"""Brings one plugin that came from a Store, Framey's own or Decky's, to its newest version.

Front door: Sources(host, record), then came_from(id) and newest(id). It asks the Store's own functions, which check and install
as they do for a press on the plugin's card. What a person should know first is not installed but answered with "ask".
"""

from fy_receipts import read_decky_receipt, read_receipt
from fy_update_words import UpdateError

BROKEN = "The Store of this Framey does not work. Update or repair Framey."
DECKY_OFF = "Decky plugins are turned off"
UNSURE = "Framey could not confirm that it was updated. Its page shows which version is there."
NO_PACKAGE = "Decky's store gives no package for the new version"
# What a person has to agree to first, by the code that the Store answers with.
ASKS = {
    "programs_first": "It now fetches a program from elsewhere. Its page in Decky's list says which.",
}

# The package itself does not fit, so the same version ends the same way next time.
REFUSED = frozenset(
    "unsupported_profile bad_package bad_metadata bad_archive bad_frontend linked_program "
    "identity_mismatch too_large".split()
)


class Sources:
    """One look: each list is fetched anew once, however many plugins came from it."""

    def __init__(self, host, record):
        self.host, self.record, self.fetched = host, record, set()

    def came_from(self, pid):
        """What stands beside the plugin about its Store, or None. "list" is the only one that may update it."""
        folder = self.host.PLUGINS / pid
        decky = read_decky_receipt(folder)
        return (decky if decky["list"] else None) if decky else read_receipt(folder)

    async def newest(self, pid, receipt):
        """{"state": "ok" or "current", "to"}, {"state": "skipped" or "ask", "reason"}, or an UpdateError."""
        if "hash" in receipt:
            return await self._decky(pid, receipt)
        where = receipt["list"]
        entry = await self._entry({"id": pid, **where})
        if not entry.get("update_available"):
            return {"state": "current", "to": entry.get("version", "")}
        if not entry.get("eligible"):
            return {"state": "skipped", "reason": entry.get("reason", "")}
        chosen = {
            "id": pid,
            **where,
            "identity": entry["identity"],
            "confirm": True,
            "update": True,
        }
        await self._done(pid, "catalog_install", chosen)
        return {"state": "ok", "to": entry["version"]}

    async def _decky(self, pid, receipt):
        which = {"id": pid, **receipt["list"]}
        entry = await self._entry(which)
        if not entry.get("update_available"):
            return {"state": "current", "to": entry.get("version", "")}
        version, before, now = entry["versions"][0], receipt["author"], entry.get("author") or ""
        if not version.get("inspectable"):
            return {"state": "skipped", "reason": NO_PACKAGE}
        if before and before != now:
            maker = "Its maker is now %s. It was %s." % (now or "not named", before)
            return {"state": "ask", "reason": maker}
        chosen = {
            **which,
            "identity": entry["identity"],
            "version_identity": version["identity"],
            "profile": 1,
            "confirm": True,
            "update": True,
            # Only what the person said yes to. If the new version needs anything else, the Store does nothing and says so.
            **({"programs": receipt["programs"]} if receipt["programs"] else {}),
        }
        try:
            reply = await self._done(pid, "catalog_import", chosen, but=ASKS)
        except UpdateError as error:
            if error.code in REFUSED:
                self.record.refused(pid, version["hash"][:7], version["name"])
            raise
        if reply.get("code") in ASKS:
            return {"state": "ask", "reason": ASKS[reply["code"]]}
        return {"state": "ok", "to": version["name"]}

    async def _entry(self, which):
        where = which["source"], which.get("url")
        first = where not in self.fetched
        self.fetched.add(where)
        asked = {**which, "refresh": first, "update": True}
        return (await self._ask("catalog_details", asked)).get("entry") or {}

    async def _done(self, pid, method, chosen, but=()):
        reply = await self._ask(method, chosen, but)
        if reply.get("ok") != pid and reply.get("code") not in but:
            raise UpdateError("unconfirmed", UNSURE)
        return reply

    async def _ask(self, method, arg, but=()):
        catalog = self.host.use("fy_catalog")
        if not catalog:
            raise UpdateError("unavailable", BROKEN)
        reply = await catalog.METHODS[method](self.host, arg)
        code = reply.get("code")
        if reply.get("error") and code not in but:
            off = code == "runtime_unavailable"
            raise UpdateError(code or "failed", DECKY_OFF if off else reply["error"])
        return reply
