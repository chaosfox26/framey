/* Stands between one plugin and Steam's drawing library, so that a failing part of the plugin vanishes alone, and
 * everything the plugin gave away can be cut in one step.
 *
 * lend(fn, kind, pass) -> a function of Framey's that calls the plugin's. After cut() it does nothing and holds
 *              nothing. pass.in(x): what the plugin gets to see of a thing that Steam calls it with; pass.out(x): what
 *              Steam gets of its answer.
 * library() -> the plugin's own React, page part and JSX: every part and handler it makes goes through here.
 * cut()     -> empties all of them. Nothing of the plugin is called any more, whoever still holds it.
 * failed(kind, error, onPage) is told of each mistake. onPage: it was in a drawing of the plugin's own, such as its panel
 * unmount() -> takes down what the plugin drew itself; its effects may tidy up.
 * forget()  -> for a plugin that froze: from now on none of its code runs, not even to tidy up. The page is halted then,
 *              so what it drew is still there,
 * bury()    -> and is taken down here, once the page goes on. */
/* Inside Steam's page React may not see any of it fail: mistakes.js says why, quiet-parts.js draws the parts there. In a
 * root of its own, such as its panel, React is told to be quiet, and the parts are drawn as they are.
 * library().known(things) -> marks Framey's own controls among these. They are kept from failing in Steam's page too. */
/* These two are made out here on purpose. Steam may keep them for ever, and out here they hold only their cell,
 * which cut() empties. Made inside, each would keep everything of the closed room's guards in memory. */
const frameyLentFunction = (cell, kind) =>
	function (...args) {
		if (!cell.held) return undefined;
		const { failed, tidying } = cell.owner;
		try {
			const { pass } = cell;
			if (pass) return pass.out(cell.held.apply(this, args.map(pass.in)));
			const back = cell.held.apply(this, args);
			return kind === "ref" ? tidying(back) : back;
		} catch (error) {
			failed(kind, error);
			return undefined;
		}
	};
const frameyNothing = () => {};
const frameyLentPart = cell => props => (cell.held ? cell.owner.draw(cell.held, props) : null);

