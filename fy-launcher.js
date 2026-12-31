/* The launcher: the strip of tiles above Steam's bar. It asks the service to open the chosen page in the window.
   Front door: core.launcher.{draw, cancel, focus} and core.launcherWidth, which the service reads. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	const shell = core && core.shell;
	if (!shell || core.launcher) return;
	const el = framey.el;
	/* Six slots fit the popup. With more to show, the two outer slots become arrows. */
	const SLOT = 64,
		GAP = 5,
		FIT = 6;
	/* The same ring colours as the plugin list in the Framey window. */
	const RING = ["#4f79ea", "#7565dd", "#9b52cc", "#bb41b0"];
	let launcherSequence = 0,
		launcherBusy = false,
		launcherIndex = 0;
	const style = document.createElement("style");
	style.dataset.fy = "core";
	const TRAY = '.fy-panel[data-fy-launcher="true"]';
	style.textContent = `
${TRAY}{height:72px!important;border-radius:26px!important;padding:4px!important;background:#101018!important;box-shadow:0 5px 14px #0006!important;overflow:visible!important}
${TRAY}>:not(.fy-launcher){display:none!important}
.fy-launcher{display:none;position:relative;align-items:stretch;justify-content:center;gap:${GAP}px;width:100%;height:${SLOT}px;font:600 19px/1.3 ${core.FONT}}
${TRAY} .fy-launcher{display:flex}
.fy-launcher[data-phase="opening"]{animation:fy-tray-open 160ms ease-out both}
.fy-launcher [role="button"]{flex:none;width:${SLOT}px;height:${SLOT}px;justify-content:center;padding:0;border:3px solid transparent;border-radius:22px;background:none;color:#fff;filter:none!important;outline:0!important;user-select:none}
.fy-launcher [role="button"]:is(:hover,:focus-visible){background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,linear-gradient(135deg,#5585ff,#d940b8) border-box}
.fy-launcher:has([role="button"]:hover) [role="button"]:focus-visible:not(:hover){background:none}
.fy-launcher [role="button"][aria-disabled="true"]{visibility:hidden}
.fy-launcher[aria-busy="true"] [role="button"]:not([data-busy]){opacity:.45}
.fy-launcher [data-busy]{border-color:#7565dd;animation:fy-tray-wait .7s ease-in-out infinite alternate}
.fy-launcher-mark{display:grid;place-items:center;width:48px;height:48px;border-radius:15px;font-size:24px;font-weight:700}
.fy-launcher-mark img{width:46px;height:46px}
.fy-launcher .fy-launcher-tooltip{position:absolute;bottom:calc(100% + 10px);left:50%;transform:translateX(-50%);box-sizing:border-box;max-width:calc(100vw - 22px);padding:7px 16px;border-radius:16px;background:#1d1d2b;color:#fff;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;pointer-events:none;display:none}
.fy-launcher:not(:has([data-fy-launch]:hover)) [data-fy-launch]:focus-visible .fy-launcher-tooltip,.fy-launcher [data-fy-launch]:hover .fy-launcher-tooltip{display:block}
.fy-launcher .fy-launcher-arrow{color:#a9a9bd}
.fy-launcher .fy-launcher-icon{width:30px;height:30px;flex:none}
.fy-launcher .fy-launcher-error{flex:1;min-width:0;align-self:center;padding:0 14px;color:#ff9a9a}
.fy-launcher .fy-launcher-choice{width:auto;padding:0 18px;background:#1d1d2b;font-size:20px}
@keyframes fy-tray-open{from{opacity:0;transform:translateY(12px)}}
@keyframes fy-tray-wait{to{border-color:#d940b8;opacity:.75}}
@media(prefers-reduced-motion:reduce){.fy-launcher[data-phase],.fy-launcher [data-busy]{animation:none}}
`;
	document.head.append(style);
	const launcher = el("");
	launcher.className = "fy-launcher";
	launcher.setAttribute("role", "toolbar");
	launcher.setAttribute("aria-label", "Framey launcher");
	shell.panel.append(launcher);
	const cancelLauncher = () => {
		launcherSequence++;
		launcherBusy = false;
	};
	const DRAWN = { settings: "sliders", decky: "layers", updates: "update", maintenance: "wrench", worker: "memory" };
	const launcherIcon = kind => {
		const svg = core.tools.icon(DRAWN[kind] || kind, 2.2);
		svg.classList.add("fy-launcher-icon");
		return svg;
	};
	/* Tiles have no names under them, so two that would look the same get a second letter that tells them apart. */
	const WAYS = [
		all => all.slice(0, 1),
		all => all.slice(0, 2),
		all => [all[0], (all[all.findLastIndex(sign => /[\s/]/.test(sign)) + 1] || "").toUpperCase()],
		all => [all[0], all.at(-1)],
	];
	const letters = (item, items) => {
		const said = (as, { text }) => as(core.tools.signs(text)).join("");
		const way = WAYS.find(as => !items.some(other => other !== item && said(as, other) === said(as, item))) || WAYS[1];
		const [first, ...rest] = way(core.tools.signs(item.text));
		return first.toUpperCase() + rest.join("");
	};
	/* A tile has the same colour here as in the plugin list, so a plugin is recognised in both places. */
	const mark = (item, items) => {
		const e = el("");
		e.className = "fy-launcher-mark";
		e.setAttribute("aria-hidden", "true");
		if (item.kind === "home" && typeof window.FY_ICON_URL === "string" && window.FY_ICON_URL) {
			const logo = document.createElement("img");
			logo.alt = "";
			logo.src = window.FY_ICON_URL;
			e.append(logo);
			return e;
		}
		e.style.background = item.place === undefined ? "#33334a" : RING[item.place % RING.length];
		if (item.kind === "plugin" && item.place !== undefined) {
			e.textContent = letters(item, items);
			if (e.textContent.length > 1) e.style.fontSize = "20px";
			if (core.pictures) core.pictures.dress(e, { id: item.id, version: item.version, icon: item.picture });
		} else e.append(launcherIcon(item.kind));
		return e;
	};
	const launcherItems = () => [
		...(shell.hasHome() ? [{ route: "#home", text: "Framey", kind: "home" }] : []),
		...shell
			.shown()
			.filter(t => core.apiOf(t) || t.plugin)
			.map((t, place) => {
				const parent = t.plugin && framey.plugins.find(plugin => plugin.id === t.plugin),
					owner = parent || t;
				return {
					route: shell.key(t),
					text: parent ? shell.label(parent) + " / " + shell.label(t) : shell.label(t),
					place,
					id: owner.id,
					picture: owner.meta && owner.meta.icon,
					version: owner.meta && owner.meta.version,
					kind: shell.key(t) === "fan" ? "fan" : "plugin",
				};
			}),
		...(shell.hasHome()
			? []
			: [
					{ route: "#discover", text: core.say("Framey Store"), kind: "store" },
					{ route: "#decky-store", text: core.say("Decky catalog"), kind: "decky" },
					{ route: "#settings", text: core.say("Options"), kind: "settings" },
					{ route: "#modules", text: core.say("Plugin tools"), kind: "plugin" },
					...(core.windowPages || [])
						.filter(t => shell.key(t) !== "#settings:preferences")
						.map(t => ({ route: shell.key(t), text: shell.label(t), kind: shell.key(t).split(":")[1] })),
				]),
	];
	/* The press is sent on at once. The tray stays, with the pressed tile showing the wait, until the window replaces it. */
	const launchRoute = (route, pressed) => {
		if (launcherBusy || shell.route() !== "#launcher" || core.ended() || !shell.isOpen()) return;
		launcherBusy = true;
		const sequence = ++launcherSequence;
		launcher.dataset.phase = "launching";
		launcher.setAttribute("aria-busy", "true");
		pressed.dataset.busy = "true";
		core.call("panel_launch", { route }).then(result => {
			if (sequence !== launcherSequence || shell.route() !== "#launcher" || !shell.isOpen() || core.ended()) return;
			if (result && !result.error && result.ok === true) return;
			launcherBusy = false;
			launcher.removeAttribute("aria-busy");
			launcher.dataset.phase = "ready";
			const message = el("", core.say("That did not open."));
			message.className = "fy-launcher-error";
			message.setAttribute("role", "status");
			const choice = (name, label, run) => {
				const button = framey.button(core.say(name), "", run);
				button.className = "fy-launcher-choice";
				button.style.background = button.style.borderRadius = "";
				button.setAttribute("aria-label", core.say(label));
				return button;
			};
			const retry = choice("Try again", "Retry opening page", () => launchRoute(route, retry));
			const menu = choice("Back", "Back to shortcuts", () => renderLauncher(false, route));
			size(FIT);
			launcher.replaceChildren(message, retry, menu);
			retry.focus({ preventScroll: true });
		});
	};
	const size = slots => {
		shell.panel.style.width = slots * SLOT + (slots - 1) * GAP + 8 + "px";
		shell.panel.style.left = "50%";
		shell.panel.style.right = "auto";
		shell.panel.style.transform = "translateX(-50%)";
	};
	core.launcherWidth = () => 462;
	const renderLauncher = (opening = false, restoreRoute = "") => {
		if (launcherBusy) return;
		launcher.removeAttribute("aria-busy");
		const focused = restoreRoute || (document.activeElement && document.activeElement.dataset.fyLaunch);
		const items = launcherItems(),
			tiles = items.filter(item => item.kind === "plugin" && item.place !== undefined);
		const slots = Math.max(3, Math.min(FIT, Math.floor((innerWidth - 22 - 8 + GAP) / (SLOT + GAP))));
		const paged = items.length > slots,
			step = paged ? slots - 2 : slots;
		const count = Math.max(1, Math.ceil(items.length / step));
		size(paged ? slots : Math.max(1, items.length));
		if (restoreRoute) {
			const position = items.findIndex(item => item.route === restoreRoute);
			if (position >= 0) launcherIndex = Math.floor(position / step);
		}
		launcherIndex = Math.max(0, Math.min(count - 1, launcherIndex));
		launcher.replaceChildren();
		launcher.dataset.phase = opening || launcher.dataset.phase === "opening" ? "opening" : "ready";
		launcher.dataset.page = String(launcherIndex);
		launcher.dataset.pages = String(count);
		const arrow = (direction, disabled) => {
			const button = framey.button("", "justify-content:center", () => {
				if (disabled || launcherBusy) return;
				launcherIndex += direction;
				renderLauncher();
				const target = launcher.querySelector("[data-fy-launch]");
				if (target) target.focus({ preventScroll: true });
			});
			button.className = "fy-launcher-arrow";
			button.style.background = button.style.borderRadius = "";
			button.setAttribute("aria-label", core.say(direction < 0 ? "Previous shortcuts" : "Next shortcuts"));
			button.setAttribute("aria-disabled", String(disabled));
			button.append(launcherIcon(direction < 0 ? "back" : "next"));
			return button;
		};
		if (paged) launcher.append(arrow(-1, launcherIndex === 0));
		items.slice(launcherIndex * step, launcherIndex * step + step).forEach(item => {
			const button = framey.button("", "", () => launchRoute(item.route, button));
			button.style.background = button.style.borderRadius = "";
			button.dataset.fyLaunch = item.route;
			button.setAttribute("aria-label", item.text);
			const tooltip = el("", item.text);
			tooltip.className = "fy-launcher-tooltip";
			tooltip.setAttribute("role", "tooltip");
			tooltip.setAttribute("aria-hidden", "true");
			button.append(mark(item, tiles), tooltip);
			launcher.append(button);
			if (item.kind === "home" && core.newsDot) core.newsDot(button, opening);
		});
		if (paged) launcher.append(arrow(1, launcherIndex === count - 1));
		if (focused) {
			const target =
				[...launcher.querySelectorAll("[data-fy-launch]")].find(button => button.dataset.fyLaunch === focused) ||
				(restoreRoute && launcher.querySelector("[data-fy-launch]"));
			if (target) target.focus({ preventScroll: true });
		}
	};
	launcher.addEventListener("animationend", event => {
		if (event.animationName === "fy-tray-open" && launcher.dataset.phase === "opening")
			launcher.dataset.phase = "ready";
	});
	launcher.addEventListener("keydown", event => {
		if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
		const buttons = [...launcher.querySelectorAll('[role="button"]')].filter(
			button => button.getAttribute("aria-disabled") !== "true",
		);
		const index = buttons.indexOf(event.target);
		if (index < 0) return;
		event.preventDefault();
		const at =
			event.key === "Home"
				? 0
				: event.key === "End"
					? buttons.length - 1
					: Math.max(0, Math.min(buttons.length - 1, index + (event.key === "ArrowRight" ? 1 : -1)));
		buttons[at].focus({ preventScroll: true });
	});
	core.onEnd(cancelLauncher);
	core.launcher = Object.freeze({
		draw: renderLauncher,
		cancel: cancelLauncher,
		focus() {
			const button = launcher.querySelector("[data-fy-launch]") || launcher.querySelector('[role="button"]');
			if (button) button.focus({ preventScroll: true });
		},
	});
})();
