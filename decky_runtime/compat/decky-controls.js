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
			if (typeof p[key] === "function" && ((gamepadOnly.test(key) && !buttons) || (!pressable && pressNames.test(key))))
				reportOnce("DFL." + name + "." + key);
	};
	/* The ref of a control whose controller buttons work (decky-buttons.js). */
	const useControl = (p, ref) => (buttons ? buttons.useControl(p, ref) : ref);
	/* The words in something a plugin gives to be drawn, for places that take only words. */
	const wordsOf = value => {
		if (typeof value === "string" || typeof value === "number") return String(value);
		if (Array.isArray(value)) return value.map(wordsOf).join("");
		return value?.props ? wordsOf(value.props.children) : "";
	};
	const isNumber = value => typeof value === "number" && Number.isFinite(value);
	const useName = () => {
		try {
			return R.useId();
		} catch {
			return ""; // Some bundles ask a control what it draws while nothing is being drawn.
		}
	};
	const LINES = { standard: "1px", thick: "3px" },
		PADDING = { none: "0", compact: "4px" },
		ROOM = { max: "1 1 60%", fixed: "0 1 48%" };
	const isBelow = p => (p.childrenLayout ?? p.layout) === "below";
	/* The look of a row, from what a plugin says of it. What Framey does not know changes nothing. */
	const row = p => {
		const style = {},
			line = LINES[p.bottomSeparator],
			space = PADDING[p.padding];
		if (line) Object.assign(style, { borderBottom: line + " solid #33465a", paddingBottom: "10px" });
		if (space) Object.assign(style, { marginTop: space, marginBottom: space });
		if (p.indentLevel > 0) style.marginLeft = Math.min(5, p.indentLevel) * 20 + "px";
		if (p.inlineWrap === "keep-inline") style.flexWrap = "nowrap";
		if (p.verticalAlignment === "none") style.alignItems = "flex-start";
		if (isBelow(p) && p.spacingBetweenLabelAndChild === "none") style.rowGap = "0";
		if (p.disabled) style.opacity = 0.6;
		return {
			className: ["fy-decky-field", p.className].filter(Boolean).join(" "),
			title: typeof p.tooltip === "string" ? p.tooltip : undefined,
			style: { ...style, ...(typeof p.style === "object" ? p.style : null) },
		};
	};
	/* What stands beside the words of a row, with the room the plugin asks for. */
	const beside = (p, content) => {
		const room = isBelow(p) ? "1 0 100%" : ROOM[p.childrenContainerWidth];
		if (!room || content == null) return content;
		// One part fills the room, several stand side by side in it.
		const inside =
			R.Children.toArray(content).length > 1
				? { display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: isBelow(p) ? null : "flex-end" }
				: { display: "grid", gridTemplateColumns: "minmax(0, 1fr)" };
		return h("div", { style: { flex: room, minWidth: 0, gap: "8px", ...inside } }, content);
	};
	const title = (p, more) =>
		h(
			"span",
			p.icon ? { style: { display: "inline-flex", alignItems: "center", gap: "8px" } } : null,
			p.icon,
			p.label,
			more,
		);
	const about = p =>
		p.description || p.explainer
			? h("small", null, p.description, p.explainer ? h("div", null, p.explainerTitle, " ", p.explainer) : null)
			: null;
	const box = (name, tag, className) => p => {
		reportHandlers(name, p);
		return h(
			tag,
			{ className: [className, p.className].filter(Boolean).join(" "), style: p.style, ref: useControl(p) },
			children(p),
		);
	};
	const pageProperty =
		/^(id|title|role|tabIndex|hidden|dir|lang|draggable|data-.*|aria-.*|on(Focus|Blur|Mouse|Pointer|Key|Touch|Drag|Drop|Wheel|Scroll|ContextMenu|DoubleClick)\w*)$/;
	/* The properties a control shares with the page element that draws it. */
	const shared = (name, p, className) => {
		const result = { style: p.style, className: [className, p.className].filter(Boolean).join(" ") || undefined };
		reportHandlers(name, p, true);
		for (const key of Object.keys(p)) if (pageProperty.test(key)) result[key] = p[key];
		if (p.focusable === false) result.tabIndex = -1; // The pointer still reaches it.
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
	/* The classes a plugin wants on a part while it, or something in it, has the focus. */
	const useFocusClass = (p, properties) => {
		const [at, setAt] = R.useState(null),
			names = [at === "itself" && p.focusClassName, at && p.focusWithinClassName].filter(Boolean);
		return {
			...properties,
			className: [properties.className, ...names].join(" "),
			onFocus(event) {
				setAt(event.target === event.currentTarget ? "itself" : "inside");
				p.onFocus?.(event);
			},
			onBlur(event) {
				if (!event.currentTarget.contains(event.relatedTarget)) setAt(null);
				p.onBlur?.(event);
			},
		};
	};
	const tile = (p, properties, ref) => h("div", { ...pressable(p, properties), ref: useControl(p, ref) }, p.children);
	const MarkedTile = ({ given, itsRef }) =>
		tile(given, useFocusClass(given, shared("Focusable", given, "fy-decky-focusable")), itsRef);
	const Focusable = R.forwardRef((p, ref) =>
		"focusClassName" in p || "focusWithinClassName" in p // Also while they are empty: it stays the same part.
			? h(MarkedTile, { given: p, itsRef: ref })
			: tile(p, shared("Focusable", p, "fy-decky-focusable"), ref),
	);
	const Field = R.forwardRef((p, ref) =>
		h(
			// A label passes its clicks to the control inside it, so a pressable field is not one.
			pressOf(p) ? "div" : "label",
			{
				...pressable(p, { tabIndex: p.focusable ? 0 : undefined, ...shared("Field", p), ...row(p) }),
				ref: useControl(p, ref),
			},
			title(p),
			beside(p, p.children),
			about(p),
		),
	);
	const labelled = (name, p, control, ref, after) => {
		reportHandlers(name, p);
		return h(
			"label",
			{ ...row(p), ref: ref ?? useControl(p) },
			title(p, p.requiredLabel),
			beside(p, control),
			after,
			about(p),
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
	/* A button with its words beside it, and not inside a label: a press on the words is no press on the button.
	 * A plugin may fill them in later, so what it names decides here, and the button stays the same one. */
	const ButtonItem = R.forwardRef((p, ref) => {
		const id = useName(),
			// Below its words it fills the line, as in Steam.
			wide = { style: { minHeight: "40px", ...(isBelow(p) ? { width: "100%" } : null), ...p.style } };
		if (!("label" in p) && !("description" in p))
			return h(button, { ...p, ...wide, ref }, p.icon, p.icon ? " " : null, p.children);
		const named = p["aria-label"] || p["aria-labelledby"],
			words = p.label && p.children != null,
			own = p.id ?? id + "button";
		// For a screen reader the words beside a button belong to it: it may show only a picture.
		const names = {};
		if (id && !named && words) names["aria-labelledby"] = id + "label " + own;
		else if (id && !named && p.description && p.children != null) names["aria-labelledby"] = own + " " + id + "about";
		if (id && p.description && (named || words || p.children == null)) names["aria-describedby"] = id + "about";
		return h(
			"div",
			{ ...row({ ...p, className: "", style: undefined, disabled: false }), title: undefined },
			words ? h("span", { id: id ? id + "label" : undefined }, p.icon, p.icon ? " " : null, p.label) : null,
			beside(p, h(button, { ...names, ...p, ...wide, id: id ? own : p.id, description: undefined, ref })),
			p.description ? h("small", { id: id ? id + "about" : undefined }, p.description) : null,
		);
	});
	/* Keeps what a person types while the plugin gives no value. A value that is taken away again leaves it empty. */
	const TextInput = ({ multiline, node, value, defaultValue, ...p }) => {
		const given = R.useRef(false);
		if (value != null) given.current = true;
		return h(multiline ? "textarea" : "input", {
			...p,
			ref: node,
			...(given.current ? { value: value ?? "" } : { defaultValue }),
		});
	};
	/* A press on the small buttons beside a field, which are Framey's own. */
	const small = (words, onClick, more) =>
		h(
			"button",
			{ type: "button", onClick, ...more, style: { minHeight: "40px", flex: "none", ...more?.style } },
			words,
		);

	/* ---------- the slider ---------- */

	/* A number as it is written: 0.1 + 0.2 is 0.3. */
	const written = value => String(Number(Number(value).toFixed(6)));
	/* A number may come as a word, as from a settings file. */
	const read = value => (typeof value === "string" && value.trim() ? Number(value) : value);
	/* The scale of a slider in numbers that fit together, whatever the plugin gave. */
	const scaleOf = p => {
		const [min, max, now] = [p.min, p.max, p.value].map(read),
			given = [min, max, now].filter(isNumber),
			least = isNumber(min) ? min : 0,
			// With one choice only both ends are the same, and the slider stays there.
			most = isNumber(max) ? Math.max(least, max) : Math.max(100, least + 1),
			// Steam moves freely without a step. Whole numbers stay whole, others get some 50 to 500 places.
			fine = most === least || given.every(Number.isInteger) ? 1 : 10 ** Math.floor(Math.log10((most - least) / 50));
		return { least, most, step: p.step > 0 ? Number(p.step) : fine };
	};
	const within = ({ least, most }, value) => Math.min(most, Math.max(least, value));
	/* The nearest place where the slider may stop, or undefined when there is none. */
	const allowed = (scale, value, rule) => {
		if (typeof rule !== "function") return value;
		const steps = Math.min(5000, Math.ceil((scale.most - scale.least) / scale.step));
		for (let i = 0; i <= steps; i++)
			for (const near of [value - i * scale.step, value + i * scale.step]) {
				const clean = Number(written(near));
				if (near === within(scale, near) && rule(clean)) return clean;
			}
		return undefined;
	};
	const MOST_MARKS = 60,
		LINE = 38; // So many letters fit under a slider in the smallest window, also in a wide font.
	/* The marks of a slider: { ticks: [part of the way], words: [{ at, value, text }] }. */
	const marksOf = (p, { least, most, step }) => {
		const labels = (Array.isArray(p.notchLabels) ? p.notchLabels : []).filter(
				one => one && (isNumber(one.value) || one.notchIndex >= 0) && wordsOf(one.label),
			),
			wanted = p.notchCount >= 2 ? p.notchCount : 1 + Math.max(1, ...labels.map(one => one.notchIndex || 0)),
			count = Math.floor(wanted),
			hasTicks = p.notchTicksVisible && p.notchCount >= 2 && count <= MOST_MARKS; // More of them are one bar.
		const words = labels
			.map(one => {
				const at = isNumber(one.value) ? (one.value - least) / (most - least || 1) : one.notchIndex / (count - 1),
					value = least + Math.round((at * (most - least)) / step) * step;
				return { at, value: Number(written(value)), text: wordsOf(one.label) };
			})
			.filter(one => one.at >= 0 && one.at <= 1)
			.sort((one, two) => one.at - two.at);
		const ticks = hasTicks ? Array.from({ length: count }, (_, i) => i / (count - 1)) : [];
		return { ticks, words };
	};
	/* Which part of the line a word takes. At an edge it stands beside its mark, elsewhere under the middle of it. */
	const sideOf = at => (at < 0.05 ? "left" : at > 0.95 ? "right" : null);
	const spanOf = ({ at, text }) => {
		const size = (text.length + 2) / LINE,
			from = { left: 0, right: 1 - size }[sideOf(at)] ?? at - size / 2;
		return [from, from + size];
	};
	/* As many of the words as fit side by side: the first, the last, and evenly what is between. */
	const fitting = words => {
		const last = words.length - 1;
		for (let every = 1; every < last; every++) {
			const shown = words.filter((_, i) => i === last || (i % every === 0 && i + every / 2 < last)),
				spans = shown.map(spanOf);
			if (spans.every(([from], i) => !i || from >= spans[i - 1][1])) return shown;
		}
		return last > 0 ? [words[0], words[last]] : words;
	};
	const percent = part => Number((part * 100).toFixed(3)) + "%";
	const EDGE = 9; // From the edge of the slider to the middle of its handle at either end.
	const marks = ({ ticks }, shown, current, go) => [
		ticks.length
			? h(
					"div",
					{ "aria-hidden": true, style: { position: "relative", height: 8, margin: `2px ${EDGE}px 0` } },
					ticks.map((at, i) =>
						h("span", {
							key: i,
							className: "fy-decky-tick",
							style: {
								position: "absolute",
								left: percent(at),
								width: 2,
								height: 8,
								marginLeft: -1,
								background: "#738b9e",
							},
						}),
					),
				)
			: null,
		shown.length
			? h(
					"div",
					// Only for the pointer: the slider itself says the same words, and goes there with the arrow keys.
					{ "aria-hidden": true, style: { position: "relative", height: 32, margin: `0 ${EDGE}px` } },
					shown.map((one, i) => {
						const side = sideOf(one.at),
							// Two very long words share the line; the chosen one is said in full beside the label.
							half = { maxWidth: "50%", overflow: "hidden", textOverflow: "ellipsis" },
							where = side ? { [side]: -EDGE, ...half } : { left: percent(one.at), transform: "translateX(-50%)" };
						return h(
							"span",
							{
								key: i,
								className: "fy-decky-mark",
								onClick: () => go(one.value),
								style: {
									position: "absolute",
									lineHeight: "32px",
									whiteSpace: "nowrap",
									cursor: "pointer",
									color: one === current ? "#fff" : "#b5c0cb",
									fontWeight: one === current ? 700 : undefined,
									...where,
								},
							},
							one.text,
						);
					}),
				)
			: null,
	];
	/* A number that can be typed. It counts when Enter is pressed or the field is left. */
	const NumberBox = ({ value, name, width, disabled, scale, onDone }) => {
		const [typed, setTyped] = R.useState(null);
		const done = () => {
			const wanted = typed == null || !String(typed).trim() ? NaN : Number(typed);
			setTyped(null);
			if (Number.isFinite(wanted)) onDone(wanted);
		};
		return h("input", {
			type: "number",
			"aria-label": name,
			...{ min: scale.least, max: scale.most, step: scale.step, disabled },
			value: typed ?? value,
			onChange: event => setTyped(event.target.value),
			onBlur: done,
			onKeyDown: event => {
				if (event.key === "Enter") done();
			},
			style: { width: `calc(${width}ch + 44px)`, boxSizing: "border-box", minHeight: "40px", textAlign: "right" },
		});
	};
	/* The words of a slider on one line with its value and the way back, and the slider under them, as wide as there
	 * is room. The value keeps room for the longest one: nothing moves while somebody drags. */
	const SliderField = p => {
		reportHandlers("SliderField", p);
		const id = useName() + "slider",
			node = R.useRef(null),
			scale = scaleOf(p),
			known = p.value != null && Number.isFinite(Number(p.value)),
			value = known ? Number(p.value) : undefined,
			marked = marksOf(p, scale),
			shown = marked.words.length ? fitting(marked.words) : [],
			suffix = typeof p.valueSuffix === "string" ? p.valueSuffix : "";
		const markAt = number => marked.words.find(one => Math.abs(one.value - number) < scale.step / 2);
		const inWords = number => markAt(number)?.text ?? written(number) + suffix;
		const current = known ? markAt(value) : undefined;
		// The word of the chosen mark is left out below, or does not fit there.
		const isCut = current && (!shown.includes(current) || current.text.length > LINE / 2);
		/* A slow plugin may still show the place before the last one: going back there is news to it, too. */
		const told = R.useRef(value);
		const go = wanted => {
			const next = p.disabled ? undefined : allowed(scale, within(scale, wanted), p.validValues);
			if (next !== undefined && (next !== value || next !== told.current)) {
				told.current = next;
				p.onChange?.(next);
			}
			return next ?? value;
		};
		/* A typed number goes to the nearest step first. */
		const typed = wanted =>
			go(Number(written(scale.least + Math.round((wanted - scale.least) / scale.step) * scale.step)));
		const reset = read(p.resetValue),
			back = isNumber(reset) ? within(scale, reset) : undefined;
		const longest = [scale.most, scale.least, scale.least + scale.step, scale.most - scale.step]
			.map(number => written(number) + suffix)
			.concat(isCut || marked.words.length > shown.length || p.showValue ? marked.words.map(one => one.text) : [])
			.reduce((most, words) => (words.length > most.length ? words : most), "");
		const canType = p.editableValue && known,
			says = known && (p.showValue || p.editableValue || isCut);
		return h(
			"div",
			{ ...row({ ...p, disabled: false }), ref: useControl(p) },
			h("label", { htmlFor: id, style: { flex: "1 1 auto", maxWidth: "100%" } }, title(p)),
			back !== undefined && !p.disabled
				? small(
						"Reset to " + inWords(back),
						() => {
							go(back);
							node.current?.focus();
						},
						{ style: { visibility: back === value ? "hidden" : undefined } },
					)
				: null,
			canType
				? h(NumberBox, {
						value,
						name: (wordsOf(p.label) + " as a number").trim(),
						width: written(scale.most).length + 1,
						disabled: p.disabled,
						scale,
						onDone: typed,
					})
				: null,
			canType && suffix ? h("span", null, suffix.trim()) : null,
			says && !canType
				? h("span", { className: "fy-decky-value", "aria-hidden": true, "data-room": longest }, inWords(value))
				: null,
			h(
				"div",
				{ style: { flex: isBelow({ layout: "below", ...p }) ? "1 0 100%" : "1 1 48%", minWidth: 0 } },
				h("input", {
					type: "range",
					id,
					ref: node,
					min: scale.least,
					max: scale.most,
					step: scale.step,
					value: known ? value : undefined,
					disabled: p.disabled,
					"aria-valuetext": known && (current || p.showValue || p.editableValue) ? inWords(value) : undefined,
					onChange: event => {
						const slider = event.target,
							at = go(Number(slider.value));
						if (at !== undefined && Number(slider.value) !== at) slider.value = String(at);
					},
					style: { display: "block", boxSizing: "border-box", width: "100%", height: 40, margin: 0, padding: 0 },
				}),
				...marks(marked, shown, current, go),
			),
			about(p),
		);
	};

	/* ---------- the choice list ---------- */

	/* What can be chosen: [{ group, items }], and the choices in one row. A group in a group says both names. */
	const choicesOf = list => {
		const groups = [],
			flat = [];
		const add = (options, name) => {
			let open = null; // The group that the next plain choice belongs to.
			for (const item of Array.isArray(options) ? options : []) {
				if (!item || typeof item !== "object") continue;
				if (item.options !== undefined && item.data === undefined) {
					open = null;
					add(item.options, [name, wordsOf(item.label)].filter(Boolean).join(" – "));
					continue;
				}
				if (!open) groups.push((open = { name, items: [] }));
				open.items.push(flat.push(item) - 1);
			}
		};
		add(list, "");
		return { groups, flat };
	};
	const plain = value => (["string", "number", "boolean"].includes(typeof value) ? String(value) : "");
	const Dropdown = p => {
		const ref = useControl(p); // Up here, because a hook has to run at every drawing, with a label or without.
		const { groups, flat } = choicesOf(p.rgOptions || p.options);
		const selected = p.selectedOption?.data ?? p.selectedOption;
		// Options are told apart by position: their data may be objects that all print alike.
		let position = flat.findIndex(item => item.data === selected && selected !== undefined);
		if (position < 0 && selected != null && typeof selected !== "object")
			position = flat.findIndex(item => String(item.data) === String(selected));
		const chosen = flat[position],
			label = chosen ? chosen.label : p.strDefaultLabel,
			spare = flat.length ? "Choose…" : "Nothing to choose from",
			// A list of the browser shows only words. What is drawn instead lies over it, and leaves the presses to it.
			drawn =
				typeof p.renderButtonValue === "function"
					? p.renderButtonValue(label ?? spare)
					: label && typeof label === "object"
						? label
						: null;
		const colors = { color: "#e6edf4", background: "#1b2838" };
		const option = index =>
			h(
				"option",
				{ key: index, value: String(index), disabled: flat[index].disabled, style: drawn ? colors : undefined },
				wordsOf(flat[index].label) || plain(flat[index].data) || "Choice " + (index + 1),
			);
		const opens = () => {
			p.onMenuWillOpen?.(() => {}); // Steam's list waits for this call; this one opens by itself.
			p.onMenuOpened?.();
		};
		const list = h(
			"select",
			{
				disabled: p.disabled,
				ref: p.label ? undefined : ref,
				className: p.label ? undefined : p.className,
				tabIndex: p.focusable === false ? -1 : undefined,
				"aria-label":
					p["aria-label"] ?? (p.label ? undefined : wordsOf(p.menuLabel) || wordsOf(p.strDefaultLabel) || undefined),
				value: position < 0 ? "" : String(position),
				onMouseDown: opens,
				onKeyDown: event => {
					if (event.key === "Enter" || event.key === " ") opens();
				},
				onChange: event => {
					const item = flat[Number(event.target.value)];
					if (item && event.target.value !== "") p.onChange?.(item);
				},
				style: {
					minHeight: "40px",
					maxWidth: "100%",
					boxSizing: "border-box",
					...(drawn ? { gridArea: "1 / 1", alignSelf: "stretch", width: "100%", color: "transparent" } : null),
					...(p.label ? null : p.style),
				},
			},
			position < 0
				? h("option", { key: "none", value: "", disabled: true, hidden: true }, wordsOf(p.strDefaultLabel) || spare)
				: null,
			...groups.map(({ name, items }, index) =>
				name ? h("optgroup", { key: "group" + index, label: name }, items.map(option)) : items.map(option),
			),
		);
		const whole = drawn
			? h(
					"span",
					{ style: { display: "inline-grid", alignItems: "center", maxWidth: "100%", minWidth: 0 } },
					list,
					h(
						"span",
						{
							"aria-hidden": true,
							style: { gridArea: "1 / 1", padding: "0 28px 0 12px", overflow: "hidden", pointerEvents: "none" },
						},
						drawn,
					),
					// The browser draws its own in the colour of the words, which nobody sees here.
					h(
						"svg",
						{
							"aria-hidden": true,
							className: "fy-decky-arrow",
							viewBox: "0 0 10 6",
							style: { gridArea: "1 / 1", justifySelf: "end", width: 10, marginRight: 10, pointerEvents: "none" },
						},
						h("path", { d: "M1 1l4 4 4-4", fill: "none", stroke: "#e6edf4", strokeWidth: 1.6 }),
					),
				)
			: list;
		if (p.label) return labelled("Dropdown", p, whole, ref);
		reportHandlers("Dropdown", p);
		return whole;
	};

	/* ---------- the text field ---------- */

	const KINDS = [
		["mustBeNumeric", "decimal", /^[-+]?\d+([.,]\d+)?$/, "Only a number fits here"],
		["mustBeURL", "url", /^([a-z][a-z\d+.-]*:\/\/\S+|[^\s/:]+\.[^\s.]\S*)$/i, "This is not a web address"],
		["mustBeEmail", "email", /^[^\s@]+@[^\s@]+\.[^\s@]+$/, "This is not an e-mail address"],
	];
	/* What is wrong with a text, in words, or nothing. */
	const complaint = (p, text) => {
		if (!text) return null;
		const wrong = KINDS.find(([name, , form]) => p[name] && !form.test(text.trim()));
		if (wrong) return wrong[3];
		const least = isNumber(p.rangeMin) ? p.rangeMin : -Infinity,
			most = isNumber(p.rangeMax) ? p.rangeMax : Infinity,
			number = Number(text.replace(",", "."));
		if (!(number < least || number > most)) return null;
		if (least === -Infinity) return "A number up to " + most;
		return most === Infinity ? "A number from " + least : "A number from " + least + " to " + most;
	};
	const TextField = p => {
		const node = R.useRef(null),
			[typed, setTyped] = R.useState(null),
			[left, setLeft] = R.useState(false),
			[copied, setCopied] = R.useState(null),
			text = String(p.value ?? typed ?? p.defaultValue ?? ""),
			wrong = left ? complaint(p, text) : null,
			clears = !p.disabled && ((p.bShowClearAction && text) || p.bAlwaysShowClearAction),
			// The same for as long as the field is there: otherwise it would lose the focus at the first letter.
			extras = p.bShowClearAction || p.bAlwaysShowClearAction || p.bShowCopyAction || p.inlineControls;
		R.useEffect(() => {
			if (p.focusOnMount) node.current?.focus({ preventScroll: true });
		}, []);
		/* As if somebody had emptied it by hand, so that the plugin hears of it. */
		const clear = () => {
			const field = node.current,
				{ Event } = field.ownerDocument.defaultView;
			Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), "value").set.call(field, "");
			field.dispatchEvent(new Event("input", { bubbles: true }));
			field.focus();
		};
		const copy = () => {
			node.current.select();
			setCopied(node.current.ownerDocument.execCommand("copy") ? "Copied" : "Not copied");
		};
		const page = shared("TextField", p);
		for (const name of ["className", "style", "title", "onMouseDown", "onContextMenu"]) delete page[name];
		const input = h(TextInput, {
			...page,
			"aria-label": page["aria-label"] ?? (extras && wordsOf(p.label) ? wordsOf(p.label) : undefined),
			"aria-invalid": wrong ? true : undefined,
			inputMode: KINDS.find(([name]) => p[name])?.[1],
			multiline: p.multiline,
			type: p.bIsPassword ? "password" : p.type || "text",
			value: p.value,
			defaultValue: p.defaultValue,
			disabled: p.disabled,
			placeholder: p.placeholder,
			maxLength: p.maxLength,
			node,
			onChange: event => {
				if (p.value == null) setTyped(event.target.value);
				if (copied) setCopied(null);
				p.onChange?.(event);
			},
			onBlur: event => {
				setLeft(true);
				p.onBlur?.(event);
			},
			style: {
				minHeight: "40px",
				boxSizing: "border-box",
				minWidth: 0,
				maxWidth: "100%",
				...(extras ? { flex: "1 1 120px" } : null),
			},
		});
		return labelled(
			"TextField",
			p,
			extras
				? h(
						"span",
						{ style: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px", maxWidth: "100%" } },
						input,
						clears ? small("Clear", clear) : null,
						p.bShowCopyAction ? small(copied ?? "Copy", copy) : null,
						p.inlineControls,
					)
				: input,
			undefined,
			wrong ? h("small", { role: "alert", style: { color: "#ffb4a8" } }, wrong) : null,
		);
	};
	const Spinner = p =>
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
		);
	/* Steam's list of its windows. On a Steam Deck the main one has another name than on this headset, and plugins know
	 * only that. Everything else in it is Steam's own. */
	const windowsOf = steams =>
		steams &&
		Object.create(steams, {
			GamepadUIMainWindowInstance: {
				get: () => steams.GamepadUIMainWindowInstance ?? steams.VRGamepadUIMainWindowInstance,
			},
		});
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
				p.title || p.spinner
					? h("h2", null, p.title, p.spinner ? h(Spinner, { width: 16, height: 16, style: { marginLeft: 8 } }) : null)
					: null,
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
			labelled(
				"ToggleField",
				p,
				h("input", {
					type: "checkbox",
					checked: !!p.checked,
					disabled: p.disabled,
					onChange: event => p.onChange?.(event.target.checked),
				}),
			),
		Dropdown,
		DropdownItem: Dropdown,
		Button: button,
		ButtonItem,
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
		FocusRing: p => p.children ?? null, // The ring is Framey's own, around what is pointed at.
		Marquee: box("Marquee", "div", "fy-decky-marquee"),
		ScrollPanel: box("ScrollPanel", "div", "fy-decky-scroll"),
		ScrollPanelGroup: box("ScrollPanelGroup", "div", "fy-decky-scroll"),
		TextField,
		SliderField,
		// Native timer conversion applies unchanged. Owned timer cleanup deliberately
		// leaves outstanding/post-disposal waits pending, without retry-triggering rejections.
		sleep: milliseconds => new realm.Promise(fulfil => realm.setTimeout(fulfil, milliseconds)),
		joinClassNames: (...classes) => classes.join(" "),
		Spinner,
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
				/* With Decky this is Steam's own store. Inside Steam the plugin reads it, for example which game runs. */
				const steams = options.world && realm.SteamUIStore;
				if (steams && key === "WindowStore") return windowsOf(steams[key]);
				if (steams && key in steams) return typeof steams[key] === "function" ? steams[key].bind(steams) : steams[key];
				missing("Router." + String(key));
				return key === "RunningApps" ? [] : undefined; // With Decky it is always a list, and plugins go through it.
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
