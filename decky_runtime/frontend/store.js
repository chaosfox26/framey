/*
 * The Decky Store: what is special about Decky plugins. Loaded only from a verified, admitted runtime bundle.
 * Lists, search, filters and screens are Framey's own and arrive as context.storeView (fy-store-view.js), so there
 * is one copy of them. This file draws the page; report.js, check.js, expect.js and import.js beside it hold the rest.
 */
const frameyDeckyStoreOwner = { active: null };
function createFrameyDeckyStore(context) {
	if (!context || !context.kit || !context.alive || !context.alive())
		throw new Error("Decky Store view is no longer active");
	if (!context.storeView || context.storeView.version !== 1 || !context.storeView.job.check)
		throw new Error("This Decky Store needs a different version of Framey. Update Framey, then open it again.");
	const { copy, text, object, tested, cancelPiece, job: storeJob } = context.storeView;
	const STORE = "decky";
	const SOURCES = ["decky_stable", "decky_testing", "custom"];
	const canImport = () => context.importEnabled === true && context.current();
	/* Each part has its own file, and is given what it asks for. */
	const { storeView } = context;
	const report = createFrameyDeckyReport({ storeView, canImport }),
		check = createFrameyDeckyCheck({ storeView }),
		expect = createFrameyDeckyExpect({ storeView, check, report, canImport });
	const {
		choose,
		chosen,
		evidence,
		inspect,
		inspectBlocked,
		latest,
		onDetails,
		pickUp,
		selectedVersion,
		theirs,
		versions,
	} = check;
	const { card, certain, compat, expected, newerDoesNot, refusal } = expect;
	const {
		change,
		changeable,
		importBlocked,
		importNow,
		jobFor,
		jobKey,
		readsAgain,
		reviewImport,
		scriptsOf,
		stillAllowed,
	} = createFrameyDeckyImport({ context, store: STORE, check, expect, report, canImport });

	const storage = use => {
		try {
			return use(sessionStorage);
		} catch (error) {
			if (typeof context.diagnostic === "function") context.diagnostic("core.storage_failed");
		}
	};
	/* The page asks and saves as for Framey's lists. The chosen list and the address stay after a restart. */
	const ownList = () => storage(() => localStorage.fyDeckyOwnList) || "",
		kept = storage(() => localStorage.fyDeckyCatalogSource),
		remembered = kept === "custom" && !ownList() ? "" : kept;
	const call = (name, arg) => {
		if (name !== "catalog_sources") return context.call(name, theirs(arg));
		if (!object(arg).source)
			return context.call(name, arg).then(reply => ({
				...object(reply),
				source: null,
				custom_url: ownList(),
			}));
		storage(() => {
			localStorage.fyDeckyCatalogSource = arg.source;
			if (arg.url) localStorage.fyDeckyOwnList = arg.url;
		});
		return Promise.resolve({});
	};

	/* Why it cannot be imported, for the page itself. */
	const why = (item, view) => {
		const version = chosen(item),
			less = version === latest(item) ? newerDoesNot(item, view) : "";
		return !canImport()
			? null
			: item.installed === true
				? {
						copy: less
							? "Version " + (text(item.installed_version, 100) || "unknown") + " stays on this headset. " + less
							: !changeable(item)
								? "It is on this headset. For another version, remove it under Plugins first."
								: !version || version.name === item.installed_version
									? "It is on this headset."
									: "Version " +
										(text(item.installed_version, 100) || "unknown") +
										" is on this headset." +
										(!item.installed_version ||
										item.versions_truncated === true ||
										versions(item).some(each => each.name === item.installed_version)
											? ""
											: " The store no longer has it.") +
										" Its settings stay when you change it.",
						tone: "soft",
					}
				: view.data.offline && !certain(item, view)
					? { copy: "This is a saved list. Refresh it before installing.", tone: "ask" }
					: !version || version.inspectable === false
						? { copy: "The store gives no package that Framey can install for this version.", tone: "ask" }
						: null;
	};
	const STOPPED = "The check was stopped. Nothing was kept.";
	/* An unknown result is not a failure. */
	const wrong = ({ state, record }) =>
		state.unknown
			? { copy: "Not confirmed.", tone: "ask" }
			: { copy: record.update ? "Update failed." : "Installation failed.", tone: "bad" };
	const done = ({ record }) => (record.update ? "Update complete." : "Installation complete.");
	const progress = ({ state, record, progress: now }) =>
		copy(
			"Installation",
			state.note || [
				state.pending
					? { copy: now.copy, tone: "up", mark: "progress" }
					: state.error
						? { ...wrong({ state, record }), tone: state.unknown ? "warn" : "bad" }
						: { copy: done({ record }), tone: "good" },
				state.error ? { copy: state.error, tone: state.unknown ? "soft" : "bad" } : !state.pending && report.LIMIT,
				state.pending && "Installation continues when you leave this page.",
			],
		);
	const checking = ({ copy: now, more }) => [
		...copy("Inspection", now, "up", { mark: "progress" }),
		...copy("Inspection", more),
	];
	const details = (item, view) => {
		const intro = canImport()
			? copy("Installation", report.LIMIT)
			: copy(
					"Framey port required",
					"Requires a Framey port. Decky plugins cannot be installed in Framey. Their frontend, backend APIs and runtime need a separate port.",
				);
		const version = selectedVersion(item, view);
		if (!version) return [...intro, ...copy("Versions", "No inspectable versions are available for this entry.")];
		const inspection = check.now(),
			job = jobFor(item, view),
			newer = changeable(item) && change(item, version).button === "Update" && !certain(item, view),
			/* Framey's own window has room for two buttons side by side. */
			looksAfter = canImport() && item.installed === true && view.manage && !newer,
			tight = view.manage && (inspection.pending || (looksAfter && changeable(item)));
		return [
			...intro,
			{
				label: "Version",
				choice: "Version",
				value: version.identity,
				options: versions(item).map(each => [each.identity, text(each.name, 200)]),
				pick(identity) {
					const next = versions(item).find(each => each.identity === identity);
					if (!next || !onDetails(item, view)) return;
					choose(item, next, view);
					view.redraw();
				},
			},
			!(job && job.state.pending) &&
				!tight && {
					label: "Inspection",
					button: inspection.large ? "Download and check" : "See what it needs",
					/* A question about its size is asked on the card. */
					aside: !inspection.large,
					run: view.guard(() => inspect(item, version, view)),
					disabled: inspectBlocked(version, view),
					busyKey: inspection.pending
						? event => {
								if (event.key !== "ArrowUp" && event.key !== "ArrowLeft") return;
								event.preventDefault();
								event.stopPropagation();
								view.moveTo("Version");
							}
						: null,
				},
			inspection.pending &&
				inspection.check.canCancel && {
					label: "Inspection",
					button: "Stop the check",
					run: view.guard(inspection.check.cancel),
				},
			/* Framey's own window says it on the card. */
			...copy("Installation", !view.manage && canImport() && item.installed !== true && context.storeView.RISK, "text"),
			...(canImport() && item.installed === true && (view.manage || changeable(item))
				? [
						looksAfter && {
							label: "Installation",
							button: "Manage " + item.name,
							short: "Manage",
							run: view.guard(() => view.manage(item.id)),
							primary: true,
						},
						changeable(item) &&
							!certain(item, view) && {
								label: "Installation",
								button: change(item, version).button,
								run: view.guard(() => (newer ? importNow : reviewImport)(item, version, view)),
								primary: newer,
								hand: newer && stillAllowed(item).length > 0,
								aside: !newer,
								disabled: importBlocked(item, version, view),
							},
						...cancelPiece("Installation", "Cancel update", job, view),
						...(job ? progress(job) : []),
					]
				: canImport()
					? [
							!(certain(item, view) && !(job && job.state.pending)) && {
								label: "Installation",
								button: "Install",
								run: view.guard(() => importNow(item, version, view)),
								/* What will probably not work is not the thing to press first. */
								primary: !["tried", "later", "held", "never"].includes(object(expected(item, view)).status),
								trust: true,
								disabled: importBlocked(item, version, view),
							},
							...cancelPiece("Installation", "Cancel installation", job, view),
							...(job ? progress(job) : []),
						]
					: []),
			...copy("What it may do", item.installed !== true && scriptsOf(item, version, view).trim()),
			...copy("What you allowed", newer && stillAllowed(item)),
			...report.versionInfo(version),
			...copy(
				"Versions",
				item.versions_truncated === true && "The catalog contains more versions than are shown here.",
			),
			...copy("Inspection", "The check downloads only the chosen package and reads it. No plugin code runs."),
			...copy(
				"Inspection",
				version.inspectable === false && "No supported package link is available for this version.",
				"warn",
			),
			...(inspection.pending ? checking(inspection.check.progress) : []),
			...copy("Inspection", !inspection.result && inspection.large, "ask"),
			...copy("Inspection", inspection.stopped && STOPPED),
			...copy("Inspection", inspection.error && ["Inspection failed.", inspection.error], "bad"),
			...(inspection.result ? report.inspectionReport(inspection.result) : []),
			...copy("Installation", version.inspectable !== false && !view.data.offline && object(why(item, view)).copy),
			...copy("Installation", certain(item, view) && refusal(expected(item, view)), "warn"),
			...copy("Inspection", view.data.offline && "Refresh this catalog before inspecting an archive.", "warn"),
		].filter(Boolean);
	};

	const page = {
		store: STORE,
		jobKey,
		why,
		state(item, view) {
			const { state } = object(storeJob.latest(STORE, item.id, item.installed === true));
			return [
				state && state.pending && { copy: item.installed === true ? "Updating…" : "Installing…", tone: "up" },
				state &&
					state.error &&
					(state.unknown
						? { copy: "Not confirmed", tone: "ask" }
						: { copy: item.installed === true ? "Not updated" : "Not installed", tone: "bad" }),
				changeable(item) && item.update_available === true && { copy: "Update", tone: "ask" },
				item.installed === true && { copy: "Installed", tone: "good" },
			];
		},
		title: "Decky Store",
		titleShort: "Decky",
		noun: "plugins",
		kind: "Decky plugin",
		maker: "Decky plugin",
		source: SOURCES.includes(remembered) ? remembered : SOURCES[0],
		sources: [
			{ id: "decky_stable", label: "Decky Store", about: "Decky's own list" },
			{
				id: "decky_testing",
				label: "Decky Store Testing",
				short: "Testing",
				about: "Unfinished plugins. They may not work.",
			},
			{ id: "custom", label: "Custom", short: "Custom", about: "Somebody's own list. Framey does not check it." },
		],
		sourceList: "decky_sources",
		home: "Back to Decky's own list",
		homeShort: "Decky's list",
		accept: () => true,
		/* Left out until the person asks for everything: what the Frame cannot do, and what Framey cannot bring in at all.
		   Whatever waits for Framey is listed with its reason. A test in the headset counts more than what was read. */
		hides: (item, view) =>
			canImport() && item.installed !== true && !tested(item).label && object(expected(item, view)).out === true,
		/* What works stands first, then what may, and last what will not. */
		rank(item, view) {
			const test = tested(item);
			if (test.label) return { Tested: 0, Partly: 1 }[test.short] ?? 7;
			if (!canImport()) return 0;
			if (evidence(item, view).wrongChip) return 6;
			const known = expected(item, view);
			return known ? { should: 2, tried: 3, later: 5, held: 5, never: 7 }[known.status] : 4;
		},
		showsAll: storage(store => store.fyDeckyShows) === "all",
		rememberAll: all =>
			storage(store => {
				store.fyDeckyShows = all ? "all" : "";
			}),
		get readsAgain() {
			return readsAgain();
		},
		about: report.about,
		compat,
		card,
		details,
		/* Runs before the other parts of the details screen, so they all describe the same version. */
		lead(item, view) {
			pickUp(item, view);
			selectedVersion(item, view);
			return [];
		},
		opened(item) {
			const job = storeJob.latest(STORE, item.id, item.installed === true),
				running = !(job && job.state.pending) && check.checkOf(item);
			check.begin(running ? running.version : job ? text(job.record.version, 512) : "");
		},
		notice(item, view) {
			const inspection = check.now(),
				job = jobFor(item, view);
			if (inspection.pending) return { busy: true, ...inspection.check.progress };
			if (job && job.state.pending) return { busy: true, ...job.progress };
			if (inspection.error) return { copy: "The check did not finish.", tone: "bad" };
			if (inspection.stopped) return { copy: STOPPED, tone: "soft" };
			if (inspection.large && !inspection.result) return { copy: inspection.large, tone: "ask" };
			if (job && job.state.note) return { copy: job.state.note, tone: "soft" };
			if (job) return job.state.error ? wrong(job) : { copy: done(job), tone: "good" };
			return null;
		},
		trouble(item, view) {
			if (view.detailError) return null;
			const inspection = check.now();
			if (inspection.error) return { message: inspection.error, code: inspection.code };
			const job = jobFor(item, view);
			return job && job.state.error ? { message: job.state.error, code: job.state.code } : null;
		},
		reportAbout(item, view) {
			const version = item && onDetails(item, view) && chosen(item);
			return {
				version: version ? version.name : "",
				/* A report never names somebody's address, and calls such a plugin one from elsewhere. */
				source: (item ? item._catalogSource : view.data.form.source).replace("custom", "local"),
			};
		},
	};

	if (frameyDeckyStoreOwner.active) frameyDeckyStoreOwner.active.dispose();
	const handle = context.storeView.open(page, { ...context, call });
	const owner = {
		dispose() {
			handle.dispose();
			if (frameyDeckyStoreOwner.active === owner) frameyDeckyStoreOwner.active = null;
		},
	};
	frameyDeckyStoreOwner.active = owner;
	return Object.freeze({ dispose: owner.dispose, leave: owner.dispose });
}
