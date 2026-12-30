/* What the newer controls share: which options they take, how one is drawn, and what is said when it is used wrongly.
   fy-ui.js makes the empty element and fetches this file with the first control. Front door: start and answer. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css =
		".fy-no{padding:14px 20px;border-radius:22px;background:#1d1d2b;color:#ff9a9a;font-size:20px;line-height:1.35;overflow-wrap:anywhere}";
	const OPTIONS = {
		ask: "title text yes no danger",
		check: "label value disabled onchange",
		color: "label value items disabled onchange",
		menu: "title items",
		dropdown: "label value items placeholder disabled onchange",
		order: "label value items disabled onchange",
		progress: "label value max note",
		sections: "label value items onchange",
		spinner: "label",
		tabs: "label value items onchange",
		text: "label value placeholder kind lines min max check disabled oninput onchange",
		value: "label value",
	};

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
	/* Draws one of them into a new box, which place(box) puts on the page. A fault in it stays in there. */
	const drawPart = (item, place, t) => {
		const box = t.node("");
		box.setAttribute("role", "tabpanel");
		box.setAttribute("aria-label", item.label);
		place(box);
		const failed = error => {
			if (!box.parentNode || !t.failed(error)) return;
			box.replaceChildren(t.node("fy-no", core.say("This part did not work.")));
		};
		try {
			const drawn = item.render(box);
			if (drawn && typeof drawn.then === "function") Promise.resolve(drawn).then(undefined, failed);
		} catch (error) {
			failed(error);
		}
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
			drawPart: (item, place) => drawPart(item, place, t),
		};
		return t;
	};

	/* Whether a plugin set what is already there, as one does that refreshes its page every second. */
	const copy = x => (Array.isArray(x) ? x.map(y => (y && typeof y === "object" ? { ...y } : y)) : x);
	const same = (a, b, inside = same) => {
		if (Object.is(a, b)) return true;
		if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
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
		const draw = () => {
			if (!alive()) return;
			if (live.end) live.end();
			const focused = e.contains(document.activeElement);
			live = {};
			try {
				live = shared.part(family).draw[name](e, o, t);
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
	const NOTHING = { ask: false, menu: null };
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
	core.controls.add("base", { css, start, answer });
})();
