/* Framey-owned context menus: Menu, MenuGroup, MenuItem, MenuSeparator, and whatever else a plugin puts between them.
 * This helper never discovers or closes Steam UI. Native menu ownership is local
 * to this factory. What is no menu, and creation options, are refused openly.
 */
const createFrameyDeckyMenus = function (options) {
	"use strict";
	/* page(): the document the plugin is drawn in now, or null while none is open. line: what draws a line in a menu of
	 * Steam's, or nothing where a plugin cannot get into one. outside: from decky-routes.js, for a menu that a plugin inside
	 * Steam opens without a page of its own. buttons(): decky-buttons.js, for the controller's buttons on a line. */
	const { page, outside, React: R, ReactDOM, onUnsupported, onError, onChange, line, buttons } = options || {};
	if (
		typeof page !== "function" ||
		typeof R?.createElement !== "function" ||
		typeof ReactDOM?.createRoot !== "function"
	)
		throw new TypeError("Framey menus require a page and the independent view runtime");
	const h = R.createElement,
		Context = R.createContext(null),
		GroupOff = R.createContext(false),
		unavailable = new Set();
	let current = null,
		generation = 0,
		disposed = false,
		style = null;
	const status = () => ({
		scope: "framey-transient-only",
		steamSideMenus: false,
		openCount: current?.open ? 1 : 0,
		disposed,
		unsupported: [...unavailable].sort(),
	});
	const report = error => {
		if (typeof onError === "function") onError(error);
		else throw error;
	};
	const publish = () => {
		if (typeof onChange === "function") onChange(status());
	};
	const unsupported = name => {
		const capability = "menus." + name;
		unavailable.add(capability);
		if (typeof onUnsupported === "function") onUnsupported(capability);
		throw new Error("Framey menus: unsupported " + capability);
	};
	const active = () => {
		if (disposed) throw new Error("Framey menus disposed");
	};
	const invoke = (fn, event) => {
		if (!fn) return;
		try {
			const result = fn(event);
			if (result && typeof result.then === "function") Promise.resolve(result).catch(report);
		} catch (error) {
			report(error);
		}
	};
	const HEARD = ["onSecondaryButton", "onOptionsButton", "onMenuButton", "onButtonDown", "onButtonUp"],
		FOCUS = ["onGamepadFocus", "onGamepadBlur"];
	const keys = () => buttons?.();
	/* In a menu B closes it, whatever the plugin wants of B. */
	const heardOf = (props, disabled) => ({
		...props,
		disabled: !!disabled,
		onCancel: undefined,
		onCancelButton: undefined,
	});
	const useKeys = (p, ref) => (keys() ? keys().useControl(p, ref) : ref);
	/* Handlers that Framey never calls. They are listed for the plugin's author, and the menu opens all the same. */
	function noteHandlers(name, props, called) {
		for (const key of Object.keys(props)) {
			const capability = "menus." + name + "." + key;
			if (typeof props[key] !== "function" || called.includes(key) || unavailable.has(capability)) continue;
			if (keys() && (HEARD.includes(key) || FOCUS.includes(key))) continue;
			unavailable.add(capability);
			if (typeof onUnsupported === "function") onUnsupported(capability);
		}
	}
	/* A menu, or a part of the plugin's own that draws one. */
	function validate(element) {
		if (!R.isValidElement(element) || typeof element.type === "string" || element.type === R.Fragment)
			unsupported("element");
		if (element.ref != null) unsupported("element");
	}
	function closedPage() {
		if (!outside?.refused("menus.closedPage")) unsupported("closedPage");
	}
	function anchorNode(parent) {
		if (parent == null || parent === page().defaultView) return null;
		if (
			parent.ownerDocument !== page() ||
			parent.nodeType !== 1 ||
			!parent.isConnected ||
			typeof parent.getBoundingClientRect !== "function"
		)
			unsupported("anchor");
		return parent;
	}
	function close(record, restore = true) {
		if (!record?.open) return false;
		record.open = false;
		for (const off of record.listeners.splice(0)) off();
		let failure;
		try {
			record.root?.unmount();
		} catch (error) {
			failure = error;
		}
		record.root = null;
		record.container?.remove();
		record.container = null;
		if (record.anchorAttributes) {
			for (const [name, value] of record.anchorAttributes) {
				if (value === null) record.anchor.removeAttribute(name);
				else record.anchor.setAttribute(name, value);
			}
			record.anchorAttributes = null;
		}
		if (restore && record.returnFocus?.isConnected && typeof record.returnFocus.focus === "function")
			record.returnFocus.focus({ preventScroll: true });
		publish();
		if (failure) report(failure);
		return true;
	}
	function expire(record) {
		record.expired = true;
		close(record, false);
	}
	function usable(record) {
		if (!record?.open) return false;
		if (
			!record.container?.isConnected ||
			(record.anchor && !record.anchor.isConnected) ||
			(record.owner && (!record.owner.isConnected || !record.owner.open)) ||
			(record.returnFocus && !record.returnFocus.isConnected)
		) {
			expire(record);
			return false;
		}
		return true;
	}
	function cancel(record, event, restore = true) {
		if (usable(record) && close(record, restore)) invoke(record.menu.onCancel, event);
	}
	/* Around what a plugin wants to see as a menu. It says when that was drawn: Framey's own drawing does it at once, and
	 * Steam's a moment after it was asked. */
	function Drawn({ record, children }) {
		R.useLayoutEffect(() => {
			record.drawn = true;
			if (!record.late || !record.open) return; // Whoever asked looks for itself, or has closed it again.
			try {
				settle(record);
			} catch (error) {
				report(error);
			}
		}, []);
		return h(Context.Provider, { value: record }, children);
	}
	function Menu(props) {
		const record = R.useContext(Context);
		if (!record) return unsupported("Menu.outsideContext");
		record.menu = props;
		const ref = useKeys(heardOf(props));
		noteHandlers("Menu", props, ["onCancel"]);
		const name = typeof props.label === "string" ? props.label.trim() : "";
		return h(
			"div",
			{ role: "menu", id: record.id, "aria-label": name || "Menu", tabIndex: -1, className: "fy-decky-menu", ref },
			props.label ? h("div", { className: "fy-decky-menu-label" }, props.label) : null,
			props.children,
			h(
				"button",
				{
					type: "button",
					role: "menuitem",
					className: "fy-decky-menu-cancel",
					onClick: event => cancel(record, event),
				},
				props.cancelText ?? "Cancel",
			),
		);
	}
	/* One line that can be chosen. What the controller's other buttons do on it has words in the line under the window. For
	 * the pointer a small button beside it shows the same actions by name, under the line and in the same menu. */
	function Line({ record, props, disabled, words, ...button }) {
		const [open, setOpen] = R.useState(false),
			own = R.useRef(null),
			heard = heardOf(props, disabled),
			ref = useKeys(heard, own),
			offers = disabled ? [] : (keys()?.offers(heard) ?? []);
		R.useLayoutEffect(() => {
			if (!open) return;
			position(record); // It has grown.
			own.current.parentElement.lastElementChild.scrollIntoView?.({ block: "nearest" }); // In a long menu, too.
		}, [open]);
		const item = h(
			"button",
			{ ...button, type: "button", role: "menuitem", disabled: !!disabled, "aria-disabled": !!disabled, ref },
			words,
		);
		if (!offers.length) return item;
		const called = keys().wordsOf(words).trim();
		const choose = number => {
			if (!usable(record)) return;
			setOpen(false);
			own.current.focus({ preventScroll: true });
			keys().press(own.current, number);
		};
		return h(
			"div",
			{ role: "none", className: "fy-decky-menu-line" },
			item,
			h(
				"button",
				{
					type: "button",
					className: "fy-decky-menu-more",
					tabIndex: -1, // With the controller they are pressed themselves.
					title: "More actions",
					"aria-label": "More actions" + (called && ": " + called),
					"aria-expanded": open,
					onClick: () => setOpen(!open),
				},
				"•••",
			),
			open &&
				offers.map(({ number, label }) =>
					h(
						"button",
						{
							key: number,
							type: "button",
							role: "menuitem",
							className: "fy-decky-menu-action",
							onClick: () => choose(number),
						},
						label,
					),
				),
		);
	}
	/* Steam opens a group as a second menu. Here its items stand under its name in the same one. A name that the
	 * controller's buttons do something with is a line itself. Its items do not pass their buttons on to it, as in Steam. */
	function MenuGroup(props) {
		const off = R.useContext(GroupOff) || !!props.disabled,
			record = R.useContext(Context),
			group = R.useRef(null);
		if (!record) return unsupported("MenuGroup.outsideContext");
		noteHandlers("MenuGroup", props, []);
		const enter = () =>
			group.current.querySelectorAll("[role=menuitem]:enabled:not(.fy-decky-menu-action)")[1]?.focus();
		const acts = keys() && !off && HEARD.some(key => typeof props[key] === "function");
		return h(
			"div",
			{ role: "group", "aria-label": props.label, className: props.className, ref: group },
			acts
				? h(Line, { record, props, className: "fy-decky-menu-label", onClick: enter, words: props.label })
				: h("div", { className: "fy-decky-menu-label" }, props.label),
			h(GroupOff.Provider, { value: off }, props.children),
		);
	}
	function MenuSeparator() {
		return h("div", { role: "separator", className: "fy-decky-ContextMenuSeparator" });
	}
	function MenuItem(props) {
		const record = R.useContext(Context),
			disabled = R.useContext(GroupOff) || props.disabled;
		if (!record) {
			const otherwise = () => unsupported("MenuItem.outsideContext");
			return line ? h(line, { ...props, otherwise }) : otherwise();
		}
		noteHandlers("MenuItem", props, ["onClick", "onSelected", "onMouseEnter"]);
		return h(Line, {
			record,
			props,
			disabled,
			words: props.children,
			"aria-current": props.selected ? "true" : undefined,
			className: props.tone === "destructive" ? "fy-decky-menu-destructive" : undefined,
			onMouseEnter: props.onMouseEnter,
			onClick: event => {
				if (disabled || !usable(record) || !close(record)) return;
				invoke(props.onClick, event);
				invoke(props.onSelected, event);
			},
		});
	}
	function installStyle(document) {
		if (style?.ownerDocument === document) return;
		style = document.createElement("style");
		style.setAttribute("data-framey-menu-style", "");
		style.textContent = `
[data-framey-menu-root]{position:fixed;z-index:2147483000;width:max-content;max-width:calc(100vw - 16px);color:#edf4fa;font:400 14px/1.4 system-ui,sans-serif;color-scheme:dark}
.fy-decky-menu{box-sizing:border-box;min-width:min(220px,calc(100vw - 16px));max-width:calc(100vw - 16px);max-height:calc(100vh - 16px);overflow:auto;overflow-wrap:anywhere;padding:6px;background:#182330;border-radius:8px;box-shadow:0 8px 28px rgb(0 0 0 / .5);scrollbar-color:#738b9e #182330}
.fy-decky-menu-label{padding:8px 10px;color:#b8c9d7;font-weight:600}
.fy-decky-menu [role=menuitem]{box-sizing:border-box;display:block;width:100%;min-height:40px;padding:8px 10px;border:0;border-radius:4px;background:transparent;color:inherit;font:inherit;text-align:left;white-space:normal;overflow-wrap:anywhere;cursor:pointer}
.fy-decky-menu [role=menuitem]:hover:enabled{background:#2a3d4f}
.fy-decky-menu [role=menuitem]:focus-visible{outline:2px solid #89caff;outline-offset:-2px;background:#2a3d4f}
.fy-decky-menu [role=menuitem]:disabled{color:#90a5b7;cursor:default}
.fy-decky-menu [aria-current]{font-weight:600;box-shadow:inset 3px 0 #89caff}
.fy-decky-menu .fy-decky-menu-destructive{color:#ffb3a8}
.fy-decky-menu [role=menuitem].fy-decky-menu-label{color:#b8c9d7;font-weight:600}
.fy-decky-menu-line{display:flex;flex-wrap:wrap}
.fy-decky-menu-line>[role=menuitem]:first-child{flex:1;width:auto;min-width:0}
.fy-decky-menu .fy-decky-menu-more{flex:none;width:48px;min-height:48px;padding:0;border:0;border-radius:4px;background:transparent;color:#b8c9d7;font:700 12px/1 system-ui;cursor:pointer}
.fy-decky-menu .fy-decky-menu-more:hover,.fy-decky-menu .fy-decky-menu-more[aria-expanded=true]{background:#2a3d4f}
.fy-decky-menu [role=menuitem].fy-decky-menu-action{padding-left:28px}
.fy-decky-menu .fy-decky-ContextMenuSeparator{height:1px;margin:6px 10px;background:#52687b}
.fy-decky-menu .fy-decky-menu-cancel{margin-top:6px;color:#b8c9d7}
.fy-decky-menu ::selection{background:#376a91;color:#fff}
`;
		document.head.append(style);
	}
	function position(record) {
		if (!record.open) return;
		const realm = record.container.ownerDocument.defaultView;
		const width = realm.innerWidth,
			height = realm.innerHeight,
			margin = 8;
		const anchor = record.anchor?.getBoundingClientRect() ?? record.over;
		const bounds = record.container.getBoundingClientRect();
		let left = anchor ? anchor.left : margin,
			top = anchor ? anchor.bottom + 4 : margin;
		if (anchor && top + bounds.height > height - margin) top = anchor.top - bounds.height - 4;
		left = Math.max(margin, Math.min(left, width - bounds.width - margin));
		top = Math.max(margin, Math.min(top, height - bounds.height - margin));
		record.container.style.left = left + "px";
		record.container.style.top = top + "px";
	}
	function show(record) {
		active();
		if (current !== record || record.generation !== generation || record.expired)
			throw new Error("Framey menus: stale handle generation");
		if (
			(record.owner && (!record.owner.isConnected || !record.owner.open)) ||
			(record.returnFocus && !record.returnFocus.isConnected)
		) {
			expire(record);
			throw new Error("Framey menus: stale menu owner");
		}
		if (record.open) {
			usable(record);
			return;
		}
		if (record.anchor) anchorNode(record.anchor);
		const document = record.over === undefined ? page() : outside.place();
		if (!document) return closedPage();
		installStyle(document);
		const container = document.createElement("div");
		container.setAttribute("data-framey-menu-root", "");
		container.style.left = "8px";
		container.style.top = "8px";
		// A body child is inert under a modal top layer. Keep the menu in its
		// native dialog owner while retaining viewport-based fixed positioning.
		(record.owner || document.body).append(container);
		Object.assign(record, { container, open: true, listeners: [], menu: null, drawn: false, late: false });
		try {
			if (record.anchor) {
				record.anchorAttributes = ["aria-haspopup", "aria-expanded", "aria-controls"].map(name => [
					name,
					record.anchor.getAttribute(name),
				]);
				record.anchor.setAttribute("aria-haspopup", "menu");
				record.anchor.setAttribute("aria-expanded", "true");
				record.anchor.setAttribute("aria-controls", record.id);
			}
			record.root = ReactDOM.createRoot(container);
			record.root.render(h(Drawn, { record }, record.element));
		} catch (error) {
			abandon(record);
			throw error;
		}
		if (record.drawn) settle(record);
		else record.late = true;
	}
	/* Takes away a menu that could not open. What went wrong is for whoever asked. */
	function abandon(record) {
		try {
			close(record, false);
		} catch {
			/* Preserve initial rendering errors for the host load path. */
		}
	}
	/* The menu stands in the page: puts it in its place, gives it the focus and listens. */
	function settle(record) {
		const { container } = record,
			document = container.ownerDocument,
			realm = document.defaultView;
		try {
			if (!record.menu) unsupported("element");
			if (!usable(record)) return;
			position(record);
			const listen = (target, name, callback, capture = false) => {
				target.addEventListener(name, callback, capture);
				record.listeners.push(() => target.removeEventListener(name, callback, capture));
			};
			const enabled = () => [...container.querySelectorAll('[role="menuitem"]')].filter(item => !item.disabled);
			listen(
				document,
				"pointerdown",
				event => {
					if (!container.contains(event.target)) cancel(record, event, false);
				},
				true,
			);
			listen(
				document,
				"focusin",
				event => {
					if (!container.contains(event.target)) cancel(record, event, false);
				},
				true,
			);
			listen(
				document,
				"keydown",
				event => {
					if (!usable(record)) return;
					if (event.key === "Escape") {
						event.preventDefault();
						event.stopPropagation();
						cancel(record, event);
					} else if (event.key === "Tab") cancel(record, event);
					else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
						event.preventDefault();
						event.stopPropagation();
						const items = enabled(),
							index = items.indexOf(document.activeElement);
						const next =
							event.key === "Home"
								? 0
								: event.key === "End"
									? items.length - 1
									: (index + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
						items[next]?.focus();
					}
				},
				true,
			);
			if (record.owner) listen(record.owner, "close", () => expire(record));
			const observer = new realm.MutationObserver(() => {
				usable(record);
			});
			observer.observe(document.documentElement, {
				childList: true,
				subtree: true,
				attributes: true,
				attributeFilter: ["open"],
			});
			record.listeners.push(() => observer.disconnect());
			listen(realm, "resize", () => position(record));
			listen(realm, "scroll", () => position(record), true);
			(enabled()[0] || container.querySelector('[role="menu"]')).focus({ preventScroll: true });
			publish();
		} catch (error) {
			abandon(record);
			throw error;
		}
	}
	function showContextMenu(element, parent, creationOptions = {}) {
		active();
		if (!(outside?.place() ?? page())) {
			closedPage();
			return { Hide() {}, Show() {} };
		}
		validate(element);
		if (!creationOptions || typeof creationOptions !== "object" || Array.isArray(creationOptions))
			unsupported("options");
		for (const key of Object.keys(creationOptions)) unsupported("options." + key);
		const over = outside?.under(parent), // A place in Steam's window, which this menu will stand in front of.
			anchor = over === undefined ? anchorNode(parent) : null,
			returnFocus = anchor || page().activeElement,
			owner = returnFocus?.closest?.("dialog") || null;
		if (owner && !owner.open) unsupported("anchor.closedDialog");
		close(current, false);
		const record = {
			element,
			menu: null,
			anchor,
			over,
			returnFocus,
			owner,
			generation: ++generation,
			id: "framey-menu-" + Math.random().toString(36).slice(2),
			open: false,
			listeners: [],
		};
		current = record;
		show(record);
		return {
			Hide() {
				active();
				if (current !== record || record.generation !== generation)
					throw new Error("Framey menus: stale handle generation");
				close(record);
			},
			Show() {
				show(record);
			},
		};
	}
	return {
		Menu,
		MenuGroup,
		MenuItem,
		MenuSeparator,
		showContextMenu,
		status,
		closeAll() {
			active();
			return close(current) ? 1 : 0;
		},
		dispose() {
			if (disposed) return;
			disposed = true;
			generation++;
			try {
				close(current, false);
			} finally {
				current = null;
				style?.remove();
				style = null;
				publish();
			}
		},
	};
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyDeckyMenus };
