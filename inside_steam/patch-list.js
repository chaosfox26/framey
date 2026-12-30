/* Changes functions of Steam for plugins, and undoes that for one plugin at a time, whoever else changed the same one.
 *
 * of(plugin)   -> { after, before, replace, callOriginal, wrapType, tree }: what the plugin uses
 * run(plugin, key, work) -> runs a piece of the plugin. What it changes meanwhile takes the place of what the same
 *                 piece changed the last time, because plugins change a page anew each time it is drawn
 * seen(draw), keep(drawn, strict) -> for what draws a page and what comes out, so that Steam's own parts do not begin
 *                 anew when a plugin comes between them or goes. `strict`: when something in it cannot be drawn, or
 *                 comes only later, a part comes back that says so (mistakes.js)
 * instead(error) -> what stands in the place of a drawing that a plugin's mistake has spoilt
 * Careful      -> the part that draws a changed piece of a page, see careful.js
 * off(plugin)  -> all its changes do nothing from now on, and hold nothing. Runs none of its code. Returns a function
 *                 that has the drawn parts drawn again
 *
 * A changed function keeps the list of its changes, and nothing else leads there: when Steam lets go of an old page,
 * its changes go too. A plugin's functions are listed weakly, to be emptied. */
const createFrameyPatchList = function ({ React, mistakes, failed, drawn = () => {} }) {
	const ORIGINAL = Symbol("the function as it was"),
		SWEEP = 256;
	const sites = new WeakMap(), // object -> its changed functions, by name
		types = new WeakMap(), // a part of a page, as Steam or as Framey has it -> its site
		plugins = new Map();
	const Careful = createFrameyCareful({ React, mistakes, failed });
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
	function add(site, plugin, kind, fn) {
		const mine = plugins.get(plugin);
		if (!mine) return null; // It is off.
		const by = running?.plugin === plugin ? running : null;
		const link = {
			site,
			plugin,
			kind,
			fn,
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
		let error = strict ? mistakes.fault(out) : null;
		if (out !== null && typeof out === "object")
			frameyFindParts.inDrawing(out, it => {
				if (strict && typeof it.then === "function") error ||= new TypeError("A page cannot wait for a promise");
				const site = it.$$typeof && types.get(it.type);
				if (site?.shown.size && !site.links.length) it.type = site.part;
				return false;
			});
		return error ? mistakes.instead(error) : out;
	}
	/* Calls the function with everything around it. The newest change is outermost. One that fails is left out, and so
	 * are the plugins in `without`. */
	function through(site, original, self, args, without = null) {
		const { links } = site;
		const step = at => {
			if (at < 0) return original.apply(self, args);
			const { plugin, kind, key } = links[at];
			const theirs = (...more) => {
				const { fn } = links[at];
				if (!fn || without?.has(plugin)) return ORIGINAL; // It went meanwhile, or its mistake broke this piece.
				try {
					return run(plugin, key, () => fn.call(self, args, ...more));
				} catch (error) {
					failed(plugin, error);
					return ORIGINAL;
				}
			};
			if (kind === "after") {
				const out = step(at - 1),
					said = theirs(out);
				return said === ORIGINAL ? out : (said ?? out);
			}
			const said = theirs();
			return kind === "before" || said === ORIGINAL ? step(at - 1) : said;
		};
		return step(links.length - 1);
	}

	/* ---------- a part of a page: the same changed part each time, or React would begin it from nothing ---------- */

	const Drawn = ({ out, strict }) => keep(out, strict) ?? null;
	function mirror(type, site) {
		const plugins = () => site.links.map(it => it.plugin);
		if (typeof type === "function" && !type.prototype?.isReactComponent) {
			const draw = seen(type);
			const inside = ({ args, without, strict }) => keep(through(site, draw, undefined, args, without), strict);
			const Mirror = (...args) => React.createElement(Careful, { inside, plugins, shown: site.shown, args });
			return Object.assign(Mirror, type);
		}
		if (typeof type === "function")
			return class extends type {
				frameyWithout = new Set();
				frameyDraw(draw) {
					const without = this.frameyWithout,
						again = () => this.forceUpdate(),
						out = through(site, seen(draw), this, [this.props], without);
					return React.createElement(Careful, { inside: Drawn, plugins, again, without, out });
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
				render() {
					const out = this.frameyDraw(super.render);
					/* Steam's data library puts another render on the part itself as it is first drawn. */
					const own = Object.hasOwn(this, "render") && this.render;
					if (own) this.render = () => this.frameyDraw(own);
					return out;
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
			frameyFindParts.inDrawing(out, row => {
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

	function siteOf(object, name) {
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
		const site = { links: [], shown: new Set() };
		site.shim = Object.assign(function (...args) {
			return through(site, original, this, args);
		}, original);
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
				let link = site && add(site, plugin, kind, singleShot ? once : handler);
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
				if (node?.type) after(node, "type", tree(steps, handler, at + 1));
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
		const again = new Set();
		for (const ref of plugins.get(plugin)?.links ?? []) {
			const link = ref.deref();
			if (!link?.fn) continue;
			for (const fn of link.site.shown) again.add(fn);
			take(link);
		}
		plugins.delete(plugin);
		return () => {
			for (const fn of again) fn();
		};
	}
	return Object.freeze({
		of,
		run,
		off,
		keep,
		seen,
		instead: mistakes.instead,
		Careful,
		/* For the tests: how many changes are listed, and how many of them still live. */
		count: plugin => {
			const all = plugins.get(plugin)?.links ?? [];
			return [all.length, all.filter(ref => ref.deref()?.fn).length];
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyPatchList };
