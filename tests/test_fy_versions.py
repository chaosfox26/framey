"""Choosing a version of a plugin: newer, older or the same again, from a list, from GitHub and from what lies here.

Runs the real Store, file swap, settings and start-up repair. Only the network is made up.
"""

import asyncio
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

STORE = "https://github.com/example/framey-plugins"
COMMITS = {v: str(n) * 40 for n, v in enumerate(("0.8.0", "0.9.0", "1.0.0", "1.1.0", "1.2.0"), 1)}
STARTS = "async def call(method, arg):\n    return 1\n"
BROKEN = "raise RuntimeError('made-up fault')\n"
OWN = "https://example.org/lists/mine.json"
# Starts only when its saved mode is one that it knows.
PICKY = """
async def startup(ctx):
    mode = ctx.settings.get("mode", "old")
    if mode not in %r:
        raise RuntimeError("made-up: unknown mode")
async def call(method, arg):
    return 1
"""


class VersionCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.fy.PLATFORM = "linux-aarch64"
        self.live, self.old = self.loader.plugins / "lamp", self.loader.plugins / ".old-lamp"
        self.listed, self.older, self.asked, self.away = {}, [], [], False
        self.more = {}

        async def fetch(url, *_):
            self.asked.append(url)
            if self.away:
                raise OSError("made-up: no network")
            if url.endswith("/versions/lamp.json"):
                if self.older is None:
                    raise self.fy.use("fy_catalog").CatalogError("not_there", "made-up 404")
                value = {"schema": 1, "id": "lamp", "repository": STORE, "path": "lamp"}
                return json.dumps({**value, "versions": self.older, **self.more}).encode()
            rows = [self.listed] if self.listed else []
            return json.dumps({"schema": 1, "name": "Made up", "plugins": rows}).encode()

        self.fy.use("fy_catalog")._service(self.fy.host).fetcher = fetch
        self.fy.load_backends()

    def pack(self, version, backend=None, **more):
        """The package of this version on the made-up GitHub, and its row for a list."""
        meta = {"id": "lamp", "name": "Desk Lamp", "version": version, **more}
        files = {"lamp/plugin.json": json.dumps(meta), "lamp/main.js": "// " + version}
        if backend:
            files["lamp/backend.py"] = backend
        data = H.mkzip(files, top="made-up")
        self.loader.net.archive("example", "framey-plugins", COMMITS[version], data)
        return data

    def older_row(self, version, **more):
        return {"version": version, "commit": COMMITS[version], "updated": "2026-10-01", **more}

    def offer(self, version, **more):
        about = {
            "id": "lamp",
            "name": "Desk Lamp",
            "category": "utilities",
            "updated": "2026-12-01",
        }
        source = {"repository": STORE, "commit": COMMITS[version], "path": "lamp"}
        self.listed = {**about, "version": version, "source": source, **more}

    async def update(self, **more):
        row = await self.loader.core("catalog_details", {"id": "lamp", "refresh": True, **more})
        arg = {"id": "lamp", "identity": row["entry"]["identity"], "confirm": True, **more}
        reply = await self.loader.core("catalog_install", arg)
        self.assertEqual(reply.get("ok"), "lamp", reply)

    async def versions(self, **more):
        reply = await self.loader.core("versions_list", {"id": "lamp", **more})
        self.assertNotIn("error", reply)
        return reply

    async def row(self, version, **more):
        found = await self.versions(**more)
        return next(x for x in found["versions"] if x["version"] == version)

    async def take(self, version, **more):
        row = await self.row(version, **more)
        return await self.press(row, **more)

    async def press(self, row, **more):
        arg = {"id": "lamp", "key": row["key"], "identity": row["identity"], **more}
        return await self.loader.core("versions_take", arg)

    def here(self, folder=None):
        folder = folder or self.live
        return (
            json.loads((folder / "plugin.json").read_text())["version"] if folder.is_dir() else None
        )

    def frozen(self):
        return self.fy.settings()["modules"]["frozen"]

    @property
    def config(self):
        return self.fy.host.dirs("lamp").config

    def save(self, **values):
        self.config.mkdir(parents=True, exist_ok=True)
        (self.config / "settings.json").write_text(json.dumps(values))

    def saved(self):
        return json.loads((self.config / "settings.json").read_text())


class ListTests(VersionCase):
    async def installed(self, version="1.1.0", backend=None):
        self.pack(version, backend)
        self.offer(version)
        await self.update()

    async def test_every_version_of_the_list_can_be_chosen_down_up_and_again(self):
        for version in ("0.9.0", "1.0.0"):
            self.pack(version)
        await self.installed()
        self.older = [self.older_row("1.0.0", notes="Brighter."), self.older_row("0.9.0")]
        found = await self.versions()
        self.assertEqual([x["version"] for x in found["versions"]], ["1.1.0", "1.0.0", "0.9.0"])
        self.assertEqual([x["here"] for x in found["versions"]], [True, False, False])
        self.assertEqual([x["newest"] for x in found["versions"]], [True, False, False])
        self.assertEqual(found["versions"][1]["notes"], "Brighter.")
        self.assertEqual(found["versions"][1]["day"], "2026-10-01")
        self.assertTrue(all(x["fits"] for x in found["versions"]))

        reply = await self.take("0.9.0")
        self.assertEqual(
            (reply.get("ok"), self.here(), self.here(self.old)), ("lamp", "0.9.0", "1.1.0"), reply
        )
        self.assertEqual(self.frozen()["lamp"]["version"], "0.9.0")
        self.assertTrue((await self.versions())["stays"])

        (self.live / "main.js").write_text("damaged")
        self.save(color="red")
        reply = await self.take("0.9.0")
        self.assertEqual(reply.get("ok"), "lamp", reply)
        self.assertEqual((self.live / "main.js").read_text(), "// 0.9.0")
        self.assertEqual((self.saved(), self.here(self.old)), ({"color": "red"}, "1.1.0"))
        self.assertIn(
            "lamp", self.frozen(), "the same version again changes nothing about where it stays"
        )

        reply = await self.take("1.1.0")
        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.1.0"), reply)
        self.assertEqual(self.frozen(), {}, "the newest one takes updates again")

    async def test_a_plugin_that_is_not_here_can_begin_with_an_older_version(self):
        self.pack("1.0.0")
        self.offer("1.1.0")
        self.older = [self.older_row("1.0.0")]
        found = await self.versions(source="stable")
        self.assertFalse(any(x["here"] for x in found["versions"]))
        reply = await self.take("1.0.0", source="stable")
        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)
        self.assertIn("lamp", self.frozen())

    async def test_nothing_is_asked_of_anybody_before_the_page_is_opened(self):
        await self.installed()
        self.asked.clear()
        for method, arg in (
            ("list", None),
            ("catalog_details", {"id": "lamp"}),
            ("update_news", None),
        ):
            await self.loader.core(method, arg)
        self.assertFalse([x for x in self.asked if "versions" in x])
        await self.versions()
        beside = self.fy.use("fy_catalog").DEFAULT_URL.replace("index.json", "versions/lamp.json")
        self.assertEqual([x for x in self.asked if "versions" in x], [beside])

    async def test_a_version_that_does_not_fit_or_was_withdrawn_says_why_and_cannot_be_chosen(self):
        self.pack("1.0.0")
        await self.installed()
        self.older = [
            self.older_row("1.0.0", framey={"max": "0.0.1"}),
            self.older_row("0.9.0", withdrawn="It lost what people had saved."),
        ]
        for version, why in (("1.0.0", "Framey"), ("0.9.0", "It lost what people had saved.")):
            row = await self.row(version)
            self.assertFalse(row["fits"])
            self.assertIn(why, row["why"])
            self.assertIn("error", await self.press(row))
        self.assertEqual((self.here(), self.frozen()), ("1.1.0", {}))

    async def test_a_version_that_went_away_between_looking_and_pressing(self):
        self.pack("1.0.0")
        await self.installed()
        self.older = [self.older_row("1.0.0")]
        row = await self.row("1.0.0")
        for now in (
            [],
            [self.older_row("1.0.0", withdrawn="No.")],
            [self.older_row("1.0.0", updated="2026-10-02")],
        ):
            self.older = now
            reply = await self.press(row)
            self.assertEqual(reply.get("code"), "stale_catalog", reply)
        self.assertEqual((self.here(), self.here(self.old), self.frozen()), ("1.1.0", None, {}))

    async def test_a_wrong_fingerprint_changes_nothing(self):
        data = self.pack("1.0.0")
        await self.installed()
        good = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        self.older = [self.older_row("1.0.0", artifact={**good, "sha256": "e" * 64})]
        reply = await self.take("1.0.0")
        self.assertEqual(reply.get("code"), "digest_mismatch", reply)
        self.assertEqual((self.here(), self.here(self.old), self.frozen()), ("1.1.0", None, {}))
        self.older = [self.older_row("1.0.0", artifact=good)]
        self.assertEqual((await self.take("1.0.0")).get("ok"), "lamp")

    async def test_a_file_about_another_plugin_or_a_broken_one_gives_no_older_versions(self):
        self.pack("1.0.0")
        await self.installed()
        self.older = [self.older_row("1.0.0")]
        for change in (
            {"id": "other"},
            {"repository": STORE + "-2"},
            {"path": "x"},
            {"schema": 2},
            {"versions": {}},
        ):
            with self.subTest(change):
                self.more = change
                found = await self.versions()
                self.assertEqual([x["version"] for x in found["versions"]], ["1.1.0"])
                self.assertTrue(found["note"])
        self.more, self.older = {}, None
        self.assertEqual(
            (await self.versions())["note"], "", "no file: the list just has no older ones"
        )

    async def test_one_commit_twice_is_one_row_and_more_than_forty_say_so(self):
        await self.installed()
        self.older = [self.older_row("1.0.0"), self.older_row("1.0.0", notes="Again.")]
        found = await self.versions()
        self.assertEqual([x["version"] for x in found["versions"]], ["1.1.0", "1.0.0"])
        self.assertEqual(found["note"], "")
        row = self.older_row("1.0.0")
        self.older = [{**row, "version": "0.%d.0" % n, "commit": "%040x" % n} for n in range(41)]
        found = await self.versions()
        self.assertEqual(len(found["versions"]), 41)
        self.assertIn("older ones", found["note"])

    async def test_one_bad_row_is_left_out_alone(self):
        await self.installed()
        self.older = [{"version": "1.0.0", "commit": "main"}, 7, self.older_row("0.9.0")]
        self.assertEqual(
            [x["version"] for x in (await self.versions())["versions"]], ["1.1.0", "0.9.0"]
        )

    async def test_somebodys_own_list_does_the_same(self):
        where = {"source": "custom", "url": OWN}
        self.pack("1.0.0")
        self.pack("1.1.0")
        self.offer("1.1.0")
        await self.update(**where)
        self.older = [self.older_row("1.0.0")]
        self.asked.clear()
        reply = await self.take("1.0.0")
        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)
        self.assertIn("https://example.org/lists/versions/lamp.json", self.asked)
        receipt = self.fy.use("fy_receipts").read_receipt(self.live)
        self.assertEqual(receipt["list"], where)
        self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")

    async def test_going_back_on_purpose_is_not_undone_by_the_next_update(self):
        self.pack("1.0.0")
        await self.installed()
        self.older = [self.older_row("1.0.0")]
        await self.take("1.0.0")
        self.pack("1.2.0")
        self.offer("1.2.0")
        entry = (await self.loader.core("catalog_details", {"id": "lamp", "refresh": True}))[
            "entry"
        ]
        self.assertFalse(entry["eligible"])
        self.assertEqual(self.here(), "1.0.0")
        await self.loader.core("mod_freeze", {"id": "lamp", "frozen": False})
        await self.update()
        self.assertEqual(self.here(), "1.2.0")

    async def test_a_version_that_does_not_start_leaves_everything_as_it_was(self):
        self.pack("1.0.0", BROKEN)
        await self.installed(backend=STARTS)
        self.save(color="red")
        self.older = [self.older_row("1.0.0")]
        reply = await self.take("1.0.0")
        self.assertIn("error", reply)
        self.assertEqual(
            (self.here(), self.frozen(), self.saved()), ("1.1.0", {}, {"color": "red"})
        )

    async def test_what_must_not_be_replaced_is_still_refused(self):
        self.pack("1.0.0")
        await self.installed()
        self.older = [self.older_row("1.0.0")]
        row = await self.row("1.0.0")
        (self.live / ".git").mkdir()
        reply = await self.press(row)
        self.assertIn("Git", reply["error"])
        self.assertEqual((self.here(), self.frozen()), ("1.1.0", {}))
        found = await self.versions()
        self.assertFalse(any(x["fits"] for x in found["versions"]))


