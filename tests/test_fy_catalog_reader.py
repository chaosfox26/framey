"""A Store list made for a newer Framey must still open here, and one bad entry must not empty the Store."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
import fy_catalog_format
import fy_net
from test_fy_catalog_validation import CUSTOM_URL, FakeHost, document, encoded, plugin

STRICT = {
    "a branch instead of the exact copy": {"source": {"repository": "https://github.com/example/bad", "commit": "main"}},
    "something new inside the source": {
        "source": {"repository": "https://github.com/example/bad", "commit": "b" * 40, "mirror": "x"}
    },
    "a checksum that is none": {"artifact": {"sha256": "short", "size": 10}},
    "a checksum without its size": {"artifact": {"sha256": "c" * 64}},
    "something new inside the checksum": {"artifact": {"sha256": "c" * 64, "size": 10, "md5": "x"}},
    "a kind Framey does not know": {"kind": "service"},
    "a channel Framey does not know": {"channel": "secret"},
    "a platform that is none": {"platform": "linux-aarch64"},
    "a new condition on Framey": {"framey": {"min": "1.0.0", "except": "1.0.5"}},
}
EMPTY = (None, False, 0, "", [], {})


def ids(parsed):
    return [entry["id"] for entry in parsed["plugins"]]


class Reader(unittest.TestCase):
    def read(self, *rows, **top):
        skipped = []
        value = {**document(*rows), **top}
        return fy_catalog.parse_catalog(encoded(value), lambda *said: skipped.append(said)), skipped

    def test_an_unknown_field_is_left_out_and_the_list_stays(self):
        parsed, skipped = self.read(plugin(stars=5, install="run"), plugin(id="other"), notice="hello")
        self.assertEqual(ids(parsed), ["sample", "other"])
        self.assertEqual(skipped, [])
        self.assertEqual(set(parsed), {"schema", "name", "plugins"})
        self.assertFalse({"stars", "install"} & set(parsed["plugins"][0]))

    def test_a_wrong_field_that_protects_somebody_costs_only_that_entry(self):
        for what, change in STRICT.items():
            with self.subTest(what):
                parsed, skipped = self.read(plugin(), plugin(id="bad", **change), plugin(id="other"))
                self.assertEqual(ids(parsed), ["sample", "other"])
                self.assertEqual([who for who, _ in skipped], ["bad"])
                self.assertTrue(skipped[0][1])

    def test_an_empty_value_never_takes_a_protection_away(self):
        """A script that finds no checksum writes null. No limit is said by leaving the field out."""
        changes = [{field: value} for field in ("artifact", "framey", "platform", "api") for value in EMPTY]
        changes += [{"framey": {part: value}} for part in ("min", "max") for value in EMPTY]
        changes += [{"framey": {"min": "1.0.0", "max": value}} for value in EMPTY]
        for change in changes:
            with self.subTest(change):
                parsed, skipped = self.read(plugin(), plugin(id="bad", **change))
                self.assertEqual((ids(parsed), [who for who, _ in skipped]), (["sample"], ["bad"]))
        free = plugin()
        for field in ("framey", "platform", "api"):
            del free[field]
        self.assertEqual(self.read(free)[1], [])

    def test_a_list_that_is_too_long_is_read_as_far_as_it_goes(self):
        most = fy_catalog_format.PLUGIN_MAX
        rows = [plugin(id="n%d" % i) for i in range(most)]
        self.assertEqual((len(self.read(*rows)[0]["plugins"]), self.read(*rows)[1]), (most, []))
        parsed, skipped = self.read(*rows, plugin(id="late"), plugin(id="n0"))
        self.assertEqual(ids(parsed), ["n%d" % i for i in range(1, most)], "n0 is there twice, so it belongs to nobody")
        self.assertEqual([who for who, _ in skipped], ["entries 201 to 202", "n0"])

    def test_a_wrong_name_of_the_list_costs_only_the_name(self):
        for name in (None, "", " ", 5, [], "two\nlines", "x" * 81):
            with self.subTest(name=name):
                parsed, skipped = self.read(name=name)
                self.assertEqual((ids(parsed), parsed["name"]), (["sample"], "Plugin catalog"))
                self.assertEqual([who for who, _ in skipped], ["its name"])

    def test_no_value_in_any_field_can_break_the_entries_beside_it(self):
        for field in sorted(fy_catalog_format.ENTRY_KEYS | {"must_know"}):
            for value in (None, True, -1, 1.5, "", "\x1b[2J", [], [[]], [{}], {}, {"a": []}, "x" * 700):
                with self.subTest(field=field, value=repr(value)[:20]):
                    parsed, _ = self.read(plugin(id="before"), plugin(**{field: value}), plugin(id="after"))
                    self.assertEqual([x for x in ids(parsed) if x != "sample"], ["before", "after"])
        for row in (None, 1, "text", [], {}):
            with self.subTest(row=row):
                parsed, skipped = self.read(plugin(), row)
                self.assertEqual((ids(parsed), len(skipped)), (["sample"], 1))

    def test_an_entry_can_say_what_a_reader_must_know(self):
        for value in (["withdrawn"], ["source", "withdrawn"], "withdrawn", [1]):
            with self.subTest(value=value):
                parsed, skipped = self.read(plugin(), plugin(id="bad", withdrawn="It is harmful", must_know=value))
                self.assertEqual((ids(parsed), len(skipped)), (["sample"], 1))

    def test_what_must_be_known_must_also_be_there(self):
        """So a list can say: never take this one without its checksum."""
        checksum = {"sha256": "c" * 64, "size": 10}
        for change in ({}, {"artefact": checksum}, {"artifact": None}):
            with self.subTest(change):
                parsed, skipped = self.read(plugin(), plugin(id="bad", must_know=["artifact"], **change))
                self.assertEqual((ids(parsed), len(skipped)), (["sample"], 1))
        parsed, skipped = self.read(plugin(must_know=["artifact"], artifact=checksum))
        self.assertEqual((ids(parsed), skipped), (["sample"], []))
        self.assertEqual(parsed["plugins"][0]["artifact"], checksum)

    def test_an_id_used_twice_belongs_to_nobody(self):
        for second in (plugin(name="Another"), plugin(kind="service")):
            parsed, skipped = self.read(plugin(), second, plugin(id="other"))
            self.assertEqual(ids(parsed), ["other"])
            self.assertEqual([who for who, _ in skipped], ["sample", "sample"])

    def test_a_list_without_one_readable_entry_is_refused(self):
        with self.assertRaises(fy_catalog.CatalogError):
            self.read(plugin(kind="service"))
        self.assertEqual(ids(self.read()[0]), ["sample"])
        self.assertEqual(fy_catalog.parse_catalog(b'{"schema":1,"plugins":[]}')["plugins"], [])


class Service(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="fy-catalog-reader-")
        self.addCleanup(folder.cleanup)
        self.host = FakeHost(Path(folder.name))
        self.said = []
        self.host.log = lambda *parts: self.said.append(" ".join(map(str, parts)))
        self.body = document()

        async def fetcher(url, max_bytes):
            return encoded(self.body)

        self.catalog = fy_catalog.Catalog(self.host, fetcher=fetcher)

    async def page(self, source="custom"):
        return await self.catalog.list({"source": source, "url": CUSTOM_URL, "refresh": True})

    async def test_the_log_names_what_was_left_out_once_and_in_one_line(self):
        self.body = document(plugin(), *(plugin(id="bad-%d" % i, kind="new\nkind") for i in range(9)), {"id": "\x1b[2J\n"})
        page = await self.page()
        self.assertEqual([row["id"] for row in page["rows"]], ["sample"])
        self.assertIsNone(page["fetch_error"])
        said = [line for line in self.said if "left out" in line]
        self.assertEqual(len(said), 1)
        self.assertIn("(10)", said[0])
        self.assertIn("bad-0", said[0])
        self.assertTrue(said[0].isprintable())
        self.assertLess(len(said[0]), 700)

    async def test_a_list_that_cannot_be_read_leaves_the_last_good_one(self):
        await self.page()
        self.body = document(plugin(kind="service"), plugin(id="other", kind="service"))
        page = await self.page()
        self.assertEqual([row["id"] for row in page["rows"]], ["sample"])
        self.assertEqual((page["origin"], page["stale"], page["hold"]["reason"]), ("cache", True, "unsupported_catalog"))
        self.assertTrue(page["fetch_error"])

    async def install(self, service, row, **changes):
        asked = {"id": row["id"], "source": "custom", "url": CUSTOM_URL, "identity": row["identity"], "confirm": True}
        with mock.patch.object(fy_catalog, "install_package", mock.AsyncMock(return_value={"ok": row["id"]})) as put_in:
            reply = await service.install({**asked, **changes})
        self.assertEqual(put_in.await_count, int("ok" in reply))
        return reply.get("ok") or reply["code"]

    async def test_the_last_good_list_speaks_while_the_new_one_cannot_be_read(self):
        """Refreshing cannot help until the file is mended or the connection is back."""
        row = (await self.page())["rows"][0]
        good = encoded(self.body)
        for what, answer in {
            "half a file": {"return_value": good[:-5]},
            "a web page in its place": {"return_value": b"<!DOCTYPE html><title>Sign in</title>"},
            "too large": {"return_value": good + b" " * fy_catalog_format.CATALOG_MAX},
            "no network": {"side_effect": OSError("offline")},
            "an error from the server": {"side_effect": fy_catalog.CatalogError("download_failed", "not complete")},
        }.items():
            with self.subTest(what):
                self.catalog.fetcher = mock.AsyncMock(**answer)
                page = await self.page()
                self.assertEqual((page["stale"], page["hold"]), (True, None))
                self.assertTrue(page["fetch_error"])
                self.assertEqual(await self.install(self.catalog, row), "sample")
                self.assertEqual(await self.install(self.catalog, row, identity="0" * 64), "stale_catalog")
                later = fy_catalog.Catalog(self.host, fetcher=self.catalog.fetcher)
                for days, reply in ((29, "sample"), (31, "stale_catalog")):
                    later.now = lambda days=days: self.catalog.now() + days * 86400
                    self.assertEqual(await self.install(later, row), reply, "%d days later, after a restart" % days)
                self.assertIn("30 days", (await later.details({"id": "sample", "source": "custom", "url": CUSTOM_URL}))["hold"]["message"])

    async def test_a_missing_connection_is_told_from_a_list_that_is_wrong(self):
        """Only the first is something the person can do something about."""
        good = self.catalog.fetcher
        self.assertFalse((await self.page())["no_connection"])
        for answer, told in (
            ({"side_effect": fy_net.NetError("network", "Could not find that server")}, True),
            ({"return_value": b"{"}, False),
            ({"side_effect": fy_net.NetError("timeout", "The server took too long")}, True),
            ({"side_effect": fy_net.NetError("blocked_address", "That address is not allowed")}, False),
        ):
            with self.subTest(answer):
                self.catalog.fetcher = mock.AsyncMock(**answer)
                self.assertIs((await self.page())["no_connection"], told)
        self.catalog.fetcher = mock.AsyncMock(side_effect=fy_net.NetError("network", "Could not find that server"))
        self.assertTrue((await self.page())["no_connection"])
        self.catalog.fetcher = good
        self.assertFalse((await self.page())["no_connection"])

    async def test_a_whole_list_that_says_no_is_obeyed_for_good(self):
        """Withdrawing the only plugin, or a new kind of list, is said on purpose. Only a list that can be read ends it."""
        good = self.catalog.fetcher
        withdrawn = {"withdrawn": "It is harmful", "must_know": ["withdrawn"]}
        for what, (reason, stop) in {
            "its only entry is withdrawn": ("unsupported_catalog", document(plugin(**withdrawn))),
            "all entries are withdrawn": ("unsupported_catalog", document(plugin(**withdrawn), plugin(id="other", **withdrawn))),
            "its only entry lost its checksum": ("unsupported_catalog", document(plugin(artifact=None))),
            "no list of entries": ("unsupported_catalog", {"schema": 1, "plugins": None}),
            "something else": ("unsupported_catalog", {"message": "gone"}),
            "a newer kind of list": ("newer_list", {"schema": 2, "plugins": []}),
        }.items():
            with self.subTest(what):
                self.catalog.fetcher = good
                row = (await self.page())["rows"][0]
                self.catalog.fetcher = mock.AsyncMock(return_value=encoded(stop))
                page = await self.page()
                self.assertEqual(([x["id"] for x in page["rows"]], page["hold"]["reason"]), (["sample"], reason))
                self.assertEqual("Update Framey" in page["hold"]["message"], reason == "newer_list")
                self.assertEqual(await self.install(self.catalog, row), "stale_catalog")
                for after in ({"return_value": b"{"}, {"side_effect": OSError("offline")}):
                    self.catalog.fetcher = mock.AsyncMock(**after)
                    self.assertEqual((await self.page())["hold"]["reason"], reason, "a broken file afterwards does not undo it")
                    later = fy_catalog.Catalog(self.host, fetcher=self.catalog.fetcher)
                    self.assertEqual(await self.install(later, row), "stale_catalog", "after a restart")
        self.catalog.fetcher = good
        self.assertEqual(await self.install(self.catalog, (await self.page())["rows"][0]), "sample")

    async def test_a_plugin_withdrawn_beside_others_stays_withdrawn(self):
        row = (await self.page())["rows"][0]
        self.body = document(plugin(must_know=["withdrawn"], withdrawn="It is harmful"), plugin(id="other"))
        self.assertEqual([x["id"] for x in (await self.page())["rows"]], ["other"])
        broken = mock.AsyncMock(return_value=b"{")
        self.catalog.fetcher = broken
        for service in (self.catalog, fy_catalog.Catalog(self.host, fetcher=broken)):
            await service.list({"source": "custom", "url": CUSTOM_URL, "refresh": True})
            self.assertEqual(await self.install(service, row), "not_found")

    async def test_without_a_good_copy_nothing_can_be_installed(self):
        """The list in the package is older than this Framey, so it is only for looking."""
        self.host.ROOT.joinpath("catalog").mkdir()
        self.host.ROOT.joinpath("catalog/index.json").write_bytes(encoded(document()))
        self.catalog.fetcher = mock.AsyncMock(return_value=b"{")
        page = await self.page("stable")
        self.assertEqual((page["origin"], page["hold"]["reason"]), ("bundled", "bundled"))
        self.assertEqual(await self.install(self.catalog, page["rows"][0], source="stable"), "stale_catalog")
        for reason, stop in (("newer_list", {"schema": 2, "plugins": []}), ("unsupported_catalog", {"schema": 1})):
            with self.subTest(reason):
                self.catalog.fetcher = mock.AsyncMock(return_value=encoded(stop))
                page = await self.page("stable")
                self.assertEqual((page["origin"], page["hold"]["reason"]), ("bundled", reason), "a refresh would not help")
                self.assertEqual(await self.install(self.catalog, page["rows"][0], source="stable"), "stale_catalog")
                self.catalog.fetcher = mock.AsyncMock(side_effect=OSError("offline"))
                self.assertEqual((await self.page("stable"))["hold"]["reason"], reason, "still so without a network")

    async def test_a_list_that_was_cut_off_for_its_size_counts_as_not_read(self):
        row = (await self.page())["rows"][0]
        self.catalog.fetcher = None
        cut = {"status": 200, "headers": {}, "text": '{"schema":2}', "b64": None, "truncated": True}
        with mock.patch("fy_net.fetch_plugin", mock.AsyncMock(return_value=cut)):
            self.assertIsNone((await self.page())["hold"])
            self.assertEqual(await self.install(self.catalog, row), "sample")

    async def test_a_saved_copy_with_a_damaged_entry_is_not_used(self):
        self.body = document(plugin(), plugin(id="other"))
        await self.page()
        saved = json.loads(self.catalog.path.read_text())
        next(iter(saved["cache"].values()))["catalog"]["plugins"][0]["source"]["commit"] = "main"
        self.catalog.path.write_text(json.dumps(saved))
        again = fy_catalog.Catalog(self.host, fetcher=mock.AsyncMock(side_effect=OSError("offline")))
        page = await again.list({"source": "custom", "url": CUSTOM_URL})
        self.assertEqual(page["code"], "no_list")


if __name__ == "__main__":
    unittest.main()
