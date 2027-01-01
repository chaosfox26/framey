/* Knows Steam's present layout: finds the parts that layout-table.json describes, and says honestly when one
 * has changed. It only looks. Nothing in Steam is changed, and every listener comes out with dispose().
 *
 * find(part)       -> { answer, value }: "found", "not loaded yet", "not found" or "not sure" (two match)
 * now(part)        -> the same at once, for a part that has a name in Steam's page (kind "global"), and for one of its
 *                     files that find() has found before. For one that asks only once: a window that is not there yet is
 *                     "not loaded yet", also when its name may have changed
 * needs(feature)   -> { answer, missing }: the worst answer of all parts the feature needs
 * whenLoaded(part) -> the same as find, once Steam has had the chance to load it. It may still be "not loaded yet": then
 *                     looking takes too long, and more of it would only slow Steam down. whenLoaded(part, quit): quit(end) is
 *                     given what ends the wait, and "not found" is asked again a few times, because Steam may still draw it
 * place()          -> the address of the page Steam shows, or null; onTurn(fn) tells each new one
 * mainWindow()     -> the browser's window that Steam shows now, or null. Asked anew each time: Steam may make another
 * again()          -> to be asked now and then: hears Steam's window also when it came late or was made anew
 * recheck()        -> forget what was found; forget(part) only that one
 * makerOf(list)    -> the part of Steam that makes its list of pages, as React has it; besides(list) all its lists
 * learn(drawn)     -> reads names of Steam's styles from what it has just drawn; styles has those known so far */
