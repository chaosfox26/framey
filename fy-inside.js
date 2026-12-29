/* For makers: Valve's own menus, and React's parts from the console. fy_inside.py sends this file to Steam's page when
   somebody in developer mode asks, and nobody else ever loads it. Both end when Steam's page loads again. */
want => {
	const MARK = Symbol.for("framey.valve-menus"),
		MOST = 100;
	let missing = "";

	/* Steam asks settingsStore.settings whether to show them, and replaces those settings when one changes. So the answer
	   is given on the way out, and what Steam itself keeps comes back when this ends. */
	const valve = on => {
		const store = window.settingsStore,
			kept = store && store[MARK];
		if (!store || typeof store.settings?.bIsValveEmail !== "boolean") {
			missing = "This Steam has no such setting any more, so nothing was changed.";
			return;
		}
		if (on === !!kept) return;
		/* A Steam that keeps the settings on the store itself would lose them when this ends. */
		if (on && Object.getOwnPropertyDescriptor(store, "settings")) {
			missing = "This Steam keeps that setting in another way, so nothing was changed.";
			return;
		}
		if (!on) {
			delete store.settings;
			delete store[MARK];
			if (kept.first.bIsValveEmail !== kept.was) kept.first.bIsValveEmail = kept.was;
			return;
		}
		const real = Object.getPrototypeOf(store),
			first = store.settings,
			shown = new WeakMap();
		store[MARK] = { first, was: first.bIsValveEmail };
		Object.defineProperty(store, "settings", {
			configurable: true,
			get() {
				const now = Reflect.get(real, "settings", store);
				if (!now || now.bIsValveEmail === true) return now;
				if (!shown.has(now))
					shown.set(now, new Proxy(now, { get: (from, key) => (key === "bIsValveEmail" ? true : from[key]) }));
				return shown.get(now);
			},
		});
		/* Steam hears of a change to its own object, so the menus appear at once. */
		first.bIsValveEmail = true;
	};

	const inner = (element, start) => element[Object.keys(element).find(key => key.startsWith(start))];
	const nameOf = type => {
		if (!type || typeof type === "string") return "";
		return type.displayName || type.name || nameOf(type.render || type.type);
	};
	const elementOf = part => {
		let at = part;
		while (at && !(at.stateNode instanceof Element)) at = at.child;
		return at ? at.stateNode : null;
	};
	const stateOf = part => {
		const found = [];
		for (let at = part.memoizedState; at && typeof at === "object" && "next" in at && found.length < MOST; at = at.next)
			found.push(at.memoizedState);
		return found;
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
			const roots = [...document.querySelectorAll("*")].map(element => inner(element, "__reactContainer$"));
			const waiting = roots.filter(Boolean).map(root => root.stateNode?.current || root);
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
	return { valve: !!window.settingsStore?.[MARK], react: !!window.FrameyReact, ...(missing && { missing }) };
};