const createFrameyGuards = function ({ parts, isOwn, failed, absent }) {
	const { React, JSX, page, drawing, mistakes } = parts;
	const { Near, OURS, instead } = mistakes;
	const quiet = createFrameyQuietParts({ React, mistakes, failed });
	/* Weakly, because a plugin may make new functions each time a page is drawn. What Steam has let go of may go. */
	let cells = [],
		sweepAt = 256,
		over = false,
		dead = false;
	const lent = new WeakMap(),
		guarded = new WeakMap(),
		roots = new Set(),
		buried = [];
	const cellOf = (held, pass = null) => {
		const cell = { held, owner, pass };
		if (cells.length >= sweepAt) {
			cells = cells.filter(ref => ref.deref());
			sweepAt = Math.max(256, cells.length * 2);
		}
		cells.push(new WeakRef(cell));
		return cell;
	};

	function lend(fn, kind = "call", pass) {
		if (typeof fn !== "function") return fn;
		if (over) return frameyNothing;
		if (!isOwn(fn)) return fn;
		if (!pass && lent.has(fn)) return lent.get(fn);
		const given = frameyLentFunction(cellOf(fn, pass), kind);
		if (!pass) lent.set(fn, given);
		return given;
	}

	/* What an effect does at its end is not caught by the guard around its part: by then the guard is going too. */
	const tidying = end =>
		typeof end !== "function"
			? end
			: () => {
					if (dead) return;
					try {
						end();
					} catch (error) {
						failed("goodbye", error);
					}
				};
	const effects = new WeakMap();
	const start = (fn, args) => (dead ? undefined : tidying(fn(...args)));
	/* In Steam's page the guard is told. `near` is that guard while a part is being drawn there. */
	const telling =
		(work, near) =>
		(...args) => {
			try {
				return work(...args);
			} catch (error) {
				near.broken(error);
				return undefined;
			}
		};
	function effect(fn) {
		if (typeof fn !== "function") return fn;
		const near = quiet.near();
		if (near) return telling((...args) => start(fn, args), near);
		if (!effects.has(fn)) effects.set(fn, (...args) => start(fn, args));
		return effects.get(fn);
	}
	/* What a plugin's part listens to may be Steam's, and may keep the ear after the end. */
	const listeners = new WeakMap(); // who is told, or the room -> the plugin's function -> ours
	function listening(listen) {
		if (typeof listen !== "function") return listen;
		const at = quiet.near() ?? listeners;
		if (!listeners.has(at)) listeners.set(at, new WeakMap());
		const known = listeners.get(at);
		if (!known.has(listen)) {
			const begin = effect(listen);
			known.set(listen, heard => begin(() => (over ? undefined : heard())));
		}
		return known.get(listen);
	}
	const handle = make => (typeof make === "function" && quiet.near() ? telling(make, quiet.near()) : make);
	/* React reports what fails in here to the page by itself, also when it comes later. */
	const later = {
		in: it => it,
		out: it => (typeof it?.then === "function" ? it.then(undefined, error => failed("handler", error)) : it),
	};
	function tidyClass(type) {
		const own = type.prototype,
			end = own?.isReactComponent && own.componentWillUnmount;
		if (typeof end === "function")
			own.componentWillUnmount = function () {
				tidying(() => end.call(this))();
			};
	}

	/* A part that waits for something, such as an async one, would hold up the drawing of Steam's whole page. */
	const Waiting = React.Suspense ?? React.Fragment;
	/* Draws <type props>, or its children in a root of ours. `plain`: a control of Framey's. In a root of ours that one
	 * needs no guard, and its error goes on to the plugin's part that uses it. */
	class Guard extends React.Component {
		static contextType = Near;
		state = { off: false };
		told = false;
		there = false;
		hooks = 0; // These two are quiet-parts.js's.
		rounds = 0;
		static getDerivedStateFromError(error) {
			return { off: true, error };
		}
		componentDidCatch(error) {
			failed("part", error, this.context === OURS);
		}
		/* From mistakes.js, maybe in the middle of a drawing. */
		broken(error) {
			this.told ||= { error };
			queueMicrotask(() => this.end());
		}
		end() {
			if (this.there && this.told && !this.state.off) this.setState({ off: true });
		}
		componentDidMount() {
			this.there = true;
			this.end();
		}
		componentDidUpdate(_, before) {
			if (this.told && this.state.off && !before.off) failed("part", this.told.error);
		}
		componentWillUnmount() {
			this.there = false;
		}
		render() {
			const { type, props, plain, children } = this.props,
				ours = this.context === OURS;
			if (this.state.off) {
				if (ours && plain) throw this.state.error;
				return null;
			}
			if (ours && plain) return React.createElement(type, props);
			const bad = type && mistakes.wrong(type, props);
			let inside = children;
			if (bad) inside = instead(bad);
			else if (type) inside = React.createElement(ours ? type : quiet.part(type, opened), props);
			const waiting = React.createElement(Waiting, { fallback: null }, inside);
			return ours ? waiting : React.createElement(Near.Provider, { value: this }, waiting);
		}
	}
	/* React would ask an async part again and again: each time it makes a new promise. */
	const isAsync = type => Object.prototype.toString.call(type) === "[object AsyncFunction]";
	const Never = () => {
		throw new TypeError("A part of a page cannot be async");
	};
	const owner = {
		failed,
		tidying,
		draw: (type, props) =>
			React.createElement(Guard, { type: isAsync(type) ? Never : type, props, plain: frameys.has(type) }),
	};

	/* memo, forwardRef and lazy parts are objects. Those the plugin made are known by what they hold. */
	const made = new WeakSet(),
		frameys = new WeakSet(); // Framey's own controls, and what a plugin has made around a part of Steam's
	const opened = type => type === Never || frameys.has(type) || theirs(type);
	const theirs = type =>
		typeof type === "function" ? isOwn(type) : type !== null && typeof type === "object" && made.has(type);
	/* The same wrapped part each time: a new one would make React start the plugin's part from nothing. */
	function part(type) {
		if (!theirs(type) && !frameys.has(type)) return type;
		if (guarded.has(type)) return guarded.get(type);
		if (typeof type === "function" && theirs(type)) tidyClass(type);
		const cell = cellOf(type);
		const mine = frameyLentPart(cell);
		mine.displayName = type.displayName || type.name || "Part";
		guarded.set(type, mine);
		return mine;
	}
	/* What Steam's parts, or the browser's, would call: handlers, drawing functions, refs. The plugin's own parts
	 * get its functions as they are. */
	const CALLED = /^(on|render)[A-Z]|^(ref|children|action|formAction)$/,
		LATER = /ction$/;
	/* The browser finds out only when something is pressed, and tells the page. */
	const noFunction = () => {
		throw new TypeError("A handler has to be a function");
	};
	const drawnBy = { in: it => it, out: mistakes.checked };
	function given(type, name, it) {
		if (typeof it !== "function")
			return it && typeof type === "string" && /^on[A-Z]/.test(name)
				? frameyLentFunction(cellOf(noFunction), "handler")
				: it;
		if (!CALLED.test(name) || !isOwn(it)) return it;
		if (name === "children" && mistakes.kindOf(type) === "consumer") return lend(it, "handler", drawnBy);
		return lend(it, name === "ref" ? "ref" : "handler", LATER.test(name) ? later : undefined);
	}
	function handlers(type, props) {
		if (!props || theirs(type)) return props;
		let out = props;
		for (const name of Object.keys(props)) {
			const it = given(type, name, props[name]);
			if (it === props[name]) continue;
			if (out === props) out = { ...props };
			out[name] = it;
		}
		return out;
	}
	const noting =
		wrap =>
		(inside, ...more) => {
			const type = wrap(inside, ...more);
			(theirs(inside) ? made : frameys).add(type);
			if (wrap === React.lazy) mistakes.loaders.set(type, inside);
			return type;
		};

	/* What Steam does not have stays absent, because plugins ask first. Only the question is noted. */
	const lacking = new Proxy(Object.prototype, {
		get(target, name, self) {
			if (typeof name === "string" && !(name in target)) absent(name);
			return Reflect.get(target, name, self);
		},
	});
	const withNotes = things => Object.assign(Object.create(lacking), things);

	function createRoot(box, options = {}) {
		const quiet = error => failed("part", error, true);
		const root = drawing.createRoot(box, {
			onCaughtError() {},
			onRecoverableError() {},
			...options,
			onUncaughtError: quiet,
		});
		const own = {
			render: what =>
				over
					? undefined
					: root.render(React.createElement(Near.Provider, { value: OURS }, React.createElement(Guard, null, what))),
			unmount() {
				if (roots.delete(own)) root.unmount();
			},
		};
		roots.add(own);
		return own;
	}

	/* A function that the plugin left in Steam may still be called after the end. Then it draws nothing: without its
	 * guard, one error in it would replace Steam's whole page. */
	const making =
		make =>
		(...args) =>
			over ? null : sound(make(...args));
	/* What React would refuse is exchanged for a part that says so when it is drawn, in the place where it stands. */
	function sound(it) {
		const { children } = it.props,
			rows = mistakes.holds(it.type) ? mistakes.listed(children) : children;
		const out = rows === children ? it : React.cloneElement(it, { children: rows });
		const error = mistakes.wrong(out.type, out.props);
		return error ? React.cloneElement(instead(error), { key: it.key }) : out;
	}
	const element = making((type, props, ...inside) =>
		React.createElement(
			part(type),
			handlers(type, props),
			...inside.map(one => (theirs(type) ? one : given(type, "children", one))),
		),
	);
	const library = () => ({
		react: withNotes({
			...React,
			...quiet.hooks,
			createElement: element,
			cloneElement: making((it, props, ...inside) => React.cloneElement(it, handlers(it?.type, props), ...inside)),
			memo: noting(React.memo),
			forwardRef: noting(React.forwardRef),
			lazy: noting(React.lazy),
			useEffect: (fn, ...rest) => quiet.hooks.useEffect(effect(fn), ...rest),
			useLayoutEffect: (fn, ...rest) => quiet.hooks.useLayoutEffect(effect(fn), ...rest),
			useInsertionEffect: (fn, ...rest) => quiet.hooks.useInsertionEffect(effect(fn), ...rest),
			useSyncExternalStore: (listen, ...rest) => quiet.hooks.useSyncExternalStore(listening(listen), ...rest),
			useImperativeHandle: (ref, make, ...rest) =>
				quiet.hooks.useImperativeHandle(lend(ref, "ref"), handle(make), ...rest),
			startTransition: work => React.startTransition(lend(work, "handler", later)),
		}),
		known(things) {
			for (const name of Object.keys(things)) {
				const type = /^[A-Z]/.test(name) && things[name];
				if (typeof type === "function" && !type.prototype?.isReactComponent) frameys.add(type);
			}
			return things;
		},
		page: withNotes({
			...page,
			createRoot,
			...(page.createPortal && {
				createPortal: (what, ...where) => (over ? null : page.createPortal(mistakes.checked(what), ...where)),
			}),
		}),
		jsx: withNotes({
			...JSX,
			jsx: making((type, props, key) => JSX.jsx(part(type), handlers(type, props), key)),
			jsxs: making((type, props, key) => JSX.jsxs(part(type), handlers(type, props), key)),
		}),
	});

	return Object.freeze({
		lend,
		library,
		createRoot,
		cut() {
			over = true;
			for (const ref of cells) {
				const cell = ref.deref();
				if (cell) cell.held = cell.owner = cell.pass = null;
			}
			cells = [];
		},
		unmount() {
			for (const root of [...roots])
				try {
					root.unmount();
				} catch (error) {
					failed("goodbye", error);
				}
		},
		forget() {
			dead = true;
			buried.push(...roots);
		},
		bury() {
			for (const root of buried.splice(0))
				try {
					root.unmount();
				} catch {}
		},
		held: () => cells.filter(ref => ref.deref()?.held).length,
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyGuards };
