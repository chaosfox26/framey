/* The real Framey window, talking to the real service in a throwaway home. For the tests of its first screens. */
import { expect } from "@playwright/test";
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";

const root = resolve(import.meta.dirname, "../..");
const loader = readFileSync(resolve(root, "fy_frontend.py"), "utf8");
const files = [...loader.match(/\nPANEL_JS = \(([^)]*)\)/)[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
const read = file => readFileSync(resolve(root, file), "utf8");
/* The words of another language come right after the English ones and fy-said.js, as in fy_frontend.py. */
const source = words => {
	const chosen = words && "\n" + read("fy-said.js") + "\n" + words;
	const parts = files.map(f => read(f) + (f === "fy-strings-en.js" ? chosen : ""));
	return "(function(__fyt){" + parts.join("\n") + "\n})('test-token')";
};
const family = JSON.parse(loader.match(/\nFAMILY = (".*")\n/)[1]);
const icon = "data:image/svg+xml," + encodeURIComponent(readFileSync(resolve(root, "icon.svg"), "utf8"));

const service = async () => {
	const child = spawn(process.env.FRAMEY_PYTHON || "python3", [resolve(root, "tests/fixtures/home_service.py")], {
		stdio: ["pipe", "pipe", "ignore"],
		env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
	});
	const waiting = new Map();
	let id = 0,
		ready,
		ended = false,
		heard = () => {};
	const started = new Promise((yes, no) => {
		ready = yes;
		child.once("exit", code => no(new Error("the service stopped: " + code)));
	});
	createInterface({ input: child.stdout }).on("line", line => {
		const message = JSON.parse(line);
		if (message.ready) return ready();
		if (message.event) return heard(...message.event);
		waiting.get(message.id)(message.reply);
		waiting.delete(message.id);
	});
	await started;
	return {
		call: (method, arg) =>
			new Promise(done => {
				/* The page may still ask something when its test is over. Nobody waits for that answer. */
				if (ended) return;
				waiting.set(++id, done);
				child.stdin.write(JSON.stringify({ id, method, arg }) + "\n");
			}),
		listen: fn => (heard = fn),
		stop: () =>
			new Promise(done => {
				ended = true;
				child.removeAllListeners("exit");
				child.once("exit", done);
				child.stdin.end();
			}),
	};
};

/* As in framey.py: after these the service takes the whole window away and loads it again. */
const RELOAD = [
	"enable",
	"disable",
	"uninstall",
	"settings_repair",
	"catalog_install",
	"file_install",
	"versions_take",
	"versions_back",
	"dev_mode",
	"own_ready",
	"language_set",
];
export const build = async page => {
	const pages = { clock: "Night Clock", notes: "Battery Notes" };
	const on = (await backend.call("list")).filter(x => x.enabled && pages[x.id]).map(x => [x.id, pages[x.id]]);
	const { lang, script } = await backend.call("fixture_words");
	await page.evaluate(chosen => {
		window.FY_RUNTIME.lang = chosen;
		if (window.Framey) window.Framey._k("test-token").dispose();
		document.querySelectorAll("[data-fy]").forEach(e => e.remove());
		delete window.Framey;
	}, lang);
	await page.addScriptTag({ content: source(script) });
	await page.evaluate(plugins => {
		const core = window.Framey._k("test-token");
		window.loadPage = (id, name) =>
			core
				.bind(id, id + "-token", { name })
				.register({ render: box => (box.textContent = id === "clock" ? "The clock's own page" : "Its own page") });
		plugins.forEach(([id, name]) => window.loadPage(id, name));
		window.Framey.restore();
	}, on);
};
/* As the service does it: the card's own file, evaluated with the plugin's handle. */
const loadGuest = ([{ id, name }, source]) =>
	(0, eval)("(function(Framey){" + source + "\n})")(window.Framey._k("test-token").bind(id, id + "-token", { name }));
/* A control's file, when the first of its kind is used, as fy_frontend.py sends it. */
const loadFamily = source => (0, eval)("(" + source + ")").call(window.Framey._k("test-token"));
export const bring = (page, files) =>
	page.evaluate(
		loadFamily,
		family.replace("%s", () => files.map(read).join("\n")),
	);
export const bringPart = async (page, name) => {
	for (const source of await backend.call("fixture_part", name)) await page.evaluate(loadFamily, source);
};
const RUNS = ["try_start", "own_start", "own_fresh"];
/* rebuilt: when the last request that can load the window again is over, and the new window is there. */
export let backend, calls, instead, rebuilt;
export const open = async page => {
	backend = await service();
	backend.listen((...news) => page.evaluate(x => window.Framey._k("test-token").event(...x, 0), news).catch(() => {}));
	calls = [];
	instead = {};
	rebuilt = Promise.resolve();
	page.on("pageerror", error => calls.push("PAGE ERROR " + error.message));
	await page.setViewportSize({ width: 800, height: 720 });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({
					contentType: "text/html",
					body: "<!doctype html><html><body style='margin:0;background:#000'></body></html>",
				})
			: route.abort(),
	);
	await page.exposeFunction("toService", async raw => {
		const request = JSON.parse(raw);
		if (request.method !== "panel") calls.push(request.method);
		if (!request.id) return;
		let over = () => {};
		if (RELOAD.includes(request.method)) rebuilt = new Promise(done => (over = done));
		const { plugin, method, arg } = request;
		const reply =
			plugin === "_core"
				? await (instead[method] || (value => backend.call(method, value)))(arg)
				: await backend.call("fixture_backend", { plugin, method, arg });
		if (RUNS.includes(method) && !reply.error) {
			const { source } = await backend.call("fixture_guest");
			await page.evaluate(loadGuest, [reply, source]).catch(() => {});
		}
		if (method === "asset") await bringPart(page, arg.name).catch(() => {});
		const file =
			(method === "language_list" && arg.page && "fy-language.js") ||
			(method === "log_list" && arg.page && "fy-home-logs.js") ||
			(method === "mod_name" && arg.page && "fy-home-rename.js") ||
			(method === "report_draft" && arg.tried && !arg.went && "fy-home-verdict.js") ||
			(method === "versions_list" && arg.page && "fy-home-versions.js");
		if (file && plugin === "_core") await bring(page, [file]).catch(() => {});
		/* Framey loads the plugin's page into the window before it answers. */
		if (request.method === "reload_one" && reply.ok) await page.evaluate(id => window.loadPage(id, id), request.arg);
		await page
			.evaluate(([gen, id, value]) => window.Framey._reply(gen, id, value), [request.gen, request.id, reply])
			.catch(() => {});
		if (RELOAD.includes(request.method) && !reply.error) await build(page);
		over();
	});
	await page.goto("https://framey.test/");
	await page.evaluate(iconUrl => {
		window.FY_ICON_URL = iconUrl;
		window.FY_RUNTIME = {
			version: "1.1.0",
			api: 1,
			lang: "en",
			platform: "linux-aarch64",
			trusted_input: "require",
			panel_navigation: "launcher",
			panel_layout: "window",
		};
		window.fyCall = function (raw) {
			window.toService(raw);
		}.bind(null);
	}, icon);
	await build(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.getByRole("button", { name: /^Night Clock/ })).toBeVisible();
};
/* Nothing cut off, nothing overlapping, and every target big enough for a shaky pointer. */
export const fits = async page => {
	const wrong = await page.evaluate(() => {
		const panel = document.querySelector(".fy-panel"),
			box = panel.querySelector(".fyh"),
			frame = panel.getBoundingClientRect(),
			found = [];
		if (frame.width !== Math.min(560, innerWidth - 22) || frame.height !== Math.min(585, innerHeight - 22))
			found.push("window is " + frame.width + "x" + frame.height);
		if (box.scrollHeight > box.clientHeight + 1) found.push("content is taller than the window");
		const visible = [...box.querySelectorAll(".fyh-b")].filter(e => !e.hidden && e.checkVisibility());
		visible.forEach(e => {
			const r = e.getBoundingClientRect();
			const name = e.getAttribute("aria-label");
			if (Math.min(r.width, r.height) < 63.5) found.push("small: " + name);
			if (r.left < frame.left || r.right > frame.right || r.top < frame.top || r.bottom > frame.bottom)
				found.push("outside: " + name);
			visible.forEach(o => {
				const s = o.getBoundingClientRect();
				if (o !== e && r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
					found.push("overlap: " + name + " / " + o.getAttribute("aria-label"));
			});
		});
		const about = box.querySelector(".fyh-about"),
			last = about && about.lastElementChild;
		if (last && last.getBoundingClientRect().bottom > about.getBoundingClientRect().bottom + 1)
			found.push("text cut off: " + last.textContent.slice(0, 40));
		box.querySelectorAll(".fyh-act,.fyh-tab,.fyh-tag,.fyh-pages").forEach(e => {
			if (e.scrollWidth > e.clientWidth + 1) found.push("label cut: " + e.textContent);
		});
		/* The second kind says why something cannot be done. */
		box.querySelectorAll(".fyh-said,.fyh-text.fyh-ask").forEach(e => {
			if (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1)
				found.push("message cut: " + e.textContent);
		});
		return found;
	});
	expect(wrong).toEqual([]);
};
export const press = async (page, name, role = "button") => {
	const target = page.getByRole(role, { name, exact: typeof name === "string" });
	/* A red button, and one that installs at once, take no press by pointer in their first half second. */
	if (await target.evaluate(e => e.matches(".fyh-stop,.fyh-slow"))) await page.waitForTimeout(600);
	await target.click();
	/* Some presses make the service load the whole window again, so wait until the pressed control has finished. */
	await expect(page.locator(".fyh [data-busy]")).toHaveCount(0);
	await rebuilt;
	await expect(page.locator(".fyh")).not.toContainText("Loading…");
	await fits(page);
};
export const shot = (page, name, part = page.locator(".fy-panel")) =>
	process.env.FRAMEY_SHOTS ? part.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") }) : null;
/* The made-up language, in which every text of the list is longer and stands in brackets. */
export const madeUp = () => {
	const folder = mkdtempSync(join(tmpdir(), "fy-words-")),
		file = join(folder, "en-XA.json"),
		tool = resolve(import.meta.dirname, "../../tools/words.py");
	try {
		execFileSync(process.env.FRAMEY_PYTHON || "python3", ["-B", tool, "pretend", file]);
		return JSON.parse(readFileSync(file, "utf8"));
	} finally {
		rmSync(folder, { recursive: true });
	}
};
/* The next window speaks it. */
export const speakMadeUp = async page => {
	await backend.call("fixture_language", ["en-XA", JSON.stringify(madeUp())]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "en-XA" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	/* Until the list is there, its answer could still draw over what a test shows. */
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
/* For test.afterEach: ends the service, and no page may have failed. */
export const close = async () => {
	if (backend) await backend.stop();
	backend = null;
	expect(calls.filter(x => x.startsWith("PAGE ERROR"))).toEqual([]);
};
