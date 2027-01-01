/* What a controller's buttons do on a plugin's page. A press of Steam's comes from fy-move.js, the only one that listens
 * to Steam: A, B, the shoulder buttons and the directions as keys, the others through this page's door,
 * `document.frameyButtons`. On a keyboard X, Y, M and V are the buttons of those names. For the pointer, the control that
 * is pointed at shows a small button, which lists its actions by name. */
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
	const KEYS = {
			Enter: 1,
			Escape: 2,
			PageUp: 5,
			PageDown: 6,
			ArrowUp: 9,
			ArrowDown: 10,
			ArrowLeft: 11,
			ArrowRight: 12,
		},
		LETTERS = { x: 3, y: 4, v: 13, m: 14 },
		OK = 1,
		BACK = 2;
	const isWay = number => number >= KEYS.ArrowUp && number <= KEYS.ArrowRight;
	const known = new WeakMap(); // Which element was drawn with which properties.
	const handler = (p, names) => names.map(name => p[name]).find(value => typeof value === "function");

	/* The words in what a plugin gives to be drawn. decky-controls.js has the same: each of the two stands alone. */
	const wordsOf = value => {
		if (typeof value === "string" || typeof value === "number") return String(value);
		if (Array.isArray(value)) return value.map(wordsOf).join("");
		return value?.props ? wordsOf(value.props.children) : "";
	};
	const MENU = "[data-framey-menu-root]";
	/* The controls from an element outwards, nearest first. A menu stands for itself: what is behind it hears nothing. */
	const around = element => {
		const found = [];
		for (let node = element; node && !node.matches(MENU); node = node.parentElement) {
			const p = known.get(node);
			if (p && !p.disabled) found.push({ node, p });
		}
		return found;
	};
	const run = (fn, event, node) => {
		Object.defineProperty(event, "currentTarget", { value: node, configurable: true });
		try {
			const answer = fn(event);
			if (typeof answer?.then === "function") realm.Promise.resolve(answer).catch(onError);
			return answer;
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
	const press = (element, number, repeat = false) => {
		const detail = { button: number, is_repeat: repeat, source: 0 },
			named = isWay(number) ? ["onGamepadDirection"] : BUTTONS.find(each => each.number === number)?.handlers;
		const done =
			tell(element, "vgp_onbuttondown", ["onButtonDown"], detail) ||
			(!!named && tell(element, "vgp_onaction", named, detail));
		tell(element, "vgp_onbuttonup", ["onButtonUp"], detail);
		return done;
	};
	/* What the buttons but A do here: [{ number, label }], without a label where the plugin gives no words. */
	const waiting = element => waitingIn(around(element));
	const waitingIn = all => {
		const listens = all.some(({ p }) => handler(p, ["onButtonDown"])),
			labels = new Map(),
			taken = new Set(), // The buttons that a part further in waits for already,
			others = new Set(); // and so from here outwards the words are for another action.
		const name = (number, value) => {
			const words = wordsOf(value).trim();
			if (words && !labels.has(number) && !others.has(number)) labels.set(number, words);
		};
		for (const { p } of all) {
			for (const { number, handlers } of BUTTONS)
				if (handler(p, handlers)) (taken.has(number) ? others : taken).add(number);
			const map = p.actionDescriptionMap;
			for (const [number, value] of Object.entries(map && typeof map === "object" ? map : {})) name(+number, value);
			for (const { number, words } of BUTTONS) name(number, p[words]);
		}
		const found = BUTTONS.filter(({ handlers }) => all.some(({ p }) => handler(p, handlers))).map(({ number }) => ({
			number,
			label: labels.get(number),
		}));
		// What only onButtonDown waits for is known when the plugin says what it does.
		if (listens)
			for (const [number, label] of labels)
				if (number !== OK && !found.some(each => each.number === number)) found.push({ number, label });
		return found;
	};
	/* Each with a name, for a list that a person chooses from. */
	const byName = found =>
		found.map(({ number, label }) => ({ number, label: label ?? BUTTONS.find(each => each.number === number).name }));
	/* The actions a person can choose here: [{ number, label }]. */
	const actions = element => byName(waiting(element));
	/* The plugin's words for a press on A. "": it wants none. Null: it says nothing about what A does right here. */
	const okWords = element => {
		if (!isPressed(element)) return null;
		for (const { node, p } of around(element)) {
			const said = p.onOKActionDescription ?? p.actionDescriptionMap?.[OK];
			// A plain button inside a part has its own meaning.
			if (node !== element && element.matches("button,a[href]")) return null;
			if (said !== undefined && said !== null) return wordsOf(said).trim();
			if (handler(p, ["onClick", "onActivate", "onOKButton"])) return null;
		}
		return null;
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
		if (!menus || more?.contains(element) || element.closest?.(MENU)) return;
		const offering = around(element).filter(({ node, p }) => own(p) && actions(node).length);
		if (more?.getAttribute("aria-expanded") === "true") return; // Its menu is open.
		// Again for the same control, because the page may have changed. A small one in a crowd may
		// have no room; then what is around it may have some.
		const others = offering.length && pressable();
		if (!offering.some(({ node }) => place(node, others))) hide();
	};

	const writes = element => element.matches?.("input:not([type=checkbox]),select,textarea,[contenteditable]");
	/* Whether a letter may mean itself here. A slider has no use for one. */
	const takesLetters = element => {
		while (element.shadowRoot?.activeElement) element = element.shadowRoot.activeElement;
		return (
			element.isContentEditable ||
			element.ownerDocument.designMode === "on" ||
			element.localName?.includes("-") ||
			(writes(element) && !element.matches("[type=range],[type=radio],[type=button],[type=color],[type=file]"))
		);
	};

	/* What a press does here, as far as the plugin has words for it, A and B included. With `keys` only what a keyboard
	 * can do from here: in a field a letter types, and Page Up belongs to the field. */
	const named = (element, keys = false) => {
		const ok = okWords(element),
			own = number =>
				Object.values(LETTERS).includes(number) ? takesLetters(element) : number !== BACK && writes(element),
			others = waiting(element).filter(({ number, label }) => label && !(keys && own(number)));
		return ok === null ? others : [{ number: OK, label: ok }, ...others];
	};

	/* Whether the keys or the stick are used now, and not the pointer. Framey's window says it on its first element
	 * (fy-move.js). */
	const byKeys = () => doc.defaultView?.frameElement?.ownerDocument.documentElement.dataset.fyBy === "keys";
	/* The browser draws no ring for a focus that came with the controller. So this page is told, too, who is at work,
	 * and decky-frame.js draws it. */
	const showRing = () => {
		const root = doc.documentElement;
		if (byKeys()) root.dataset.fyBy = "keys";
		else delete root.dataset.fyBy;
	};
	let walked = false; // Whether Tab brought the focus here, and the pointer has rested since.
	/* What a button is meant for: what the pointer is on while it is used, otherwise what has the focus. Tab is the
	 * browser's own, so fy-move.js does not know of it. */
	const marked = focused => {
		if (byKeys() || walked || doc.querySelector(MENU)) return focused;
		const under = [...doc.querySelectorAll(":hover")].pop();
		return (under && under === more ? target : under) || focused;
	};
	const AGAIN = 500; // So long the same button is still meant for what it was pressed on.
	let latest = null; // The last press that was no direction: { number, element, when, done }.
	/* One press as it comes in, from the controller or a key. Says whether the page has dealt with it. */
	const hear = (element, number, repeat) => {
		if (isWay(number)) {
			latest = null;
			return press(element, number, repeat);
		}
		const same = latest?.number === number ? latest : null;
		if (repeat) return !!same?.done; // Held: it counts once.
		const when = realm.performance.now(),
			acts = number !== OK && number !== BACK;
		// The row it was pressed on is gone, and another one has been marked since. Nobody meant that one yet.
		if (acts && same && !same.element.isConnected && when - same.when < AGAIN) return true;
		// A plugin that names a button has dealt with it, though its onButtonDown does not say so.
		const known = acts && waiting(element).some(each => each.number === number && each.label);
		const mine = (latest = { number, element, when, done: known });
		mine.done = press(element, number) || known;
		return mine.done;
	};
	/* The panel and a page of the plugin's own in Steam can be open both. The small button stands where the person is. */
	const turnTo = page => {
		if (doc === page) return;
		more?.remove();
		more = target = null;
		doc = page;
		walked = false;
	};
	const watching = new WeakMap(); // For each page, who wants to know when a control on it was drawn anew.
	const doorOf = page =>
		Object.freeze({
			press(number, repeat = false) {
				turnTo(page);
				return hear(marked(page.activeElement || page.body), number, repeat);
			},
			named,
			watch(fn) {
				watching.get(page).add(fn);
				return () => watching.get(page).delete(fn);
			},
		});
	const start = () => {
		const page = doc;
		const here = fn => event => {
			turnTo(page);
			fn(event);
		};
		const listen = (name, fn, capture) => page.addEventListener(name, here(fn), capture);
		// A button of the controller comes as a key, also when the focus stays where a click has put it. Shown only after
		// the key has gone its way: fy-move.js takes a page that changes under an arrow for one that has used it.
		listen("keydown", () => realm.setTimeout(() => doc === page && showRing(), 0), true);
		listen("pointerover", event => onTheWay(event) || lookAt(event.target));
		doc.documentElement.addEventListener("pointerleave", hide);
		listen("scroll", hide, true);
		for (const name of ["pointermove", "pointerdown"])
			listen(
				name,
				() => {
					walked = false;
					if (doc.documentElement.dataset.fyBy) showRing();
				},
				true,
			);
		// What was pressed may have gone, or have other actions now.
		listen("click", () => realm.setTimeout(() => target && !target.isConnected && hide(), 0));
		for (const [name, heard] of [
			["focusin", "onGamepadFocus"],
			["focusout", "onGamepadBlur"],
		])
			listen(name, event => {
				if (name === "focusin") showRing();
				if (more?.contains(event.target)) return;
				for (const { node, p } of around(event.target)) {
					if (typeof p[heard] !== "function" || node.contains(event.relatedTarget)) continue;
					const detail = { button: 0, source: 0 };
					run(p[heard], new realm.CustomEvent("vgp_" + heard.toLowerCase(), { detail }), node);
				}
				if (name !== "focusin") return;
				walked = event.target.matches(":focus-visible");
				lookAt(event.target);
			});
		const key = event => {
			const letter = LETTERS[event.key?.toLowerCase()],
				number = letter ?? KEYS[event.key];
			// Enter is asked about on its way in: a part that is pressed with it would have used it by then.
			if (!number || (number === OK) !== (event.eventPhase === 1)) return;
			if (event.isComposing || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
			// Arrow keys belong to a field that is being written in. Leaving it with Escape is fine.
			if (letter ? takesLetters(event.target) : number !== BACK && writes(event.target)) return;
			if (!hear(letter ? marked(event.target) : event.target, number, event.repeat)) return;
			event.preventDefault();
			event.stopPropagation();
		};
		listen("keydown", key, true);
		listen("keydown", key);
		listen("contextmenu", event => {
			const controls = around(event.target);
			// The lines of a menu have their own small buttons, see decky-menus.js.
			if (event.defaultPrevented || !menus || event.target.closest(MENU)) return;
			if (controls.some(({ p }) => p.onContextMenu)) return;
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
			turnTo(page);
			latest = null;
			watching.set(page, new Set());
			Object.defineProperty(page, "frameyButtons", { value: doorOf(page), configurable: true });
			start();
		},
		/* For a part that offers its actions itself: which there are, by name, and what a choice does. */
		offers: p => byName(waitingIn([{ p }])),
		press: (element, number) => element.isConnected && press(element, number),
		wordsOf,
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
				watching.get(mine.current?.ownerDocument)?.forEach(fn => fn());
			});
			return set;
		},
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyButtons };
