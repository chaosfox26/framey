"use strict";
/* What a plugin written for React relies on, asked of Framey's renderer and of the real React 19 alike:
 * only what changed is drawn again, parts that come later, and fields that start with a value. */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { makeDom } = require("./harness");
const { withBoth, RENDERERS } = require("./decky-renderers.cjs");

function setup(t, create) {
	const { window, document } = makeDom({ loadFiles: [], fakeTimers: false }),
		caught = [],
		failed = [],
		say = console.error;
	console.error = () => {}; // React writes there what the tests look at themselves.
	const view = create(document, {
			onCaughtError: error => caught.push(error.message),
			onError: error => failed.push(error.message),
		}),
		box = document.createElement("div");
	document.body.append(box);
	t.after(() => {
		view.dispose();
		console.error = say;
		window.close();
	});
	const { React: R } = view,
		root = view.ReactDOM.createRoot(box, { onCaughtError: error => caught.push(error.message) }); // React asks here.
	/* Does the work and lets everything happen that waited for it. */
	const settle = work =>
		R.act
			? R.act(async () => {
					await work();
				})
			: Promise.resolve(work()).then(() => new Promise(done => setImmediate(done)));
	return {
		R,
		h: R.createElement,
		box,
		window,
		caught,
		failed,
		root,
		act: view.act,
		settle,
		find: selector => box.querySelector(selector),
		click: selector => view.act(() => box.querySelector(selector).click()),
	};
}
/* Something that arrives when the test says so. */
const later = () => {
	const it = {};
	it.promise = new Promise((give, fail) => Object.assign(it, { give, fail }));
	return it;
};
const frameOf = R =>
	class Frame extends R.Component {
		constructor(props) {
			super(props);
			this.state = { broken: null };
		}
		static getDerivedStateFromError(error) {
			return { broken: error.message };
		}
		render() {
			return this.state.broken ? R.createElement("b", null, "frame: " + this.state.broken) : this.props.children;
		}
	};
const counter = (R, name = "count") =>
	function Counter() {
		const [n, set] = R.useState(0);
		return R.createElement("button", { id: name, onClick: () => set(n + 1) }, name + " " + n);
	};

withBoth(test, "a part defined inside another part's drawing keeps its state", async (t, create) => {
	const e = setup(t, create);
	function Outer() {
		const Inner = counter(e.R);
		return e.h("section", null, e.h("i", null, "around"), e.h(Inner));
	}
	e.root.render(e.h(Outer));
	const button = e.find("button");
	e.click("button");
	e.click("button");
	assert.equal(e.find("button"), button, "It is the same element, so the focus stays on it");
	assert.equal(button.textContent, "count 2");
});

withBoth(test, "only the part that changed is drawn again, and stays in its place", async (t, create) => {
	const e = setup(t, create),
		drawn = [];
	let grow;
	const Aside = ({ name }) => (drawn.push(name), e.h("i", null, name));
	function List() {
		const [n, set] = e.R.useState(1);
		grow = set;
		drawn.push("list");
		return Array.from({ length: n }, (_, i) => e.h("li", { key: i }, String(i)));
	}
	e.root.render(e.h("ul", null, e.h(Aside, { name: "a" }), e.h(List), e.h(Aside, { name: "z" })));
	assert.deepEqual(drawn.splice(0), ["a", "list", "z"]);
	e.act(() => grow(3));
	assert.equal(e.box.textContent, "a012z");
	e.act(() => grow(0));
	assert.equal(e.box.textContent, "az");
	assert.deepEqual(drawn, ["list", "list"]);
});

withBoth(test, "a part drawn again alone still knows its surroundings", async (t, create) => {
	const e = setup(t, create),
		Colour = e.R.createContext("none");
	const Leaf = () => {
		const [n, set] = e.R.useState(0);
		return e.h("svg", null, e.h("text", { onClick: () => set(n + 1) }, e.R.useContext(Colour) + n), n ? e.h("g") : null);
	};
	e.root.render(e.h(Colour.Provider, { value: "blue" }, e.h("div", null, e.h(Leaf))));
	e.act(() => e.find("text").dispatchEvent(new e.window.Event("click", { bubbles: true })));
	assert.equal(e.find("text").textContent, "blue1");
	assert.equal(e.find("g").namespaceURI, "http://www.w3.org/2000/svg");
});

