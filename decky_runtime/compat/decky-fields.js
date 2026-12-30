/* The smaller @decky/ui controls that need nothing from Steam. */
const createFrameyDeckyFields = function ({ React: R, missing, shown }) {
	const h = R.createElement;
	const classes = (...names) => names.filter(Boolean).join(" ");

	/* A picture that keeps its place while it loads, and says so when it cannot. */
	const SuspensefulImage = ({ suspenseWidth, suspenseHeight, ...p }) => {
		const [seen, setSeen] = R.useState({});
		const state = !p.src ? "failed" : seen.src === p.src ? seen.state : "loading";
		const ended = (next, handler) => event => {
			setSeen({ src: p.src, state: next });
			handler?.(event);
		};
		const waiting = {
			display: "flex",
			alignItems: "center",
			justifyContent: "center",
			width: suspenseWidth || p.style?.width,
			height: suspenseHeight || p.style?.height,
			background: "rgba(255,255,255,.1)",
		};
		return h(
			R.Fragment,
			null,
			state === "ready"
				? null
				: h(
						"div",
						{ role: "status", style: waiting },
						state === "failed" ? "This picture could not be loaded" : "Loading…",
					),
			state === "failed"
				? null
				: h("img", {
						...p,
						key: p.src,
						style: state === "ready" ? p.style : { ...p.style, display: "none" },
						onLoad: ended("ready", p.onLoad),
						onError: ended("failed", p.onError),
					}),
		);
	};

	/* Keeps its own tick unless the plugin says it does so itself ("controlled"). */
	const DialogCheckbox = p => {
		// Only yes, no or nothing: a plugin may give a list, which is a new one at every drawing.
		const given = p.checked === undefined ? undefined : !!p.checked;
		const [own, setOwn] = R.useState({ given, checked: !!given });
		// A new value from the plugin replaces the tick, also when it is the one from before a press.
		const news = given !== undefined && own.given !== given;
		if (news) setOwn({ given, checked: given });
		return h(
			"label",
			{
				className: classes("fy-decky-checkbox", p.className),
				title: p.tooltip,
				style: { display: "flex", alignItems: "center", gap: "10px", minHeight: "40px", ...p.style },
			},
			h("input", {
				type: "checkbox",
				checked: p.controlled || news ? !!given : own.checked,
				disabled: p.disabled,
				onClick: p.onClick,
				onChange(event) {
					const { checked } = event.target;
					// Also draws a controlled box again, so it shows what the plugin made of the press.
					setOwn({ given, checked });
					p.onChange?.(checked);
				},
			}),
			h("span", null, p.label, p.description ? h("small", { style: { display: "block" } }, p.description) : null),
		);
	};

	const ProgressBar = p => {
		const amount = Math.min(100, Math.max(0, Number(p.nProgress) || 0));
		return h(
			"div",
			{
				role: "progressbar",
				"aria-label": p["aria-label"] || "Progress",
				"aria-valuemin": 0,
				"aria-valuemax": 100,
				"aria-valuenow": p.indeterminate ? undefined : amount,
				tabIndex: p.focusable ? 0 : undefined,
				className: classes("fy-decky-progress", p.className),
				style: { height: "8px", borderRadius: "4px", background: "#26384a", overflow: "hidden", width: "100%" },
			},
			h("div", {
				style: {
					height: "100%",
					width: p.indeterminate ? "100%" : amount + "%",
					opacity: p.indeterminate ? 0.45 : 1, // How far it is, is not known.
					background: "#66c0f4",
					transition: p.nTransitionSec ? "width " + Number(p.nTransitionSec) + "s linear" : undefined,
				},
			}),
		);
	};
	const ProgressBarItem = p => {
		if (p.rtEstimatedCompletionTime) missing("DFL.ProgressBarItem.rtEstimatedCompletionTime");
		return h(
			"div",
			{ className: classes("fy-decky-field", p.className), style: p.style },
			p.icon,
			h("span", null, p.label),
			h("span", { className: "fy-decky-progress-text" }, p.sOperationText),
			h(ProgressBar, {
				indeterminate: p.indeterminate,
				nProgress: p.nProgress,
				nTransitionSec: p.nTransitionSec,
				focusable: p.focusable,
				"aria-label": typeof p.label === "string" ? p.label : undefined,
			}),
			p.children,
			p.description ? h("small", null, p.description) : null,
		);
	};

	/* The plain dialog of a plugin that draws its own frame. showModal already is the window. */
	const SimpleModal = p =>
		p.active === false ? null : h("div", { className: "fy-decky-SimpleModal", style: p.style }, p.children);
	const ModalPosition = p => h("div", { className: "fy-decky-ModalPosition", style: p.style }, p.children);

	const sides = { left: "flex-start", center: "center", right: "flex-end" };
	const ControlsList = p =>
		h(
			"div",
			{
				className: "fy-decky-controls",
				style: {
					display: "flex",
					flexWrap: "wrap",
					alignItems: "center",
					justifyContent: sides[p.alignItems] || sides.left,
					gap: p.spacing === "extra" ? "20px" : "8px",
				},
			},
			p.children,
		);

	return {
		SuspensefulImage,
		DialogCheckbox,
		ProgressBar,
		ProgressBarItem,
		ProgressBarWithInfo: ProgressBarItem,
		SimpleModal,
		ModalPosition,
		ControlsList,
		/* Whether the person can see the plugin's page now. */
		useQuickAccessVisible() {
			const page = R.useSyncExternalStore(shown.listen, shown.now);
			return (shown.seen && R.useContext(shown.seen)) ?? page; // In a tab of Steam's side menu: is it the open one?
		},
	};
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyFields };
