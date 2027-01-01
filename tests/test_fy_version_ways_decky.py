"""Every way of changing a version of a plugin from Decky's store: no settings are lost. See version_ways_case."""

import hashlib
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_decky_import_flow as flow
import test_fy_versions_decky as D
import version_ways_case as W


class Decky(W.Question, D.DeckyVersions):
    PID = "decky-31"
    KINDS = ("kept", "reset")  # They name no data_version, and that store takes none without a number.
    PAIRS = {name: pair for name, pair in W.PAIRS.items() if name != "no number"}

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.quiet()
        self.state = {}
        self.host.module_state = lambda pid: dict(self.state)
        real = self.host.reload

        async def reload(*a, **k):
            out = await real(*a, **k)
            self.started()
            return out

        async def check(_):
            return "made-up fault" if self.release(self.live) in self.broken else ""

        self.host.reload, self.host.backend_check = reload, check
        self.host.restore_ready, self.host.gate = flow.FRAMEY.restore_ready, flow.FRAMEY.gate

    @property
    def live(self):
        return self.destination()

    @property
    def config(self):
        return self.host.dirs(self.PID).config

    def settings_of_framey(self):
        return {"disabled": []}

    def remember(self, _, state):
        self.state = state

    def release(self, folder):
        file = Path(folder) / ".catalog.json"
        known = {digest: x for x, digest in self.sums.items()}
        return known.get(json.loads(file.read_text())["hash"]) if file.is_file() else None

    async def begin(self, pair, kind):
        self.broken.clear()
        self.host.use("fy_hold").let_go(self.host, self.PID)
        for path in (*self.live.parent.iterdir(), *self.config.parent.glob("*")):
            shutil.rmtree(path)
        self.numbers(pair, kind)
        self.wanted, self.told, self.count, self.state = set(), [], 0, {}
        data = {x: flow.original_package(self.number[x], extra={"which": x}) for x in "abcd"}
        self.sums = {x: hashlib.sha256(data[x]).hexdigest() for x in data}
        self.archives.clear()
        self.archives.update(
            {flow.decky.CDN + self.sums[x] + ".zip": data[x] for x in data}
        )

    def now_newest(self, release):
        self.feed[0]["versions"] = [
            {"name": self.number[x], "hash": self.sums[x], "created": "2026-11-02T10:00:00.000Z"}
            for x in reversed("abcd"[: "abcd".index(release) + 1])
        ]
        self.host.clock += 86401

    def good(self, reply):
        if reply.get("error"):
            raise W.Refused(reply["error"])
        self.assertEqual(reply.get("ok"), self.PID, reply)

    async def from_decky(self, release):
        """The button in Decky's store, and Update all: the newest one."""
        self.now_newest(release)
        entry = (await self.catalog.details({"source": "decky_stable", "id": self.PID}))["entry"]
        arg = {
            "source": "decky_stable",
            "id": self.PID,
            "identity": entry["identity"],
            "version_identity": entry["versions"][0]["identity"],
            "profile": 1,
            "confirm": True,
            **({"update": True} if self.live.exists() else {}),
        }
        self.good(await self.invoke(arg))

    async def choose_newest(self, release):
        self.now_newest(release)
        await self.pick(release)

    async def pick(self, release):
        where = {} if self.live.exists() else {"source": "decky_stable"}
        found = await self.call("list", **where)
        # By its place: two may have one number.
        n = "abcd".index(release)
        names = [x for x in found["versions"] if not x.get("kept") or x["key"] != "kept"]
        row = names[len(names) - 1 - n]
        self.good(await self.call("take", key=row["key"], identity=row["identity"], **where))

    async def go_back(self, _=None):
        self.good(await self.call("back"))

    async def removed(self, release):
        shutil.rmtree(self.live)
        old = self.live.with_name(".old-" + self.PID)
        flow.FRAMEY.use("fy_install").remove(self.host, old)
        await self.pick(release)

    async def last(self):
        self.host.use("fy_hold").let_go(self.host, self.PID)
        for release in "cd":
            await self.step("later " + release, lambda release=release: self.from_decky(release))
            self.assertEqual(self.release(self.live), release, self.told)
        self.found_by_a_person()

    WAYS = ("Decky's store", "Versions")

    def to(self, way):
        return self.from_decky if way == "Decky's store" else self.choose_newest

    async def both(self, way):
        await self.step("a", lambda: self.from_decky("a"))
        await self.step(way, lambda: self.to(way)("b"))
        self.assertEqual(self.release(self.live), "b", self.told)

    async def test_there_and_back(self):
        back = {"Go back": self.go_back, "Versions": self.pick, "removed first": self.removed}

        async def walk(way, there, forward):
            await self.both(way)
            await self.step(there, lambda: back[there]("a"))
            self.assertEqual(self.release(self.live), "a", self.told)
            on = self.go_back if forward == "Go back" else self.to(forward)
            if forward != "Go back":
                self.host.use("fy_hold").let_go(self.host, self.PID)
            await self.step(forward, lambda: on("b"))
            await self.last()

        cells = [
            {"way": x, "there": y, "forward": z}
            for x in self.WAYS
            for y in back
            for z in ("Go back", *self.WAYS)
        ]
        await self.every_cell(cells, walk)

    async def test_nobody_goes_back(self):
        async def walk(way):
            await self.both(way)
            await self.last()

        await self.every_cell([{"way": x} for x in self.WAYS], walk)

    async def test_one_that_does_not_start(self):
        async def walk(way):
            await self.both(way)
            self.broken.add("c")
            await self.step("broken", lambda: self.to(way)("c"))
            self.assertEqual(self.release(self.live), "b", self.told)
            self.assertIn(self.read(self.config), self.wanted, "it has all of its settings back")
            self.broken = {"a"}
            await self.step("Go back, broken", self.go_back)
            self.assertEqual(self.release(self.live), "b", self.told)
            self.assertIn(self.read(self.config), self.wanted, "it has all of its settings back")
            self.broken.clear()
            await self.last()

        await self.every_cell([{"way": x} for x in self.WAYS], walk, refused=0.6)


# The tests of that file run in it.
for _name in [x for x in dir(D.DeckyVersions) if x.startswith("test_")]:
    if _name not in vars(Decky):
        setattr(Decky, _name, None)


if __name__ == "__main__":
    unittest.main()
