/* Plugins made for Framey 1.0: gives their page the one `Framey` object they know, which is window.Framey itself.
   Front door: core.admit, core.keyOf, core.tells. On window.Framey, for these plugins only: register, _meta and _run.
   Every rule for them is here or in fy_old_plugins.py, which says who they are. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.admit) return;
	const defineProperty = Object.defineProperty;
	const PromiseConstructor = Promise;
	const waiting = new Map(),
		started = new Map();
	const others = []; // Names under which these plugins look for themselves in Framey.plugins, beside their own.
	let running = null;
	const words = (own, given) => String(own || given || "");
	/* The registry locks what it registers. 1.0 did not, and plugins change their name later, so it gets this instead. */
	const page = (entry, p) => ({
		id: entry.id,
		get name() {
			return words(p.name, entry.meta.name) || entry.id;
		},
		set name(value) {},
		get short() {
			return words(p.short, entry.meta.short) || this.name.split(" ")[0];
		},
		set short(value) {},
		render: (box, api) => p.render(box, api),
		dispose: () => (typeof p.dispose === "function" ? p.dispose() : undefined),
	});
	/* In 1.0 a page could have an id of its own. It is in the list, marked so that Framey's window passes over it. */
	const listed = (entry, p, shown) => {
		if (p.id === undefined || p.id === entry.id) return;
		const other = Object.create(shown, { id: { value: String(p.id), enumerable: true } });
		others.push(defineProperty(other, "dead", { value: true }));
	};
	const list = core.plugins;
	if (list) core.plugins = () => [...list(), ...others]; // Without the registry there is no list, and no plugin starts.
	const register = p => {
		const entry = running || started.get(p.id) || started.get(framey._meta && framey._meta.id);
		if (!entry)
			throw new Error("Only a plugin made for Framey 1.0 can register here. Use the Framey object you were given.");
		const shown = page(entry, p);
		listed(entry, p, shown);
		if (!entry.api) return void (entry.api = entry.handle.register(shown));
		entry.more = (entry.more || 1) + 1;
		const added = entry.api.pages
			? entry.api.pages.register({
					id: "tab-" + entry.more,
					title: shown.name,
					render: box => shown.render(box, entry.api),
				})
			: { error: "Framey's part for more pages is missing" };
		if (added.error) throw new Error(added.error);
	};
	core.admit = (id, key, meta) => {
		const entry = { id, key, meta: Object.assign({}, meta) };
		try {
			entry.handle = core.bind(id, key, meta, true);
		} catch (error) {
			entry.problem = error;
		}
		waiting.set(id, entry);
	};
	/* What 1.0 told every plugin about Framey itself, and opening and closing it. Changing plugins is not possible any more. */
	core.tells = method => started.size > 0 && ["list", "store", "toggle"].includes(method);
	/* As 1.0 answered. A name of the person's own is nobody else's business, and these plugins find others by name. */
	const asMade = row => {
		if (!row.own_name) return row;
		const made = { ...row, name: row.maker_name };
		["own_name", "maker_name", "maker"].forEach(key => delete made[key]);
		return made;
	};
	core.told = reply => (Array.isArray(reply) ? reply.map(asMade) : reply);
	core.keyOf = id => (started.has(id) ? started.get(id).key : undefined);
	defineProperty(framey, "_meta", { value: undefined, writable: true });
	defineProperty(framey, "_run", {
		value(id) {
			const entry = waiting.get(id);
			waiting.delete(id);
			if (!entry) throw new Error("Framey did not expect this plugin");
			if (entry.problem) throw entry.problem;
			started.set(id, entry);
			framey._meta = entry.meta;
			running = entry;
			/* As soon as its file has run to the end, which no later line in it can tell when it fails. */
			PromiseConstructor.resolve().then(() => {
				if (running === entry) running = null;
			});
		},
	});
	defineProperty(framey, "register", {
		value(p) {
			const now = running;
			register(p);
			/* 1.0 gave nothing back. A plugin that followed a later guide without saying so expects its tools here. */
			return now ? now.api : undefined;
		},
	});
})();
