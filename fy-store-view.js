/*
 * Store view: which screen of a store is open, what is on it and what its buttons do.
 * The Framey Store and the Decky Store are both a "page" description handed to open().
 * fy-store-panel.js draws the screens in Steam's panel and fy-store-window.js draws them in the Framey window.
 *
 * A screen is a list of pieces, and every piece has the label of the section it belongs to:
 *   { label, copy, tone, heading, mark }                   words
 *   { label, button, run, primary, disabled, report }      a button
 *   { label, choice, options, value, pick }                a menu
 *   { label, input, type, value, max, edit }               a text field
 */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.storeData || !core.storeJob || core.storeView) return;
	const { text, object } = core.storeData;
	const T = (key, vars) => framey.i18n.t("core", key, vars);
	const REPORT = "Report to Framey";
	const CUSTOM =
		"A catalog is a list of plugins that anyone can make. Framey does not check what is on it. A plugin can do anything you can do on this headset, so only use the address of someone you trust.";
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
	/* The words and Cancel button of a running install or import, for a page's own "lead" and "notice". */
	const cancelPiece = (label, name, job, view) =>
		job && job.canCancel ? [{ label, button: name, short: "Cancel", run: view.guard(job.cancel) }] : [];
	const positive = value => Number.isFinite(value) && value > 0;
	const summary = item =>
		[text(item.category, 100), text(item.channel, 100), item.version && "v" + text(item.version, 100)]
			.filter(Boolean)
			.join(" · ");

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
		const data = core.storeData.create({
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
			});
		};
		/* Nothing is installed from the details screen. The person always reads what will happen first. */
		const review = next => {
			if (at !== "details") return;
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
		const filterPieces = () => {
			const choice = (name, key, options) => ({
				label: "Filters",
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
				choice("Sort", "sort", [
					["name", data.sorts ? T("ease.best_first") : "Name"],
					["updated", "Recently updated"],
					["relevance", "Relevance"],
				]),
				data.sorts && {
					label: "Filters",
					choice: T("ease.show"),
					options: [
						["some", T("ease.what_may_work"), T("ease.what_is_hidden")],
						["all", T("ease.all_plugins")],
					],
					value: data.everything ? "all" : "some",
					pick: value => alive() && data.showAll(value === "all"),
				},
				...(data.form.source === "custom"
					? [
							{
								label: "Filters",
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
							{ label: "Filters", button: "Apply source", run: guard(data.saveSource), disabled: data.saving },
						]
					: []),
				...copy("Filters", data.form.source === "custom" && CUSTOM),
				...copy("Filters", data.saving && "Saving catalog source…", "soft", { mark: "saving" }),
				...(failed
					? [
							...copy("Source", failed.message, "bad", { mark: "failed" }),
							{ label: "Filters", button: "Retry source", run: guard(data.saveSource) },
							reportPiece("Filters", null, failed.message, failed.code),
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
				...page.details(item, view),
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
			...copy("Permissions warning", plan.risk || RISK, "text"),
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
			detailPieces,
			confirmPieces,
			reportPiece,
			summary,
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
		const place = core.storeJob.arrive(page.store, direct && env.item.id);
		if (place) {
			data.restore(object(place.list));
			draw.start = place.start;
		}
		const item = object(place && place.item);
		if (direct) openItem(env.item);
		else if (place && place.at === "details" && text(item.id) && mayReturn(item)) {
			unlisted = true;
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
			RISK,
			RISK_BRIEF,
			/* The question shows plan.fetches by itself. Decky support is updated separately and asks for this mark. */
			namesFetches: true,
		}),
	});
})();
