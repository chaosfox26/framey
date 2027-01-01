"""A Decky plugin from a ZIP on the headset or from a link: what is said first, what goes in, and what an update keeps."""

import hashlib
import io
import json
import pathlib
import sys
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from decky_runtime import catalog as decky
from decky_runtime import runtime as provider

LINK = "https://github.com/example-maker/desk-lamp"
API = "example-maker/desk-lamp/releases/"
SOURCE = LINK + "/archive/HEAD.zip"
FEED = decky.SOURCES["decky_stable"]["url"]
WORKS = "class Plugin:\n    async def _main(self):\n        pass\n"


def package(version="1.0.0", name="Desk Lamp", flags=(), **files):
    about = {"name": name, "author": "Example Maker", "flags": list(flags), "api_version": 1}
    inside = {
        "plugin.json": json.dumps(about),
        "package.json": json.dumps({"version": version, "type": "module"}),
        "dist/index.js": "export default () => ({content: null});",
        "main.py": WORKS,
        **files,
    }
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for path, value in inside.items():
            if value is not None:
                archive.writestr("Desk Lamp/" + path, value)
    return stream.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class DeckyCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.net = self.loader.fy, self.loader.net
        self.fy.PLATFORM = "linux-aarch64"
        self.downloads = pathlib.Path(self.fy.HOME) / "Downloads"
        self.downloads.mkdir(parents=True)
        public = mock.patch("fy_net._gai", lambda h, p: ["93.184.216.34"])
        public.start()
        self.addCleanup(public.stop)
        # The part that fetches and checks Decky support has its own tests.
        self.state = {
            "enabled": True,
            "installed": True,
            "resting": False,
            "error": None,
            "requested_enabled": False,
        }
        self.lease = SimpleNamespace(entry=provider)
        part = self.fy.use("fy_decky_runtime")
        for name, does in {
            "acquire": lambda host: self.lease,
            "current": lambda host, lease: self.state["enabled"] and lease is self.lease,
            "status": lambda host: dict(self.state),
            "allowed": lambda host, manifest: True,
            "before_start": lambda host, manifest: (),
        }.items():
            patched = mock.patch.object(part, name, does)
            patched.start()
            self.addCleanup(patched.stop)
        self.addAsyncCleanup(provider.shutdown, self.fy.host)
        self.health = ""  # Whether a helper starts has tests of its own. Here it is only said.

        async def healthy(pid):
            return self.health

        self.fy.host.backend_check = healthy
        self.feed = []
        catalog = self.catalog = self.fy.use("fy_catalog")._service(self.fy.host)

        async def fetcher(url, limit):
            if self.feed is None or url != FEED:
                raise OSError("made-up: no connection")
            return json.dumps(self.feed).encode()

        async def archives(url, limit):
            return self.net.routes[url]

        catalog.fetcher, catalog.archive_fetcher = fetcher, archives

    def put(self, data, name="lamp.zip"):
        (self.downloads / name).write_bytes(data)
        return data

    async def look(self, name="lamp.zip"):
        return await self.loader.core("file_look", {"place": "downloads", "path": name})

    async def install(self, seen, name="lamp.zip", **more):
        arg = {
            "place": "downloads",
            "path": name,
            "identity": seen.get("identity"),
            "confirm": True,
        }
        return await self.loader.core("file_install", {**arg, **more})

    def listed(self, *versions, name="Desk Lamp"):
        rows = [{"name": n, "hash": sha(d)} for n, d in versions]
        self.feed = [{"id": 31, "name": name, "author": "store-name", "versions": rows}]
        self.lease.entry._SERVICES.pop(
            self.fy.host, None
        )  # A new day: the list from before is not used any more.
        for kept in pathlib.Path(self.fy.HOME).rglob("decky-catalog.json"):
            kept.unlink()

    def receipt(self, pid):
        return json.loads((self.loader.plugins / pid / ".catalog.json").read_text())


class FromAFile(DeckyCase):
    async def test_it_says_what_it_is_first_and_one_press_puts_exactly_that_in(self):
        data = self.put(package())
        before = sorted(p.name for p in self.loader.plugins.iterdir())
        seen = await self.look()
        self.assertNotIn("error", seen)
        self.assertEqual(
            [
                seen[k]
                for k in ("format", "name", "version", "maker", "identity", "eligible", "installed")
            ],
            ["decky", "Desk Lamp", "1.0.0", "Example Maker", sha(data), True, ""],
        )
        self.assertEqual((seen["listed"], seen["administrator"], seen["program"]), ("", "", True))
        self.assertEqual(sorted(p.name for p in self.loader.plugins.iterdir()), before)
        done = await self.install(seen)
        self.assertEqual((done.get("ok"), done.get("updated")), (seen["id"], False), done)
        folder = self.loader.plugins / seen["id"]
        self.assertEqual((folder / "vendor/decky/main.py").read_text(), WORKS)
        self.assertEqual(self.receipt(seen["id"])["source"], {"id": "decky_file"})
        self.assertEqual(self.receipt(seen["id"])["hash"], sha(data))

    async def test_a_file_that_changed_after_the_look_stays_out(self):
        self.put(package())
        seen = await self.look()
        self.put(package("1.0.1"))
        self.assertEqual((await self.install(seen))["code"], "changed")
        self.assertFalse((self.loader.plugins / seen["id"]).exists())

    async def test_without_a_connection_it_goes_in_all_the_same(self):
        self.feed = None
        self.put(package())
        seen = await self.look()
        self.assertTrue(seen["eligible"], seen)
        self.assertEqual((await self.install(seen)).get("ok"), seen["id"])

    async def test_one_that_decky_lists_counts_as_that_one(self):
        """So that later versions come from there, and nobody has it twice."""
        same, other = package("2.0.0"), package("2.1.0")
        self.listed(("2.0.0", same))
        self.put(same)
        seen = await self.look()
        self.assertEqual((seen["id"], seen["listed"]), ("decky-31", "same"))
        self.assertEqual((await self.install(seen)).get("ok"), "decky-31")
        self.assertEqual(self.receipt("decky-31")["source"], decky.SOURCES["decky_stable"])
        self.put(other)
        self.assertEqual((await self.look())["listed"], "name")

    async def test_an_update_keeps_the_settings_and_the_version_from_before(self):
        self.put(package())
        pid = (await self.look())["id"]
        self.assertEqual((await self.install(await self.look())).get("ok"), pid)
        settings = pathlib.Path(self.fy.HOME) / ".config/framey/plugins" / pid
        settings.mkdir(parents=True, exist_ok=True)
        (settings / "settings.json").write_text('{"light": 7}')
        self.put(package("1.1.0"))
        seen = await self.look()
        self.assertEqual((seen["id"], seen["installed"], seen["older"]), (pid, "1.0.0", False))
        done = await self.install(seen)
        self.assertEqual(
            (done.get("ok"), done.get("version"), done.get("updated")), (pid, "1.1.0", True), done
        )
        self.assertEqual((settings / "settings.json").read_text(), '{"light": 7}')
        self.assertTrue((self.loader.plugins / (".old-" + pid)).is_dir())
        listed = await self.loader.core("versions_list", {"id": pid})
        self.assertEqual([x["version"] for x in listed["versions"]], ["1.1.0", "1.0.0"], listed)
        self.assertRegex(listed["note"], "came from a file")

    async def test_no_list_is_asked_about_one_that_came_as_a_file(self):
        """No Store has it, so its page, the daily check and a report say where it really came from."""
        host = self.fy.host
        self.put(package())
        pid = (await self.install(await self.look()))["ok"]
        self.net.calls.clear()
        manifest = json.loads((self.loader.plugins / pid / "plugin.json").read_text())
        self.assertEqual(await host.use("fy_update_news").from_store(host, [manifest]), {})
        self.assertEqual(self.net.calls, [])
        self.assertRegex(host.use("fy_plugins").source(host, manifest)[1], "came from a file")
        self.assertIsNone(host.use("fy_card_update").came_from(host, pid))
        where, _ = host.use("fy_test_report")._origin(
            host, {**manifest, "_framey_decky_managed": True}
        )
        self.assertRegex(where, "^A Decky plugin from a file")

    async def test_one_over_a_plugin_of_the_store_goes_on_getting_that_stores_updates(self):
        first = package("2.0.0")
        self.listed(("2.0.0", first))
        self.put(first)
        await self.install(await self.look())
        self.put(package("2.0.5"))
        done = await self.install(await self.look())
        self.assertEqual((done.get("ok"), done.get("updated")), ("decky-31", True), done)
        self.assertEqual(self.receipt("decky-31")["source"], decky.SOURCES["decky_stable"])
        self.listed(("2.1.0", package("2.1.0")), ("2.0.0", first))
        found = await self.loader.core(
            "catalog_details", {"source": "decky_stable", "id": "decky-31", "refresh": True}
        )
        self.assertTrue(found["entry"]["update_available"], found)

    async def test_an_older_one_stays_until_the_person_says_otherwise(self):
        self.put(package("1.1.0"))
        pid = (await self.install(await self.look()))["ok"]
        self.put(package("1.0.0"))
        seen = await self.look()
        self.assertTrue(seen["older"])
        self.assertEqual((await self.install(seen)).get("ok"), pid)
        self.assertEqual(self.fy.settings()["modules"]["frozen"][pid]["version"], "1.0.0")
        self.put(package("1.2.0"))
        seen = await self.look()
        self.assertEqual((seen["eligible"], seen["code"]), (False, "frozen"))

    async def test_a_broken_one_leaves_what_was_there(self):
        self.put(package())
        pid = (await self.install(await self.look()))["ok"]
        self.put(package("1.1.0"))
        self.health = "made-up: it ends at once"
        reply = await self.install(await self.look())
        self.assertIn("error", reply)
        self.assertEqual(
            json.loads((self.loader.plugins / pid / "plugin.json").read_text())["version"], "1.0.0"
        )

    async def test_two_of_other_names_never_share_a_folder(self):
        for name in ("Desk Lamp", "Desk-Lamp!", "灯", "7"):
            self.put(package(name=name))
            seen = await self.look()
            self.assertRegex(seen["id"], r"\Adecky-[a-z0-9-]*[a-z][a-z0-9-]*\Z")
            self.assertLessEqual(len(seen["id"]), 32)
            self.assertEqual((await self.install(seen)).get("ok"), seen["id"], name)
        self.assertEqual(len(list(self.loader.plugins.glob("decky-*"))), 4)


    async def test_one_from_before_its_name_was_written_down_is_updated_too(self):
        """The first test versions kept no name. Such a plugin was looked for in vain, and then stood in the way."""
        first = package("2.0.0")
        self.listed(("2.0.0", first))
        self.put(first)
        await self.install(await self.look())
        path = self.loader.plugins / "decky-31/.catalog.json"
        path.write_text(json.dumps({k: v for k, v in self.receipt("decky-31").items() if k != "name"}))
        self.put(package("2.1.0"))
        seen = await self.look()
        self.assertEqual((seen["id"], seen["installed"]), ("decky-31", "2.0.0"))
        done = await self.install(seen)
        self.assertEqual((done.get("ok"), done.get("updated")), ("decky-31", True), done)
        self.assertEqual(self.receipt("decky-31")["name"], "Desk Lamp")


