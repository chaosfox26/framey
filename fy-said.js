/* What Framey writes where it is used, in the chosen language: the Store, the frame around a page, what stands in the
   controls for plugins, and what the service says. The pages of the window take theirs from the list by key instead.
   Front door: core.saying({English: chosen language}) takes the texts, core.say(text) gives one, or the same text when
   nobody has translated it. Framey sends this file only when another language than English is chosen. Without it
   core.say, in inject.js, gives back what it gets. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.saying) return;
	const GAP = /\{(\w+)\}/g;
	/* A number, a version, more words of Framey's, or a name: a name ends before the next sentence begins. */
	const NUMBERS = ["n", "all", "min", "max"],
		NAME = "((?:(?![.!?] | · |\\n)[^])+?)";
	const gap = name =>
		NUMBERS.includes(name) ? "(-?[\\d.,]+)" : name === "v" ? "(\\S+)" : name === "why" ? "([^]+?)" : NAME;
	/* Between two sentences, two lines, or two facts on one line. */
	const BETWEEN = /(\s*\n\s*| · |(?<=[.!?]) )/;
	const LONGEST = 4000;
	const exact = new Map();
	let shapes = [],
		listed = false;
	const keep = (english, chosen) => {
		if (!english.includes("{")) return exact.has(english) || exact.set(english, chosen);
		const names = [...english.matchAll(GAP)].map(found => found[1]),
			fixed = english.split(/\{\w+\}/);
		shapes.push({
			size: fixed.join("").length,
			names,
			chosen,
			/* "Update {name}" is a button. "Update it first." is a sentence that nobody has translated. */
			shape: new RegExp(
				"^" +
					fixed
						.map((part, i) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + (i < names.length ? gap(names[i]) : ""))
						.join("") +
					(fixed.at(-1) || names.at(-1) === "why" ? "$" : "(?<![.!?…])$"),
			),
		});
	};
	const parts = words => words.split(BETWEEN);
	core.saying = texts => {
		for (const [english, chosen] of Object.entries(texts)) {
			keep(english, chosen);
			/* A sentence of a longer text may also come alone, or beside another one. Not "{name} is {why}.": it would take
			   every text with an "is" in it, and leave most of it in English. */
			const [from, to] = [parts(english), parts(chosen)];
			if (from.length > 1 && from.length === to.length)
				from.forEach((part, i) => i % 2 || /\{\w+\}.*\{why\}/.test(part) || keep(part, to[i]));
		}
		shapes.sort((a, b) => b.size - a.size);
	};
	/* "Back" is on the list already. The list is complete only when all of the window's files are there. */
	const fromList = () => {
		listed = true;
		const chosen = framey.i18n.lang().toLowerCase(),
			known = [chosen, chosen.split("-")[0]].map(core.listIn);
		for (const [key, english] of core.listIn("en")) {
			const found = known.find(list => list.has(key));
			if (found && !english.includes("{") && !exact.has(english)) exact.set(english, found.get(key));
		}
	};
	/* "your games, account and files", each by itself, with the chosen word for "and". */
	const each = words => {
		const all = words.split(/, and |, | and /).map(core.say),
			last = all.pop();
		return all.length ? all.join(", ") + core.say(" and ") + last : last;
	};
	const one = words => {
		const known = exact.get(words);
		if (known !== undefined) return known;
		/* A short label also stands as a sentence. */
		if (words.endsWith(".") && exact.has(words.slice(0, -1))) return exact.get(words.slice(0, -1)) + ".";
		for (const { shape, names, chosen } of shapes) {
			const found = shape.exec(words);
			if (!found) continue;
			/* What is in a gap is a name or a number, which stays. Only {why} and {list} hold more
			   of Framey's words. */
			return chosen.replace(GAP, (whole, name) => {
				const value = found[names.indexOf(name) + 1];
				return value === undefined ? whole : name === "why" ? core.say(value) : name === "list" ? each(value) : value;
			});
		}
	};
	core.say = words => {
		if (typeof words !== "string" || !words || words.length > LONGEST) return words;
		if (!listed) fromList();
		const whole = one(words);
		if (whole !== undefined) return whole;
		const all = parts(words);
		return all.length < 2 ? words : all.map((part, i) => (i % 2 ? part : (one(part) ?? part))).join("");
	};
})();
