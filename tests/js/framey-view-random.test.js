"use strict";
/* Random pages, and random changes on them: after every press Framey's renderer has to show exactly what the real
 * React 19 shows. First made by the reviewer of the renderer. FRAMEY_RANDOM_PAGES=120 looks at more of them. */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { makeDom } = require("./harness");
const { RENDERERS, installed } = require("./decky-renderers.cjs");

const random = seed => () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);

/* The page after each of 40 presses. Every part has a state, reads a surrounding and draws others by both. */
function walk(create, seed) {
	const { window, document } = makeDom({ loadFiles: [], fakeTimers: false }),
		failed = [],
		view = create(document, { onError: error => failed.push(error.message) }),
		box = document.createElement("div");
	document.body.append(box);
	const { React: R } = view,
		h = R.createElement,
		next = random(seed),
		setters = new Map(),
		Around = R.createContext("-"),
		kinds = [];
	const Part = ({ id, depth }) => {
		const [n, set] = R.useState(id % 4),
			around = R.useContext(Around);
		R.useEffect(() => {
			setters.set(id, set);
			return () => setters.delete(id);
		}, []);
		const places = depth > 3 ? [] : Array.from({ length: n % 5 }, (_, i) => (n > 6 ? (n % 5) - i : i));
		const inside = places.map(place => {
			const child = id * 5 + place + 1;
			return h(kinds[child % 3], { key: place, id: child, depth: depth + 1 });
		});
		const all = [`(${id}:${n}${around}`, id % 3 ? inside : h("p", null, inside), n % 2 ? h("i", null, "odd") : null, ")"];
		if (id % 4 === 1) return h(Around.Provider, { value: n }, ...all);
		return h(id % 4 === 2 ? "span" : R.Fragment, null, ...all);
	};
	kinds.push(
		Part,
		R.memo(Part),
		R.forwardRef(p => h(Part, p)),
	);
	let work;
	const root = view.ReactDOM.createRoot(box);
	view.act(() => root.render(h("div", { onClick: () => work() }, h(Part, { id: 2, depth: 0 }))));
	const pages = [box.innerHTML];
	for (let press = 0; press < 40; press++) {
		const ids = [...setters.keys()].sort((a, b) => a - b),
			changes = Array.from({ length: 1 + Math.floor(next() * 3) }, () => [
				ids[Math.floor(next() * ids.length)],
				Math.floor(next() * 12),
			]);
		work = () => changes.forEach(([id, value]) => setters.get(id)?.(value));
		view.act(() => box.querySelector("div").click());
		pages.push(box.innerHTML);
	}
	view.dispose();
	window.close();
	return { pages, failed };
}

const count = Number(process.env.FRAMEY_RANDOM_PAGES) || 20;
test(
	`${count} random pages are the same as with React after every press`,
	{ skip: !installed && "React is not installed beside jsdom" },
	t => {
		const say = console.error;
		console.error = () => {};
		t.after(() => (console.error = say));
		const [ours, react] = Object.values(RENDERERS);
		for (let seed = 1; seed <= count; seed++) {
			const one = walk(ours, seed),
				two = walk(react, seed),
				at = one.pages.findIndex((page, i) => page !== two.pages[i]);
			assert.ok(new Set(two.pages).size > 5, "The page changes at all");
			assert.equal(at, -1, `page ${seed}, press ${at}:\n${one.pages[at]}\n${two.pages[at]}`);
			assert.deepEqual([one.failed, two.failed], [[], []]);
		}
	},
);
