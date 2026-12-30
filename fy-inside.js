/* For makers: Valve's own menus, and React's parts from the console. fy_inside.py sends this file to one of Steam's pages
   when somebody in developer mode asks, and nobody else ever loads it. Both end with Framey, and when Steam's page loads
   again. */
want => {
	const MARK = Symbol.for("framey.valve-menus"),
		STORE = "@SETTINGS_STORE@",
		FLAG = "@VALVE_FLAG@",
		MOST = 100;
	let missing = "";

	/* Steam asks settingsStore.settings whether to show them, and replaces those settings when one changes. So the answer
	   is given on the way out, and what Steam itself keeps comes back when this ends. */
	const valve = on => {
		const store = window[STORE],
			kept = store && store[MARK];
		if (on === !!kept) return;
		if (!on) {
			delete store.settings;
			delete store[MARK];
			putBack(kept.first, kept);
			/* Steam draws again only when a setting changes, and these may be newer ones. */
			const now = store.settings,
				own = said(now);
			now[FLAG] = true;
			putBack(now, own);
			return;
		}
		if (!store || !store.settings) {
			missing = "This Steam has no such setting any more, so nothing was changed.";
			return;
		}
		/* A Steam that keeps the settings on the store itself would lose them when this ends. */
		if (Object.getOwnPropertyDescriptor(store, "settings")) {
			missing = "This Steam keeps that setting in another way, so nothing was changed.";
			return;
		}
		const real = Object.getPrototypeOf(store),
			first = store.settings,
			shown = new WeakMap();
		store[MARK] = { first, ...said(first) };
		Object.defineProperty(store, "settings", {
			configurable: true,
			get() {
				const now = Reflect.get(real, "settings", store);
				if (!now || now[FLAG] === true) return now;
				if (!shown.has(now)) shown.set(now, new Proxy(now, { get: (from, key) => key === FLAG || from[key] }));
				return shown.get(now);
			},
		});
		/* Steam hears of a change to its own object, so the menus appear at once. */
		first[FLAG] = true;
	};
	const said = settings => ({ had: FLAG in settings, was: settings[FLAG] });
	const putBack = (settings, { had, was }) => {
		if (had) settings[FLAG] = was;
		else delete settings[FLAG];
	};

	const inner = (element, start) => element[Object.keys(element).find(key => key.startsWith(start))];
	const nameOf = type => {
		if (!type || typeof type === "string") return "";
		return type.displayName || type.name || nameOf(type.render || type.type);
	};
	const elementOf = part => {
		let at = part;
		while (at && at.stateNode?.nodeType !== 1) at = at.child;
		return at ? at.stateNode : null;
	};
	const stateOf = part => {
		const found = [];
		for (let at = part.memoizedState; at && typeof at === "object" && "next" in at && found.length < MOST; at = at.next)
			found.push(at.memoizedState);
		return found;
	};
	/* Steam draws several windows from one page. A window has no root of its own then, so go up from what is drawn in it. */
	const rootOf = element => {
		let at = inner(element, "__reactFiber$") || inner(element, "__reactContainer$");
		while (at?.return) at = at.return;
		return at && (at.stateNode?.current || at);
	};
	const describe = part => ({
		name: nameOf(part.type),
		props: part.memoizedProps,
		state: stateOf(part),
		element: elementOf(part),
	});
	const react = {
		/* The parts around an element, or around the first one that a selector finds. The nearest comes first. */
		of(what) {
			let element = typeof what === "string" ? document.querySelector(what) : what,
				part;
			while (element && !(part = inner(element, "__reactFiber$"))) element = element.parentElement;
			const found = [];
			for (; part && found.length < MOST; part = part.return) if (nameOf(part.type)) found.push(describe(part));
			return found;
		},
		/* The parts with these words in their name, or in a text they were given. */
		find(words) {
			const wanted = String(words).toLowerCase(),
				found = [];
			const has = value => typeof value === "string" && value.toLowerCase().includes(wanted);
			/* Under an element of React everything belongs to the same root, so only the topmost ones are asked. */
			const tops = [...document.querySelectorAll("*")].filter(
				element => !element.parentElement || !inner(element.parentElement, "__reactFiber$"),
			);
			const waiting = [...new Set(tops.map(rootOf).filter(Boolean))];
			while (waiting.length && found.length < MOST) {
				const part = waiting.pop(),
					name = nameOf(part.type);
				if (part.sibling) waiting.push(part.sibling);
				if (part.child) waiting.push(part.child);
				if (name && (has(name) || Object.values(part.memoizedProps || {}).some(has))) found.push(describe(part));
			}
			return found;
		},
	};

	if (typeof want.valve === "boolean") valve(want.valve);
	if (want.react === true) window.FrameyReact = react;
	if (want.react === false) delete window.FrameyReact;
	return { ok: true, valve: !!window[STORE]?.[MARK], react: !!window.FrameyReact, ...(missing && { missing }) };
};
