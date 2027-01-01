/*
 * Store view: which screen of a store is open, what is on it and what its buttons do.
 * The Framey Store and the Decky Store are both a "page" description handed to open().
 * fy-store-panel.js draws the screens in Steam's panel and fy-store-window.js draws them in the Framey window.
 *
 * A screen is a list of pieces, and every piece has the label of the section it belongs to:
 *   { label, copy, tone, heading, mark }                   words
 *   { label, button, run, primary, disabled, report }      a button; "first" puts it on the left in the window
 *   { label, choice, options, value, pick }                a menu
 *   { label, input, type, value, max, edit }               a text field
 */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.storeData || !core.storeJob || core.storeView) return;
	const { text, object, facts } = core.storeData;
	const T = (key, vars) => framey.i18n.t("core", key, vars);
	const INSTALLATION = "Installation"; /* the group on a card that both of its buttons stand in */
	const REPORT = "Report to Framey";
	const CUSTOM =
		"A catalog is a list of plugins that anyone can make. Framey does not check what is on it. A plugin can do anything you can do on this headset, so only use the address of someone you trust.";
	const FILTERS = "Filters";
	const RISK =
		"This plugin can do anything you can do on this headset. Install it only if you trust where it comes from.";
	/* The same where there is little room. */
	const RISK_BRIEF = "This plugin can do anything you can do on this headset. Install it only if you trust it.";
	const copy = (label, values, tone = "soft", extra = {}) =>
		[]
			.concat(values || [])
			.filter(Boolean)
			.map(value => Object.assign({ label, tone }, extra, typeof value === "string" ? { copy: value } : value));
	const when = seconds => new Date(seconds * 1000).toLocaleString(core.dates && core.dates());
	/* What was recorded on a real headset. The service says so only for exactly this build, and only that counts. */
	const tested = item => {
		const known = object(item.frame_tests),
			tests = Array.isArray(known.tests) ? known.tests.map(object) : [];
		if (known.this_version !== true)
			return {
				line: ["ask", tests.length ? "Only another version was tested" : "Nobody has recorded a test in VR"],
			};
		const first = values => text((Array.isArray(values) ? values : [])[0], 200);
		return (
			{
				works: {
					tone: "good",
					label: "Works on Steam Frame",
					short: "Tested",
					line: ["good", "Tested on a Steam Frame"],
				},
				partly: {
					tone: "ask",
					label: "Partly works on Steam Frame",
					short: "Partly",
					line: ["ask", first(object(tests[0]).problems) || "Tested on a Steam Frame"],
				},
				fails: {
					tone: "bad",
					label: "Does not work on Steam Frame",
					short: "Won't work",
					line: ["bad", first(object(tests[0]).problems) || "Tested on a Steam Frame"],
				},
			}[known.status] || { line: ["ask", "Nobody has recorded a test in VR"] }
		);
	};
	const testPieces = item => {
		const known = object(item.frame_tests);
		return copy("Headset tests", [
			text(known.label, 300),
			...(Array.isArray(known.tests) ? known.tests : [])
				.slice(0, 5)
				.map(object)
				.map(test =>
					[
						["Version " + text(test.version, 40), text(test.result, 20), text(test.date, 20)]
							.filter(Boolean)
							.join(" · "),
						...["works", "problems"].flatMap(key =>
							(Array.isArray(test[key]) ? test[key] : []).slice(0, 12).map(line => "- " + text(line, 200)),
						),
					].join("\n"),
				),
		]);
	};
	/* Each check of exactly this version, and who read its code. None of it says that the plugin is safe. */
	const LOOKS = ["files", "package", "asks", "internet", "programs", "opened", "old", "large"],
		ASKS = ["administrator", "steam", "home", "companions", "keepalive", "privileged"],
		WHYS = ["room", "browser", "code", "proof"];
	const twelve = names => (Array.isArray(names) ? names : []).slice(0, 12).map(name => text(name, 200));
	const lookPieces = item => {
		if (item.looked === undefined) return [];
		const { checks, read } = object(item.looked),
			day = facts.day(object(item.looked).day);
		if (!day) return copy(T("look.title"), T("look.none"));
		const named = (key, name) => (key === "asks" && ASKS.includes(name) ? T("look.asks_" + name) : name);
		const told = LOOKS.map(key => {
			const { end, names, why } = object(object(checks)[key]),
				found = twelve(names),
				/* Such a part belongs to the system, so the test room leaves it out. */
				rights = key === "opened" && twelve(object(object(checks).asks).names).includes("administrator");
			const ended =
				end === "note" || end === "fault"
					? T("look.is_" + end)
					: end !== "fine"
						? T("look.is_not_run") + (WHYS.includes(why) ? ". " + T("look.why_" + why) : "")
						: ["files", "opened"].includes(key)
							? T("look.fine_" + key + (rights ? "_rights" : ""))
							: T("look.nothing");
			return [T("look." + key) + ": " + ended, ...found.map(name => "- " + named(key, name))].join("\n");
		});
		const readers = (Array.isArray(read) ? read : [])
			.map(object)
			.filter(one => one.by === "person" || one.by === "ai")
			.map(one => ({ by: one.by, name: text(one.name, 60), day: facts.day(one.day), left: twelve(one.not_read) }));
		return copy(T("look.title"), [
			T("look.means", { v: text(item.version, 40), day }),
			...told,
			...readers.map(one =>
				[
					T(one.by === "ai" ? "look.ai" : one.name ? "look.person" : "look.somebody", one),
					one.left.length && T("look.not_read", { names: one.left.join(", ") }),
				]
					.filter(Boolean)
					.join(" "),
			),
			!readers.some(one => one.by === "person") && T("look.nobody"),
		]);
	};
	/* The words and Cancel button of a running install or import, for a page's own "lead" and "notice". */
	const cancelPiece = (label, name, job, view) =>
		job && job.canCancel ? [{ label, button: name, short: "Cancel", run: view.guard(job.cancel) }] : [];
	const positive = value => Number.isFinite(value) && value > 0;
	const summary = item =>
		[text(item.category, 100), text(item.channel, 100), item.version && "v" + text(item.version, 100)]
			.filter(Boolean)
			.join(" · ");

	/* The same line on a plugin's own page, where the day of its last change says more than its category. */
	const headline = item =>
		[
			item.channel !== "stable" && text(item.channel, 100),
			item.version && "v" + text(item.version, 100),
			/* A check of exactly this version tells more than its last change, which stands under All details. */
			facts.looked(item) || facts.changed(item) || text(item.category, 100),
			facts.closed(item),
		]
			.filter(Boolean)
			.join(" · ");

	/* And below its name in the list. */
	const teaser = item => text(item.description, 120).replace(/\s+/g, " ");

	/*
	 * Remove asks its question under Plugins, where every plugin is removed, and leads back to the same place here. The
	 * service loads the window again once a plugin is gone, so the place is kept where the next window finds it.
	 * asked() gives the plugin that the question is about, once. back() opens the Store it came from.
	 */
	const LEAVING = "fyStoreRemove",
		WAY_BACK = 20000,
		ROUTES = { framey: "#discover", decky: "#decky-store" };
	const { session, safe } = core.tools;
	const leaving = () => object(safe(() => JSON.parse(session(LEAVING) || "{}"), "core.storage_failed"));
	const keep = value => session(LEAVING, value ? JSON.stringify(value) : "");
	const recent = at => Date.now() - at >= 0 && Date.now() - at < WAY_BACK;
	const removal = Object.freeze({
		ask(id, place) {
			keep({ id, place, asks: true, at: Date.now() });
			framey.open("#home");
		},
		asked() {
			const now = leaving();
			if (now.asks !== true) return "";
			keep({ ...now, asks: false });
			/* A window that never came must not ask much later, when nobody knows why. */
			return recent(now.at) ? text(now.id, 200) : "";
		},
		back() {
			const now = leaving();
			keep({ ...now, asks: false, at: Date.now() });
			framey.open(ROUTES[object(now.place).store] || "#home");
		},
		place(store) {
			const { place, at } = leaving();
			return object(place).store === store && recent(at) ? place : null;
		},
		over: () => keep(null),
	});

	let active = null;
	const open = (page, env) => {
		if (active) active.dispose();
		const { box } = env;
		let dead = false,
			at = "browse",
			turn = 0,
			selected = null,
			direct = !!env.item,
			/* Back on a plugin's page after the window was loaded again: its list has not been read yet. */
			unlisted = false,
			opening = false,
			reviewed = false,
			detailError = null,
			plan = null,
			filterOpen = false,
			reportPending = false,
			reportError = "",
			draw = null;
		const alive = () => !dead && active === handle && box.isConnected && (!env.alive || env.alive());
		/* Only Framey's own window has a place for it. The page says which entries it does not expect to work. */
		const windowed = env.singleWindow && env.singleWindow() && core.storeWindow;
		const store = core.storeData.create({
			hides: windowed && page.hides && (item => page.hides(item, view)),
			rank: page.rank && (item => page.rank(item, view)),
			page,
			call: env.call,
			alive,
			changed(fresh, choices) {
				if (at !== "browse" || !draw || (choices && !filterOpen)) return;
				draw.show({ fresh });
			},
		});
		/* The window hands an address over only with Apply source, so typing one there also chooses that list. */
		const typesOwn = windowed && page.sources.some(source => source.id === "custom");
		const data = typesOwn
			? Object.create(store, {
					editURL: {
						value(url) {
							store.form.source = "custom";
							store.editURL(url);
						},
					},
				})
			: store;
		const go = name => {
			const fresh = at !== name;
			at = name;
			turn++;
			reportError = "";
			if (name !== "confirm") plan = null;
			return fresh;
		};
		const guard = run => () => {
			if (alive()) return run();
		};

		const report = (item, error, code) => {
			if (reportPending || !alive()) return;
			const from = turn;
			const about = page.reportAbout ? page.reportAbout(item, view) : {};
			const context = {
				plugin: {
					name: item ? text(item.name, 200) : "",
					version: item ? text(about.version || item.version, 200) : "",
					source: about.source || "framey",
				},
				error: text(error, 600),
				code: text(code, 80),
			};
			const settle = (pending, message = "") => {
				reportPending = pending;
				if (from === turn) reportError = message;
				if (alive()) draw.reporting();
			};
			if (typeof env.report !== "function")
				return settle(false, "Reporting is unavailable. Reopen Framey and try again.");
			settle(true);
			return Promise.resolve()
				.then(() => env.report(context))
				.then(
					() => settle(false),
					() => settle(false, "The report preview could not be opened. Try Report to Framey again."),
				);
		};
		const reportPiece = (label, item, error = "", code = "") => ({
			label,
			button: REPORT,
			run: guard(() => report(item, error, code)),
			report: true,
		});

		const back = guard(() => {
			data.drop();
			removal.over();
			/* Opened straight on one plugin: go back to where the person came from. */
			if (direct && env.leave) return env.leave();
			if (direct || unlisted) data.start(unlisted);
			direct = unlisted = false;
			const from = selected;
			draw.show({ fresh: go("browse"), focus: from ? "Details: " + from.name : "Search" });
		});
		const details = guard(() => draw.show({ fresh: go("details") }));
		const openItem = item => {
			const fresh = go("details");
			selected = item;
			reviewed = false;
			opening = true;
			detailError = null;
			if (page.opened) page.opened(item);
			draw.show({ fresh });
			return data.details(item).then(reply => {
				if (!reply || !alive() || selected !== item) return;
				opening = false;
				if (reply.error) detailError = reply.error;
				else {
					selected = reply.entry;
					reviewed = typeof selected.identity === "string" && !!selected.identity;
				}
				if (at === "details") draw.show({});
				if (reply.entry && reply.entry.ask_archived === true) lookAfter(reply.entry);
			});
		};
		/* Asked once, when the page is there already. Without an answer it stays as it is. */
		const lookAfter = item =>
			data.askClosed(item).then(closed => {
				if (typeof closed !== "boolean" || closed === !!item.archived || !alive()) return;
				item.archived = closed;
				if (selected === item && at === "details") draw.show({});
			});
		/* Nothing is installed from the details screen. The person always reads what will happen first. */
		const review = next => {
			if (at !== "details") return;
			removal.over();
			const fresh = go("confirm");
			plan = next;
			draw.show({ fresh, focus: "Cancel" });
		};
		const confirm = mine =>
			guard(() => {
				if (at !== "confirm" || plan !== mine || (mine.blocked && mine.blocked())) return;
				const start = mine.run();
				details();
				if (start) return start();
			});

		/* What is known about the catalog itself: where it came from and how old it is. */
		const provenance = item => {
			const facts = data.facts,
				problem = text(facts.fetch_error, 600);
			return [
				...copy(
					"Catalog source",
					[
						text(facts.notice, 600),
						facts.origin === "bundled"
							? "Showing the bundled catalog. Refresh to check for current releases."
							: facts.stale === true
								? "Showing saved catalog data that may be out of date."
								: facts.origin === "cache" && "Showing saved catalog data.",
						text(facts.warning, 600),
						problem !== facts.warning && problem,
					],
					"warn",
				),
				...(!item && problem ? [reportPiece("Catalog source", null, problem)] : []),
				...copy("Catalog source", [
					problem && positive(facts.retry_after) && "Try again after: " + when(facts.retry_after),
					positive(facts.downloaded_at) && "Catalog saved: " + when(facts.downloaded_at),
					positive(facts.checked_at) && "Last checked: " + when(facts.checked_at),
				]),
			];
		};
		const catalogPieces = () => [
			...copy("Catalog source", "Catalog: " + data.sourceName),
			...provenance(),
			...copy("About Decky", page.about && page.about()),
		];
		const about = id => text(object(page.sources.find(source => source.id === id)).about, 200);
		/* The one press back to the store's ordinary list, its first, while another one is in use. */
		const homeward = () =>
			page.home && data.form.source !== page.sources[0].id
				? {
						label: FILTERS,
						button: page.home,
						short: page.homeShort,
						run: guard(() => data.filter("source", page.sources[0].id)),
					}
				: null;
		/* The order of the list. Framey's own window has a button of its own for it. */
		const sortPiece = () => ({
			label: FILTERS,
			choice: "Sort",
			options: data.orders,
			value: data.orders.some(([value]) => value === data.order) ? data.order : "name",
			pick: value => alive() && data.sortBy(value),
		});
		const filterPieces = () => {
			const choice = (name, key, options) => ({
				label: FILTERS,
				choice: name,
				options,
				value: data.form[key],
				pick: value => alive() && data.filter(key, value),
			});
			const failed = data.sourceError;
			return [
				choice("Category", "category", [["all", "All"], ...data.categories]),
				choice(
					"Source",
					"source",
					data.sources.map(source => [source.id, source.label, about(source.id)]),
				),
				!windowed && sortPiece(),
				data.sorts && {
					label: FILTERS,
					choice: T("ease.show"),
					options: [
						["some", T("ease.what_may_work"), T("ease.what_is_hidden")],
						["all", T("ease.all_plugins")],
					],
					value: data.everything ? "all" : "some",
					pick: value => alive() && data.showAll(value === "all"),
				},
				/* Four rows fit on a page of the window. With the test list in use, the fourth is the way back. */
				...(data.form.source === "custom" || (typesOwn && !homeward())
					? [
							{
								label: FILTERS,
								input: "Custom catalog URL",
								type: "url",
								about: CUSTOM,
								value: data.url,
								max: 2000,
								edit(value) {
									data.editURL(value);
									draw.enable("Apply source");
									draw.say("saving", "Apply the source to use this catalog URL.");
								},
							},
							{ label: FILTERS, button: "Apply source", run: guard(data.saveSource), disabled: data.saving },
						]
					: []),
				homeward(),
				...copy(FILTERS, data.form.source === "custom" ? CUSTOM : homeward() && about(data.form.source)),
				...copy(FILTERS, data.saving && "Saving catalog source…", "soft", { mark: "saving" }),
				...(failed
					? [
							...copy("Source", failed.message, "bad", { mark: "failed" }),
							{ label: FILTERS, button: "Retry source", run: guard(data.saveSource) },
							reportPiece(FILTERS, null, failed.message, failed.code),
						]
					: []),
			].filter(Boolean);
		};
		const sourcePieces = item => {
			const from = object(item.source),
				catalog = object(data.facts.source);
			return copy("Source", [
				text(catalog.label, 200),
				text(catalog.url, 2000),
				text(from.repository, 2000),
				text(from.url, 2000),
				from.commit && "Commit: " + text(from.commit, 200),
				from.path && "Path: " + text(from.path, 1000),
				text(item.homepage, 2000),
			]);
		};
		/* Every version of it, on the page that all plugins share. Decky's own menu of versions is enough where it is. The
		   address of somebody's own list goes from hand to hand: other plugins can write in the storage. */
		const withVersions = (item, pieces) => {
			if (!manage || pieces.some(piece => piece.choice)) return [];
			const run = guard(() => {
				const route = page.store === "decky" ? "#decky-store" : "#discover";
				const { id, name, installed } = item;
				core.homeVersionsOf = { x: { id, name, installed }, where: data.sourceArgs(item), route };
				manage();
			});
			return [{ label: INSTALLATION, button: T("vs.versions"), run, first: true, aside: true }];
		};
		/* Not while it is being installed or updated. Beside another button of the page it stands under "All details". */
		const withRemove = (item, pieces) => {
			const { state } = object(core.storeJob.latest(page.store, item.id, item.installed === true));
			if (!manage || (state && state.pending)) return pieces;
			if (item.installed !== true) return [...pieces, ...withVersions(item, pieces)];
			const crowded =
				!!detailError || pieces.some(piece => piece.button && !piece.primary && !piece.report && !piece.aside);
			const run = guard(() => removal.ask(item.id, { ...seat.place(), direct }));
			return [
				...pieces,
				...withVersions(item, pieces),
				{ label: INSTALLATION, button: "Remove " + item.name, short: "Remove", run, first: true, aside: crowded },
			];
		};
		const detailPieces = () => {
			const item = selected;
			if (opening) return copy("Details", "Loading details…");
			const trouble = page.trouble(item, view) || detailError;
			const list = value =>
				Array.isArray(value)
					? value
							.slice(0, 64)
							.map(x => text(x, 300))
							.filter(Boolean)
					: text(value, 4000);
			return [
				...copy("Name", item.name, "text"),
				...copy("Plugin", [
					page.kind,
					summary(item),
					(item.maker || item.author) && "By " + text(item.maker || item.author, 200),
					facts.changed(item),
					facts.closedMeans(item),
				]),
				...page.lead(item, view),
				...(detailError
					? [
							...copy("Details error", detailError.message, "bad"),
							{ label: "Details error", button: "Retry", run: guard(() => openItem(item)) },
						]
					: []),
				...copy("Compatibility", page.compat(item, view)),
				...testPieces(item),
				...lookPieces(item),
				...withRemove(item, page.details(item, view)),
				...copy("Description", text(item.description, 12000) || "No description is available.", "text"),
				...copy("Tags", Array.isArray(item.tags) && list(item.tags.slice(0, 40)).join(" · ")),
				...sourcePieces(item),
				...copy("Permissions", list(item.permissions)),
				...provenance(item),
				reportPiece(
					"Report",
					item,
					(trouble && trouble.message) || text(data.facts.fetch_error, 600),
					(trouble && trouble.code) || "",
				),
				...copy("About Decky", page.about && page.about()),
			];
		};
		const confirmPieces = () => [
			...plan.pieces,
			...copy("Permissions warning", RISK, "text"),
			{ label: plan.confirmLabel, button: plan.confirm, run: confirm(plan), primary: true, hand: plan.hand },
			{ label: plan.cancelLabel, button: "Cancel", run: details },
		];

		/* The Framey window has a page to look after an installed plugin. Without that window there is no such button. */
		const manage =
			env.singleWindow && env.singleWindow()
				? id => (env.openHome ? env.openHome({ tab: "plugins", ...(id && { plugin: id }) }) : framey.open("#home"))
				: null;
		const view = Object.freeze({
			page,
			manage,
			data,
			alive,
			guard,
			back,
			details,
			review,
			provenance,
			catalogPieces,
			filterPieces,
			sortPiece,
			homeward,
			detailPieces,
			confirmPieces,
			reportPiece,
			summary,
			headline,
			teaser,
			open: item => {
				if (alive()) return openItem(item);
			},
			redraw: options => {
				if (alive()) draw.show(options || {});
			},
			moveTo: name => {
				if (alive()) draw.moveTo(name);
			},
			/* A running job moved on. Only its words and bar change, so a press that has begun is not lost. */
			tick() {
				if (alive() && at === "details" && !opening) draw.tick(page.notice(selected, view));
			},
			toggleFilters() {
				if (!alive()) return;
				filterOpen = !filterOpen;
				draw.show({ fresh: draw.separateFilters, focus: filterOpen ? "Category" : "Filters" });
			},
			type(value) {
				if (alive() && data.type(value)) draw.say("loading", "Press Search to find " + page.noun + ".");
			},
			get at() {
				return at;
			},
			get selected() {
				return selected;
			},
			get opening() {
				return opening;
			},
			get reviewed() {
				return reviewed;
			},
			get detailError() {
				return detailError;
			},
			get plan() {
				return plan;
			},
			get filterOpen() {
				return filterOpen;
			},
			get reportPending() {
				return reportPending;
			},
			get reportError() {
				return reportError;
			},
		});
		/* Other plugins can write in the storage a place is kept in, so no web address is ever taken from there. */
		const mayReturn = item =>
			!!item && item._catalogSource !== "custom" && page.sources.some(source => source.id === item._catalogSource);
		/* What a running install or import may do to this page. It never moves the person or loses their place. */
		const seat = {
			shows: key => alive() && at === "details" && !!selected && page.jobKey(selected, view) === key,
			moved(key, redraw) {
				if (seat.shows(key)) redraw ? draw.show({}) : view.tick();
			},
			/* Says whether the person can read here how it ended. */
			ended(key, failed, unknown) {
				if (!alive()) return false;
				if (seat.shows(key)) {
					if (failed || !(page.readsAgain || unknown)) draw.show({});
					else openItem(selected);
					return true;
				}
				if (at === "browse") {
					draw.show({});
					data.reload();
				}
				return false;
			},
			place() {
				const there = at !== "browse" && mayReturn(selected);
				return {
					store: page.store,
					at: there ? "details" : "browse",
					key: there ? page.jobKey(selected, view) : "",
					item: there ? { id: selected.id, name: selected.name, _catalogSource: selected._catalogSource } : null,
					list: data.place,
					start: draw.start,
				};
			},
		};
		const handle = {
			dispose() {
				if (dead) return;
				if (active === handle) env.clearPageNavigation();
				core.storeJob.hide(seat);
				dead = true;
				turn++;
				if (draw) draw.close();
				if (active === handle) active = null;
			},
		};
		active = handle;
		const screens = windowed || core.storePanel;
		if (!screens) throw new Error("The Store's screens are missing. Update or repair Framey.");
		draw = screens.create(view, env);
		core.storeJob.show(seat);
		const place =
			core.storeJob.arrive(page.store, direct && env.item.id) || (direct ? null : removal.place(page.store));
		if (place) {
			data.restore(object(place.list));
			draw.start = place.start;
		}
		const item = object(place && place.item);
		if (direct) openItem(env.item);
		else if (place && place.at === "details" && text(item.id) && mayReturn(item)) {
			unlisted = true;
			direct = place.direct === true;
			openItem({
				id: text(item.id, 200),
				name: text(item.name, 200),
				_catalogSource: item._catalogSource,
				_catalogURL: "",
			});
		} else data.start(!!place);
		return Object.freeze({ view, dispose: handle.dispose });
	};
	Object.defineProperty(core, "storeView", {
		value: Object.freeze({
			version: 1,
			open,
			copy,
			text,
			object,
			tested,
			cancelPiece,
			job: core.storeJob,
			removal,
			RISK,
			RISK_BRIEF,
			/* The question shows plan.fetches by itself. Decky support is updated separately and asks for this mark. */
			namesFetches: true,
		}),
	});
})();
