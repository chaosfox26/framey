/* Store data: what a catalog lists, which filters are set and the requests behind them. It draws nothing. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.storeData) return;
	const LIMIT = 50;
	/* While a list is sorted out here, all of it is read: so many rows in one answer, and so many answers at most. */
	const MOST = 100,
		ANSWERS = 20;
	/* Signs that turn the writing direction around can make a name look like another one, so they are left out. */
	const TURNING = /[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g;
	const text = (value, max = 600) => (typeof value === "string" ? value.replace(TURNING, "").slice(0, max) : "");
	const object = value => (value && typeof value === "object" && !Array.isArray(value) ? value : {});
	const failure = reply => ({
		message: text(object(reply).error) || text(object(reply).message) || "No response was received.",
		code: text(object(reply).code, 80),
	});
	/* What a list knows about the upkeep of a plugin, in words, and "" for what it does not know. */
	const T = (key, vars) => framey.i18n.t("core", key, vars);
	const DAY = 86400000,
		SOON = 60, // days: until then "3 weeks ago", later the month,
		MONTHS = 335; // and its year as well, once the same month comes again.
	const midnight = at => Date.UTC(at.getFullYear(), at.getMonth(), at.getDate());
	/* The day a text begins with, as a midnight in UTC, or NaN. With a time of day it is that day in the person's own time. */
	const dayOf = value => {
		const [day] = /^\d{4}-\d\d-\d\d(?!\d)/.exec(value) || [],
			at = Date.parse(day);
		if (!(at >= 0) || new Date(at).toISOString().slice(0, 10) !== day) return NaN; // There is no 30 February.
		const exact = value[10] === "T" ? new Date(value) : NaN;
		return exact > 0 ? midnight(exact) : at;
	};
	const facts = Object.freeze({
		changed(item) {
			const at = dayOf(text(item.updated, 40)),
				days = Math.round((midnight(new Date(Date.now())) - at) / DAY),
				lang = framey.i18n.lang();
			/* A day in the future is a mistake in the list or a wrong clock. Tomorrow may only be another time zone. */
			if (!(days >= -1)) return "";
			if (days >= SOON) {
				const month = { month: "long", timeZone: "UTC", ...(days > MONTHS && { year: "numeric" }) };
				return T("facts.changed_in", { month: new Date(at).toLocaleDateString(lang, month) });
			}
			const ago = new Intl.RelativeTimeFormat(lang, { numeric: days < 2 ? "auto" : "always" });
			return T("facts.changed", {
				when: days < 7 ? ago.format(-Math.max(0, days), "day") : ago.format(-Math.floor(days / 7), "week"),
			});
		},
		/* An old day alone never means this: a plugin can simply be finished. */
		closed: item => (item.archived === true ? T("facts.closed") : ""),
		closedMeans: item => (item.archived === true ? T("facts.closed_means") : ""),
		/* A day as it is written, or "". */
		day(value) {
			const at = dayOf(text(value, 40));
			const how = { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" };
			return at >= 0 ? new Date(at).toLocaleDateString(framey.i18n.lang(), how) : "";
		},
		/* When exactly this version was checked, and the worst that came out. What cannot be read did not run. */
		looked(item) {
			const { day, checks } = object(item.looked),
				ends = Object.values(object(checks)).map(check => object(check).end),
				count = which => ends.filter(which).length,
				on = facts.day(day);
			if (!on || !ends.length) return "";
			const [key, many] = [
				["look.wrong", count(end => end === "fault")],
				["look.not_run", count(end => !["fine", "note", "fault"].includes(end))],
				["look.know", count(end => end === "note")],
			].find(([, many]) => many) || ["look.nothing", 0];
			return T("look.on", { day: on, end: T(key, { count: many }) });
		},
	});
	/*
	 * In which order a list stands: what a person can choose, what the service is asked for, and what was chosen last, kept
	 * for each Store by itself. "" is how a list stands by itself: the best match for a search, else each Store's own order.
	 */
	const ORDERS = new Map([
		["name", ["name", "asc", "ht.name_up"]],
		["name-", ["name", "desc", "ht.name_down"]],
		["updated", ["updated", "desc", "ht.newest"]],
		["updated-", ["updated", "asc", "ht.oldest"]],
		["downloads", ["downloads", "desc", "ht.most_used"]],
		["downloads-", ["downloads", "asc", "ht.least_used"]],
	]);
	const orders = Object.freeze({
		known: value => (ORDERS.has(value) ? value : ""),
		kept: store => orders.known(core.tools.safe(() => localStorage.getItem("fySort:" + store), "core.storage_failed")),
		keep: (store, value) =>
			core.tools.safe(() => localStorage.setItem("fySort:" + store, orders.known(value)), "core.storage_failed"),
		/* query: what was typed, if anything. */
		asks(value, query) {
			const [sort, order] = ORDERS.get(value) || [];
			return sort ? { sort, order } : { sort: query ? "relevance" : "name" };
		},
		/* Pairs of [value, name], two for each kind. usual: the name of "", if it is another order than the names. */
		choices: ({ usual, counted }) => [
			...(usual ? [["", usual]] : []),
			...[...ORDERS]
				.filter(([, [sort]]) => sort !== "downloads" || counted)
				.map(([value, [, , name]]) => [value, T(name)]),
		],
		/* What a card says about its place. used: how often it was downloaded, if the list counts that. */
		why(value, item, used) {
			const [sort] = ORDERS.get(value) || [];
			if (sort === "updated") return facts.changed(item);
			return sort === "downloads" && Number.isFinite(used)
				? T("ht.downloads", { number: used.toLocaleString(framey.i18n.lang()) })
				: "";
		},
	});
	/* How well the row at this place fits what was typed: letter for letter, but for signs, or with a typing mistake. */
	const fits = (reply, at) => {
		if (Array.isArray(reply.fits)) return reply.fits[at];
		const { found } = reply,
			[same, signs] = Array.isArray(found) ? found : [];
		return at < same ? 0 : at < same + signs ? 1 : 2;
	};
	/* Unique [id, name] pairs: the ones the catalog names, then any that only its entries mention. */
	const choices = (values, items, key) => {
		const found = new Map();
		(Array.isArray(values) ? values : []).slice(0, 200).forEach(value => {
			const id = typeof value === "string" ? text(value, 150) : text(object(value).id || object(value).value, 150);
			if (id) found.set(id, typeof value === "string" ? id : text(value.name || value.label, 150) || id);
		});
		items.forEach(item => {
			const id = text(item[key], 150);
			if (id && !found.has(id)) found.set(id, id);
		});
		return [...found];
	};

	/*
	 * page: which catalogs may be shown and how to remember the choice (see fy-catalog.js).
	 * changed(fresh): something to draw again; fresh means a new list, so start at its top.
	 * changed(false, true): only the choice of catalog changed, while the person is typing.
	 * hides(item): leave this entry out while the person has not asked for everything. The service cannot tell which.
	 * rank(item): the lowest number stands first, unless another order was chosen. It comes with hides.
	 * Every reply is dropped when a newer request, a new screen or a closed page has overtaken it.
	 */
	const create = ({ page, call: send, alive, changed, hides, rank }) => {
		/* sort is the order of the list, and found the one chosen for what was searched. */
		const form = { query: "", category: "all", source: page.source, sort: orders.kept(page.store), found: "" };
		let sources = page.sources,
			draft = "",
			url = "",
			rows = [],
			facts = {},
			offset = 0,
			trail = [],
			loading = false,
			error = null,
			saving = false,
			sourceError = null,
			everything = !hides || page.showsAll === true,
			hidden = 0;
		let turn = 0,
			sourceTurn = 0,
			sourceKnown = false,
			asked = {};

		const call = (name, arg) =>
			Promise.resolve()
				.then(() => {
					if (!alive()) throw new Error("This Store page is no longer open");
					return send(name, arg);
				})
				.then(object);
		const sourceArgs = item => {
			const source = item ? item._catalogSource : form.source;
			return Object.assign({ source }, source === "custom" ? { url: item ? item._catalogURL : url } : {});
		};
		const identity = item =>
			[
				item._catalogSource || form.source,
				item._catalogSource === "custom" ? item._catalogURL || "" : "",
				text(object(item.source).repository, 1000),
				text(item.id, 200),
				typeof item.identity === "string" ? item.identity : "",
			].join("\n");
		const entry = value => {
			const item = object(value),
				id = text(item.id, 200);
			if (!id || !page.accept(item)) return null;
			return Object.assign({}, item, {
				id,
				name: text(item.name, 200) || id,
				_catalogSource: form.source,
				_catalogURL: form.source === "custom" ? url : "",
			});
		};
		/* The order in use. A list without numbers of downloads cannot stand by them. */
		const order = () => {
			const chosen = form.query ? form.found : form.sort;
			return chosen.startsWith("downloads") && facts.counted === false ? "" : chosen;
		};
		const total = () => (Number.isFinite(facts.total) ? facts.total : rows.length);
		const drop = () => {
			turn++;
			loading = false;
		};

		/* Every row of the list, with what the first answer says about it: only that one may have asked the server. */
		const readAll = async (arg, current) => {
			const all = [],
				more = { used: [], fits: [] };
			let first = null;
			for (let answers = 0; answers < ANSWERS; answers++) {
				const refresh = arg.refresh && !first;
				const reply = await call("catalog_list", { ...arg, offset: all.length, limit: MOST, refresh });
				if (reply.error || !current()) return reply;
				first = first || reply;
				const some = Array.isArray(reply.rows) ? reply.rows.slice(0, MOST) : [];
				all.push(...some);
				for (const [key, said] of Object.entries(more)) if (Array.isArray(reply[key])) said.push(...reply[key]);
				if (!some.length || !(all.length < reply.total)) break;
			}
			const said = Object.entries(more).filter(([, each]) => each.length);
			return { ...first, ...Object.fromEntries(said), rows: all };
		};
		/* The range on screen changes only when its rows arrive, so it always describes what is shown. */
		const load = (request = {}) => {
			const sorting = !!hides;
			const { refresh = false, keep = false, quiet = false } = request;
			const wanted = (!sorting && request.offset) || 0,
				steps = (!sorting && request.trail) || [];
			asked = { offset: wanted, trail: steps, keep };
			if (!sourceKnown) {
				loading = true;
				error = null;
				changed(!keep);
				return Promise.resolve();
			}
			const at = ++turn;
			loading = !quiet;
			error = null;
			if (!quiet) changed(!keep);
			const { query, category } = form,
				sorted = orders.asks(query ? form.found : form.sort, query);
			const arg = Object.assign({ query, category }, sorted, sourceArgs(), {
				offset: wanted,
				limit: LIMIT,
				refresh: !!refresh,
			});
			const current = () => alive() && at === turn;
			return (sorting ? readAll(arg, current) : call("catalog_list", arg)).then(
				reply => {
					if (!current()) return;
					loading = false;
					if (quiet && reply.error) return;
					facts = Object.assign({}, facts, reply);
					if (reply.error) error = failure(reply);
					else {
						const listed = Array.isArray(reply.rows) ? reply.rows : [],
							fit = new Map(),
							used = Array.isArray(reply.used) ? reply.used : [],
							incoming = (sorting ? listed : listed.slice(0, LIMIT))
								.map((value, at) => {
									const item = entry(value);
									if (item) item._used = used[at];
									return fit.set(item, fits(reply, at)) && item;
								})
								.filter(Boolean),
							found = [...new Map(incoming.map(item => [identity(item), item])).values()];
						rows = everything ? found : found.filter(item => !hides(item));
						hidden = found.length - rows.length;
						/* What was typed exists, but is hidden: then nothing merely similar takes its place. */
						const sure = item => fit.get(item) < 2;
						if (hidden && found.some(sure) && !rows.some(sure)) rows = [];
						if (sorting && rank && !order()) {
							const typed = query.toLowerCase(),
								places = new Map(rows.map(item => [item, rank(item)]));
							/* One that is called so stands before one that only speaks of it. */
							const speaks = item => !item.name.toLowerCase().includes(typed);
							rows.sort((a, b) => fit.get(a) - fit.get(b) || speaks(a) - speaks(b) || places.get(a) - places.get(b));
						}
						if (sorting) facts.total = rows.length;
						offset = wanted;
						trail = steps;
					}
					changed(false);
				},
				reason => {
					if (!alive() || at !== turn || quiet) return;
					loading = false;
					error = failure(reason);
					changed(false);
				},
			);
		};

		/* Ask which catalog was saved before showing any. Showing another one without a word would mislead. */
		const start = (again = false) => {
			loading = true;
			error = null;
			changed(!again);
			const at = ++sourceTurn;
			const settle = reply => {
				if (!alive() || at !== sourceTurn) return;
				if (page.savedSource && (reply.error || !reply.source)) {
					loading = false;
					error = failure(reply);
					return changed(false);
				}
				const known = page.sources.map(source => source.id),
					listed = (Array.isArray(reply[page.sourceList]) ? reply[page.sourceList] : [])
						.slice(0, 20)
						.map(object)
						.filter(source => known.includes(source.id))
						.map(source => ({ id: source.id, label: text(source.label, 150) || source.id }));
				if (listed.length === known.length) sources = [...new Map(listed.map(x => [x.id, x])).values()];
				const saved = object(reply.source);
				if (page.savedSource && sources.some(source => source.id === saved.id)) form.source = saved.id;
				url = text(reply.custom_url, 2000) || (saved.id === "custom" ? text(saved.url, 2000) : "");
				sourceKnown = true;
				if (loading) return load(asked);
				changed(false, true);
			};
			return call("catalog_sources", {}).then(settle, reason => settle({ error: failure(reason).message }));
		};
		/* Before start(): shows the list as it was in an earlier window. */
		const restore = was => {
			const { query, category, source, sort, found } = object(was.form);
			if (page.sources.some(each => each.id === source)) form.source = source;
			draft = form.query = text(query, 120);
			form.category = text(category, 100) || "all";
			form.sort = orders.known(sort);
			form.found = orders.known(found);
			const count = value => (Number.isSafeInteger(value) && value > 0 ? value : 0);
			asked = { offset: count(was.offset), trail: (Array.isArray(was.trail) ? was.trail : []).map(count), keep: true };
		};
		const retry = () => (sourceKnown ? load(Object.assign({}, asked, { refresh: true })) : start());

		/* Typing is only a draft until Search is pressed. It also stops a list from replacing what is being typed. */
		const type = value => {
			draft = value.slice(0, 120);
			turn++;
			const stopped = loading;
			loading = false;
			return stopped;
		};
		const submit = () => {
			draft = form.query = draft.trim();
			if (!form.query) form.found = "";
			return load();
		};
		const reset = () => {
			draft = form.query = form.found = "";
			form.category = "all";
			return load();
		};
		const saveSource = () => {
			turn++;
			const at = ++sourceTurn;
			sourceKnown = true;
			rows = [];
			facts = {};
			offset = hidden = 0;
			loading = saving = false;
			error = sourceError = null;
			if (page.remember) {
				page.remember(form.source);
				return load();
			}
			if (form.source === "custom" && !url) {
				sourceError = { message: "Enter a custom catalog URL, then apply the source.", code: "" };
				return changed(false);
			}
			saving = true;
			changed(false);
			const settle = reply => {
				if (!alive() || at !== sourceTurn) return;
				saving = false;
				if (!reply.error) return load();
				sourceError = failure(reply);
				changed(false);
			};
			return call("catalog_sources", sourceArgs()).then(settle, reason => {
				const { message, code } = failure(reason);
				settle({ error: message, code });
			});
		};
		const filter = (key, value) => {
			form[key] = value;
			return key === "source" ? saveSource() : load();
		};
		/* The one for a search holds until nothing is searched any more, and does not touch the one for the list. */
		const sortBy = value => {
			if (form.query) form.found = orders.known(value);
			else orders.keep(page.store, (form.sort = orders.known(value)));
			return load();
		};
		const showAll = all => {
			everything = all;
			if (page.rememberAll) page.rememberAll(all);
			return load();
		};
		const editURL = value => {
			url = value.slice(0, 2000);
			turn++;
			sourceTurn++;
			saving = loading = false;
		};

		const next = () => load({ offset: offset + rows.length, trail: [...trail, offset] });
		const previous = () => load({ offset: trail.at(-1) || 0, trail: trail.slice(0, -1) });
		/* Make sure the entries from one position on are loaded, for pages that do not match the server's own. */
		const reach = async (from, size) => {
			const ready = () => from >= offset && Math.min(from + size, total()) <= offset + rows.length;
			if (ready()) return changed(false);
			if (from < offset) await load({ offset: Math.max(0, from + size - LIMIT), keep: true });
			if (!ready() && !error && !loading) await load({ offset: from, keep: true });
		};

		/* Resolves to the entry, to an error, or to nothing when the answer came too late to matter. */
		const details = item => {
			const at = ++turn;
			loading = false;
			return call("catalog_details", Object.assign({ id: item.id }, sourceArgs(item))).then(
				reply => {
					if (!alive() || at !== turn) return null;
					if (reply.error) return { error: failure(reply) };
					if (typeof reply.stale === "boolean") facts.stale = reply.stale;
					if (reply.origin) facts.origin = reply.origin;
					if (typeof reply.warning === "string") facts.warning = reply.warning;
					for (const key of ["fetch_error", "retry_after", "hold"])
						if (Object.prototype.hasOwnProperty.call(reply, key)) facts[key] = reply[key];
					const found = entry(reply.entry);
					if (!found || found.id !== item.id)
						return {
							error: {
								message: "The plugin's details were not returned. Retry before installing.",
								code: "invalid_details",
							},
						};
					found._catalogSource = item._catalogSource;
					found._catalogURL = item._catalogURL;
					found._used = item._used;
					rows = rows.map(row => (identity(row) === identity(item) ? found : row));
					return { entry: found };
				},
				reason => (alive() && at === turn ? { error: failure(reason) } : null),
			);
		};

		/* For a page that is on show already: whether the maker closed the plugin's project, or null when that is
		   not known. Nobody waits for it. */
		const askClosed = item =>
			call("catalog_details", { id: item.id, ...sourceArgs(item), archived: true }).then(
				reply => reply.archived,
				() => null,
			);

		return Object.freeze({
			form,
			get sources() {
				return sources;
			},
			get draft() {
				return draft;
			},
			get url() {
				return url;
			},
			get rows() {
				return rows;
			},
			get facts() {
				return facts;
			},
			get offset() {
				return offset;
			},
			get total() {
				return total();
			},
			/* Whether a part of the list may be left out, and how many entries are left out now. */
			get sorts() {
				return !!hides;
			},
			get order() {
				return order();
			},
			get orders() {
				const usual = form.query ? T("ht.best_match") : hides && T("ease.best_first");
				return orders.choices({ usual, counted: facts.counted === true });
			},
			why: item => orders.why(order(), item, item._used),
			get everything() {
				return everything;
			},
			get hidden() {
				return hidden;
			},
			get loading() {
				return loading;
			},
			get error() {
				return error;
			},
			get saving() {
				return saving;
			},
			get sourceError() {
				return sourceError;
			},
			/* A list was stopped before anything was ever shown. */
			get waiting() {
				return !loading && !error && !Object.keys(facts).length;
			},
			get filtered() {
				return !!(form.query || form.category !== "all");
			},
			/* Everything found has a typing mistake forgiven, so the page asks "Did you mean". */
			get close() {
				const found = Array.isArray(facts.found) ? facts.found : [];
				return rows.length > 0 && !found[0] && !found[1] && found[2] > 0;
			},
			/* Why nothing can be installed from this list, in the service's words. The Decky Store does not say. */
			get hold() {
				return text(object(facts.hold).message, 300);
			},
			get offline() {
				if (facts.hold !== undefined) return !!facts.hold;
				return facts.stale === true || facts.origin === "bundled";
			},
			get sourceName() {
				const known = sources.find(source => source.id === form.source);
				return text(object(facts.source).label, 200) || (known && known.label) || form.source;
			},
			get categories() {
				return choices(facts.categories, rows, "category").filter(value => value[0] !== "all");
			},
			call,
			identity,
			sourceArgs,
			start,
			restore,
			get place() {
				return { form: { ...form }, offset, trail };
			},
			load,
			retry,
			refresh: () => (sourceKnown ? load({ refresh: true }) : start()),
			reload: () => (loading ? undefined : load({ offset, trail, keep: true, quiet: true })),
			type,
			submit,
			reset,
			filter,
			sortBy,
			showAll,
			editURL,
			saveSource,
			next,
			previous,
			reach,
			details,
			askClosed,
			drop,
		});
	};
	Object.defineProperty(core, "storeData", { value: Object.freeze({ create, text, object, failure, facts, orders }) });
})();
