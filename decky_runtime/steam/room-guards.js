/* Stands between one plugin and Steam's drawing library, so that a failing part of the plugin vanishes alone, and
 * everything the plugin gave away can be cut in one step.
 *
 * lend(fn, kind, pass) -> a function of Framey's that calls the plugin's. After cut() it does nothing and holds
 *              nothing. pass.in(x): what the plugin gets to see of a thing that Steam calls it with; pass.out(x): what
 *              Steam gets of its answer.
 * library() -> the plugin's own React, page part and JSX: every part and handler it makes goes through here.
 * cut()     -> empties all of them. Nothing of the plugin is called any more, whoever still holds it.
 * unmount() -> takes down what the plugin drew itself; its effects may tidy up.
 * forget()  -> for a plugin that froze: from now on none of its code runs, not even to tidy up. The page is halted then,
 *              so what it drew is still there,
 * bury()    -> and is taken down here, once the page goes on. */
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
	const { React, JSX, page, drawing } = parts;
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

	/* An effect that fails is caught by the guard around its part. What it does at the end is not: by then the guard
	 * is going too, and React would hand the error to Steam. */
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
	function effect(fn) {
		if (typeof fn !== "function") return fn;
		if (!effects.has(fn)) effects.set(fn, (...args) => (dead ? undefined : tidying(fn(...args))));
		return effects.get(fn);
	}
	/* What a plugin's part listens to may be Steam's, and may keep the ear after the end. */
	const listeners = new WeakMap();
	function listening(listen) {
		if (typeof listen !== "function") return listen;
		const start = effect(listen);
		if (!listeners.has(listen)) listeners.set(listen, heard => start(() => (over ? undefined : heard())));
		return listeners.get(listen);
	}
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
	class Guard extends React.Component {
		state = { off: false };
		static getDerivedStateFromError() {
			return { off: true };
		}
		componentDidCatch(error) {
			failed("part", error);
		}
		render() {
			return this.state.off ? null : React.createElement(Waiting, { fallback: null }, this.props.children);
		}
	}
	const guard = inside => React.createElement(Guard, null, inside);
	/* React would ask an async part again and again: each time it makes a new promise. */
	const isAsync = type => Object.prototype.toString.call(type) === "[object AsyncFunction]";
	const Never = () => {
		throw new TypeError("A part of a page cannot be async");
	};
	const owner = {
		failed,
		tidying,
		draw: (type, props) => guard(React.createElement(isAsync(type) ? Never : type, props)),
	};

	/* memo, forwardRef and lazy parts are objects. Those the plugin made are known by what they hold. */
	const made = new WeakSet();
	const theirs = type =>
		typeof type === "function" ? isOwn(type) : type !== null && typeof type === "object" && made.has(type);
	/* The same wrapped part each time: a new one would make React start the plugin's part from nothing. */
	function part(type) {
		if (!theirs(type)) return type;
		if (guarded.has(type)) return guarded.get(type);
		if (typeof type === "function") tidyClass(type);
		const cell = cellOf(type);
		const mine = frameyLentPart(cell);
		mine.displayName = type.displayName || type.name || "Part";
		guarded.set(type, mine);
		return mine;
	}
	/* What Steam's parts, or the browser's, would call: handlers, drawing functions, refs. The plugin's own parts
	 * get its functions as they are. */
	const CALLED = /^(on|render)[A-Z]|^(ref|children)$/;
	function handlers(type, props) {
		if (!props || theirs(type)) return props;
		let out = props;
		for (const name of Object.keys(props))
			if (typeof props[name] === "function" && CALLED.test(name) && isOwn(props[name])) {
				if (out === props) out = { ...props };
				out[name] = lend(props[name], name === "ref" ? "ref" : "handler");
			}
		return out;
	}
	const noting =
		wrap =>
		(...args) => {
			const type = wrap(...args);
			made.add(type);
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
		const quiet = error => failed("part", error);
		const root = drawing.createRoot(box, {
			onCaughtError() {},
			onRecoverableError() {},
			...options,
			onUncaughtError: quiet,
		});
		const own = {
			render: what => (over ? undefined : root.render(guard(what))),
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
			over ? null : make(...args);
	const element = making((type, props, ...inside) =>
		React.createElement(
			part(type),
			handlers(type, props),
			...inside.map(one => (theirs(type) ? one : lend(one, "handler"))),
		),
	);
	const library = () => ({
		react: withNotes({
			...React,
			createElement: element,
			cloneElement: making((it, props, ...inside) => React.cloneElement(it, handlers(it?.type, props), ...inside)),
			memo: noting(React.memo),
			forwardRef: noting(React.forwardRef),
			lazy: noting(React.lazy),
			useEffect: (fn, ...rest) => React.useEffect(effect(fn), ...rest),
			useLayoutEffect: (fn, ...rest) => React.useLayoutEffect(effect(fn), ...rest),
			useInsertionEffect: (fn, ...rest) => React.useInsertionEffect(effect(fn), ...rest),
			useSyncExternalStore: (listen, ...rest) => React.useSyncExternalStore(listening(listen), ...rest),
			useImperativeHandle: (ref, ...rest) => React.useImperativeHandle(lend(ref, "ref"), ...rest),
		}),
		page: withNotes({ ...page, createRoot }),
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
