/* What the newer controls share: which options they take, how one is drawn, and what is said when it is used wrongly.
   fy-ui.js makes the empty element and fetches this file with the first control. Front door: start and answer. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-no{padding:14px 20px;border-radius:22px;background:#1d1d2b;color:#ff9a9a;font-size:20px;line-height:1.35;overflow-wrap:anywhere}
.fy-ic{flex:none;display:grid;place-items:center;width:32px;height:32px;color:#a9a9bd}
.fy-ic:empty{display:none}
.fy-ic>*{max-width:100%;max-height:100%}
.fy-bg{flex:none;box-sizing:border-box;min-width:28px;padding:0 8px;border-radius:14px;background:#33334a;color:#fff;font-size:17px;line-height:28px;text-align:center}
[aria-selected=true]>.fy-bg{background:#4a4a68}
.fy-nt{padding:6px 20px 0;color:#a9a9bd;font-size:19px;line-height:1.3;overflow-wrap:anywhere}`;
	const OPTIONS = {
		ask: "title text yes no danger",
		check: "label value disabled note onchange",
		color: "label value items disabled note alpha onchange",
		hints: "label items",
		menu: "title items",
		dropdown: "label value items placeholder disabled note onchange",
		order: "label value items buttons disabled note onchange",
		part: "label note busy render",
		picture: "label src height",
		pictures: "label items value height onselect",
		progress: "label value max note",
		row: "label note icon end disabled onclick",
		screen: "title render",
		scroll: "label height render text",
		sections: "label value items onchange",
		spinner: "label",
		tabs: "label value items onchange",
		text: "label value placeholder kind lines min max check disabled note clear oninput onchange",
		ticker: "label",
		value: "label value",
	};
	/* These have no place of their own for a line that explains them, so it stands under them. */
	const NOTED = ["check", "color", "dropdown", "order", "text"];

	const checkNames = (id, name, options) => {
		const known = OPTIONS[name].split(" ");
		Object.keys(options)
			.filter(key => !known.includes(key))
			.forEach(key => {
				const meant = known.find(x => x.toLowerCase() === key.toLowerCase()),
					hint = meant ? ' Did you mean "' + meant + '"?' : "";
				console.warn("[Framey] " + id + ": " + name + ' does not know "' + key + '".' + hint);
			});
	};
	/* Wrong use. The words are for whoever makes the plugin, so they say what it should be. */
	const wrong = words => {
		throw Object.assign(new Error(words), { name: "FrameyUse" });
	};
	/* Items as every newer control takes them. A plain word is its own id. */
	const itemsOf = (given, txt) => {
		if (!Array.isArray(given)) wrong('items needs a list, such as [{id: "a", label: "First"}].');
		const seen = new Set();
		return given.map((x, i) => {
			const item = x && typeof x === "object" ? x : { id: x, label: x },
				id = item.id === undefined ? item.label : item.id;
			if (typeof id !== "string" && !Number.isFinite(id))
				wrong("item " + (i + 1) + " needs an id, a word or a number.");
			if (seen.has(id)) wrong("two items have the id " + id + ". Give each its own.");
			seen.add(id);
			return { ...item, id, label: txt(item.label === undefined ? id : item.label), sub: txt(item.sub) };
		});
	};
	/* Items that each draw a part of the page. */
	const partsOf = (given, kind, t) => {
		const items = t.itemsOf(given);
		if (!items.length)
			wrong(
				`items needs at least one ${kind}, such as [{id: "a", label: "First", render: box => box.append("Words")}].`,
			);
		items.forEach(x => {
			if (typeof x.render !== "function") wrong(`the ${kind} "${x.label}" needs render(box), a function.`);
		});
		return items;
	};
	/* Draws one of them into a new box, which place(box) puts on the page. A fault in it stays in there.
	   again: what "Try again" does there. role: what the box is, if it is no page of tabs. */
	const drawPart = (item, place, t, { role = "tabpanel", again } = {}) => {
		const box = t.node("");
		if (role) {
			box.setAttribute("role", role);
			box.setAttribute("aria-label", item.label);
		}
		place(box);
		const failed = error => {
			if (!box.parentNode || !t.failed(error)) return;
			const words = t.node("fy-no", core.say("This part did not work."));
			if (!again) return box.replaceChildren(words);
			const retry = t.ui.button({ label: core.say("Try again"), css: "margin-top:10px", onclick: again });
			box.replaceChildren(words, retry);
		};
		try {
			const drawn = item.render(box);
			if (drawn && typeof drawn.then === "function") Promise.resolve(drawn).then(undefined, failed);
		} catch (error) {
			failed(error);
		}
		return box;
	};
	/* What stands on the button of a tab or section: its drawing, its name, and a small mark such as "3". */
	const dress = (button, item, t, drawing) => {
		const badge = t.txt(item.badge);
		if (!drawing.length && !badge) return button;
		button.setAttribute("aria-label", badge ? item.label + ", " + badge : item.label);
		button.replaceChildren(...drawing, t.node("", item.label), ...(badge ? [t.node("fy-bg", badge)] : []));
		return button;
	};
	/* A drawing beside words: one of Framey's by its name, or an element of the maker's own. */
	const sign = (given, mk, id) => {
		const box = mk(id, "fy-ic", "");
		box.setAttribute("aria-hidden", "true");
		if (given) box.append(given instanceof Node ? given : core.tools.icon(String(given)));
		return box;
	};
	/* An answer that comes without anybody being asked waits a moment. A plugin that asks in a loop would otherwise
	   leave Steam's page no time for anything else. */
	const later = value => new Promise(done => setTimeout(() => done(value), 250));
	const toolsFor = ({ id, alive, from, shared }) => {
		const t = {
			...shared,
			id,
			from,
			later,
			ui: shared.kit(id, alive, from),
			node: (cls, text) => shared.mk(id, cls, "", text),
			icon: core.tools.icon,
			wrong,
			itemsOf: given => itemsOf(given, shared.txt),
			partsOf: (given, kind) => partsOf(given, kind, t),
			drawPart: (item, place, how) => drawPart(item, place, t, how),
			sign: given => sign(given, shared.mk, id),
			dress: (button, item) => dress(button, item, t, shared.drawing(id, item.icon)),
		};
		return t;
	};

	/* Whether a plugin set what is already there, as one does that refreshes its page every second. */
	/* Only plain things are looked into. An element or a promise has nothing to compare: another one is another one. */
	const plain = x => !!x && typeof x === "object" && !x.nodeType && typeof x.then !== "function";
	const copy = x => (Array.isArray(x) ? x.map(y => (plain(y) ? { ...y } : y)) : x);
	const same = (a, b, inside = same) => {
		if (Object.is(a, b)) return true;
		if (!plain(a) || !plain(b)) return false;
		const keys = Object.keys(a);
		return keys.length === Object.keys(b).length && keys.every(key => inside(a[key], b[key]));
	};
	/* Puts the inside into the element. draw(element, options, tools) of a family gives a function for each thing that
	   can change without drawing the control again; for all others it is drawn anew, and "end" is called first.
	   What comes back is told the name of every option the plugin sets. */
	const start = (e, name, o, about) => {
		const { id, alive, family, shared } = about,
			t = toolsFor(about),
			seen = {};
		let live = {};
		const under = NOTED.includes(name) && t.node("fy-nt");
		const explain = () => {
			const to = e.querySelector("[tabindex],input,textarea");
			under.textContent = t.txt(o.note);
			if (under.textContent) e.append(under);
			else under.remove();
			if (under.textContent) to?.setAttribute("aria-description", under.textContent);
			else to?.removeAttribute("aria-description");
		};
		const draw = () => {
			if (!alive()) return;
			if (live.end) live.end();
			const focused = e.contains(document.activeElement);
			live = {};
			try {
				live = shared.part(family).draw[name](e, o, t);
				if (under) {
					explain();
					live = { ...live, note: explain };
				}
			} catch (error) {
				const use = shared.namedError(error, "FrameyUse"),
					title = o.label ? ' "' + t.txt(o.label) + '"' : "",
					said = t.node("fy-no", use ? name + title + ": " + error.message : core.say("This control did not work."));
				if (!use) core.diagnostic("ui.control_failed");
				said.setAttribute("role", "note");
				e.replaceChildren(said);
				console.error("[Framey] " + id + ": " + name + title + ": " + (error && error.message));
			}
			if (focused) t.ui.focus(e);
		};
		checkNames(id, name, o);
		Object.keys(o).forEach(key => (seen[key] = copy(o[key])));
		draw();
		return key => {
			/* The value is changed by the person too, so only the control itself knows whether this one is new. */
			if (key !== "value" && same(seen[key], o[key])) return;
			seen[key] = copy(o[key]);
			try {
				if (live[key]) return live[key](o[key]);
			} catch {
				/* A wrong one. Drawing it anew says what is wrong with it. */
			}
			draw();
		};
	};
	/* What a question and a menu answer when the plugin is gone before they could open. */
	const NOTHING = { ask: false, menu: null, screen: null };
	const answer = async (name, o, about) => {
		const { id, alive, family, shared } = about;
		if (!alive()) return later(NOTHING[name]);
		checkNames(id, name, o);
		try {
			return await shared.part(family)[name](o, toolsFor(about));
		} catch (error) {
			await later();
			throw shared.namedError(error, "FrameyUse") ? new Error(name + ": " + error.message) : error;
		}
	};
	core.controls.add("base", { css, start, answer, tools: toolsFor });
})();