withBoth(test, "a mistake in a part drawn again alone goes to the frame around it, and nothing else is lost", async (t, create) => {
	const e = setup(t, create),
		Frame = frameOf(e.R),
		Other = counter(e.R, "other");
	function Bad() {
		const [bad, set] = e.R.useState(false);
		if (bad) throw new Error("made up");
		return e.h("button", { id: "bad", onClick: () => set(true) }, "press");
	}
	e.root.render(e.h("div", null, e.h(Other), e.h(Frame, null, e.h("p", null, e.h(Bad)))));
	e.click("#other");
	e.click("#bad");
	assert.equal(e.box.textContent, "other 1frame: made up");
	e.click("#other");
	assert.equal(e.box.textContent, "other 2frame: made up");
	assert.deepEqual([e.caught, e.failed], [["made up"], []]);
});

withBoth(test, "memo leaves out a drawing while nothing it was given has changed", async (t, create) => {
	const e = setup(t, create);
	let plain = 0,
		asked = 0,
		again;
	const Row = e.R.memo(({ name }) => (plain++, e.h("i", null, name))),
		Loose = e.R.memo(
			({ name }) => (asked++, e.h("b", null, name)),
			() => true,
		),
		Old = e.R.memo(
			class extends e.R.Component {
				render() {
					return e.h("u", null, this.props.name);
				}
			},
		);
	function List() {
		const [name, set] = e.R.useState("one");
		again = set;
		return [e.h(Row, { key: 1, name: "same" }), e.h(Row, { key: 2, name }), e.h(Loose, { key: 3, name }), e.h(Old, { key: 4, name })];
	}
	e.root.render(e.h(List));
	e.act(() => again("two"));
	assert.equal(e.box.textContent, "sametwoonetwo");
	assert.deepEqual([plain, asked], [3, 1]);
});

for (const [kind, attributes] of [
	["input", {}],
	["textarea", {}],
])
	withBoth(test, `a starting text that comes a moment later is shown in a ${kind}, but never over what was typed`, async (t, create) => {
		const e = setup(t, create),
			draw = defaultValue => e.root.render(e.h(kind, { ...attributes, defaultValue }));
		for (const empty of ["", null]) {
			draw(empty);
			draw("example.com");
			assert.equal(e.find(kind).value, "example.com");
		}
		e.find(kind).value = "typed";
		draw("example.org");
		assert.equal(e.find(kind).value, "typed");
	});

withBoth(test, "a tick and a choice may start with a value too", async (t, create) => {
	const e = setup(t, create);
	const options = ["a", "b"].map(value => e.h("option", { key: value, value }, value));
	e.root.render([
		e.h("input", { key: 1, type: "checkbox", defaultChecked: true }),
		e.h("select", { key: 2, defaultValue: "b" }, options),
	]);
	assert.equal(e.find("input").checked, true);
	assert.equal(e.find("select").value, "b");
});

withBoth(test, "small things React does with what it is given", async (t, create) => {
	const e = setup(t, create),
		heard = [];
	class Named extends e.R.Component {
		static defaultProps = { name: "spare" };
		render() {
			return e.h("i", null, this.props.name);
		}
	}
	e.root.render(
		e.h(
			"div",
			{ onFocus: () => heard.push("in"), onBlur: () => heard.push("out"), draggable: true, spellCheck: false },
			e.h("input", { id: "one" }),
			e.h(Named, { name: undefined }),
			e.h("p", { style: { WebkitLineClamp: 2, aspectRatio: 2, columnCount: 3, width: 5 } }),
		),
	);
	e.act(() => e.find("#one").focus());
	e.act(() => e.find("#one").blur());
	assert.deepEqual(heard, ["in", "out"]);
	const box = e.find("div");
	assert.deepEqual([box.getAttribute("draggable"), box.getAttribute("spellcheck")], ["true", "false"]);
	assert.equal(e.find("i").textContent, "spare");
	assert.equal(e.find("p").style.width, "5px");
	assert.equal(e.find("p").style.columnCount, "3");
});

withBoth(test, "a part that comes later: the waiting text, then the part, with everything beside it kept", async (t, create) => {
	const e = setup(t, create),
		file = later(),
		Beside = counter(e.R, "beside");
	let asked = 0;
	const Late = e.R.lazy(() => (asked++, file.promise));
	e.root.render(
		e.h(
			"main",
			null,
			e.h(Beside),
			e.h(e.R.Suspense, { fallback: e.h("em", null, "one moment") }, e.h("p", null, "before "), e.h(Late, { name: "chart" })),
		),
	);
	assert.equal(e.box.textContent, "beside 0one moment");
	e.click("#beside");
	assert.equal(e.box.textContent, "beside 1one moment");
	await e.settle(() => file.give({ default: ({ name }) => e.h("strong", null, name) }));
	assert.equal(e.box.textContent, "beside 1before chart");
	assert.equal(e.find("em"), null);
	e.root.render(e.h(Late, { name: "again" }));
	assert.equal(e.box.textContent, "again");
	assert.equal(asked, 1);
});

withBoth(test, "what was there before a part had to wait keeps its state", async (t, create) => {
	const e = setup(t, create),
		file = later(),
		Kept = counter(e.R, "kept"),
		Late = e.R.lazy(() => file.promise);
	let open, ended = 0;
	function Page() {
		const [more, set] = e.R.useState(false);
		open = set;
		e.R.useEffect(() => () => ended++, []);
		return e.h(e.R.Suspense, { fallback: "one moment" }, e.h(Kept), e.h("input"), more ? e.h(Late) : null);
	}
	e.root.render(e.h(Page));
	e.click("#kept");
	e.find("input").value = "typed";
	e.act(() => open(true));
	assert.match(e.box.textContent, /one moment/);
	await e.settle(() => file.give({ default: () => e.h("i", null, "late") }));
	assert.equal(e.box.textContent, "kept 1late");
	assert.equal(e.find("input").value, "typed");
	assert.equal(ended, 0);
});

withBoth(test, "a part that cannot be fetched goes to the nearest error frame", async (t, create) => {
	const e = setup(t, create),
		file = later(),
		Frame = frameOf(e.R),
		Late = e.R.lazy(() => file.promise),
		Beside = counter(e.R, "beside");
	e.root.render(e.h("div", null, e.h(Beside), e.h(Frame, null, e.h(e.R.Suspense, { fallback: "one moment" }, e.h(Late)))));
	assert.equal(e.box.textContent, "beside 0one moment");
	await e.settle(() => file.fail(new Error("not there")));
	assert.equal(e.box.textContent, "beside 0frame: not there");
	e.click("#beside");
	assert.equal(e.box.textContent, "beside 1frame: not there");
	assert.deepEqual([e.caught, e.failed], [["not there"], []]);
});

withBoth(test, "a page that goes while a part is on its way takes everything along", async (t, create) => {
	const e = setup(t, create),
		file = later(),
		Late = e.R.lazy(() => file.promise);
	let begun = 0;
	const Part = () => (begun++, "late");
	e.root.render(e.h(e.R.Suspense, { fallback: e.h("em", null, "one moment") }, e.h(Late)));
	e.act(() => e.root.unmount());
	assert.equal(e.box.innerHTML, "");
	await e.settle(() => file.give({ default: Part }));
	assert.deepEqual([begun, e.box.innerHTML, e.failed], [0, "", []]);
});

withBoth(test, "waiting inside waiting: the inner text shows, not the outer", async (t, create) => {
	const e = setup(t, create),
		one = later(),
		two = later(),
		First = e.R.lazy(() => one.promise),
		Second = e.R.lazy(() => two.promise);
	e.root.render(
		e.h(e.R.Suspense, { fallback: "outer" }, e.h(First), e.h(e.R.Suspense, { fallback: " inner" }, e.h(Second))),
	);
	assert.equal(e.box.textContent, "outer");
	await e.settle(() => one.give({ default: () => "first" }));
	assert.equal(e.box.textContent, "first inner");
	await e.settle(() => two.give({ default: () => " second" }));
	assert.equal(e.box.textContent, "first second");
});

withBoth(test, "what one press changes is drawn once, and the handler still reads the page as it was", async (t, create) => {
	const e = setup(t, create),
		drawn = [],
		read = [];
	function Page() {
		const [a, setA] = e.R.useState(0),
			[b, setB] = e.R.useState(0);
		drawn.push(`${a}${b}`);
		return e.h("button", {
			onClick: event => {
				setA(1);
				read.push(event.target.textContent);
				setB(1);
			},
		}, `${a}${b}`);
	}
	e.root.render(e.h(Page));
	e.click("button");
	assert.deepEqual([drawn, read, e.box.textContent], [["00", "11"], ["00"], "11"]);
});

withBoth(test, "an option may stand for nothing, whatever it says", async (t, create) => {
	const e = setup(t, create);
	e.root.render(e.h("select", { value: "" }, e.h("option", { value: "" }, "Choose"), e.h("option", { value: "1" }, "One")));
	assert.equal(e.find("select").selectedOptions[0].textContent, "Choose");
});

withBoth(test, "`use` reads a surrounding, also inside a condition, and takes it itself as the provider", async (t, create) => {
	const e = setup(t, create),
		Colour = e.R.createContext("none");
	const Word = ({ on }) => e.h("i", null, on ? e.R.use(Colour) : "off");
	e.root.render([e.h(Word, { key: 1, on: true }), e.h(Colour, { key: 2, value: "blue" }, e.h(Word, { on: true }), e.h(Word))]);
	assert.equal(e.box.textContent, "noneblueoff");
});

withBoth(test, "`use` waits for a promise, and gives its mistake to the frame", async (t, create) => {
	const e = setup(t, create),
		good = later(),
		bad = later(),
		Frame = frameOf(e.R),
		Word = ({ of }) => e.h("i", null, e.R.use(of));
	e.root.render(
		e.h(Frame, null, e.h(e.R.Suspense, { fallback: "wait" }, e.h(Word, { of: good.promise })), e.h(Frame, null, e.h(e.R.Suspense, { fallback: " wait" }, e.h(Word, { of: bad.promise })))),
	);
	assert.equal(e.box.textContent, "wait wait");
	await e.settle(() => good.give("here"));
	await e.settle(() => bad.fail(new Error("made up")));
	assert.equal(e.box.textContent, "hereframe: made up");
	assert.deepEqual(e.failed, []);
});

withBoth(test, "an action keeps what it returns, says that it is at work, and takes one press after the other", async (t, create) => {
	const e = setup(t, create),
		waits = [];
	let press;
	const Form = () => {
		const [sum, add, busy] = e.R.useActionState((before, more) => new Promise(done => waits.push(() => done(before + more))), 1);
		press = more => e.R.startTransition(() => add(more));
		return `${sum} ${busy}`;
	};
	e.root.render(e.h(Form));
	assert.equal(e.box.textContent, "1 false");
	await e.settle(() => press(2));
	await e.settle(() => press(10));
	assert.equal(waits.length, 1, "The second waits for the first");
	assert.match(e.box.textContent, /true$/);
	await e.settle(() => waits[0]());
	assert.equal(waits.length, 2);
	await e.settle(() => waits[1]());
	assert.equal(e.box.textContent, "13 false");
});

withBoth(test, "an action that answers at once, and one that fails", async (t, create) => {
	const e = setup(t, create),
		Frame = frameOf(e.R);
	let press;
	const Form = () => {
		const [sum, add, busy] = e.R.useActionState((before, more) => {
			if (more < 0) throw new Error("less");
			return before + more;
		}, 1);
		press = more => e.R.startTransition(() => add(more));
		return `${sum} ${busy}`;
	};
	e.root.render(e.h(Frame, null, e.h(Form)));
	await e.settle(() => press(2));
	assert.equal(e.box.textContent, "3 false");
	await e.settle(() => press(-1));
	assert.equal(e.box.textContent, "frame: less");
	assert.deepEqual(e.failed, []);
});

