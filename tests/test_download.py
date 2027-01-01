"""What people download must stay small enough for the Framey they already have.

The updater of version 1.0.2, taken from this repository's history, gets the real
download and must install it. Version 1.0.1 cannot update itself: the Framey App
replaces it. Its code for unpacking plugins has the same limit, so that is asked too.
The Framey App 1.0.1 has rules of its own, which are repeated here from its source.
Decky support is not in the download: it is a package of its own, with its own updates.
"""

import ast
import asyncio
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests/fixtures/j")]

import download
import jharness as H
from module_cases import NEW, in_a_new_process, offer_update
import pack_decky_runtime

VERSION_1_0_1 = "bf80954c906f15862f7074f9813e12361438d651"
VERSION_1_0_2 = "142bd52d49c18cbd3723397f1b30b16de3e3ad8d"
TESTS_OF_A_MODULE = re.compile("modules/[^/]+/tests(/|$)")
APP_1_0_1_DEPTH, APP_1_0_1_BYTES = 8, 20_000_000
START = """
import asyncio, os, pathlib, signal, sys
root, tests = pathlib.Path(sys.argv[1]), sys.argv[2]
sys.path[:0] = [str(root), tests]
import guard
guard.install(root.parents[1])
import framey

async def tabs():
    asyncio.get_running_loop().call_soon(os.kill, os.getpid(), signal.SIGTERM)
    return []

def fetch(*_, **__):
    raise OSError("no network in tests")

framey.tabs, framey.fetch = tabs, fetch
asyncio.run(framey.main())
assert not guard.take()
print("started", framey.VERSION, framey.__file__, [p["id"] for p in framey.manifests()])
"""


def is_ours(source):
    return str(source.get("repository")).lower().endswith("chaosfox26/framey")


def with_entries(data, count):
    """The same download, filled up to this many entries."""
    filled = io.BytesIO(data)
    with zipfile.ZipFile(filled, "a") as archive:
        top = archive.namelist()[0]
        for number in range(count - len(archive.namelist())):
            archive.writestr("%sextra/%d" % (top, number), "")
    return filled.getvalue()


def refusal_of_app_1_0_1(package):
    """Why the released Framey App would not install this tar.gz, or None.

    From `vet` in src/core.cpp of framey-app 931b196. Like the app, it reads what the
    program tar lists. That includes the folder around everything.
    """
    with tempfile.NamedTemporaryFile(suffix=".tar.gz") as file:
        file.write(package)
        file.flush()
        listed, details = (
            subprocess.run(
                ["tar", how, file.name], capture_output=True, check=True, env={"PATH": os.defpath}
            )
            .stdout.decode()
            .splitlines()
            for how in ("-tf", "-tvf")
        )
    if len(listed) > download.REFUSED_ABOVE:
        return "too many files"
    if any(line[0] not in "-d" for line in details):
        return "links or special files"
    if sum(int(line.split()[2]) for line in details) > APP_1_0_1_BYTES:
        return "too large"
    seen = set()
    for name in listed:
        # tar writes a letter outside plain English as a backslash and a number.
        if len(name) > 512 or name[0] == "/" or set(name) & set("\\:") or ".." in name.split("/"):
            return "a name that is not allowed: " + name
        inner = [part for part in name.split("/") if part not in ("", ".")][1:]
        if len(inner) > APP_1_0_1_DEPTH:
            return "nested too deeply: " + name
        if inner and "/".join(inner).lower() in seen:
            return "the same file twice: " + name
        seen.add("/".join(inner).lower())
    return None


def with_more(package, *names, kind=tarfile.REGTYPE):
    """The same tar.gz with more entries in it."""
    old = tarfile.open(fileobj=io.BytesIO(package))
    data = io.BytesIO()
    with old, tarfile.open(fileobj=data, mode="w:gz") as new:
        for entry in old.getmembers():
            new.addfile(entry, old.extractfile(entry) if entry.isfile() else None)
        for name in names:
            entry = tarfile.TarInfo(old.getnames()[0] + "/" + name)
            entry.type, entry.linkname = kind, "framey.py" if kind == tarfile.SYMTYPE else ""
            new.addfile(entry)
    return data.getvalue()


async def update_from_1_0_2(old, data):
    """Install 1.0.2, let it update itself with this download, then start the result."""
    H.REPO = old
    loader = H.Loader()
    loader.plugin("a")
    try:
        offer_update(loader, data)
        answer = await loader.core("loader_update")
        reader = sys.modules.get("fy_core_layout", loader.fy)
        start = subprocess.run(
            [sys.executable, "-I", "-B", "-c", START, str(loader.root), str(ROOT / "tests")],
            env={**os.environ, "HOME": str(loader.home)},
            capture_output=True,
            text=True,
            timeout=60,
        )
        return {
            "answer": answer,
            "updater": str(pathlib.Path(reader.__file__).parent.relative_to(loader.base)),
            "same": (loader.root / "framey.py").read_bytes() == (ROOT / "framey.py").read_bytes(),
            "version": (loader.root / ".version").read_text(),
            "start": start.stdout.replace(str(loader.root), "ROOT") + start.stderr,
        }
    finally:
        await loader.close()


def answer_of_1_0_1(source, home, data):
    """What 1.0.1 says to a package. Its file starts the service when loaded, so that line goes."""
    tree = ast.parse(source)
    started = ast.unparse(tree.body.pop())
    if started != "asyncio.run(main())":
        raise AssertionError("1.0.1 was expected to end by starting itself, not with " + started)
    os.environ["HOME"] = str(home)
    names = {"__name__": "framey_1_0_1", "__file__": str(home / "framey/framey.py")}
    exec(compile(tree, "framey-1.0.1.py", "exec"), names)
    return asyncio.run(names["install_zip"](data))


def decky_package(folder, version):
    """Decky support as it is released: its metadata, and its zip with the address of that."""
    source = folder / version / "decky_runtime"
    shutil.copytree(ROOT / "decky_runtime", source, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "LICENSE", source.parent)
    about = json.loads((source / "runtime-version.json").read_text())
    (source / "runtime-version.json").write_text(json.dumps({**about, "version": version}))
    output = folder / version / "output"
    release = pack_decky_runtime.build_runtime(source, output, tag="v" + version)
    package = (output / ("decky-runtime-%s.zip" % version)).read_bytes()
    return json.dumps(release).encode(), release["archive"]["url"], package


async def use_decky_support(framey, packages):
    """Turn Decky support on in this Framey, update it and go back. Say what is there each time."""
    H.REPO = framey
    loader = H.Loader()
    seen = []

    def publish(package):
        about, address, data = package
        rules = loader.fy.use("fy_decky_rules")
        loader.net.routes.update({rules.METADATA_URL: about, address: data})

    async def step(method, arg):
        state = await loader.core(method, arg)
        page = await loader.core("decky_runtime_frontend", {})
        seen.append([state["enabled"], state["version"], state["error"], bool(page.get("source"))])

    try:
        publish(packages[0])
        await step("decky_runtime_enable", {"enabled": True})
        publish(packages[1])
        await step("decky_runtime_update", {"action": "install"})
        await step("decky_runtime_update", {"action": "back"})
        return {"seen": seen, "in Framey": (loader.root / "decky_runtime").exists()}
    finally:
        await loader.close()


def entries_of_tar(package):
    """Every file and folder, the one around everything included."""
    with tarfile.open(fileobj=io.BytesIO(package)) as archive:
        top = archive.getnames()[0]
        names = [entry.name + "/" * entry.isdir() for entry in archive.getmembers()]
    return [name.removeprefix(top + "/") for name in names]


class Download(unittest.TestCase):
    WHOLE = ("catalog", "examples", "modules", "types", ":(glob)docs/*.md")
    # Nobody reads these on a headset, and no program asks for them. They are in the project itself.
    ONLY_IN_THE_PROJECT = (
        "catalog/README.md",
        "catalog/versions/",
        "catalog/looked-at.json",
        "docs/looked-at.md",
        "examples/decky-style/",
        "examples/home-lamp/",
        "examples/inside-steam/",
        "modules/fan/.gitattributes",
        "modules/fan/.gitignore",
        "modules/fan/docs/",
        "modules/fan/tools/",
    )

    @classmethod
    def setUpClass(cls):
        cls.data = download.zip_of(ROOT)
        cls.names = set(download.entries(cls.data))

    def test_it_has_everything_framey_and_plugin_makers_need(self):
        wanted = set((ROOT / "core-files.txt").read_text().splitlines()[1:])
        wanted |= {"LICENSE", "README.md", "jsconfig.json", "core-files.txt"}
        wanted |= {"tools/framey_plugin.py", "tools/framey_decky.py", "compat/decky-source.js"}
        listed = download.git(ROOT, "ls-files", "-co", "--exclude-standard", *self.WHOLE).decode()
        listed = [name for name in listed.splitlines() if not TESTS_OF_A_MODULE.match(name)]
        listed = [name for name in listed if not name.startswith(self.ONLY_IN_THE_PROJECT)]
        wanted |= {name for name in listed if (ROOT / name).is_file()}
        self.assertEqual(sorted(wanted - self.names), [])

    def test_it_leaves_out_what_only_developers_use(self):
        for name in ("tests/", ".github/", "package.json", "tools/check.py", "tools/maps.py"):
            self.assertNotIn(name, self.names)
        self.assertEqual([x for x in self.names if x.startswith(self.ONLY_IN_THE_PROJECT)], [])

    def test_the_cards_are_one_file(self):
        """Each of them counted, and every new one brought an update closer to being refused."""
        cards = {name for name in self.names if name.startswith("starters")}
        self.assertEqual(cards, {"starters/", "starters/cards.jsonl"})

    def test_a_plugin_of_ours_on_the_store_list_can_be_installed_from_it(self):
        """The Store installs one from GitHub's copy of a commit, which leaves out the same files."""
        rows = json.loads((ROOT / "catalog/index.json").read_text(encoding="utf-8"))["plugins"]
        ours = [row["source"]["path"] for row in rows if is_ours(row.get("source") or {})]
        self.assertIn("examples/starter", ours)
        for path in ours:
            here = download.git(ROOT, "ls-files", "-co", "--exclude-standard", "--", path)
            there = {name for name in here.decode().splitlines() if (ROOT / name).is_file()}
            self.assertTrue(there, path)
            self.assertEqual(there - self.names, set(), path)

    def test_of_decky_support_it_has_only_what_the_part_for_administrator_rights_needs(self):
        """The rest is a package of its own. This part runs with what the download holds, and nothing else."""
        with tempfile.TemporaryDirectory() as folder:
            folder = pathlib.Path(folder).resolve()
            with zipfile.ZipFile(io.BytesIO(download.zip_of(ROOT, "framey"))) as archive:
                archive.extractall(folder)
            place = [sys.executable, "-I", "-B", "modules/administrator/place.py", "--list"]
            there, here = (
                json.loads(subprocess.run(place, cwd=at, capture_output=True, check=True).stdout)
                for at in (folder / "framey", ROOT)
            )
            self.assertEqual(sorted(there), sorted(here))
            decky = {x for x in self.names if x.startswith("decky_runtime") and not x.endswith("/")}
            self.assertEqual(sorted(decky - set(there)), [])
            for name, file in there.items():
                (folder / "part" / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, folder / "part" / name)
            for name in ("door", "fetch", "launch"):
                look = "import runpy; runpy.run_path('part/%s.py', run_name='looked_at')" % name
                command = [sys.executable, "-I", "-B", "-c", look]
                run = subprocess.run(command, cwd=folder, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)

    def test_it_leaves_out_the_tests_of_modules_and_nothing_in_it_needs_them(self):
        self.assertEqual([name for name in self.names if TESTS_OF_A_MODULE.match(name)], [])
        for name in sorted(self.names):
            if name.endswith((".py", ".js", ".sh", ".service", ".socket", "plugin.json")):
                asks = r"modules/[^/\s]+/tests\b"
                if name.startswith("modules/"):  # Inside a module, its own folder has a short name.
                    asks += r"""|\btests/|["']tests["']"""
                self.assertNotRegex((ROOT / name).read_text(), asks, name)

    def test_there_is_room_to_spare_below_the_limit(self):
        """Folders count too, and so does the one around everything."""
        self.assertIn("", self.names)
        self.assertLessEqual(len(self.names), download.WANTED_AT_MOST)

    def test_every_rule_about_the_download_is_about_something(self):
        rules = (ROOT / ".gitattributes").read_text().splitlines()
        for path in [rule.split()[0].lstrip("/") for rule in rules if rule.startswith("/")]:
            here = (":(glob)" + path, ":(glob)%s/**" % path)
            listed = download.git(ROOT, "ls-files", "-co", "--exclude-standard", "--", *here)
            there = [name for name in listed.decode().splitlines() if (ROOT / name).is_file()]
            self.assertTrue(there, ".gitattributes names %s, which does not exist" % path)

    def test_the_released_framey_app_1_0_1_accepts_it(self):
        package = download.zip_of(ROOT, kind="tar.gz")
        self.assertIsNone(refusal_of_app_1_0_1(package))
        self.assertEqual(sorted(download.entries(self.data)), sorted(entries_of_tar(package)))

    def test_the_rules_of_the_released_app_are_really_asked(self):
        package = download.zip_of(ROOT, kind="tar.gz")
        spare = download.REFUSED_ABOVE - len(entries_of_tar(package))
        full = ["extra%d" % number for number in range(spare)]
        for more, kind, reason in (
            (full, tarfile.REGTYPE, None),
            ([*full, "one"], tarfile.REGTYPE, "too many files"),
            (["link"], tarfile.SYMTYPE, "links"),
            (["readme.MD"], tarfile.REGTYPE, "twice"),
            (["a:b"], tarfile.REGTYPE, "not allowed"),
            (["caf\u00e9"], tarfile.REGTYPE, "not allowed"),
            (["1/2/3/4/5/6/7/8"], tarfile.REGTYPE, None),
            (["1/2/3/4/5/6/7/8/9"], tarfile.REGTYPE, "deeply"),
        ):
            with self.subTest(last=more[-1], kind=kind):
                said = refusal_of_app_1_0_1(with_more(package, *more, kind=kind))
                self.assertIn(reason, said) if reason else self.assertIsNone(said)

    def test_the_newer_framey_app_would_accept_it(self):
        """The limits in its package.cpp: entries, depth, plain files only, 20 MB."""
        with zipfile.ZipFile(io.BytesIO(self.data)) as archive:
            infos = archive.infolist()
        self.assertLessEqual(len(infos), download.REFUSED_ABOVE)
        self.assertLessEqual(max(len(i.filename.rstrip("/").split("/")) for i in infos), 8)
        self.assertLess(sum(i.file_size for i in infos), 20_000_000)
        self.assertFalse([i.filename for i in infos if i.external_attr >> 28 == 0o12])


class DeckySupport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = pathlib.Path(folder.name).resolve()
        with zipfile.ZipFile(io.BytesIO(download.zip_of(ROOT, "framey"))) as archive:
            archive.extractall(cls.folder)
        cls.framey = cls.folder / "framey"

    def test_framey_from_the_download_installs_updates_and_takes_back_decky_support(self):
        packages = [decky_package(self.folder, version) for version in ("0.1.0", "0.2.0")]
        result = in_a_new_process(lambda: asyncio.run(use_decky_support(self.framey, packages)))
        wanted = [[True, version, None, True] for version in ("0.1.0", "0.2.0", "0.1.0")]
        self.assertEqual(result, {"seen": wanted, "in Framey": False})

    def test_the_converter_in_the_download_says_what_it_needs(self):
        command = [sys.executable, "-I", "-B", self.framey / "tools/framey_decky.py", "inspect"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("git clone", result.stderr)
        self.assertEqual(result.returncode, 1)


class PublishedVersions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.old = pathlib.Path(folder.name)
        try:
            packed = download.git(ROOT, "archive", "--format=tar", VERSION_1_0_2)
        except subprocess.CalledProcessError:
            raise unittest.SkipTest("needs Framey's git history: git fetch --unshallow") from None
        with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
            archive.extractall(cls.old, filter="data")

    def update(self, data):
        result = in_a_new_process(lambda: asyncio.run(update_from_1_0_2(self.old, data)))
        self.assertIsInstance(result, dict, result)
        self.assertEqual(result["updater"], "home/framey")
        return result

    def test_the_limit_of_version_1_0_1_is_not_reached(self):
        source = download.git(ROOT, "show", VERSION_1_0_1 + ":framey.py")
        data = download.zip_of(ROOT)

        def ask(package):
            with tempfile.TemporaryDirectory() as home:
                return in_a_new_process(
                    lambda: answer_of_1_0_1(source, pathlib.Path(home), package)
                )

        self.assertIn("too many files", ask(with_entries(data, 501))["error"])
        # Past every limit. It then wants a plugin, which Framey itself is not.
        self.assertEqual(ask(data), {"error": "no plugin.json"})

    def test_version_1_0_2_installs_the_download_and_the_new_framey_starts(self):
        result = self.update(download.zip_of(ROOT, "framey-" + NEW))
        self.assertTrue(result["answer"].get("restart"), result)
        self.assertTrue(result["same"])
        self.assertEqual(result["version"], NEW)
        self.assertRegex(result["start"], r"^started \S+ ROOT/framey\.py \['a'\]\n$")

    def test_version_1_0_2_refuses_more_than_500_entries_and_keeps_working(self):
        result = self.update(with_entries(download.zip_of(ROOT, "framey-" + NEW), 501))
        self.assertEqual(json.dumps(result["answer"]).count("too many files"), 1, result)
        self.assertEqual(result["version"], H.SHA)
        self.assertRegex(result["start"], r"^started 1\.0\.2 ROOT/framey\.py \['a'\]\n$")


if __name__ == "__main__":
    unittest.main()
