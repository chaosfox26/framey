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
		const form = { query: "", category: "all", source: page.source, sort: "name" };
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
		const total = () => (Number.isFinite(facts.total) ? facts.total : rows.length);
		const drop = () => {
			turn++;
			loading = false;
		};

		/* Every row of the list, with what the first answer says about it: only that one may have asked the server. */
		const readAll = async (arg, current) => {
			const all = [];
			let first = null;
			for (let answers = 0; answers < ANSWERS; answers++) {
				const refresh = arg.refresh && !first;
				const reply = await call("catalog_list", { ...arg, offset: all.length, limit: MOST, refresh });
				if (reply.error || !current()) return reply;
				first = first || reply;
				const some = Array.isArray(reply.rows) ? reply.rows.slice(0, MOST) : [];
				all.push(...some);
				if (!some.length || !(all.length < reply.total)) break;
			}
			return { ...first, rows: all };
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
			const arg = Object.assign({}, form, sourceArgs(), { offset: wanted, limit: LIMIT, refresh: !!refresh });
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
							incoming = (sorting ? listed : listed.slice(0, LIMIT)).map(entry).filter(Boolean),
							found = [...new Map(incoming.map(item => [identity(item), item])).values()];
						rows = everything ? found : found.filter(item => !hides(item));
						if (sorting && rank && form.sort === "name") {
							const places = new Map(rows.map(item => [item, rank(item)]));
							rows.sort((a, b) => places.get(a) - places.get(b));
						}
						hidden = found.length - rows.length;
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
			const { query, category, source, sort } = object(was.form);
			if (page.sources.some(each => each.id === source)) form.source = source;
			draft = form.query = text(query, 120);
			form.category = text(category, 100) || "all";
			form.sort = text(sort, 20) || "name";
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
			return load();
		};
		const reset = () => {
			draft = form.query = "";
			form.category = "all";
			form.sort = "name";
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
					rows = rows.map(row => (identity(row) === identity(item) ? found : row));
					return { entry: found };
				},
				reason => (alive() && at === turn ? { error: failure(reason) } : null),
			);
		};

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
			showAll,
			editURL,
			saveSource,
			next,
			previous,
			reach,
			details,
			drop,
		});
	};
	Object.defineProperty(core, "storeData", { value: Object.freeze({ create, text, object, failure }) });
})();
