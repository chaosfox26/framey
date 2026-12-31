/* The page kit: what every built-in page is made of. A page asks make(box) for buttons, screens, questions and progress. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi) return;
	Object.defineProperty(framey, "pages", { value: framey.pages || {} });
	if (privateApi.kit) return;
	const GREY = "#8a8aa0",
		GOOD = "#7adf9a",
		BAD = "#ff7a7a",
		UP = "#8fb0ff",
		WARN = "#e0a030";
	const TITLE = "font-size:28px;font-weight:700;margin-bottom:12px;overflow-wrap:anywhere";
	const DANGER = { css: "flex:1;background:#b93449", danger: true };
	const T = (key, vars) => framey.i18n.t("core", key, vars);
	const WAYS = new Map([
		["c.back", "back"],
		["c.cancel", "cancel"],
	]);
	const recordDiagnostic = code => {
		if (typeof privateApi.diagnostic === "function") privateApi.diagnostic(code);
	};
	const obj = r => (r && typeof r === "object" ? r : {});
	const call = (method, arg) => privateApi.call(method, arg).then(obj);
	const tx = (css, text) => framey.el(css, text);
	const put = (p, ...c) => {
		p.append(...c.filter(Boolean));
		return p;
	};
	const col = (color, text, size, bold) =>
		tx(
			"font-size:" +
				(size || 19) +
				"px;margin-top:6px;white-space:pre-wrap;word-break:break-word;color:" +
				color +
				(bold ? ";font-weight:700" : ""),
			text,
		);
	const row = (...c) => put(tx("display:flex;gap:10px;margin-top:10px;align-items:stretch"), ...c);
	const say = text => {
		try {
			sessionStorage.fyMsg = text;
		} catch (error) {
			recordDiagnostic("core.storage_failed");
		}
		framey.toast(text);
	};
	const warn = text => framey.toast(text, 4000);
	const day = x => String(x || "").slice(0, 10);
	let U;
	const ui = () => {
		if (!U) {
			const api = { id: "core" };
			(framey.ext || []).forEach(extension => {
				try {
					extension(api, { id: "core", meta: {}, dead: false }, []);
				} catch (error) {
					recordDiagnostic("core.callback_failed");
				}
			});
			U = api.ui;
		}
		return U;
	};
	let watch = null;
	privateApi.listen("progress", ev => {
		if (watch) watch(ev);
	});
	const clip = (x, n) => String(x == null ? "" : x).slice(0, n);
	const reportContext = (plugin, error, code) => {
		const context = {
			error: typeof error === "string" ? error.slice(0, 600) : "",
			code: typeof code === "string" ? code.slice(0, 64) : "management_error",
		};
		if (plugin && typeof plugin === "object") {
			const metadata = {};
			for (const key of ["name", "version"]) {
				/* A report leaves the headset, so it has the maker's name, never the person's own one. */
				const value = (key === "name" && plugin.maker_name) || plugin[key];
				if (typeof value === "string") metadata[key] = value.slice(0, 120);
			}
			if (Object.keys(metadata).length) {
				metadata.source = ["decky_stable", "decky_testing", "framey", "local"].includes(plugin.source)
					? plugin.source
					: typeof plugin.source === "string" && plugin.source
						? "framey"
						: "local";
				context.plugin = metadata;
			}
		}
		return context;
	};
	const openReport = context => {
		const unavailable = () => {
			warn(T("c.report") + ": " + T("c.unavailable"));
		};
		if (typeof privateApi.report !== "function") return Promise.resolve(unavailable());
		try {
			return Promise.resolve(privateApi.report(context)).catch(() => {
				recordDiagnostic("core.callback_failed");
				return unavailable();
			});
		} catch (error) {
			recordDiagnostic("core.callback_failed");
			return Promise.resolve(unavailable());
		}
	};
	const owners = new WeakMap();
	/* A screen's title. Screens that share a title need a key each, or they also share the page they were left on. */
	const heading = (title, key) => {
		const e = tx(TITLE, title);
		e.dataset.fyScreen = key;
		return e;
	};
	/* A question or a red button can open right under the pointer. The second half of a double press must not answer it. */
	const SETTLE = 500;
	const tooSoon = (event, since) =>
		!!event && (event.detail > 0 || !!event.pointerType) && performance.now() - since < SETTLE;
	/* A long name breaks at its hyphens, which leaves half a line empty. Where that cuts off its end, it fills its lines. */
	const fillLines = (box, names) =>
		box.querySelectorAll(names).forEach(name => {
			if (name.scrollHeight > name.clientHeight + 1) name.style.wordBreak = "break-all";
		});
	/* Where to cut a text so that the first part still fits: at a space or a new line when there is one. */
	const cutAt = (text, fits) => {
		if (fits(text)) return text.length;
		let low = 0,
			high = text.length - 1;
		while (low < high) {
			const middle = Math.ceil((low + high) / 2);
			if (fits(text.slice(0, middle))) low = middle;
			else high = middle - 1;
		}
		const end = Math.max(1, low);
		const tidy = Math.max(text.lastIndexOf(" ", end - 1), text.lastIndexOf("\n", end - 1)) + 1;
		if (tidy > end / 2) return tidy;
		/* An emoji is made of two halves: when the cut falls between them, the whole one goes to the next part. */
		if (!/[\uD800-\uDBFF]/.test(text[end - 1])) return end;
		return end > 1 ? end - 1 : end + 1;
	};
	const make = box => {
		box.tabIndex = -1;
		box.classList.remove("fyp");
		box.style.outline = "none";
		let held = false;
		let view = 0;
		const k = { names: () => "" };
		const navigation = new WeakMap();
		let lastFocused = null;
		box.onfocusin = ev => {
			lastFocused = ev.target;
		};
		k.bounded = false;
		owners.set(box, k);
		k.alive = () => owners.get(box) === k && box.isConnected;
		/* Runs fn only while the same view is still open; "missed" gets the answer when it is not. */
		k.guard = (fn, missed) => {
			const at = view;
			return (...args) => {
				if (k.alive() && view === at) return fn(...args);
				if (missed) missed(...args);
			};
		};
		/* A failure must reach the person even after they left the page that started it. */
		k.lateError = r => {
			const error = r && (r.error || r.message);
			if (error) warn(T("c.failed", { msg: clip(error, 200) }));
		};
		k.cancel = () => {
			view++;
			held = false;
			box.style.opacity = "1";
			watch = null;
		};
		k.hold = on => {
			if (!k.alive()) return;
			held = on;
			box.style.opacity = on && !k.rows ? ".5" : "1";
		};
		let want = null,
			asking = false;
		const showNodes = (...n) => {
			if (!k.alive()) return;
			if (typeof privateApi.clearPageNavigation === "function") privateApi.clearPageNavigation();
			k.cancel();
			const a = document.activeElement;
			if (a !== box && box.contains(a))
				want = {
					label: a.getAttribute("aria-label") || "",
					at: [...box.querySelectorAll("[tabindex]")].indexOf(a),
				};
			box.replaceChildren(...n.filter(Boolean));
			if (want === null) return;
			const x = document.activeElement;
			if (x !== document.body && !box.contains(x)) {
				want = null;
				return;
			}
			const all = [...box.querySelectorAll("[tabindex]")];
			const same = all[Math.min(want.at, all.length - 1)];
			const t =
				all.find(e => e.getAttribute("aria-label") === want.label && e.tabIndex >= 0) ||
				(same && same.tabIndex >= 0 ? same : box.querySelector("[tabindex='0']")) ||
				box;
			t.focus();
			want = null;
		};
		k.rawShow = showNodes;
		k.pages = (title, nodes, options) => {
			const o = options || {};
			const focused = box.contains(document.activeElement)
				? document.activeElement
				: box.contains(lastFocused)
					? lastFocused
					: null;
			/* A question starts at its text. Its button may have the same words as the one that led to it. */
			const previousLabel = !asking && focused && focused.getAttribute("aria-label");
			const replacementLabel =
				previousLabel === T("m.more") ? T("m.less") : previousLabel === T("m.less") ? T("m.more") : previousLabel;
			const units = [];
			let back = o.back;
			const add = node => {
				if (!node) return;
				if (node.nodeType === 3) {
					if (node.textContent.trim()) add(col("#fff", node.textContent));
					return;
				}
				if (node.matches("[data-fy-esc]")) {
					back = back || navigation.get(node);
					return;
				}
				if (node.matches(".fy-c,input,textarea,select,[data-fy-live-work],[role='progressbar'],[role='status']")) {
					if (node.matches("[role='button']") && node.textContent.length > 64) {
						const full = node.textContent;
						add(col("#fff", full));
						node.textContent = full.slice(0, 48) + "…";
					}
					node.style.flex = "none";
					node.style.width = "100%";
					node.style.boxSizing = "border-box";
					if (node.matches("input,textarea,select")) node.style.minHeight = "48px";
					units.push(node);
					return;
				}
				if (node.childElementCount) {
					[...node.childNodes].forEach(add);
					return;
				}
				const value = node.textContent;
				if (!value.trim()) return;
				let remaining = value;
				while (remaining.length) {
					let end = Math.min(64, remaining.length);
					const lineBreak = remaining.search(/[\r\n\u2028\u2029]/);
					if (lineBreak >= 0 && lineBreak < end)
						end = lineBreak + (remaining[lineBreak] === "\r" && remaining[lineBreak + 1] === "\n" ? 2 : 1);
					else if (end < remaining.length) {
						const space = remaining.lastIndexOf(" ", end);
						if (space > 32) end = space + 1;
					}
					const part = tx(node.style.cssText, remaining.slice(0, end));
					part.style.margin = "0";
					part.style.lineHeight = "1.25";
					units.push(part);
					remaining = remaining.slice(end);
				}
			};
			(nodes || []).forEach(add);
			const restoreFocus = units.find(node => node.getAttribute("aria-label") === replacementLabel && replacementLabel);
			if (!o.preserve) showNodes();
			const at = view;
			let first = true;
			let index = Math.max(0, o.index | 0);
			const render = (next, anchor) => {
				if (!k.alive() || view !== at) return;
				const size = privateApi.panelLayout && privateApi.panelLayout() === "window" ? 4 : 1;
				const screens = [];
				let screen = [];
				for (const unit of units) {
					if (
						screen.length &&
						(screen.length >= size ||
							unit.hasAttribute("data-fy-live-work") ||
							screen[0].hasAttribute("data-fy-live-work"))
					) {
						screens.push(screen);
						screen = [];
					}
					screen.push(unit);
				}
				if (screen.length || !screens.length) screens.push(screen);
				const count = screens.length;
				if (anchor) {
					const found = screens.findIndex(nodes => nodes.some(node => node === anchor || node.contains(anchor)));
					if (found >= 0) next = found;
				} else if (first && restoreFocus) next = screens.findIndex(nodes => nodes.includes(restoreFocus));
				index = Math.max(0, Math.min(count - 1, next | 0));
				const active = document.activeElement;
				box.replaceChildren(...screens[index]);
				box.style.display = "flex";
				box.style.flexDirection = "column";
				box.style.gap = "8px";
				if (typeof privateApi.setPageNavigation === "function")
					privateApi.setPageNavigation({
						index,
						count,
						title,
						onPage: render,
						onBack:
							back &&
							(() => {
								if (!k.alive() || view !== at) return;
								if (!o.preserveBack) k.cancel();
								return back();
							}),
						onLayout: () =>
							render(index, box.contains(document.activeElement) ? document.activeElement : box.firstElementChild),
					});
				if (anchor && anchor.isConnected) anchor.focus();
				else if (first && restoreFocus) restoreFocus.focus();
				else if (active && !active.isConnected && active !== document.body)
					(box.querySelector("[tabindex='0'],input,textarea,select") || box).focus();
				first = false;
			};
			render(index);
		};
		k.show = (...nodes) => {
			if (!k.bounded) return showNodes(...nodes);
			const n = nodes.filter(Boolean);
			const heading = n[0] && n[0].style.fontSize === "28px" ? n.shift().textContent : "";
			return k.pages(heading, n);
		};
		box.onkeydown = ev => {
			const d =
				ev.key === "ArrowDown" || ev.key === "ArrowRight" ? 1 : ev.key === "ArrowUp" || ev.key === "ArrowLeft" ? -1 : 0;
			if (d) {
				if (
					ev.target.closest(
						"input,textarea,select,[contenteditable=''],[contenteditable='true'],[role='slider'],[role='listbox'],[role='combobox']",
					)
				)
					return;
				const all = [...box.querySelectorAll("[tabindex]")].filter(
					e => e.tabIndex >= 0 && e.getAttribute("aria-disabled") !== "true",
				);
				const i = all.indexOf(ev.target);
				if (i < 0 || !all[i + d]) return;
				ev.preventDefault();
				all[i + d].focus();
				return;
			}
			const b = ev.key === "Escape" && box.querySelector("[data-fy-esc]");
			if (!b || b.getAttribute("aria-disabled") === "true") return;
			ev.preventDefault();
			b.click();
		};
		/* The two ways out are asked for by key, k.btn("c.back", fn), and carry a mark. */
		/* Their word says nothing: another language may call two buttons the same. */
		k.btn = (label, fn, o) => {
			const nav = WAYS.get(label);
			if (nav) label = T(label);
			/* byHand: only a person may choose this, never a script in the page, not even before the first real press. */
			const careful = !!o && (o.danger || o.asked),
				forPerson = !!o && o.byHand,
				since = performance.now();
			const e = ui().button(
				Object.assign(
					{
						label,
						css: "flex:1",
						nav: !!nav,
						onclick: event => {
							if (!k.alive() || !e.isConnected || (held && !nav)) return;
							if (forPerson && !__byPerson(event, framey.toast)) return;
							if (careful && tooSoon(event, since)) return;
							if (nav) k.cancel();
							return fn();
						},
					},
					o,
				),
			);
			if (nav) {
				e.dataset.fyEsc = nav;
				navigation.set(e, fn);
			}
			if (o && o.danger) e.dataset.fyDanger = "1";
			return e;
		};
		/* Where a Back button leads, for layouts that show Back themselves. */
		k.backOf = e => navigation.get(e);
		k.reportButton = context => k.btn(T("c.report"), () => openReport(context));
		k.sw = (label, value, fn, { byHand } = {}) => {
			const e = ui().toggle({
				label,
				value,
				may: byHand && (event => __byPerson(event, framey.toast)),
				onchange: v => {
					if (!k.alive()) return;
					if (held) e.value = !v;
					else fn(v, e);
				},
			});
			return e;
		};
		k.ask = (title, text, acts, cancel) => {
			const c = k.btn("c.cancel", cancel);
			want = null;
			asking = true;
			k.show(
				tx(TITLE, title),
				col("#fff", text, 20),
				...acts.map(a => row(k.btn(a[0], a[1], { ...a[2], asked: true }))),
				row(c),
			);
			asking = false;
			c.focus();
		};
		k.prog = () => {
			const bar = tx("display:none;height:14px;margin-top:10px;border-radius:7px;background:#2a2a3a;overflow:hidden");
			const fill = tx("height:100%;width:0;background:#5585ff");
			const head = col(UP, "", 21, true),
				list = tx(""),
				pct = col(GREY, "");
			head.setAttribute("role", "status");
			head.setAttribute("aria-live", "polite");
			head.setAttribute("aria-atomic", "true");
			bar.setAttribute("role", "progressbar");
			bar.setAttribute("aria-valuemin", "0");
			bar.setAttribute("aria-valuemax", "100");
			const progressBox = put(tx(""), head, list, bar, pct);
			if (k.bounded) progressBox.dataset.fyLiveWork = "1";
			const lines = new Map();
			let job = null;
			bar.append(fill);
			return {
				el: progressBox,
				details: () => [...lines.values()].map(node => col(node.style.color, node.textContent, 18)),
				update(ev) {
					if (!ev || typeof ev.stage !== "string") return;
					if (ev.job !== job) {
						job = ev.job;
						lines.clear();
						list.replaceChildren();
					}
					const who = k.names(ev.id);
					const label = String(ev.label || ev.stage);
					const text = T("p.step", {
						who: who ? who + ": " : "",
						n: ev.index | 0,
						total: ev.total | 0,
						label,
					});
					if (head.textContent !== text) head.textContent = text;
					let l = lines.get(ev.stage);
					if (!l) {
						l = col("#fff", "", 18);
						lines.set(ev.stage, l);
						list.append(l);
					}
					const state = T("p." + (ev.state === "ok" || ev.state === "fail" ? ev.state : "running"));
					l.textContent = ev.error ? T("p.line_err", { label, state, error: ev.error }) : T("p.line", { label, state });
					l.style.color = ev.state === "fail" ? BAD : ev.state === "ok" ? GOOD : "#fff";
					const m = ev.measured;
					const real = !!m && typeof m.done === "number" && typeof m.total === "number" && m.total > 0;
					const p = real ? Math.max(0, Math.min(100, Math.round((m.done / m.total) * 100))) : 0;
					bar.style.display = real ? "block" : "none";
					bar.setAttribute("aria-label", label);
					if (real) bar.setAttribute("aria-valuenow", String(p));
					else bar.removeAttribute("aria-valuenow");
					fill.style.width = p + "%";
					pct.textContent = real ? p + "%" : "";
					if (k.bounded) {
						list.replaceChildren();
						head.textContent =
							(ev.index | 0) +
							"/" +
							(ev.total | 0) +
							" " +
							clip(label, 24) +
							" — " +
							state +
							(real ? " (" + p + "%)" : "");
						head.style.margin = "0";
						bar.style.marginTop = "8px";
						pct.textContent = "";
					}
				},
			};
		};
		/* "announced" is for jobs whose result the loader sends as its own event, so it is not shown twice. */
		k.work = (title, run, finish, { announced = false } = {}) => {
			const p = k.prog(),
				out = tx("");
			k.hold(false);
			const nav =
				typeof k.back === "function"
					? put(tx(""), col(GREY, T("c.work_background"), 18), row(k.btn("c.back", k.back)))
					: null;
			if (k.bounded) {
				const progressScreen = (preserve = false) =>
					k.pages(
						title,
						[
							p.el,
							k.rows && nav && col(GREY, T("c.work_background")),
							k.btn("Progress details", () =>
								k.pages(title, p.details(), {
									key: "progress details",
									back: () => progressScreen(true),
									preserve: true,
									preserveBack: true,
								}),
							),
						],
						{ back: typeof k.back === "function" ? k.back : undefined, preserve },
					);
				progressScreen();
			} else k.show(tx(TITLE, title), p.el, nav, out);
			const progress = k.guard(p.update);
			watch = progress;
			return run().then(
				k.guard(
					r => {
						if (watch === progress) watch = null;
						if (nav) nav.remove();
						finish(r, out);
					},
					r => {
						if (!announced || (r && r.busy)) k.lateError(r);
					},
				),
				k.guard(e => {
					if (watch === progress) watch = null;
					if (nav) nav.remove();
					if (k.bad) k.bad(e);
				}, k.lateError),
			);
		};
		k.result = (out, r, okText, back, context) => {
			const saved = privateApi.results;
			if (saved && !r.error && okText && ("ok" in r || "staged" in r)) saved.keep(saved.pack(true, okText, []));
			const b = k.btn("c.back", () => {
				if (saved) saved.keep(null);
				back();
			});
			const report = r.error && k.reportButton(reportContext(obj(context).plugin, r.error, obj(context).code));
			if (k.bounded)
				return k.show(
					col(r.error ? BAD : GOOD, r.error ? T("c.failed", { msg: r.error }) : okText, 21, true),
					r.error && r.stage && col(GREY, T("c.stage", { stage: r.stage })),
					row(b, report),
				);
			put(
				out,
				col(r.error ? BAD : GOOD, r.error ? T("c.failed", { msg: r.error }) : okText, 21, true),
				r.error && r.stage && col(GREY, T("c.stage", { stage: r.stage })),
				row(b, report),
			);
			b.focus();
			return out;
		};
		k.notes = (id, tag, title, back) => {
			k.show(heading(title, "notes " + tag), row(k.btn("c.back", back)), col(GREY, T("c.loading")));
			return call("notes", { id, tag })
				.then(
					k.guard(r =>
						k.show(
							heading(title, "notes " + tag),
							row(k.btn("c.back", back)),
							col(r.error ? BAD : "#fff", r.error || r.notes || T("v.nonotes")),
						),
					),
				)
				.catch(
					k.guard(error => {
						if (k.bad) k.bad(error);
					}),
				);
		};
		k.versions = (id, title, back, ...rest) =>
			typeof privateApi.versions === "function"
				? privateApi.versions(k, id, title, back, ...rest)
				: k.show(tx(TITLE, title), col(GREY, T("c.unavailable")), row(k.btn("c.back", back)));
		return k;
	};
	const version = x => (x ? (/^\d/.test(x) ? T("c.ver", { v: x }) : x) : T("c.unknown"));
	const dmg = (k, state, back) => {
		const frame = "border:3px solid " + BAD + ";border-radius:14px;padding:12px;margin-bottom:12px";
		if (state === "unreadable") return put(tx(frame), col(BAD, T("sd.unreadable"), 20, true));
		if (state !== "corrupt") return null;
		const repair = () =>
			k.ask(
				T("sd.repair_title"),
				T("sd.repair_text"),
				[
					[
						T("sd.repair_ok"),
						() =>
							call("settings_repair").then(
								k.guard(r => {
									if (r.ok) say(T("sd.repaired"));
									else warn(r.error || T("c.noanswer"));
									back();
								}),
							),
						{ primary: true },
					],
				],
				back,
			);
		return put(tx(frame), col(BAD, T("sd.corrupt"), 20, true), row(k.btn(T("sd.repair"), repair, { primary: true })));
	};
	privateApi.kit = Object.freeze({
		T,
		call,
		tx,
		put,
		col,
		row,
		ui,
		say,
		warn,
		obj,
		day,
		clip,
		version,
		recordDiagnostic,
		reportContext,
		openReport,
		make,
		heading,
		cutAt,
		fillLines,
		tooSoon,
		dmg,
		GREY,
		GOOD,
		BAD,
		UP,
		WARN,
		TITLE,
		DANGER,
	});
})();
