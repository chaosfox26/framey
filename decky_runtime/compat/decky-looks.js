/* Three parts of @decky/ui that need more than one element: the colour chooser, the carousel and the error frame. */
const createFrameyDeckyLooks = function ({ React: R, ConfirmModal, missing }) {
	const h = R.createElement;
	const COLOR = `
.fy-decky-color{display:grid;gap:8px}
.fy-decky-color label{display:grid;grid-template-columns:84px 1fr 48px;align-items:center;gap:12px}
.fy-decky-color input{appearance:none;box-sizing:border-box;width:100%;height:32px;margin:0;padding:0!important;border:1px solid #526477;border-radius:16px;cursor:pointer}
.fy-decky-color input::-webkit-slider-thumb{appearance:none;width:30px;height:30px;border:4px solid #fff;border-radius:50%;background:#0e141b;box-shadow:0 0 0 1px #000}
.fy-decky-color input:focus-visible{outline:2px solid #89caff;outline-offset:2px}
.fy-decky-color output{text-align:right}
.fy-decky-color-seen{height:36px;border:1px solid #526477;border-radius:8px}
@media(max-height:380px){
.fy-decky-color{grid-template-columns:1fr 1fr;gap:4px 14px}
.fy-decky-color label{grid-template-columns:1fr auto;gap:2px;line-height:16px}
.fy-decky-color input{grid-row:2;grid-column:1/3}
.fy-decky-color-seen{position:absolute;top:12px;right:16px;width:110px;height:26px}
dialog:has(.fy-decky-color) .fy-decky-DialogHeader{margin:0 122px 4px 0;line-height:26px}
dialog:has(.fy-decky-color) .fy-decky-DialogBody{margin:0}
dialog:has(.fy-decky-color) .fy-decky-DialogFooter{margin-top:10px}
}`;
	const CHECKS = "repeating-conic-gradient(#777 0 25%,#bbb 0 50%) 0 0/16px 16px";
	const between = (value, most, spare) => {
		const number = value == null || value === "" ? NaN : Number(value);
		return Number.isFinite(number) ? Math.min(most, Math.max(0, number)) : spare;
	};
	const written = (hue, strength, light, opacity) => `hsla(${hue}, ${strength}%, ${light}%, ${opacity})`;
	const ColorPickerModal = p => {
		const [hue, setHue] = R.useState(() => between(p.defaultH, 360, 0)),
			[strength, setStrength] = R.useState(() => between(p.defaultS, 100, 100)),
			[light, setLight] = R.useState(() => between(p.defaultL, 100, 50)),
			[opacity, setOpacity] = R.useState(() => between(p.defaultA, 1, 1));
		const color = written(hue, strength, light, opacity);
		const row = (label, most, value, unit, set, stops) =>
			h(
				"label",
				null,
				h("span", null, label),
				h("input", {
					type: "range",
					min: 0,
					max: most,
					// Only shown rounded: a colour that nobody moves goes back as it came.
					value: Math.round(value),
					onChange: event => set(Number(event.target.value)),
					style: { background: `linear-gradient(90deg,${stops.join()}),${CHECKS}` },
				}),
				h("output", null, Math.round(value) + unit),
			);
		return h(
			ConfirmModal,
			{
				strTitle: p.title || "Choose a colour",
				strOKButtonText: "Use this colour",
				bHideCloseIcon: true, // Cancel does the same, and the small window needs the room.
				closeModal: p.closeModal,
				onOK: () => p.onConfirm?.(color),
			},
			h("style", null, COLOR),
			h(
				"div",
				{ className: "fy-decky-color" },
				h("div", {
					className: "fy-decky-color-seen",
					style: { background: `linear-gradient(${color},${color}),${CHECKS}` },
				}),
				row(
					"Colour",
					360,
					hue,
					"°",
					setHue,
					[0, 60, 120, 180, 240, 300, 360].map(turn => written(turn, 100, 50, 1)),
				),
				row("Strength", 100, strength, " %", setStrength, [written(hue, 0, light, 1), written(hue, 100, light, 1)]),
				row(
					"Brightness",
					100,
					light,
					" %",
					setLight,
					[0, 50, 100].map(step => written(hue, strength, step, 1)),
				),
				row("Opacity", 100, opacity * 100, " %", value => setOpacity(value / 100), [
					written(hue, strength, light, 0),
					written(hue, strength, light, 1),
				]),
			),
		);
	};

	/* A row of things of which one stands in front. Those far away are empty places until they come near. */
	const Carousel = R.forwardRef((p, ref) => {
		const count = Math.max(0, Math.floor(p.nNumItems) || 0),
			[wanted, setWanted] = R.useState(() => Math.max(0, p.initialColumn || 0)),
			[room, setRoom] = R.useState(0),
			strip = R.useRef(null),
			front = R.useRef(null),
			at = Math.min(wanted, count - 1);
		for (const key of ["fnUpdateArrows", "fnDoesItemTakeFocus"]) if (p[key]) missing("DFL.Carousel." + key);
		const go = to => setWanted(Math.max(0, Math.min(count - 1, to)));
		const widthOf = index => {
			const width = Number(p.fnGetColumnWidth?.(index));
			return width > 0 ? width : null;
		};
		const width = widthOf(at),
			reach = Math.max(2, width ? Math.ceil(room / width) : 0);
		R.useLayoutEffect(() => {
			const box = strip.current,
				item = front.current;
			setRoom(box.clientWidth);
			if (!item) return;
			const middle = p.scrollToAlignment === "center" ? (box.clientWidth - item.offsetWidth) / 2 : 0;
			box.scrollLeft = item.offsetLeft - middle;
		}, [at, count]);
		R.useEffect(() => {
			if (p.autoFocus) strip.current.focus({ preventScroll: true });
		}, []);
		const arrow = (name, sign, to) =>
			h(
				"button",
				{
					type: "button",
					"aria-label": name,
					disabled: to < 0 || to >= count,
					onClick: () => go(to),
					style: { flex: "none", width: 44, minHeight: 44 },
				},
				sign,
			);
		return h(
			"div",
			{
				ref,
				role: "group",
				"aria-label": p.name || p["aria-label"],
				className: ["fy-decky-carousel", p.className].filter(Boolean).join(" "),
				style: { display: "flex", alignItems: "center", gap: 8, ...p.style },
				onKeyDown: event => {
					p.onKeyDown?.(event);
					const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
					if (!step || event.defaultPrevented || event.target.matches("input,textarea,select")) return;
					event.preventDefault();
					go(at + step);
				},
			},
			arrow("Previous", "‹", at - 1),
			h(
				"div",
				{
					ref: strip,
					tabIndex: -1,
					style: {
						position: "relative",
						flex: 1,
						minWidth: 0,
						height: p.nHeight,
						display: "flex",
						gap: p.nItemMarginX,
						overflow: "hidden",
					},
				},
				Array.from({ length: count }, (_, index) => {
					const id = p.fnGetId ? p.fnGetId(index) : index;
					return h(
						"div",
						{
							key: id,
							ref: index === at ? front : null,
							"aria-current": index === at ? "true" : undefined,
							onFocusCapture: () => go(index),
							style: { flex: "none", width: widthOf(index) ?? "100%", height: p.nItemHeight },
						},
						Math.abs(index - at) <= reach ? p.fnItemRenderer?.(id) : null,
					);
				}),
			),
			arrow("Next", "›", at + 1),
		);
	});

	class ErrorBoundary extends R.Component {
		constructor(props) {
			super(props);
			this.state = { broken: false };
		}
		static getDerivedStateFromError() {
			return { broken: true };
		}
		render() {
			if (!this.state.broken) return this.props.children;
			return h(
				"div",
				{ role: "alert" },
				h("p", null, "This part of the plugin stopped working."),
				h("button", { type: "button", onClick: () => this.setState({ broken: false }) }, "Try again"),
			);
		}
	}
	return { ColorPickerModal, Carousel, ErrorBoundary };
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyLooks };
