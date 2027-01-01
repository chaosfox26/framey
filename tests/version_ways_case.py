"""What the tests of rule 1 and rule 2 share: every way of changing a version, with every kind of pair, and one question
after each step: is every state of the settings that a person ever had at a change still on the drive?

See fy_version_settings for the rules. The Store, the file swap, the settings and the start-up repair are the real ones.
Made up are the network and the plugin's program: a start is what `started` does, in this very process, because there are
thousands of them.

A state is gone rightly only when the person typed over it with their own hand. What a version throws away does not count
as that, whether it does so at its first start or not.
"""

import asyncio
import contextlib
import json
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import jharness as H
import test_fy_version_older as O
import test_fy_versions as V

# The maker's numbers: what came first, and what came after it.
PAIRS = {
    "plainly newer": ("1.0.0", "1.1.0"),
    "plainly older": ("1.1.0", "1.0.0"),
    "a hyphen": ("2.0.0", "2.0.0-1"),
    "1.21 and 1.3": ("1.21.0", "1.3.0"),
    "a year first": ("2024.3.0", "1.0.0"),
    "equal": ("1.0.0", "1.0.0"),
    "no number": ("spring", "summer"),
}
# What the versions do with settings that another one wrote.
KINDS = ("kept", "reset", "data")
LATER = ("9000.0.0", "9001.0.0")


class Refused(Exception):
    """Framey said no. That is an answer too, as long as nothing is lost."""


class Question:
    """What a person has, and whether it is still there. Releases are called a, b, c and d, in the order in which their maker
    brought them out."""

    PID = "lamp"
    PAIRS = PAIRS
    KINDS = KINDS

    def quiet(self):
        asyncio.get_running_loop().set_debug(False)  # Half of the time went into its notes.
        self.broken, self.told, self.ran, self.no = set(), [], 0, 0

    def numbers(self, pair, kind):
        self.number = dict(zip("abcd", (*PAIRS[pair], *LATER), strict=True))
        self.kind = kind

    def write(self, words, by):
        self.config.mkdir(parents=True, exist_ok=True)
        (self.config / "settings.json").write_text(json.dumps({"a": words, "by": by}))
        (self.config / "own.txt").write_text(words)

    def read(self, folder):
        """The words in a folder of settings, when both of its files hold them."""
        try:
            words = json.loads((folder / "settings.json").read_text()).get("a")
            return words if (folder / "own.txt").read_text() == words else None
        except OSError:
            return None

    def started(self):
        here = self.release(self.live)
        if not here or self.PID in self.settings_of_framey()["disabled"]:
            return
        try:
            by = json.loads((self.config / "settings.json").read_text())["by"]
        except OSError:
            by = here
        knows = {"kept": True, "reset": by == here, "data": by <= here or "a" not in (by, here)}
        if here in self.broken or not knows[self.kind]:
            self.write("factory", here)
        if here not in self.broken:
            self.remember(self.PID, {"ver": self.number[here]})

    def type_over(self, words):
        """By hand: what stood there is not missed any more."""
        self.wanted.discard(self.read(self.config))
        self.write(words, self.release(self.live))
        self.wanted.add(words)

    def beside_plugin(self):
        """The settings that lie with a copy of the plugin."""
        return self.live.parent.glob("*/.framey-settings/config")

    def on_the_drive(self, copies=True):
        found = [self.config, *self.config.parent.glob(self.PID + ".settings-*")]
        return {self.read(x) for x in (*found, *(self.beside_plugin() if copies else ()))}

    async def step(self, name, press):
        """The person types something, presses, and nothing they ever had is gone."""
        self.count += 1
        if self.live.exists():
            self.type_over("word-%d" % self.count)
        try:
            await press()
        except Refused as no:
            name += " (no: %s)" % str(no)[:60]
            self.no += 1
        self.told.append("%s -> %s" % (name, self.release(self.live)))
        self.ran += 1
        self.lost(self.on_the_drive())

    def found_by_a_person(self):
        self.lost({*self.on_the_drive(copies=False), "word-%d" % self.count})

    def lost(self, found):
        self.assertEqual(self.wanted - found, set(), " | ".join(self.told))

    async def every_cell(self, cells, walk, refused=0.33):
        """`cells`: what subTest names. `walk` goes one way with one pair and one kind of plugin. `refused`: so many steps
        may end with a no, as those must where a version does not start."""
        for pair in self.PAIRS:
            for kind in self.KINDS:
                for cell in cells:
                    with self.subTest(pair=pair, plugin=kind, **cell):
                        await self.begin(pair, kind)
                        await walk(**cell)
        self.assertLess(self.no, self.ran * refused, "too many steps were refused to show anything")


class Ways(Question, O.Case):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.quiet()
        real = self.fy.reload

        async def reload(pid=None, *a, **k):
            await real(pid, *a, **k)
            self.started()

        async def check(pid):
            return "made-up fault" if self.release(self.live) in self.broken else ""

        for patch in (
            mock.patch.object(self.fy, "reload", reload),
            mock.patch.object(self.fy, "backend_check", check),
            mock.patch("os.sync"),
            mock.patch("os.fsync"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def settings_of_framey(self):
        return self.fy.settings()

    def remember(self, pid, state):
        self.fy.host.set_module_state(pid, state)

    def commit(self, release):
        return "%x" % (ord(release) - ord("a") + 10) * 40

    def files(self, release):
        meta = {"id": "lamp", "name": "Desk Lamp", "version": self.number[release]}
        if self.kind == "data" and release != "a":
            meta["data_version"] = 2
        return {"plugin.json": json.dumps(meta), "main.js": "// " + release}

    def release(self, folder):
        file = Path(folder) / "main.js"
        return file.read_text()[3:] if file.is_file() else None

    def offer_release(self, release):
        """It is the newest one on the list from now on, and those before it are listed as older ones."""
        inside = {"lamp/" + name: text for name, text in self.files(release).items()}
        data = H.mkzip(inside, top="made-up")
        self.loader.net.archive("example", "framey-plugins", self.commit(release), data)
        with mock.patch.dict(V.COMMITS, {self.number[release]: self.commit(release)}):
            self.offer(self.number[release])
        self.older = [
            {"version": self.number[x], "commit": self.commit(x), "updated": "2026-10-01"}
            for x in reversed("abcd"[: "abcd".index(release)])
        ]

    async def begin(self, pair, kind):
        self.broken.clear()
        await self.loader.core("uninstall", {"id": "lamp", "purge": True})
        left = [x.name for x in self.config.parent.glob("*lamp*")]
        self.assertEqual(left, [], "asked for: its settings go too")
        self.numbers(pair, kind)
        self.wanted, self.told, self.count = set(), [], 0

    async def end(self, later):
        """Two more versions, so that no copy of the plugin from before is left. What counts then is what a person finds."""
        # But for what the very last update found. That lies with the copy for "Go back".
        if self.frozen():
            await self.let_it_update()
        for release in "cd":
            await self.step("later " + release, lambda release=release: later(release))
            self.assertEqual(self.release(self.live), release, self.told)
        self.found_by_a_person()

    # The ways

    def good(self, reply, *fine):
        if reply.get("error") or reply.get("confirm"):
            raise Refused(reply.get("error") or reply["confirm"])
        if not reply.get("current"):
            self.assertIn(reply.get("ok"), ("lamp", *fine), reply)

    async def from_store(self, release, **where):
        self.offer_release(release)
        more = {"id": "lamp", "refresh": True, **where}
        row = await self.loader.core("catalog_details", more)
        if "entry" not in row:
            raise Refused(row.get("error"))
        arg = {"id": "lamp", "identity": row["entry"]["identity"], "confirm": True, **where}
        self.good(await self.loader.core("catalog_install", arg))

    async def update_all(self, release):
        self.offer_release(release)
        reply = await self.loader.core("batch_apply", {"ids": ["lamp"]})
        if not reply.get("ok"):
            raise Refused(str(reply["results"][0]))

    async def choose(self, release, **where):
        found = await self.loader.core("versions_list", {"id": "lamp", **where})
        rows = [x for x in found.get("versions", ()) if x["key"] == self.commit(release)]
        if not rows:
            raise Refused(found.get("error") or "not on the page")
        self.good(await self.press(rows[0], **where))

    async def from_list(self, release):
        """The newest one of the list: by the button, or, where the numbers forbid that, by choosing it. A list takes no
        plugin without a number, so that one comes from a file."""
        for way in (self.from_store, self.choose, self.file):
            with contextlib.suppress(Refused):
                return await way(release)
        raise Refused(self.told)

    async def file(self, release):
        if self.frozen():
            await self.let_it_update()
        self.good(await self.from_file(H.mkzip(self.files(release))))

    async def link(self, release):
        self.good(await self.fy.install_zip(H.mkzip(self.files(release))))

    async def local_store(self, release):
        folder = self.loader.root / "store/lamp"
        folder.mkdir(exist_ok=True)
        for name, text in self.files(release).items():
            (folder / name).write_text(text)
        self.good(await self.loader.core("add", "lamp"))

    async def go_back(self, _=None):
        self.good(await self.back())

    async def tools(self, _=None):
        self.good(await self.loader.core("rollback", "lamp"))

    async def remove(self):
        self.good(await self.loader.core("uninstall", {"id": "lamp", "purge": False}), True)

    async def later(self, release):
        """An ordinary update from where the plugin came, or a newer file."""
        try:
            await self.from_store(release)
        except Refused:
            await self.file(release)