const createFrameyLayout = function ({ window, table, importFile = url => import(url), wait }) {
	const FOUND = "found",
		LATER = "not loaded yet",
		GONE = "not found",
		UNSURE = "not sure";
	const ORDER = [FOUND, LATER, UNSURE, GONE];
	/* Steam loads a page's file a moment after the page opens. After the last look, nobody looks again
	 * until the next page turns. */
	const LOOKS = [300, 1000, 3000, 8000];
	const WALK = { ms: 400, parts: 400000 };
	const { document } = window;
	const kept = new Map(),
		opened = new Set(),
		ears = new Set(),
		waits = new Set();
	let files = null,
		hung = null,
		toldAt = null,
		closed = false;

	const quietly = (fn, other) => {
		try {
			return fn() ?? other;
		} catch {
			return other;
		}
	};
	const later =
		wait ||
		((fn, ms) => {
			const timer = window.setTimeout(fn, ms);
			return () => window.clearTimeout(timer);
		});
	const TESTS = {
		"makes an element": react => react.isValidElement(react.createElement("i")),
	};

	/* ---------- does this look like the part? ---------- */

	const isA = (value, kind) =>
		kind === "object" ? value !== null && typeof value === "object" : typeof value === kind;
	const fits = (part, value) =>
		quietly(
			() =>
				value !== null &&
				(typeof value === "object" || typeof value === "function") &&
				Object.entries(part.has || {}).every(([name, kind]) => isA(value[name], kind)) &&
				Object.entries(part.text || {}).every(([name, text]) =>
					Function.prototype.toString.call(value[name]).includes(text),
				) &&
				(!part.takes || value.length === part.takes) &&
				(part.code || []).every(text => Function.prototype.toString.call(value).includes(text)) &&
				(!part.test || TESTS[part.test](value) === true),
			false,
		);

	/* ---------- the places to look ---------- */

	const byPath = path => path.split(".").reduce((at, name) => at?.[name], window);
	function globals(part) {
		const at = byPath(part.path);
		const value = part.first_of ? part.first_of.map(name => at?.[name]).find(Boolean) : at;
		return fits(part, value) ? [value] : [];
	}

	/* The files named before Steam's main file in its page have all run before it. Asking for one of them again
	 * gives the same copy and runs nothing. Files that Steam adds later stand after it and are left alone. */
	function startFiles() {
		const all = [...document.querySelectorAll('head link[rel="modulepreload"], head script[type="module"][src]')];
		const main = all.findIndex(it => it.localName === "script");
		const own = window.location.origin + "/";
		return main < 0
			? []
			: all
					.slice(0, main + 1)
					.map(it => it.href || it.src)
					.filter(url => url.startsWith(own));
	}
	/* Steam's packer hands a finished part out through a small function. Only a function of that form is called. */
	const HANDS_OUT = /^\(\)\s*=>\s*\(([\w$]+)\|\|\([\w$]+\(\(\1=\{exports:\{\}\}\)\.exports,\1/;
	async function readFiles() {
		const values = new Set();
		for (const url of startFiles()) {
			const file = await importFile(url);
			for (const name of Object.keys(file)) {
				const part = quietly(() => file[name], null);
				values.add(
					typeof part === "function" && !part.length && HANDS_OUT.test(Function.prototype.toString.call(part))
						? quietly(part, null)
						: part,
				);
			}
		}
		return [...values];
	}
	async function exported(part) {
		files ||= readFiles();
		return (await files).filter(value => fits(part, value));
	}

	/* Walks what React has drawn, within limits. Says null when it could not see everything. */
	function walk(visit) {
		const tops = new Set(),
			end = window.performance.now() + WALK.ms;
		for (const doc of [document, mainWindow()?.BrowserWindow?.document])
			for (const box of doc?.body ? [doc.body, ...doc.body.querySelectorAll("div")] : []) {
				const key = Object.keys(box).find(name => name.startsWith("__reactContainer$"));
				if (key) tops.add(box[key].stateNode?.current ?? box[key]);
			}
		let left = WALK.parts;
		for (const top of tops) {
			let at = top;
			while (at) {
				if (--left < 0 || (left % 2000 === 0 && window.performance.now() > end)) return null;
				visit(at);
				if (at.child) {
					at = at.child;
					continue;
				}
				while (at !== top && !at.sibling) at = at.return;
				at = at === top ? null : at.sibling;
			}
		}
		return true;
	}
	/* Other things in Steam have a path too, such as folders. The router is the list that knows this page. */
	const makers = new WeakMap();
	function routes(part) {
		const lists = new Set();
		const whole = walk(at => {
			const inside = at.memoizedProps?.children;
			if (!Array.isArray(inside) || lists.has(inside) || !inside.some(it => it?.props?.path === part.path)) return;
			lists.add(inside);
			let maker = at.return;
			while (maker && typeof maker.type !== "function") maker = maker.return;
			makers.set(inside, maker);
		});
		return whole ? [...lists] : null;
	}

	/* What Steam hands down to all parts inside another one. The answer is its class, known by its code. */
	function handed(part) {
		const looked = new Set(),
			found = [];
		const whole = walk(at => {
			const kind = at.memoizedProps?.value?.constructor;
			if (typeof kind !== "function" || looked.has(kind)) return;
			looked.add(kind);
			if (fits(part, kind)) found.push(kind);
		});
		return whole ? found : null;
	}

	/* A part known by the elements it was given, for example the button that was given the card to open. */
	function pieces(part) {
		const found = [];
		const whole = walk(at => {
			const signs = typeof at.type === "function" && at.memoizedProps ? Object.entries(part.props) : [];
			const right = ([name, props]) =>
				Object.entries(props).every(([sign, value]) => at.memoizedProps[name]?.props?.[sign] === value);
			if (signs.length && signs.every(right)) found.push(at);
		});
		return whole ? found : null;
	}

	/* Steam's files no longer hold the names of these styles, only the styles. So a box is known by what is in it. */
	const styles = {};
	const has = (thing, names) => !!thing && names.every(name => thing[name] !== undefined);
	const oneName = it => (typeof it?.props?.className === "string" ? it.props.className.split(" ")[0] : undefined);
	function learn(drawn) {
		const sign = table.drawn?.["game page"];
		if (!sign || styles.InnerContainer || drawn === null || typeof drawn !== "object") return;
		const isBody = it => has(it?.props, sign.child) && has(it.props.children?.props, sign.inside);
		const box = frameyFindParts.inDrawing(
			drawn,
			it => Array.isArray(it.props?.children) && oneName(it) && it.props.children.some(isBody),
		);
		if (!box) return;
		styles.InnerContainer = oneName(box);
		styles.Header = oneName(box.props.children.find(it => it?.props?.overview));
	}

	/* ---------- which page is open ---------- */

	const mainWindow = () => quietly(() => globals(table.parts["main-window"])[0], null);
	/* Steam's window says its address in the same way on the Frame and on a desktop. Its list of pages it does not. */
	const place = () => {
		const at = quietly(() => mainWindow().m_history.location.pathname, null);
		return typeof at === "string" ? at : null;
	};
	const matches = (pattern, at, exact = false) => {
		const want = pattern.split("/"),
			have = at.split("/");
		return (
			(!exact || want.length === have.length) &&
			want.every((step, n) => (step.startsWith(":") ? !!have[n] : step === have[n]))
		);
	};
	const noteOpen = () => {
		const at = place();
		if (at !== null)
			for (const { when } of Object.values(table.parts))
				if (when.startsWith("page:") && matches(when.slice(5), at)) opened.add(when);
	};
	function turned() {
		noteOpen();
		const at = place();
		toldAt = at;
		for (const fn of [...ears]) quietly(() => fn(at));
	}
	/* One listener in Steam, only while somebody wants to know. Steam may make its window anew. */
	function hang() {
		const way = ears.size && !closed ? quietly(() => mainWindow().m_history, null) : null;
		if (hung?.way === way) return;
		if (hung) quietly(hung.stop);
		hung = null;
		if (typeof way?.listen !== "function") return;
		const stop = quietly(() => way.listen(turned), null);
		if (typeof stop?.catch === "function") quietly(() => stop.catch(() => {}));
		hung = { way, stop: typeof stop === "function" ? stop : () => {} };
	}
	/* Steam's window may come long after a listener, or be made anew. So the host asks here with every sign of life. It is
	 * one look, and nothing at all when nobody listens. */
	function again() {
		hang();
		const at = ears.size ? place() : null;
		if (at !== null && at !== toldAt) turned();
	}
	function onTurn(fn) {
		if (!ears.size) toldAt = place();
		ears.add(fn);
		hang();
		return () => {
			ears.delete(fn);
			hang();
		};
	}

	/* ---------- the answers ---------- */

	/* Could Steam still be about to load it? Only then is "not there" no sign of a change. */
	function mayStillCome(part) {
		if (!table.started.every(name => quietly(() => window[name], null))) return true;
		if (part.when === "start") return false;
		if (!quietly(() => part.first_of && byPath(part.path), null) && !mainWindow()) return true;
		return part.when.startsWith("page:") && !opened.has(part.when);
	}
	async function find(name) {
		const part = table.parts[name];
		if (closed || !part) return { answer: GONE };
		if (kept.has(name)) return kept.get(name);
		noteOpen();
		hang();
		let found = [];
		try {
			const kinds = { export: exported, routes, piece: pieces, handed, global: globals };
			found = kinds[part.kind](part);
			/* Only when it has to wait: meanwhile the page may open that decides below whether a part may still come. */
			if (typeof found?.then === "function") found = await found;
		} catch {
			files = null;
		}
		if (closed) return { answer: GONE };
		if (found === null) return { answer: LATER };
		if (found.length > 1) return { answer: UNSURE };
		if (!found.length) return { answer: mayStillCome(part) ? LATER : GONE };
		const said = { answer: FOUND, value: found[0] };
		kept.set(name, said);
		return said;
	}
	function now(name) {
		const part = table.parts[name];
		if (closed || !part) return { answer: GONE };
		if (part.kind !== "global") return kept.get(name) ?? { answer: GONE };
		const [value] = quietly(() => globals(part), []);
		if (value) return { answer: FOUND, value };
		/* While Steam starts, the place for its window is there before the window is. */
		const empty = quietly(() => !!part.first_of && !part.first_of.some(one => byPath(part.path)[one]), true);
		return { answer: empty || mayStillCome(part) ? LATER : GONE };
	}
	async function needs(feature) {
		const said = [];
		for (const name of table.features[feature] || [feature]) said.push([name, (await find(name)).answer]);
		return {
			answer: said.map(([, answer]) => answer).sort((a, b) => ORDER.indexOf(b) - ORDER.indexOf(a))[0],
			missing: said.filter(([, answer]) => answer !== FOUND).map(([name]) => name),
		};
	}
	function whenLoaded(name, quit) {
		const { when } = table.parts[name] || {};
		return new Promise(done => {
			let stopTurns = () => {},
				stopWait = () => {};
			const end = said => {
				stopTurns();
				stopWait();
				waits.delete(end);
				done(said);
			};
			waits.add(end);
			quit?.(() => end({ answer: LATER }));
			const look = async n => {
				const said = await find(name);
				if (!waits.has(end)) return;
				/* Its page has just opened, so "not there" may still mean "a moment later", until the last look. "Not loaded
				 * yet" ends there as well, once Steam's window is there: then each search takes too long in this Steam. */
				const last = n >= LOOKS.length;
				if (said.answer === LATER ? last && mainWindow() : said.answer !== GONE || last) return end(said);
				if (!last) stopWait = later(() => look(n + 1), LOOKS[n]);
			};
			const wanted = () => !when?.startsWith("page:") || opened.has(when);
			stopTurns = onTurn(() => {
				stopWait();
				if (wanted()) stopWait = later(() => look(1), LOOKS[0]);
			});
			find(name).then(said => {
				if (!waits.has(end)) return;
				if (said.answer !== LATER && !(quit && said.answer === GONE)) end(said);
				else if (wanted()) stopWait = later(() => look(1), LOOKS[0]);
			});
		});
	}

	return Object.freeze({
		find,
		now,
		needs,
		whenLoaded,
		place,
		onTurn,
		mainWindow: () => mainWindow()?.BrowserWindow ?? null,
		again,
		isAt(pattern, exact) {
			const at = place();
			return at !== null && matches(pattern, at, exact);
		},
		makerOf: list => makers.get(list) ?? null,
		/* That list, and those that the same part of Steam makes beside it: Steam has one more for what it shows over a game. */
		besides(list) {
			const all = [list];
			for (let at = makers.get(list)?.child; at; at = at.sibling) {
				const inside = at.memoizedProps?.children;
				if (Array.isArray(inside) && inside !== list && inside.some(it => it?.props?.path)) all.push(inside);
			}
			return all;
		},
		forget: name => void kept.delete(name),
		learn,
		styles,
		recheck() {
			kept.clear();
			files = null;
		},
		dispose() {
			closed = true;
			for (const end of [...waits]) end({ answer: GONE });
			ears.clear();
			hang();
			kept.clear();
			files = null;
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyLayout };
