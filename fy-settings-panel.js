/* The Panel status screen: asks how the panel is being shown, and explains it. It never changes the panel. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.panelStatus) return;
	const { T, call, tx, col, row, WARN, GREY } = privateApi.kit;
	const knownPanelMode = mode => ["compact", "window", "embedded", "dashboard", "floating"].includes(mode);
	const knownPanelLayout = layout => layout === "compact" || layout === "window";
	privateApi.panelStatus = page => {
		const { k } = page;
		const panelSection = tx("");
		panelSection.setAttribute("role", "group");
		panelSection.setAttribute("aria-label", "Panel diagnostics");
		panelSection.tabIndex = -1;
		let panelState = null,
			panelError = "",
			panelReport = null,
			panelBusy = true,
			panelMoving = false,
			panelAttempted = false,
			panelInFlight = false,
			panelSerial = 0;
		/* What the service could not find in Steam, in its own words. null means it did not say. */
		const missing = value =>
			Array.isArray(value)
				? value
						.map(item => (item && typeof item.message === "string" ? item.message.trim().slice(0, 240) : ""))
						.filter((message, index, all) => message && all.indexOf(message) === index)
						.slice(0, 20)
				: null;
		const panelStatus = value => {
			if (
				!value ||
				typeof value !== "object" ||
				Array.isArray(value) ||
				!knownPanelMode(value.mode) ||
				typeof value.available !== "boolean" ||
				typeof value.active !== "boolean"
			)
				return null;
			if (
				(value.pending !== undefined && typeof value.pending !== "boolean") ||
				(value.pending === true && !knownPanelMode(value.requested_mode))
			)
				return null;
			if (
				(value.layout !== undefined && !knownPanelLayout(value.layout)) ||
				(value.placements !== undefined &&
					(!value.placements ||
						typeof value.placements !== "object" ||
						Array.isArray(value.placements) ||
						typeof value.placements.compact !== "boolean" ||
						typeof value.placements.window !== "boolean"))
			)
				return null;
			if (
				(value.error !== undefined && typeof value.error !== "string") ||
				(value.input_notice !== undefined && typeof value.input_notice !== "string")
			)
				return null;
			return {
				mode: value.mode,
				layout: value.layout,
				placements: value.placements
					? { compact: value.placements.compact, window: value.placements.window }
					: { compact: value.available, window: false },
				available: value.available,
				active: value.active,
				pending: value.pending === true,
				requested_mode: value.requested_mode,
				error: (value.error || "").slice(0, 240),
				input_notice: (value.input_notice || "").slice(0, 240),
				inside: value.inside_steam === true,
				missing: missing(value.problems),
			};
		};
		const panelProblem = reply =>
			typeof reply.error === "string" && reply.error && !/^(unknown|unhandled\b)/i.test(reply.error)
				? reply.error.slice(0, 240)
				: "Panel controls are unavailable. Select Retry to check again.";
		const troubles = () => {
			const found = panelState && panelState.missing;
			if (!found) return [];
			if (!found.length) return [col(GREY, T("s.panel_none_missing"))];
			return [col("#fff", T("s.panel_missing"), 20, true), ...found.map(message => col(WARN, message))];
		};
		const paintPanel = () => {
			if (!page.alive() || !page.showing("Panel status")) return;
			const focused = panelSection.contains(document.activeElement);
			const status = panelBusy
				? panelMoving
					? "Panel operation pending."
					: T("c.loading")
				: panelError
					? "Panel status unavailable."
					: "Panel status confirmed.";
			const pages = [
				() => {
					const line = col(panelError ? WARN : "#fff", status, 18);
					line.setAttribute("role", "status");
					line.setAttribute("aria-live", "polite");
					return [line];
				},
			];
			if (panelState) {
				const host =
					panelState.mode === "embedded"
						? "Recovery: Framey is inside Steam."
						: panelState.mode === "dashboard"
							? "Legacy panel host: Steam dashboard."
							: panelState.mode === "floating"
								? "Legacy panel host: floating."
								: "Panel host: " + panelState.mode + ".";
				pages.push(
					...page.textScreens(host),
					...page.textScreens(
						"Native window available: " +
							(panelState.available ? "yes" : "no") +
							". Active: " +
							(panelState.active ? "yes" : "no") +
							".",
					),
				);
			}
			if (panelError) pages.push(...page.textScreens(panelError, WARN));
			if (panelState && panelState.input_notice) pages.push(...page.textScreens(panelState.input_notice));
			if (panelState && panelState.inside) pages.push(...page.textScreens(T("s.panel_inside"), WARN));
			if (panelState && panelState.missing)
				panelState.missing.forEach(message => pages.push(...page.textScreens(message, WARN)));
			pages.push(() => [
				row(
					k.btn(T("c.retry"), requestPanel, { disabled: panelInFlight }),
					panelError && k.reportButton(panelReport || { error: panelError, code: "panel_status_failed" }),
				),
			]);
			const at = page.turn(pages.length);
			if (page.window)
				return page.window.show(
					T("s.panel"),
					[
						col(panelError ? WARN : "#fff", status, 20, true),
						panelState &&
							col(
								"#fff",
								T("s.panel_host", { mode: panelState.mode }) +
									"\n" +
									T(panelState.active ? "s.panel_active" : "s.panel_idle") +
									"\n" +
									T(panelState.available ? "s.panel_window" : "s.panel_no_window"),
							),
						panelError && col(WARN, panelError),
						panelState && panelState.inside && col(WARN, T("s.panel_inside")),
						...troubles(),
						panelState && panelState.input_notice && col("#fff", panelState.input_notice),
						k.btn(T("c.retry"), requestPanel, { disabled: panelInFlight }),
						panelError && k.reportButton(panelReport || { error: panelError, code: "panel_status_failed" }),
					],
					{ back: page.support },
				);
			panelSection.replaceChildren(
				...(page.plain ? [...pages.flatMap(part => part()), row(k.btn(T("c.back"), page.support))] : pages[at]()),
			);
			page.setNavigation(
				pages.length,
				"Panel status",
				index => {
					page.turnTo(index);
					paintPanel();
				},
				page.support,
			);
			if (focused) (panelSection.querySelector('[role="button"][aria-disabled="false"]') || panelSection).focus();
		};
		const requestPanel = () => {
			if (!page.alive() || panelInFlight) return;
			const serial = ++panelSerial;
			const wasMoving = panelMoving;
			panelAttempted = panelInFlight = panelBusy = true;
			panelError = "";
			panelReport = null;
			paintPanel();
			const finishPanel = reply => {
				if (!page.alive() || serial !== panelSerial) return;
				panelInFlight = false;
				const actual = panelStatus(reply);
				if (actual) {
					panelState = actual;
					panelBusy = panelMoving = actual.pending;
					panelError = actual.error;
					if (knownPanelLayout(actual.layout) && typeof privateApi.setPanelLayout === "function")
						privateApi.setPanelLayout(actual.layout);
				} else {
					panelBusy = panelMoving = wasMoving;
					panelError = reply.error
						? panelProblem(reply)
						: "Framey did not confirm the panel status. Select Retry to check again.";
				}
				panelReport = panelError ? page.supportError(panelError, "panel_status_failed") : null;
				paintPanel();
			};
			return call("panel_status").then(finishPanel, error =>
				finishPanel({ error: String((error && error.message) || T("c.noanswer")) }),
			);
		};
		let unlisten = null;
		try {
			unlisten = privateApi.listen("panel_mode", value => {
				if (!page.alive()) return;
				const actual = panelStatus(value);
				if (!actual) return;
				if (!actual.missing && panelState) actual.missing = panelState.missing;
				panelSerial++;
				panelAttempted = true;
				panelInFlight = false;
				panelState = actual;
				panelBusy = panelMoving = actual.pending;
				panelError = actual.error;
				panelReport = panelError ? page.supportError(panelError, "panel_mode_failed") : null;
				if (knownPanelLayout(actual.layout) && typeof privateApi.setPanelLayout === "function")
					privateApi.setPanelLayout(actual.layout);
				paintPanel();
			});
		} catch (error) {
			if (typeof privateApi.diagnostic === "function") privateApi.diagnostic("core.event_failed");
		}
		return {
			section: panelSection,
			show() {
				paintPanel();
				if (!panelAttempted) requestPanel();
			},
			stop() {
				panelSerial++;
				if (typeof unlisten === "function") unlisten();
			},
		};
	};
})();
