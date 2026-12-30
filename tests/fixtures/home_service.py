"""Framey's real service in a throwaway home, answering one JSON request per line."""

import asyncio
import io
import json
import pathlib
import shutil
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "j"))
sys.path.insert(0, str(ROOT))

import fy_devices
import fy_home_search
import fy_net
import jharness as H
from made_up_home import LAMP, ROUTER, TV, Device, HomeNet, lamp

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


def home(loader, says):
    """A plugin that asks for a lamp, in a made-up home network. `says` changes its plugin.json."""
    about = {"label": "your lamp", "why": "Turns it on and off", **says.pop("lamp", {})}
    loader.plugin(
        "switch",
        {"name": "Lamp Switch", **FITS, "home": {"lamp": about}, **says},
        backend="async def call(method, arg):\n    return 1\n",
    )
    net = HomeNet()
    announced = [("Living room lamp", LAMP), ("Kitchen TV", TV), ("Router", ROUTER)]
    announced += [("Shelf light %d" % i, "192.168.1.%d" % (50 + i)) for i in range(4)]
    for i, (_, ip) in enumerate(announced[3:]):
        net.devices[ip] = Device("02:00:00:00:01:%02x" % i)
    host = loader.fy.host
    host.home_devices = fy_devices.Devices(
        host.CONF.parent / "home-devices.json", net, net.lookup, net.secure, host.log
    )

    async def search(*_):
        await asyncio.sleep(1)  # Long enough to see the page that waits.
        return [{"name": name, "host": ip, "address": ip} for name, ip in announced]

    fy_home_search.search = search
    return net


def example(loader):
    """examples/home-lamp as it is, in the made-up home, with a lamp that really answers."""
    shutil.copytree(ROOT / "examples/home-lamp", loader.plugins / "home-lamp")
    net, light = home(loader, {}), lamp()

    def dial(*to):
        sock = light.dial(*to)
        net.heard.add(to[0])
        return sock

    net.dial = dial
    return light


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

    async def no_browser(*_):  # A test never opens the real one.
        return "browser"

    fy.use("fy_report").browse = no_browser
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
            elif request["method"] == "fixture_language":  # a file in words/, from [code, text]
                code, text = request["arg"]
                (loader.root / "words").mkdir(exist_ok=True)
                (loader.root / "words" / (code + ".json")).write_text(text)
                reply = {}
            elif (
                request["method"] == "fixture_words"
            ):  # what the window gets for the chosen language
                chosen = fy.pref("lang", "")
                found = (
                    fy.use("fy_language").script(fy, chosen) if chosen not in ("", "en") else None
                )
                reply = {"lang": chosen, "script": found[1] if found else ""}
            elif request["method"] == "fixture_holds":
                reply = fy.use("fy_catalog").HOLDS
            elif request["method"] == "fixture_home":
                home(loader, request["arg"])
                reply = {}
            elif request["method"] == "fixture_example":
                light, reply = example(loader), {}
            elif (
                request["method"] == "fixture_light"
            ):  # is it on? With an argument: is the lamp in reach
                if request.get("arg") is not None:
                    light.on_the_net = request["arg"]
                reply = {"on": light.on}
            elif (
                request["method"] == "fixture_news"
            ):  # what the daily look would have found, {id: version}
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
            elif (
                request["method"] == "fixture_zip"
            ):  # a ZIP in the Downloads folder, from {name: text}
                name, files = request["arg"]
                reply, folder = {}, pathlib.Path(fy.HOME) / "Downloads"
                folder.mkdir(exist_ok=True)
                (folder / name).write_bytes(H.mkzip(files))
            else:
                try:
                    if request["method"] == "fixture_backend":
                        ask = request["arg"]
                        reply = await fy.backend(ask["plugin"], ask["method"], ask.get("arg"))
                    elif (
                        request["method"] == "fixture_guest"
                    ):  # what the service sends to the window
                        reply = {
                            "source": (fy.GUEST.folder / "main.js").read_text()
                            + "\n//# sourceURL=main.js"
                        }
                    elif request["method"] == "fixture_surface":
                        fy.UI_SURFACE = request["arg"]
                        reply = {}
                    elif request["method"] == "fixture_write":
                        (loader.plugins / "TEST" / request["arg"][0]).write_text(request["arg"][1])
                        reply = {}
                    else:
                        fy.RESTART_AT = (
                            None  # Framey has restarted by the time of the next request.
                        )
                        reply = await fy.core(request["method"], request.get("arg"))
                except Exception as error:
                    reply = {"error": str(error) or type(error).__name__}
            print(json.dumps({"id": request["id"], "reply": reply}), file=out, flush=True)
    finally:
        await loader.close()


asyncio.run(main())
