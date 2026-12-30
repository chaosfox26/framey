/* Framey's own versions of the buttons, fields and helpers plugins take from @decky/ui. */
const createFrameyDeckyControls = function ({
	React: R,
	realm,
	options,
	provider,
	missing,
	unsupported,
	navigation,
	menus,
	openContextMenu,
	sidebar,
	dialogs,
	routes,
	parts,
	buttons,
}) {
	const h = R.createElement;
	const { addSearch, ...own } = parts || {};
	const children = p => p.children;
	const reported = new Set();
	const reportOnce = name => {
		if (reported.has(name)) return;
		reported.add(name);
		missing(name);
	};
	/* What a renderer can draw of a plugin's children, for a part that does not know their meaning. */
	const drawable = value => {
		if (Array.isArray(value)) return value.map(drawable);
		return typeof value === "function" || (value && typeof value === "object" && !value.$$typeof) ? null : value;
	};
	const standIns = new Map();
	/* Stands in for a control Framey does not have, so only that control is missing and not the
	 * whole page. A function has a lower-case name: nothing can stand in for its answer. */
	const absentControl = key => {
		if (!/^[A-Z][a-z]/.test(key)) return undefined;
		if (!standIns.has(key)) {
			const name = "DFL." + key;
			const draw = (p = {}) => {
				reportOnce(name);
				return h(
					R.Fragment,
					null,
					h("span", { className: "fy-decky-absent", style: { color: "#b5c0cb" } }, "This part is not available here"),
					drawable(p.children),
				);
			};
			const get = (target, part) => {
				if (typeof part === "string" && /^[A-Z]/.test(part)) reportOnce(name + "." + part);
				return target[part];
			};
			standIns.set(key, new Proxy(draw, { get }));
		}
		return standIns.get(key);
	};
	/* The control, or the label of one, that a click started on inside the pressed element. */
	const startedInside = event => {
		for (let node = event.target; node && node !== event.currentTarget; node = node.parentElement)
			if (node.matches?.("button,input,select,textarea,a") || node.control) return node;
		return null;
	};
	// Steam presses a control with its A button; here that is a click, Enter or Space.
	const pressed = new WeakSet();
	const pressOf = p => {
		const click = typeof p.onClick === "function",
			handler = click ? p.onClick : [p.onActivate, p.onOKButton].find(value => typeof value === "function");
		if (!handler) return undefined;
		return event => {
			const inside = startedInside(event);
			// The browser clicks a label's control next, and that click arrives here as well.
			if (inside?.control && !inside.control.disabled) return;
			// Clicks travel outwards, but Steam presses only the innermost control.
			if (!click && (pressed.has(event) || inside)) return;
			pressed.add(event);
			handler(event);
		};
	};
	const gamepadOnly =
		/^on(Cancel|CancelButton|SecondaryButton|OptionsButton|MenuButton|ButtonDown|ButtonUp|Gamepad(Direction|Focus|Blur))$/;
	const pressNames = /^on(Click|Activate|OKButton)$/;
	/* Tells the plugin's author which handlers will never be called. */
	const reportHandlers = (name, p, pressable) => {
		for (const key of Object.keys(p))
			if (
				typeof p[key] === "function" &&
				((gamepadOnly.test(key) && !buttons?.hears(key, p)) || (!pressable && pressNames.test(key)))
			)
				reportOnce("DFL." + name + "." + key);
	};
	/* The ref of a control whose controller buttons work (decky-buttons.js). */
	const useControl = (p, ref) => (buttons ? buttons.useControl(p, ref) : ref);
	const box = (name, tag, className) => p => {
		reportHandlers(name, p);
		return h(tag, { className, style: p.style, ref: useControl(p) }, children(p));
	};
	const pageProperty =
		/^(id|title|role|tabIndex|hidden|dir|lang|draggable|data-.*|aria-.*|on(Focus|Blur|Mouse|Pointer|Key|Touch|Drag|Drop|Wheel|Scroll|ContextMenu|DoubleClick)\w*)$/;
	/* The properties a control shares with the page element that draws it. */
	const shared = (name, p, className) => {
		const result = { style: p.style, className: [className, p.className].filter(Boolean).join(" ") || undefined };
		reportHandlers(name, p, true);
		for (const key of Object.keys(p)) if (pageProperty.test(key)) result[key] = p[key];
		return result;
	};
	/* Makes a plain element work as a button, for pointers and keyboards alike. */
	const pressable = (p, properties) => {
		const press = pressOf(p);
		if (!press || p.disabled) return properties;
		return {
			...properties,
			role: properties.role ?? "button",
			tabIndex: properties.tabIndex ?? 0,
			onClick: press,
			onKeyDown(event) {
				properties.onKeyDown?.(event);
				if (event.target !== event.currentTarget || event.defaultPrevented || !["Enter", " "].includes(event.key))
					return;
				event.preventDefault();
				press(event);
			},
		};
	};
	const Focusable = R.forwardRef((p, ref) =>
		h("div", { ...pressable(p, shared("Focusable", p, "fy-decky-focusable")), ref: useControl(p, ref) }, p.children),
	);
	const Field = R.forwardRef((p, ref) =>
		h(
			// A label passes its clicks to the control inside it, so a pressable field is not one.
			pressOf(p) ? "div" : "label",
			{ ...pressable(p, shared("Field", p, "fy-decky-field")), ref: useControl(p, ref) },
			p.icon,
			h("span", null, p.label),
			p.children,
			p.description ? h("small", null, p.description) : null,
		),
	);
	const label = (name, p, control, ref) => {
		reportHandlers(name, p);
		return h(
			"label",
			{ className: "fy-decky-field", style: p.style, ref: ref ?? useControl(p) },
			h("span", null, p.label),
			control,
			p.description ? h("small", null, p.description) : null,
		);
	};
	// Some bundles inspect .render on controls, which forwardRef provides.
	const button = R.forwardRef((p, ref) =>
		h(
			"button",
			{
				title: p.description,
				...shared("Button", p),
				type: "button",
				disabled: p.disabled,
				onClick: pressOf(p),
				ref: useControl(p, ref),
			},
			p.children ?? p.label,
		),
	);
	const dropdown = p => {
		const ref = useControl(p); // Up here, because a hook has to run at every drawing, with a label or without.
		const values = p.rgOptions || p.options || [];
		const selected = p.selectedOption?.data ?? p.selectedOption;
		// Options are told apart by position: their data may be objects that all print alike.
		let position = values.findIndex(item => item.data === selected);
		if (position < 0 && selected != null && typeof selected !== "object")
			position = values.findIndex(item => String(item.data) === String(selected));
		const select = h(
			"select",
			{
				disabled: p.disabled,
				ref: p.label ? undefined : ref,
				value: position < 0 ? "" : String(position),
				onChange: event => p.onChange?.(values[Number(event.target.value)]),
			},
			...values.map((item, index) =>
				h(
					"option",
					{ key: index, value: String(index), disabled: item.disabled },
					typeof item.label === "string" ? item.label : String(item.data),
				),
			),
		);
		if (p.label) return label("Dropdown", p, select, ref);
		reportHandlers("Dropdown", p);
		return select;
	};
	const classes = new Proxy({}, { get: (_, key) => "fy-decky-" + String(key) });
	const dfl = {
		definePlugin: factory => {
			if (typeof factory !== "function") throw new TypeError("Plugin factory required");
			return factory;
		},
		PanelSection: p => {
			reportHandlers("PanelSection", p);
			return h(
				"section",
				{ className: "fy-decky-section", style: p.style, ref: useControl(p) },
				p.title ? h("h2", null, p.title) : null,
				p.children,
			);
		},
		PanelSectionRow: box("PanelSectionRow", "div", "fy-decky-row"),
		Toggle: p => {
			reportHandlers("Toggle", p);
			return h("input", {
				type: "checkbox",
				checked: !!p.value,
				disabled: p.disabled,
				ref: useControl(p, p.navRef),
				"aria-label": p["aria-label"],
				className: p.className,
				style: p.style,
				onChange: event => {
					if (!p.disabled) p.onChange?.(event.target.checked);
				},
			});
		},
		ToggleField: p =>
			label(
				"ToggleField",
				p,
				h("input", {
					type: "checkbox",
					checked: !!p.checked,
					disabled: p.disabled,
					onChange: event => p.onChange?.(event.target.checked),
				}),
			),
		Dropdown: dropdown,
		DropdownItem: dropdown,
		Button: button,
		ButtonItem: button,
		DialogButton: button,
		DialogButtonPrimary: button,
		DialogButtonSecondary: button,
		...own,
		...(menus
			? {
					Menu: menus.Menu,
					MenuGroup: menus.MenuGroup,
					MenuItem: menus.MenuItem,
					MenuSeparator: menus.MenuSeparator,
					gamepadContextMenuClasses: classes,
					showContextMenu: openContextMenu,
				}
			: {}),
		...(sidebar ? { SidebarNavigation: sidebar.SidebarNavigation } : {}),
		...dialogs,
		Field,
		Focusable,
		Marquee: box("Marquee", "div", "fy-decky-marquee"),
		ScrollPanel: box("ScrollPanel", "div", "fy-decky-scroll"),
		ScrollPanelGroup: box("ScrollPanelGroup", "div", "fy-decky-scroll"),
		TextField: p =>
			label(
				"TextField",
				p,
				h(p.multiline ? "textarea" : "input", {
					type: p.bIsPassword ? "password" : p.type || "text",
					value: p.value ?? "",
					disabled: p.disabled,
					placeholder: p.placeholder,
					onChange: p.onChange,
					onFocus: p.onFocus,
					onBlur: p.onBlur,
					onKeyDown: p.onKeyDown,
				}),
			),
		SliderField: p =>
			label(
				"SliderField",
				p,
				h("input", {
					type: "range",
					min: p.min,
					max: p.max,
					step: p.step,
					value: p.value,
					disabled: p.disabled,
					onChange: event => p.onChange?.(Number(event.target.value)),
				}),
			),
		// Native timer conversion applies unchanged. Owned timer cleanup deliberately
		// leaves outstanding/post-disposal waits pending, without retry-triggering rejections.
		sleep: milliseconds => new realm.Promise(fulfil => realm.setTimeout(fulfil, milliseconds)),
		joinClassNames: (...classes) => classes.join(" "),
		Spinner: p =>
			h(
				"svg",
				{
					...p,
					viewBox: p.viewBox || "0 0 24 24",
					width: p.width ?? 24,
					height: p.height ?? 24,
					role: p.role || "status",
					"aria-label": p["aria-label"] || "Loading",
					className: ["fy-decky-spinner", p.className].filter(Boolean).join(" "),
				},
				h("circle", {
					cx: 12,
					cy: 12,
					r: 9,
					fill: "none",
					stroke: "currentColor",
					strokeWidth: 3,
					strokeLinecap: "round",
					strokeDasharray: "42 18",
				}),
			),
		SteamSpinner: () => h("span", { role: "status", "aria-label": "Loading" }, "Loading…"),
		staticClasses: classes,
		appDetailsClasses: new Proxy(
			{},
			{
				get: (_, key) => {
					missing("Steam.appDetailsClasses." + String(key));
					return undefined;
				},
			},
		),
		appDetailsHeaderClasses: new Proxy(
			{},
			{
				get: (_, key) => {
					missing("Steam.appDetailsHeaderClasses." + String(key));
					return undefined;
				},
			},
		),
		Navigation: provider("Navigation", options.router ? options.router.Navigation : navigation),
		Router: new Proxy(options.router || navigation, {
			get(target, key) {
				if (key in target) return target[key];
				missing("Router." + String(key));
				return undefined;
			},
		}),
		findModuleExport: predicate => {
			if (options.modules?.findModuleExport) return options.modules.findModuleExport(predicate);
			missing("modules.findModuleExport");
			return undefined;
		},
		findModuleChild: predicate => {
			if (options.modules?.findModuleChild) return options.modules.findModuleChild(predicate);
			missing("modules.findModuleChild");
			return undefined;
		},
		useLocation: () => {
			if (options.router?.useLocation) return options.router.useLocation();
			if (routes) return routes.current().location;
			return unsupported("router.useLocation");
		},
		useParams: () => {
			if (options.router?.useParams) return options.router.useParams();
			if (routes) return routes.current().params;
			missing("router.useParams");
			return {};
		},
		...options.pages?.parts, // Inside Steam: what changes Steam's own pages.
	};
	addSearch?.(dfl);
	const asTheyAre = [
		menus?.Menu,
		menus?.MenuGroup,
		menus?.MenuItem,
		sidebar?.SidebarNavigation,
		parts?.useQuickAccessVisible,
		parts?.ErrorBoundary,
	];
	return provider("DFL", dfl, false, asTheyAre, absentControl);
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyControls };
