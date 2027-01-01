"""Open one plugin in a real Framey whose page is a made-up browser. Only tools/look_open.py starts this, in its room.

    python3 look_inside.py PACKAGE ID NODE JSDOM

After each step it prints what was seen until then, so that this is not lost when the plugin hangs or ends the program.
"""

import asyncio
import contextlib
import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/fixtures/j")]

import jharness as H  # noqa: E402
import offline  # noqa: E402

STEP = 20  # Seconds for one step to be seen.
QUIET = 0.7  # Seconds without a word from the page that end a step.
SEEN = "FRAMEY-LOOK "  # Before what was seen, in what this program prints.
LINE = 32 << 20  # The longest answer of the page that is read.
# What stands on the plugin's page now, or null while another page is open.
SHOWN = """(() => {
	const panel = document.querySelector("[data-fy-owner]");
	if (!panel || panel.dataset.fyOwner !== "plugin" || panel.style.display === "none") return null;
	const box = panel.querySelector("[role=tabpanel] > *"); // Framey's own box, which it hands to the plugin.
	return box ? box.querySelectorAll("*").length + box.textContent.trim().length : null;
})()"""


class Browser(H.Page):
    """The page as Framey's session sees it. A program of its own runs its scripts."""

    def __init__(self, pid):
        super().__init__()
        self.pid, self.errors, self.calls = pid, [], {}
        self.program = self.reading = None
        self.heard = 0

    async def start(self, node, jsdom):
        self.program = await asyncio.create_subprocess_exec(
            node, str(ROOT / "tools/look_browser.js"), jsdom, limit=LINE,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        )  # fmt: skip
        self.reading = asyncio.create_task(self.read())

    async def read(self):
        while line := await self.program.stdout.readline():
            self.heard += 1
            message = json.loads(line)
            if message.get("method") == "Look.error":
                self.errors.append(message["params"]["text"])
                continue
            if message.get("method") == "Runtime.bindingCalled":
                self.called(json.loads(message["params"]["payload"]))
            self.q.put_nowait(line.decode())
        self.q.put_nowait(None)

    def called(self, request):
        if request.get("plugin") == self.pid and request.get("id"):
            self.calls[request["gen"], request["id"]] = str(request.get("method"))[:60]

    async def send(self, obj):
        self.sent.append(obj)
        self.program.stdin.write(json.dumps(obj).encode() + b"\n")
        await self.program.stdin.drain()

    def answers(self):
        return {(gen, number): value for gen, number, value in self.replies() if number}

    def waiting(self):
        """Does its page still wait for an answer of its program?"""
        return not self.calls.keys() <= self.answers().keys()

    def refused(self):
        """Its own calls that were answered with an error."""
        answers = self.answers()
        for call, method in self.calls.items():
            answer = answers.get(call)
            if isinstance(answer, dict) and answer.get("error"):
                yield "%s: %s" % (method, str(answer["error"]).split("\n")[0][:120])

    async def end(self):
        self.close()
        if self.program:
            self.program.stdin.close()
            await self.program.wait()
            await self.reading


class Look:
    def __init__(self, package, pid):
        self.package, self.pid = package, pid
        self.seen = {"steps": [], "faults": [], "notes": [], "done": False}
        self.loader, self.browser = H.Loader(), Browser(pid)

    def write(self):
        print("\n" + SEEN + json.dumps(self.seen), flush=True)

    def step(self, name, fault=""):
        self.seen["steps"].append(name)
        if fault:
            self.seen["faults"].append("%s: %s" % (name, fault))
        self.write()

    async def quiet(self):
        """Until every call is answered and nobody has said anything for a while. A page that never rests is looked at after STEP."""
        clock = asyncio.get_running_loop().time
        end, heard, since = clock() + STEP, -1, clock()
        while clock() < end and clock() - since < QUIET:
            if heard != self.browser.heard or self.browser.waiting():
                heard, since = self.browser.heard, clock()
            await asyncio.sleep(0.05)

    async def tell(self, expression):
        return await self.loader.fy.LIVE["main"].look(expression)

    def failure(self):
        return (self.loader.fy.FAILS.get(self.pid) or {}).get("msg", "")

    async def shown(self, name):
        await self.tell("Framey.open(%s)" % json.dumps(self.pid))
        await self.quiet()
        there = await self.tell(SHOWN)
        self.step(name, self.failure() or ("" if there else "its page stayed empty"))

    async def run(self, node, jsdom):
        loader, fy = self.loader, self.loader.fy
        shutil.copytree(self.package, loader.plugins / self.pid)
        fy.load_backends()
        await self.browser.start(node, jsdom)
        task = (await H.attach(loader, "main", self.browser))[1]
        ready = await H.settle(lambda: getattr(fy.LIVE.get("main"), "ready", False), STEP)
        if not ready:
            said = [*self.browser.errors, loader.errors.getvalue()[-2000:]]
            raise RuntimeError("Framey's own window did not start: " + " | ".join(said))
        self.seen["started"] = True
        self.write()
        await self.quiet()
        manifest = fy.manifest(loader.plugins / self.pid)
        if (loader.plugins / self.pid / "main.js").is_file():
            self.step(
                "load",
                self.failure() or ("" if fy.may_load(manifest) else "Framey does not load it"),
            )
            await self.shown("open")
            await self.tell("Framey.toggle()")
            await self.quiet()
            self.step("close", self.failure())
            await self.shown("open again")
        else:
            with contextlib.suppress(
                Exception
            ):  # Any call starts it. That it does not know this one is no mistake.
                await fy.backend(self.pid, "look", None)
            self.step("start", self.failure())
        await loader.core("disable", self.pid)
        await self.quiet()
        self.step("turn off")
        self.seen["faults"] += list(dict.fromkeys(self.browser.errors))[:4]
        self.seen["notes"] += sorted(set(self.browser.refused()))[:6]
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await self.browser.end()
        await loader.close()
        self.seen["done"] = True
        self.write()


def main():
    package, pid, node, jsdom = sys.argv[1:]
    if not offline.inside():
        raise SystemExit(
            "This opens somebody's plugin, so it runs only in the closed room of tools/look_open.py"
        )
    asyncio.run(Look(package, pid).run(node, jsdom))


if __name__ == "__main__":
    main()
