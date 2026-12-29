"""Framey's real service in a throwaway home, answering one JSON request per line."""

import asyncio
import io
import json
import pathlib
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE / "j"))
sys.path.insert(0, str(ROOT))

import fy_net
import jharness as H

COMMIT = "b" * 40
FITS = {"platform": ["linux-aarch64", "linux-x86_64"], "framey": {"min": "1.0.2"}, "api": 1}


def package(folder):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, "framey-" + COMMIT + "/" + path.relative_to(ROOT).as_posix())
    return stream.getvalue()


def store():
    index = json.loads((ROOT / "catalog/index.json").read_text())
    starter = next(x for x in index["plugins"] if x["id"] == "starter")
    starter["source"]["commit"] = COMMIT

    def more(pid, name, description, **changes):
        row = {**starter, "id": pid, "name": name, "description": description, **changes}
        return {k: v for k, v in row.items() if v is not None}

    index["plugins"] += [
        more(
            "rain", "Rain Window", "Quiet rain with a timer.", platform=None, framey=None, api=None
        ),
        more("deskonly", "Desk Only", "Made for a desktop PC.", platform=["linux-x86_64"]),
        more(
            "future", "Future Lamp", "Wants a Framey that is not out yet.", framey={"min": "99.0.0"}
        ),
    ]
    return json.dumps(index).encode()


async def main():
    loader = H.Loader()
    fy = loader.fy
    fy.PLATFORM = "linux-aarch64"
    loader.plugin("clock", {"name": "Night Clock", **FITS})
    loader.plugin("notes", {"name": "Battery Notes"})
    loader.plugin("timer", {"name": "Pocket Timer", **FITS})
    loader.plugin(
        "deck",
        {"name": "Deck Only Thing With A Very Long Name Indeed", "platform": ["linux-x86_64"]},
    )
    loader.plugin("map", {"name": "Wrist Map", **FITS})
    loader.net.archive("chaosfox26", "framey", COMMIT, package("examples/starter"))
    catalog = fy.use("fy_catalog")._service(fy.host)
    online = True

    async def download(url, *rest):
        if not online:
            raise fy_net.NetError("network", "Could not find that server")
        return store()

    catalog.fetcher = download
    fy.load_backends()
    await fy.core("fail", {"id": "timer", "what": "render", "msg": "TypeError: made-up problem"})
    out = sys.stdout
    sys.stdout = sys.stderr

    async def tell(plugin, name, payload, *_):
        print(json.dumps({"event": [plugin, name, payload]}), file=out, flush=True)

    async def deliver():
        for event in fy.supervisor.events.take(10):
            await tell(event["plugin"], event["name"], event["payload"])

    fy.notify_page = tell
    fy.events_ready = lambda: asyncio.get_running_loop().create_task(deliver())
    print(json.dumps({"ready": True}), file=out, flush=True)
    loop = asyncio.get_running_loop()
    try:
        while line := await loop.run_in_executor(None, sys.stdin.readline):
            request = json.loads(line)
            if request["method"] == "fixture_offline":
                online, catalog.state, reply = False, None, {}
                catalog.path.unlink(missing_ok=True)
            elif request["method"] == "fixture_holds":
                reply = fy.use("fy_catalog").HOLDS
            elif request["method"] == "fixture_news":  # what the daily look would have found, {id: version}
                found = {k: {"state": "update", "latest": v} for k, v in request["arg"].items()}
                state = fy.settings()
                state["prefs"] = {**state.get("prefs", {}), "autocheck": True}
                fy.save({**state, "updates": {"plugins": found}})
                reply = {}
            elif request["method"] == "fixture_link":  # a ZIP on the web, from [link, {name: text}]
                link, files = request["arg"]
                fy.use("fy_net")._gai = lambda *_: ["93.184.216.34"]
                loader.net.routes[link] = H.mkzip(files)
                reply = {}
            elif request["method"] == "fixture_zip":  # a ZIP in the Downloads folder, from {name: text}
                name, files = request["arg"]
                reply, folder = {}, pathlib.Path(fy.HOME) / "Downloads"
                folder.mkdir(exist_ok=True)
                (folder / name).write_bytes(H.mkzip(files))
            else:
                try:
                    if request["method"] == "fixture_backend":
                        ask = request["arg"]
                        reply = await fy.backend(ask["plugin"], ask["method"], ask.get("arg"))
                    elif request["method"] == "fixture_guest":  # what the service sends to the window
                        reply = {"source": (fy.GUEST.folder / "main.js").read_text() + "\n//# sourceURL=main.js"}
                    elif request["method"] == "fixture_surface":
                        fy.UI_SURFACE = request["arg"]
                        reply = {}
                    elif request["method"] == "fixture_write":
                        (loader.plugins / "TEST" / request["arg"][0]).write_text(request["arg"][1])
                        reply = {}
                    else:
                        fy.RESTART_AT = None  # Framey has restarted by the time of the next request.
                        reply = await fy.core(request["method"], request.get("arg"))
                except Exception as error:
                    reply = {"error": str(error) or type(error).__name__}
            print(json.dumps({"id": request["id"], "reply": reply}), file=out, flush=True)
    finally:
        await loader.close()


asyncio.run(main())
