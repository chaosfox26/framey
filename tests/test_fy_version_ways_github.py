"""Every way of changing a version of a plugin from its own project on GitHub: no settings are lost. See version_ways_case."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import version_ways_case as W


class Ways(W.Ways):
    """What the tests here and in test_fy_version_ways_github_more share."""

    TAGS = {x: "v10%d" % n for n, x in enumerate("abcd")}

    async def begin(self, pair, kind):
        await super().begin(pair, kind)
        self.loader.prefs(test_plugins=True)
        rows, net = [], self.loader.net
        for release, tag in self.TAGS.items():
            files = W.H.mkzip(self.files(release), top="lamp")
            net.archive("example", "lamp", self.commit(release), files)
            net.commit("example", "lamp", tag, self.commit(release))
            page = "https://github.com/example/lamp/releases/tag/" + tag
            row = {"tag_name": tag, "published_at": "2026-10-01T10:00:00Z", "html_url": page}
            rows.insert(0, {**row, "body": ""})
        net.json("example/lamp/releases?per_page=10&page=1", rows)
        about = json.loads(self.files("a")["plugin.json"])
        marks = {".source": "https://github.com/example/lamp", ".version": self.commit("a")}
        self.loader.plugin("lamp", about, "// a", extra=marks)
        self.started()

    async def newest_code(self, release):
        self.loader.net.commit("example", "lamp", "HEAD", self.commit(release))
        self.good(await self.loader.core("update", "lamp"))

    async def update_all(self, release):
        self.loader.net.commit("example", "lamp", "HEAD", self.commit(release))
        reply = await self.loader.core("batch_apply", {"ids": ["lamp"]})
        if not reply.get("ok"):
            raise W.Refused(str(reply["results"][0]))

    async def choose(self, release):
        found = await self.versions()
        rows = [x for x in found["versions"] if x["key"] == self.TAGS[release]]
        if not rows:
            raise W.Refused("not on the page")
        self.good(await self.press(rows[0]))

    async def page_from_before(self, release):
        arg = {"id": "lamp", "tag": self.TAGS[release], "confirm": True}
        self.good(await self.loader.core("ver_install", arg))

    async def later(self, release):
        try:
            await self.newest_code(release)
        except W.Refused:
            await self.file(release)

    def ways(self):
        return {
            "Update": self.newest_code,
            "Update all": self.update_all,
            "Versions": self.choose,
            "the page from before": self.page_from_before,
            "a file": self.file,
        }

    async def on(self, way):
        """To b; where the numbers forbid that way, by choosing it."""
        try:
            await self.ways()[way]("b")
        except W.Refused:
            await self.choose("b")


class GitHub(Ways):
    async def test_there_and_back(self):
        back = {
            "Go back": self.go_back,
            "Versions": self.choose,
            "the page from before": self.page_from_before,
            "Plugin tools": self.tools,
        }

        async def walk(way, there):
            await self.step(way, lambda: self.on(way))
            await self.step(there, lambda: back[there]("a"))
            if self.frozen():
                await self.let_it_update()
            await self.step(way, lambda: self.on(way))
            await self.end(self.later)

        await self.every_cell([{"way": x, "there": y} for x in self.ways() for y in back], walk)


if __name__ == "__main__":
    unittest.main()
