/* The controls plugins and Framey's pages are made of.
   Front door: api.ui for a plugin, core.ui for Framey's pages. A family of newer controls has a file of its own, which is
   fetched when one of them is first asked for, and hands itself in with core.controls.add. */
(() => {
	const framey = __FY;
	const privateApi = framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (framey.uiReady) return;
	const style = document.createElement("style");
	style.id = "fy-ui-style";
	style.dataset.fy = "core";
	/* The look every plugin gets for free. The ring is drawn on top, so a plugin's own colours stay as they are. */
	style.textContent = [
		".fy-c{--fy-fill:#1d1d2b;position:relative;box-sizing:border-box;display:flex;align-items:center;gap:14px;min-width:64px;min-height:64px;padding:0 20px;overflow-wrap:anywhere;border:3px solid transparent;border-radius:22px;background:var(--fy-fill);color:#fff;font:600 22px/1.25 " +
			privateApi?.FONT +
			";cursor:pointer;user-select:none;outline:0!important}",
		'.fy-c:not([aria-disabled=true]):is(:hover,:focus-visible)::after{content:"";position:absolute;inset:-3px;padding:3px;border-radius:inherit;background:var(--fy-ring,linear-gradient(135deg,#5585ff,#d940b8));-webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude;pointer-events:none}',
		".fy-c[aria-disabled=true]{opacity:.45;cursor:default}",
		".fy-c[aria-busy=true]{border-color:#7565dd;opacity:.75}",
		".fy-b{justify-content:center;text-align:center}",
		".fy-b:active{transform:scale(.985)}",
		".fy-p{--fy-fill:#4168d8;--fy-ring:#fff}",
		".fy-l{flex:1;min-width:0;overflow-wrap:anywhere}",
		".fy-tr{display:flex;flex:none;box-sizing:border-box;width:72px;height:40px;padding:5px;border-radius:20px;background:#33334a}",
		".fy-kn{width:30px;height:30px;border-radius:15px;background:#8f8fa6}",
		".fy-sw[aria-checked=true] .fy-tr{justify-content:flex-end;background:#41569c}",
		".fy-sw[aria-checked=true] .fy-kn{background:#fff}",
		".fy-sl{padding:0 6px 0 20px;flex-wrap:wrap;column-gap:14px;row-gap:0}",
		".fy-sl .fy-l{flex:1 1 130px}",
		".fy-sg{display:flex;align-items:center;flex:3 1 300px;min-width:0}",
		".fy-st{flex:none;width:58px;height:58px;display:grid;place-items:center;border-radius:19px;font-size:34px;line-height:1;color:#c8c8d8}",
		".fy-st:hover{background:#33334a;color:#fff}",
		".fy-st:active{background:#41569c}",
		".fy-st[data-end]{opacity:.3}",
		".fy-rw{position:relative;flex:1;height:58px;margin:0 24px;display:flex;align-items:center;touch-action:none}",
		".fy-ra{width:100%;height:12px;border-radius:6px;background:#33334a;overflow:hidden}",
		".fy-fi{height:100%;background:linear-gradient(90deg,#5585ff,#9b6fe0)}",
		".fy-th{position:absolute;top:9px;width:40px;height:40px;margin-left:-20px;border-radius:20px;background:#fff}",
		".fy-v{min-width:56px;padding-right:8px;text-align:right;color:#a9a9bd}",
		".fy-ls{display:flex;flex-direction:column;gap:6px;overflow:auto}",
		".fy-o{flex-direction:column;align-items:flex-start;justify-content:center;gap:2px;padding:6px 20px}",
		".fy-o[aria-selected=true]{--fy-fill:#2b3a6e}",
		".fy-ui-i{flex:none;display:grid;place-items:center;width:28px;height:28px}",
		".fy-ui-i>*{max-width:100%;max-height:100%}",
		".fy-c[data-noted]{padding-top:8px;padding-bottom:8px}",
		".fy-sub{font-size:19px;font-weight:400;color:#a9a9bd}",
		".fy-o>div{min-width:0;max-width:100%;overflow-wrap:anywhere}",
		".fy-em{padding:14px;font-size:20px;color:#a9a9bd}",
		".fy-g{display:flex;flex-wrap:wrap;gap:10px;align-items:stretch}",
		".fy-g>.fy-w{flex:1 1 240px;min-width:0}",
		".fy-w[aria-busy=true]{height:28px;padding:18px 20px;border-radius:22px;background:#1d1d2b;color:#a9a9bd;font-size:22px;overflow:hidden}",
	].join("");

	const diagnostic = code => {
		if (privateApi && typeof privateApi.diagnostic === "function") privateApi.diagnostic(code);
	};
	const namedError = (error, name) => {
		try {
			return !!error && error.name === name;
		} catch (ignored) {
			return false;
		}
	};
	const callbackFailed = error => {
		if (namedError(error, "AbortError")) return false;
		diagnostic("ui.callback_failed");
		return true;
	};
	const sayFailed = () =>
		framey.toast(privateApi.say("Action failed. Try again or report the problem to Framey."), 4000);
	/* A finished choice says when it failed. A drag only counts the problem, or it would fill the screen. */
	const invoke = (options, name, control, ...args) => {
		const failed = error => {
			if (callbackFailed(error) && name !== "oninput" && active(control)) sayFailed();
		};
		try {
			const callback = options[name];
			if (typeof callback !== "function") return;
			const result = callback.apply(options, args);
			if (result && typeof result.then === "function") Promise.resolve(result).then(undefined, failed);
		} catch (error) {
			failed(error);
		}
	};

	const txt = x => (x == null ? "" : String(x).slice(0, 300));
	const num = (x, d) => (x == null || x === "" || !isFinite(x) ? d : +x);
	const dp = n => {
		const parts = String(n).toLowerCase().split("e");
		return Math.max(0, (parts[0].split(".")[1] || "").length - num(parts[1], 0));
	};
	const mk = (id, cls, css, text) => {
		const e = framey.el(css, text);
		e.className = cls;
		if (!e.dataset.fy) e.dataset.fy = id;
		return e;
	};
	const off = e => e.getAttribute("aria-disabled") === "true";
	const active = e => e.isConnected && (!e._fyAlive || e._fyAlive());
	const lock = (e, v) => {
		e.setAttribute("aria-disabled", v ? "true" : "false");
		e.tabIndex = v ? -1 : 0;
		if (e.parentNode && e.parentNode._fySync) e.parentNode._fySync();
	};
	const gate = (e, v, change) => {
		Object.defineProperty(e, "disabled", {
			get: () => off(e),
			set: x => {
				lock(e, !!x);
				if (change) change(!!x);
			},
		});
		lock(e, !!v);
	};
	const real = (nav, ev) => nav || __trusted(ev);
	const keyOf = privateApi?.tools?.keyOf || (ev => ev.key);
	const press = (e, fn, nav) => {
		e.addEventListener("click", ev => {
			if (active(e) && !off(e) && real(nav, ev)) fn(ev);
		});
		e.addEventListener("keydown", ev => {
			const key = keyOf(ev);
			if (ev.target !== e || (key !== "Enter" && key !== " ")) return;
			ev.preventDefault();
			if (!ev.repeat && active(e) && !off(e) && real(nav, ev)) fn(ev);
		});
	};
	const aim = c => (active(c) ? (c._fyFocus ? c._fyFocus() : c.hasAttribute("tabindex") && !off(c) ? c : null) : null);
	const focus = e => {
		const t = e && aim(e);
		if (t && t.focus) t.focus();
	};

	/* A drawing in front of a name: one of Framey's by its own name, or an element of the maker's. */
	const drawing = (id, given) => {
		if (!given || !(given instanceof Node || privateApi)) return [];
		const box = mk(id, "fy-ui-i", "");
		box.setAttribute("aria-hidden", "true");
		box.append(given instanceof Node ? given : privateApi.tools.icon(String(given)));
		return [box];
	};
	/* The name of a control, with room for a line under it that explains it: e.note. */
	const named = (id, e, o) => {
		const name = mk(id, "fy-l", "", txt(o.label)),
			line = mk(id, "fy-sub", "");
		Object.defineProperty(e, "note", {
			get: () => line.textContent,
			set: x => {
				line.textContent = txt(x);
				e.toggleAttribute("data-noted", !!line.textContent);
				if (line.textContent) {
					name.append(line);
					e.setAttribute("aria-description", line.textContent);
				} else {
					line.remove();
					e.removeAttribute("aria-description");
				}
			},
		});
		if (o.note) e.note = o.note;
		return name;
	};

	const button = id => o => {
		o = o || {};
		const e = mk(id, "fy-c fy-b" + (o.primary ? " fy-p" : ""), o.css || "", txt(o.label));
		e.prepend(...drawing(id, o.icon));
		e.setAttribute("role", "button");
		e.setAttribute("aria-label", txt(o.label));
		let disabled = !!o.disabled,
			busy = false;
		const draw = () => {
			e.setAttribute("aria-busy", String(busy));
			lock(e, disabled || busy);
		};
		Object.defineProperty(e, "disabled", {
			get: () => disabled || busy,
			set: x => {
				disabled = !!x;
				draw();
			},
		});
		draw();
		press(
			e,
			ev => {
				if (typeof o.onclick !== "function") return;
				const done = () => {
					busy = false;
					draw();
				};
				const failed = err => {
					done();
					if (callbackFailed(err) && active(e)) sayFailed();
				};
				busy = true;
				draw();
				try {
					const result = o.onclick(ev);
					if (result && typeof result.then === "function") Promise.resolve(result).then(done, failed);
					else done();
				} catch (err) {
					failed(err);
				}
			},
			id === "core" && !!o.nav,
		);
		return e;
	};

	const toggle = id => o => {
		o = o || {};
		const e = mk(id, "fy-c fy-sw", "");
		const track = mk(id, "fy-tr", "");
		track.append(mk(id, "fy-kn", ""));
		e.append(...drawing(id, o.icon), named(id, e, o), track);
		e.setAttribute("role", "switch");
		e.setAttribute("aria-label", txt(o.label));
		let v = !!o.value;
		const draw = () => e.setAttribute("aria-checked", String(v));
		Object.defineProperty(e, "value", {
			get: () => v,
			set: x => {
				v = !!x;
				draw();
			},
		});
		draw();
		gate(e, o.disabled);
		press(e, ev => {
			if (id === "core" && o.may && !o.may(ev)) return;
			v = !v;
			draw();
			invoke(o, "onchange", e, v);
		});
		return e;
	};

	/* What a slider may have beside its rail. That is in a file of its own, and without it the slider works as ever. */
	const learns = o => !!privateApi && (Array.isArray(o.marks) || o.reset !== undefined || !!o.exact);

	const slider = (id, alive, called) => o => {
		o = o || {};
		const min = num(o.min, 0),
			max = Math.max(min, num(o.max, 100));
		const step = num(o.step, 1) > 0 ? num(o.step, 1) : 1;
		const dec = Math.max(dp(step), dp(min));
		const fmt = typeof o.format === "function" ? o.format : x => String(x);
		const snap = x => {
			const bounded = Math.min(max, Math.max(min, min + Math.round((x - min) / step) * step));
			return Math.min(max, Math.max(min, dec <= 100 ? +bounded.toFixed(dec) : +bounded.toPrecision(15)));
		};
		const e = mk(id, "fy-c fy-sl", "");
		const rw = mk(id, "fy-rw", ""),
			fill = mk(id, "fy-fi", ""),
			thumb = mk(id, "fy-th", ""),
			val = mk(id, "fy-v", "");
		const rail = mk(id, "fy-ra", "");
		rail.append(fill);
		rw.append(rail, thumb);
		/* Minus and plus for a shaky pointer. The arrow keys do the same, so these stay out of the key order. */
		const less = mk(id, "fy-st", "", "\u2212"),
			more = mk(id, "fy-st", "", "+");
		const track = mk(id, "fy-sg", "");
		less.setAttribute("aria-hidden", "true");
		more.setAttribute("aria-hidden", "true");
		track.append(less, rw, more);
		e.append(...drawing(id, o.icon), named(id, e, o), track, val);
		e.setAttribute("role", "slider");
		e.setAttribute("aria-label", txt(o.label));
		e.setAttribute("aria-valuemin", String(min));
		e.setAttribute("aria-valuemax", String(max));
		let v = snap(num(o.value, min));
		const draw = () => {
			const p = max > min ? ((v - min) / (max - min)) * 100 : 0;
			let t;
			try {
				t = txt(fmt(v));
			} catch (error) {
				callbackFailed(error);
				t = String(v);
			}
			fill.style.width = p + "%";
			thumb.style.left = p + "%";
			less.toggleAttribute("data-end", v <= min);
			more.toggleAttribute("data-end", v >= max);
			val.textContent = t;
			e.setAttribute("aria-valuenow", String(v));
			e.setAttribute("aria-valuetext", t);
		};
		const set = x => {
			x = snap(x);
			if (x === v) return false;
			v = x;
			draw();
			invoke(o, "oninput", e, v);
			return true;
		};
		Object.defineProperty(e, "value", {
			get: () => v,
			set: x => {
				discard();
				v = snap(num(x, min));
				draw();
			},
		});
		draw();
		let dirty = false,
			from = null,
			pointer = null,
			revision = 0;
		const release = pointerId => {
			if (pointerId == null || !rw.isConnected || typeof rw.releasePointerCapture !== "function") return;
			try {
				if (typeof rw.hasPointerCapture !== "function" || rw.hasPointerCapture(pointerId))
					rw.releasePointerCapture(pointerId);
			} catch (error) {
				if (!namedError(error, "NotFoundError")) diagnostic("ui.pointer_release_failed");
			}
		};
		function discard() {
			const p = pointer;
			revision++;
			dirty = false;
			from = pointer = null;
			release(p);
		}
		gate(e, o.disabled, disabled => {
			if (disabled) discard();
		});
		const commit = () => {
			if (!dirty) return;
			dirty = false;
			if (active(e) && !off(e)) invoke(o, "onchange", e, v);
		};
		const keys = new Set(["ArrowRight", "ArrowLeft", "Home", "End", "PageUp", "PageDown"]);
		e.addEventListener("keydown", ev => {
			if (!keys.has(keyOf(ev)) || ev.target !== e) return;
			ev.preventDefault();
			if (!active(e) || off(e) || !__trusted(ev)) return;
			const value =
				ev.key === "Home"
					? min
					: ev.key === "End"
						? max
						: v + (ev.key === "ArrowRight" ? 1 : ev.key === "ArrowLeft" ? -1 : ev.key === "PageUp" ? 10 : -10) * step;
			const before = revision;
			if (set(value) && revision === before && active(e) && !off(e)) dirty = true;
		});
		e.addEventListener("keyup", ev => {
			if (ev.target === e && keys.has(ev.key)) commit();
		});
		e.addEventListener("blur", commit);
		/* One press is one step. Holding keeps going. The plugin hears the final value once, on letting go. */
		const nudge = (control, way) => {
			let timer = 0,
				held = false;
			const step1 = () => {
				if (!active(e) || off(e)) return stop();
				const before = revision;
				if (set(v + way * step) && revision === before) dirty = true;
			};
			const stop = () => {
				clearTimeout(timer);
				timer = 0;
			};
			const again = () => {
				held = true;
				step1();
				timer = active(e) && !off(e) ? setTimeout(again, 90) : 0;
			};
			control.addEventListener("pointerdown", ev => {
				if ((ev.button != null && ev.button !== 0) || !__trusted(ev)) return;
				held = false;
				stop();
				timer = setTimeout(again, 450);
			});
			["pointerup", "pointerleave", "pointercancel"].forEach(name =>
				control.addEventListener(name, () => {
					stop();
					if (held) commit();
				}),
			);
			control.addEventListener("click", ev => {
				stop();
				if (held || !__trusted(ev)) {
					held = false;
					return;
				}
				step1();
				commit();
			});
		};
		nudge(less, -1);
		nudge(more, 1);
		const at = ev => {
			const r = rw.getBoundingClientRect();
			if (r.width > 0) set(min + ((ev.clientX - r.left) / r.width) * (max - min));
		};
		const matching = ev => from !== null && (pointer == null || ev.pointerId === pointer);
		const end = ev => {
			if (!matching(ev)) return;
			const changed = from !== v,
				p = pointer;
			from = pointer = null;
			release(p);
			if (changed && active(e) && !off(e)) invoke(o, "onchange", e, v);
		};
		rw.addEventListener("pointerdown", ev => {
			if (!active(e) || off(e) || from !== null || (ev.button != null && ev.button !== 0) || !__trusted(ev)) return;
			ev.preventDefault();
			commit();
			if (!active(e) || off(e)) return;
			e.focus();
			if (!active(e) || off(e)) return;
			from = v;
			pointer = ev.pointerId == null ? null : ev.pointerId;
			if (typeof rw.setPointerCapture === "function" && pointer != null) {
				try {
					rw.setPointerCapture(pointer);
				} catch (error) {
					if (!namedError(error, "NotFoundError")) diagnostic("ui.pointer_capture_failed");
				}
			}
			at(ev);
		});
		rw.addEventListener("pointermove", ev => {
			if (matching(ev) && active(e) && !off(e) && __trusted(ev)) at(ev);
		});
		rw.addEventListener("pointerup", end);
		rw.addEventListener("pointercancel", end);
		rw.addEventListener("lostpointercapture", end);
		if (learns(o)) {
			/* Sets it as the person did: the plugin hears of it. */
			const put = x => {
				if (!active(e) || off(e)) return;
				commit();
				if (set(x)) invoke(o, "onchange", e, v);
			};
			const parts = { rail: rw, value: val, put, min, max };
			const about = { id, alive, from: called, shared };
			Promise.all(["base", "slide"].map(fetchFamily)).then(
				() => alive() && families.get("slide").dress(e, o, parts, families.get("base").tools(about)),
				() => diagnostic("ui.control_failed"),
			);
		}
		return e;
	};

	const list = id => o => {
		o = o || {};
		const e = mk(id, "fy-ls", "");
		e.setAttribute("role", "listbox");
		if (o.multi) e.setAttribute("aria-multiselectable", "true");
		let items = [],
			rows = [],
			cur = -1;
		const sel = new Set(o.selected == null ? [] : o.multi ? [].concat(o.selected) : [o.selected]);
		const value = () => (o.multi ? [...sel] : sel.size ? [...sel][0] : null);
		const mark = () => rows.forEach((r, i) => r.setAttribute("aria-selected", String(sel.has(items[i].id))));
		const rove = i => {
			cur = i;
			rows.forEach((r, j) => (r.tabIndex = j === i ? 0 : -1));
		};
		const pick = it => {
			if (!active(e) || !items.includes(it) || it.disabled) return;
			if (o.multi) sel.has(it.id) ? sel.delete(it.id) : sel.add(it.id);
			else {
				sel.clear();
				sel.add(it.id);
			}
			mark();
			invoke(o, "onselect", e, value());
		};
		e.setItems = next => {
			const focused = e.contains(document.activeElement),
				previous = cur >= 0 && items[cur] ? items[cur].id : null;
			const seen = new Set();
			items = (Array.isArray(next) ? next : [])
				.filter(it => it && typeof it === "object")
				.slice(0, 500)
				.map(it => ({
					id: it.id == null ? it.label : it.id,
					label: txt(it.label),
					sub: txt(it.sub),
					disabled: !!it.disabled,
				}))
				.filter(it => {
					if ((typeof it.id !== "string" && (typeof it.id !== "number" || !isFinite(it.id))) || seen.has(it.id))
						return false;
					seen.add(it.id);
					return true;
				});
			[...sel].forEach(k => {
				if (!items.some(it => it.id === k)) sel.delete(k);
			});
			rows = items.map(it => {
				const r = mk(id, "fy-c fy-o", "");
				r.append(mk(id, "", "", it.label));
				if (it.sub) r.append(mk(id, "fy-sub", "", it.sub));
				r.setAttribute("role", "option");
				r.setAttribute("aria-label", it.label);
				r.setAttribute("aria-disabled", String(it.disabled));
				Object.defineProperty(r, "_fyAlive", { value: () => active(e) && items.includes(it) });
				press(r, () => pick(it));
				return r;
			});
			e.replaceChildren(...rows);
			if (!items.length && o.empty) e.append(mk(id, "fy-em", "", txt(o.empty)));
			mark();
			const selected = items.findIndex(it => sel.has(it.id) && !it.disabled);
			const keep = focused ? items.findIndex(it => it.id === previous && !it.disabled) : selected;
			rove(keep >= 0 ? keep : selected >= 0 ? selected : items.findIndex(it => !it.disabled));
			if (focused && active(e) && rows[cur]) rows[cur].focus();
		};
		Object.defineProperty(e, "selected", { get: value });
		e._fyFocus = () => rows[cur] || null;
		e.addEventListener("focusin", ev => {
			const i = rows.indexOf(ev.target);
			if (active(e) && i >= 0 && !items[i].disabled) rove(i);
		});
		e.addEventListener("keydown", ev => {
			const key = keyOf(ev),
				d = key === "ArrowDown" ? 1 : key === "ArrowUp" ? -1 : 0;
			const i = rows.indexOf(ev.target);
			if (!active(e) || i < 0) return;
			if (key === "Home" || key === "End") {
				const target =
					key === "Home"
						? items.findIndex(it => !it.disabled)
						: items.length - 1 - [...items].reverse().findIndex(it => !it.disabled);
				if (rows[target]) {
					ev.preventDefault();
					ev.stopPropagation();
					rows[target].focus();
				}
				return;
			}
			if (!d) return;
			for (let j = i + d; j >= 0 && j < rows.length; j += d)
				if (!items[j].disabled) {
					ev.preventDefault();
					ev.stopPropagation();
					rows[j].focus();
					return;
				}
		});
		e.setItems(o.items);
		return e;
	};

	const group =
		id =>
		(...kids) => {
			const g = mk(id, "fy-g", "");
			g.setAttribute("role", "group");
			g.append(...kids);
			let cur = null;
			g._fySync = () => {
				const plain = [...g.children].filter(c => !c._fyFocus && c.hasAttribute("tabindex"));
				cur = plain.includes(cur) && !off(cur) ? cur : plain.find(c => !off(c)) || null;
				plain.forEach(c => (c.tabIndex = c === cur ? 0 : -1));
			};
			g._fyFocus = () => {
				const a = cur && aim(cur);
				if (a) return a;
				for (const c of g.children) {
					const t = aim(c);
					if (t) return t;
				}
				return null;
			};
			g.addEventListener("focusin", ev => {
				const c = [...g.children].find(x => x.contains(ev.target));
				if (c && !c._fyFocus && c.hasAttribute("tabindex") && !off(c)) {
					cur = c;
					g._fySync();
				}
			});
			g.addEventListener("keydown", ev => {
				if (
					ev.target.closest &&
					ev.target.closest(
						"input,textarea,select,[contenteditable]:not([contenteditable='false']),[role='textbox'],[role='combobox']",
					)
				)
					return;
				const key = keyOf(ev),
					side = key === "ArrowLeft" || key === "ArrowRight";
				const d = key === "ArrowDown" || key === "ArrowRight" ? 1 : key === "ArrowUp" || key === "ArrowLeft" ? -1 : 0;
				const c = [...g.children].find(x => x.contains(ev.target));
				const keeps = c && (c._fyFocus ? !c._fyPlain : c.getAttribute("role") === "slider");
				if (!active(g) || !d || !c || (side && keeps)) return;
				for (
					let n = d > 0 ? c.nextElementSibling : c.previousElementSibling;
					n;
					n = d > 0 ? n.nextElementSibling : n.previousElementSibling
				) {
					const t = aim(n);
					if (t) {
						ev.preventDefault();
						ev.stopPropagation();
						t.focus();
						return;
					}
				}
			});
			g._fySync();
			return g;
		};

	/* The newer controls and the files that draw them, the last one its own. The files are fetched at the first use, with
	   fy-ui-base.js, which has all the rest. Until then there is an element that keeps what the plugin tells it. */
	const NEWER = {
		ask: "layer ask",
		check: "choose",
		color: "layer color",
		dropdown: "layer choose",
		hints: "rows",
		menu: "layer menu",
		sections: "layer sections",
		order: "layer order",
		part: "rows",
		picture: "look",
		pictures: "layer look",
		progress: "show",
		row: "rows",
		screen: "layer screen",
		scroll: "look",
		spinner: "show",
		tabs: "choose",
		text: "text",
		ticker: "rows",
		value: "show",
	};
	/* These give an answer, not an element. */
	const ANSWERS = ["ask", "menu", "screen"];
	const SETTABLE =
		"label value items placeholder disabled kind lines min max check note icon end src height busy render text".split(
			" ",
		);
	const families = new Map(),
		asked = new Map();
	const fetchFamily = name => {
		if (!asked.has(name))
			asked.set(
				name,
				Promise.resolve(privateApi.call("asset", { name }))
					.finally(() => families.has(name) || asked.delete(name))
					.then(() => {
						if (!families.has(name)) throw new Error("Part of Framey did not load: " + name);
					}),
			);
		return asked.get(name);
	};
	const newer = (name, id, alive, from) => {
		const files = ["base", ...NEWER[name].split(" ")];
		const about = { id, alive, from, family: files[files.length - 1], shared },
			fetched = () => Promise.all(files.map(fetchFamily)),
			own = given => ({ ...(typeof given === "object" && given) });
		if (ANSWERS.includes(name))
			return given => fetched().then(() => families.get("base").answer(name, own(given), about));
		return given => {
			const o = own(given),
				e = mk(id, "fy-w", "", txt(o.label));
			let changed = null,
				wanted = null;
			const start = () => {
				if (!alive()) return;
				e.removeAttribute("aria-busy");
				changed = families.get("base").start(e, name, o, about);
				/* It was to have the focus before it was there. Not any more when the person went elsewhere. */
				if (wanted && [wanted, document.body].includes(document.activeElement)) focus(e);
				wanted = null;
			};
			const failed = () => {
				if (!alive()) return;
				diagnostic("ui.control_failed");
				e.removeAttribute("aria-busy");
				e.replaceChildren(
					mk(id, "fy-em", "", privateApi.say("This control did not load.")),
					kit(id, alive).button({ label: privateApi.say("Try again"), onclick: load }),
				);
			};
			const load = () => fetched().then(start, failed);
			SETTABLE.forEach(key =>
				Object.defineProperty(e, key, {
					get: () => (key === "disabled" ? !!o.disabled : o[key]),
					set: value => {
						o[key] = value;
						if (changed) changed(key);
					},
				}),
			);
			e._fyFocus = () => {
				if (!changed) wanted = document.activeElement;
				return [...e.querySelectorAll("[tabindex='0'],input,textarea")].find(x => !x.disabled) || null;
			};
			/* Unlike a list, it has no use for left and right of its own. */
			e._fyPlain = true;
			Object.defineProperty(e, "_fyAlive", { value: alive });
			e.setAttribute("aria-busy", "true");
			if (files.every(x => families.has(x))) start();
			else load();
			return e;
		};
	};
	const add = (name, { css, ...family }) => {
		if (families.has(name)) return;
		const sheet = document.createElement("style");
		sheet.dataset.fy = "core";
		sheet.textContent = css;
		document.head.append(sheet);
		families.set(name, family);
	};

	const kit = (id, alive = () => true, from = "") => {
		const own =
			factory =>
			(...args) => {
				const e = factory(id, alive, from)(...args);
				Object.defineProperty(e, "_fyAlive", { value: alive });
				return e;
			};
		return {
			button: own(button),
			toggle: own(toggle),
			slider: own(slider),
			list: own(list),
			group: own(group),
			focus,
			...(privateApi && Object.fromEntries(Object.keys(NEWER).map(name => [name, newer(name, id, alive, from)]))),
		};
	};
	const shared = {
		mk,
		kit,
		txt,
		num,
		invoke,
		active,
		framey,
		trusted: __trusted,
		drawing,
		namedError,
		failed: callbackFailed,
		part: name => families.get(name),
	};
	try {
		document.head.append(style);
		framey.ext.push((api, p) => {
			/* The name is the one in plugin.json, as for messages, so that no plugin can ask as somebody else. */
			api.ui = kit(api.id, () => !p || !p.dead, txt((p && p.meta && p.meta.name) || api.id));
		});
	} catch (error) {
		style.remove();
		throw error;
	}
	if (privateApi) {
		privateApi.ui = Object.freeze(kit("core"));
		privateApi.controls = Object.freeze({ add });
	}

	framey.uiReady = true;
})();
