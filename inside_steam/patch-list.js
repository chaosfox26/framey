/* Changes functions of Steam for plugins, and undoes that for one plugin at a time, whoever else changed the same one.
 *
 * of(plugin)   -> { after, before, replace, callOriginal, wrapType, tree }: what the plugin uses
 * run(plugin, key, work) -> runs a piece of the plugin. What it changes meanwhile takes the place of what the same
 *                 piece changed the last time, because plugins change a page anew each time it is drawn
 * put(plugin, was, now) -> for an element that a plugin has changed by itself, without these tools. `was`: as it was
 *                 before. When all that is new is within what these tools do, or in `renderFunc`, it stays. Otherwise an
 *                 element comes back that draws the plugin's as one more change of what was there, guarded like every other
 * seen(draw), keep(drawn, strict) -> for what draws a page and what comes out, so that Steam's own parts do not begin
 *                 anew when a plugin comes between them or goes. `strict`: when something in it cannot be drawn, or
 *                 comes only later, a part comes back that says so (mistakes.js)
 * guard(plugin, own) -> own(element, was) makes what is this plugin's in an element safe (room-guards.js). All that a changed
 *                 function draws is shown to every plugin's, on its way to React: see `safe`, the one place for that
 * instead(error) -> what stands in the place of a drawing that a plugin's mistake has spoilt
 * loose(none), stand(object, siteFor), within(site, type) -> for a part of Steam that a plugin cannot reach yet: changes
 *                 made to `object` are kept by the site, and `within` gives Steam's part with them (steam-menus.js)
 * Careful      -> the part that draws a changed piece of a page, see careful.js
 * lasts(plugin) -> does it keep something of Steam's changed that does not belong to a drawing of one page?
 * off(plugin)  -> all its changes do nothing from now on, and hold nothing. Runs none of its code. Returns a function
 *                 that has the drawn parts drawn again
 *
 * A changed function keeps the list of its changes, and nothing else leads there: when Steam lets go of an old page,
 * its changes go too. A plugin's functions are listed weakly, to be emptied. */