class WhatIsSaidFirst(DeckyCase):
    def by(self, author, version="1.0.0"):
        about = {"name": "Desk Lamp", "author": author, "flags": [], "api_version": 1}
        return self.put(package(version, **{"plugin.json": json.dumps(about)}))

    async def test_another_makers_plugin_of_the_same_name_is_no_update(self):
        """It takes the place of the one that is here and gets its settings, so that is said, as for Framey's own."""
        self.by("Example Maker")
        seen = await self.look()
        self.assertEqual(seen["replaces"], "")
        await self.install(seen)
        self.by("Example Maker ", "1.1.0")
        self.assertEqual((await self.look())["replaces"], "", "the same maker")
        self.by("", "1.1.0")
        self.assertEqual((await self.look())["replaces"], "", "nobody can tell")
        self.by("Somebody Else", "1.1.0")
        self.assertEqual((await self.look())["replaces"], "Desk Lamp by Example Maker")

    async def test_rights_that_are_on_already_are_not_called_off(self):
        data = self.put(package(flags=["root"]))
        self.listed(("1.0.0", data))
        await self.install(await self.look())
        self.assertFalse((await self.look())["rights_on"])
        with mock.patch.object(self.fy.use("fy_admin"), "has", lambda host, pid: "backend"):
            self.assertTrue((await self.look())["rights_on"])

    async def test_a_page_that_cannot_be_read_as_text_is_refused_at_the_look(self):
        self.put(package(**{"dist/index.js": b"export default () => ({content: '\xff\xfe'});"}))
        seen = await self.look()
        self.assertEqual((seen["eligible"], seen["code"]), (False, "decky_unfit"), seen)
        self.assertRegex(seen["reason"], "UTF-8")

    async def test_two_plugins_in_one_file_are_said_to_be_two(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for name in ("lamp", "clock"):
                archive.writestr(name + "/plugin.json", json.dumps({"name": name, "flags": []}))
                archive.writestr(name + "/dist/index.js", "1")
        self.put(stream.getvalue())
        self.assertRegex((await self.look())["error"], "more than one plugin")

    async def test_a_framey_plugin_with_a_mistake_is_not_called_a_decky_one(self):
        meta = {"id": "Bad Id!", "name": "Lamp", "version": "1.0.0"}
        self.put(H.mkzip({"plugin.json": json.dumps(meta), "main.js": "1", "main.py": "1"}))
        self.assertEqual((await self.look()).get("code"), "bad_name")

    async def test_rights_are_a_switch_later_and_only_for_the_stores_own_package(self):
        self.put(package(flags=["root"]))
        seen = await self.look()
        self.assertEqual(
            (seen["eligible"], seen["administrator"], seen["rights_here"]), (True, "backend", False)
        )
        pid = (await self.install(seen))["ok"]
        self.assertIn("ordinary list", self.fy.use("fy_admin").refused(self.fy.host, pid))
        data = self.put(package(flags=["root"], name="Night Lamp"))
        self.listed(("1.0.0", data), name="Night Lamp")
        self.assertTrue((await self.look())["rights_here"])
        newest = package("2.0.0", flags=["root"], name="Night Lamp")
        self.listed(("2.0.0", newest), ("1.0.0", data), name="Night Lamp")
        self.assertFalse((await self.look())["rights_here"], "the part fetches only the newest one")

    async def test_what_framey_lacks_for_it_is_found_by_reading(self):
        page = "routerHook.addPatch('/library', x => x); appDetailsStore.GetAppDetails(1);"
        self.put(package(**{"dist/index.js": page}))
        self.assertEqual((await self.look())["lacks"], ["7", "5"])

    async def test_one_that_framey_keeps_out_says_why(self):
        self.put(package(flags=["made-up-flag"]))
        seen = await self.look()
        self.assertFalse(seen["eligible"])
        self.assertIn("made-up-flag", seen["reason"])
        self.assertIn("error", await self.install(seen))

    async def test_a_package_without_a_built_page_says_so(self):
        self.put(package(**{"dist/index.js": None, "src/index.tsx": "x"}))
        seen = await self.look()
        self.assertEqual((seen["eligible"], seen["code"]), (False, "not_built"))
        self.assertRegex(seen["reason"], "source")
        self.assertEqual((await self.install(seen))["code"], "not_built")

    async def test_programs_from_elsewhere_are_named_and_need_the_yes(self):
        tool = b"#!/bin/sh\necho made up\n"
        self.net.routes["https://example.com/tool"] = tool
        remote = [{"name": "tool", "url": "https://example.com/tool", "sha256hash": sha(tool)}]
        about = json.dumps({"version": "1.0.0", "type": "module", "remote_binary": remote})
        self.put(package(**{"package.json": about}))
        seen = await self.look()
        self.assertEqual([x["name"] for x in seen["programs"]["needs"]], ["tool"])
        self.assertEqual((await self.install(seen))["code"], "programs_first")
        done = await self.install(seen, programs=[sha(tool)])
        self.assertEqual(done.get("ok"), seen["id"], done)

    async def test_decky_support_that_is_off_is_said_and_whether_it_may_start_by_itself(self):
        self.put(package())
        for state, starts in (
            ({"enabled": False, "installed": False}, True),
            ({"enabled": False, "resting": True}, True),
            ({"enabled": False}, False),
        ):
            self.state.update({"installed": True, "resting": False, **state})
            seen = await self.look()
            self.assertEqual(
                (seen["eligible"], seen["code"], seen["starts"]), (False, "decky_off", starts)
            )
            self.assertEqual(seen["name"], "Desk Lamp")

    async def test_older_decky_support_is_asked_to_update(self):
        async def older(host, operation, *rest, **more):
            raise ValueError("Unknown compatibility catalog operation")

        self.lease.entry = SimpleNamespace(catalog_dispatch=older)
        self.put(package())
        seen = await self.look()
        self.assertEqual((seen["eligible"], seen["code"]), (False, "decky_old"))
        self.assertRegex(seen["reason"], "[Uu]pdate")

    async def test_one_over_twenty_megabytes_is_no_trouble(self):
        self.put(
            package(
                **{"assets/big.bin": "0" * 21_000_000, "assets/rest.bin": H.os.urandom(20_500_000)}
            )
        )
        self.assertTrue((await self.look())["eligible"])


class FromALink(DeckyCase):
    def release(self, *names, tag="latest"):
        files = [
            {"name": n, "browser_download_url": "%s/releases/download/v1/%s" % (LINK, n)}
            for n in names
        ]
        self.net.json(API + tag, {"tag_name": "v1", "assets": files})
        return [x["browser_download_url"] for x in files]

    async def look(self, link=LINK):
        return await self.loader.core("link_look", {"link": link})

    async def test_the_project_page_finds_the_one_package_of_the_newest_release(self):
        self.net.routes[SOURCE] = package(**{"dist/index.js": None})
        [address] = self.release("Desk-Lamp.zip")
        self.net.routes[address] = package("3.0.0")
        seen = await self.look()
        self.assertEqual((seen.get("version"), seen.get("link")), ("3.0.0", address), seen)
        arg = {"link": seen["link"], "identity": seen["identity"], "confirm": True}
        self.assertEqual((await self.loader.core("file_install", arg)).get("ok"), seen["id"])
        self.assertEqual(
            self.net.calls.count(address), 1, "what was looked at is not fetched again"
        )

    async def test_a_release_page_is_enough(self):
        for page, tag in (
            ("/releases/latest", "latest"),
            ("/releases", "latest"),
            ("/releases/tag/v1", "tags/v1"),
        ):
            with self.subTest(page):
                [address] = self.release("Desk-Lamp.zip", "notes.txt", tag=tag)[:1]
                self.net.routes[address] = package("3.0.0")
                self.assertEqual((await self.look(LINK + page)).get("version"), "3.0.0")

    async def test_of_several_the_one_called_like_the_project_is_taken(self):
        addresses = self.release("Desk-Lamp-v1.0.0.zip", "source-maps.zip")
        self.net.routes[addresses[0]] = package("3.0.0")
        self.assertEqual((await self.look(LINK + "/releases/latest")).get("version"), "3.0.0")

    async def test_of_several_that_are_not_clear_the_person_chooses(self):
        addresses = self.release("one.zip", "two.zip")
        seen = await self.look(LINK + "/releases/latest")
        self.assertEqual(seen["format"], "choice")
        self.assertEqual(
            seen["files"],
            [{"name": n, "link": a} for n, a in zip(("one.zip", "two.zip"), addresses)],
        )

    async def test_a_source_that_cannot_be_read_does_not_hide_the_release(self):
        """The source of a plugin may hold links or huge files. What its maker put on the release is what counts."""
        [address] = self.release("lamp.zip")
        self.net.routes[address] = package("3.0.0")
        self.net.routes[SOURCE] = b"not a ZIP at all"
        self.assertEqual((await self.look())["name"], "Desk Lamp")

    async def test_a_source_that_is_too_large_does_not_hide_the_release(self):
        [address] = self.release("lamp.zip")
        self.net.routes[address] = package("3.0.0")
        self.net.routes[SOURCE] = ValueError("download too large")  # As fy_fetch.py says it.
        self.assertEqual((await self.look()).get("version"), "3.0.0")

    async def test_a_source_with_a_built_page_and_no_release_is_taken(self):
        self.net.routes[SOURCE] = package("2.2.2")
        self.assertEqual((await self.look())["version"], "2.2.2")

    async def test_a_source_without_a_built_page_and_without_a_release_says_so(self):
        self.net.routes[SOURCE] = package(**{"dist/index.js": None})
        seen = await self.look()
        self.assertEqual((seen["eligible"], seen["code"]), (False, "not_built"))

    async def test_a_project_of_frameys_kind_is_taken_as_before(self):
        meta = {"id": "lamp", "name": "Lamp", "version": "1.2.0"}
        self.net.routes[SOURCE] = H.mkzip({"plugin.json": json.dumps(meta), "main.js": "1"})
        self.assertEqual((await self.look())["format"], "framey")
        self.assertEqual(self.net.calls, [SOURCE], "nobody is asked about releases")


if __name__ == "__main__":
    unittest.main()
