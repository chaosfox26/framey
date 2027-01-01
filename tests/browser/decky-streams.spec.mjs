import { test, expect } from "@playwright/test";
import { compatSource } from "../js/decky-compat-source.cjs";
// What a real browser lets a plugin's page load, once Framey serves its files.
const HELPER = "http://127.0.0.1:45678/" + "ab".repeat(32);
const SOURCE = `export default () => {
	const h = window.SP_REACT.createElement;
	const text = "@font-face{font-family:Made;src:url('" + own + "assets/made.ttf')}#word{font-family:Made}";
	return { content: h("div", null,
		h("style", null, text), h("link", { rel: "stylesheet", href: own + "dist/look.css" }), h("span", { id: "word" }, "word"),
		h("img", { src: own + "assets/large.webp" }),
		h("div", { style: { height: 9, backgroundImage: "url('" + own + "data/assets/7.png')" } }),
		h("video", { src: own + "assets/film.webm", preload: "auto" }),
		h("img", { src: "http://127.0.0.1:45678/elsewhere.png" }),
		h("img", { src: "https://made.up/direct.png" })) };
};`.replaceAll('own + "', '"http://127.0.0.1:1337/plugins/Made Up/');

test("pictures, styles, fonts and films come from Framey, and from nowhere else", async ({ page }) => {
	const asked = [];
	await page.route("**/*", route => {
		const url = route.request().url();
		if (url === "http://127.0.0.1:8099/")
			return route.fulfill({
				contentType: "text/html",
				body: "<!doctype html><div id=panel style='height:400px'></div>",
			});
		asked.push(decodeURIComponent(url));
		return route.fulfill({ status: 404, headers: { "Access-Control-Allow-Origin": "*" }, body: "" });
	});
	await page.goto("http://127.0.0.1:8099/");
	await page.addScriptTag({
		content: compatSource() + "\nwindow.makeHost=createFrameyDeckyHost;window.makeView=createFrameyViewRuntime;",
	});
	await page.evaluate(
		async ([source, address]) => {
			const events = { on: () => () => {} };
			const api = { call: async () => ({ address }), cleanup() {}, events };
			const options = { name: "Made Up", createViewRuntime: window.makeView, streams: true };
			await window.makeHost(api, options).load(source, "esm", document.getElementById("panel"));
		},
		[SOURCE, HELPER],
	);
	await expect
		.poll(() => asked.toSorted())
		.toEqual(
			["assets/film.webm", "assets/large.webp", "assets/made.ttf", "data/assets/7.png", "dist/look.css"].map(
				path => HELPER + "/plugins/Made Up/" + path,
			),
		);
});

const FETCHES = `export default () => {
	const text = async url => (await fetch(url)).text();
	window.parent.took = Promise.all([
		text("http://127.0.0.1:1337/plugins/Made Up/data/list.json"),
		text("data:text/plain,small"),
		text("https://made.up/list.json"),
	]);
	return { content: null };
};`;

test("a plugin's fetch gets its own files from Framey, and all others by Framey's downloads", async ({ page }) => {
	const asked = [];
	await page.route("**/*", route => {
		const url = route.request().url();
		if (url === "http://127.0.0.1:8099/")
			return route.fulfill({ contentType: "text/html", body: "<!doctype html><div id=panel></div>" });
		asked.push(decodeURIComponent(url));
		return route.fulfill({ headers: { "Access-Control-Allow-Origin": "*" }, body: "own" });
	});
	await page.goto("http://127.0.0.1:8099/");
	await page.addScriptTag({
		content: compatSource() + "\nwindow.makeHost=createFrameyDeckyHost;window.makeView=createFrameyViewRuntime;",
	});
	const took = await page.evaluate(
		async ([source, address]) => {
			const api = {
				call: async () => ({ address }),
				fetch: async url => ({ status: 200, headers: {}, text: "by Framey: " + url }),
				cleanup() {},
				events: { on: () => () => {} },
			};
			const options = { name: "Made Up", createViewRuntime: window.makeView, streams: true };
			await window.makeHost(api, options).load(source, "esm", document.getElementById("panel"));
			return window.took;
		},
		[FETCHES, HELPER],
	);
	expect(took).toEqual(["own", "small", "by Framey: https://made.up/list.json"]);
	expect(asked).toEqual([HELPER + "/plugins/Made Up/data/list.json"]);
});
