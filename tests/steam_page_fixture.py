"""A stand-in for Steam: a debug port that runs Framey's page scripts for real, in Node.

`world` is the JavaScript that builds the page: `window`, `location` and what Steam puts there. It
may push to `done`, which comes back in `host.done`. Nothing here talks to a real Steam.
"""

import asyncio
import json
import shutil
import subprocess

NODE = shutil.which("node")
RUN = """
const done = [];
globalThis.window = globalThis;
globalThis.location = {origin: 'https://steamloopback.host'};
%s
Promise.resolve(eval(%s)).then(
  value => console.log(JSON.stringify({reply: {result: {result: {value}}}, done})),
  error => console.log(JSON.stringify({reply: {result: {exceptionDetails: String(error), result: {}}}, done})));
"""


class Link:
    def __init__(self, host, url):
        self.host, self.url, self.closed, self.answers = host, url, False, []

    async def send(self, message):
        self.host.sent.append(message)
        if self.host.silent:
            return
        program = RUN % (self.host.world, json.dumps(message["params"]["expression"]))
        ran = await asyncio.to_thread(
            subprocess.run, [NODE, "-e", program], capture_output=True, text=True, timeout=30
        )
        if ran.returncode:
            raise AssertionError(ran.stderr[-2000:])
        got = json.loads(ran.stdout)
        self.host.done.extend(got["done"])
        self.answers = [{"method": "Runtime.somethingElse"}, {"id": message["id"], **got["reply"]}]

    async def recv(self):
        if not self.answers:
            await asyncio.sleep(3600)
        return json.dumps(self.answers.pop(0))

    def close(self):
        self.closed = True


class Host:
    """What the two parts ask of Framey: which plugins are on, their names, and the link to Steam."""

    def __init__(self, world="", plugins=("lamp", "clock")):
        self.world, self.silent = world, False
        self.plugins = {pid: {"id": pid, "name": pid.title() + " plugin"} for pid in plugins}
        self.disabled, self.sent, self.done, self.links, self.lines = set(), [], [], [], []
        self.pages = [
            {
                "id": "PAGE1",
                "type": "page",
                "title": "SharedJSContext",
                "url": "https://steamloopback.host/routes/",
            }
        ]
        self.parts = {}
        host = self

        class WS:
            @staticmethod
            async def open(url):
                host.links.append(Link(host, url))
                return host.links[-1]

        self.WS = WS

    def use(self, name):
        """The parts of Framey that are there. A test puts in what it is about."""
        return self.parts.get(name)

    def cdp_owner_ok(self):
        return True

    async def tabs(self):
        return self.pages

    def enabled(self, pid):
        return pid in self.plugins and pid not in self.disabled

    def manifests(self):
        return list(self.plugins.values())

    def log(self, *words):
        self.lines.append(" ".join(map(str, words)))
