/* Draws a store in Steam's own panel, one small step at a time. What is on each screen comes from fy-store-view.js. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.kit || core.storePanel) return;
	const { tx, put, col, make, GOOD, BAD, UP, WARN } = core.kit;
	const MUTED = "#b8b8cc";
	const TONES = { soft: MUTED, text: "#fff", good: GOOD, bad: BAD, up: UP, warn: WARN };
	const FIELD =
		"box-sizing:border-box;width:100%;min-height:48px;border:2px solid #70708b;border-radius:12px;background:#1a1a28;color:#fff;font:20px " +
		core.FONT +
		";padding:10px 12px;margin-top:6px;caret-color:#8fb0ff";
	const COPY = ";white-space:pre-wrap;overflow-wrap:anywhere;margin:0;line-height:1.25";
	const BREAK = /[\r\n\u2028\u2029]/;
	/* The panel is too narrow for a long name, so the button says what it does and its label keeps the name. */
	const SHORT = [
		["Details:", "Open details"],
		["Update ", "Update module"],
		["Install ", "Install module"],
	];
	const shorten = name => {
		if (name.length <= 32) return name;
		const known = SHORT.find(([start]) => name.startsWith(start));
		return known ? known[1] : name.slice(0, 28) + "…";
	};
	/* A step fits four 18px lines. Joining the steps again gives the exact text back, line breaks included. */
	const steps = message => {
		const points = Array.from(message),
			found = [];
		for (let from = 0; from < points.length;) {
			let end = Math.min(from + 64, points.length);
			const line = points.slice(from, end).findIndex(point => BREAK.test(point));
			if (line >= 0) end = from + line + (points[from + line] === "\r" && points[from + line + 1] === "\n" ? 2 : 1);
			else if (end < points.length && points[end] !== " ") {
				const space = points.lastIndexOf(" ", end - 1);
				if (space > from + 32) end = space + 1;
			}
			found.push(points.slice(from, end).join(""));
			from = end;
		}
		return found;
	};
	const ring = control => {
		control.addEventListener("focus", () => {
			control.style.outline = "4px solid #8fb0ff";
			control.style.outlineOffset = "2px";
		});
		control.addEventListener("blur", () => {
			control.style.outline = "";
			control.style.outlineOffset = "";
		});
	};

	const create = (view, env) => {
		const { box } = env,
			k = make(box),
			{ page, data } = view;
		let units = [],
			index = 0,
			title = "",
			onBack = null;
		const moveFocus = box.onkeydown;
		box.onkeydown = event => {
			if (!/^(INPUT|SELECT|TEXTAREA)$/.test(event.target.tagName)) moveFocus(event);
		};

		const status = (message, tone) => {
			const e = col(TONES[tone], message, 18);
			e.setAttribute("role", "status");
			e.setAttribute("aria-live", "polite");
			return e;
		};
		const words = piece => {
			if (piece.mark) {
				const e = status(piece.copy, piece.tone);
				e.dataset.storeMark = piece.mark;
				return [e];
			}
			if (piece.heading) {
				const e = col("#fff", piece.copy, piece.heading === 3 ? 22 : 21, true);
				e.setAttribute("role", "heading");
				e.setAttribute("aria-level", String(piece.heading));
				return [e];
			}
			return steps(piece.copy).map(step => {
				const e = col(TONES[piece.tone], step, 18);
				e.style.cssText += COPY;
				return e;
			});
		};
		const button = piece => {
			const options = {
				primary: piece.primary,
				byHand: !!piece.hand,
				disabled: piece.report ? view.reportPending : piece.disabled,
			};
			const e = k.btn(piece.button, piece.run, Object.assign({ nav: piece.button === "Cancel" }, options));
			if (piece.button === "Cancel") e.dataset.fyEsc = "1";
			if (piece.report) e.dataset.catalogReport = "true";
			if (piece.expanded !== undefined) e.setAttribute("aria-expanded", String(piece.expanded));
			if (piece.busyKey) {
				e.tabIndex = 0;
				e.addEventListener("keydown", piece.busyKey);
			}
			e.textContent = shorten(piece.button);
			e.style.cssText += ";min-height:48px;min-width:0;max-width:100%;overflow-wrap:anywhere";
			return e;
		};
		const field = (name, control) => {
			const caption = document.createElement("label");
			caption.style.cssText = "font-size:17px;color:" + MUTED;
			caption.textContent = name;
			control.dataset.fy = "core";
			control.style.cssText = FIELD;
			control.tabIndex = 0;
			control.setAttribute("aria-label", name);
			ring(control);
			caption.append(control);
			return put(tx("display:flex;flex-direction:column;min-width:0"), caption);
		};
		const choice = piece => {
			const e = document.createElement("select");
			for (const [value, name] of piece.options) {
				const option = document.createElement("option");
				option.value = value;
				option.textContent = name;
				e.append(option);
			}
			e.value = piece.value;
			e.addEventListener("change", () => piece.pick(e.value));
			return field(piece.choice, e);
		};
		const input = piece => {
			const e = document.createElement("input");
			e.type = piece.type;
			e.maxLength = piece.max;
			e.value = piece.value;
			if (piece.type === "search") e.placeholder = piece.input;
			e.addEventListener("input", () => piece.edit(e.value));
			if (piece.enter)
				e.addEventListener("keydown", event => {
					if (event.key !== "Enter" || event.isComposing) return;
					event.preventDefault();
					piece.enter();
				});
			return field(piece.input, e);
		};
		const build = pieces =>
			pieces.filter(Boolean).flatMap(piece => {
				const nodes = piece.copy
					? words(piece)
					: [piece.button ? button(piece) : piece.choice ? choice(piece) : input(piece)];
				return nodes.map(node => ({ label: piece.label, node }));
			});

		const size = () => (env.panelLayout() === "compact" ? 1 : 3);
		const labelled = (unit, name) =>
			unit.node.getAttribute("aria-label") === name ||
			[...unit.node.querySelectorAll("[aria-label]")].some(node => node.getAttribute("aria-label") === name);
		const paint = wanted => {
			if (!view.alive()) return;
			const count = Math.max(1, Math.ceil(units.length / size()));
			index = Math.max(0, Math.min(wanted, count - 1));
			const visible = units.slice(index * size(), (index + 1) * size());
			visible.forEach(unit => {
				unit.node.dataset.catalogStep = unit.label;
			});
			k.show(...visible.map(unit => unit.node), turning(count));
			env.setPageNavigation({
				index,
				count,
				title,
				label: visible.every(unit => unit.label === visible[0].label) ? visible[0].label : "Catalog",
				onBack,
				onPage: paint,
				onLayout: () => paint(index),
			});
		};
		/* The Framey window hides the panel's Previous and Next, so this stand-in for its own Store brings them along. */
		const turning = count => {
			if (count < 2 || !env.singleWindow || !env.singleWindow()) return null;
			const turn = (name, to) => k.btn(name, () => paint(to), { disabled: to < 0 || to >= count });
			return put(tx("display:flex;gap:10px"), turn("Previous", index - 1), turn("Next", index + 1));
		};
		const reveal = name => {
			const here = units.slice(index * size(), (index + 1) * size());
			if (here.some(unit => labelled(unit, name))) return;
			const found = units.findIndex(unit => labelled(unit, name));
			if (found >= 0) index = Math.floor(found / size());
		};
		const focus = name => {
			const target = [...box.querySelectorAll("[aria-label]")].find(node => node.getAttribute("aria-label") === name);
			if (target) target.focus({ preventScroll: true });
		};
		const moveTo = name => {
			reveal(name);
			paint(index);
			focus(name);
		};

		const results = () => {
			const { rows, facts, offset, error, filtered } = data;
			if (data.loading) return core.storeView.copy("Results", "Loading plugins…", "soft", { mark: "loading" });
			const { copy } = core.storeView;
			if (error)
				return [
					...copy("Catalog error", ["The catalog could not be loaded.", error.message], "bad"),
					{ label: "Catalog error", button: "Retry", run: view.guard(data.retry), primary: true },
					view.reportPiece("Catalog error", null, error.message, error.code),
				];
			if (data.waiting) return copy("Results", "Press Search to find " + page.noun + ".", "soft", { mark: "loading" });
			if (!rows.length)
				return copy(
					"Results",
					filtered
						? ["No modules match these filters.", "Try another search or reset the filters."]
						: ["No modules are available.", "Refresh to check the catalog again."],
				);
			const turn = (name, run) => ({ label: "Results", button: name, run: view.guard(run) });
			return [
				...copy("Results", [
					data.close && core.word("w.did_you_mean"),
					offset + 1 + "–" + (offset + rows.length) + " of " + data.total + " " + page.noun,
				]),
				...rows.flatMap(item => [
					...copy("Name", item.name.length > 32 && item.name, "text"),
					{ label: "Results", button: "Details: " + item.name, run: () => view.open(item) },
					...copy("Module info", [
						page.kind,
						(item.maker || item.author) && "By " + text(item.maker || item.author, 200),
						view.summary(item),
						core.storeData.facts.closed(item),
						text(item.description, 600),
					]),
					...copy("Module info", page.compat(item, view)),
					...copy("Module info", page.state && page.state(item, view)),
				]),
				...(offset > 0 ? [turn("Previous results", data.previous)] : []),
				...(Number.isFinite(facts.total) && facts.total > offset + rows.length
					? [turn("Next results", data.next)]
					: []),
			];
		};
		const browse = () => [
			{
				label: "Search",
				input: "Search modules",
				type: "search",
				value: data.draft,
				max: 120,
				edit: view.type,
				enter: data.submit,
			},
			{ label: "Search", button: "Search", run: view.guard(data.submit), primary: true },
			{ label: "Filters", button: "Filters", run: view.toggleFilters, expanded: view.filterOpen },
			{ label: "Refresh", button: "Refresh", run: view.guard(data.refresh) },
			...(view.filterOpen ? view.filterPieces() : []),
			...(data.filtered ? [{ label: "Filters", button: "Reset filters", run: view.guard(data.reset) }] : []),
			...results(),
			...view.catalogPieces(),
		];

		const PROBLEM = "Report unavailable";
		const problem = () => build(core.storeView.copy(PROBLEM, view.reportError, "bad"));
		const { text } = core.storeView;
		/* Keep the person where they are. Only a new screen, or a control they need next, moves them. */
		const show = ({ fresh = false, focus: name = "" }) => {
			const held = box.contains(document.activeElement) && document.activeElement.getAttribute("aria-label");
			if (fresh) index = 0;
			const at = view.at;
			const heading = at === "browse" ? page.title : at === "confirm" ? view.plan.title : view.selected.name;
			title = heading.length > 32 ? "Module details" : heading;
			onBack = at === "browse" ? null : at === "confirm" ? view.details : view.back;
			units = [
				...problem(),
				...build(at === "browse" ? browse() : at === "confirm" ? view.confirmPieces() : view.detailPieces()),
			];
			const wanted = name || (!fresh && held) || "";
			if (wanted) reveal(wanted);
			paint(index);
			if (wanted) focus(wanted);
		};
		return {
			show,
			moveTo,
			separateFilters: false,
			say(mark, message) {
				const found = units.find(unit => unit.node.dataset.storeMark === mark);
				if (found) found.node.textContent = message;
			},
			tick(notice) {
				if (notice && notice.busy) this.say("progress", notice.copy);
			},
			enable(name) {
				const found = units.find(unit => unit.node.getAttribute("aria-label") === name);
				if (found) found.node.disabled = false;
			},
			reporting() {
				units.forEach(unit => {
					if (unit.node.dataset.catalogReport) unit.node.disabled = view.reportPending;
				});
				const shown = units.some(unit => unit.label === PROBLEM);
				if (shown === !!view.reportError) return;
				units = [...problem(), ...units.filter(unit => unit.label !== PROBLEM)];
				if (view.reportError) index = 0;
				paint(index);
			},
			close() {
				box.onkeydown = null;
			},
		};
	};
	Object.defineProperty(core, "storePanel", { value: Object.freeze({ create }) });
})();
