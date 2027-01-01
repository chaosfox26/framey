/* Framey's independently authored, synchronous DOM compatibility profile.
 * No React implementation is included. This is an experimental subset, not a
 * general React renderer: no hydration, concurrency, synthetic event
 * propagation, or React internal APIs. What may wait in React runs at once.
 * Only the parts that changed are drawn again; effects run after each synchronous DOM commit.
 */
const createFrameyViewRuntime = function (document, options) {
	"use strict";
	options = options || {};
	const ELEMENT = Symbol.for("react.element");
	const FRAGMENT = Symbol.for("react.fragment");
	const PORTAL = Symbol("framey.portal");
	const TEXT = Symbol("framey.text");
	const EMPTY = Symbol("framey.empty");
	const SUSPENSE = Symbol("framey.suspense");
	// Under these names a part's context holds the error frame around it, and what shows a text while it waits.
	const FRAME = Symbol("framey.error-frame"),
		WAITING = Symbol("framey.waiting");
	const { prop, updateProps, listensTo } = createFrameyViewProps((root, work) => together(root, work));
	const roots = new Map();
	const awaited = new WeakMap(); // The promises that `use` has asked for.
	const idPrefix = Math.random().toString(36).slice(2);
	let current = null,
		underAction = null, // What ends with the action that a plugin is starting just now.
		disposed = false,
		nextId = 0;
	const unsupported = name => {
		throw new Error("Framey view: unsupported capability " + name);
	};
	const isElement = value => !!value && typeof value === "object" && value.$$typeof === ELEMENT;
	function element(type, config, ...children) {
		const props = { ...config };
		for (const [name, spare] of Object.entries(type?.defaultProps || {}))
			if (props[name] === undefined) props[name] = spare;
		const key = props.key == null ? null : String(props.key),
			ref = props.ref == null ? null : props.ref;
		delete props.key;
		delete props.ref;
		if (children.length) props.children = children.length === 1 ? children[0] : children;
		return { $$typeof: ELEMENT, type, key, ref, props };
	}
	function flatten(value, keepEmpty = false, out = []) {
		if (Array.isArray(value)) {
			for (const child of value) flatten(child, keepEmpty, out);
		} else if (value == null || typeof value === "boolean") {
			if (keepEmpty) out.push(null);
		} else out.push(value);
		return out;
	}
	const depsEqual = (a, b) =>
		a !== undefined && b !== undefined && a.length === b.length && a.every((v, i) => Object.is(v, b[i]));
	const readContext = (context, values) => (values.has(context) ? values.get(context) : context._default);
	function hook(kind, init) {
		if (!current) throw new Error("Framey view: hooks require a function component render");
		const index = current.cursor++;
		if (!current.hooks[index]) current.hooks[index] = Object.assign(init(current), { kind });
		if (current.hooks[index].kind !== kind) throw new Error("Framey view: hook order changed");
		return current.hooks[index];
	}
	function useReducer(reducer, initial, init) {
		const state = hook("state", owner => {
			const slot = { value: init ? init(initial) : initial, reducer, owner };
			slot.dispatch = action => {
				if (!owner.mounted || !owner.root.active) return;
				const value = slot.reducer(slot.value, action);
				if (!Object.is(value, slot.value)) {
					slot.value = value;
					redrawSoon(owner);
				}
			};
			return slot;
		});
		state.reducer = reducer;
		return [state.value, state.dispatch];
	}
	/* Work for after the drawing. It is left out when its owner is gone by then. */
	const later = (queue, owner, run) => queue.push({ owner, run });
	function effect(kind, callback, dependencies) {
		const state = hook(kind, () => ({ deps: undefined, cleanup: null }));
		if (!depsEqual(state.deps, dependencies)) {
			state.deps = dependencies && [...dependencies];
			const owner = current;
			later(owner.root[kind === "layout" ? "layouts" : "effects"], owner, () => {
				if (state.cleanup) {
					const clean = state.cleanup;
					state.cleanup = null;
					clean();
				}
				const cleanup = callback();
				state.cleanup = typeof cleanup === "function" ? cleanup : null;
			});
		}
	}
	function setRef(ref, value) {
		if (typeof ref === "function") ref(value);
		else if (ref && typeof ref === "object") ref.current = value;
		else if (ref != null) unsupported("string refs");
	}
	/* A ref that was never given its element, because the drawing broke first, has nothing to clear. */
	function clearRef(inst) {
		const given = inst.refGiven;
		inst.refGiven = false;
		if (given) setRef(inst.ref, null);
	}
	function updateRef(inst, ref, value) {
		if (inst.ref === ref) return;
		clearRef(inst);
		inst.ref = ref;
		if (ref)
			later(inst.root.refs, inst, () => {
				if (inst.ref !== ref) return;
				inst.refGiven = true;
				setRef(ref, value);
			});
	}
	function Component(props, context) {
		this.props = props;
		this.context = context;
		this.state = this.state || {};
	}
	Component.prototype.isReactComponent = {};
	Component.prototype.setState = function (update, callback) {
		const owner = this._frameyOwner;
		if (!owner || !owner.mounted || !owner.root.active) return;
		owner.previousState = owner.previousState || this.state;
		const patch = typeof update === "function" ? update(this.state, this.props) : update;
		if (patch != null) this.state = { ...this.state, ...patch };
		if (callback) owner.callbacks.push(callback);
		redrawSoon(owner);
	};
	Component.prototype.forceUpdate = function (callback) {
		this.setState({}, callback);
	};
	function PureComponent(props, context) {
		Component.call(this, props, context);
	}
	PureComponent.prototype = Object.create(Component.prototype);
	PureComponent.prototype.constructor = PureComponent;
	PureComponent.prototype.isPureReactComponent = true;
	const React = {
		version: "0.1.0-framey-experimental",
		createElement: element,
		cloneElement(value, props, ...children) {
			if (!isElement(value)) throw new Error("Framey view: cloneElement requires an element");
			return element(value.type, { ...value.props, key: value.key, ref: value.ref, ...props }, ...children);
		},
		isValidElement: isElement,
		Fragment: FRAGMENT,
		Children: {
			toArray: value => flatten(value),
			count: value => (value == null ? 0 : flatten(value, true).length),
			map: (value, fn, self) =>
				value == null ? value : flatten(flatten(value, true).map((v, i) => fn.call(self, v, i))),
			forEach: (value, fn, self) => {
				if (value != null) flatten(value, true).forEach((v, i) => fn.call(self, v, i));
			},
			only(value) {
				if (!isElement(value)) throw new Error("Framey view: Children.only requires one element");
				return value;
			},
		},
		Component,
		PureComponent,
		createRef: () => ({ current: null }),
		createContext(defaultValue) {
			const context = { _default: defaultValue };
			context.Provider = { _frameyKind: "provider", context };
			Object.assign(context, { _frameyKind: "provider", context }); // React 19 takes the context itself, too.
			context.Consumer = { _frameyKind: "consumer", context };
			return context;
		},
		useState: initial =>
			useReducer(
				(value, action) => (typeof action === "function" ? action(value) : action),
				initial,
				value => (typeof value === "function" ? value() : value),
			),
		useReducer,
		useRef: initial => hook("ref", () => ({ value: { current: initial } })).value,
		useEffect: (fn, deps) => effect("effect", fn, deps),
		useLayoutEffect: (fn, deps) => effect("layout", fn, deps),
		useMemo(fn, deps) {
			const state = hook("memo", () => ({ deps: undefined }));
			if (!depsEqual(state.deps, deps)) {
				state.value = fn();
				state.deps = deps && [...deps];
			}
			return state.value;
		},
		useCallback: (fn, deps) => React.useMemo(() => fn, deps),
		useContext(context) {
			if (!current) throw new Error("Framey view: useContext requires a component render");
			return readContext(context, current.context);
		},
		/* Reads a context, also inside a condition. A promise is waited for by the Suspense around it. */
		use(what) {
			if (!isPromise(what)) return React.useContext(what);
			let state = awaited.get(what);
			if (!state) awaited.set(what, (state = follow(what)));
			return outcome(state);
		},
		useImperativeHandle(ref, create, deps) {
			effect(
				"layout",
				() => {
					setRef(ref, create());
					return () => setRef(ref, null);
				},
				deps === undefined ? undefined : [...deps, ref],
			);
		},
		useId: () => hook("id", () => ({ value: ":framey-" + idPrefix + "-" + ++nextId + ":" })).value,
		forwardRef: render => ({ _frameyKind: "forward", render }),
		memo: (type, same) => ({ _frameyKind: "memo", type, same: same || alike }),
		useDebugValue() {},
		/* A part that is fetched when it is first drawn. */
		lazy: load => ({ _frameyKind: "lazy", load, state: null }),
		Suspense: SUSPENSE,
		StrictMode: FRAGMENT,
		/* Nothing is drawn beside the page here, so what may wait does not. */
		startTransition: work => void underWay(work),
		useTransition() {
			const [busy, setBusy] = React.useState(0);
			const start = React.useCallback(work => {
				const result = underWay(work);
				if (!isPromise(result)) return;
				setBusy(n => n + 1);
				result.finally(() => setBusy(n => n - 1));
			}, []);
			return [busy > 0, start];
		},
		/* What a plugin hopes for shows until the work it was said in is done. */
		useOptimistic(value, update) {
			const [hopes, setHopes] = React.useState([]);
			const hope = React.useCallback(given => {
				if (!underAction) return; // Outside of any work it would be over at once.
				const one = { given };
				setHopes(all => [...all, one]);
				underAction.push(() => setHopes(all => all.filter(other => other !== one)));
			}, []);
			const join = update || ((now, given) => (typeof given === "function" ? given(now) : given));
			return [hopes.reduce((now, { given }) => join(now, given), value), hope];
		},
		/* Keeps what an action returned last. Each press waits for the one before it. */
		useActionState(action, initial) {
			const [now, setNow] = React.useState({ value: initial }),
				[busy, setBusy] = React.useState(0),
				line = React.useRef({ value: initial, last: null }).current;
			line.action = action;
			const press = React.useCallback(given => {
				const turn = () => (line.failed ? line.value : underWay(() => line.action(line.value, given)));
				const take = value => setNow({ value: (line.value = value) });
				const fail = error => setNow({ failed: (line.failed = true), error });
				let result;
				try {
					result = line.last ? line.last.then(turn) : turn();
				} catch (error) {
					return fail(error);
				}
				if (!isPromise(result)) return take(result);
				setBusy(n => n + 1);
				const mine = (line.last = result.then(take, fail).then(() => {
					if (line.last === mine) line.last = null;
					setBusy(n => n - 1);
				}));
			}, []);
			if (now.failed) throw now.error;
			return [now.value, press, busy > 0];
		},
		useDeferredValue: value => value,
		useInsertionEffect: (fn, deps) => effect("layout", fn, deps),
		useSyncExternalStore(subscribe, getSnapshot) {
			// This DOM-only profile reads the current client snapshot. There is no
			// server rendering or hydration path requiring a server snapshot.
			const snapshot = getSnapshot();
			const state = hook("external-store", owner => ({ owner }));
			state.value = snapshot;
			state.getSnapshot = getSnapshot;
			const check = () => {
				if (!state.owner.mounted || !state.owner.root.active) return;
				let changed;
				try {
					changed = !Object.is(state.value, state.getSnapshot());
				} catch {
					changed = true;
				} // Surface getter failures through rendering and its cleanup.
				if (changed) redrawSoon(state.owner);
			};
			// Check each commit, including commits that replace only the getter.
			effect("layout", () => {
				check();
			});
			effect(
				"layout",
				() => {
					let active = true;
					const unsubscribe = subscribe(() => {
						if (active) check();
					});
					check(); // A store may change between rendering and subscribing.
					return () => {
						active = false;
						unsubscribe();
					};
				},
				[subscribe],
			);
			return snapshot;
		},
	};
	function nodes(inst) {
		if (!inst.mounted || inst.type === PORTAL) return [];
		if (inst.dom) return [inst.dom];
		return (inst.instead || inst.children).flatMap(nodes);
	}
	function place(parent, children) {
		let cursor = parent.firstChild;
		for (const node of children.flatMap(nodes)) {
			if (node === cursor) cursor = cursor.nextSibling;
			else parent.insertBefore(node, cursor);
		}
	}
	function unmount(inst) {
		if (!inst.mounted) return;
		inst.mounted = false;
		inst.root.owned.delete(inst);
		const errors = [];
		const attempt = fn => {
			try {
				fn();
			} catch (error) {
				errors.push(error);
			}
		};
		attempt(() => clearRef(inst));
		/* Beside a part that broke at once there are parts that never began. They are ended only with the whole page. */
		const began = inst.born <= inst.root.begun || !inst.root.active;
		if (began && inst.instance?.componentWillUnmount) attempt(() => inst.instance.componentWillUnmount());
		for (const state of inst.hooks)
			if (state.cleanup)
				attempt(() => {
					const fn = state.cleanup;
					state.cleanup = null;
					fn();
				});
		for (const child of [...inst.children, ...(inst.instead || [])]) attempt(() => unmount(child));
		if (inst.dom) {
			for (const { event, fn, capture } of Object.values(inst.listeners))
				inst.dom.removeEventListener(event, fn, capture);
			inst.dom.remove();
		}
		// A plugin may keep a setter of this part for ever. It holds this part then, and not the whole page.
		Object.assign(inst, { up: null, children: [], instead: null, value: null, props: {}, context: null });
		if (errors.length) throw errors[0];
	}
	function describe(value) {
		if (value == null) return { type: EMPTY, key: null, props: {}, ref: null };
		if (typeof value === "string" || typeof value === "number" || typeof value === "bigint")
			return { type: TEXT, key: null, props: { value: String(value) }, ref: null };
		if (isElement(value)) return value;
		throw new Error("Framey view: unsupported render value or element type");
	}
	/* `up` is the part these stand in, or null for the page itself. */
	function children(up, oldChildren, values, context, svg, root) {
		// Empty positions participate in unkeyed identity without producing DOM.
		const next = flatten(values, true).map(describe),
			used = new Set(),
			result = [];
		const free = candidate => candidate?.mounted && !used.has(candidate);
		for (let index = 0; index < next.length; index++) {
			const value = next[index];
			const old =
				value.key !== null
					? oldChildren.find(
							candidate => free(candidate) && candidate.key === value.key && candidate.type === value.type,
						)
					: free(oldChildren[index]) && oldChildren[index].key === null && oldChildren[index].type === value.type
						? oldChildren[index]
						: null;
			if (old) used.add(old);
			result.push(patch(up, old, value, context, svg, root));
		}
		for (const old of oldChildren) if (!used.has(old)) unmount(old);
		return result;
	}
	/* Ends parts without a word: something else has already gone wrong with them. */
	const abandon = parts => {
		for (const part of parts)
			try {
				unmount(part);
			} catch {
				/* The first mistake is the one that counts. */
			}
	};
	/* Chart libraries work out everything they draw here, so it comes before each drawing. */
	const derive = ({ type, instance }) => {
		const derived = type.getDerivedStateFromProps?.(instance.props, instance.state);
		if (derived != null) instance.state = { ...instance.state, ...derived };
	};
	/* Draws a class that catches the mistakes of what stands inside it. Its own mistakes go to the frame around it. */
	function drawInFrame(inst, svg) {
		const { instance: object, type, root } = inst,
			inside = new Map(inst.context).set(FRAME, inst),
			draw = output => (inst.children = children(inst, inst.children, output, inside, svg, root));
		let { broken } = inst;
		inst.broken = null;
		if (!broken) {
			const output = object.render(),
				before = root.born;
			try {
				draw(output);
				return;
			} catch (error) {
				if (isPromise(error)) throw error; // No mistake: something inside waits.
				broken = { error };
				abandonSince(root, before);
			}
		}
		abandon(inst.children);
		inst.children = [];
		later(root.layouts, inst, () => {
			options.onCaughtError?.(broken.error);
			object.componentDidCatch?.(broken.error, { componentStack: "" });
		});
		if (!type.getDerivedStateFromError) return;
		object.state = { ...object.state, ...type.getDerivedStateFromError(broken.error) };
		derive(inst);
		draw(object.render());
	}
	const abandonSince = (root, before) => abandon([...root.owned].filter(part => part.born > before));
	const isPromise = value => !!value && typeof value === "object" && typeof value.then === "function";
	/* Runs what a plugin calls an action. What was hoped for in it goes when it is done, also after a mistake. */
	function underWay(run) {
		const before = underAction,
			ends = (underAction = []),
			end = () => ends.forEach(over => over());
		let result;
		try {
			result = run();
		} finally {
			underAction = before;
			if (!isPromise(result)) end();
		}
		return isPromise(result) ? Promise.resolve(result).finally(end) : result;
	}
	/* What becomes of a promise. */
	function follow(promise) {
		const state = { promise };
		promise.then(
			value => Object.assign(state, { done: true, value }),
			error => Object.assign(state, { done: true, failed: true, value: error }),
		);
		return state;
	}
	/* While it is on its way the promise itself is thrown, and Suspense catches that. */
	function outcome({ promise, done, failed, value }) {
		if (!done) throw promise;
		if (failed) throw value;
		return value;
	}
	/* The part a `lazy` stands for. A file that brings none is a mistake: waiting for it would never end. */
	function fetched(type) {
		type.state ??= follow(
			Promise.resolve(type.load()).then(module => {
				const part = module?.default ?? module;
				if (!part) throw new Error("Framey view: a part that comes later brought nothing");
				return part;
			}),
		);
		return outcome(type.state);
	}
	/* Draws what stands in a Suspense, or its text while something in there waits. What was there before keeps its
	 * state and is only taken out of the page for that time. */
	function drawOrWait(inst, svg) {
		const { root, props } = inst,
			before = root.born,
			inside = new Map(inst.context).set(WAITING, inst);
		try {
			inst.children = children(inst, inst.children, props.children, inside, svg, root);
			abandon(inst.instead || []);
			inst.instead = null;
			inst.waits = 0;
		} catch (promise) {
			if (!isPromise(promise)) throw promise;
			abandonSince(root, before);
			for (const node of inst.children.flatMap(nodes)) node.remove();
			inst.instead = children(inst, inst.instead || [], props.fallback, inst.context, svg, root);
			if (inst.waitsFor === promise) return;
			inst.waitsFor = promise;
			const again = () => {
				if (inst.waitsFor !== promise || !inst.mounted || !root.active) return;
				inst.waitsFor = null;
				redrawSoon(inst);
			};
			// Whoever waits for something new at each drawing would never let the page breathe again.
			const soon = ++inst.waits < 20 ? again : () => setTimeout(again, 50);
			promise.then(soon, soon);
		}
	}
	/* Does the work that waited for the drawing. The frame around a part that fails draws again without it. */
	function finish(root) {
		root.begun = root.born;
		for (const queue of [root.refs, root.layouts, root.effects])
			for (const { owner, run } of queue) {
				if (!owner.mounted) continue;
				try {
					run();
				} catch (error) {
					const frame = owner.context?.get(FRAME);
					if (!frame?.mounted) throw error;
					frame.broken ??= { error };
					root.changed.add(frame);
					root.pending = true;
				}
			}
	}
	/* What `memo` compares: the same names with the same values. */
	const alike = (one, two) => {
		const names = Object.keys(one);
		return (
			names.length === Object.keys(two).length && names.every(name => name in two && Object.is(one[name], two[name]))
		);
	};
	function patch(up, old, value, context, svg, root) {
		const inst = old || {
			type: value.type,
			key: value.key,
			props: {},
			children: [],
			hooks: [],
			ref: null,
			refGiven: false,
			listeners: {},
			root,
			mounted: true,
			callbacks: [],
			born: old ? 0 : ++root.born,
			broken: null,
			waits: 0,
			up,
			depth: up ? up.depth + 1 : 0,
		};
		if (!old) root.owned.add(inst);
		const previousProps = inst.props;
		// A part inside it that did change is drawn by itself.
		const unchanged = old && value.type?._frameyKind === "memo" && !root.changed.has(inst) && inst.context === context;
		if (unchanged && inst.value.ref === value.ref && value.type.same(previousProps, value.props)) return inst;
		root.changed.delete(inst);
		inst.value = value;
		inst.props = value.props;
		inst.context = context;
		const type = inst.type,
			props = inst.props;
		if (type === EMPTY) return inst;
		if (type === TEXT) {
			if (!inst.dom) inst.dom = document.createTextNode(props.value);
			else if (inst.dom.data !== props.value) inst.dom.data = props.value;
		} else if (typeof type === "string") {
			inst.svg = svg || type === "svg";
			if (!inst.dom)
				inst.dom = inst.svg
					? document.createElementNS("http://www.w3.org/2000/svg", type)
					: document.createElement(type);
			updateProps(inst, previousProps, props);
			if (props.dangerouslySetInnerHTML && props.children != null)
				throw new Error("Framey view: cannot combine innerHTML and children");
			inst.children = children(
				inst,
				inst.children,
				props.dangerouslySetInnerHTML ? [] : props.children,
				context,
				inst.svg && type !== "foreignObject",
				root,
			);
			place(inst.dom, inst.children);
			// Select values apply after option nodes exist.
			if (type === "select" && props.value != null) prop(inst, "value", props.value, previousProps.value);
			updateRef(inst, value.ref, inst.dom);
			if (type === "select" && !old && props.value == null && props.defaultValue != null)
				inst.dom.value = props.defaultValue;
		} else if (type === FRAGMENT) {
			inst.children = children(inst, inst.children, props.children, context, svg, root);
		} else if (type === SUSPENSE) {
			drawOrWait(inst, svg);
		} else if (type === PORTAL) {
			if (old && previousProps.container !== props.container) {
				inst.children.forEach(unmount);
				inst.children = [];
			}
			inst.children = children(inst, inst.children, props.children, context, false, root);
			place(props.container, inst.children);
		} else if (type && type._frameyKind === "provider") {
			const values = new Map(context);
			values.set(type.context, props.value);
			inst.children = children(inst, inst.children, props.children, values, svg, root);
		} else if (type && type._frameyKind === "consumer") {
			if (typeof props.children !== "function") throw new Error("Framey view: Consumer requires a render function");
			inst.children = children(
				inst,
				inst.children,
				props.children(readContext(type.context, context)),
				context,
				svg,
				root,
			);
		} else if (typeof type === "function" && type.prototype && type.prototype.isReactComponent) {
			const initial = !inst.instance;
			if (initial) {
				inst.instance = new type(props, type.contextType ? readContext(type.contextType, context) : undefined);
				inst.instance._frameyOwner = inst;
			}
			const object = inst.instance,
				previousState = inst.previousState || object.state;
			inst.previousState = null;
			object.props = props;
			if (type.contextType) object.context = readContext(type.contextType, context);
			derive(inst);
			let noted; // What the class wants to remember of the page as it still is. React asks after `render`, we before.
			if (!initial && object.getSnapshotBeforeUpdate)
				noted = object.getSnapshotBeforeUpdate(previousProps, previousState);
			if (type.getDerivedStateFromError || object.componentDidCatch) drawInFrame(inst, svg);
			else inst.children = children(inst, inst.children, object.render(), context, svg, root);
			updateRef(inst, value.ref, object);
			if (initial && object.componentDidMount) later(root.layouts, inst, () => object.componentDidMount());
			if (!initial && object.componentDidUpdate)
				later(root.layouts, inst, () => object.componentDidUpdate(previousProps, previousState, noted));
			for (const fn of inst.callbacks.splice(0)) later(root.layouts, inst, () => fn.call(object));
		} else {
			let render = type,
				forwarded = false;
			// Around another part, of whatever kind: that one is drawn as a part of its own.
			const inner = type?._frameyKind === "lazy" ? fetched(type) : type?._frameyKind === "memo" ? type.type : null;
			if (inner) {
				const itself = element(inner, { ...props, ref: value.ref });
				inst.children = children(inst, inst.children, itself, context, svg, root);
				return inst;
			}
			if (render && render._frameyKind === "forward") {
				render = render.render;
				forwarded = true;
			}
			if (typeof render !== "function") unsupported("element type " + String(type));
			const previous = current;
			inst.cursor = 0;
			current = inst;
			let output;
			try {
				output = render(props, forwarded ? value.ref : undefined);
			} finally {
				current = previous;
			}
			if (inst.cursor !== inst.hooks.length) throw new Error("Framey view: hook order changed");
			inst.children = children(inst, inst.children, output, context, svg, root);
		}
		return inst;
	}
	const redrawSoon = inst => {
		inst.root.changed.add(inst);
		schedule(inst.root);
	};
	/* The part of the page an instance is drawn into: { up, dom, svg, children }. */
	function around(inst) {
		let { up } = inst;
		while (up && !up.dom && up.type !== PORTAL) up = up.up;
		if (!up) return { dom: inst.root.container, svg: false, children: inst.root.children };
		if (!up.dom) return { dom: up.props.container, svg: false, children: up.children };
		return { up, dom: up.dom, svg: up.svg && up.type !== "foreignObject", children: up.children };
	}
	/* Draws one part again where it stands. What it cannot draw or has to wait for is for the parts around it. */
	function redraw(inst) {
		const { root } = inst,
			before = root.born,
			{ up, dom, svg, children: beside } = around(inst);
		try {
			patch(inst.up, inst, inst.value, inst.context, svg, root);
		} catch (error) {
			abandonSince(root, before);
			const waits = isPromise(error),
				outer = inst.context?.get(waits ? WAITING : FRAME);
			if (!outer?.mounted) throw error;
			if (!waits) outer.broken ??= { error };
			root.changed.add(outer);
			return redraw(outer);
		}
		place(dom, beside);
		// Select values apply after option nodes exist.
		if (up?.type === "select" && up.props.value != null) prop(up, "value", up.props.value, up.props.value);
	}
	/* A page may wait as a whole, too. It is empty then, as with React. */
	const page = value => element(SUSPENSE, { children: value, fallback: null });
	/* What a plugin changes while it answers one event is drawn once, after it. Until then the page is as it was. */
	function together(root, work) {
		root.held++;
		try {
			return work();
		} finally {
			root.held--;
			if (root.pending) schedule(root);
		}
	}
	function schedule(root) {
		if (!root.active) return;
		root.pending = true;
		if (root.rendering || root.held) return;
		root.rendering = true;
		let rounds = 0;
		try {
			while (root.pending) {
				if (++rounds > 100) throw new Error("Framey view: excessive synchronous updates");
				root.pending = false;
				root.refs = [];
				root.layouts = [];
				root.effects = [];
				const focused = document.activeElement;
				const selection =
					focused && typeof focused.selectionStart === "number"
						? [focused.selectionStart, focused.selectionEnd, focused.selectionDirection]
						: null;
				if (root.whole) {
					root.whole = false;
					root.children = children(null, root.children, page(root.value), new Map(), false, root);
					place(root.container, root.children);
				}
				// From the outside inwards: drawing a part draws those in it, too.
				for (const inst of [...root.changed].sort((one, two) => one.depth - two.depth))
					if (root.changed.delete(inst) && inst.mounted) redraw(inst);
				if (
					focused &&
					focused.isConnected &&
					document.activeElement !== focused &&
					typeof focused.focus === "function"
				) {
					focused.focus({ preventScroll: true });
					if (selection) focused.setSelectionRange(...selection);
				}
				finish(root);
			}
			root.committed = true;
		} catch (error) {
			// Rendering failed: release any already registered ownership rather than
			// leaving live setters or effect resources behind an unusable root.
			try {
				drop(root);
			} catch {
				/* Preserve the originating render error. */
			}
			// Initial mounting still throws to the loader's direct try/catch. A
			// later event-driven update may cross realms, so notify its owner
			// directly after cleanup instead of relying on a window error event.
			const tell = root.onUncaughtError || options.onError;
			if (root.committed && typeof tell === "function") {
				try {
					tell(error);
				} catch {
					throw error;
				} // Preserve the originating error if reporting fails.
			} else throw error;
		} finally {
			root.rendering = false;
		}
	}
	function drop(root) {
		root.active = false;
		roots.delete(root.container);
		const owned = [...root.owned];
		root.children = [];
		const errors = [];
		for (const child of owned) {
			try {
				unmount(child);
			} catch (error) {
				errors.push(error);
			}
		}
		Object.assign(root, { value: null, refs: [], layouts: [], effects: [] }); // For the same reason as in `unmount`.
		if (errors.length) throw errors[0];
	}
	/* As in React 19, a root may bring its own `onUncaughtError`; the others share options.onError. */
	function createRoot(container, { onUncaughtError } = {}) {
		if (disposed) throw new Error("Framey view: runtime disposed");
		if (!container || typeof container.insertBefore !== "function")
			throw new Error("Framey view: invalid root container");
		if (roots.has(container)) throw new Error("Framey view: container already has a root");
		container.textContent = "";
		const root = {
			container,
			children: [],
			owned: new Set(),
			changed: new Set(), // The parts that are to be drawn again.
			whole: false,
			born: 0, // How many parts there have been, and how many of them were there when a drawing was done.
			begun: 0,
			active: true,
			rendering: false,
			held: 0,
			pending: false,
			onUncaughtError,
		};
		roots.set(container, root);
		return {
			render(value) {
				if (disposed || !root.active) throw new Error("Framey view: root disposed or unmounted");
				root.value = value;
				root.whole = true;
				schedule(root);
			},
			unmount() {
				if (root.active) drop(root);
			},
		};
	}
	const ReactDOM = {
		createRoot,
		render(value, container, callback) {
			if (!roots.has(container)) {
				const handle = createRoot(container);
				roots.get(container).handle = handle;
			}
			const root = roots.get(container);
			root.value = value;
			root.whole = true;
			schedule(root);
			if (callback) callback();
			const first = root.children[0]?.children[0];
			return (first && first.instance) || null;
		},
		unmountComponentAtNode(container) {
			const root = roots.get(container);
			if (!root) return false;
			drop(root);
			return true;
		},
		createPortal: (children, container, key) => element(PORTAL, { children, container, key }),
		findDOMNode(value) {
			if (value == null || value.nodeType) return value;
			if (value._frameyOwner) return nodes(value._frameyOwner)[0] || null;
			unsupported("findDOMNode target");
		},
		hydrate: () => unsupported("hydration"),
		hydrateRoot: () => unsupported("hydration"),
	};
	const JSX = {
		Fragment: FRAGMENT,
		jsx: (type, props, key) => element(type, { ...props, ...(key === undefined ? {} : { key }) }),
	};
	JSX.jsxs = JSX.jsx;
	JSX.jsxDEV = JSX.jsx;
	return {
		React,
		ReactDOM,
		JSX,
		listensTo,
		dispose() {
			if (disposed) return;
			disposed = true;
			const errors = [];
			for (const root of [...roots.values()]) {
				try {
					drop(root);
				} catch (error) {
					errors.push(error);
				}
			}
			if (errors.length) throw errors[0];
		},
	};
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyViewRuntime };
