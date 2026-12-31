/* The search that forgives, for the lists the window sorts out. fy_search.py is the same for the service, and the rules
   in words stand there, at its top. Framey brings this file when a search is opened.
   Front door: core.seek(rows, texts) reads the rows once and gives find(typed) => { rows, counts, close }.
   texts(row) gives its short texts and its description, such as [["Night Clock", "clock"], "A quiet clock."]. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.seek) return;
	const HUMPS = /(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])/g,
		ACCENTS = /[\u0300-\u036f]+/g,
		SIGNS = /[^\p{L}\p{N}\p{M}\s]+/gu,
		LOOSE = /-* -*/g,
		UMLAUTS = new Map([
			["ä", "ae"],
			["ö", "oe"],
			["ü", "ue"],
		]),
		OTHERS = new Map([
			["ß", "ss"],
			["ς", "σ"],
			["æ", "ae"],
			["œ", "oe"],
			["ø", "o"],
			["ł", "l"],
			["đ", "d"],
			["ð", "d"],
			["þ", "th"],
			["ı", "i"],
		]);
	const ASCII = /^[\0-\x7f]*$/;
	const cut = words => words.split(/\s+/).filter(Boolean);

	/* Small letters without accents, and "-" for all signs between two of them. */
	const plain = low => {
		if (!ASCII.test(low))
			low = low
				.replace(/[ßςæœøłđðþı]/g, c => OTHERS.get(c))
				.normalize("NFKD")
				.replace(ACCENTS, "")
				.toLowerCase()
				.normalize("NFC");
		low = low.replace(SIGNS, "-").replace(/\s+/g, " ");
		return (low.includes("-") ? low.replace(LOOSE, " ") : low).replace(/^[- ]+|[- ]+$/g, "");
	};
	/* The text in plain letters, and once more with ae, oe and ue if that is something else. */
	const forms = text => {
		const low = text.normalize("NFC").toLowerCase(),
			long = low.replace(/[äöü]/g, c => UMLAUTS.get(c));
		return long === low ? [plain(low)] : [plain(low), plain(long)];
	};
	/* Each text on a line of its own, with a space around it, so that no word reaches from one into the next. */
	const lined = texts => texts.flatMap(forms).reduce((all, form) => all + " " + form + " \n", "");
	const size = word => [...word].length;

	/* One typed word and the ways it may stand in a text. */
	const word = typed => {
		const parts = forms(typed).map(form => form.split("-")),
			whole = parts.map(x => x.join("")),
			letters = size(whole[0]),
			long = whole.filter(x => size(x) > 3),
			joined = (x, gap, end = "") => new RegExp("[ -]" + [...x].join(gap) + end, "u");
		return {
			typed: typed.toLowerCase(),
			forms: whole,
			signs: !whole[0],
			parts: parts.filter(x => x.length > 1 && x.every(part => size(part) > 2)).map(x => x.map(word)),
			forgives: letters > 8 ? 2 : letters > 4 ? 1 : 0,
			inside: whole.filter(x => size(x) > 2),
			name: long.map(x => joined(x, "[ -]?")),
			story: long.map(x => joined(x, size(x) > 5 ? "[ -]?" : "-?", "[ -]")),
		};
	};
	/* Rule 3: the same but for signs. Most rows do not even have these letters one after the other, which is quickly seen. */
	const stands = (x, row) =>
		x.signs ||
		(x.forms.some(form => row.letters.includes(form)) &&
			(x.inside.some(form => row.names.includes(form) || row.story.includes(form)) ||
				x.name.some(way => way.test(row.names)) ||
				x.story.some(way => way.test(row.story)))) ||
		x.parts.some(parts => parts.every(part => stands(part, row)));

	const read = (row, texts) => {
		const [names, story, maker = ""] = texts(row).map(x =>
			Array.isArray(x) ? x.map(y => String(y ?? "")) : String(x ?? ""),
		);
		const known = {
			row,
			typed: [...names, story, maker].join(" ").toLowerCase(),
			names: lined(names.map(x => x.replace(HUMPS, " "))),
			story: lined([story, maker]),
		};
		known.letters = (known.names + known.story).replace(/[ -]/g, "");
		known.flat = lined([story]).replaceAll("-", " ");
		/* What a typed word may begin with in the names: the rest from each word on, written together. */
		const lines = known.names.split("\n").map(line => line.trim().split(/[ -]/));
		known.begins = new Set(lines.flatMap(words => words.map((_, at) => words.slice(at).join(""))));
		return known;
	};
	/* Whether text begins with typed, but for so many mistakes. It runs thousands of times for one letter, so it keeps its
	   three lines and looks only at the few places in each that so many mistakes can reach. */
	let older = [],
		old = [],
		now = [];
	const near = (typed, text, most) => {
		const high = typed.length,
			wide = Math.min(text.length, high + most);
		if (wide < high - most) return false;
		for (let j = 0; j <= most + 1; j++) old[j] = j;
		for (let i = 1; i <= high; i++) {
			const from = Math.max(1, i - most),
				to = Math.min(wide, i + most),
				letter = typed.charCodeAt(i - 1),
				before = i > 1 ? typed.charCodeAt(i - 2) : -1;
			let least = (now[from - 1] = i <= most ? i : most + 1);
			for (let j = from; j <= to; j++) {
				const here = text.charCodeAt(j - 1);
				let cost = old[j - 1] + (letter === here ? 0 : 1);
				if (old[j] + 1 < cost) cost = old[j] + 1;
				if (now[j - 1] + 1 < cost) cost = now[j - 1] + 1;
				if (j > 1 && before === here && letter === text.charCodeAt(j - 2) && older[j - 2] + 1 < cost)
					cost = older[j - 2] + 1;
				now[j] = cost;
				if (cost < least) least = cost;
			}
			now[to + 1] = most + 1;
			if (least > most) return false;
			[older, old, now] = [old, now, older];
		}
		return true;
	};
	const all = sets => {
		const every = new Set();
		sets.forEach(set => set.forEach(x => every.add(x)));
		return every;
	};

	core.seek = (rows, texts) => {
		const known = rows.map(row => read(row, texts)),
			begins = all(known.map(x => x.begins)),
			told = all(known.map(x => x.flat.split(/\s+/)));
		begins.forEach(place => told.delete(place));
		const find = typed => {
			const words = cut(typed).map(word);
			/* Signs alone are only looked for as they are. */
			if (words.every(x => x.signs)) words.forEach(x => (x.signs = false));
			const found = [[], [], []],
				rest = [];
			for (const one of known) {
				const ways = words.map(x => (one.typed.includes(x.typed) ? 0 : stands(x, one) ? 1 : 2)),
					way = Math.max(0, ...ways);
				if (way < 2) found[way].push(one.row);
				else rest.push({ one, missing: words.filter((_, at) => ways[at] === 2) });
			}
			const open = rest.filter(({ missing }) => missing.every(x => x.forgives)),
				close = new Map(words.map(x => [x, []]));
			/* The rows where each word that is still open is close to one of these places, or of those from before. */
			const forgiven = places => {
				if (!open.length) return [];
				close.forEach((those, x) => {
					if (x.forgives)
						for (const place of places) if (x.forms.some(form => near(form, place, x.forgives))) those.push(place);
				});
				const has = one => place => one.begins.has(place) || (places === told && one.flat.includes(" " + place + " "));
				return open.filter(({ one, missing }) => missing.every(x => close.get(x).some(has(one)))).map(x => x.one.row);
			};
			found[2] = forgiven(begins);
			if (!found.some(x => x.length)) found[2] = forgiven(told);
			const counts = found.map(x => x.length);
			return { rows: found.flat(), counts, close: !counts[0] && !counts[1] && counts[2] > 0 };
		};
		return find;
	};
})();
