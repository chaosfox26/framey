/* Decky support: turn it on, turn it off, remove it. Framey's service does the work; this shows what it says. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.deckySettings) return;
	const { T, call, col, row, obj, GREY, BAD, DANGER } = privateApi.kit;
	privateApi.deckySettings = page => {
		const { k } = page;
		let deckyState = null,
			deckyPending = false,
			deckyAttempted = false,
			deckyRequestSerial = 0,
			deckyAction = "";
		const deckyError = value => {
			const error = obj(value).error;
			return String(typeof error === "string" ? error : obj(error).message || "").slice(0, 300);
		};
		const deckyReply = reply => {
			const value = obj(reply);
			if (typeof value.installed !== "boolean" || typeof value.enabled !== "boolean")
				return { ...obj(deckyState), phase: "error", error: deckyError(value) || T("s.decky_unavailable") };
			return value;
		};
		const runDecky = (method, args) => {
			const cancelling = method === "decky_runtime_enable" && args.enabled === false && deckyAction === "enable";
			if (deckyPending && !cancelling) return;
			const requestSerial = ++deckyRequestSerial;
			deckyPending = true;
			deckyAttempted = true;
			deckyAction = method === "decky_runtime_enable" ? (args.enabled ? "enable" : "disable") : method;
			page.home();
			return call(method, args).then(
				reply => {
					if (requestSerial !== deckyRequestSerial) return;
					const value = deckyReply(reply);
					const manager = privateApi.optionalRuntime;
					const previous = manager && typeof manager.state === "function" ? manager.state() : null;
					if (
						manager &&
						typeof manager.invalidate === "function" &&
						(method !== "decky_runtime_status" ||
							value.enabled !== true ||
							(previous && Number.isSafeInteger(value.generation) && value.generation > previous.generation))
					)
						manager.invalidate(value);
					if (!page.alive()) return;
					deckyPending = false;
					deckyState = value;
					if (page.showing("Decky")) page.home();
				},
				error => {
					if (requestSerial !== deckyRequestSerial || !page.alive()) return;
					deckyPending = false;
					deckyState = {
						...obj(deckyState),
						error: String((error && error.message) || T("c.noanswer")),
						phase: "error",
					};
					if (page.showing("Decky")) page.home();
				},
			);
		};
		const removeAsk = () =>
			k.ask(
				T("s.decky_remove_title"),
				T("s.decky_remove_text"),
				[[T("s.decky_remove"), () => runDecky("decky_runtime_remove", {}), DANGER]],
				page.home,
			);
		return () => {
			if (!deckyAttempted)
				Promise.resolve().then(() => {
					if (page.alive() && !deckyAttempted) runDecky("decky_runtime_status", {});
				});
			const value = obj(deckyState);
			const enabled = value.enabled === true || value.resting === true;
			const phaseBusy = ["enabling", "installing", "disabling", "removing"].includes(value.phase);
			const known = typeof value.enabled === "boolean" && typeof value.installed === "boolean";
			const toggle = k.sw(T("s.decky_enable"), enabled, (next, el) => {
				el.value = enabled;
				if (!deckyPending) runDecky("decky_runtime_enable", { enabled: next });
			});
			toggle.disabled = deckyPending || phaseBusy || !known;
			if (deckyPending) toggle.setAttribute("aria-busy", "true");
			const error = deckyError(value);
			const phaseText = {
				enabling: "s.decky_enabling",
				installing: "s.decky_installing",
				disabling: "s.decky_disabling",
				removing: "s.decky_removing",
			}[value.phase];
			const state = deckyPending
				? T(
						deckyAction === "enable"
							? "s.decky_enabling"
							: deckyAction === "disable"
								? "s.decky_disabling"
								: "s.decky_working",
					)
				: phaseText
					? T(phaseText)
					: !known
						? T("s.decky_unavailable")
						: enabled
							? T("s.decky_on")
							: value.installed
								? T("s.decky_off_installed")
								: T("s.decky_off");
			return [
				toggle,
				col(GREY, state),
				typeof value.version === "string" && value.version && col(GREY, T("s.decky_version", { v: value.version })),
				col(GREY, T("s.decky_explain"), 15),
				error && col(BAD, error),
				((deckyPending && deckyAction === "enable") || ["enabling", "installing"].includes(value.phase)) &&
					k.btn(T("s.decky_cancel"), () => runDecky("decky_runtime_enable", { enabled: false })),
				row(
					k.btn(T("s.decky_refresh"), () => runDecky("decky_runtime_status", {}), { disabled: deckyPending }),
					value.installed === true &&
						k.btn(T("s.decky_remove"), removeAsk, {
							...(k.rows ? DANGER : {}),
							disabled: deckyPending || phaseBusy,
						}),
				),
			].filter(Boolean);
		};
	};
})();