withBoth(test, "a hoped-for value shows at once and goes when its work is done", async (t, create) => {
	const e = setup(t, create),
		work = later();
	let send;
	const Page = () => {
		const [names, set] = e.R.useState("a"),
			[shown, hope] = e.R.useOptimistic(names, (now, more) => now + more),
			[busy, start] = e.R.useTransition();
		send = done => start(async () => {
			hope("?");
			await work.promise;
			if (done) set("ab");
		});
		return `${shown} ${busy}`;
	};
	e.root.render(e.h(Page));
	await e.settle(() => send(true));
	assert.equal(e.box.textContent, "a? true");
	await e.settle(() => work.give());
	assert.equal(e.box.textContent, "ab false");
});

withBoth(test, "a part that comes later and brings nothing is a mistake, not an endless wait", async (t, create) => {
	const e = setup(t, create),
		Frame = frameOf(e.R),
		Empty = e.R.lazy(() => Promise.resolve({ default: undefined }));
	let drawn = 0;
	const Count = () => {
		if (++drawn > 50) throw new Error("drawn again and again");
		return "x";
	};
	e.root.render(e.h(Frame, null, e.h(e.R.Suspense, { fallback: "wait" }, e.h(Count), e.h(Empty))));
	await e.settle(() => {});
	await e.settle(() => {});
	assert.match(e.box.textContent, /^frame: /);
	assert.ok(drawn < 20, String(drawn));
});

withBoth(test, "`memo` and `lazy` around a class know its standard values", async (t, create) => {
	const e = setup(t, create),
		file = later();
	class Named extends e.R.Component {
		static defaultProps = { name: "spare " };
		render() {
			return this.props.name;
		}
	}
	const Kept = e.R.memo(Named),
		Late = e.R.lazy(() => file.promise);
	e.root.render([e.h(Kept, { key: 1 }), e.h(e.R.Suspense, { key: 2 }, e.h(Late))]);
	await e.settle(() => file.give({ default: Named }));
	assert.equal(e.box.textContent, "spare spare ");
});

test("a setter that a plugin forgot to let go does not hold the closed page", async t => {
	require("node:v8").setFlagsFromString("--expose_gc");
	const collect = require("node:vm").runInNewContext("gc"),
		e = setup(t, RENDERERS["Framey's renderer"]);
	let forgotten, page;
	const note = node => {
		if (node) page = new WeakRef(node);
	};
	const Row = () => {
		const [n, set] = e.R.useState(0);
		forgotten = set;
		return e.h("i", null, n);
	};
	e.root.render(e.h("main", null, e.h("p", { ref: note }, "a long page"), e.h(Row)));
	assert.equal(page.deref().textContent, "a long page");
	e.act(() => e.root.unmount());
	for (let i = 0; i < 20 && page.deref(); i++) {
		await new Promise(done => setImmediate(done));
		collect();
	}
	assert.ok(!page.deref(), "The page is still in memory");
	assert.equal(typeof forgotten, "function");
});

withBoth(test, "changes that may wait are made", async (t, create) => {
	const e = setup(t, create),
		{ R } = e;
	let press;
	function Page() {
		const [n, set] = R.useState(0),
			[busy, start] = R.useTransition(),
			slow = R.useDeferredValue(n);
		R.useInsertionEffect(() => {}, []);
		press = () => start(() => set(value => value + 1));
		return e.h(R.StrictMode, null, e.h("i", null, `${n} ${slow} ${busy}`));
	}
	e.root.render(e.h(Page));
	await e.settle(() => press());
	assert.equal(e.box.textContent, "1 1 false");
	let ran = 0;
	e.act(() => R.startTransition(() => void ran++));
	assert.equal(ran, 1);
});

test("a part that waits for something new at each drawing does not hold up the page", async t => {
	const e = setup(t, RENDERERS["Framey's renderer"]);
	let drawn = 0;
	const Restless = () => {
		drawn++;
		return e.h("i", null, e.R.use(Promise.resolve(drawn)));
	};
	e.root.render(e.h(e.R.Suspense, { fallback: "wait" }, e.h(Restless)));
	// Without a pause between the drawings this line is never reached.
	await new Promise(done => setTimeout(done, 0));
	assert.ok(drawn >= 20, String(drawn));
	assert.equal(e.box.textContent, "wait");
	e.root.unmount();
});