class BackTests(VersionCase):
    """The copy kept from the last update: one press, no connection."""

    async def updated(self, first=None, then=None, before=None, **more):
        self.pack("1.0.0", first)
        self.offer("1.0.0")
        await self.update()
        if before:
            self.save(**before)
        self.pack("1.1.0", then, **more)
        self.offer("1.1.0")
        await self.update()
        self.assertEqual((self.here(), self.here(self.old)), ("1.1.0", "1.0.0"))

    async def back(self):
        return await self.loader.core("versions_back", {"id": "lamp"})

    async def listed_row(self):
        return next(x for x in await self.loader.core("list") if x["id"] == "lamp")

    async def test_back_and_forward_again_without_a_connection(self):
        await self.updated(before={"color": "red"})
        self.save(color="blue")
        self.away = True
        self.assertEqual(
            (await self.listed_row())["kept"], {"version": "1.0.0", "older": True, "worked": True}
        )
        self.assertEqual(await self.back(), {"ok": "lamp", "version": "1.0.0", "settings": False})
        self.assertEqual((self.here(), self.here(self.old)), ("1.0.0", "1.1.0"))
        self.assertEqual(self.saved(), {"color": "blue"}, "the settings stay")
        self.assertEqual(self.frozen()["lamp"]["version"], "1.0.0")
        self.assertFalse((self.live / ".framey-settings").exists())
        self.assertEqual(
            (await self.listed_row())["kept"], {"version": "1.1.0", "older": False, "worked": True}
        )
        self.assertEqual((await self.back())["version"], "1.1.0")
        self.assertEqual((self.here(), self.here(self.old), self.frozen()), ("1.1.0", "1.0.0", {}))

    async def test_without_a_connection_the_page_still_offers_what_lies_here(self):
        await self.updated()
        self.away = True
        found = await self.versions()
        self.assertEqual(
            [(x["version"], x["kept"]) for x in found["versions"]],
            [("1.1.0", False), ("1.0.0", True)],
        )
        self.assertTrue(found["note"])
        reply = await self.take("1.0.0")
        self.assertEqual((reply.get("ok"), self.here()), ("lamp", "1.0.0"), reply)

    async def test_settings_from_then_come_back_when_the_data_has_another_version(self):
        await self.updated(STARTS, STARTS, before={"color": "red"}, data_version=2)
        self.save(colors=["red", "blue"])
        self.assertEqual(await self.back(), {"ok": "lamp", "version": "1.0.0", "settings": True})
        self.assertEqual(self.saved(), {"color": "red"})
        self.save(color="green")
        self.assertEqual(await self.back(), {"ok": "lamp", "version": "1.1.0", "settings": True})
        self.assertEqual(
            self.saved(), {"colors": ["red", "blue"]}, "nothing of the newer ones was lost"
        )
        await self.back()
        self.assertEqual(self.saved(), {"color": "green"})

    async def test_settings_from_then_come_back_when_the_older_one_does_not_start_with_todays(self):
        await self.updated(PICKY % (["old"],), PICKY % (["old", "new"],), before={"mode": "old"})
        self.save(mode="new")
        self.assertEqual(await self.back(), {"ok": "lamp", "version": "1.0.0", "settings": True})
        self.assertEqual((self.here(), self.saved()), ("1.0.0", {"mode": "old"}))

    async def test_when_the_older_one_does_not_start_at_all_everything_is_as_before(self):
        await self.updated(STARTS, STARTS, before={"color": "red"})
        self.save(color="blue")
        (self.old / "backend.py").write_text(BROKEN)
        reply = await self.back()
        self.assertIn("1.1.0", reply["error"])
        self.assertEqual((self.here(), self.here(self.old)), ("1.1.0", "1.0.0"))
        self.assertEqual((self.saved(), self.frozen()), ({"color": "blue"}, {}))
        self.assertEqual(await self.fy.backend("lamp", "x", 1), 1)

    async def test_when_it_cannot_be_kept_that_it_stays_everything_is_as_before(self):
        await self.updated(STARTS, STARTS, before={"mode": "old"})
        self.save(mode="new")
        full = OSError(28, "made-up: the disk is full")
        with mock.patch.object(self.fy.use("fy_hold"), "hold", side_effect=full):
            self.assertIn("error", await self.back())
        self.assertEqual((self.here(), self.here(self.old)), ("1.1.0", "1.0.0"))
        self.assertEqual((self.saved(), self.frozen()), ({"mode": "new"}, {}))

    async def test_framey_ended_in_the_middle_never_leaves_half_a_plugin(self):
        """At every rename: the next start has one whole version in place and the other beside it."""
        real, step = Path.rename, 0

        class Cut(BaseException):
            pass

        while True:
            step += 1
            count = 0

            def rename(path, target, stop=step):
                nonlocal count
                count += 1
                if count == stop:
                    raise Cut
                return real(path, target)

            if self.live.exists():
                await self.loader.core("uninstall", {"id": "lamp", "purge": True})
            await self.updated(before={"color": "red"}, data_version=2)
            self.save(color="blue")
            with mock.patch.object(Path, "rename", rename):
                try:
                    await self.fy.use("fy_versions").METHODS["versions_back"](
                        self.fy.host, {"id": "lamp"}
                    )
                    finished = True
                except Cut:
                    finished = False
            self.fy.recover()
            with self.subTest(step=step, finished=finished):
                pair = (self.here(), self.here(self.old))
                self.assertIn(pair, (("1.1.0", "1.0.0"), ("1.0.0", "1.1.0")))
                self.assertIn(self.saved(), ({"color": "red"}, {"color": "blue"}))
                self.assertEqual(
                    [x.name for x in self.loader.plugins.iterdir() if x.name.startswith(".")],
                    [".old-lamp"],
                )
            if finished:
                break
        self.assertGreater(step, 3)

    async def test_after_an_earlier_cut_it_is_refused_and_the_plugin_goes_on(self):
        await self.updated(STARTS, STARTS)
        (self.loader.plugins / ".hold-lamp").mkdir()
        self.assertIn("Restart Framey", (await self.back())["error"])
        self.assertEqual((self.here(), self.frozen()), ("1.1.0", {}))
        self.assertIn("lamp", self.fy.host.supervisor.status(), "its program runs again")

    async def test_a_withdrawn_one_that_lies_here_can_be_used_and_keeps_its_warning(self):
        await self.updated()
        self.older = [self.older_row("1.0.0", withdrawn="It lost what people had saved.")]
        row = await self.row("1.0.0")
        self.assertEqual((row["kept"], row["fits"]), (True, True))
        self.assertEqual(row["why"], "It lost what people had saved.")
        self.older = [self.older_row("1.0.0", framey={"max": "0.0.1"})]
        self.assertEqual((await self.row("1.0.0"))["why"], "", "only a warning is repeated there")

    async def test_a_link_goes_back_only_the_old_way(self):
        await self.updated()
        own = Path(self.fy.HOME) / "my-lamp"
        self.live.rename(own)
        self.live.symlink_to(own, target_is_directory=True)
        row = await self.listed_row()
        self.assertEqual((row["own_way"], row["kept"]), (True, None))
        self.assertEqual((await self.back()).get("code"), "linked")
        self.assertEqual((self.here(), self.here(self.old)), ("1.1.0", "1.0.0"))
        self.assertTrue(self.live.is_symlink())

    async def test_its_part_with_rights_changes_before_it_starts(self):
        """Both ways back, and when the version before does not start. The part can be the plugin's own program."""
        for way, then in (
            ("versions_back", STARTS),
            ("rollback", STARTS),
            ("versions_back", BROKEN),
        ):
            with self.subTest(way=way, starts=then is STARTS):
                if self.live.exists():
                    await self.loader.core("uninstall", {"id": "lamp", "purge": True})
                await self.updated(STARTS, STARTS)
                (self.old / "backend.py").write_text(then)
                admin, seen, real = self.fy.use("fy_admin"), [], self.fy.reload

                async def settle(host, only=None, seen=seen):
                    seen.append("rights " + self.here())

                async def reload(pid=None, *a, seen=seen, real=real, **k):
                    seen.append("start " + self.here())
                    return await real(pid, *a, **k)

                with (
                    mock.patch.object(admin, "settle", settle),
                    mock.patch.object(self.fy, "reload", reload),
                ):
                    await self.loader.core(
                        way, {"id": "lamp"} if way == "versions_back" else "lamp"
                    )
                self.assertEqual(seen[:2], ["rights 1.0.0", "start 1.0.0"])
                if then is BROKEN:
                    self.assertEqual(seen[-2:], ["rights 1.1.0", "start 1.1.0"])

    async def test_who_never_updated_has_nothing_to_go_back_to(self):
        self.pack("1.0.0")
        self.offer("1.0.0")
        await self.update()
        self.assertIsNone((await self.listed_row())["kept"])
        self.assertIn("error", await self.back())
        self.assertEqual(self.frozen(), {})

    async def test_a_copy_that_does_not_fit_this_framey_is_not_put_back(self):
        await self.updated()
        meta = json.loads((self.old / "plugin.json").read_text())
        (self.old / "plugin.json").write_text(json.dumps({**meta, "framey": {"max": "0.0.1"}}))
        self.assertIn("error", await self.back())
        self.assertEqual((self.here(), self.frozen()), ("1.1.0", {}))

    async def test_removing_with_its_settings_leaves_no_copy_of_them(self):
        await self.updated(before={"color": "a-made-up-secret"})
        await self.loader.core("uninstall", {"id": "lamp", "purge": True})
        left = [
            p
            for p in self.loader.base.rglob("*")
            if p.is_file() and b"a-made-up-secret" in p.read_bytes()
        ]
        self.assertEqual(left, [])

    async def test_the_older_button_holds_it_as_well(self):
        await self.updated()
        self.assertEqual(await self.loader.core("rollback", "lamp"), {"ok": "lamp"})
        self.assertEqual((self.here(), self.frozen()["lamp"]["version"]), ("1.0.0", "1.0.0"))


class GitHubTests(VersionCase):
    async def asyncSetUp(self):
        await VersionCase.asyncSetUp(self)
        rows = []
        for version in ("1.1.0", "1.0.0", "0.9.0"):
            meta = {"id": "lamp", "name": "Desk Lamp", "version": version}
            files = {"plugin.json": json.dumps(meta), "main.js": "// " + version}
            self.loader.net.archive("example", "lamp", COMMITS[version], H.mkzip(files, top="lamp"))
            self.loader.net.commit("example", "lamp", "v" + version, COMMITS[version])
            rows.append(
                {
                    "tag_name": "v" + version,
                    "published_at": "2026-10-01T10:00:00Z",
                    "body": "What changed in " + version,
                    "html_url": "https://github.com/example/lamp/releases/tag/v" + version,
                }
            )
        self.loader.net.json("example/lamp/releases?per_page=10&page=1", rows)
        more = {
            "extra": {".source": "https://github.com/example/lamp", ".version": COMMITS["1.0.0"]}
        }
        self.loader.plugin("lamp", {"name": "Desk Lamp", "version": "1.0.0"}, "// 1.0.0", **more)

    async def test_up_down_and_again_without_a_question(self):
        found = await self.versions()
        self.assertEqual([x["version"] for x in found["versions"]], ["1.1.0", "1.0.0", "0.9.0"])
        self.assertEqual(found["versions"][0]["notes"], "What changed in 1.1.0")
        self.assertEqual(found["versions"][0]["day"], "2026-10-01")
        for version, held in (("0.9.0", True), ("1.0.0", True), ("1.1.0", False)):
            reply = await self.take(version)
            self.assertEqual((reply.get("ok"), self.here()), ("lamp", version), reply)
            self.assertEqual("lamp" in self.frozen(), held)
        (self.live / "main.js").write_text("damaged")
        self.assertEqual((await self.take("1.1.0")).get("ok"), "lamp")
        self.assertEqual((self.live / "main.js").read_text(), "// 1.1.0")
        self.assertEqual(self.here(self.old), "1.0.0")

    async def test_no_connection(self):
        self.loader.net.routes.clear()
        found = await self.versions()
        self.assertEqual([x["version"] for x in found["versions"]], ["1.0.0"])
        self.assertTrue(found["note"])

    async def test_one_that_no_list_names_stands_in_its_place(self):
        meta = json.loads((self.live / "plugin.json").read_text())
        (self.live / "plugin.json").write_text(json.dumps({**meta, "version": "0.9.5"}))
        (self.live / ".version").write_text("9" * 40)
        found = (await self.versions())["versions"]
        self.assertEqual([x["version"] for x in found], ["1.1.0", "1.0.0", "0.9.5", "0.9.0"])
        self.assertEqual([x["here"] for x in found], [False, False, True, False])


class FileTests(VersionCase):
    async def test_a_plugin_from_a_file_has_what_lies_here(self):
        self.loader.plugin("lamp", {"name": "Desk Lamp", "version": "1.0.0"}, "// 1.0.0")
        found = await self.versions()
        self.assertEqual([(x["version"], x["here"]) for x in found["versions"]], [("1.0.0", True)])
        self.assertTrue(found["note"])
        self.assertFalse(found["versions"][0]["fits"])


class PageTests(VersionCase):
    async def test_the_page_comes_only_when_it_is_opened(self):
        self.assertNotIn("fy-home-versions.js", self.fy.PANEL_JS)
        sent = []

        async def send_part(file):
            sent.append(file)

        with mock.patch.object(self.fy, "send_part", send_part, create=True):
            self.assertEqual(await self.loader.core("versions_list", {"page": True}), {"ok": True})
        self.assertEqual((sent, self.asked), (["fy-home-versions.js"], []))

    async def test_arguments_that_make_no_sense_are_refused(self):
        for method in ("versions_list", "versions_take", "versions_back"):
            for arg in (None, 7, {}, {"id": "../x"}, {"id": "nobody"}, {"id": "lamp", "source": 5}):
                with self.subTest(method=method, arg=arg):
                    self.assertIn("error", await self.loader.core(method, arg))


if __name__ == "__main__":
    unittest.main()
