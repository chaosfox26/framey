"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { makeDom } = require("./harness");

const source = fs
	.readFileSync(path.join(__dirname, "../../fy-rescue.js"), "utf8")
	.trim()
	.replace(/;$/, "");
const page = () => {
	const { window, calls } = makeDom();
	const run = options => window.eval(source + "(" + JSON.stringify(options) + ")");
	const card = () => window.document.getElementById("framey-rescue");
	const buttons = () => [...card().querySelectorAll("button")];
	const press = text => buttons().find(b => b.textContent === text).onclick();
	return { window, calls, run, card, buttons, press };
};
const BROKEN = { problem: "The fixture part is damaged.", token: "made-up", previous: true };

{
	const p = page();
	p.run(BROKEN);
	assert(p.card().textContent.includes("The fixture part is damaged. Your plugins and settings are safe."));
	assert.deepStrictEqual(
		p.buttons().map(b => b.textContent),
		["Repair Framey", "Use previous version", "Later"],
	);
	p.press("Repair Framey");
	p.press("Use previous version");
	assert.deepStrictEqual(p.calls, [
		{
			gen: "rescue",
			id: 1,
			plugin: "_core",
			method: "loader_update",
			arg: { repair: true, confirm: true },
			t: "made-up",
		},
		{ gen: "rescue", id: 1, plugin: "_core", method: "loader_roll", arg: null, t: "made-up" },
	]);
}
{
	const p = page();
	p.run({ ...BROKEN, previous: false });
	assert(!p.buttons().some(b => b.textContent === "Use previous version"), "nothing to go back to");
	p.run({ status: "No connection." });
	p.run(BROKEN);
	assert.strictEqual(p.window.document.querySelectorAll("#framey-rescue").length, 1, "drawn once");
	assert(p.card().textContent.includes("No connection."), "a redraw keeps the last answer");
	p.run({ ...BROKEN, token: "from-the-next-start" });
	assert(!p.card().textContent.includes("No connection."), "a restarted Framey starts afresh");
}
{
	const p = page();
	p.run(BROKEN);
	p.press("Later");
	p.run(BROKEN);
	assert.strictEqual(p.card(), null, "Later is respected");
	p.run({ status: "No connection." });
	assert.strictEqual(p.card(), null, "an answer alone draws no card");
	p.run({ ...BROKEN, problem: "Another part is damaged." });
	assert(p.card(), "Later hides one problem, not the next one");
	p.press("Later");
	p.run({ close: 1 });
	p.run(BROKEN);
	assert(p.card(), "a new problem after a repair is shown again");
	p.run({ close: 1 });
	assert.strictEqual(p.card(), null);
}
{
	const surface = fs.readFileSync(path.join(__dirname, "../../fy_surface.py"), "utf8");
	const remove = surface.match(/^NO_CARD = "(.*)"$/m)[1];
	const p = page();
	p.window.eval(remove);
	p.run(BROKEN);
	p.window.eval(remove);
	assert.strictEqual(p.card(), null, "a healthy start removes it");
	assert.strictEqual(p.window.FYRescueLater, undefined);
}
{
	const p = page();
	p.run({ ...BROKEN, problem: "<img src=x>" });
	assert.strictEqual(p.card().querySelector("img"), null, "text is never read as HTML");
}
console.log("5/5 passed");