const createFrameyPatchList = function ({ React, mistakes, failed, drawn = () => {} }) {
	const ORIGINAL = Symbol("the function as it was"),
		HOOK = /\buse[A-Z]\w*\)*\(/, // For example useState(…) and (0, react.useState)(…)
		SWEEP = 256;
	const sites = new WeakMap(), // object -> its changed functions, by name
		types = new WeakMap(), // a part of a page, as Steam or as Framey has it -> its site
		plugins = new Map();
	const Careful = createFrameyCareful({ React, mistakes, failed });
	const guards = new Map(); // plugin -> own(element)
	/* An element of Steam's -> its part, before any plugin saw it. Steam may keep the element, and so what a plugin wrote into it. */
	const steams = new WeakMap(),
		stood = new WeakMap(); // a thing in a list that Steam keeps -> key -> { it, was }: Steam's element there, and as it was
	const speaks = new WeakMap(); // a function of ours that calls one of a plugin's -> that one
	let running = null,
		runs = 0;

	function run(plugin, key, work) {
		const before = running;
		running = { plugin, key, number: ++runs, made: 0 };
		try {
			return work();
		} finally {
			running = before;
		}
	}

	/* ---------- one changed function ---------- */

	/* The lists are never changed, only exchanged, so a function that is being called sees one state. */
	function add(site, plugin, kind, fn, says = fn) {
		const mine = plugins.get(plugin);
		if (!mine) return null; // It is off.
		const by = running?.plugin === plugin ? running : null;
		const link = {
			site,
			plugin,
			kind,
			fn,
			hooks: !!site.part && HOOK.test(toString.call(speaks.get(says) ?? says)),
			parent: by?.key,
			number: by?.number,
			key: by ? by.key + "/" + by.made++ : plugin + "#" + ++runs,
		};
		const old = it => by && it.plugin === plugin && it.parent === by.key && it.number !== by.number;
		const first = site.links.findIndex(old),
			links = site.links.filter(it => !old(it));
		links.splice(first < 0 ? links.length : first, 0, link);
		for (const it of site.links) if (old(it)) it.fn = null;
		site.links = links;
		if (mine.links.length >= mine.sweepAt) {
			mine.links = mine.links.filter(ref => ref.deref()?.fn);
			mine.sweepAt = Math.max(SWEEP, mine.links.length * 2);
		}
		mine.links.push(new WeakRef(link));
		return link;
	}
	function take(link) {
		link.fn = null;
		link.site.links = link.site.links.filter(it => it !== link);
		if (!link.site.links.length) link.site.restore?.();
	}
	/* React would begin a part from nothing when its changed form goes. So what is on the screen keeps that form when
	 * the last plugin that changed it goes, until the page is opened anew. React waits for a promise with the whole page,
	 * and an async function of a plugin makes a new one at each drawing. */
	function keep(out, strict = false) {
		const error = strict ? spoilt(out) : null;
		if (error) return mistakes.instead(error);
		if (out !== null && typeof out === "object")
			frameyFindParts.inDrawing(out, it => {
				const site = it.$$typeof && types.get(it.type);
				if (site?.shown.size && !site.links.length) it.type = site.part;
				return false;
			});
		return safe(out);
	}
	/* What React would refuse in a drawing, or never get done with. */
	function spoilt(out) {
		const error = mistakes.fault(out);
		if (error || out === null || typeof out !== "object") return error;
		return frameyFindParts.inDrawing(out, it => typeof it.then === "function")
			? new TypeError("A page cannot wait for a promise")
			: null;
	}
	/* All that a changed function draws goes through here to React. A plugin may have written its own part or its own ref
	 * into an element of Steam's, and nothing but the window in which it was made says whose it is. So every plugin is
	 * asked. And a plugin's part that stands where Steam's stood is marked: when it fails, it may not vanish alone, which
	 * would leave a hole in the page. `above`: who hears of it, when React does not know that by itself. */
	function safe(out, above = null) {
		if (out === null || typeof out !== "object") return out;
		/* In a list, what stood there is drawn again in its place. It is not all of this piece. */
		const listed = (it, thing, key) => {
			for (const one of guards.values()) one(it, steams.get(it));
			const had = mistakes.lent.has(it.type) && stood.get(thing)?.[key];
			/* What it holds of Steam's is drawn by itself, with what other plugins put around that. */
			if (had && (had.it === it || !mistakes.holdsSteams(it.props.children)))
				mistakes.mark(it, mistakes.STOOD, had.was);
		};
		const own = it => {
			for (const one of guards.values()) if (one(it, steams.get(it))) mistakes.whole(it);
			if (above && mistakes.lent.has(it.type)) mistakes.mark(it, mistakes.ABOVE, above);
		};
		frameyFindParts.inDrawing(out, it => {
			if (!it.$$typeof) return false;
			own(it);
			if (it.props) frameyFindParts.inLists(it, listed);
			const only = it.props?.children; // The one thing in there. A badge is put beside others, into a row.
			if (only?.$$typeof && !mistakes.made.has(it)) {
				own(only);
				mistakes.whole(only);
			}
			return false;
		});
		return mistakes.whole(out);
	}
	/* Calls the function with everything around it. The newest change is outermost. One that fails is left out, and so
	 * are the plugins in `without`.
	 * A plugin may have kept the function from before its change, and call that itself. Then what it kept is ours, when
	 * somebody else had changed it first. So a call from inside a change goes on below that change, as it would in Decky. */
	const inside = []; // The changes that are running now, the innermost last: { site, self, below(self, args) }
	function through(site, original, self, args, without = null) {
		const caller = inside.findLast(it => it.site === site && (self === it.self || self === undefined));
		if (caller) return caller.below(self, args);
		const { links } = site;
		const step = (at, self, args) => {
			if (at < 0) return original.apply(self, args);
			const { plugin, kind, key } = links[at];
			const theirs = (...more) => {
				const { fn } = links[at];
				if (!fn || without?.has(plugin)) return ORIGINAL; // It went meanwhile, or its mistake broke this piece.
				const mend = hooks();
				const deep = inside.length;
				inside.push({ plugin, site, self, below: (self, args) => step(at - 1, self, args) });
				try {
					const said = run(plugin, key, () => fn.call(self, args, ...more)),
						drawn = said === undefined ? more[0] : said, // More than nothing only for "after".
						bad = site.draws && kind !== "before" && drawn !== ORIGINAL && spoilt(drawn);
					if (bad) throw bad;
					return mistakes.whole(said);
				} catch (error) {
					mend();
					failed(plugin, error);
					if (site.draws) without?.add(plugin);
					return ORIGINAL;
				} finally {
					inside.length = Math.min(inside.length, deep);
				}
			};
			if (kind === "after") {
				const out = step(at - 1, self, args),
					said = theirs(out);
				/* Nothing said is no change here. In Decky it would empty the page. A null hides the part. */
				return said === ORIGINAL || said === undefined ? out : said;
			}
			const said = theirs();
			return kind === "before" || said === ORIGINAL ? step(at - 1, self, args) : said;
		};
		return step(links.length - 1, self, args);
	}
	/* The same for a function that React calls by itself, such as a class's `render`. No part of ours stands around that, so
	 * each change is looked at here. A plugin that failed may have left the drawing half changed. A class can be asked for
	 * it once more, then without that plugin. */
	function drawing(site, original, self, args) {
		if (inside.some(it => it.site === site)) return through(site, original, self, args);
		const at = self ? standing(site, self) : null,
			without = new Set(at?.without);
		for (;;) {
			const { size } = without,
				out = through(site, original, self, args, without);
			if (without.size === size) return safe(out, at);
			if (!at) return keep(out, true);
		}
	}
	/* What of Steam's draws there now, for as long as it is on the page. */
	function standing(site, self) {
		site.standing ??= new WeakMap();
		if (!site.standing.has(self)) {
			const without = new Set(); // Whose own part has failed in there
			const leaves = (plugin, error) => {
				if (without.has(plugin)) return false;
				without.add(plugin);
				failed(plugin, error);
				self.forceUpdate();
				return true;
			};
			site.standing.set(self, { without, leaves });
		}
		return site.standing.get(self);
	}
	/* While React draws, its hooks stand in one object that all of Steam shares. A plugin that changes one there for a
	 * moment, and then fails, would leave it changed. */
	const { __CLIENT_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE: core } = React;
	function hooks() {
		const now = core?.H,
			was = now && { ...now };
		return () => void (was && Object.assign(now, was));
	}

	/* Plugins know a function by words in its text, also after somebody has changed it. */
	const { toString } = Function.prototype;
	const sameText = (ours, steams) =>
		Object.defineProperty(ours, "toString", {
			value: () => steams.toString?.() ?? toString.call(steams),
			configurable: true,
		});

	/* ---------- a part of a page: the same changed part each time, or React would begin it from nothing ---------- */

	const Drawn = ({ out, strict }) => keep(out, strict) ?? null;
	/* Steam's data library puts another `render` on a part as it is first drawn, and locks it there. So React is given
	 * this in the part's place: it draws our way, and everything else is the part's own. */
	function standIn(part, render) {
		const bound = new Map();
		return new Proxy(
			{},
			{
				get(_, name) {
					if (name === "render") return render;
					const value = part[name];
					if (typeof value !== "function" || name === "constructor" || Object.hasOwn(part, name)) return value;
					if (bound.get(name)?.of !== value) bound.set(name, { of: value, fn: value.bind(part) });
					return bound.get(name).fn;
				},
				set: (_, name, value) => Reflect.set(part, name, value),
				has: (_, name) => name in part,
				getPrototypeOf: () => Object.getPrototypeOf(part),
			},
		);
	}

	function mirror(type, site, look) {
		const plugins = () => site.links.map(it => it.plugin);
		if (typeof type === "function" && !type.prototype?.isReactComponent) {
			const draw = seen(type);
			const drawn = ({ args, without, strict }) => keep(through(site, draw, undefined, args, without), strict);
			/* A plugin may use hooks in its change. When it goes, this piece has fewer, which React allows only to one
			 * that begins anew. */
			const anew = without =>
				site.links
					.filter(it => it.hooks && !without.has(it.plugin))
					.map(it => it.plugin)
					.join();
			const Mirror = (...args) =>
				inside.some(it => it.site === site)
					? through(site, draw, undefined, args)
					: React.createElement(Careful, { inside: drawn, plugins, shown: site.shown, args, anew });
			return sameText(Object.assign(Mirror, type), type);
		}
		if (typeof type === "function")
			return class extends type {
				frameyWithout = new Set();
				constructor(...given) {
					super(...given);
					const steams = seen(() => {
						const out = this.render();
						look?.(out);
						return out;
					});
					return standIn(this, () => {
						const without = this.frameyWithout,
							again = () => this.forceUpdate(),
							out = through(site, steams, this, [this.props], without);
						return React.createElement(Careful, { inside: Drawn, plugins, again, without, out });
					});
				}
				componentDidMount() {
					this.frameyAgain = () => this.forceUpdate();
					site.shown.add(this.frameyAgain);
					super.componentDidMount?.();
				}
				componentWillUnmount() {
					site.shown.delete(this.frameyAgain);
					super.componentWillUnmount?.();
				}
			};
		if (typeof type?.render === "function") return { ...type, render: mirror(type.render, site) };
		if (type?.type) {
			const inside = mirror(type.type, site);
			return inside && { ...type, type: inside };
		}
		return null; // Loaded later, or something new.
	}
	/* What Steam's own part drew, before a plugin sees it. React knows things without a name by their place in the row.
	 * A badge put in between would move them, and Steam's own would begin from nothing. So they get names here. */
	function seen(draw) {
		return function (...args) {
			const out = draw.apply(this, args);
			try {
				drawn(out);
			} catch {} // It only looks for names there.
			const note = it => void (steams.has(it) || steams.set(it, it.type));
			const listed = (it, thing, key) => {
				note(it);
				if (!stood.has(thing)) stood.set(thing, {});
				const known = stood.get(thing);
				/* A plugin's own may stand there by now. */
				if (known[key]?.it !== it && !mistakes.made.has(it) && !mistakes.lent.has(it.type))
					known[key] = { it, was: { ...it } };
			};
			frameyFindParts.inDrawing(out, row => {
				if (row.$$typeof && row.props) {
					note(row);
					frameyFindParts.inLists(row, listed);
				}
				if (Array.isArray(row))
					row.forEach((it, n) => {
						if (it?.key === null && React.isValidElement(it)) row[n] = { ...it, key: "framey" + n };
					});
				return false;
			});
			return out;
		};
	}
	function partSite(type) {
		if (type === null || (typeof type !== "function" && typeof type !== "object")) return null;
		if (types.has(type)) return types.get(type);
		const site = { links: [], shown: new Set(), part: null };
		site.part = mirror(type, site);
		if (!site.part) return null;
		types.set(type, site);
		types.set(site.part, site);
		if (site.part.type) types.set(site.part.type, site);
		return site;
	}

	/* A part around another one, so that it can be changed without that one: always the same for the same. */
	const layers = new WeakMap();
	function layerOf(type) {
		if (!layers.has(type)) layers.set(type, props => React.createElement(type, props));
		return layers.get(type);
	}
	function put(plugin, was, now) {
		const more = {};
		for (const name of new Set([...Object.keys(was.props), ...Object.keys(now.props)]))
			if (name !== "renderFunc" && was.props[name] !== now.props[name]) more[name] = now.props[name];
		const same = now.type === was.type || (types.has(was.type) && types.get(was.type) === types.get(now.type));
		if (same && !Object.keys(more).length) return now;
		/* A function is called here, where its mistake is seen before React sees it. For a class its guard does that. */
		let part = now.type;
		while (mistakes.kindOf(part) === "memo") part = part.type;
		if (mistakes.kindOf(part) === "forward_ref") part = part.render;
		const isClass = !!part?.prototype?.isReactComponent,
			isPlain = typeof part === "function" && !isClass && !mistakes.lent.has(part);
		if (isClass) {
			const it = { type: part };
			guards.get(plugin)?.(it);
			part = it.type;
		}
		const draw = ([given]) => {
			const props = { ...given, ...more };
			return isPlain ? part(props, null) : React.createElement(part, props);
		};
		const { renderFunc } = typeof now.props.renderFunc === "function" ? now.props : was.props;
		const it = { ...was, type: layerOf(was.type), props: { ...was.props, ...(renderFunc && { renderFunc }) } };
		add(siteOf(it, "type"), plugin, "replace", draw, isPlain ? part : draw);
		return it;
	}

	/* A changed function whose own place is not known yet: steam-menus.js. `none()` is called when nobody changes it. */
	const stands = new WeakMap(); // an object of a plugin's, in the place of one of Steam's -> name => site
	const loose = none => ({ links: [], shown: new Set(), restore: none });
	const places = new WeakMap(); // such a site -> part of Steam -> the part with its changes
	function within(site, type, look) {
		if (!places.has(site)) places.set(site, new WeakMap());
		const known = places.get(site);
		if (!known.has(type)) known.set(type, mirror(type, site, look));
		return known.get(type);
	}

	function siteOf(object, name) {
		if (stands.has(object)) return stands.get(object)(name);
		const part = name === "type" ? partSite(object.type) : null;
		if (part) {
			if (object.type === part.part || object.type === part.part.type) return part;
			/* An element lives for one drawing. Anything else is Steam's own and gets its part back. */
			if (!("props" in object)) {
				part.lent ||= new Map();
				part.lent.set(object, object.type);
				part.restore ||= () => {
					for (const [it, was] of part.lent) if (it.type === part.part) it.type = was;
					part.lent.clear();
				};
			}
			object.type = part.part;
			return part;
		}
		if (!sites.has(object)) sites.set(object, new Map());
		const named = sites.get(object);
		if (named.has(name) && object[name] === named.get(name).shim) return named.get(name);
		const original = object[name],
			own = Object.hasOwn(object, name);
		if (typeof original !== "function") return null;
		const draws = name === "render" && (!!object.isReactComponent || mistakes.kindOf(object) === "forward_ref");
		const site = { links: [], shown: new Set(), draws };
		site.shim = sameText(
			Object.assign(function (...args) {
				return (draws ? drawing : through)(site, original, this, args);
			}, original),
			original,
		);
		site.restore = () => {
			if (object[name] !== site.shim) return; // Somebody changed it after us. Then ours only passes on.
			if (own) object[name] = original;
			else delete object[name];
			named.delete(name);
		};
		object[name] = site.shim;
		if (object[name] !== site.shim) return null;
		named.set(name, site);
		return site;
	}

	/* ---------- what a plugin uses ---------- */

	function of(plugin) {
		if (!plugins.has(plugin)) plugins.set(plugin, { links: [], sweepAt: SWEEP });
		const change =
			kind =>
			(object, property, handler, { singleShot = false } = {}) => {
				const original = object?.[property];
				let site = null;
				if (typeof handler === "function" && original != null)
					try {
						site = siteOf(object, property);
					} catch {} // Not to be changed. The plugin goes on without it.
				const once = (...what) => {
					patch.unpatch();
					return handler(...what);
				};
				let link = site && add(site, plugin, kind, singleShot ? once : handler, handler);
				const patch = {
					object,
					property,
					original,
					handler,
					patchedFunction: object?.[property],
					hasUnpatched: !link,
					unpatch() {
						if (link) take(link);
						link = null;
						patch.hasUnpatched = true;
					},
				};
				return patch;
			};
		const after = change("after");
		/* Follows a page inwards: each step finds a part in what the one before it drew. The last one's drawing goes to
		 * the plugin. */
		const tree =
			(steps, handler, at = 0) =>
			(args, out) => {
				if (at === steps.length) return handler(args, out);
				const node = steps[at](out);
				if (node?.type) {
					const next = tree(steps, handler, at + 1);
					speaks.set(next, handler);
					after(node, "type", next);
				}
				return out;
			};
		return Object.freeze({
			after,
			before: change("before"),
			replace: change("replace"),
			callOriginal: ORIGINAL,
			tree: (steps, handler) => tree([...steps], handler),
			/* Plugins ask for this before they change `node.type.type`, so that it is not Steam's own that they change. */
			wrapType(node, name = "type") {
				const site = partSite(node?.[name]);
				if (site) node[name] = site.part;
				return node?.[name];
			},
		});
	}
	function off(plugin) {
		/* One that never stopped was ended by the browser, with everything around it. Nobody said there that it is through. */
		if (running?.plugin === plugin || inside.some(it => it.plugin === plugin)) {
			inside.length = 0;
			running = null;
		}
		const again = new Set();
		for (const ref of plugins.get(plugin)?.links ?? []) {
			const link = ref.deref();
			if (!link?.fn) continue;
			for (const fn of link.site.shown) again.add(fn);
			take(link);
		}
		plugins.delete(plugin);
		guards.delete(plugin);
		return () => {
			for (const fn of again) fn();
		};
	}
	return Object.freeze({
		of,
		run,
		put,
		off,
		keep,
		seen,
		loose,
		within,
		guard: (plugin, own) => void guards.set(plugin, own),
		stand: (object, siteFor) => void stands.set(object, siteFor),
		instead: mistakes.instead,
		Careful,
		lasts: plugin => !!plugins.get(plugin)?.links.some(ref => ref.deref()?.fn && ref.deref().parent === undefined),
		/* For the tests: how many changes are listed, and how many of them still live. */
		count: plugin => {
			const all = plugins.get(plugin)?.links ?? [];
			return [all.length, all.filter(ref => ref.deref()?.fn).length];
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyPatchList };
