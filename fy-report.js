(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.report) return;

	const blankTitle = "Framey problem report";
	const blankBody = "## Steps to reproduce\n1. \n\n## Expected behavior\n\n## Actual behavior\n";
	const basicTemplate = blankTitle + "\n\n" + blankBody;
	const limitText = (value, limit) => (typeof value === "string" ? value.slice(0, limit) : "");
	const repositoryUrl = value => {
		if (typeof value !== "string" || value.length > 240) return null;
		const match = /^https:\/\/github\.com\/([A-Za-z0-9][A-Za-z0-9-]{0,38})\/([A-Za-z0-9_.-]{1,100})\/?$/.exec(value);
		return match && ![".", ".."].includes(match[2]) ? "https://github.com/" + match[1] + "/" + match[2] : null;
	};
	const configuredRepository = () => repositoryUrl((window.FY_RUNTIME || {}).report_repository);
	const sameRepository = (first, second) => !!first && !!second && first.toLowerCase() === second.toLowerCase();
	const validIssueUrl = (value, repository) => {
		if (typeof value !== "string" || value.length > 7500 || !repository) return false;
		try {
			const url = new URL(value);
			return (
				url.href.length <= 7500 &&
				url.origin === "https://github.com" &&
				!url.username &&
				!url.password &&
				!url.hash &&
				url.pathname.toLowerCase() === new URL(repository).pathname.toLowerCase() + "/issues/new" &&
				[...url.searchParams.keys()].every(key => key === "title" || key === "body")
			);
		} catch (error) {
			return false;
		}
	};
	const request = (method, payload) => {
		try {
			return Promise.resolve(core.call(method, payload)).then(
				value =>
					value && typeof value === "object" && !Array.isArray(value) ? value : { error: true, code: "unavailable" },
				() => ({ error: true, code: "unavailable" }),
			);
		} catch (error) {
			return Promise.resolve({ error: true, code: "unavailable" });
		}
	};
	const reportContext = value => {
		const context = value && typeof value === "object" ? value : {};
		const result = {};
		if (context.plugin && typeof context.plugin === "object") {
			result.plugin = {};
			for (const key of ["name", "version"]) result.plugin[key] = limitText(context.plugin[key], 160);
			result.plugin.source = ["decky_stable", "decky_testing", "framey", "local", "native"].includes(
				context.plugin.source,
			)
				? context.plugin.source
				: "";
		}
		if (typeof context.error === "string") result.error = context.error.slice(0, 1000);
		if (typeof context.code === "string") result.code = context.code.slice(0, 64);
		let records = context.diagnostics;
		if (typeof core.diagnostics === "function") {
			try {
				records = core.diagnostics();
			} catch (error) {
				records = [];
			}
		}
		if (Array.isArray(records))
			result.diagnostics = records
				.slice(0, 24)
				.filter(
					record =>
						record &&
						typeof record === "object" &&
						/^[a-z][a-z0-9_.]{0,63}$/.test(record.code) &&
						Number.isInteger(record.count) &&
						record.count > 0,
				)
				.map(record => ({ code: record.code, count: Math.min(record.count, 9999) }));
		return result;
	};
	const DIAGNOSTICS_HEAD = "\n\n## Optional diagnostics\n";
	/* The service also tidies spaces and a few signs. That hides nothing, so it does not count as a change. */
	const wording = text =>
		text
			.normalize("NFKC")
			.replace(/</g, "(")
			.replace(/>/g, ")")
			.replace(/[^\P{C}\s]/gu, "")
			.replace(/\s+/g, " ")
			.trim();
	const element = (tag, style, text) => {
		const node = document.createElement(tag);
		node.dataset.fy = "core";
		node.style.cssText = style || "";
		if (text !== undefined) node.textContent = text;
		return node;
	};
	const button = (label, action) => {
		const node = element(
			"button",
			"font:inherit;font-size:19px;font-weight:700;color:#fff;background:#075bff;border:0;border-radius:12px;padding:10px 14px;min-height:48px",
			label,
		);
		node.type = "button";
		node.addEventListener("click", event => {
			if (__trusted(event)) action();
		});
		return node;
	};
	const labelled = (labelText, input) => {
		const label = element("label", "display:flex;flex-direction:column;gap:6px;margin-top:14px;font-size:19px");
		label.append(element("span", "font-weight:700", labelText), input);
		return label;
	};
	const inputStyle =
		"box-sizing:border-box;width:100%;min-height:48px;font:inherit;font-size:18px;line-height:1.45;color:#fff;background:#000;border:1px solid #62627a;border-radius:8px;padding:10px;resize:none;overflow:hidden";
	/* In the Framey window a report has the window's own size, so Close stays where it was. There is room for whole paragraphs. Steam's small panel shows three short lines at a time. */
	const WIDTH = 560,
		HEIGHT = 520;
	const SMALL = { columns: 14, lines: 3, most: 80 };
	const room = () => {
		const roomy = typeof core.singleWindow === "function" && core.singleWindow();
		if (!roomy) return null;
		const limit = (value, low, high) => Math.max(low, Math.min(high, Math.floor(value)));
		const columns = limit((Math.min(window.innerWidth - 22, WIDTH) - 80) / 11.5, 24, 48),
			lines = limit((Math.min(window.innerHeight - 22, HEIGHT) - 230) / 28, 6, 13);
		return {
			details: { columns, lines, most: 4000 },
			diagnostics: { columns, lines: Math.max(3, lines - 6), most: 1200 },
			title: { columns, lines: 4, most: 160 },
			text: { columns, lines, most: 4000 },
		};
	};
	const windowStyle = () => {
		const style = element("style");
		style.textContent = `
.fy-report-window{width:${WIDTH}px!important;max-height:${HEIGHT}px!important;padding:12px 18px!important;border:0!important;border-radius:32px!important;background:#101018!important;font:400 20px/1.4 "Motiva Sans","Noto Sans",system-ui,sans-serif!important}
.fy-report-window h2{font-size:26px!important;font-weight:600}
.fy-report-window button{min-height:64px!important;min-width:64px;padding:0 22px!important;border:3px solid transparent!important;border-radius:22px!important;background:#1d1d2b!important;font-size:20px!important;outline:0}
.fy-report-window button[data-main]{background:#4168d8!important}
.fy-report-window button:is(:hover,:focus-visible){border-color:#5585ff!important}
.fy-report-window button[data-main]:is(:hover,:focus-visible){border-color:#fff!important}
.fy-report-window button:disabled{opacity:.45}
.fy-report-window :is(textarea,input:not([type="checkbox"])){border:3px solid transparent!important;border-radius:18px!important;background:#1d1d2b!important;font-size:20px!important;line-height:28px!important;outline:0}
.fy-report-window :is(textarea,input):focus{border-color:#5585ff!important}
.fy-report-window [data-report-page]{height:auto!important}
.fy-report-window [data-report-name],.fy-report-window nav div{color:#a9a9bd!important}
.fy-report-window [data-report-page] label{min-height:64px!important}`;
		return style;
	};
	let active = null;
	const cleanup = action => {
		try {
			action();
		} catch (error) {
			try {
				if (typeof core.diagnostic === "function") core.diagnostic("core.cleanup_failed");
			} catch (unavailable) {}
		}
	};

	const close = () => {
		if (!active) return;
		const view = active;
		active = null;
		view.closed = true;
		try {
			cleanup(() => {
				if (view.observer) view.observer.disconnect();
			});
			cleanup(() => window.removeEventListener("pagehide", close));
			cleanup(() => view.root.remove());
			view.background.forEach(([node, inert]) =>
				cleanup(() => {
					if (inert === null) node.removeAttribute("inert");
					else node.setAttribute("inert", inert);
				}),
			);
			cleanup(() => {
				const target =
					view.origin && view.origin.isConnected
						? view.origin
						: view.originRegion && view.originRegion.querySelector('[role="tab"][aria-selected="true"]');
				if (target && typeof target.focus === "function") target.focus();
			});
		} finally {
			view.resolve({ closed: true });
		}
	};

	const report = context => {
		if (active && active.root.isConnected) {
			active.back.focus();
			return active.promise;
		}
		close();
		const origin = document.activeElement;
		const originRegion = document.querySelector('[role="region"][aria-label="Framey"]');
		const sourceTab = typeof core.tab === "function" ? core.tab() : null;
		const root = element(
			"div",
			"position:fixed;inset:0;z-index:100001;display:flex;align-items:flex-start;justify-content:flex-end;box-sizing:border-box;padding:11px;background:rgba(0,0,0,.65)",
		);
		const dialog = element(
			"section",
			"box-sizing:border-box;width:520px;max-width:100%;height:calc(100vh - 22px);max-height:620px;overflow:hidden;display:flex;flex-direction:column;gap:6px;background:#000;color:#fff;border:2px solid #ff35c8;border-radius:16px;padding:10px;font:20px/1.35 sans-serif;box-shadow:0 8px 28px rgba(0,0,0,.4)",
		);
		dialog.setAttribute("role", "dialog");
		dialog.setAttribute("aria-modal", "true");
		dialog.setAttribute("aria-labelledby", "fy-report-heading");
		const space = room();
		if (space) {
			dialog.className = "fy-report-window";
			root.style.justifyContent = "center";
			root.append(windowStyle());
		}
		const heading = element("h2", "font-size:20px;line-height:1.2;margin:0;flex:1", "Report to Framey");
		heading.id = "fy-report-heading";
		const top = element("div", "display:flex;align-items:center;gap:12px");
		const closeButton = button("Close", close);
		closeButton.setAttribute("aria-label", "Close report");
		top.append(heading, closeButton);
		const privacy = element(
			"p",
			"font-size:18px;color:#b9b9cc;margin:12px 0",
			"Read the whole report before you send it. Framey hides private details it recognizes, but it cannot know every name. Look for names, accounts and places, and delete them. Review and edit this draft, including any diagnostics. Opening GitHub sends the draft to GitHub. It becomes public only if you submit it there.",
		);
		const destination = element("input", inputStyle);
		destination.readOnly = true;
		destination.setAttribute("aria-label", "Framey issue destination");
		const title = element("input", inputStyle);
		title.maxLength = 160;
		title.value = blankTitle;
		const body = element("textarea", inputStyle);
		body.rows = 7;
		body.maxLength = 10000;
		body.value = blankBody;
		const diagnostics = element("textarea", inputStyle);
		diagnostics.rows = 4;
		diagnostics.maxLength = 1200;
		const include = element("input", "width:28px;height:28px;flex:none");
		include.type = "checkbox";
		const includeLabel = element("label", "display:flex;gap:12px;align-items:center;min-height:48px;font-size:19px");
		includeLabel.append(include, element("span", "", "Include diagnostics"));
		const removeDiagnostics = button("Remove diagnostics", () => {
			diagnostics.value = "";
			include.checked = false;
			changed();
		});
		const diagnosticChoices = element("div", "display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:6px");
		diagnosticChoices.append(includeLabel, removeDiagnostics);
		const status = element(
			"div",
			"font-size:18px;margin-top:14px;overflow-wrap:anywhere",
			"Preparing a sanitized draft…",
		);
		status.setAttribute("role", "status");
		status.setAttribute("aria-live", "polite");
		const warning = element("div", "font-size:18px;color:#ffd08a;overflow-wrap:anywhere");
		const fallback = element("textarea", inputStyle + ";margin-top:10px");
		fallback.readOnly = true;
		fallback.rows = 6;
		fallback.hidden = true;
		fallback.setAttribute("aria-label", "Sanitized report to copy");
		const actions = element("div", "display:flex;gap:10px;flex-wrap:wrap;margin-top:16px");
		const back = button("Back", close);
		const openButton = button("Open GitHub draft", () => perform("open"));
		openButton.style.background = "#3f68d0";
		openButton.dataset.main = "true";
		const copyButton = button("Copy sanitized report", () => perform("copy"));
		const retry = button("Retry draft", () => prepare());
		retry.hidden = true;
		const basic = button("Copy basic template", () => copyText(basicTemplate));
		basic.hidden = true;
		actions.append(back, openButton, copyButton, retry, basic);
		const storage = element("div");
		storage.hidden = true;
		storage.setAttribute("aria-hidden", "true");
		storage.append(
			labelled("Destination", destination),
			labelled("Issue title", title),
			labelled("Report details", body),
			labelled("Diagnostics (editable)", diagnostics),
			fallback,
		);
		const pageArea = element("div", "flex:1;min-height:0;overflow:hidden");
		pageArea.setAttribute("aria-live", "polite");
		let pageIndex = 0,
			reportPages = [],
			editorFocus = null;
		const editors = new Map();
		const chunks = (value, { columns: width, lines: height } = SMALL) => {
			const result = [];
			let part = "",
				lines = 1,
				columns = 0;
			for (const character of String(value || "")) {
				if ((character === "\n" || columns >= width) && lines >= height) {
					result.push(part);
					part = "";
					lines = 1;
					columns = 0;
				}
				if (columns >= width) {
					columns = 0;
					lines++;
				}
				part += character;
				if (character === "\n") {
					lines++;
					columns = 0;
				} else columns++;
			}
			result.push(part);
			return result;
		};
		/* The same, but by what really fits: letters differ in width, and Japanese or Korean ones need twice the room. "fits" says whether a text fits the probe. Without the page kit, or before anything has a size, the letters are counted. */
		const measured = (value, shape, probe, fits) => {
			const cutAt = core.kit && core.kit.cutAt;
			probe.style.cssText +=
				";position:absolute;visibility:hidden;left:0;top:0;box-sizing:border-box;width:" + pageArea.clientWidth + "px";
			probe.tabIndex = -1;
			probe.setAttribute("aria-hidden", "true");
			dialog.append(probe);
			try {
				if (!space || !cutAt || !(probe.clientHeight > 0)) return chunks(value, shape);
				const result = [];
				let rest = String(value || "");
				do {
					const end = cutAt(rest.slice(0, shape.most), fits);
					result.push(rest.slice(0, end));
					rest = rest.slice(end);
				} while (rest);
				return result;
			} finally {
				probe.remove();
			}
		};
		const boxStyle = height => inputStyle + ";min-height:0;flex:none;height:" + height + "px";
		const boxParts = (value, shape, height) => {
			const probe = element("textarea", boxStyle(height));
			return measured(value, shape, probe, part => {
				probe.value = part;
				return probe.scrollHeight <= probe.clientHeight;
			});
		};
		const paragraph = text => element("div", "font-size:18px;white-space:pre-wrap;overflow-wrap:anywhere", text);
		const textParts = (value, shape) => {
			const words = paragraph("");
			const probe = section("Name", words);
			probe.style.height = "auto";
			return measured(value, shape, probe, part => {
				words.textContent = part;
				return probe.offsetHeight <= pageArea.clientHeight;
			});
		};
		const section = (name, node) => {
			const result = element("div", "height:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:6px");
			const caption = element("div", "font-size:18px;font-weight:700;color:#ff70d8", name);
			caption.dataset.reportName = "true";
			result.append(caption, node);
			return result;
		};
		const page = (name, node, key) => {
			const result = section(name, node);
			result.dataset.reportPage = key || name;
			reportPages.push(result);
			return result;
		};
		const textPages = (name, value, key) =>
			textParts(value, space ? space.text : SMALL).forEach((part, index, parts) =>
				page(name + (parts.length > 1 ? " · " + (index + 1) + " of " + parts.length : ""), paragraph(part), key),
			);
		const editPages = (name, source, key) => {
			const shape = space ? space[key] : SMALL,
				height = space ? (key === "title" ? 90 : shape.lines * 28 + 26) : 110;
			const split = value => boxParts(value, shape, height);
			let record = editors.get(source);
			if (!record || record.value !== source.value) {
				record = { value: source.value, parts: split(source.value) };
				editors.set(source, record);
			}
			record.parts.forEach((part, index) => {
				const editor = element("textarea", boxStyle(height));
				editor.rows = shape.lines;
				editor.maxLength = shape.most;
				editor.value = part;
				editor.disabled = source.disabled;
				editor.setAttribute("aria-label", name + " part " + (index + 1));
				const store = parts => {
					record.parts.splice(index, 1, ...parts);
					record.value = source.value = record.parts.join("").slice(0, source.maxLength);
				};
				const edit = event => {
					const edited = editor.value.slice(0, shape.most);
					/* A word that an input method is still putting together is not cut up: taking the box away would end it. */
					if (event.isComposing) return store([edited]);
					const parts = split(edited);
					if (parts.length === 1 && !view.reread) {
						store(parts);
						return changed(true);
					}
					const locate = position => {
						let part = 0,
							offset = Math.min(position, edited.length);
						while (part < parts.length - 1 && offset > parts[part].length) offset -= parts[part++].length;
						return { part, offset };
					};
					const start = locate(editor.selectionStart),
						end = locate(editor.selectionEnd);
					editorFocus = {
						key,
						part: index + end.part,
						start: start.part === end.part ? start.offset : end.offset,
						end: end.offset,
					};
					store(parts);
					changed();
				};
				editor.addEventListener("input", edit);
				editor.addEventListener("compositionend", edit);
				const section = page(name + " · " + (index + 1) + " of " + record.parts.length, editor, key);
				section.dataset.reportPart = String(index);
			});
		};
		const pageLabel = element("div", "flex:1;text-align:center;font-size:16px;color:#ff70d8");
		const previous = button("Previous", () => move(-1));
		const next = button("Next", () => move(1));
		const pager = element("nav", "display:flex;gap:8px;align-items:center;flex:none");
		pager.setAttribute("aria-label", "Report pages");
		pager.append(previous, pageLabel, next);
		const showPage = () => {
			pageIndex = Math.max(0, Math.min(pageIndex, reportPages.length - 1));
			reportPages.forEach((section, index) => {
				section.hidden = index !== pageIndex;
				section.style.display = section.hidden ? "none" : "flex";
			});
			previous.disabled = pageIndex === 0;
			next.disabled = pageIndex === reportPages.length - 1;
			pageLabel.textContent = pageIndex + 1 + " of " + reportPages.length;
		};
		const isPage = (section, key, part) =>
			[section, ...section.querySelectorAll("[data-report-page]")].some(
				node => node.dataset.reportPage === key && (part === undefined || node.dataset.reportPart === String(part)),
			);
		const findPage = (key, part) => reportPages.findIndex(section => isPage(section, key, part));
		/* In the window, short sections share a sheet: about, details, diagnostics, share. */
		const SHEET = { privacy: 0, title: 0, diagnostics: 2, destination: 2, warning: 3, status: 3 };
		const BUTTONS = { include: 2, remove: 2, open: 3, copy: 3, retry: 3, basic: 3 };
		const sheets = sections => {
			const result = [];
			let last = null;
			for (const section of sections) {
				const key = section.dataset.reportPage,
					/* The notice shares the last sheet while there is room for it: before anything was sent or went wrong. */
					group =
						key === "notice" && !warning.textContent && !view.showFeedback ? 3 : (BUTTONS[key] ?? SHEET[key] ?? null);
				const full = key === "diagnostics" && last === 2;
				if (group === null || group !== last || full)
					result.push(element("div", "height:100%;display:flex;flex-direction:column;gap:10px"));
				if (key in BUTTONS) {
					section.querySelector("[data-report-name]").remove();
					let row = result[result.length - 1].querySelector("[data-report-row]");
					if (!row) {
						row = element("div", "display:flex;flex-wrap:wrap;gap:10px;align-items:center");
						row.dataset.reportRow = "true";
						result[result.length - 1].append(row);
					}
					row.append(section);
				} else result[result.length - 1].append(section);
				last = group;
			}
			return result;
		};
		/* Whatever does not fit on a sheet goes on to a sheet of its own, so nothing is ever cut off. */
		const spill = () => {
			for (let index = 0; index < reportPages.length; index++) {
				const sheet = reportPages[index];
				let rest = null;
				while (sheet.childElementCount > 1 && sheet.scrollHeight > sheet.clientHeight + 1) {
					if (!rest) {
						rest = sheet.cloneNode(false);
						sheet.after(rest);
						reportPages.splice(index + 1, 0, rest);
					}
					rest.prepend(sheet.lastElementChild);
				}
			}
		};
		const fallbackHeight = space ? space.text.lines * 28 + 26 : 110;
		const refreshPages = () => {
			const focused = pageArea.contains(document.activeElement) ? document.activeElement : null;
			const focusLabel = focused && focused.getAttribute("aria-label");
			const selection =
				focused && typeof focused.selectionStart === "number" ? [focused.selectionStart, focused.selectionEnd] : null;
			reportPages = [];
			textPages("Review before sharing", privacy.textContent, "privacy");
			const readAgain = key =>
				view.reread && view.reread.key === key && textPages("Read it once more", view.reread.message, "reread");
			readAgain("title");
			editPages("Issue title", title, "title");
			readAgain("details");
			editPages("Report details", body, "details");
			readAgain("diagnostics");
			editPages("Diagnostics", diagnostics, "diagnostics");
			page("Diagnostics choice", includeLabel, "include");
			page("Remove diagnostics", removeDiagnostics, "remove");
			textPages("Destination", destination.value, "destination");
			if (view.notice) textPages("Please note", view.notice, "notice");
			if (warning.textContent) textPages("Warning", warning.textContent, "warning");
			textPages("Status", status.textContent, "status");
			page("Share after review", openButton, "open");
			page("Copy after review", copyButton, "copy");
			if (!retry.hidden) page("Prepare again", retry, "retry");
			if (!basic.hidden) page("Without diagnostics", basic, "basic");
			if (!fallback.hidden)
				boxParts(fallback.value, space ? space.text : SMALL, fallbackHeight).forEach((part, index, parts) => {
					const excerpt = element("textarea", boxStyle(fallbackHeight));
					excerpt.readOnly = true;
					excerpt.value = part;
					excerpt.rows = 3;
					excerpt.setAttribute("aria-label", "Sanitized report part " + (index + 1) + " of " + parts.length);
					page("Sanitized report · " + (index + 1) + " of " + parts.length, excerpt, "fallback");
				});
			if (space) reportPages = sheets(reportPages);
			pageArea.replaceChildren(...reportPages);
			if (space) spill();
			if (editorFocus) {
				const wanted = editorFocus;
				editorFocus = null;
				const destinationPage = findPage(wanted.key, wanted.part);
				if (destinationPage >= 0) {
					pageIndex = destinationPage;
					showPage();
					const editor =
						reportPages[pageIndex].querySelector(
							`[data-report-page="${wanted.key}"][data-report-part="${wanted.part}"] textarea`,
						) || reportPages[pageIndex].querySelector("textarea");
					editor.focus({ preventScroll: true });
					editor.setSelectionRange(wanted.start, wanted.end);
					return;
				}
			}
			showPage();
			if (focused) {
				const replacement = [...reportPages[pageIndex].querySelectorAll("textarea,input,button")].find(
					node => node === focused || (focusLabel && node.getAttribute("aria-label") === focusLabel),
				);
				if (replacement && !replacement.disabled) {
					replacement.focus({ preventScroll: true });
					if (selection) replacement.setSelectionRange(...selection);
				}
			}
		};
		const move = delta => {
			refreshPages();
			pageIndex += delta;
			showPage();
			const control = reportPages[pageIndex].querySelector("textarea,input,button");
			(control && !control.disabled ? control : delta > 0 ? next : previous).focus({ preventScroll: true });
		};
		const bottom = element("div", "display:flex;gap:8px;flex:none;align-items:center");
		bottom.append(back, pager);
		pager.style.flex = "1";
		status.hidden = warning.hidden = true;
		dialog.append(top, pageArea, status, warning, storage, bottom);
		root.append(dialog);
		const view = {
			root,
			origin,
			originRegion,
			back,
			closed: false,
			busy: false,
			loading: true,
			ready: false,
			repository: configuredRepository(),
			background: [...document.body.children].map(node => [node, node.getAttribute("inert")]),
		};
		view.promise = new Promise(resolve => {
			view.resolve = resolve;
		});
		active = view;
		const alive = () => {
			if (active !== view || view.closed) return false;
			if (!root.isConnected || (sourceTab !== null && typeof core.tab === "function" && core.tab() !== sourceTab)) {
				close();
				return false;
			}
			return true;
		};
		const showStatus = (message, failed) => {
			if (!alive()) return;
			status.textContent = message;
			status.style.color = failed ? "#ff70d8" : "#fff";
			refreshPages();
			if (view.showFeedback) {
				pageIndex = findPage("status");
				showPage();
			}
		};
		const setControls = () => {
			const locked = view.loading || view.busy;
			[title, body, diagnostics, include].forEach(node => {
				node.disabled = locked;
			});
			removeDiagnostics.disabled = locked || !diagnostics.value;
			openButton.disabled = locked || !view.ready || !view.repository;
			copyButton.disabled = locked || !view.ready;
			retry.disabled = basic.disabled = locked;
			dialog.setAttribute("aria-busy", String(locked));
			destination.value = view.repository
				? view.repository + "/issues/new"
				: "Framey issue repository is not configured";
		};
		const syncControls = () => {
			setControls();
			refreshPages();
		};
		/* "here": the text still fits its box, so the page being written on stays. The other pages are made again when the person turns to them. */
		const changed = here => {
			if (!alive()) return;
			view.showFeedback = false;
			view.reread = null;
			fallback.hidden = true;
			fallback.value = "";
			warning.textContent = "";
			const say = "Review your changes before opening or copying the draft.";
			if (here !== true) {
				syncControls();
				return showStatus(say, false);
			}
			setControls();
			status.textContent = say;
			status.style.color = "#fff";
		};
		[title, body, diagnostics].forEach(node => node.addEventListener("input", changed));
		include.addEventListener("change", changed);
		const copyText = async text => {
			if (!alive() || view.busy) return;
			view.showFeedback = true;
			view.busy = true;
			syncControls();
			try {
				if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") throw new Error("unavailable");
				await navigator.clipboard.writeText(text);
				showStatus("Copied. Review it before sharing; Framey has not submitted an issue.", false);
			} catch (error) {
				if (!alive()) return;
				fallback.value = text;
				fallback.hidden = false;
				showStatus("Copy failed. Select and copy the reviewed text below.", true);
				pageIndex = findPage("fallback");
				showPage();
				const excerpt = reportPages[pageIndex].querySelector("textarea");
				excerpt.focus();
				excerpt.select();
			} finally {
				if (alive()) {
					view.busy = false;
					syncControls();
				}
			}
		};
		const prepare = async (initial = false) => {
			if (!alive() || view.busy) return;
			view.loading = true;
			view.ready = false;
			view.reread = null;
			view.notice = "";
			syncControls();
			retry.hidden = true;
			basic.hidden = true;
			fallback.hidden = true;
			fallback.value = "";
			showStatus("Preparing a sanitized draft…", false);
			let payload;
			try {
				payload = reportContext(context);
			} catch (error) {
				payload = {};
			}
			const draft = await request("report_draft", payload);
			if (!alive()) return;
			const repository = repositoryUrl(draft.repository);
			const expected = configuredRepository() || view.repository;
			if (
				draft.error ||
				(draft.repository && !repository) ||
				(expected && repository && !sameRepository(expected, repository)) ||
				typeof draft.title !== "string" ||
				typeof draft.body !== "string" ||
				(draft.diagnostics != null && typeof draft.diagnostics !== "string")
			) {
				title.value = blankTitle;
				body.value = blankBody;
				diagnostics.value = "";
				include.checked = false;
				retry.hidden = false;
				basic.hidden = false;
				showStatus(
					["repository_missing", "missing_repository"].includes(draft.code)
						? "The Framey issue repository is not configured. Copy a basic template or retry after configuration is restored."
						: "Could not prepare the draft. Retry, or copy a basic template without plugin details.",
					true,
				);
			} else {
				view.repository = repository;
				view.ready = true;
				title.value = draft.title.slice(0, 160);
				body.value = draft.body.slice(0, 10000);
				diagnostics.value = limitText(draft.diagnostics, 1200);
				include.checked = !!diagnostics.value;
				warning.textContent = limitText(draft.warning, 500);
				view.notice = limitText(draft.notice, 500);
				showStatus(
					repository
						? "Review every field before opening GitHub or copying the report."
						: "The Framey issue repository is not configured. You can still copy the sanitized report.",
					!repository,
				);
			}
			view.loading = false;
			syncControls();
			if (initial) dialog.scrollTop = 0;
		};
		/* Puts the final text into the fields when words were hidden after the person last read it. True when that happened. */
		const readOnceMore = (sent, linked, kind) => {
			const withDiagnostics = !!sent.diagnostics.trim(),
				text = sent.body + (withDiagnostics ? DIAGNOSTICS_HEAD + sent.diagnostics : "");
			if (wording(sent.title) === wording(linked.title) && wording(text) === wording(linked.body)) return false;
			const at = withDiagnostics ? linked.body.lastIndexOf(DIAGNOSTICS_HEAD) : -1,
				details = at < 0 ? linked.body : linked.body.slice(0, at);
			const key =
				wording(sent.title) !== wording(linked.title)
					? "title"
					: wording(sent.body) !== wording(details)
						? "details"
						: "diagnostics";
			title.value = linked.title;
			body.value = details;
			if (withDiagnostics) {
				diagnostics.value = at < 0 ? "" : linked.body.slice(at + DIAGNOSTICS_HEAD.length);
				include.checked = !!diagnostics.value;
			}
			const message =
				"Framey left out more text that may be private. Read it once more, then " +
				(kind === "copy" ? "copy it." : "open the draft.");
			view.busy = view.showFeedback = false;
			view.reread = { key, message };
			syncControls();
			showStatus(message, false);
			pageIndex = findPage("reread");
			showPage();
			next.focus({ preventScroll: true });
			return true;
		};
		const perform = async kind => {
			view.showFeedback = true;
			if (!alive() || view.busy || view.loading || !view.ready || (kind === "open" && !view.repository)) return;
			const payload = {
				title: title.value.slice(0, 160),
				body: body.value.slice(0, 10000),
				diagnostics: include.checked ? diagnostics.value.slice(0, 1200) : "",
			};
			if (!payload.title.trim()) {
				showStatus("Add an issue title first.", true);
				title.focus();
				return;
			}
			view.busy = true;
			view.reread = null;
			syncControls();
			fallback.hidden = true;
			fallback.value = "";
			showStatus("Checking the edited draft…", false);
			const linked = await request("report_link", payload);
			if (!alive()) return;
			const repository = repositoryUrl(linked.repository);
			const expected = configuredRepository() || view.repository;
			const missingRepository = !linked.repository && linked.code === "repository_missing" && linked.url == null;
			const valid =
				(missingRepository || (repository && (!expected || sameRepository(repository, expected)))) &&
				typeof linked.title === "string" &&
				linked.title.length <= 160 &&
				typeof linked.body === "string" &&
				linked.body.length <= 20000;
			if (
				!valid ||
				(linked.error && linked.code !== "too_long") ||
				(linked.url != null && !validIssueUrl(linked.url, repository || view.repository))
			) {
				view.busy = false;
				basic.hidden = false;
				syncControls();
				showStatus(
					"Could not verify a sanitized Framey draft. No browser was opened. Retry, or copy a basic template without plugin details.",
					true,
				);
				return;
			}
			const sanitizedText = linked.title + "\n\n" + linked.body;
			if (missingRepository) view.repository = null;
			else if (repository) view.repository = repository;
			warning.textContent = limitText(linked.warning, 500);
			if (readOnceMore(payload, linked, kind)) return;
			if (kind === "copy") {
				view.busy = false;
				await copyText(sanitizedText);
				return;
			}
			if (!linked.url) {
				view.busy = false;
				syncControls();
				fallback.value = sanitizedText;
				fallback.hidden = false;
				showStatus(
					missingRepository
						? "The Framey issue destination is unavailable. Copy the sanitized report instead; no browser was opened."
						: linked.code === "too_long"
							? "This report is too long for a GitHub link. Copy the sanitized report instead; no browser was opened."
							: "A GitHub draft link could not be prepared. Copy the sanitized report instead; no browser was opened.",
					true,
				);
				return;
			}
			const opened = await request("report_open", payload);
			if (!alive()) return;
			const invalidDestination =
				(opened.repository != null && !sameRepository(repositoryUrl(opened.repository), view.repository)) ||
				(opened.url != null && !validIssueUrl(opened.url, view.repository));
			if (opened.error || opened.requested !== true || invalidDestination) {
				fallback.value = sanitizedText;
				fallback.hidden = false;
				showStatus(
					"Browser launch was not confirmed. Copy the sanitized report and open the Framey issue destination shown above.",
					true,
				);
			} else
				showStatus(
					opened.in_steam === true
						? "The draft is open in Steam. Sign in to GitHub if needed, review it, and submit it yourself. Framey has not created an issue."
						: "Browser launch requested. Sign in if needed, review the draft on GitHub, and submit it yourself. Framey has not created an issue.",
					false,
				);
			view.busy = false;
			syncControls();
		};
		dialog.addEventListener("keydown", event => {
			if (!__trusted(event)) return;
			if (event.key === "Escape") {
				event.preventDefault();
				event.stopPropagation();
				close();
				return;
			}
			if (event.key !== "Tab") return;
			const controls = [...dialog.querySelectorAll("button,input,textarea")].filter(
				node => !node.disabled && !node.hidden && !node.closest("[hidden]") && node.tabIndex >= 0,
			);
			const first = controls[0],
				last = controls[controls.length - 1];
			if (event.shiftKey && document.activeElement === first) {
				event.preventDefault();
				last.focus();
			} else if (!event.shiftKey && document.activeElement === last) {
				event.preventDefault();
				first.focus();
			}
		});
		view.observer = new MutationObserver(() => {
			if (!root.isConnected && active === view) close();
		});
		view.background.forEach(([node]) => node.setAttribute("inert", ""));
		document.body.append(root);
		view.observer.observe(document.body, { childList: true });
		window.addEventListener("pagehide", close);
		syncControls();
		closeButton.focus({ preventScroll: true });
		dialog.scrollTop = 0;
		prepare(true);
		return view.promise;
	};
	report.close = report.dispose = close;
	Object.defineProperty(core, "report", { value: report });
})();
