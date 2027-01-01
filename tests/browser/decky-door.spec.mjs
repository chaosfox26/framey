import { spawn } from "node:child_process";
import { resolve } from "node:path";
import { test, expect } from "@playwright/test";
import { compatSource } from "../js/decky-compat-source.cjs";
// A real browser asks a real program through the real door (decky_door.py), as a plugin's page does.
const ROOT = resolve(import.meta.dirname, "../..");
const HELPER = `
import asyncio, base64, hashlib, sys
sys.path.insert(0, sys.argv[1])
import fy_proto
from decky_runtime.compat import decky_door
async def program(reader, writer):
    head = (await reader.readuntil(b"\\r\\n\\r\\n")).decode()
    words = dict(line.split(": ", 1) for line in head.lower().split("\\r\\n")[1:] if line)
    if "upgrade" in words:
        key = next(line.split(": ")[1] for line in head.split("\\r\\n") if line.lower().startswith("sec-websocket-key"))
        proof = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        writer.write(("HTTP/1.1 101 Fine\\r\\nUpgrade: websocket\\r\\nConnection: Upgrade\\r\\nSec-WebSocket-Accept: %s\\r\\n\\r\\n" % proof).encode())
        writer.write(b"\\x81\\x05hello")
        await reader.read()
    elif head.startswith("GET /page "):
        writer.write(b"HTTP/1.1 200 OK\\r\\nContent-Type: text/html\\r\\nConnection: close\\r\\n\\r\\n<!doctype html><div id=panel></div>")
        await writer.drain()
    else:
        body = await reader.readexactly(int(words.get("content-length", 0)))
        text = head.split(" HTTP")[0].encode() + b"|" + body
        writer.write(b"HTTP/1.1 200 OK\\r\\nAccess-Control-Allow-Origin: https://elsewhere.made.up\\r\\nContent-Length: %d\\r\\n\\r\\n" % len(text) + text)
        await writer.drain()
    writer.close()
async def main():
    server = await asyncio.start_server(program, "127.0.0.1", 0)
    door = decky_door.Door()
    print(await door.address(), server.sockets[0].getsockname()[1], flush=True)
    await asyncio.to_thread(sys.stdin.read)
asyncio.run(main())
`;
const SOURCE = `export default () => {
	const text = async (...what) => (await fetch(...what)).text().catch(String);
	const heard = new Promise((yes, no) => {
		const line = new WebSocket("ws://localhost:PORT/ws");
		line.onmessage = event => yes(event.data + " " + (line instanceof WebSocket) + " " + WebSocket.OPEN);
		line.onerror = () => no(new Error("the line did not open"));
	});
	const failed = promise => promise.then(String, error => error.message);
	window.parent.took = Promise.all([
		failed(text("http://localhost:PORT/a%20b?c=d")),
		failed(text("http://127.0.0.1:PORT/put", { method: "PUT", headers: { "Content-Type": "application/json" }, body: "{}" })),
		failed(heard),
	]);
	return { content: null };
};`;

test("a page talks to its plugin's own program", async ({ page }) => {
	const helper = spawn("python3", ["-B", "-c", HELPER, ROOT], { stdio: ["pipe", "pipe", "inherit"] });
	try {
		const [address, port] = String(await new Promise(yes => helper.stdout.once("data", yes))).split(/\s/);
		await page.goto("http://127.0.0.1:" + port + "/page"); // The browser lets a page from this headset ask this headset.
		await page.addScriptTag({
			content: compatSource() + "\nwindow.makeHost=createFrameyDeckyHost;window.makeView=createFrameyViewRuntime;",
		});
		const took = await page.evaluate(
			async ([source, address]) => {
				const api = { call: async () => ({ address }), cleanup() {}, events: { on: () => () => {} } };
				const options = { name: "Made Up", createViewRuntime: window.makeView, door: true };
				await window.makeHost(api, options).load(source, "esm", document.getElementById("panel"));
				return window.took;
			},
			[SOURCE.replaceAll("PORT", port), address],
		);
		expect(took).toEqual(["GET /a%20b?c=d|", "PUT /put|{}", "hello true 1"]);
	} finally {
		helper.kill();
	}
});
