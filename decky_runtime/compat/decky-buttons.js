/* What a controller's buttons would do on a plugin's page, for a page that gets no controller events.
 * Steam's own page sends those; Framey's window has a pointer and a keyboard. So the control that is
 * pointed at shows a small button, which lists its actions by name. Escape is the B button, the
 * arrow keys are the direction pad, and focus is focus. */
const createFrameyDeckyButtons = function ({ React: R, realm, menus, openMenu, listensTo, onError }) {
	const h = R.createElement,
		SIZE = 48; // What Framey asks of every target for the pointer.
	let doc = null; // The page that is open now.
	/* Steam's number for each button, the handlers that wait for it, and its name when the plugin gives none. */
	const BUTTONS = [
		{ number: 3, handlers: ["onSecondaryButton"], words: "onSecondaryActionDescription", name: "X button" },
		{ number: 4, handlers: ["onOptionsButton"], words: "onOptionsActionDescription", name: "Y button" },
		{ number: 14, handlers: ["onMenuButton"], words: "onMenuActionDescription", name: "Menu button" },
		{ number: 2, handlers: ["onCancel", "onCancelButton"], words: "onCancelActionDescription", name: "Back" },
	];
	const KEYS = { Escape: 2, ArrowUp: 9, ArrowDown: 10, ArrowLeft: 11, ArrowRight: 12 };
	const known = new WeakMap(); // Which element was drawn with which properties.
	const handler = (p, names) => names.map(name => p[name]).find(value => typeof value === "function");

	/* The controls from an element outwards, nearest first. */
	const around = element => {
		const found = [];
		for (let node = element; node; node = node.parentElement) {
			const p = known.get(node);
			if (p && !p.disabled) found.push({ node, p });
		}
		return found;
	};
	const run = (fn, event, node) => {
		Object.defineProperty(event, "currentTarget", { value: node, configurable: true });
		try {
			return fn(event);
		} catch (error) {
			onError(error);
		}
	};
	/* One kind of event, from an element outwards. Says whether a control has dealt with it. */
	const tell = (element, type, names, detail) => {
		const event = new realm.CustomEvent(type, { bubbles: true, cancelable: true, detail });
		let stopped = false;
		event.stopPropagation = event.stopImmediatePropagation = () => (stopped = true);
		Object.defineProperty(event, "target", { value: element });
		for (const { node, p } of around(element)) {
			const fn = handler(p, names);
			if (!fn) continue;
			// As in Steam: only an answer of `false` lets a named action travel on.
			const answer = run(fn, event, node);
			if (stopped || event.defaultPrevented || (names[0] !== "onButtonDown" && answer !== false)) return true;
		}
		return false;
	};
	/* A whole press. */
	const press = (element, number) => {
		const detail = { button: number, is_repeat: false, source: 0 },
			arrow = number >= KEYS.ArrowUp && number <= KEYS.ArrowRight,
			named = arrow ? ["onGamepadDirection"] : BUTTONS.find(each => each.number === number)?.handlers;
		const done =
			tell(element, "vgp_onbuttondown", ["onButtonDown"], detail) ||
			(!!named && tell(element, "vgp_onaction", named, detail));
		tell(element, "vgp_onbuttonup", ["onButtonUp"], detail);
		return done;
	};
	/* The actions a person can choose here: [{ number, label }]. */
	const actions = element => {
		const all = around(element),
			listens = all.some(({ p }) => handler(p, ["onButtonDown"])),
			labels = new Map();
		for (const { p } of all) {
			const map = p.actionDescriptionMap;
			for (const [number, label] of Object.entries(map && typeof map === "object" ? map : {}))
				if (typeof label === "string" && label && !labels.has(+number)) labels.set(+number, label);
			for (const { number, words } of BUTTONS)
				if (typeof p[words] === "string" && p[words] && !labels.has(number)) labels.set(number, p[words]);
		}
		const found = BUTTONS.filter(({ handlers }) => all.some(({ p }) => handler(p, handlers))).map(
			({ number, name }) => ({ number, label: labels.get(number) ?? name }),
		);
		// A button that only onButtonDown waits for is offered when the plugin says what it does.
		if (listens)
			for (const [number, label] of labels)
				if (number !== 1 && !found.some(each => each.number === number)) found.push({ number, label });
		return found;
	};
	const own = p => BUTTONS.some(({ handlers }) => handler(p, handlers)) || !!handler(p, ["onButtonDown"]);

	/* The small button. It stands in the page only while something with actions is pointed at. */
	let more = null,
		target = null; // The control it stands at.
	const hide = () => {
		if (more?.getAttribute("aria-expanded") === "true") return; // Its menu is open.
		more?.remove();
		target = null;
	};
	/* Everything in sight that a pointer can press: [{ box, whole }]. `whole` may not be touched at all. */
	const PRESSED =
		"button,a[href],summary,label,input,select,textarea,video[controls],audio[controls],[role=button],[tabindex],[contenteditable]";
	const WHOLE = "input,select,textarea,video,audio,[contenteditable]";
	const PRESSES = /^on(Click|(Mouse|Pointer)(Down|Up))(Capture)?$/;
	const isPressed = node => node.matches(PRESSED) || !!listensTo?.(node).some(name => PRESSES.test(name));
	const pressable = () => {
		const { clientWidth: width, clientHeight: height } = doc.documentElement;
		const found = [];
		if (more) more.style.pointerEvents = "none"; // It must not hide what lies beneath it from this look.
		for (const node of doc.body.querySelectorAll("*")) {
			if (node === more || !isPressed(node)) continue;
			const box = node.getBoundingClientRect(),
				x = (Math.max(box.left, 0) + Math.min(box.right, width)) / 2,
				y = (Math.max(box.top, 0) + Math.min(box.bottom, height)) / 2;
			if (!box.width || !box.height || x < box.left || x > box.right || y < box.top || y > box.bottom) continue;
			// Scrolled away inside a list, or under a dialog: nobody can press it now.
			if (doc.elementFromPoint && !node.contains(doc.elementFromPoint(x, y))) continue;
			found.push({ box, whole: node.matches(WHOLE) });
		}
		if (more) more.style.pointerEvents = "";
		return found;
	};
	const overlaps = (x, y, box) => x < box.right && x + SIZE > box.left && y < box.bottom && y + SIZE > box.top;
	/* With the small button at x, y: does this keep its middle, and enough beside it to be pressed? */
	const staysInReach = (x, y, { box, whole }) => {
		if (whole) return false;
		const across = (box.left + box.right) / 2,
			down = (box.top + box.bottom) / 2;
		if (across > x && across < x + SIZE && down > y && down < y + SIZE) return false;
		return Math.max(x - box.left, box.right - x - SIZE) >= SIZE || Math.max(y - box.top, box.bottom - y - SIZE) >= SIZE;
	};
	/* The free place nearest to the upper right corner of `box`, touching it, or null. */
	const freePlace = (box, others) => {
		const width = doc.documentElement.clientWidth,
			height = doc.documentElement.clientHeight,
			own = others.find(each => ["left", "top", "right", "bottom"].every(side => each.box[side] === box[side])),
			best = { x: box.right - SIZE, y: box.top - SIZE / 2 };
		/* Where it may begin along one side: in small steps, and exactly at both ends. */
		const steps = (from, to, end) => {
			const pace = Math.max(12, (Math.min(to, end) - Math.max(from, 0)) / 24),
				last = Math.max(0, end - SIZE),
				first = Math.max(0, from - SIZE),
				all = new Set([from - SIZE, from, to - SIZE, to].map(each => Math.max(0, Math.min(each, last))));
			for (let at = first; at <= Math.min(to, last); at += pace) all.add(at);
			return [...all];
		};
		const places = [];
		for (const x of steps(box.left, box.right, width))
			for (const y of steps(box.top, box.bottom, height)) {
				const shared = Math.max(
					Math.min(x + SIZE, box.right) - Math.max(x, box.left),
					Math.min(y + SIZE, box.bottom) - Math.max(y, box.top),
				);
				const touches = x <= box.right && x + SIZE >= box.left && y <= box.bottom && y + SIZE >= box.top;
				// The pointer has to get there without crossing something else.
				if (!touches || shared < Math.min(12, box.width, box.height)) continue;
				places.push({ x, y, far: Math.hypot(x - best.x, y - best.y) });
			}
		places.sort((one, two) => one.far - two.far);
		let onAnother = null;
		for (const place of places) {
			const under = others.filter(each => overlaps(place.x, place.y, each.box));
			if (!under.every(each => staysInReach(place.x, place.y, each))) continue;
			if (under.every(each => each === own)) return place;
			onAnother ??= place; // Only when nothing better is left.
		}
		return onAnother;
	};
	/* Puts the small button at a control. Says whether there is room for it. */
	const place = (element, others = pressable()) => {
		const at = freePlace(element.getBoundingClientRect(), others);
		if (!at) return false;
		if (!more) draw();
		target = element;
		const root = target.closest("dialog") || doc.body;
		more.style.left = at.x + "px";
		more.style.top = at.y + "px";
		if (more.parentNode !== root) root.append(more);
		return true;
	};
	const openActions = (element, anchor) =>
		openMenu(
			h(
				menus.Menu,
				{ label: "Actions" },
				...actions(element).map(({ number, label }) =>
					h(menus.MenuItem, { key: number, onSelected: () => element.isConnected && press(element, number) }, label),
				),
			),
			anchor,
		);
	const draw = () => {
		more = doc.createElement("button");
		more.type = "button";
		more.className = "fy-decky-more";
		more.textContent = "•••";
		more.title = "More actions";
		more.setAttribute("aria-label", "More actions");
		more.style.cssText = `position:fixed;z-index:2147482000;box-sizing:border-box;width:${SIZE}px;height:${SIZE}px;padding:0;border:1px solid #66c0f4;border-radius:50%;background:#182330;color:#edf4fa;font:700 12px/1 system-ui;cursor:pointer`;
		more.addEventListener("click", event => {
			event.stopPropagation();
			const element = target,
				before = more.style.left + more.style.top;
			if (!element?.isConnected || !place(element)) return hide();
			// The page may have changed beneath it. Then it has moved now, and the person presses again.
			if (more.style.left + more.style.top === before) openActions(element, more);
		});
	};
	/* Between a control and its small button the pointer may cross what lies around both. That is no new choice. */
	const onTheWay = ({ target: over, clientX: x, clientY: y }) => {
		if (!target?.isConnected || !more.isConnected || over === target || !over.contains(target)) return false;
		const one = target.getBoundingClientRect(),
			two = more.getBoundingClientRect();
		return (
			x >= Math.min(one.left, two.left) &&
			x <= Math.max(one.right, two.right) &&
			y >= Math.min(one.top, two.top) &&
			y <= Math.max(one.bottom, two.bottom)
		);
	};
	const lookAt = element => {
		if (!menus || more?.contains(element) || element.closest?.("[data-framey-menu-root]")) return;
		const offering = around(element).filter(({ node, p }) => own(p) && actions(node).length);
		if (more?.getAttribute("aria-expanded") === "true") return; // Its menu is open.
		// Again for the same control, because the page may have changed. A small one in a crowd may
		// have no room; then what is around it may have some.
		const others = offering.length && pressable();
		if (!offering.some(({ node }) => place(node, others))) hide();
	};

	const writes = element => element.matches?.("input:not([type=checkbox]),select,textarea,[contenteditable]");
	const start = () => {
		const listen = (name, fn, capture) => doc.addEventListener(name, fn, capture);
		listen("pointerover", event => onTheWay(event) || lookAt(event.target));
		doc.documentElement.addEventListener("pointerleave", hide);
		listen("scroll", hide, true);
		// What was pressed may have gone, or have other actions now.
		listen("click", () => realm.setTimeout(() => target && !target.isConnected && hide(), 0));
		for (const [name, heard] of [
			["focusin", "onGamepadFocus"],
			["focusout", "onGamepadBlur"],
		])
			listen(name, event => {
				if (more?.contains(event.target)) return;
				for (const { node, p } of around(event.target)) {
					if (typeof p[heard] !== "function" || node.contains(event.relatedTarget)) continue;
					const detail = { button: 0, source: 0 };
					run(p[heard], new realm.CustomEvent("vgp_" + heard.toLowerCase(), { detail }), node);
				}
				if (name === "focusin") lookAt(event.target);
			});
		listen("keydown", event => {
			const number = KEYS[event.key];
			if (!number || event.isComposing || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey)
				return;
			// Arrow keys belong to a field that is being written in. Leaving it with Escape is fine.
			if (number !== KEYS.Escape && writes(event.target)) return;
			if (!press(event.target, number)) return;
			event.preventDefault();
			event.stopPropagation();
		});
		listen("contextmenu", event => {
			const controls = around(event.target);
			if (event.defaultPrevented || !menus || controls.some(({ p }) => p.onContextMenu)) return;
			const nearest = controls.find(({ p }) => own(p));
			if (!nearest || !actions(nearest.node).length) return;
			event.preventDefault();
			lookAt(event.target);
			openActions(nearest.node, nearest.node === target ? more : nearest.node);
		});
	};
	return Object.freeze({
		/* The plugin is drawn in this page from now on. */
		open(page) {
			doc = page;
			more = target = null;
			start();
		},
		/* Whether this handler for a controller is called here. A button that nobody names cannot be offered. */
		hears: (name, p) =>
			name === "onButtonDown"
				? !!menus && !!p.actionDescriptionMap
				: !!menus || !/(Secondary|Options|Menu)Button$/.test(name),
		/* A hook: the ref for the control's element, which is the plugin's own ref as well. */
		useControl(p, ref) {
			let mine;
			try {
				mine = R.useRef(null);
			} catch {
				return ref; // Some bundles ask a control what it draws while nothing is being drawn.
			}
			const set = R.useMemo(
				() => node => {
					mine.current = node;
					if (typeof ref === "function") return ref(node);
					if (ref) ref.current = node;
				},
				[ref],
			);
			R.useLayoutEffect(() => {
				if (mine.current) known.set(mine.current, p);
			});
			return set;
		},
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyButtons };
