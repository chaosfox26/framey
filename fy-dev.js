(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || framey.devReady) return;
	framey.devReady = true;
	const RED = "#ff35c8",
		GREEN = "#fff",
		GREY = "#fff",
		BLUE = "#075bff";
	const EXPOSURE = {
		exposed: ["Debug port is open to other devices", RED],
		loopback: ["Debug port is reachable from this device only", GREEN],
		closed: ["Debug port is closed", GREY],
		unknown: ["Debug port state could not be checked", GREY],
	};
	const REPORT_CONTEXTS = {
		developer_diagnostics: "Report a problem with Framey's Developer page.",
		developer_diagnostics_failed: "The Developer page could not collect diagnostics.",
		developer_debug_targets_failed: "The Developer page could not discover Steam debug targets.",
		developer_status_failed: "The Developer page could not refresh loader status.",
		developer_module_list_failed: "The Developer page could not list installed plugins.",
		developer_hot_reload_failed: "A hot-reload setting change could not be completed.",
	};
	const cut = (v, n) => String(v == null ? "" : v).slice(0, n);
	const failure = e => ({ error: cut((e && e.message) || e || "no answer", 200) });
	const ask = (method, arg) => {
		try {
			return Promise.resolve(privateApi.call(method, arg)).then(
				r => (r && typeof r === "object" ? r : { error: "no answer" }),
				failure,
			);
		} catch (e) {
			return Promise.resolve(failure(e));
		}
	};
	const safe = f => {
		try {
			return f();
		} catch (e) {
			return { error: cut(e && e.message, 200) };
		}
	};
	const mk = (css, text) => {
		const e = document.createElement("div");
		e.dataset.fy = "core";
		e.style.cssText = css;
		if (text) e.textContent = text;
		return e;
	};
	const btn = (label, fn, css) => {
		const b = document.createElement("button");
		b.type = "button";
		b.dataset.fy = "core";
		b.tabIndex = 0;
		b.style.cssText =
			"font:inherit;font-weight:700;color:#fff;background:#075bff;border:0;border-radius:12px;padding:10px 18px;min-height:48px;" +
			(css || "");
		b.textContent = label;
		b.addEventListener("click", ev => __trusted(ev) && fn(ev));
		return b;
	};
	const copy = async (text, report) => {
		if (!text) return report("Nothing to copy yet.", true);
		try {
			if (!window.navigator.clipboard || typeof window.navigator.clipboard.writeText !== "function")
				throw new Error("Clipboard is unavailable");
			await window.navigator.clipboard.writeText(text);
			report("Copied.", false);
		} catch (e) {
			report("Copy failed: " + failure(e).error, true);
		}
	};
	const head = text => mk("font-size:20px;font-weight:700", text);
	const note = (text, color) =>
		mk("font-size:18px;line-height:1.2;white-space:pre-wrap;overflow-wrap:anywhere;color:" + (color || GREY), text);

	const pieces = value => {
		const result = [];
		let part = "",
			lines = 1,
			columns = 0;
		for (const c of String(value || "")) {
			if ((c === "\n" || columns >= 14) && lines >= 3) {
				result.push(part);
				part = "";
				lines = 1;
				columns = 0;
			}
			if (columns >= 14) {
				columns = 0;
				lines++;
			}
			part += c;
			if (c === "\n") {
				lines++;
				columns = 0;
			} else columns++;
		}
		if (part) result.push(part);
		return result;
	};
	const addNotes = (box, text, color) => pieces(text).forEach(part => box.append(note(part, color)));

	const paintExposure = (box, st) => {
		box.replaceChildren();
		const e = EXPOSURE[st && st.exposure && st.exposure.state];
		if (!e) return;
		const row = mk("border:3px solid " + e[1] + ";border-radius:12px;padding:6px");
		row.append(mk("font-size:20px;font-weight:700;color:" + e[1], e[0]));
		const addr = (st.exposure.addresses || []).slice(0, 16).join(", ");
		if (st.exposure.state === "exposed") {
			addNotes(
				box,
				"Listening on " +
					addr +
					". Anyone who can reach this device on your network could control Steam's interface. Framey does not open or close this port; Steam owns it.",
			);
		} else if (addr) addNotes(box, addr);
		box.prepend(row);
	};

	const paintHot = (box, st, list, again, view) => {
		st = st && typeof st === "object" ? st : {};
		box.replaceChildren(head("Hot reload"));
		if (st.error) return addNotes(box, "Failed: " + cut(st.error, 200), RED);
		if (st.warning) addNotes(box, cut(st.warning, 200), RED);
		if (!st.enabled) return box.append(note("Developer mode is off."));
		addNotes(
			box,
			"Reloads a plugin when its files change. Each switch turns itself off after an hour without changes.",
		);
		if (list && list.error) return addNotes(box, "Could not load plugins: " + cut(list.error, 200), RED);
		const on = new Map(
			(Array.isArray(st.hot) ? st.hot : []).filter(h => h && typeof h === "object").map(h => [h.id, h]),
		);
		(Array.isArray(list) ? list : [])
			.filter(m => m && typeof m === "object" && typeof m.id === "string")
			.slice(0, 64)
			.forEach(m => {
				const h = on.get(m.id);
				const label =
					cut(m.name || m.id, 60) +
					(h ? "  (" + cut(h.mode, 20) + ", " + Math.ceil((+h.remaining_s || 0) / 60) + " min left)" : "");
				const row = mk("display:flex;align-items:center;gap:10px;margin-top:8px");
				row.dataset.devModule = m.id;
				const toggle = btn(
					h ? "On" : "Off",
					() => {
						if (!view.alive() || view.pending.has(m.id)) return;
						view.pending.add(m.id);
						toggle.disabled = true;
						toggle.setAttribute("aria-busy", "true");
						ask("dev_set", { id: m.id, hot: !h }).then(r => {
							view.pending.delete(m.id);
							if (!view.alive()) return;
							if (r.error) {
								view.failure("developer_hot_reload_failed");
								framey.toast("Failed: " + cut(r.error, 120), 4000);
							} else {
								view.clearFailure("developer_hot_reload_failed");
								if (r.warning) framey.toast(cut(r.warning, 200), 4000);
							}
							again();
						});
					},
					"width:90px;" + (h ? "background:" + BLUE : ""),
				);
				toggle.setAttribute("aria-label", "Hot reload for " + cut(m.name || m.id, 60) + ": " + (h ? "on" : "off"));
				toggle.setAttribute("aria-pressed", String(!!h));
				toggle.disabled = view.pending.has(m.id);
				if (toggle.disabled) toggle.setAttribute("aria-busy", "true");
				if (label.length > 28 || /[\r\n]/.test(label)) {
					addNotes(box, label);
					row.append(toggle);
				} else row.append(mk("flex:1;font-size:20px;overflow-wrap:anywhere", label), toggle);
				box.append(row);
			});
	};

	const paintTargets = (box, r, view) => {
		box.replaceChildren();
		if (r.error) addNotes(box, cut(r.error, 200), RED);
		const targets = (Array.isArray(r.targets) ? r.targets : []).filter(t => t && typeof t === "object").slice(0, 64);
		targets.forEach(t => {
			const row = mk("");
			const inspector = cut(t.inspector, 4096);
			const button = btn(
				"Copy address",
				() => {
					if (view.alive()) copy(inspector, view.reporter());
				},
				"margin-top:6px",
			);
			button.disabled = !inspector;
			addNotes(row, cut(t.name || "other", 80) + (t.title ? ": " + cut(t.title, 200) : ""));
			addNotes(row, cut(t.url, 4096));
			addNotes(row, inspector, "#fff");
			row.append(button);
			box.append(row);
		});
		if (r.available && !targets.length) box.append(note("The port answered but lists no targets."));
		if (r.hint) addNotes(box, r.hint);
	};

	const snapshot = () =>
		ask("diag").then(core => {
			try {
				const page = safe(() => framey.diag());
				const out = JSON.stringify({ loader: core, page }, null, 2);
				return {
					text: out.length > 60000 ? out.slice(0, 60000) + "\n[cut]" : out,
					error: core.error || (page && page.error),
				};
			} catch (e) {
				const error = "Diagnostics could not be formatted: " + failure(e).error;
				return { text: JSON.stringify({ error }), error };
			}
		});
	const text = () => snapshot().then(r => r.text);
	let live = null;

	const windowRender = box => {
		if (typeof privateApi.devWindow !== "function" || !privateApi.singleWindow || !privateApi.singleWindow())
			return null;
		try {
			live = null;
			return privateApi.devWindow(box, {
				ask,
				copy,
				snapshot,
				cut,
				exposures: EXPOSURE,
				contexts: { label: "Report to Framey", texts: REPORT_CONTEXTS },
			});
		} catch (e) {
			box.classList.remove("fyp");
			return null;
		}
	};
	const render = box => {
		const inWindow = windowRender(box);
		if (inWindow) return inWindow;
		const view = {
			pending: new Set(),
			refresh: 0,
			feedback: 0,
			reportCode: "developer_diagnostics",
		};
		live = view;
		box.replaceChildren();
		box.style.cssText += ";height:100%;min-height:0;overflow:hidden";
		const expo = mk("margin-top:12px"),
			hot = mk("margin-top:16px"),
			dbg = mk("margin-top:16px"),
			dg = mk("margin-top:16px");
		view.alive = () => live === view && box.isConnected && box.contains(hot);
		const feedback = note("");
		feedback.hidden = true;
		const feedbackPages = mk("");
		feedback.setAttribute("role", "status");
		feedback.setAttribute("aria-live", "polite");
		view.reporter = () => {
			const request = ++view.feedback;
			return (message, failed) => {
				if (!view.alive() || request !== view.feedback) return;
				feedback.textContent = message;
				feedback.style.color = failed ? RED : GREEN;
				feedbackPages.replaceChildren();
				addNotes(feedbackPages, message, failed ? RED : GREEN);
				view.layout();
			};
		};
		view.failure = code => {
			if (view.alive() && Object.prototype.hasOwnProperty.call(REPORT_CONTEXTS, code)) view.reportCode = code;
		};
		view.clearFailure = code => {
			if (view.alive() && view.reportCode === code) view.reportCode = "developer_diagnostics";
		};
		const targets = mk("");
		const find = btn("Find debug targets", () => {
			if (!view.alive() || find.disabled) return;
			find.disabled = true;
			find.setAttribute("aria-busy", "true");
			targets.replaceChildren(note("Finding debug targets…"));
			ask("devtools_info").then(r => {
				if (!view.alive()) return;
				find.disabled = false;
				find.removeAttribute("aria-busy");
				if (r.error) view.failure("developer_debug_targets_failed");
				else view.clearFailure("developer_debug_targets_failed");
				paintTargets(targets, r, view);
				view.layout();
			});
		});
		dbg.append(head("Debug targets"), find, targets);
		const out = document.createElement("textarea");
		out.readOnly = true;
		out.setAttribute("aria-label", "Diagnostics output");
		out.rows = 3;
		out.hidden = true;
		const diagnosticPages = mk("");
		out.dataset.fy = "core";
		out.style.cssText =
			"width:100%;box-sizing:border-box;margin-top:8px;font:14px monospace;background:#000;color:#fff;border:1px solid #2a2a3a;border-radius:8px";
		const run = btn("Run diagnostics", () => {
			if (!view.alive() || run.disabled) return;
			run.disabled = true;
			run.setAttribute("aria-busy", "true");
			const report = view.reporter();
			report("Running diagnostics…", false);
			snapshot().then(r => {
				if (!view.alive()) return;
				run.disabled = false;
				run.removeAttribute("aria-busy");
				out.value = r.text;
				diagnosticPages.replaceChildren();
				pieces(r.text).forEach((part, index, parts) => {
					const area = document.createElement("textarea");
					area.dataset.fy = "core";
					area.readOnly = true;
					area.rows = 3;
					area.value = part;
					area.setAttribute("aria-label", "Diagnostics part " + (index + 1) + " of " + parts.length);
					area.style.cssText =
						"width:100%;height:82px;box-sizing:border-box;resize:none;overflow:hidden;font:18px monospace;background:#000;color:#fff;border:1px solid #ff35c8";
					diagnosticPages.append(area);
				});
				if (r.error) view.failure("developer_diagnostics_failed");
				else view.clearFailure("developer_diagnostics_failed");
				report(r.error ? "Diagnostics failed: " + cut(r.error, 200) : "Diagnostics ready.", !!r.error);
			});
		});
		const reportButton = btn("Report to Framey", () => {
			if (!view.alive() || reportButton.disabled) return;
			const showReportFeedback = view.reporter();
			if (typeof privateApi.report !== "function") {
				showReportFeedback("Reporting is unavailable. Refresh Framey and try again.", true);
				return;
			}
			reportButton.disabled = true;
			reportButton.setAttribute("aria-busy", "true");
			const reportContext = { code: view.reportCode, error: REPORT_CONTEXTS[view.reportCode] };
			const finished = result => {
				if (!view.alive()) return;
				reportButton.disabled = false;
				reportButton.removeAttribute("aria-busy");
				if (!result || result.error || result.closed !== true)
					showReportFeedback(
						"The report review could not be confirmed. Refresh Framey and try again. Framey did not submit an issue.",
						true,
					);
				else showReportFeedback("Report review closed. Framey did not submit an issue.", false);
			};
			try {
				showReportFeedback("Review the report before sharing it. Framey does not submit issues.", false);
				Promise.resolve(privateApi.report(reportContext)).then(finished, () => finished(null));
			} catch (error) {
				finished(null);
			}
		});
		const diagnosticActions = mk("display:flex;flex-wrap:wrap;gap:10px;align-items:center");
		diagnosticActions.append(
			run,
			btn("Copy", () => {
				if (view.alive()) copy(out.value, view.reporter());
			}),
			reportButton,
		);
		dg.append(
			head("Diagnostics"),
			note(
				"Versions, status, counters and recent log lines. Recognized sensitive values are hidden; review before sharing.",
			),
			diagnosticActions,
			note("Report to Framey opens an editable review. It does not submit an issue automatically."),
			out,
		);
		const reload = btn("Refresh status", () => {
			if (view.alive()) refresh();
		});
		box.append(feedback, feedbackPages, reload, expo, hot, dbg, dg, diagnosticPages);
		let pageIndex = 0;
		view.layout = focusedModule => {
			if (!view.alive()) return;
			const pages = [
				reload,
				...feedbackPages.children,
				...expo.children,
				...hot.children,
				...Array.from(dbg.children).filter(node => node !== targets),
				...Array.from(targets.children).flatMap(node =>
					node.childElementCount && node.querySelector("button") ? [...node.children] : [node],
				),
				...Array.from(dg.children)
					.filter(node => node !== diagnosticActions && node !== out)
					.flatMap(node => {
						if (node.dataset.devExplanation === "true") return [...node.children];
						if (node.textContent.length <= 80 || node.children.length) return [node];
						node.dataset.devExplanation = "true";
						const parts = pieces(node.textContent).map(part => note(part));
						node.replaceChildren(...parts);
						return parts;
					}),
				...diagnosticActions.children,
				...diagnosticPages.children,
			];
			if (typeof focusedModule === "string") {
				const target = pages.findIndex(node => node.dataset.devModule === focusedModule);
				if (target >= 0) pageIndex = target;
			}
			pageIndex = Math.max(0, Math.min(pageIndex, pages.length - 1));
			pages.forEach((node, index) => {
				node.hidden = index !== pageIndex;
				node.style.display = node.hidden ? "none" : "";
				node.style.marginTop = node.style.marginBottom = "0";
			});
			[expo, hot, dbg, dg, targets, diagnosticActions].forEach(node => {
				node.style.marginTop = "0";
			});
			if (typeof privateApi.setPageNavigation === "function")
				privateApi.setPageNavigation({
					index: pageIndex,
					count: pages.length,
					title: hot.contains(pages[pageIndex])
						? "Developer · Hot reload"
						: dbg.contains(pages[pageIndex])
							? "Developer · Debug targets"
							: dg.contains(pages[pageIndex]) || diagnosticPages.contains(pages[pageIndex])
								? "Developer · Diagnostics"
								: "Developer",
					label: "Developer",
					onPage: index => {
						if (!view.alive()) return;
						pageIndex = index;
						view.layout();
						const current = pages[pageIndex];
						const target = current.matches("button,textarea") ? current : current.querySelector("button,textarea");
						if (target && !target.disabled) target.focus({ preventScroll: true });
					},
					onBack: () => {
						if (pageIndex === 0) return framey.open("#settings");
						pageIndex = 0;
						view.layout();
					},
					onLayout: () => view.layout(),
				});
		};
		view.layout();
		const refresh = () => {
			const request = ++view.refresh;
			return Promise.all([ask("dev_status"), ask("list")]).then(([st, list]) => {
				if (!view.alive() || request !== view.refresh) return;
				if (st.error) view.failure("developer_status_failed");
				else if (list && list.error) view.failure("developer_module_list_failed");
				else {
					view.clearFailure("developer_status_failed");
					view.clearFailure("developer_module_list_failed");
				}
				const at = [...hot.querySelectorAll("button")].indexOf(document.activeElement);
				const focusedRow = at >= 0 && document.activeElement.closest("[data-dev-module]");
				const focusedModule = focusedRow && focusedRow.dataset.devModule;
				paintExposure(expo, st);
				paintHot(hot, st, list, refresh, view);
				view.layout(focusedModule);
				if (at >= 0) (hot.querySelectorAll("button")[at] || box.querySelector("button")).focus();
			});
		};
		return refresh();
	};

	Object.defineProperty(framey, "dev", { value: { render, text } });
})();
