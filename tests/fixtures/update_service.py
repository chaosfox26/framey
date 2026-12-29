"""Framey's real update service in a throwaway home that still keeps the older Framey, one JSON request per line.

Besides the window's own calls it knows "fixture_offer" (which version GitHub has), "fixture_break" (the download
stops halfway) and "fixture_versions" (what runs now and what is kept). Only the check that a copy starts is replaced.
"""

import asyncio
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "j"))
sys.path.insert(0, str(HERE.parents[1]))

import jharness as H

NAMES = {"1" * 40: "older", "a" * 40: "running", "b" * 40: "offered"}
OLDER, RUNNING, OFFERED = NAMES
REPO = "chaosfox26/framey/"


def cut_off():
    raise OSError("the made-up download was cut off")


class Service:
    def __init__(self, loader):
        self.loader, self.fy, self.kept = loader, loader.fy, loader.fy.sib(".bak")
        loader.plugin("mine")
        (loader.root / ".version").write_text(RUNNING)
        hold = shutil.ignore_patterns("plugins", "store", "__pycache__")
        shutil.copytree(loader.root, self.kept, ignore=hold)
        (self.kept / ".version").write_text(OLDER)
        self.fy.starts = lambda copy: True
        self.fixture_offer("v9.0.0")

    def fixture_offer(self, tag):
        release = {"tag_name": tag, "body": "Made-up notes", "assets": []}
        net = self.loader.net
        net.json(REPO + "releases/latest", release)
        net.json(REPO + "releases/tags/" + tag, release)
        net.json(REPO + "releases?per_page=10&page=1", [release])
        net.commit("chaosfox26", "framey", tag, OFFERED)
        files = H.mkzip(H.full_tree(), top="framey-" + OFFERED)
        net.archive("chaosfox26", "framey", OFFERED, files)

    def fixture_break(self, _):
        self.loader.net.archive("chaosfox26", "framey", OFFERED, cut_off)

    def fixture_versions(self, _):
        def name(folder):
            mark = folder / ".version"
            return NAMES[mark.read_text()] if mark.is_file() else None

        plugin = self.loader.root / "plugins" / "mine" / "plugin.json"
        return {
            "runs": name(self.loader.root),
            "kept": name(self.kept),
            "plugins": plugin.is_file(),
        }

    async def answer(self, method, arg):
        if method.startswith("fixture_"):
            return getattr(self, method)(arg)
        self.fy.RESTART_AT = None  # Framey has restarted by the time of the next request.
        try:
            return await self.fy.core(method, arg)
        except Exception as error:
            return {"error": str(error) or type(error).__name__}


async def main():
    out, sys.stdout = sys.stdout, sys.stderr
    loader = H.Loader()
    loop = asyncio.get_running_loop()
    try:
        service = Service(loader)
        print(json.dumps({"ready": True}), file=out, flush=True)
        while line := await loop.run_in_executor(None, sys.stdin.readline):
            ask = json.loads(line)
            reply = await service.answer(ask["method"], ask.get("arg"))
            print(json.dumps({"id": ask["id"], "reply": reply}), file=out, flush=True)
    finally:
        await loader.close()


asyncio.run(main())
