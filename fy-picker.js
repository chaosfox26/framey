(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!framey || !privateApi || framey.pickerReady) return;
	const T = privateApi.word;
	const recordFailure = code => {
		try {
			if (typeof privateApi.diagnostic === "function") privateApi.diagnostic(code);
		} catch {}
	};
	const isolate = (callback, code) => {
		try {
			callback();
			return true;
		} catch {
			recordFailure(code);
			return false;
		}
	};
	const focusSafely = callback => isolate(callback, "picker.focus_failed");
	let busy = false;
	const track = (api, fn) =>
		api.cleanup ? api.cleanup(fn) : api.on({ addEventListener() {}, removeEventListener: fn }, "fy-picker", fn);
	const join = (p, n) => (p ? p + "/" + n : n);
	const rootsOf = r =>
		(Array.isArray(r) ? r : [])
			.slice(0, 16)
			.map(x =>
				typeof x === "string"
					? { id: x, label: x }
					: x && { id: x.root || x.id || x.name, label: x.label || x.name || x.root || x.id },
			)
			.filter(x => x && x.id)
			.map(x => ({ id: String(x.id), label: String(x.label).slice(0, 60) }));

	const concealed = e => {
		if (!e || !e.isConnected) return true;
		for (let at = e; at; at = at.parentElement) {
			if (at.hidden || at.getAttribute("aria-hidden") === "true") return true;
			const css = getComputedStyle(at);
			if (
				css.display === "none" ||
				css.visibility === "hidden" ||
				css.visibility === "collapse" ||
				css.contentVisibility === "hidden" ||
				css.opacity === "0"
			)
				return true;
		}
		return false;
	};
	const focusable = e => {
		if (!e || e.tabIndex < 0 || e.disabled || concealed(e)) return false;
		for (let at = e; at; at = at.parentElement) {
			if (
				at.inert ||
				at.hasAttribute("inert") ||
				at.getAttribute("aria-disabled") === "true" ||
				at.matches("fieldset[disabled]")
			)
				return false;
		}
		return true;
	};

	/* Steam's small panel shows three short lines at a time. The Framey window has room for whole names. */
	const SMALL = { columns: 14, lines: 3, row: 60, other: 280 };
	const WINDOW = { columns: 34, lines: 9, row: 68, other: 350 };
	const inWindow = () => {
		const core = framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
		return !!(core && core.singleWindow && core.singleWindow());
	};
	const windowStyle = () => {
		const style = framey.el("", "");
		const sheet = document.createElement("style");
		style.style.display = "none";
		sheet.textContent = `
.fy-pick-window{padding:16px 22px!important;background:#101018!important;font:400 20px/1.35 ${privateApi.FONT}!important}
.fy-pick-window [role="button"]{min-height:64px!important;min-width:64px!important;padding:0 23px!important;border:3px solid transparent!important;border-radius:22px!important;background:#1d1d2b!important;box-shadow:none!important;filter:none!important;outline:0!important}
.fy-pick-window [role="button"].fy-p{background:#4168d8!important}
.fy-pick-window [role="option"]{box-sizing:border-box;flex:none;height:64px!important;min-height:64px!important;margin:0!important;border:3px solid transparent!important;border-radius:22px!important;background:none!important;box-shadow:none!important;filter:none!important;outline:0!important}
.fy-pick-window [role="option"][aria-selected="true"]{background:#1d1d2b!important}
.fy-pick-window :is([role="button"],[role="option"]):is(:hover,:focus-visible){border-color:#5585ff!important}
.fy-pick-window [role="button"].fy-p:is(:hover,:focus-visible){border-color:#fff!important}
.fy-pick-window [aria-disabled="true"]{opacity:.45}
.fy-pick-window [role="alert"]{color:#ff9a9a!important}
.fy-pick-window [data-picker-roots] [role="button"].fy-p{background:#33334a!important}
.fy-pick-window [data-picker-quiet]{align-self:center;color:#a9a9bd!important}
.fy-pick-window [data-picker-quiet="path"]{align-self:auto}`;
		style.append(sheet);
		return style;
	};

	const pick = (api, o, folder) =>
		new Promise(resolve => {
			if (busy) return resolve(null);
			o = o || {};
			const ui = api.ui,
				back = document.activeElement;
			const origin = back && back !== document.body && back !== document.documentElement ? back : null;
			const exts =
				!folder && Array.isArray(o.exts) && o.exts.length
					? o.exts.slice(0, 16).map(x => String(x).toLowerCase())
					: undefined;
			/* Framey's own file picking brings its own list, because plugins must not see those folders. Decky support lists
			   folders through the plugin's own helper. */
			const asked = (r, p) => ({ root: r, path: p, dirs_only: folder, exts });
			const list =
				api.own ||
				(typeof o.list === "function"
					? (r, p) => o.list(asked(r, p))
					: (r, p) => api._rpc("files_list", { ...asked(r, p), pid: api.id }));
			const name = String(o.title || "").slice(0, 80) || (folder ? T("pk.choose_a_folder") : T("pk.choose_a_file"));
			let root = "",
				path = "",
				parent = null,
				seq = 0,
				done = false,
				loading = false,
				ready = false,
				entries = new Map(),
				chosen = null,
				known = [],
				startPath = "",
				untrack = null,
				last = null,
				observer = null,
				pageIndex = 0,
				pageRows = [],
				mode = "entries",
				detailText = "",
				detailEntry = null,
				unpanel = null;
			const box = (css, text) => {
				const e = framey.el(css, text);
				e.dataset.fy = api.id;
				return e;
			};
			const view = box(
				"position:fixed;top:0;left:0;right:0;bottom:0;z-index:100000;box-sizing:border-box;padding:8px;background:#000;color:#fff;font:20px " +
					privateApi.FONT +
					";overflow:hidden;display:flex;flex-direction:column",
			);
			const space = inWindow() ? WINDOW : SMALL;
			if (space === WINDOW) {
				view.classList.add("fy-pick-window");
				view.append(windowStyle());
			}
			view.setAttribute("role", "dialog");
			view.setAttribute("aria-modal", "true");
			view.setAttribute("aria-label", name);
			const crumb = box("font-size:18px;color:#fff;overflow-wrap:anywhere");
			const err = box("font-size:19px;color:#ff35c8;overflow-wrap:anywhere;display:none");
			err.setAttribute("role", "alert");
			const status = box("font-size:19px;color:#fff");
			status.setAttribute("role", "status");
			status.setAttribute("aria-live", "polite");
			const errorActions = ui.group();
			errorActions.style.display = "none";
			const rootRow = ui.group();
			rootRow.dataset.pickerRoots = "true";
			const lst = ui.list({ empty: T("pk.nothing_here"), onselect: n => open(n) });
			lst.style.overflow = "hidden";
			lst.style.minHeight = "0";
			lst.style.flex = "1";
			const detail = box("font-size:18px;line-height:1.3;white-space:pre-wrap;overflow-wrap:anywhere;flex:1");
			detail.dataset.pickerDetails = "true";
			detail.style.display = "none";
			const up = ui.button({
				label: T("pk.up"),
				disabled: true,
				onclick: () => {
					if (mode !== "entries") {
						mode = "entries";
						pageIndex = 0;
						paintRows();
					} else load(root, parent);
				},
			});
			const ok = ui.button({
				label: T("pk.select"),
				primary: true,
				disabled: true,
				onclick: () => {
					if (!alive() || !ready || loading || !root) return;
					if (mode === "name") {
						const entry = detailEntry;
						mode = "entries";
						pageIndex = 0;
						paintRows();
						open(entry, true);
						return;
					}
					if (folder) finish({ root, path });
					else if (chosen != null && entries.get(chosen)?.type === "file")
						finish({ root, path: join(path, chosen), name: chosen });
				},
			});
			const no = ui.button({ label: T("c.cancel"), onclick: () => finish(null) });
			const pageSize = () =>
				Math.max(
					1,
					Math.floor(((view.clientHeight || document.documentElement.clientHeight || 320) - space.other) / space.row),
				);
			const pageLabel = box("font-size:16px;color:#ff70d8;text-align:center;flex:1");
			pageLabel.dataset.pickerQuiet = "page";
			crumb.dataset.pickerQuiet = "path";
			const previous = ui.button({ label: T("pk.previous"), onclick: () => turn(-1) });
			const next = ui.button({ label: T("pk.next"), onclick: () => turn(1) });
			const pager = ui.group(previous, pageLabel, next);
			pager.setAttribute("aria-label", T("pk.folder_entries_pages"));
			const textParts = text => {
				const parts = [];
				let part = "",
					lines = 1,
					columns = 0;
				for (const c of String(text || "")) {
					if ((c === "\n" || columns >= space.columns) && lines >= space.lines) {
						parts.push(part);
						part = "";
						lines = 1;
						columns = 0;
					}
					if (columns >= space.columns) {
						columns = 0;
						lines++;
					}
					part += c;
					if (c === "\n") {
						lines++;
						columns = 0;
					} else columns++;
				}
				parts.push(part);
				return parts;
			};
			const pageCount = () =>
				mode === "entries"
					? Math.max(1, Math.ceil(pageRows.length / pageSize()))
					: mode === "roots"
						? Math.max(1, known.length)
						: textParts(detailText).length;
			const paintRows = () => {
				const size = pageSize(),
					count = pageCount();
				pageIndex = Math.max(0, Math.min(pageIndex, count - 1));
				const isDetail = mode !== "entries" && mode !== "roots";
				lst.style.display = isDetail ? "none" : "flex";
				detail.style.display = isDetail ? "" : "none";
				rootRow.style.display = mode === "entries" ? "flex" : "none";
				up.textContent = mode === "entries" ? T("pk.up") : T("c.back");
				up.disabled = mode === "entries" && parent === null;
				ok.textContent =
					mode === "name"
						? entries.get(detailEntry)?.type === "dir"
							? T("pk.open_folder")
							: T("pk.choose_file")
						: T("pk.select");
				ok.disabled = !ready || loading || (mode !== "name" && !folder && chosen === null);
				if (isDetail) detail.textContent = textParts(detailText)[pageIndex];
				else if (mode === "roots") {
					const at = known[pageIndex];
					lst.setItems(at ? [{ id: at.id, label: at.label.length > 35 ? at.label.slice(0, 32) + "…" : at.label }] : []);
				} else
					lst.setItems(
						pageRows
							.slice(pageIndex * size, (pageIndex + 1) * size)
							.map(row => ({ ...row, label: row.label.length > 35 ? row.label.slice(0, 32) + "…" : row.label })),
					);
				previous.disabled = pageIndex === 0;
				next.disabled = pageIndex === count - 1;
				pageLabel.textContent = T("h.page_of", { page: pageIndex + 1, total: count });
			};
			const showDetails = (text, entry) => {
				mode = entry == null ? "details" : "name";
				detailText = text;
				detailEntry = entry;
				pageIndex = 0;
				paintRows();
				focusSafely(() => ui.focus(body));
			};
			const turn = delta => {
				if (!alive() || loading || pageIndex + delta < 0 || pageIndex + delta >= pageCount()) return;
				pageIndex += delta;
				paintRows();
				focusSafely(() => ui.focus(mode === "entries" || mode === "roots" ? lst : pager));
			};
			const body = ui.group(
				box(
					"font-size:20px;font-weight:700",
					name.length <= 35 ? name : folder ? T("pk.choose_a_folder") : T("pk.choose_a_file"),
				),
				crumb,
				status,
				err,
				errorActions,
				rootRow,
				lst,
				detail,
				api.own ? ui.group(up, no) : ui.group(up, ok, no),
				pager,
			);
			body.style.flexDirection = "column";
			body.style.height = "100%";
			body.style.minHeight = "0";
			body.style.gap = "4px";
			view.append(body);

			const finish = v => {
				if (done) return;
				done = true;
				++seq;
				busy = false;
				if (observer) isolate(() => observer.disconnect(), "picker.cleanup_failed");
				if (typeof unpanel === "function") isolate(unpanel, "picker.cleanup_failed");
				isolate(() => view.remove(), "picker.cleanup_failed");
				if (typeof untrack === "function") isolate(untrack, "picker.cleanup_failed");
				focusSafely(() => {
					const active = document.activeElement;
					if (!(active && active !== document.body && focusable(active))) {
						if (back && focusable(back)) back.focus();
						else {
							const panel = document.querySelector('[role="region"][aria-label="Framey"]');
							const target =
								panel &&
								[
									...panel.querySelectorAll(
										'[role="tabpanel"] [tabindex], [role="tabpanel"] button, [role="tabpanel"] input, [role="tabpanel"] select, [role="tabpanel"] textarea',
									),
									...panel.querySelectorAll('[role="tab"][aria-selected="true"]'),
								].find(focusable);
							if (target) target.focus();
						}
					}
				});
				resolve(v);
			};
			const alive = () => {
				if (done) return false;
				if (origin && concealed(origin)) {
					finish(null);
					return false;
				}
				return true;
			};
			const open = (n, confirmed = false) => {
				if (mode === "roots") {
					mode = "entries";
					pageIndex = 0;
					return load(n, "");
				}
				const x = entries.get(n);
				if (!alive() || !x || loading) return;
				/* Framey's own next screen says what is in the file, so one press is enough. */
				if (api.own && x.type === "file") return finish({ root, path: join(path, n), name: n });
				if (!confirmed && !api.own && n.length > 35) return showDetails(n, n);
				if (x.type === "dir") load(root, join(path, n));
				else if (!folder && ready && x.type === "file") {
					chosen = n;
					ok.disabled = false;
					const active = document.activeElement;
					focusSafely(() => {
						ok.focus();
						if (active && view.contains(active)) active.focus();
					});
				}
			};
			const settle = () => {
				const a = document.activeElement;
				if (!view.contains(a) || a.getAttribute("aria-disabled") === "true") focusSafely(() => ui.focus(body));
			};
			const failure = message => {
				recordFailure("picker.request_failed");
				loading = false;
				ready = false;
				chosen = null;
				view.setAttribute("aria-busy", "false");
				lst.setAttribute("aria-busy", "false");
				status.textContent = "";
				ok.disabled = true;
				up.disabled = parent === null;
				const errorText = String(message || T("pk.could_not_read_this_folder")).slice(0, 300);
				err.textContent = errorText.length > 80 ? T("pk.could_not_read_this_folder") : errorText;
				if (errorText.length > 80) {
					mode = "error";
					detailText = errorText;
					pageIndex = 0;
					paintRows();
				}
				err.style.display = "";
				errorActions.replaceChildren(
					ui.button({
						label: T("c.retry"),
						onclick: () => {
							if (last) load(last.root, last.path);
						},
					}),
				);
				errorActions.style.display = "";
				errorActions._fySync();
				settle();
			};
			const none = () => {
				err.textContent = T("pk.no_folders_are_available_to_this_plugin");
				err.style.display = "";
				lst.setItems([]);
				rootRow.replaceChildren();
				crumb.textContent = "";
				entries = new Map();
				ready = false;
				up.disabled = true;
				ok.disabled = true;
				settle();
			};
			/* "notice" is why the wanted folder could not be opened; it stays on screen above the one shown instead. */
			const load = (r, p, notice = "") => {
				if (!alive()) return;
				const n = ++seq;
				mode = "entries";
				detail.style.display = "none";
				lst.style.display = "flex";
				up.textContent = T("pk.up");
				ok.textContent = T("pk.select");
				last = { root: r, path: p };
				loading = true;
				ready = false;
				chosen = null;
				ok.disabled = true;
				up.disabled = true;
				view.setAttribute("aria-busy", "true");
				lst.setAttribute("aria-busy", "true");
				status.textContent = T("pk.loading_folders");
				err.textContent = "";
				err.style.display = "none";
				errorActions.replaceChildren();
				errorActions.style.display = "none";
				Promise.resolve()
					.then(() => (!alive() || n !== seq ? null : list(r, p)))
					.then(
						res => res,
						e => ({ error: e && e.message, code: e && e.code }),
					)
					.then(res => {
						if (!alive() || n !== seq) return;
						if (res && res.code === "disposed") return finish(null);
						loading = false;
						view.setAttribute("aria-busy", "false");
						lst.setAttribute("aria-busy", "false");
						status.textContent = "";
						const good = !!res && typeof res === "object";
						if (good && Array.isArray(res.roots)) known = rootsOf(res.roots);
						if (r == null && !known.length && (!good || !res.error || res.code === "bad_root")) return none();
						if (!good || res.error || !Array.isArray(res.entries)) {
							if (startPath && r != null && p === startPath && known.length) {
								startPath = "";
								recordFailure("picker.request_failed");
								const why = good && typeof res.error === "string" && res.error.slice(0, 80);
								const said = why
									? T("pk.the_saved_folder_could_not_be_opened_why", { why })
									: T("pk.the_saved_folder_could_not_be_opened");
								return load(r, "", said);
							}
							return failure(good && res.error);
						}
						startPath = "";
						if (r == null) {
							const pref = String(o.root || "");
							const at = known.some(x => x.id === pref) ? pref : (known.find(x => x.id === "data") || known[0]).id;
							startPath = String(o.path || "");
							if (at !== res.root || startPath) return load(at, startPath);
						}
						err.textContent = notice;
						err.style.display = notice ? "" : "none";
						root = String(res.root || r || "");
						if (!root) return failure(T("pk.that_location_is_not_available"));
						path = String(res.path == null ? p || "" : res.path);
						parent = typeof res.parent === "string" ? res.parent : null;
						chosen = null;
						ready = true;
						const rows = res.entries.slice(0, 500).filter(x => x && typeof x.name === "string" && x.name);
						entries = new Map(rows.map(x => [x.name, x]));
						pageIndex = 0;
						pageRows = rows.map(x => ({
							id: x.name,
							label: x.name,
							sub: x.type === "dir" ? T("pk.folder") : "",
							disabled: !(x.type === "dir" || (x.type === "file" && !folder)),
						}));
						paintRows();
						if (known.length > 1) {
							rootRow.replaceChildren(
								...(known.length > 2 || known.some(x => x.label.length > 20)
									? [
											ui.button({
												label: T("pk.locations"),
												onclick: () => {
													mode = "roots";
													pageIndex = 0;
													paintRows();
													focusSafely(() => ui.focus(lst));
												},
											}),
										]
									: known.map(x =>
											ui.button({
												label: x.label,
												primary: x.id === root,
												onclick: () => load(x.id, ""),
											}),
										)),
							);
							rootRow._fySync();
						}
						up.disabled = parent === null;
						ok.disabled = !folder;
						const place = [(api.own && known.find(x => x.id === root)?.label) || root]
							.concat(path.split("/").filter(Boolean))
							.join(" / ");
						const locationText = res.truncated ? T("pk.location_shortened", { place }) : place;
						if (locationText.length > 35)
							crumb.replaceChildren(
								ui.button({ label: T("pk.location_details"), onclick: () => showDetails(locationText) }),
							);
						else crumb.textContent = locationText;
						if (folder) focusSafely(() => ok.focus());
						focusSafely(() => ui.focus(lst));
						settle();
					})
					.catch(e => {
						if (alive() && n === seq) failure(e && e.message);
					});
			};
			view.onkeydown = ev => {
				const key = privateApi.tools.keyOf(ev);
				if (key === "Escape") {
					ev.preventDefault();
					ev.stopPropagation();
					finish(null);
				} else if (key === "Tab") {
					const targets = [...view.querySelectorAll("[tabindex],button,input,select,textarea,a[href]")].filter(
						focusable,
					);
					const first = targets[0],
						last = targets[targets.length - 1],
						active = document.activeElement;
					if (
						!first ||
						(ev.shiftKey ? active === first || !targets.includes(active) : active === last || !targets.includes(active))
					) {
						ev.preventDefault();
						focusSafely(() => {
							if (first) (ev.shiftKey ? last : first).focus();
							else ui.focus(body);
						});
					}
				}
			};
			let armed = false,
				early = false;
			try {
				untrack = track(api, () => (armed ? finish(null) : (early = true)));
			} catch {
				recordFailure("picker.cleanup_failed");
				return resolve(null);
			}
			if (early) return resolve(null);
			armed = true;
			busy = true;
			if (!alive()) return;
			if (origin && typeof MutationObserver === "function") {
				const observed = isolate(() => {
					observer = new MutationObserver(() => {
						alive();
					});
					for (let at = origin; at; at = at.parentElement) {
						observer.observe(at, {
							childList: true,
							attributes: true,
							attributeFilter: ["hidden", "aria-hidden", "style", "class"],
						});
					}
				}, "picker.cleanup_failed");
				if (!observed) return finish(null);
			}
			if (typeof framey.onPanel === "function") {
				if (
					!isolate(() => {
						unpanel = framey.onPanel(open => {
							if (!open) finish(null);
						});
					}, "picker.cleanup_failed")
				)
					return finish(null);
			}
			document.body.append(view);
			focusSafely(() => ui.focus(body));
			load(undefined, "");
		});

	/* A file or folder anywhere: the person looks for it on a page of its own, fy-choose.js, and what they press is what
	   the plugin may use from then on. The service, fy_choose.py, holds the question and decides, also whether it may come
	   over another page ("aside"): for a plugin inside Steam. */
	const filesOf = api => {
		const ask = (method, arg) => api._rpc(method, { ...arg, pid: api.id });
		const at = (root, path) => ({ root: String(root), path: String(path ?? "") });
		return Object.freeze({
			/* Only a plugin inside Steam says these two, see inside_steam/room-api.js. */
			choose: async what => (await ask("files_choose", { ...what, inside: false, pressed: false })).picked,
			kept: async () => (await ask("files_own")).picked,
			list: (root, path, more) => ask("files_list", { ...more, ...at(root, path) }),
			read: (root, path, more) => ask("files_read", { ...more, ...at(root, path) }),
			write: (root, path, what) =>
				ask("files_write", { ...(typeof what === "string" ? { text: what } : { b64: what?.b64 }), ...at(root, path) }),
		});
	};
	privateApi.listen("files", async asked => {
		const { shell } = privateApi;
		const own = () => [shell.owner(), privateApi.guestShown].includes(asked.id);
		const here = () => framey.panelOpen !== false && privateApi.singleWindow() && (asked.aside || own());
		const no = why => privateApi.call("choose_leave", { ticket: asked.ticket, why });
		if (!here()) return no("not_shown");
		if (!privateApi.chooseFiles) await privateApi.call("asset", { name: "files" }).catch(() => {});
		if (!privateApi.chooseFiles) return no("missing");
		return here() ? privateApi.chooseFiles({ ...asked, aside: !own() }, framey) : no("not_shown");
	});

	const attach = api => {
		api.pickFile = o => pick(api, o, false);
		api.pickFolder = o => pick(api, o, true);
		api.files = filesOf(api);
	};
	framey.plugins.forEach(p => {
		const a = privateApi && privateApi.apiOf(p);
		if (a) attach(a);
	});
	if (Object.isExtensible(framey.ext)) framey.ext.push(attach);
	/* For Framey's own pages only: "list" answers (root, path), and "onLeave" says when the page is gone. */
	privateApi.pickFile = o => {
		const cleanup = stop => {
			o.onLeave(stop);
			return () => {};
		};
		return pick({ id: "core", ui: privateApi.ui, own: o.list, cleanup }, { title: o.title, exts: o.exts }, false);
	};
	framey.pickerReady = true;
})();
