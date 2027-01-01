/* The keys and the stick on the pages of plugins, which were there first: what a press may not do there, and what stays
   as it was in Framey 1.0. With a pointer that trembles, as it does in a hand. */
import { test, expect } from "@playwright/test";
import { close, open } from "./home-room.mjs";

test.afterEach(close);
const core = "test-token";
/* Draws a plugin's page: draw(box, api) runs in the page. One more in the same test is another plugin. */
const plugin = async (page, draw) => {
	page.plugins = (page.plugins || 0) + 1;
	if (page.plugins === 1) {
		await open(page);
		await expect(page.locator(".fyh-row").first()).toBeVisible();
	}
	await page.evaluate(
		([source, id]) => {
			const paint = (0, eval)("(" + source + ")");
			window.Framey._k("test-token")
				.bind(id, id + "-token", { name: "Mine" })
				.register({ render: (box, api) => paint(box, api) });
			window.Framey.open(id);
		},
		[draw.toString(), "mine" + page.plugins],
	);
	await page.waitForTimeout(150);
};
const now = page =>
	page.evaluate(token => {
		const e = window.Framey._k(token).move.active();
		return e === document.body ? "nothing" : e.id || e.getAttribute("aria-label") || e.textContent;
	}, core);
const stickIsThere = page =>
	expect.poll(() => page.evaluate(token => !!window.Framey._k(token).stick, core)).toBe(true);
/* Presses one key several times and gives where the ring was after each. */
const steps = async (page, key, times, between = async () => {}) => {
	const seen = [];
	for (let i = 0; i < times; i++) {
		await page.keyboard.press(key);
		seen.push(await now(page));
		await between();
	}
	return seen;
};
const hold = async (page, key, times) => {
	await page.keyboard.down(key);
	for (let i = 0; i < times; i++) {
		await page.waitForTimeout(40);
		await page.keyboard.down(key);
	}
	await page.keyboard.up(key);
};
/* The page's clock stands still from now on, so that presses are quick on a slow computer too. later() lets it go on,
   as if more than half a second had passed. */
const quickly = page =>
	page.evaluate(() => {
		const real = Performance.prototype.now.bind(performance),
			at = performance.now();
		performance.now = () => at;
		window.later = () => (performance.now = () => real() + 10000);
	});
const later = page => page.evaluate(() => window.later());
const steam = (page, button) =>
	page.evaluate(
		([token, number]) =>
			window.Framey._k(token)
				.move.active()
				.dispatchEvent(
					new CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true, detail: { button: number } }),
				),
		[core, button],
	);

const LINES = box => {
	window.paint = () =>
		box.replaceChildren(
			...[1, 2, 3, 4, 5].map(i => {
				const b = document.createElement("button");
				b.id = "line" + i;
				b.style.cssText = "display:block;width:300px;height:60px";
				b.innerHTML = `<b style="display:inline-block;width:40px;height:40px;background:#55f"></b> Line ${i}`;
				return b;
			}),
		);
	window.paint();
};
test("a pointer that trembles does not hold the ring: between two controls, and inside one", async ({ page }) => {
	await plugin(page, LINES);
	const picture = await page.locator("#line1 b").boundingBox();
	for (const [name, x, y, dx, dy] of [
		["at the edge of the picture in the first line", picture.x + 38, picture.y + 20, 4, 0],
		["at the edge between the first two lines", picture.x + 150, picture.y + 48, 0, 8],
	]) {
		await page.mouse.move(5, 5);
		await page.mouse.move(x, y);
		await page.locator("#line1").focus();
		const seen = await steps(page, "ArrowDown", 4, async () => {
			await page.mouse.move(x + dx, y + dy);
			await page.mouse.move(x, y);
		});
		/* The first press goes on from what is pointed at, which is the first line. */
		expect(seen, name).toEqual(["line2", "line3", "line4", "line5"]);
	}
});
test("a pointer at rest does not take the ring when the page beneath it is drawn anew", async ({ page }) => {
	await plugin(page, LINES);
	await page.locator("#line1").hover();
	await page.locator("#line1").focus();
	await page.keyboard.press("ArrowDown");
	await stickIsThere(page);
	const seen = await steps(page, "ArrowDown", 3, async () => {
		await page.evaluate(() => window.paint());
		await page.waitForTimeout(100);
	});
	expect(seen).toEqual(["line3", "line4", "line5"]);
});

/* Five rows, each with a button of the same name. `asks` puts a question in the list's place first. */
const LIST = asks => `box => {
	window.gone = [];
	let items = ["A", "B", "C", "D", "E"];
	const button = (name, id, run) => {
		const b = document.createElement("button");
		b.textContent = name;
		b.id = id;
		b.style.cssText = "height:60px;width:140px";
		b.onclick = run;
		return b;
	};
	const remove = i => {
		window.gone.push(i);
		items = items.filter(x => x !== i);
		paint();
	};
	const ask = i => {
		const question = document.createElement("div");
		if (${asks === "marked"}) question.setAttribute("aria-modal", "true");
		question.append("Remove " + i + "?", button("Remove", "yes", () => remove(i)), button("Keep", "no", paint));
		box.replaceChildren(question);
	};
	const paint = window.paint = () =>
		box.replaceChildren(
			...items.map(i => {
				const row = document.createElement("div");
				row.append(i, button("Remove", "remove-" + i, () => (${!!asks} ? ask(i) : remove(i))));
				return row;
			}),
		);
	paint();
}`;
const gone = page => page.evaluate(() => window.gone.join(""));
/* Two presses of Enter, the second as soon as the ring is somewhere else. */
const doublePress = async (page, draw) => {
	await plugin(page, draw);
	await onRow(page, "C");
	await quickly(page);
	await page.keyboard.press("Enter");
	await page.waitForFunction(() => !["", "remove-C"].includes(document.activeElement.id), null, { polling: "raf" });
	const on = await now(page);
	await page.keyboard.press("Enter");
	return on;
};
const onRow = async (page, row) => {
	await page.locator("#remove-A").focus();
	await page.keyboard.press("ArrowDown");
	await stickIsThere(page);
	await page.locator("#remove-" + row).focus();
};
test("after a row is gone the ring is on the one that took its place, and a second press at once does nothing", async ({
	page,
}) => {
	expect(await doublePress(page, LIST(""))).toBe("remove-D");
	expect(await gone(page), "a double press").toBe("C");
	await later(page);
	await page.keyboard.press("Enter");
	expect(await gone(page), "a press of its own").toBe("CD");
	await expect.poll(() => now(page)).toBe("remove-E");
});
test("a list that keeps its buttons and lays them out twice: a double press removes one row", async ({ page }) => {
	const draw = `box => {
		window.gone = [];
		let rows = ["A", "B", "C", "D", "E"].map(name => {
			const b = document.createElement("button");
			b.id = "remove-" + name;
			b.textContent = "Remove";
			b.style.cssText = "display:block;height:60px";
			b.onclick = () => {
				window.gone.push(name);
				rows = rows.filter(r => r !== b);
				lay();
			};
			return b;
		});
		const lay = window.lay = () => box.replaceChildren(...rows);
		lay();
	}`;
	await plugin(page, draw);
	await onRow(page, "C");
	await quickly(page);
	await page.keyboard.press("Enter");
	await expect.poll(() => now(page)).toBe("remove-D");
	await page.evaluate(() => window.lay());
	await expect.poll(() => now(page)).toBe("remove-D");
	await page.keyboard.press("Enter");
	expect(await gone(page), "a double press").toBe("C");
});
test("a list that asks first: the ring never goes to the yes of a question by itself, and a double press is no yes", async ({
	page,
}) => {
	await plugin(page, LIST("marked"));
	await onRow(page, "C");
	await page.keyboard.press("Enter");
	await expect.poll(() => now(page)).toBe("no");
	await page.waitForTimeout(600);
	await page.keyboard.press("Enter");
	await expect.poll(() => now(page), { message: "kept: back in the list" }).toMatch(/^remove-/);
	expect(await gone(page)).toBe("");
	/* One that does not say that it is a question looks like any other page. */
	expect(await doublePress(page, LIST("plain"))).toMatch(/^(yes|no)$/);
	expect(await gone(page)).toBe("");
});
for (const key of ["Enter", "Space"])
	test(`a held ${key} counts only for the control it began on`, async ({ page }) => {
		for (const asks of ["", "marked", "plain"]) {
			await plugin(page, LIST(asks));
			await onRow(page, "C");
			await hold(page, key, 20);
			expect(await gone(page), "asks: " + asks).toBe(asks ? "" : "C");
		}
		/* The page draws itself anew all the time while the key is held. */
		await plugin(page, LIST(""));
		await onRow(page, "C");
		await page.evaluate(() => (window.often = setInterval(() => window.paint(), 30)));
		await hold(page, key, 20);
		await page.evaluate(() => clearInterval(window.often));
		expect((await gone(page)).length).toBeLessThan(2);
	});
test("a held Enter goes on pressing a button that stays, as in Framey 1.0", async ({ page }) => {
	await plugin(page, box => {
		window.count = 0;
		box.innerHTML =
			"<button id=more style='height:60px'>More</button><button id=other style='height:60px'>Other</button>";
		box.querySelector("#more").onclick = () => window.count++;
	});
	await page.locator("#other").focus();
	await page.keyboard.press("ArrowLeft");
	await hold(page, "Enter", 5);
	expect(await page.evaluate(() => window.count)).toBe(6);
});

test("a page with a canvas keeps its keys: no ring, and Space presses nothing", async ({ page }) => {
	const game = (box, api) => {
		window.api = api;
		window.heard = [];
		window.pressed = [];
		window.paint = () => {
			box.innerHTML =
				"<button id=new style='display:block;height:50px'>New game</button><canvas width=300 height=200></canvas>" +
				"<button id=quit style='display:block;height:50px'>Quit</button>";
			box.querySelectorAll("button").forEach(b => (b.onclick = () => window.pressed.push(b.id)));
		};
		window.paint();
		document.addEventListener("keydown", ev => window.heard.push(ev.key));
	};
	await plugin(page, game);
	await page.evaluate(() => document.activeElement.blur());
	const KEYS = ["ArrowDown", "ArrowRight", "PageDown", "Space", "ArrowUp", "Space"];
	for (const key of KEYS) await page.keyboard.press(key);
	expect(await now(page)).toBe("nothing");
	expect(await page.evaluate(() => [window.heard.length, window.pressed])).toEqual([KEYS.length, []]);
	await page.locator("#new").focus();
	expect(await steps(page, "ArrowDown", 2)).toEqual(["new", "new"]);
	for (const button of [10, 12, 1]) await steam(page, button);
	expect(await now(page), "Steam's events change nothing either").toBe("new");
	expect(await page.evaluate(() => window.pressed)).toEqual([]);
	/* Somebody who came with the keys: a page that is drawn anew does not get a ring by itself. */
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
	await page.keyboard.press("ArrowDown");
	await stickIsThere(page);
	await page.evaluate(() => window.Framey.open("mine1"));
	await page.waitForTimeout(150);
	await page.evaluate(() => {
		document.activeElement.blur();
		window.paint();
	});
	await page.waitForTimeout(150);
	expect(await now(page)).toBe("nothing");
	await page.keyboard.press("Space");
	expect(await page.evaluate(() => window.pressed)).toEqual([]);
	/* A question of Framey over the game is walked, and Escape still leads out. */
	await page.evaluate(() => void window.api.ui.ask({ title: "Leave the game?", yes: "Leave", no: "Stay" }));
	await expect(page.getByRole("button", { name: "Stay" })).toBeVisible();
	const first = await now(page);
	await page.keyboard.press("ArrowRight");
	await page.keyboard.press("ArrowLeft");
	await page.keyboard.press("ArrowUp");
	expect(await now(page)).not.toBe(first);
	await page.keyboard.press("Escape");
	await expect(page.getByRole("button", { name: "Stay" })).toHaveCount(0);
	await page.keyboard.press("Escape");
	await expect(page.locator(".fyh-row").first()).toBeVisible();
});

test("a plugin's scrolling text is read with the keys, to its end and back, and then lets go", async ({ page }) => {
	await plugin(page, box => {
		box.innerHTML =
			"<button id=above style='display:block;height:50px'>above</button>" +
			"<div id=text tabindex=0 style='height:100px;overflow:auto'><div style='height:300px'>long</div></div>" +
			"<button id=below style='display:block;height:50px'>below</button>";
	});
	const at = () => page.evaluate(() => document.getElementById("text").scrollTop);
	await page.locator("#above").focus();
	expect(await steps(page, "ArrowDown", 2)).toEqual(["text", "text"]);
	expect(await at()).toBeGreaterThan(20);
	let presses = 0;
	while ((await now(page)) === "text" && presses++ < 12) await page.keyboard.press("ArrowDown");
	expect(await now(page)).toBe("below");
	expect(await at()).toBe(200);
	await page.keyboard.press("ArrowUp");
	expect(await now(page)).toBe("text");
	for (presses = 0; (await now(page)) === "text" && presses < 12; presses++) await page.keyboard.press("ArrowUp");
	expect(await now(page)).toBe("above");
	expect(await at()).toBe(0);
});

const FIELDS = box => {
	const field = (id, html) => `<div style="height:52px">${html.replace(" ", ` id=${id} style="height:50px" `)}</div>`;
	box.innerHTML =
		field("above", "<button >above</button>") +
		field("number", "<input type=number value=5>") +
		field("time", "<input type=time value=10:10>") +
		field("range", "<input type=range min=0 max=10 value=5>") +
		field("choice", "<select ><option>one<option>two<option>three</select>") +
		field("check", "<input type=checkbox>") +
		field("text", "<textarea >one\ntwo</textarea>") +
		field("below", "<button >below</button>");
};
const valueOf = (page, id) => page.evaluate(x => document.getElementById(x).value, id);
const hint = page => page.locator(".fy-hints").innerText();
test("on a plugin's page up and down change a number, a time, a slider and a choice, as in Framey 1.0", async ({
	page,
}) => {
	await plugin(page, FIELDS);
	for (const [id, key, value] of [
		["number", "ArrowUp", "6"],
		["number", "ArrowDown", "5"],
		["time", "ArrowUp", "11:10"],
		["range", "ArrowUp", "6"],
		["range", "ArrowRight", "7"],
		["choice", "ArrowDown", "two"],
		["choice", "ArrowUp", "one"],
	]) {
		await page.locator("#" + id).focus();
		await page.keyboard.press(key);
		expect([await now(page), await valueOf(page, id)], `${key} on ${id}`).toEqual([id, value]);
	}
	/* The line says how one gets on, and it is true. */
	await page.locator("#above").focus();
	await page.keyboard.press("ArrowDown");
	expect(await now(page)).toBe("number");
	await stickIsThere(page);
	for (const [id, next] of [
		["number", "time"],
		["range", "choice"],
		["choice", "check"],
	]) {
		await page.locator("#" + id).focus();
		await expect(page.locator(".fy-hints")).toContainText("Change");
		await expect(page.locator(".fy-hints")).toContainText(/Tab\s*Next/);
		await page.keyboard.press("Tab");
		expect(await now(page)).toBe(next);
	}
	/* A check box takes the space bar, not Enter. */
	await page.locator("#check").focus();
	await expect(page.locator(".fy-hints")).toContainText(/Space\s*Turn on/);
	await page.keyboard.press("Space");
	expect(await page.evaluate(() => document.getElementById("check").checked)).toBe(true);
	await expect(page.locator(".fy-hints")).toContainText(/Space\s*Turn off/);
});
test("with Steam's own events nobody is caught in a field, because the browser does nothing with them there", async ({
	page,
}) => {
	await plugin(page, FIELDS);
	await page.locator("#above").focus();
	const seen = [];
	for (let i = 0; i < 7; i++) {
		await steam(page, 10);
		seen.push(await now(page));
	}
	expect(seen).toEqual(["number", "time", "range", "choice", "check", "text", "below"]);
	await stickIsThere(page);
	await page.locator("#number").focus();
	await expect(page.locator(".fy-hints")).toBeVisible();
	expect(await hint(page)).not.toMatch(/Change|Tab|Type/);
	expect(await valueOf(page, "number")).toBe("5");
});
test("one press that comes in two ways counts once, whichever comes first", async ({ page }) => {
	/* This listener is there before Framey, so Steam's event is the first of the two. */
	await page.addInitScript(() => {
		window.also = "";
		const send = when => ev => {
			if (ev.isTrusted && window.also === when)
				document.activeElement.dispatchEvent(
					new CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true, detail: { button: 10 } }),
				);
		};
		window.addEventListener("keydown", send("before"), true);
		window.lateToo = () => document.addEventListener("keydown", send("after"), true);
	});
	await plugin(page, LINES);
	await page.evaluate(() => window.lateToo());
	for (const when of ["before", "after"]) {
		await page.locator("#line1").focus();
		await page.waitForTimeout(200);
		await page.evaluate(x => (window.also = x), when);
		await page.keyboard.press("ArrowDown");
		expect(await now(page), when).toBe("line2");
	}
});

test("a page that comes late does not take the focus from somebody who went on meanwhile", async ({ page }) => {
	const late = box => {
		box.innerHTML =
			"<button id=a style='height:60px'>a</button><button id=next style='height:60px'>next</button>" +
			"<input id=field style='display:block;height:60px'>";
		window.Framey._k("test-token").move.pager(document.createElement("i"), box.querySelector("#next"), () =>
			setTimeout(() => {
				const b = document.createElement("button");
				b.id = "late";
				b.textContent = "late";
				box.append(b);
			}, 500),
		);
	};
	for (const goOn of [
		() => page.locator("#field").click(),
		async () => {
			await page.keyboard.press("Tab");
			await page.keyboard.press("Tab");
		},
	]) {
		await plugin(page, late);
		await page.locator("#a").focus();
		await page.keyboard.press("PageDown");
		await goOn();
		await page.keyboard.type("ab");
		await expect(page.locator("#late")).toBeVisible();
		await page.waitForTimeout(100);
		expect([await now(page), await valueOf(page, "field")]).toEqual(["field", "ab"]);
	}
	await plugin(page, late);
	await page.locator("#a").focus();
	await page.keyboard.press("PageDown");
	await expect.poll(() => now(page), { message: "whoever waits gets there" }).toBe("late");
});

test("the hints are worked out at most five times a second, however much a page moves", async ({ page }) => {
	await plugin(page, box => {
		for (let i = 0; i < 12; i++) {
			const b = document.createElement("button");
			b.textContent = "Button " + i;
			b.style.cssText = "height:48px";
			box.append(b);
		}
		const bar = box.appendChild(document.createElement("div"));
		let n = 0;
		const step = () => {
			bar.style.width = (n++ % 100) + "px";
			requestAnimationFrame(step);
		};
		step();
	});
	await page.getByRole("button", { name: "Button 3" }).focus();
	await page.keyboard.press("ArrowRight");
	await expect(page.locator(".fy-hints")).toBeVisible();
	const looks = await page.evaluate(async () => {
		const { shell } = window.Framey._k("test-token"),
			{ getBoundingClientRect: real } = shell.panel;
		let n = 0;
		shell.panel.getBoundingClientRect = function () {
			n++;
			return real.call(this);
		};
		await new Promise(done => setTimeout(done, 2000));
		delete shell.panel.getBoundingClientRect;
		return n;
	});
	expect(looks).toBeGreaterThan(2);
	expect(looks).toBeLessThan(12);
	await page.mouse.move(300, 300);
	await page.mouse.move(100, 100);
	await expect(page.locator(".fy-hints")).toHaveCount(0);
	await page.waitForTimeout(400);
	await expect(page.locator(".fy-hints"), "none that was still to be drawn").toHaveCount(0);
});

test("without the focus, one press back leads one step back out of a question and of a page on the whole screen", async ({
	page,
}) => {
	await plugin(page, (box, api) => {
		window.api = api;
		box.append(api.ui.button({ label: "Its button" }));
		api.pages.register({ id: "big", title: "Big", mode: "full", render: b => (b.textContent = "The whole screen") });
	});
	const back = async () => {
		await page.evaluate(() => document.activeElement.blur());
		expect(await now(page)).toBe("nothing");
		await page.keyboard.press("Escape");
	};
	await page.evaluate(() => void window.api.ui.ask({ title: "Really?", yes: "Yes", no: "No" }));
	await expect(page.getByRole("button", { name: "Yes" })).toBeVisible();
	await back();
	await expect(page.getByRole("button", { name: "Yes" })).toHaveCount(0);
	await expect(page.getByRole("button", { name: "Its button" })).toBeVisible();
	await page.evaluate(() => window.api.pages.open("big"));
	await expect(page.getByText("The whole screen")).toBeVisible();
	await back();
	await expect(page.getByText("The whole screen")).toHaveCount(0);
	await expect(page.getByRole("button", { name: "Its button" })).toBeVisible();
	await back();
	await expect(page.locator(".fyh-row").first()).toBeVisible();
});

/* What a plugin made for Framey 1.0 does with the arrows, without preventDefault(): nobody ever asked it for that. */
const nothingFocused = page => page.evaluate(() => document.activeElement.blur());
const GAME = `box => {
	window.heard = [];
	window.pressed = [];
	const paint = () => {
		box.innerHTML = "<button id=new style='display:block;height:50px'>New game</button><div style='height:200px'></div>";
		box.lastChild.textContent = window.heard.length;
		box.firstChild.onclick = () => window.pressed.push("new");
	};
	paint();
	document.addEventListener("keydown", ev => {
		window.heard.push(ev.key);
		HOW;
	});
}`;
for (const [name, how] of [
	["draws at once", "paint()"],
	["draws with the next picture", "requestAnimationFrame(paint)"],
	["draws nothing and only tells its backend", ""],
])
	test(`a page that listens to the arrows and ${name} has every key, and nothing is pressed`, async ({ page }) => {
		await plugin(page, GAME.replace("HOW", how));
		await nothingFocused(page);
		const keys = ["ArrowDown", "ArrowRight", "Space", "ArrowUp", "Enter"];
		for (const key of keys) {
			await page.keyboard.press(key);
			expect(await now(page), key).toBe("nothing");
		}
		expect(await page.evaluate(() => [window.heard, window.pressed])).toEqual([
			["ArrowDown", "ArrowRight", " ", "ArrowUp", "Enter"],
			[],
		]);
	});
const drawn = page =>
	page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done)))));
for (const [name, how] of [
	["draws at once", "paint()"],
	["draws with the next picture", "requestAnimationFrame(paint)"],
	["draws a moment later", "setTimeout(paint, 60)"],
	["keeps the key and draws at once", "ev.stopPropagation(); paint()"],
])
	test(`a game somebody came to with the keys gets no ring back once it uses the arrows itself: ${name}`, async ({
		page,
	}) => {
		await plugin(page, LINES);
		await page.locator("#line1").focus();
		await page.keyboard.press("ArrowDown");
		await stickIsThere(page);
		await plugin(page, GAME.replace("HOW", how));
		await page.locator("#new").focus();
		/* The page draws itself anew, so the button that had the focus is gone. */
		await page.evaluate(() => (document.querySelector("#new").old = true));
		await page.keyboard.press("ArrowDown");
		await page.waitForFunction(() => !document.querySelector("#new").old);
		await drawn(page);
		expect(await now(page)).toBe("nothing");
		await page.keyboard.press("Space");
		expect(await page.evaluate(() => window.pressed)).toEqual([]);
	});
test("a grid that moves its own focus goes its own way, round at the end too", async ({ page }) => {
	await plugin(page, box => {
		box.innerHTML =
			"<div id=grid style='display:grid;grid-template-columns:100px 100px'>" +
			[0, 1, 2, 3, 4, 5].map(i => `<button id=t${i} style='height:60px'>${i}</button>`).join("") +
			"</div><button id=below style='display:block;height:60px'>Delete all</button>";
		const all = [...box.querySelectorAll("#grid button")];
		box.querySelector("#grid").addEventListener("keydown", ev => {
			const by = { ArrowDown: 2, ArrowUp: -2, ArrowRight: 1, ArrowLeft: -1 }[ev.key];
			if (by) all[(all.indexOf(ev.target) + by + all.length) % all.length].focus();
		});
	});
	await page.locator("#t3").focus();
	expect(await steps(page, "ArrowDown", 2)).toEqual(["t5", "t1"]);
	expect(await steps(page, "ArrowRight", 2)).toEqual(["t2", "t3"]);
	/* What stands beside the grid is walked as ever. */
	await page.locator("#below").focus();
	expect(await steps(page, "ArrowUp", 1)).not.toEqual(["below"]);
});
test("a field with its own suggestions: Enter takes the one that is marked", async ({ page }) => {
	await plugin(page, box => {
		window.chosen = "";
		window.pressed = [];
		box.innerHTML =
			"<input id=field style='display:block;height:50px'><div id=found></div>" +
			"<button id=del style='display:block;height:60px'>Remove everything</button>";
		const words = ["Alpha", "Beta", "Gamma"];
		let at = -1;
		const draw = () =>
			(box.querySelector("#found").innerHTML = words
				.map((w, i) => `<div style="height:30px;background:${i === at ? "#55f" : "none"}">${w}</div>`)
				.join(""));
		box.querySelector("#field").addEventListener("keydown", ev => {
			if (ev.key === "ArrowDown") at = Math.min(2, at + 1);
			if (ev.key === "ArrowUp") at = Math.max(0, at - 1);
			if (ev.key === "Enter") window.chosen = words[at];
			draw();
		});
		box.querySelector("#del").onclick = () => window.pressed.push("del");
		draw();
	});
	await page.locator("#field").click();
	await page.keyboard.type("a");
	expect(await steps(page, "ArrowDown", 2)).toEqual(["field", "field"]);
	await page.keyboard.press("Enter");
	expect(await page.evaluate(() => [window.chosen, window.pressed])).toEqual(["Beta", []]);
});
test("Framey's own controls on a plugin's page hear every key and are walked all the same", async ({ page }) => {
	await plugin(page, (box, api) => {
		const old = window.Framey.button("Old button", "height:60px", () => {});
		old.id = "old";
		box.append(
			old,
			api.ui.button({ label: "Button", onclick() {} }),
			api.ui.toggle({ label: "Toggle", value: false, onchange() {} }),
			api.ui.slider({ label: "Slider", value: 5, min: 0, max: 10, onchange() {} }),
			api.ui.group(api.ui.button({ label: "In a group", onclick() {} })),
		);
		const last = document.createElement("button");
		last.id = "last";
		last.style.cssText = "display:block;height:60px";
		box.append(last);
	});
	await page.locator("#old").focus();
	const down = await steps(page, "ArrowDown", 5);
	expect(new Set(down).size, down.join(" > ")).toBe(5);
	expect(down[4]).toBe("last");
	expect((await steps(page, "ArrowUp", 5))[4]).toBe("old");
});
test("Framey's report opened over a plugin's page is walked with the arrows", async ({ page }) => {
	await plugin(page, box => (box.innerHTML = "<button id=a style='height:60px'>a</button>"));
	await page.evaluate(() => void window.Framey._k("test-token").report({}));
	const report = page.locator("[role=dialog][aria-modal=true]");
	await expect(report).toBeVisible();
	const first = await now(page);
	const seen = [];
	for (const key of ["ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft"]) seen.push(...(await steps(page, key, 1)));
	expect(
		seen.some(x => x !== first),
		[first, ...seen].join(" > "),
	).toBe(true);
});

test("nobody is thrown out of a field that Framey does not know", async ({ page }) => {
	await plugin(page, box => {
		const high = "style='display:block;height:44px'";
		box.innerHTML =
			`<button id=above ${high}>above</button><my-field id=open ${high}></my-field><my-field id=shut ${high}></my-field>` +
			`<div id=plain ${high} contenteditable=plaintext-only>hello</div><div id=other ${high} contenteditable=TRUE>hello</div>` +
			`<iframe id=paper style='display:block;height:60px'></iframe><button id=below ${high}>below</button>`;
		window.inner = {};
		for (const mode of ["open", "closed"]) {
			const host = box.querySelector(mode === "open" ? "#open" : "#shut");
			if (mode === "closed") host.tabIndex = 0;
			const root = host.attachShadow({ mode });
			root.innerHTML = "<input id=t value=hello><input id=n type=number value=5>";
			window.inner[mode] = root;
		}
		const paper = (window.paper = box.querySelector("iframe").contentDocument);
		paper.body.textContent = "hello";
		paper.designMode = "on";
	});
	const inside = (mode, id) =>
		page.evaluate(
			([m, i]) => {
				const e = window.inner[m].getElementById(i);
				e.focus();
				if (i === "t") e.setSelectionRange(3, 3);
			},
			[mode, id],
		);
	for (const mode of ["open", "closed"]) {
		for (const [id, key, want] of [
			["t", "ArrowLeft", ["t", 2, "5"]],
			["t", "ArrowRight", ["t", 4, "5"]],
			["n", "ArrowUp", ["n", 4, "6"]],
			["n", "ArrowDown", ["n", 4, "5"]],
		]) {
			await inside(mode, id);
			await page.keyboard.press(key);
			const [on, at, value] = await page.evaluate(m => {
				const root = window.inner[m],
					get = i => root.getElementById(i);
				return [root.activeElement?.id, get("t").selectionStart, get("n").value];
			}, mode);
			expect([on, id === "t" ? at : want[1], value], `${mode}: ${key} in ${id}`).toEqual(want);
		}
	}
	for (const id of ["plain", "other"]) {
		await page.locator("#" + id).click();
		await page.keyboard.press("End");
		expect(await steps(page, "ArrowLeft", 2), id).toEqual([id, id]);
		expect(await page.evaluate(() => getSelection().anchorOffset), id).toBe(3);
	}
	await page.frameLocator("#paper").locator("body").click();
	await page.keyboard.press("End");
	for (let i = 0; i < 2; i++) await page.keyboard.press("ArrowLeft");
	expect(await page.evaluate(() => [document.activeElement.id, window.paper.getSelection().anchorOffset])).toEqual([
		"paper",
		3,
	]);
});

/* A page with a plus that is drawn anew at each press. `often` is how many there are, `how` who gives the focus back. */
const PLUS = (how, often) => `box => {
	window.count = 0;
	const draw = first => {
		box.innerHTML = "<button id=other style='height:60px'>Other</button><b>" + window.count + "</b>" +
			Array.from({ length: ${often} }, (_, i) => "<p>Thing " + i + " <button id=plus" + i + " style='height:60px'>+</button></p>").join("");
		const plus = box.querySelector("#plus0");
		plus.onclick = () => (window.count++, draw());
		const back = () => (plus.focus(), (window.given = window.count));
		if (!first) (${{ nobody: "() => {}", timeout: "() => setTimeout(back)", frame: "() => requestAnimationFrame(back)", late: "() => setTimeout(back, 150)", once: "back" }[how]})();
	};
	draw(true);
}`;
for (const [how, often] of [
	["nobody", 1],
	["once", 1],
	["timeout", 1],
	["frame", 1],
	["timeout", 3],
	["frame", 3],
	["late", 3],
])
	test(`eight quick presses on a plus count eight times: ${often} on the page, focus given back by ${how}`, async ({
		page,
	}) => {
		await plugin(page, PLUS(how, often));
		await page.locator("#other").focus();
		await page.keyboard.press("ArrowDown");
		await stickIsThere(page);
		await page.locator("#plus0").focus();
		await quickly(page);
		for (let i = 1; i <= 8; i++) {
			await page.keyboard.press("Enter");
			/* The plugin has done its part, or Framey has where nobody else does it. */
			if (how !== "nobody") await expect.poll(() => page.evaluate(() => window.given)).toBe(i);
			await expect.poll(() => now(page)).toBe("plus0");
			expect(await page.evaluate(() => window.count)).toBe(i);
		}
	});
test("a ring that was on its way stays away once the plugin has put its focus back, also when the page is drawn again just then", async ({
	page,
}) => {
	await plugin(page, PLUS("timeout", 3));
	await page.locator("#other").focus();
	await page.keyboard.press("ArrowDown");
	await stickIsThere(page);
	await page.locator("#plus0").focus();
	await quickly(page);
	/* The next picture comes only when the second press has begun, but before the plugin draws for it. */
	await page.evaluate(() => {
		const real = window.requestAnimationFrame,
			held = [];
		let presses = 0;
		window.requestAnimationFrame = fn => held.push(fn);
		const press = () => {
			if (++presses < 2) return;
			window.removeEventListener("click", press, true);
			window.requestAnimationFrame = real;
			held.forEach(fn => fn(performance.now()));
		};
		window.addEventListener("click", press, true);
	});
	for (let i = 1; i <= 3; i++) {
		await page.keyboard.press("Enter");
		await expect.poll(() => now(page)).toBe("plus0");
		expect(await page.evaluate(() => window.count)).toBe(i);
	}
});

test("a press that comes as Steam's event and then as a key counts once and is never lost, Escape too", async ({
	page,
}) => {
	await page.addInitScript(() => {
		const BUTTONS = { ArrowUp: 9, ArrowDown: 10, ArrowLeft: 11, ArrowRight: 12, Enter: 1, Escape: 2 };
		window.addEventListener(
			"keydown",
			ev => {
				if (!window.also || !ev.isTrusted || !BUTTONS[ev.key]) return;
				document.activeElement.dispatchEvent(
					new CustomEvent("vgp_onbuttondown", {
						bubbles: true,
						cancelable: true,
						detail: { button: BUTTONS[ev.key] },
					}),
				);
			},
			true,
		);
	});
	const buttons = (box, api) => {
		window.also = true;
		window.count = 0;
		const own = document.createElement("button");
		own.id = "own";
		own.style.cssText = "display:block;height:60px";
		own.onclick = () => window.count++;
		box.append(api.ui.button({ label: "Go", onclick: () => window.count++ }), own);
	};
	const counted = () => page.evaluate(() => window.count);
	/* The very first press of all is Enter, then Escape. */
	await plugin(page, buttons);
	await page.getByRole("button", { name: "Go" }).focus();
	await page.keyboard.press("Enter");
	await expect.poll(counted).toBe(1);
	await page.locator("#own").focus();
	await page.keyboard.press("Enter");
	await expect.poll(counted).toBe(2);
	await page.keyboard.press("Escape");
	await expect(page.locator("#own")).toHaveCount(0);
	await expect(page.locator(".fyh-row").first()).toBeVisible();
	/* A page with a canvas hears every key. */
	await plugin(page, box => {
		window.heard = [];
		box.innerHTML = "<canvas width=300 height=200></canvas><button id=quit>Quit</button>";
		document.addEventListener("keydown", ev => window.heard.push(ev.key + ev.isTrusted));
	});
	await nothingFocused(page);
	for (const key of ["ArrowDown", "ArrowRight", "Enter"]) await page.keyboard.press(key);
	expect(await page.evaluate(() => window.heard)).toEqual(["ArrowDowntrue", "ArrowRighttrue", "Entertrue"]);
	await page.keyboard.press("Escape");
	await expect(page.locator("#quit")).toHaveCount(0);
});
test("on a page in a frame, a press that comes as a key and as Steam's event counts once", async ({ page }) => {
	/* Steam's event comes to the window that holds the frame, the key to the frame. */
	await page.addInitScript(() =>
		window.addEventListener(
			"keydown",
			ev => {
				if (window === window.top || !ev.isTrusted || ev.key !== "Enter") return;
				const above = window.parent;
				above.document.activeElement.dispatchEvent(
					new above.CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true, detail: { button: 1 } }),
				);
			},
			true,
		),
	);
	await plugin(page, box => {
		window.count = 0;
		const frame = document.createElement("iframe");
		frame.srcdoc = "<button id=inside style='height:60px' onclick='parent.count++'>Go</button>";
		box.append(frame);
	});
	const inside = page.frameLocator("iframe").locator("#inside");
	for (const times of [1, 2, 3]) {
		await inside.focus();
		await page.keyboard.press("Enter");
		await expect.poll(() => page.evaluate(() => window.count)).toBeGreaterThanOrEqual(times);
		await page.waitForTimeout(300); // Longer than Framey waits for the other of the two.
		expect(await page.evaluate(() => window.count)).toBe(times);
	}
});
test("a page that listens on the body hears one Escape once when nothing has the focus", async ({ page }) => {
	await plugin(page, box => {
		window.times = 0;
		box.innerHTML = "<button id=a style='height:60px'>a</button>";
		document.body.onkeydown = ev => ev.key === "Escape" && window.times++;
	});
	await nothingFocused(page);
	await page.keyboard.press("Escape");
	await expect(page.locator("#a")).toHaveCount(0);
	expect(await page.evaluate(() => window.times)).toBe(1);
});
